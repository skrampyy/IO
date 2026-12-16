from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from operator import attrgetter
from threading import RLock
from typing import Final

from ._walidacja import czas_utc, przedzial_utc, sprawdz_wspolrzedne
from .organizacja import Oddzial

# Jedna blokada chroni zmiany obejmujące oba końce powiązania.
_blokada_powiazan = RLock()


class StatusZadania(StrEnum):
    PLANOWANE = "PLANOWANE"
    W_REALIZACJI = "W_REALIZACJI"
    ZAKONCZONE = "ZAKONCZONE"


@dataclass(frozen=True, eq=False)
class PunktTrasy:
    id: str
    kolejnosc: int
    szerokosc: Decimal
    dlugosc: Decimal
    _trasa: Trasa | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        if type(self.kolejnosc) is not int or self.kolejnosc < 1:
            raise ValueError("Kolejność punktu musi być dodatnią liczbą całkowitą.")
        sprawdz_wspolrzedne(self.szerokosc, self.dlugosc)


class Trasa:
    def __init__(self, id: str, nazwa: str, oddzial: Oddzial, punkty: Iterable[PunktTrasy]) -> None:
        self.id: Final = id
        self.nazwa = nazwa
        self._oddzial: Final = oddzial
        self._punkty: tuple[PunktTrasy, ...] = ()
        self.zmien_punkty(punkty)
        oddzial._trasy.append(self)

    @property
    def oddzial(self) -> Oddzial:
        return self._oddzial

    @property
    def punkty(self) -> tuple[PunktTrasy, ...]:
        with _blokada_powiazan:
            return self._punkty

    def zmien_punkty(self, punkty: Iterable[PunktTrasy]) -> None:
        nowe = tuple(sorted(punkty, key=attrgetter("kolejnosc")))
        if len(nowe) < 2:
            raise ValueError("Trasa musi mieć co najmniej dwa punkty.")
        if any(punkt.kolejnosc != indeks for indeks, punkt in enumerate(nowe, 1)):
            raise ValueError("Kolejność punktów musi być ciągła od 1.")
        if len({punkt.id for punkt in nowe}) != len(nowe):
            raise ValueError("Punkty trasy muszą mieć różne identyfikatory.")

        with _blokada_powiazan:
            if any(p._trasa is not None and p._trasa is not self for p in nowe):
                raise ValueError("Punkt należy już do innej trasy.")
            for punkt in self._punkty:
                object.__setattr__(punkt, "_trasa", None)
            for punkt in nowe:
                object.__setattr__(punkt, "_trasa", self)
            self._punkty = nowe


@dataclass(frozen=True, eq=False)
class ZadanieTransportowe:
    id: str
    trasa: Trasa
    od: datetime
    do: datetime
    status: StatusZadania = StatusZadania.PLANOWANE
    _pojazd: Pojazd | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        od, do = przedzial_utc(self.od, self.do)
        if not isinstance(self.status, StatusZadania):
            raise ValueError("Nieznany status zadania.")
        object.__setattr__(self, "od", od)
        object.__setattr__(self, "do", do)

    @property
    def pojazd(self) -> Pojazd | None:
        with _blokada_powiazan:
            return self._pojazd


@dataclass(frozen=True)
class Kierowca:
    id: str
    imie: str
    nazwisko: str


@dataclass(frozen=True, eq=False)
class UrzadzenieLokalizacyjne:
    id: str
    numer_seryjny: str
    _pojazd: Pojazd | None = field(default=None, init=False, repr=False)

    @property
    def pojazd(self) -> Pojazd | None:
        with _blokada_powiazan:
            return self._pojazd


@dataclass(frozen=True, eq=False)
class PozycjaPojazdu:
    id: str
    szerokosc: Decimal
    dlugosc: Decimal
    czas_pomiaru: datetime
    czas_odbioru: datetime
    _pojazd: Pojazd | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        sprawdz_wspolrzedne(self.szerokosc, self.dlugosc)
        object.__setattr__(self, "czas_pomiaru", czas_utc(self.czas_pomiaru))
        object.__setattr__(self, "czas_odbioru", czas_utc(self.czas_odbioru))


class Pojazd:
    def __init__(
        self, id: str, numer_rejestracyjny: str, oddzial: Oddzial, dopuszczony: bool = True
    ) -> None:
        self.id: Final = id
        self.numer_rejestracyjny = numer_rejestracyjny
        self._oddzial: Final = oddzial
        self._dopuszczony = False
        self._kierowca: Kierowca | None = None
        self._urzadzenie: UrzadzenieLokalizacyjne | None = None
        self._zadania: list[ZadanieTransportowe] = []
        self._pozycje: list[PozycjaPojazdu] = []
        self.ustaw_dopuszczenie(dopuszczony)
        oddzial._pojazdy.append(self)

    @property
    def oddzial(self) -> Oddzial:
        return self._oddzial

    @property
    def dopuszczony(self) -> bool:
        with _blokada_powiazan:
            return self._dopuszczony

    @property
    def kierowca(self) -> Kierowca | None:
        with _blokada_powiazan:
            return self._kierowca

    @property
    def urzadzenie(self) -> UrzadzenieLokalizacyjne | None:
        with _blokada_powiazan:
            return self._urzadzenie

    @property
    def zadania(self) -> tuple[ZadanieTransportowe, ...]:
        with _blokada_powiazan:
            return tuple(self._zadania)

    @property
    def pozycje(self) -> tuple[PozycjaPojazdu, ...]:
        with _blokada_powiazan:
            return tuple(self._pozycje)

    def ustaw_dopuszczenie(self, dopuszczony: bool) -> None:
        if not isinstance(dopuszczony, bool):
            raise ValueError("Dopuszczenie musi być wartością logiczną.")
        with _blokada_powiazan:
            self._dopuszczony = dopuszczony

    def dostepny(self, od: datetime, do: datetime) -> bool:
        od, do = przedzial_utc(od, do)
        with _blokada_powiazan:
            return self._dopuszczony and not any(
                od < zadanie.do and zadanie.od < do for zadanie in self._zadania
            )

    def przydziel(self, zadanie: ZadanieTransportowe) -> None:
        with _blokada_powiazan:
            if zadanie._pojazd is self:
                return
            if zadanie._pojazd is not None:
                raise ValueError("Zadanie ma już przydzielony pojazd.")
            if not self.dostepny(zadanie.od, zadanie.do):
                raise ValueError("Pojazd nie jest dostępny w podanym terminie.")
            self._zadania.append(zadanie)
            object.__setattr__(zadanie, "_pojazd", self)

    def przypisz_kierowce(self, kierowca: Kierowca) -> None:
        with _blokada_powiazan:
            self._kierowca = kierowca

    def przypisz_urzadzenie(self, urzadzenie: UrzadzenieLokalizacyjne) -> None:
        with _blokada_powiazan:
            if urzadzenie._pojazd is not None and urzadzenie._pojazd is not self:
                raise ValueError("Urządzenie jest już przypisane do innego pojazdu.")
            if self._urzadzenie is not None:
                object.__setattr__(self._urzadzenie, "_pojazd", None)
            object.__setattr__(urzadzenie, "_pojazd", self)
            self._urzadzenie = urzadzenie

    def odbierz_pozycje(self, pozycja: PozycjaPojazdu) -> None:
        with _blokada_powiazan:
            if pozycja._pojazd is self:
                return
            if pozycja._pojazd is not None:
                raise ValueError("Pomiar należy już do innego pojazdu.")
            self._pozycje.append(pozycja)
            object.__setattr__(pozycja, "_pojazd", self)

    def ostatnia_pozycja(self) -> PozycjaPojazdu | None:
        with _blokada_powiazan:
            return max(self._pozycje, key=attrgetter("czas_pomiaru"), default=None)
