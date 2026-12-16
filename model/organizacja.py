from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING

from ._walidacja import sprawdz_wspolrzedne

if TYPE_CHECKING:
    from .transport import Pojazd, Trasa


@dataclass(frozen=True, eq=False)
class Spolka:
    id: str
    nazwa: str
    _oddzialy: list[Oddzial] = field(default_factory=list, init=False, repr=False)

    @property
    def oddzialy(self) -> tuple[Oddzial, ...]:
        return tuple(self._oddzialy)


@dataclass(frozen=True, eq=False)
class Oddzial:
    id: str
    nazwa: str
    spolka: Spolka
    _magazyny: list[Magazyn] = field(default_factory=list, init=False, repr=False)
    _trasy: list[Trasa] = field(default_factory=list, init=False, repr=False)
    _pojazdy: list[Pojazd] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        self.spolka._oddzialy.append(self)

    @property
    def magazyny(self) -> tuple[Magazyn, ...]:
        return tuple(self._magazyny)

    @property
    def trasy(self) -> tuple[Trasa, ...]:
        return tuple(self._trasy)

    @property
    def pojazdy(self) -> tuple[Pojazd, ...]:
        return tuple(self._pojazdy)


@dataclass(frozen=True, eq=False)
class Magazyn:
    id: str
    nazwa: str
    szerokosc: Decimal
    dlugosc: Decimal
    oddzial: Oddzial
    _lokalizacje: list[Lokalizacja] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        sprawdz_wspolrzedne(self.szerokosc, self.dlugosc)
        self.oddzial._magazyny.append(self)

    @property
    def lokalizacje(self) -> tuple[Lokalizacja, ...]:
        return tuple(self._lokalizacje)


@dataclass(frozen=True, eq=False)
class Lokalizacja:
    id: str
    kod: str
    magazyn: Magazyn

    def __post_init__(self) -> None:
        self.magazyn._lokalizacje.append(self)


Jednostka = Spolka | Oddzial | Magazyn
