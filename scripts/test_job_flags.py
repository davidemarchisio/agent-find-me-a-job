#!/usr/bin/env python3
"""Tests of the filters of the search (scripts/job_flags.py): each value comes from the settings.

The example person gives the values of Germany. A second personal folder, made in a
temporary place, gives another currency, another language and another pack: the same code
filters for it. Each employer, title and place of a test is invented or is public.

Run: python3 scripts/test_job_flags.py
"""
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_flags  # noqa: E402
import job_levels  # noqa: E402
import settings  # noqa: E402

PERSON = os.path.join(ROOT, "examples", "person-de")
TODAY = dt.date(2026, 12, 25)


def example(*parts):
    with open(os.path.join(PERSON, *parts), encoding="utf-8") as f:
        return json.load(f)


def make_person(case, profile=None, pack=None, name="de", files=(), add=None):
    """A personal folder in a temporary place: the profile and the pack of the example person with changes.

    profile is a dict of field names; a value None removes the field. pack is a new pack with these fields
    (None: the pack of the example person), and add puts fields into the pack. files are (path, text).
    The folder is removed after the test, and the settings read it until then."""
    folder = tempfile.mkdtemp()
    case.addCleanup(shutil.rmtree, folder)
    data = example("profile.json")
    data["regions"] = [name]
    for key, value in (profile or {}).items():
        node, names = data, key.split(".")
        for part in names[:-1]:
            node = node.setdefault(part, {})
        if value is None:
            node.pop(names[-1], None)
        else:
            node[names[-1]] = value
    region = {"format": settings.FORMAT, "countries": ["DE"], "country_names": ["Germany"]} if pack is not None \
        else example("region", "de", "region.json")
    region.update({**(pack or {}), **(add or {})})
    os.makedirs(os.path.join(folder, "region", name))
    os.makedirs(os.path.join(folder, "search"))
    for path, content in (("profile.json", data), ("computer.json", example("computer.json")),
                          (os.path.join("region", name, "region.json"), region)):
        with open(os.path.join(folder, path), "w", encoding="utf-8") as f:
            json.dump(content, f, ensure_ascii=False)
    for path, text in files:
        with open(os.path.join(folder, path), "w", encoding="utf-8") as f:
            f.write(text)
    patch = mock.patch.dict(os.environ, {settings.VARIABLE: folder})
    patch.start()
    case.addCleanup(patch.stop)
    return folder


class ExamplePerson(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: PERSON})
        patch.start()
        self.addCleanup(patch.stop)


class LowCompetition(ExamplePerson):
    def flagged(self, source="feed", language="English", **lead):
        lead = {"title": "Kommissionierer", "location": "Stuttgart", **lead}
        return job_flags.low_competition(lead, source, language, job_flags.load_aliases())

    def test_each_signal_alone_sets_the_flag(self):
        self.assertTrue(self.flagged(source="ats:musterlager"))
        self.assertTrue(self.flagged(location="Musterstadt, Germany"))
        self.assertTrue(self.flagged(language="German"))
        self.assertTrue(self.flagged(title=job_flags.load_aliases()["Lagerleitung"][0] + " (m/w/d)"))
        self.assertTrue(self.flagged(low_competition=True))

    def test_a_big_city_or_no_city_is_no_signal(self):
        for place in ("Stuttgart", "Stuttgart-Mitte", "Frankfurt am Main", "München", "München-Schwabing", "Munich, Bavaria",
                      "Remote", "Remote (Germany)", None, "", "Germany", "Deutschland", "Homeoffice", "bundesweit", "DACH"):
            self.assertFalse(self.flagged(location=place), place)

    def test_the_two_largest_cities_of_germany_are_big_cities_in_each_list(self):
        for parts in (("regions", "de", "region.json"), ("examples", "person-de", "region", "de", "region.json")):
            with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["big_cities"][:2], ["Berlin", "Hamburg"], parts)
        for place in ("Berlin", "Berlin-Mitte", "Berlin, Germany", "Hamburg", "Hamburg-Altona", "Hamburg, Deutschland"):
            self.assertFalse(self.flagged(location=place), place)

    def test_the_title_list_gives_the_unusual_titles(self):
        aliases = job_flags.load_aliases()
        self.assertEqual(sorted(aliases), sorted(example("search", "title-list.json")["tracks"]))
        self.assertTrue(job_flags.is_alias("LEITER LOGISTIK (m/w/d)", aliases))
        self.assertFalse(job_flags.is_alias("Leiterin Einkauf", aliases))
        self.assertFalse(job_flags.is_alias(None, aliases))

    def test_a_search_with_no_title_list_stops(self):
        make_person(self)
        with self.assertRaises(OSError):
            job_flags.load_aliases()

    def test_a_pack_with_no_big_city_and_no_language_gives_no_such_signal(self):
        make_person(self, pack={}, files=[(os.path.join("search", "title-list.json"), '{"format": 1, "tracks": {}}')])
        self.assertFalse(self.flagged(location="Musterstadt, Germany"))
        self.assertFalse(self.flagged(language="German"))
        self.assertTrue(self.flagged(source="ats:musterlager"))

    def test_another_country_has_its_own_big_cities_and_language(self):
        make_person(self, pack={"countries": ["BR"], "country_names": ["Brasil"], "big_cities": ["São Paulo", "Rio de Janeiro"],
                                "low_competition_languages": ["Portuguese"]}, name="br",
                    files=[(os.path.join("search", "title-list.json"), '{"format": 1, "tracks": {"A": ["Contador Pleno"]}}')])
        self.assertFalse(self.flagged(location="São Paulo, SP"))
        self.assertFalse(self.flagged(location="Brasil"))
        self.assertTrue(self.flagged(location="Cidade Exemplo, SP"))
        self.assertTrue(self.flagged(location="São Paulo", language="Portuguese"))
        self.assertFalse(self.flagged(location="São Paulo", language="German"))
        self.assertTrue(self.flagged(location="São Paulo", title="Contador Pleno"))


class Places(ExamplePerson):
    def test_a_foreign_place_with_no_name_of_the_pack_is_abroad(self):
        for place in ("London, United Kingdom", "Zürich", "zurich", "Wien, Österreich", "Remote - USA"):
            self.assertTrue(job_flags.foreign(place), place)
        for place in ("Musterstadt", "Stuttgart or London", "Germany / Austria", "München, Deutschland", "", None, "Parisstraße 3"):
            self.assertFalse(job_flags.foreign(place), place)

    def test_a_pack_with_no_list_drops_no_place(self):
        make_person(self, pack={})
        self.assertFalse(job_flags.foreign("London, United Kingdom"))


class Age(ExamplePerson):
    def test_an_ad_older_than_the_default_of_90_days_is_dropped(self):
        self.assertEqual(settings.DEFAULTS["profile.search.max_ad_days"], 90)
        self.assertFalse(job_flags.too_old(str(TODAY - dt.timedelta(90)), TODAY))
        self.assertTrue(job_flags.too_old(str(TODAY - dt.timedelta(91)), TODAY))
        self.assertTrue(job_flags.too_old(f"{TODAY - dt.timedelta(200)}T08:00:00Z", TODAY))

    def test_an_ad_with_no_date_stays(self):
        for posted in ("", None, "last week"):
            self.assertFalse(job_flags.too_old(posted, TODAY), posted)

    def test_the_user_changes_the_number_or_turns_the_limit_off(self):
        make_person(self)
        old = str(TODAY - dt.timedelta(40))
        self.assertFalse(job_flags.too_old(old, TODAY))
        settings.set("profile.search.max_ad_days", "30")
        self.assertTrue(job_flags.too_old(old, TODAY))
        settings.set("profile.search.max_ad_days", "0")
        self.assertFalse(job_flags.too_old(str(TODAY - dt.timedelta(4000)), TODAY))
        self.assertEqual(settings.check(), [])


# For each currency: the pack (None: the pack of the example person, with its words for the three periods), and a pay just under and just over the floor in each
# period. The three floors are one pay: 20 an hour, 40 hours a week, is 41,600 a year and about 3,467 a month.
FLOORS = {"hour": 20, "month": 3467, "year": 41600}
PAY = {
    "EUR": (None, {"hour": ("19,50 € pro Stunde", "20,50 € pro Stunde"),
                 "month": ("3.300 € brutto im Monat", "3.600 EUR monatlich"),
                 "year": ("38.000 – 41.000 € Jahresgehalt", "40.000 bis 45.000 € pro Jahr")}),
    "GBP": ({"countries": ["GB"], "country_names": ["United Kingdom"]},
            {"hour": ("£19.50 per hour", "£19.80 to £21.10 an hour"),
             "month": ("GBP 3,300 a month", "£3,600 monthly"),
             "year": ("£38,000 - £41,000 per annum", "£45k per year")}),
    "BRL": ({"countries": ["BR"], "country_names": ["Brasil"], "pay_hour_words": ["hora"],
             "pay_month_words": ["mês", "mensal"], "pay_year_words": ["ano", "anual"]},
            {"hour": ("R$ 19,50 por hora", "R$ 20,50 por hora"),
             "month": ("R$ 3.300,00 por mês", "R$ 3.600,00 mensal"),
             "year": ("R$ 38.000,00 por ano", "BRL 45.000 anual")}),
}


class PayFloor(unittest.TestCase):
    def test_a_floor_for_each_hour_month_and_year_in_three_currencies(self):
        for currency, (pack, texts) in PAY.items():
            for period, amount in FLOORS.items():
                make_person(self, {"targets.pay_floor": {"amount": amount, "currency": currency, "period": period}},
                            pack, name=currency.lower())
                self.assertEqual(settings.check(), [])
                for stated, (under, over) in texts.items():
                    with self.subTest(currency=currency, floor=period, stated=stated):
                        self.assertEqual(job_flags.pay_reason(under), "under the pay floor")
                        self.assertIsNone(job_flags.pay_reason(over))

    def test_the_parts_of_a_stated_pay(self):
        make_person(self)
        for text, pay in (("45.000 – 55.000 € pro Jahr", (55000, "EUR", "year")), ("£14.50 per hour", (14.5, "GBP", "hour")),
                          ("70k € p.a.", (70000, "EUR", "year")), ("USD 6,500.50 a month", (6500.5, "USD", "month")),
                          ("30 Tage Urlaub, 13 Gehälter, 41.000 € Jahresgehalt", (41000, "EUR", "year")),
                          ("45.000 €", None), ("gutes Gehalt pro Jahr", None), ("", None), (None, None),
                          ("20 € pro Stunde oder 3.400 € im Monat", None)):
            self.assertEqual(job_flags.stated_pay(text), pay, text)

    def test_a_pay_that_is_not_clear_is_not_compared(self):
        make_person(self)  # the floor of the example person: an amount in EUR for each year
        for text in ("£20,000 per year", "20.000 pro Jahr", "20.000 €", "nach Tarif", "", None):
            self.assertIsNone(job_flags.pay_reason(text), text)
        self.assertEqual(job_flags.pay_reason("20.000 € pro Jahr"), "under the pay floor")

    def test_an_unpaid_job_is_under_each_floor(self):
        make_person(self)
        for text in ("unbezahlt", "Ehrenamt, keine Vergütung", "This is an unpaid role", "pro bono"):
            self.assertEqual(job_flags.pay_reason(text), "unpaid", text)

    def test_with_no_floor_in_the_profile_no_pay_is_compared(self):
        make_person(self, {"targets.pay_floor": None})
        self.assertIsNone(job_flags.pay_reason("unbezahlt"))
        self.assertIsNone(job_flags.pay_reason("1 € pro Jahr"))

    def test_the_hours_of_a_week_are_a_value_of_the_user(self):
        make_person(self, {"targets.pay_floor": {"amount": 41600, "currency": "EUR", "period": "year"}})
        self.assertIsNone(job_flags.pay_reason("21 € pro Stunde"))
        settings.set("profile.search.hours_week", "30")
        self.assertEqual(job_flags.pay_reason("21 € pro Stunde"), "under the pay floor")


class Licence(unittest.TestCase):
    HARD = {"quote": "Staplerschein ist zwingend erforderlich", "why": "the profile names no such licence"}

    def test_the_profile_takes_the_licences_of_the_person(self):
        make_person(self)
        with self.assertRaises(settings.SettingsError):
            settings.get("profile.licences")
        settings.set("profile.licences", "Staplerschein, Gefahrgutschein ADR")
        self.assertEqual(settings.get("profile.licences"), ["Staplerschein", "Gefahrgutschein ADR"])
        self.assertEqual(settings.check(), [])
        with self.assertRaises(settings.SettingsError):
            settings.set("profile.licences", "[]")

    def test_a_hard_requirement_drops_the_job(self):
        make_person(self)
        self.assertEqual(job_flags.hard_requirement(self.HARD, False), ("dropped", "hard_req"))

    def test_a_requirement_with_a_licence_of_the_profile_goes_to_the_user(self):
        make_person(self, {"licences": ["Staplerschein"]})
        self.assertEqual(job_flags.hard_requirement(self.HARD, False), ("needs_check", "hard_req with a licence of the profile"))
        other = {"quote": "Approbation als Arzt", "why": "no such degree"}
        self.assertEqual(job_flags.hard_requirement(other, False), ("dropped", "hard_req"))
        part = {"quote": "Staplerscheinausbilder gesucht", "why": "x"}  # the licence name is a part of another word
        self.assertEqual(job_flags.hard_requirement(part, False), ("dropped", "hard_req"))

    def test_a_requirement_of_an_ad_that_instructs_the_model_goes_to_the_user(self):
        make_person(self)
        self.assertEqual(job_flags.hard_requirement(self.HARD, True), ("needs_check", "hard_req on a flagged ad"))


class Level(ExamplePerson):
    def test_the_level_of_a_title_is_the_level_of_the_profile(self):
        for title in ("Teamleiter Lager (m/w/d)", "Standortleiter", "Kommissionierer", None):
            self.assertEqual(job_flags.seniority(title), job_levels.level(title))
        self.assertEqual(job_flags.seniority("Standortleiter"), 3)


if __name__ == "__main__":
    unittest.main()
