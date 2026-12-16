from datetime import UTC, datetime
from decimal import Decimal


def czas_utc(czas: datetime) -> datetime:
    if czas.utcoffset() is None:
        raise ValueError("Czas musi zawierać strefę czasową.")
    return czas.astimezone(UTC)


def przedzial_utc(od: datetime, do: datetime) -> tuple[datetime, datetime]:
    poczatek, koniec = czas_utc(od), czas_utc(do)
    if koniec <= poczatek:
        raise ValueError("Koniec musi następować po początku.")
    return poczatek, koniec


def sprawdz_wspolrzedne(szerokosc: Decimal, dlugosc: Decimal) -> None:
    if not szerokosc.is_finite() or not -90 <= szerokosc <= 90:
        raise ValueError("Szerokość geograficzna musi należeć do [-90, 90].")
    if not dlugosc.is_finite() or not -180 <= dlugosc <= 180:
        raise ValueError("Długość geograficzna musi należeć do [-180, 180].")
