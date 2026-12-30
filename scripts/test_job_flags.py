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

    def test_a_place_that_names_a_country_and_no_place_of_the_user_is_outside(self):
        make_person(self, profile={"places": ["Musterstadt", "Austria", "remote within the EU"]})  # the pack: Germany
        for place in ("Paris, France", "London, United Kingdom", "New York, USA", "Zürich, Schweiz", "Spain; Portugal; Poland"):
            self.assertEqual(job_flags.outside(place), place in ("London, United Kingdom", "New York, USA", "Zürich, Schweiz"), place)
        # the country of the pack, a place of the user, a country and a group that a place names, remote work, no known country
        for place in ("München, Deutschland", "Musterstadt", "Wien, Österreich", "Lisbon, Portugal", "Remote - USA",
                      "Berlin or London, United Kingdom", "Springfield", "", None):
            self.assertFalse(job_flags.outside(place), place)

    def test_with_no_places_of_the_user_and_for_a_pack_with_no_country_names_no_place_is_outside(self):
        make_person(self, profile={"places": None})
        self.assertFalse(job_flags.outside("Paris, France"))
        make_person(self, profile={"places": ["Springfield"]}, pack={"countries": ["US"]})
        self.assertEqual([job_flags.outside(place) for place in ("Austin, United States", "Toronto, Canada")], [False, True])
        # a part of a place that is also a name of another country names no country: the job stays
        for place in ("Sydney, New South Wales", "Boston, New England", "Holland, Michigan", "Cardiff, Wales"):
            self.assertFalse(job_flags.outside(place), place)
        make_person(self, profile={"places": ["DACH"]}, pack={"countries": ["DE"]})
        self.assertEqual([job_flags.outside(place) for place in ("Wien, Austria", "Basel, Switzerland", "Lyon, France")],
                         [False, False, True])


class SearchTowns(unittest.TestCase):
    def towns(self, places, **pack):
        make_person(self, {"places": places}, add={"city_names": {"Munich": "München"}, **pack})
        return job_flags.search_towns("de")

    def test_a_search_address_gets_each_town_of_the_user_one_time_with_its_local_name(self):
        self.assertEqual(self.towns(["Munich", "München", "remote", "Bad Tölz", "Remote EU"]), ["München", "Bad Tölz"])

    def test_with_a_whole_country_or_with_remote_work_only_there_is_no_town(self):
        for places in (["Munich", "Germany"], ["remote"], ["DACH"], []):
            self.assertEqual(self.towns(places), [], places)


class NotOpened(unittest.TestCase):
    def test_an_ad_of_an_excluded_level_or_of_another_country_is_not_opened(self):
        make_person(self, {"places": ["Stuttgart"], "targets.excluded_levels": [0], "targets.titles": ["Lagerleiter", "Mitarbeiter Zoll"],
                           "targets.levels": [{"level": 0, "words": ["Mitarbeiter", "Helfer"]}, {"level": 2, "words": ["Leiter"]}]})
        for title, place, closed in (("Helfer Lager (m/w/d)", "Stuttgart", True), ("Leiter Lager", "Lyon, France", True),
                                     ("Leiter Lager", "Ulm", False),  # a town around a town of the user can fit: the ad says it
                                     ("Leiter Lager", None, False), ("Fachkraft Lager", "", False),  # no level word, no place
                                     ("Helfer des Leiter Lager", "", False),  # the highest level counts
                                     ("Mitarbeiter Zoll", "Stuttgart", False),  # a title that the user wants wins
                                     ("Mitarbeiterin Lager", "Stuttgart", True), ("Mitarbeiterin Zoll", "Stuttgart", False)):  # in each form
            self.assertEqual(job_flags.not_opened(title, place), closed, title)


class Age(ExamplePerson):
    def test_the_default_is_no_age_limit_and_an_old_ad_stays(self):
        self.assertEqual(settings.DEFAULTS["profile.search.max_ad_days"], 0)
        for days in (91, 200, 4000):
            self.assertFalse(job_flags.too_old(str(TODAY - dt.timedelta(days)), TODAY), days)

    def test_an_ad_older_than_the_number_of_the_user_is_dropped(self):
        make_person(self)
        settings.set("profile.search.max_ad_days", "90")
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


# For each currency: the pack (None: the pack of the example person), and a pay under and over the floor in each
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
    "BRL": ({"countries": ["BR"], "country_names": ["Brasil"]},
            {"hour": ("R$ 19,50 por hora", "R$ 20,50 por hora"),
             "month": ("R$ 3.300,00 por mês", "R$ 3.600,00 mensal"),
             "year": ("R$ 38.000,00 por ano", "BRL 45.000 anual")}),
}


class PayFloor(unittest.TestCase):
    def test_no_stated_amount_is_dropped_by_code_in_three_currencies(self):
        """A pay under the floor and a pay over it get the same answer: the scorer judges each amount."""
        for currency, (pack, texts) in PAY.items():
            for period, amount in FLOORS.items():
                make_person(self, {"targets.pay_floor": {"amount": amount, "currency": currency, "period": period}},
                            pack, name=currency.lower())
                self.assertEqual(settings.check(), [])
                for stated, (under, over) in texts.items():
                    with self.subTest(currency=currency, floor=period, stated=stated):
                        self.assertIsNone(job_flags.pay_reason(under))
                        self.assertIsNone(job_flags.pay_reason(over))

    def test_the_code_reads_no_amount_and_holds_no_comparison(self):
        make_person(self)  # the floor of the example person: an amount in EUR for each year
        for text in ("20.000 € pro Jahr", "1 € pro Jahr", "£20,000 per year", "20.000 pro Jahr", "nach Tarif", "", None):
            self.assertIsNone(job_flags.pay_reason(text), text)
        for name in ("stated_pay", "_amount", "_year"):
            self.assertFalse(hasattr(job_flags, name), name)
        self.assertNotIn("profile.search.hours_week", settings.FIELDS)

    def test_an_unpaid_job_is_under_each_floor(self):
        make_person(self)
        for text in ("unbezahlt", "Ehrenamt, keine Vergütung", "This is an unpaid role", "pro bono"):
            self.assertEqual(job_flags.pay_reason(text), "unpaid", text)

    def test_with_no_floor_in_the_profile_an_unpaid_job_stays(self):
        make_person(self, {"targets.pay_floor": None})
        self.assertIsNone(job_flags.pay_reason("unbezahlt"))
        self.assertIsNone(job_flags.pay_reason("1 € pro Jahr"))


def shipped(pack):
    with open(os.path.join(ROOT, "regions", pack, "region.json"), encoding="utf-8") as f:
        return json.load(f)


class Reserved(unittest.TestCase):
    """An ad that can be for people of a protected category only."""
    ITALY = ("Azienda di logistica ricerca categorie protette per il magazzino.",
             "L'annuncio è riservato alle categorie protette.",
             "Cerchiamo due addetti iscritti alle liste L. 68/99.",
             "Operational logistics specialist L. 68/99",
             "Offerta rivolta a persone appartenenti alle categorie protette ai sensi della Legge n. 68 del 12 marzo 1999.",
             "Ricerca rivolta a candidati ambosessi (L. 903/77) appartenenti alle categorie protette.",
             "L'annuncio è rivolto a entrambi i sessi ed è riservato agli iscritti alle liste L. 68/99.",
             "L'appartenenza alle categorie protette è un titolo preferenziale.",  # not clear: a flag in Italy
             "Ricerca addetti entrambi i sessi e iscritti alle categorie protette.",
             "This role is for candidates of the protected categories (Law 68/99).")
    ITALY_OPEN = ("Candidature aperte anche a categorie protette.",
                  "L'annuncio è rivolto a entrambi i sessi, ai sensi della L. 903/77 e della L. 125/91, e nel rispetto della L. 68/99.",
                  "Valutiamo anche candidature di persone appartenenti alle categorie protette (L. 68/99).",
                  "L'offerta non è riservata alle categorie protette.",
                  "Applications are open to everyone, including protected categories.",
                  "Gestione del magazzino, 68 colli l'ora e 99 clienti.")
    GERMANY = ("Die Stelle ist ausschließlich für schwerbehinderte Menschen ausgeschrieben.",
               "Diese Ausschreibung richtet sich nur an Menschen mit anerkannter Schwerbehinderung.",
               "Der Arbeitsplatz ist schwerbehinderten und ihnen gleichgestellten Menschen vorbehalten.",
               "Eine anerkannte Schwerbehinderung (GdB 50) ist zwingende Voraussetzung.",
               "Voraussetzung ist eine anerkannte Schwerbehinderung.",
               "Die Stelle ist nur für schwerbehinderte Menschen, keine Schichtarbeit.",
               "Die Stelle ist nur für schwerbehinderte Menschen mit Nachweis.",
               "Eine Schwerbehinderung ist zwingende Voraussetzung; ein Nachweis ist erforderlich.",
               "Eine anerkannte Schwerbehinderung ist Voraussetzung, bitte fügen Sie den Nachweis bei.")
    GERMANY_OPEN = ("Schwerbehinderte Bewerber werden bei gleicher Eignung bevorzugt.",
                    "Menschen mit Schwerbehinderung werden bei Erfüllung der Voraussetzungen bevorzugt berücksichtigt.",
                    "Eine Schwerbehinderung ist keine Voraussetzung.",
                    "Die Stelle ist nicht nur für schwerbehinderte Menschen ausgeschrieben.",
                    "Die Stelle ist nicht ausschliesslich für schwerbehinderte Menschen ausgeschrieben.",
                    "Wir freuen uns über Bewerbungen von Menschen mit Behinderung.",
                    "Der Arbeitsplatz ist nur eingeschränkt für Menschen mit Behinderung geeignet.",
                    "Zur Berücksichtigung der Schwerbehinderung ist ein Nachweis erforderlich.",
                    "Ein Nachweis über die Schwerbehinderung ist erforderlich.",
                    "Die Stelle ist auch für schwerbehinderte Menschen geeignet.")

    def test_italy_flags_each_ad_that_is_not_clearly_open_to_all(self):
        make_person(self, pack=shipped("it"), name="it")
        self.assertEqual(settings.check(), [])
        for text in self.ITALY:
            self.assertEqual(job_flags.reserved(f"Lavoro a Borgo Esempio.\n{text}\nContratto a termine."), text)
        for text in self.ITALY_OPEN:
            self.assertIsNone(job_flags.reserved(f"Lavoro a Borgo Esempio.\n{text}\nContratto a termine."), text)
        self.assertIsNone(job_flags.reserved(None))

    def test_germany_flags_only_an_ad_with_the_disability_as_a_condition(self):
        make_person(self)
        for text in self.GERMANY:
            self.assertEqual(job_flags.reserved(f"Lagerleitung in Musterstadt. {text} Wir freuen uns auf Sie."), text)
        for text in self.GERMANY_OPEN:
            self.assertIsNone(job_flags.reserved(f"Lagerleitung in Musterstadt. {text} Wir freuen uns auf Sie."), text)

    def test_a_few_words_of_such_a_sentence_are_about_it_and_the_rest_of_the_ad_is_not(self):
        make_person(self)
        ad = f"Lagerleitung in Musterstadt. {self.GERMANY[0]} Ein Staplerschein ist Pflicht. {self.GERMANY_OPEN[0]}"
        for quote in ("schwerbehinderte Menschen", "SCHWERBEHINDERTE  Menschen ausgeschrieben", self.GERMANY[0]):
            self.assertTrue(job_flags.about_reserved(quote, ad), quote)
        for quote in ("Ein Staplerschein ist Pflicht", "Schwerbehinderte Bewerber", "not in the ad", ""):
            self.assertFalse(job_flags.about_reserved(quote, ad), quote)

    def test_an_older_copy_of_a_pack_has_the_phrases_of_the_shipped_one_and_an_own_pack_has_none(self):
        old = {name: value for name, value in shipped("it").items() if name != "reserved_phrases"}
        make_person(self, pack=old, name="it")
        self.assertEqual(job_flags.reserved(self.ITALY[0]), self.ITALY[0])
        make_person(self, pack=old, name="own")
        self.assertIsNone(job_flags.reserved(self.ITALY[0]))
        make_person(self, pack={**old, "reserved_phrases": {"reserved": ["(", "nur für uns"]}}, name="it")
        self.assertIsNone(job_flags.reserved(self.ITALY[0]))  # the copy of the user wins, and a wrong phrase stops nothing
        self.assertEqual(job_flags.reserved("Nur für uns."), "Nur für uns.")

    def test_a_long_sentence_is_cut_around_its_phrase(self):
        make_person(self, pack=shipped("it"), name="it")
        said = job_flags.reserved("Cerchiamo " + "un addetto con esperienza " * 20 + "iscritto alle categorie protette")
        self.assertLessEqual(len(said), job_flags.QUOTE_MAX)
        self.assertTrue(said.endswith("iscritto alle categorie protette"), said)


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
