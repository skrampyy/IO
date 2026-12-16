from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import cast
from unittest import TestCase

from model import (
    Kierowca,
    Lokalizacja,
    Magazyn,
    Oddzial,
    OperacjaMagazynowa,
    Pojazd,
    PozycjaPojazdu,
    PunktTrasy,
    Rola,
    Spolka,
    StanMagazynowy,
    StatusZadania,
    Towar,
    Trasa,
    TypOperacji,
    UrzadzenieLokalizacyjne,
    Uzytkownik,
    ZadanieTransportowe,
    ZakresDostepu,
)
from model.organizacja import Jednostka

TERMIN = datetime(2026, 12, 16, 8, tzinfo=UTC)
GODZINA = timedelta(hours=1)
ZERO = Decimal(0)


class OrganizacjaTest(TestCase):
    def setUp(self) -> None:
        self.spolka = Spolka("s1", "Spółka")
        self.oddzial = Oddzial("o1", "Oddział", self.spolka)
        self.magazyn = Magazyn("m1", "Magazyn", Decimal(52), Decimal(21), self.oddzial)
        self.lokalizacja = Lokalizacja("l1", "A-01", self.magazyn)

    def test_struktura_w_obie_strony(self) -> None:
        self.assertEqual(self.spolka.oddzialy, (self.oddzial,))
        self.assertEqual(self.oddzial.magazyny, (self.magazyn,))
        self.assertEqual(self.magazyn.lokalizacje, (self.lokalizacja,))
        self.assertIs(self.lokalizacja.magazyn.oddzial.spolka, self.spolka)

    def test_nie_mozna_zmienic_rodzica(self) -> None:
        with self.assertRaises(FrozenInstanceError):
            self.oddzial.spolka = Spolka("s2", "Druga spółka")  # type: ignore[misc]
        self.assertIs(self.oddzial.spolka, self.spolka)

    def test_wadliwy_magazyn_nie_trafia_do_oddzialu(self) -> None:
        with self.assertRaises(ValueError):
            Magazyn("m2", "Wadliwy", Decimal(91), ZERO, self.oddzial)
        self.assertEqual(self.oddzial.magazyny, (self.magazyn,))


class MagazynTest(TestCase):
    def setUp(self) -> None:
        oddzial = Oddzial("o", "Oddział", Spolka("s", "Spółka"))
        magazyn = Magazyn("m", "Magazyn", ZERO, ZERO, oddzial)
        self.stan = StanMagazynowy(
            "stan", Towar("t", "Karton", "szt."), Lokalizacja("l", "A-01", magazyn)
        )
        self.przyjecie = OperacjaMagazynowa("p", TypOperacji.PRZYJECIE, Decimal(20), TERMIN, "u1")
        self.stan.zarejestruj(self.przyjecie)

    def wydanie(self, ilosc: str) -> OperacjaMagazynowa:
        return OperacjaMagazynowa("w", TypOperacji.WYDANIE, Decimal(ilosc), TERMIN, "u1")

    def test_wydanie_pieciu_z_dwudziestu(self) -> None:
        self.assertEqual(self.stan.zarejestruj(self.wydanie("5")), Decimal(15))

    def test_wydanie_calego_stanu(self) -> None:
        self.assertEqual(self.stan.zarejestruj(self.wydanie("20")), ZERO)

    def test_wydanie_ponad_stan_nie_zapisuje_operacji(self) -> None:
        with self.assertRaises(ValueError):
            self.stan.zarejestruj(self.wydanie("21"))
        self.assertEqual(self.stan.ilosc, Decimal(20))
        self.assertEqual(self.stan.operacje, (self.przyjecie,))

    def test_ilosci_niedodatnie_i_nieskonczone(self) -> None:
        for ilosc in ("0", "-1", "NaN", "Infinity"):
            with self.subTest(ilosc=ilosc), self.assertRaises(ValueError):
                self.stan.zarejestruj(self.wydanie(ilosc))
        self.assertEqual(self.stan.operacje, (self.przyjecie,))

    def test_ilosc_ulamkowa(self) -> None:
        self.assertEqual(self.stan.zarejestruj(self.wydanie("0.1")), Decimal("19.9"))

    def test_ponowienie_z_inna_strefa_tego_samego_czasu(self) -> None:
        wydanie = self.wydanie("5")
        self.stan.zarejestruj(wydanie)
        inna_strefa = timezone(GODZINA)
        powtorka = replace(wydanie, czas=wydanie.czas.astimezone(inna_strefa))
        self.assertEqual(self.stan.zarejestruj(powtorka), Decimal(15))
        self.assertEqual(self.stan.operacje, (self.przyjecie, wydanie))

    def test_konflikt_tresci_pod_tym_samym_id(self) -> None:
        wydanie = self.wydanie("5")
        self.stan.zarejestruj(wydanie)
        for inne in (self.wydanie("6"), replace(wydanie, autor_id="inny")):
            with self.subTest(operacja=inne), self.assertRaises(ValueError):
                self.stan.zarejestruj(inne)
        self.assertEqual(self.stan.ilosc, Decimal(15))
        self.assertEqual(self.stan.operacje, (self.przyjecie, wydanie))

    def test_rownolegle_ponowienia_operacji(self) -> None:
        wydanie = self.wydanie("5")
        with ThreadPoolExecutor(max_workers=8) as wykonawcy:
            wyniki = list(wykonawcy.map(self.stan.zarejestruj, [wydanie] * 30))
        self.assertEqual(wyniki, [Decimal(15)] * 30)
        self.assertEqual(self.stan.operacje, (self.przyjecie, wydanie))

    def test_czas_operacji_wymaga_strefy(self) -> None:
        with self.assertRaises(ValueError):
            replace(self.przyjecie, czas=TERMIN.replace(tzinfo=None))


class TransportTest(TestCase):
    def setUp(self) -> None:
        self.oddzial = Oddzial("o", "Oddział", Spolka("s", "Spółka"))
        self.p1 = PunktTrasy("p1", 1, ZERO, ZERO)
        self.p2 = PunktTrasy("p2", 2, ZERO, Decimal(5))
        self.trasa = Trasa("t", "Trasa", self.oddzial, (self.p2, self.p1))
        self.pojazd = Pojazd("v1", "WA 1234", self.oddzial)

    def zadanie(self, id: str, od: int, do: int) -> ZadanieTransportowe:
        return ZadanieTransportowe(id, self.trasa, TERMIN + od * GODZINA, TERMIN + do * GODZINA)

    def test_punkty_sa_uporzadkowane(self) -> None:
        self.assertEqual(self.trasa.punkty, (self.p1, self.p2))
        self.assertEqual(self.oddzial.trasy, (self.trasa,))
        self.assertEqual(self.oddzial.pojazdy, (self.pojazd,))

    def test_odrzucenie_niekompletnej_trasy(self) -> None:
        with self.assertRaises(ValueError):
            Trasa("inna", "Niekompletna", self.oddzial, (self.p1,))
        self.assertEqual(self.oddzial.trasy, (self.trasa,))

    def test_bledna_modyfikacja_zachowuje_trase(self) -> None:
        for bledna_kolejnosc in (1, 3):
            punkt = PunktTrasy("inny", bledna_kolejnosc, ZERO, ZERO)
            with self.subTest(kolejnosc=bledna_kolejnosc), self.assertRaises(ValueError):
                self.trasa.zmien_punkty((self.p1, punkt))
        self.assertEqual(self.trasa.punkty, (self.p1, self.p2))

    def test_zmiana_punktow_i_zwolnienie_starego_punktu(self) -> None:
        nowy = PunktTrasy("nowy", 2, ZERO, ZERO)
        self.trasa.zmien_punkty((self.p1, nowy))
        druga = Trasa("druga", "Druga", self.oddzial, (PunktTrasy("p3", 1, ZERO, ZERO), self.p2))
        self.assertEqual(self.trasa.punkty, (self.p1, nowy))
        self.assertIs(druga.punkty[1], self.p2)

    def test_punkt_moze_nalezec_do_jednej_trasy(self) -> None:
        with self.assertRaises(ValueError):
            Trasa("inna", "Inna", self.oddzial, (self.p1, self.p2))
        self.assertEqual(self.trasa.punkty, (self.p1, self.p2))

    def test_przydzial_spojny_po_obu_stronach(self) -> None:
        zadanie = self.zadanie("z1", 0, 1)
        self.assertIsNone(zadanie.pojazd)
        self.assertIs(zadanie.status, StatusZadania.PLANOWANE)
        self.pojazd.przydziel(zadanie)
        self.pojazd.przydziel(zadanie)
        self.assertIs(zadanie.pojazd, self.pojazd)
        self.assertEqual(self.pojazd.zadania, (zadanie,))

    def test_kolizja_terminow(self) -> None:
        pierwsze = self.zadanie("z1", 0, 2)
        drugie = self.zadanie("z2", 1, 3)
        self.pojazd.przydziel(pierwsze)
        with self.assertRaises(ValueError):
            self.pojazd.przydziel(drugie)
        self.assertIsNone(drugie.pojazd)
        self.assertEqual(self.pojazd.zadania, (pierwsze,))

    def test_styk_terminow_w_roznych_strefach(self) -> None:
        pierwsze = self.zadanie("z1", 0, 1)
        strefa = timezone(GODZINA)
        drugie = ZadanieTransportowe(
            "z2", self.trasa, pierwsze.do.astimezone(strefa), pierwsze.do + GODZINA
        )
        self.pojazd.przydziel(pierwsze)
        self.pojazd.przydziel(drugie)
        self.assertEqual(self.pojazd.zadania, (pierwsze, drugie))

    def test_wylaczony_pojazd_nie_otrzymuje_zadania(self) -> None:
        zadanie = self.zadanie("z1", 0, 1)
        self.pojazd.ustaw_dopuszczenie(False)
        self.assertFalse(self.pojazd.dostepny(zadanie.od, zadanie.do))
        with self.assertRaises(ValueError):
            self.pojazd.przydziel(zadanie)
        self.assertIsNone(zadanie.pojazd)
        self.assertEqual(self.pojazd.zadania, ())

    def test_zadanie_nie_moze_miec_dwoch_pojazdow(self) -> None:
        zadanie = self.zadanie("z1", 0, 1)
        drugi = Pojazd("v2", "WA 5678", self.oddzial)
        with ThreadPoolExecutor(max_workers=2) as wykonawcy:
            wyniki = [
                wykonawcy.submit(pojazd.przydziel, zadanie) for pojazd in (self.pojazd, drugi)
            ]
        self.assertEqual(sum(isinstance(wynik.exception(), ValueError) for wynik in wyniki), 1)
        self.assertEqual(self.pojazd.zadania + drugi.zadania, (zadanie,))
        self.assertIs(zadanie.pojazd, self.pojazd if self.pojazd.zadania else drugi)

    def test_zadanie_wymaga_poprawnego_przedzialu(self) -> None:
        for do in (TERMIN, TERMIN - GODZINA, (TERMIN + GODZINA).replace(tzinfo=None)):
            with self.subTest(do=do), self.assertRaises(ValueError):
                ZadanieTransportowe("z1", self.trasa, TERMIN, do)

    def test_zmiana_kierowcy_i_wspoldzielenie_kierowcy(self) -> None:
        drugi_pojazd = Pojazd("v2", "WA 5678", self.oddzial)
        pierwszy = Kierowca("k1", "Jan", "Nowak")
        drugi = Kierowca("k2", "Piotr", "Kowalski")
        self.assertIsNone(self.pojazd.kierowca)
        self.pojazd.przypisz_kierowce(pierwszy)
        drugi_pojazd.przypisz_kierowce(drugi)
        self.pojazd.przypisz_kierowce(drugi)
        self.assertIs(self.pojazd.kierowca, drugi_pojazd.kierowca)

    def test_urzadzenie_przypisane_do_najwyzej_jednego_pojazdu(self) -> None:
        drugi = Pojazd("v2", "WA 5678", self.oddzial)
        urzadzenie = UrzadzenieLokalizacyjne("u1", "SN1")
        self.pojazd.przypisz_urzadzenie(urzadzenie)
        with self.assertRaises(ValueError):
            drugi.przypisz_urzadzenie(urzadzenie)
        self.assertIsNone(drugi.urzadzenie)
        self.assertIs(urzadzenie.pojazd, self.pojazd)
        self.pojazd.przypisz_urzadzenie(UrzadzenieLokalizacyjne("u2", "SN2"))
        drugi.przypisz_urzadzenie(urzadzenie)
        self.assertIs(urzadzenie.pojazd, drugi)

    def test_brak_pozycji(self) -> None:
        self.assertIsNone(self.pojazd.ostatnia_pozycja())

    def test_spozniony_pomiar_nie_zastepuje_nowszego(self) -> None:
        nowsza = PozycjaPojazdu("p1", ZERO, ZERO, TERMIN, TERMIN + GODZINA)
        starsza = PozycjaPojazdu("p2", ZERO, ZERO, TERMIN - GODZINA, TERMIN + 2 * GODZINA)
        self.pojazd.odbierz_pozycje(nowsza)
        self.pojazd.odbierz_pozycje(starsza)
        self.assertIs(self.pojazd.ostatnia_pozycja(), nowsza)
        self.assertEqual(self.pojazd.pozycje, (nowsza, starsza))

    def test_wspolrzedne_graniczne_i_poza_zakresem(self) -> None:
        poprawna = PozycjaPojazdu("p1", Decimal(-90), Decimal(180), TERMIN, TERMIN)
        self.pojazd.odbierz_pozycje(poprawna)
        for szerokosc, dlugosc in ((91, 0), (0, -181), ("NaN", 1)):
            with self.subTest(szerokosc=szerokosc, dlugosc=dlugosc), self.assertRaises(ValueError):
                PozycjaPojazdu("p2", Decimal(szerokosc), Decimal(dlugosc), TERMIN, TERMIN)
        self.assertEqual(self.pojazd.pozycje, (poprawna,))

    def test_czas_odbioru_wymaga_strefy(self) -> None:
        with self.assertRaises(ValueError):
            PozycjaPojazdu("p1", ZERO, ZERO, TERMIN, TERMIN.replace(tzinfo=None))


class DostepTest(TestCase):
    def setUp(self) -> None:
        self.spolka = Spolka("s", "Spółka")
        self.oddzial = Oddzial("o", "Oddział", self.spolka)
        self.magazyn = Magazyn("m", "Magazyn", ZERO, ZERO, self.oddzial)
        self.zakres = ZakresDostepu("z", self.oddzial)
        self.konto = Uzytkownik("u", "login", Rola.MAGAZYNIER, zakresy=(self.zakres,))

    def test_zakres_nadrzedny_dziala_w_dol(self) -> None:
        self.assertTrue(self.konto.moze("wydanie", self.magazyn))
        self.assertFalse(self.konto.moze("wydanie", self.spolka))
        self.assertTrue(ZakresDostepu("z2", self.spolka).obejmuje(self.magazyn))
        self.assertFalse(ZakresDostepu("z3", self.magazyn).obejmuje(self.oddzial))

    def test_brak_dostepu_poza_zakresem(self) -> None:
        inny_oddzial = Oddzial("inny", "Inny", self.spolka)
        inny_magazyn = Magazyn("inny", "Inny", ZERO, ZERO, inny_oddzial)
        self.assertFalse(self.konto.moze("wydanie", inny_magazyn))
        self.assertFalse(self.konto.moze("wydanie"))

    def test_dezaktywacja_blokuje_dostep_do_calej_grupy(self) -> None:
        self.konto.ustaw_dostep(Rola.MAGAZYNIER, (), True)
        self.assertTrue(self.konto.moze("wydanie", self.magazyn))
        self.konto.dezaktywuj()
        self.assertFalse(self.konto.moze("wydanie", self.magazyn))

    def test_cala_grupa_nadal_ograniczona_rola(self) -> None:
        self.konto.ustaw_dostep(Rola.DYSPOZYTOR, (), True)
        self.assertTrue(self.konto.moze("odczyt_magazynu", self.magazyn))
        self.assertTrue(self.konto.moze("monitorowanie"))
        self.assertFalse(self.konto.moze("wydanie", self.magazyn))
        self.assertFalse(self.konto.moze("nieznana_akcja", self.magazyn))

    def test_nieudana_zmiana_zachowuje_stara_konfiguracje(self) -> None:
        def wadliwe_zakresy() -> Iterator[ZakresDostepu]:
            yield ZakresDostepu("z2", self.spolka)
            yield cast(ZakresDostepu, None)

        with self.assertRaises(ValueError):
            self.konto.ustaw_dostep(Rola.ADMINISTRATOR, wadliwe_zakresy(), True)
        self.assertIs(self.konto.rola, Rola.MAGAZYNIER)
        self.assertEqual(self.konto.zakresy, (self.zakres,))
        self.assertFalse(self.konto.cala_grupa)
        self.assertTrue(self.konto.moze("wydanie", self.magazyn))

    def test_zakres_wskazuje_dokladnie_jedna_jednostke(self) -> None:
        for jednostka in (None, (self.spolka, self.oddzial)):
            with self.subTest(jednostka=jednostka), self.assertRaises(ValueError):
                ZakresDostepu("z2", cast(Jednostka, jednostka))

    def test_zakres_ma_jednego_wlasciciela(self) -> None:
        inne = Uzytkownik("u2", "login2", Rola.ADMINISTRATOR)
        with self.assertRaises(ValueError):
            inne.ustaw_dostep(Rola.DYSPOZYTOR, (self.zakres,), True)
        self.assertIs(inne.rola, Rola.ADMINISTRATOR)
        self.assertEqual(inne.zakresy, ())
        self.assertTrue(self.konto.moze("wydanie", self.magazyn))
