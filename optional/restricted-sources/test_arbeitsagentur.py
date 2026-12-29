#!/usr/bin/env python3
"""Tests of the reader arbeitsagentur.py: the search of the job board and the ad text of one job.

No test opens an address: each answer of the site is invented here, in the form of the
answers that the reader knows. No ad, company or person is real. The folder of the user is a
temporary folder.

Run: python3 optional/restricted-sources/test_arbeitsagentur.py
"""
import base64
import contextlib
import datetime
import glob
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "scripts")]
sys.dont_write_bytecode = True
import arbeitsagentur  # noqa: E402
import conditions  # noqa: E402
import job_fetch  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402
import setup_sources  # noqa: E402
import sources  # noqa: E402

TODAY = datetime.date(2030, 6, 30)
TITLES = ["Lagerleiter", "Teamleiter Lager"]
VIEW = arbeitsagentur.SITE + "10000-4001-S"
OTHER_BOARD = "https://jobs.other.example/ad/4004?from=agency"


def job(number, title, company, **more):
    return {"referenznummer": number, "stellenangebotsTitel": title, "firma": company, "datumErsteVeroeffentlichung": "2030-06-28",
            "stellenlokationen": [{"adresse": {"ort": "Musterstadt", "land": "Deutschland"}}], **more}


def listing(*jobs, total=None):
    """One answer of the search. total: the count of all jobs that the site names."""
    return (200, json.dumps({"ergebnisliste": list(jobs), "maxErgebnisse": len(jobs) if total is None else total}).encode())


def full(first, total=None):
    """One full page of the search: ROWS jobs, with the numbers from first on."""
    jobs = [job("10000-%d-S" % number, "Lagerleiter", "Kranwerk") for number in range(first, first + arbeitsagentur.ROWS)]
    answer = {"ergebnisliste": jobs, **({} if total is None else {"maxErgebnisse": total})}
    return (200, json.dumps(answer).encode())


FIRST = listing(job("10000-4001-S", "Lagerleiter (m/w/d)", "Kranwerk"),
                job("10000-4002-S", "Buchhalter", "Nordhafen Umschlag Betrieb"),
                job("no number!", "Lagerleiter", "No job page"),
                job("10000-4005-S", "Lagerleiter", ""), "no job")
SECOND = listing(job("10000-4001-S", "Lagerleiter (m/w/d)", "Kranwerk"),
                 job("10000-4004-S", "Teamleiter Lager", "Nordhafen Umschlag Betrieb", externeURL=OTHER_BOARD,
                     stellenlokationen=[]))
AD = (200, json.dumps({"referenznummer": "10000-4001-S", "stellenangebotsTitel": "Lagerleiter (m/w/d)",
                       "stellenangebotsBeschreibung": "Sie leiten das Lager in Musterstadt.\nSchicht & Team <8 Personen>.",
                       "arbeitgeberKundennummerHash": "invented-hash", "firma": "Kranwerk",
                       "angebotskontakt": {"telefon": "invented-phone", "email": "invented-mail"}}).encode())


def entry(on=True):
    with open(os.path.join(HERE, "entries", "arbeitsagentur.json"), encoding="utf-8") as f:
        source = {"country": "DE", **json.load(f)["entry"]}
    if on:
        sources.switch(source, arbeitsagentur.READER, True)
    return source


def site(*answers):
    """A site with fixed answers, one for each request: (status, body). It keeps each request."""
    left, asked = list(answers), []

    def get(url, headers):
        asked.append((url, headers))
        answer = left.pop(0) if left else AD
        if isinstance(answer, Exception):
            raise answer
        return answer

    get.asked = asked
    return get


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: folder.name})
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop(robots.LOG, None)
        self.items, self.waits = [entry()], []

    def more(self, get):
        return {"get": get, "sleep": self.waits.append, "clock": lambda: 100.0}

    def search(self, get, titles=TITLES, **values):
        return arbeitsagentur.search(self.items, titles, 3, **{**self.more(get), **values})


class Search(Case):
    def test_the_search_gives_the_jobs_that_pass_the_title_filter(self):
        status, error, leads = self.search(site(FIRST, SECOND))
        self.assertEqual((status, error), ("ok", ""))
        self.assertEqual(leads, [
            {"company": "Kranwerk", "title": "Lagerleiter (m/w/d)", "location": "Musterstadt", "url": VIEW,
             "posted": "2030-06-28", "jd": None},
            {"company": "Nordhafen Umschlag Betrieb", "title": "Teamleiter Lager", "location": "", "url": OTHER_BOARD,
             "posted": "2030-06-28", "jd": None}])  # an ad of another job board: the link goes there

    def test_one_request_for_each_title_with_a_short_page_and_none_for_an_ad_text(self):
        get = site(FIRST, SECOND)
        self.search(get)
        asked = [url for url, _ in get.asked]
        self.assertEqual([url.split("?")[0] for url in asked], [arbeitsagentur.SEARCH] * 2)
        self.assertTrue(asked[1].endswith("?was=Teamleiter+Lager&veroeffentlichtseit=3&angebotsart=1&size=100&page=1"), asked[1])

    def test_a_full_page_is_followed_by_the_next_page_until_the_total_is_reached(self):
        get = site(full(1000, total=250), full(2000, total=250), listing(job("10000-3000-S", "Lagerleiter", "Kranwerk"), total=250))
        status, _, leads = self.search(get, titles=TITLES[:1])
        self.assertEqual((status, len(leads)), ("ok", 201))
        self.assertEqual([url.rsplit("&", 1)[1] for url, _ in get.asked], ["page=1", "page=2", "page=3"])
        get = site(full(1000, total=200), full(2000, total=200))  # the total is reached with page 2: no page 3
        self.assertEqual(len(self.search(get, titles=TITLES[:1])[2]), 200)
        self.assertEqual(len(get.asked), 2)

    def test_with_no_total_the_pages_end_at_a_short_page_or_at_the_page_limit(self):
        get = site(full(1000), listing())
        self.assertEqual((self.search(get, titles=TITLES[:1])[0], len(get.asked)), ("ok", 2))
        get = site(*(full(number * 1000) for number in range(1, 20)))
        status, _, leads = self.search(get, titles=TITLES[:1])
        self.assertEqual((status, len(get.asked), len(leads)), ("ok", arbeitsagentur.MAX_PAGES, arbeitsagentur.MAX_PAGES * arbeitsagentur.ROWS))
        self.assertEqual((arbeitsagentur.ROWS, arbeitsagentur.MAX_PAGES), (100, 10))

    def test_the_search_asks_for_no_more_days_than_the_site_takes(self):
        get = site(FIRST)
        arbeitsagentur.search(self.items, TITLES[:1], 365, **self.more(get))
        self.assertIn("veroeffentlichtseit=100&", get.asked[0][0])

    def test_two_requests_are_the_pause_of_this_source_apart(self):
        get = site(FIRST, SECOND)
        self.search(get)
        self.assertEqual(self.waits, [0.3])  # between the first request and the second
        self.assertEqual((arbeitsagentur.PAUSE, conditions.LEAST[arbeitsagentur.SOURCE]), (0.3, 0.3))

    def test_the_reader_cannot_ask_for_a_shorter_wait_and_it_waits_only_the_rest(self):
        get, clock = site(FIRST, SECOND), iter((50.0, 50.125, 51.0))  # after request 1, before request 2, after request 2
        self.search(get, wait=0.05, clock=lambda: next(clock))
        self.assertEqual(len(self.waits), 1)
        self.assertAlmostEqual(self.waits[0], 0.175)  # 0.125 second passed: the rest of the pause

    def test_each_request_carries_the_one_client_name_and_the_public_name_of_the_web_app_and_no_cookie(self):
        get = site(FIRST, SECOND)
        self.search(get)
        for _, headers in get.asked:
            self.assertEqual(headers, {"X-API-Key": "jobboerse-jobsuche", "Accept": "application/json",
                                       robots.HEADER: robots.USER_AGENT})

    def test_the_skip_words_of_the_user_hold(self):
        get = site(FIRST)
        status, _, leads = self.search(get, titles=TITLES[:1], skip=["m/w/d"])
        self.assertEqual((status, leads, len(get.asked)), ("ok", [], 1))

    def test_a_search_has_no_limit_of_the_day_and_keeps_no_record(self):
        self.search(site(FIRST, SECOND))
        get = site(FIRST, SECOND)
        status, _, leads = self.search(get)  # the same day: the site is asked again
        self.assertEqual((status, len(leads), len(get.asked)), ("ok", 2, 2))
        self.assertFalse(os.path.exists(conditions._record()))

    def test_a_reader_that_is_off_makes_no_request(self):
        self.items = [entry(on=False)]
        get = site(FIRST)
        self.assertEqual(self.search(get)[::2], ("off", []))
        self.assertEqual(get.asked, [])
        self.items = [entry()]
        self.assertEqual(self.search(get)[0], "ok")

    def test_an_error_gets_one_more_try_and_the_search_goes_on(self):
        for error in ((500, b""), (403, b""), urllib.error.URLError("the connection was lost")):
            with self.subTest(error=error):
                self.setUp()
                get = site(error, FIRST, SECOND)
                status, _, leads = self.search(get)
                self.assertEqual((status, len(leads), len(get.asked)), ("ok", 2, 3))
                self.assertEqual(self.waits, [job_fetch.RETRY_PAUSE, arbeitsagentur.PAUSE])
                self.assertEqual(get.asked[0], get.asked[1])  # the same address, the same client name

    def test_an_error_two_times_ends_the_search_and_keeps_the_leads_before_it(self):
        lost = urllib.error.URLError("the connection was lost")
        for answers, error in ((((500, b""), (500, b"")), "status 500"), ((lost, lost), "URLError")):
            with self.subTest(error=error):
                self.setUp()
                get = site(FIRST, *answers, SECOND)
                status, said, leads = self.search(get)
                self.assertEqual((status, said, [lead["url"] for lead in leads]), ("failed", error, [VIEW]))
                self.assertEqual(len(get.asked), 3)  # the first title, the second title two times, and no more
                self.assertEqual(self.search(site(FIRST, SECOND))[0], "ok")  # the next search asks again

    def test_an_answer_that_is_no_list_fails_with_no_second_request(self):
        get = site((200, b"<html>"))
        self.assertEqual(self.search(get)[:2], ("failed", "JSONDecodeError"))
        self.assertEqual(len(get.asked), 1)

    def test_an_answer_with_no_job_is_an_empty_list(self):
        for body in (b"{}", b"[]", b'{"ergebnisliste": null}'):
            self.assertEqual(list(arbeitsagentur.rows(body)), [])


class Block(Case):
    def test_a_refusal_ends_the_search_of_this_run_only(self):
        for answers in (((403, b""), (403, b"")), ((401, b""), (401, b"")), ((200, b"<p>Verify you are human</p>"),)):
            with self.subTest(answers=answers):
                self.setUp()
                get = site(FIRST, *answers)
                status, error, leads = self.search(get)
                self.assertEqual(status, "blocked")
                self.assertIn("the site refused the request", error)
                self.assertEqual(len(get.asked), 1 + len(answers))  # the reader ends its search itself: the door stays open
                self.assertEqual([lead["url"] for lead in leads], [VIEW])  # the lead that was found before stays
                self.assertFalse(os.path.exists(conditions._record()))  # nothing is kept for the day
                again = site(FIRST, SECOND)
                self.assertEqual(self.search(again)[0], "ok")  # the next search of the same day asks the site
                self.assertEqual(arbeitsagentur.page(self.items, VIEW, **self.more(again))[0], 200)  # and so does an ad text
                self.assertEqual(len(again.asked), 3)

    def test_a_refusal_at_the_ad_text_does_not_stop_the_next_search(self):
        get = site((403, b""), (403, b""))
        with self.assertRaises(conditions.Blocked):
            arbeitsagentur.page(self.items, VIEW, **self.more(get))
        self.assertEqual(len(get.asked), 2)  # the one more try
        self.assertEqual(self.search(site(FIRST, SECOND))[0], "ok")

    def test_the_file_of_this_reader_names_no_second_reader_and_one_key_and_the_door_makes_the_new_try(self):
        with open(os.path.join(HERE, "arbeitsagentur.py"), encoding="utf-8") as f:
            text = f.read()
        for word in ("retry", "prox", "cookie", "password", "token", "bearer", "oauth", "client_secret"):
            self.assertNotIn(word, text.lower())
        self.assertNotIn("urllib.request", text)  # each request goes through a door of the conditions
        self.assertEqual(text.count('"X-API-Key"'), 1)
        self.assertEqual({name.lower() for name in arbeitsagentur.CLIENT}, {"x-api-key", "accept"})


class Page(Case):
    def test_the_ad_of_one_job_is_one_request(self):
        get = site(AD)
        status, text = arbeitsagentur.page(self.items, VIEW, **self.more(get))
        self.assertEqual((status, text),
                         (200, "<p>Sie leiten das Lager in Musterstadt.<br>\nSchicht &amp; Team &lt;8 Personen&gt;.</p>"))
        self.assertEqual([url for url, _ in get.asked],
                         [arbeitsagentur.DETAIL + base64.b64encode(b"10000-4001-S").decode()])

    def test_the_number_of_a_job_is_sent_in_base64_as_it_is(self):
        get = site(AD)
        arbeitsagentur.page(self.items, arbeitsagentur.SITE + "10000-4001", **self.more(get))
        self.assertEqual(get.asked[0][0], arbeitsagentur.DETAIL + "MTAwMDAtNDAwMQ==")

    def test_no_other_field_of_the_answer_is_taken(self):
        _, text = arbeitsagentur.page(self.items, VIEW, **self.more(site(AD)))
        for value in ("invented-phone", "invented-mail", "invented-hash", "Kranwerk"):
            self.assertNotIn(value, text)

    def test_an_answer_with_no_ad_text_gives_an_empty_text(self):
        for body in (b"{}", b"[]", b'{"stellenangebotsBeschreibung": null}', b'{"stellenangebotsBeschreibung": " "}'):
            self.assertEqual(arbeitsagentur.page(self.items, VIEW, **self.more(site((200, body)))), (200, ""))

    def test_an_ad_that_is_gone_gives_its_status(self):
        get = site((404, b"{}"))
        self.assertEqual(arbeitsagentur.page(self.items, VIEW + "/", **self.more(get)), (404, ""))
        self.assertEqual(arbeitsagentur.page(self.items, VIEW.replace("www.", ""), **self.more(get))[0], 200)  # no block

    def test_each_other_address_is_refused_with_no_request(self):
        get = site()
        for url in ("https://www.arbeitsagentur.de/jobsuche/", "https://www.arbeitsagentur.de/jobsuche/jobdetail/a/b",
                    "https://www.arbeitsagentur.de/jobsuche/jobdetail/a%2Fb", "https://www.arbeitsagentur.de/profil/10000-4001-S",
                    "https://www.arbeitsagentur.other.example/jobsuche/jobdetail/10000-4001-S",
                    "https://jobs.other.example/jobsuche/jobdetail/10000-4001-S", OTHER_BOARD,
                    "ftp://www.arbeitsagentur.de/jobsuche/jobdetail/10000-4001-S", ""):
            with self.subTest(url=url), self.assertRaises(conditions.Refused):
                arbeitsagentur.page(self.items, url, **self.more(get))
        self.items = [entry(on=False)]
        with self.assertRaises(conditions.Refused):
            arbeitsagentur.page(self.items, VIEW, **self.more(get))
        self.assertEqual(get.asked, [])


class Switch(Case):
    """The switch opens the host of the search interface for this script only."""

    ADDRESSES = (arbeitsagentur.SEARCH, arbeitsagentur.DETAIL + "x", VIEW, "https://www.arbeitsagentur.de/jobsuche/")

    def test_the_site_stays_closed_for_the_page_reader_when_the_switch_is_on(self):
        asked = []
        check = job_fetch.make_check(self.items, get=lambda url: asked.append(url) or (200, b""),
                                     resolve=lambda host, port: [(0, 0, 0, "", ("93.184.216.34", port))],
                                     readers={"crawl4ai": lambda url: asked.append(url) or (200, url, "")})
        for url in self.ADDRESSES:
            with self.subTest(url=url):
                self.assertFalse(sources.may_open(self.items, url, "pages"))
                for read in (check, check.read):
                    with self.assertRaises(PermissionError):
                        read(url)
        self.assertEqual(asked, [])  # no request, also not for the robots.txt

    def test_the_site_stays_closed_for_the_agents_in_a_browser_when_the_switch_is_on(self):
        for url in self.ADDRESSES:
            for reader in ("browser", "alert", "connector", "hand"):
                self.assertFalse(sources.may_open(self.items, url, reader), (url, reader))
        with self.assertRaises(conditions.Refused):
            conditions.door(self.items, arbeitsagentur.SOURCE, "browser")
        self.assertTrue(sources.may_open(self.items, self.ADDRESSES[0], arbeitsagentur.READER))

    def test_the_website_of_the_agency_gets_no_request_from_this_reader(self):
        get = site(FIRST, SECOND, AD)
        self.search(get)
        arbeitsagentur.page(self.items, VIEW, **self.more(get))
        self.assertEqual({url.split("/")[2] for url, _ in get.asked}, {"rest.arbeitsagentur.de"})
        with self.assertRaises(conditions.Refused):  # the door itself refuses the host of the website
            conditions.door(self.items, arbeitsagentur.SOURCE, arbeitsagentur.READER, **self.more(get))(VIEW)

    def test_the_entry_is_off_and_forbidden_and_the_switch_does_not_change_the_state(self):
        off, on = entry(on=False)["status"]["api"], self.items[0]["status"]["api"]
        self.assertEqual((sources.on(off), off["state"], sources.on(on), on["state"]), (False, "forbidden", True, "forbidden"))
        self.assertEqual(sources.shown(on, TODAY).split(", ")[:2], ["forbidden", "switched on by the user"])
        self.assertFalse(sources.allowed_access(on))  # so it never counts as a local source with allowed access


class Pack(unittest.TestCase):
    """The entry of this reader is a file of this folder, for the Germany pack."""

    def test_the_entry_is_for_the_germany_pack_only_and_it_is_on_by_default(self):
        with open(os.path.join(HERE, "entries", "arbeitsagentur.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual((data["source"], data["packs"], data["default"]), ("arbeitsagentur", ["de"], True))
        self.assertEqual(data["entry"]["address"], arbeitsagentur.SEARCH)

    def test_no_pack_of_the_repo_holds_an_entry_for_this_reader(self):
        packs = [path for place in (("regions", "*"), ("examples", "*", "region", "*"))
                 for path in glob.glob(os.path.join(ROOT, *place, "sources.json"))]
        for path in packs:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            for source in data.get("sources", []):
                host = sources._host(source.get("address")) or ""
                self.assertNotEqual(host, "rest.arbeitsagentur.de", path)
                if "arbeitsagentur" in host.split("."):  # the search by hand: no reader of the system, no status
                    self.assertEqual((source["reader"], source["status"]), ("hand", {}), path)
        self.assertIn(os.path.join(ROOT, "regions", "de", "sources.json"), packs)

    def test_setup_shows_the_reader_for_the_germany_pack_with_the_fixed_text_and_the_default(self):
        with mock.patch.object(setup_sources.sources, "load", return_value=[]), \
                mock.patch.object(setup_sources, "_optional", return_value=["DE"]):  # the countries of the pack
            shown = {pack: [s for s in setup_sources.optional(pack)["switches"] if s["source"] == "arbeitsagentur"]
                     for pack in ("de", "uk")}
        with open(os.path.join(HERE, "texts.json"), encoding="utf-8") as f:
            text = json.load(f)["sources"]["arbeitsagentur"]["text"]
        self.assertEqual([(s["reader"], s["on"], s["default"], s["text"]) for s in shown["de"]], [("api", False, True, text)])
        self.assertEqual(shown["uk"], [])


class Command(Case):
    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = arbeitsagentur.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_the_search_prints_one_status_line_and_one_line_for_each_job(self):
        lead = {"company": "Kranwerk", "title": "Lagerleiter", "location": "", "url": VIEW, "posted": None, "jd": None}
        with mock.patch.object(arbeitsagentur.sources, "load", return_value=self.items), \
                mock.patch.object(arbeitsagentur.time, "sleep") as sleep, \
                mock.patch.object(arbeitsagentur, "search", return_value=("ok", "", [lead])) as search:
            code, out, _ = self.run_main("search", "de", "3")
        self.assertEqual((code, [json.loads(line) for line in out.splitlines()]), (0, [{"status": "ok", "error": ""}, lead]))
        self.assertEqual(search.call_args.args[2], 3)
        self.assertEqual(sleep.call_args_list, [mock.call(arbeitsagentur.PAUSE)])  # the wait before the next call of the file

    def test_the_test_of_setup_is_one_request_for_the_first_title_and_few_jobs(self):
        asked = []

        def get(url, headers):
            asked.append(url)
            return 200, json.dumps({"ergebnisliste": [{}] * conditions.TEST_JOBS, "maxErgebnisse": 500}).encode()
        self.assertEqual(arbeitsagentur.search(self.items, ["Lagerleiter", "Teamleiter"], 8, small=True, get=get,
                                               sleep=lambda seconds: None)[0], "ok")
        self.assertEqual(len(asked), 1)
        self.assertIn(f"was=Lagerleiter&veroeffentlichtseit=8&angebotsart=1&size={conditions.TEST_JOBS}&page=1", asked[0])

    def test_the_ad_text_prints_the_page_and_waits_before_the_next_call(self):
        with mock.patch.object(arbeitsagentur.sources, "load_all", return_value=self.items), \
                mock.patch.object(arbeitsagentur.time, "sleep") as sleep:
            with mock.patch.object(arbeitsagentur, "page", return_value=(404, "")):
                self.assertEqual(self.run_main("page", VIEW)[:2], (0, '{"status": 404, "text": ""}\n'))
            with mock.patch.object(arbeitsagentur, "page", side_effect=conditions.Blocked("stopped")):
                self.assertEqual(self.run_main("page", VIEW)[0], 3)
            with mock.patch.object(arbeitsagentur, "page", side_effect=conditions.Refused("no")):
                self.assertEqual(self.run_main("page", VIEW)[0], 3)
            for error in (ValueError("no JSON"), PermissionError("a file of this computer")):
                with mock.patch.object(arbeitsagentur, "page", side_effect=error):
                    self.assertEqual(self.run_main("page", VIEW)[0], 1)
        self.assertEqual(sleep.call_args_list, [mock.call(arbeitsagentur.PAUSE)] * 5)

    def test_a_wrong_call_prints_the_help_and_makes_no_request(self):
        for args in ((), ("search", "de"), ("search", "de", "0"), ("page",), ("other", "x")):
            self.assertEqual(self.run_main(*args)[0], 2, args)


if __name__ == "__main__":
    unittest.main()
