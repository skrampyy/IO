from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from threading import Lock
from typing import Final

from .organizacja import Jednostka, Magazyn, Oddzial, Spolka


class Rola(StrEnum):
    MAGAZYNIER = "MAGAZYNIER"
    DYSPOZYTOR = "DYSPOZYTOR"
    ZARZADCA_FLOTY = "ZARZADCA_FLOTY"
    ADMINISTRATOR = "ADMINISTRATOR"


_akcje_rol = {
    Rola.MAGAZYNIER: frozenset({"odczyt_magazynu", "przyjecie", "wydanie"}),
    Rola.DYSPOZYTOR: frozenset({"odczyt_magazynu", "planowanie_tras", "monitorowanie", "mapa"}),
    Rola.ZARZADCA_FLOTY: frozenset(
        {"odczyt_floty", "ustaw_dopuszczenie", "przydziel_pojazd", "przypisz_kierowce"}
    ),
    Rola.ADMINISTRATOR: frozenset({"zarzadzaj_kontami", "zarzadzaj_uprawnieniami"}),
}
_blokada_dostepu = Lock()


@dataclass(frozen=True, eq=False)
class ZakresDostepu:
    id: str
    jednostka: Jednostka
    _uzytkownik: Uzytkownik | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.jednostka, (Spolka, Oddzial, Magazyn)):
            raise ValueError("Zakres musi wskazywać jedną spółkę, oddział albo magazyn.")

    def obejmuje(self, jednostka: Jednostka) -> bool:
        if jednostka is self.jednostka:
            return True
        if isinstance(jednostka, Magazyn):
            jednostka = jednostka.oddzial
            if jednostka is self.jednostka:
                return True
        return isinstance(jednostka, Oddzial) and jednostka.spolka is self.jednostka


class Uzytkownik:
    def __init__(
        self,
        id: str,
        login: str,
        rola: Rola,
        aktywny: bool = True,
        zakresy: Iterable[ZakresDostepu] = (),
        cala_grupa: bool = False,
    ) -> None:
        if not isinstance(aktywny, bool):
            raise ValueError("Aktywność konta musi być wartością logiczną.")
        self.id: Final = id
        self.login = login
        self._aktywny = aktywny
        self._dostep: tuple[Rola, tuple[ZakresDostepu, ...], bool] = (rola, (), False)
        self.ustaw_dostep(rola, zakresy, cala_grupa)

    @property
    def aktywny(self) -> bool:
        with _blokada_dostepu:
            return self._aktywny

    @property
    def rola(self) -> Rola:
        return self._dostep[0]

    @property
    def zakresy(self) -> tuple[ZakresDostepu, ...]:
        return self._dostep[1]

    @property
    def cala_grupa(self) -> bool:
        return self._dostep[2]

    def dezaktywuj(self) -> None:
        with _blokada_dostepu:
            self._aktywny = False

    def ustaw_dostep(self, rola: Rola, zakresy: Iterable[ZakresDostepu], cala_grupa: bool) -> None:
        if not isinstance(rola, Rola) or not isinstance(cala_grupa, bool):
            raise ValueError("Niepoprawna rola lub flaga dostępu do całej grupy.")
        nowe_zakresy = tuple(zakresy)
        if any(not isinstance(zakres, ZakresDostepu) for zakres in nowe_zakresy):
            raise ValueError("Lista może zawierać tylko zakresy dostępu.")
        if len({zakres.id for zakres in nowe_zakresy}) != len(nowe_zakresy):
            raise ValueError("Identyfikatory zakresów konta muszą być różne.")

        with _blokada_dostepu:
            if any(z._uzytkownik is not None and z._uzytkownik is not self for z in nowe_zakresy):
                raise ValueError("Zakres należy już do innego konta.")
            for zakres in self.zakresy:
                object.__setattr__(zakres, "_uzytkownik", None)
            for zakres in nowe_zakresy:
                object.__setattr__(zakres, "_uzytkownik", self)
            self._dostep = (rola, nowe_zakresy, cala_grupa)

    def moze(self, akcja: str, jednostka: Jednostka | None = None) -> bool:
        with _blokada_dostepu:
            rola, zakresy, cala_grupa = self._dostep
            if not self._aktywny or akcja not in _akcje_rol[rola]:
                return False
            if jednostka is None:
                return cala_grupa
            if not isinstance(jednostka, (Spolka, Oddzial, Magazyn)):
                return False
            return cala_grupa or any(zakres.obejmuje(jednostka) for zakres in zakresy)
