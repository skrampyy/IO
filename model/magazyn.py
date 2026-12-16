from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from threading import Lock

from ._walidacja import czas_utc
from .organizacja import Lokalizacja


class TypOperacji(StrEnum):
    PRZYJECIE = "PRZYJECIE"
    WYDANIE = "WYDANIE"


@dataclass(frozen=True)
class Towar:
    id: str
    nazwa: str
    jednostka: str


@dataclass(frozen=True)
class OperacjaMagazynowa:
    id: str
    typ: TypOperacji
    ilosc: Decimal
    czas: datetime
    autor_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.typ, TypOperacji):
            raise ValueError("Nieznany typ operacji magazynowej.")
        if not self.ilosc.is_finite() or self.ilosc <= 0:
            raise ValueError("Ilość operacji musi być dodatnia i skończona.")
        object.__setattr__(self, "czas", czas_utc(self.czas))


@dataclass(frozen=True, eq=False)
class StanMagazynowy:
    id: str
    towar: Towar
    lokalizacja: Lokalizacja
    _ilosc: Decimal = field(default=Decimal(0), init=False, repr=False)
    _operacje: dict[str, OperacjaMagazynowa] = field(default_factory=dict, init=False, repr=False)
    _blokada: Lock = field(default_factory=Lock, init=False, repr=False)

    @property
    def ilosc(self) -> Decimal:
        with self._blokada:
            return self._ilosc

    @property
    def operacje(self) -> tuple[OperacjaMagazynowa, ...]:
        with self._blokada:
            return tuple(self._operacje.values())

    def zarejestruj(self, operacja: OperacjaMagazynowa) -> Decimal:
        with self._blokada:
            poprzednia = self._operacje.get(operacja.id)
            if poprzednia is not None:
                if poprzednia != operacja:
                    raise ValueError("ID operacji ma inną treść.")
                return self._ilosc

            if operacja.typ is TypOperacji.WYDANIE:
                if operacja.ilosc > self._ilosc:
                    raise ValueError("Niewystarczający stan magazynowy.")
                nowa_ilosc = self._ilosc - operacja.ilosc
            else:
                nowa_ilosc = self._ilosc + operacja.ilosc

            self._operacje[operacja.id] = operacja
            object.__setattr__(self, "_ilosc", nowa_ilosc)
            return nowa_ilosc
