#!/usr/bin/env python3
"""Tests of the reader linkedin.py: the library first, the guest search after it, and the read of one job page.

No test opens an address and no test needs the library: each answer of the site and of the
library is invented here, in the form of the answers that the reader knows. No ad, company or person is real. The record of the searches
is in a temporary folder.

Run: python3 optional/restricted-sources/test_linkedin.py
"""
import contextlib
import datetime
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "scripts")]
sys.dont_write_bytecode = True
import conditions  # noqa: E402
import job_fetch  # noqa: E402
import linkedin  # noqa: E402
import robots  # noqa: E402
import script_reader  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402

TODAY = datetime.date(2030, 6, 30)
TITLES = ["Lagerleiter", "Teamleiter Lager"]
VIEW = "https://de.linkedin.com/jobs/view/lagerleiter-m-w-d-at-kranwerk-4001?position=1&amp;pageNum=0"
CARD = ('<li><div class="base-card"><a class="base-card__full-link" href="%s"></a>'
        '<h3 class="base-search-card__title">\n %s \n</h3>'
        '<h4 class="base-search-card__subtitle"><a href="https://de.linkedin.com/company/x">%s</a></h4>'
        '<span class="job-search-card__location">\n Musterstadt \n</span>'
        '<time class="job-search-card__listdate" datetime="2030-06-28">2 days ago</time></div></li>')
AD = ('<section><div class="show-more-less-html__markup show-more-less-html__markup--clamp-after-5">\n'
      "<p>Sie leiten das Lager in Musterstadt.</p>\n</div>\n"
      '<button class="show-more-less-html__button">Show more</button></section>')


def listing(*jobs):
    """One answer of the search: a card for each (link, title, company)."""
    return (200, "".join(CARD % job for job in jobs).encode())


FIRST = listing((VIEW, "Lagerleiter (m/w/d)", "Kranwerk"),
                ("https://de.linkedin.com/jobs/view/4002", "Buchhalter", "Nordhafen Umschlag Betrieb"),
                ("https://de.linkedin.com/company/kranwerk", "Lagerleiter", "No job page"))
SECOND = listing((VIEW, "Lagerleiter (m/w/d)", "Kranwerk"),
                 ("https://de.linkedin.com/jobs/view/teamleiter-lager-4003", "Teamleiter Lager", "Nordhafen Umschlag Betrieb"))
END = (200, b"")  # a page of the search with no card: the end of a title


def entry(on=True):
    with open(os.path.join(HERE, "entries", "linkedin.json"), encoding="utf-8") as f:
        source = {"country": "DE", **json.load(f)["entry"]}
    if on:
        sources.switch(source, linkedin.READER, True)
    return source


def site(*answers):
    """A site with fixed answers, one for each request: (status, body). It keeps each request."""
    left, asked = list(answers), []

    def get(url, headers):
        asked.append((url, headers))
        return left.pop(0) if left else (200, AD.encode())

    get.asked = asked
    return get


def missing():
    """A library that is not installed: the guest search reads each title."""
    raise ImportError(script_reader.INSTALL)


class Table:
    """An answer in the form of the table of the library."""

    def __init__(self, *jobs, error=None, warnings=(), text="<p>Aus der Bibliothek.</p>"):
        self.jobs = [{"job_url": "https://www.linkedin.com/jobs/view/%s" % number, "title": title, "company": "Kranwerk",
                      "location": "Musterstadt, Germany", "date_posted": datetime.date(2030, 6, 28),
                      "description": text, "emails": ["invented-mail"]} for number, title in jobs]
        self.attrs = {"errors": {"linkedin": error} if error else {}, "warnings": {"linkedin": list(warnings)} if warnings else {}}

    def to_dict(self, form):
        return self.jobs


def library(*answers):
    """A stand-in for the library: fixed answers, one for each call. It keeps the options of each call."""
    left, calls = list(answers), []

    def scrape(**options):
        calls.append(options)
        return left.pop(0) if left else Table()

    load = lambda: (scrape, {"germany"})  # noqa: E731
    load.calls = calls
    return load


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
        return {"get": get, "sleep": self.waits.append, "clock": lambda: 100.0, "library": missing, "environ": {}}

    def page(self, url, get):
        return linkedin.page(self.items, url, get=get, sleep=self.waits.append, clock=lambda: 100.0)

    def search(self, get, titles=TITLES, **values):
        return linkedin.search(self.items, titles, 3, place="Germany", **{**self.more(get), **values})


class Search(Case):
    def test_the_search_gives_the_jobs_that_pass_the_title_filter_with_their_ad_text(self):
        get = site(FIRST, END, SECOND, END)
        status, error, leads = self.search(get)
        self.assertEqual(status, "ok")
        self.assertIn("the guest search read 2 of 2 titles", error)  # the library is not installed here
        self.assertIn("install_script_reader.py run", error)
        self.assertEqual(leads, [
            {"company": "Kranwerk", "title": "Lagerleiter (m/w/d)", "location": "Musterstadt",
             "url": "https://www.linkedin.com/jobs/view/4001", "posted": "2030-06-28",
             "jd": "<p>Sie leiten das Lager in Musterstadt.</p>"},
            {"company": "Nordhafen Umschlag Betrieb", "title": "Teamleiter Lager", "location": "Musterstadt",
             "url": "https://www.linkedin.com/jobs/view/4003", "posted": "2030-06-28",
             "jd": "<p>Sie leiten das Lager in Musterstadt.</p>"}])

    def test_each_title_is_read_page_by_page_and_each_job_that_passed_gets_one_request(self):
        third = listing(("https://de.linkedin.com/jobs/view/4005", "Lagerleiter Nord", "Kranwerk"))
        get = site(FIRST, third, END, SECOND, END)
        _, _, leads = self.search(get)
        asked = [url for url, _ in get.asked]
        self.assertEqual([url.split("?")[0] for url in asked],
                         ["%s/seeMoreJobPostings/search" % linkedin.GUEST] * 5
                         + ["%s/jobPosting/%d" % (linkedin.GUEST, number) for number in (4001, 4005, 4003)])
        starts = [(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["keywords"][0], url.rsplit("start=", 1)[1]) for url in asked[:5]]
        self.assertEqual(starts, [("Lagerleiter", "0"), ("Lagerleiter", "3"), ("Lagerleiter", "4"),  # after the 3 cards, also the one with no job
                                  ("Teamleiter Lager", "0"), ("Teamleiter Lager", "2")])
        self.assertIn("keywords=Teamleiter+Lager&location=Germany&f_TPR=r259200&start=0", asked[3])
        self.assertEqual([lead["url"][-4:] for lead in leads], ["4001", "4005", "4003"])  # the job of the second page is a lead
        self.assertFalse([url for url in asked if "4002" in url])  # the job that did not pass gets no request

    def test_a_title_ends_after_the_page_limit(self):
        self.assertEqual(linkedin.MAX_PAGES, 10)
        pages = [listing(("https://de.linkedin.com/jobs/view/%d" % (5000 + n), "Buchhalter", "Kranwerk")) for n in range(12)]
        get = site(*pages)
        status, _, leads = self.search(get, titles=TITLES[:1])
        self.assertEqual((status, leads, len(get.asked)), ("ok", [], linkedin.MAX_PAGES))

    def test_the_search_asks_with_each_country_name_until_the_site_knows_one_and_keeps_that_name(self):
        there = lambda answer: (answer[0], answer[1].replace(b"Musterstadt", b"Musterstadt, Germany"))  # noqa: E731
        abroad = listing(("https://de.linkedin.com/jobs/view/4009", "Lagerleiter", "Kranwerk"))  # the site did not know the name
        get = site(abroad, there(FIRST), END, there(SECOND), END)
        status, _, leads = linkedin.search(self.items, TITLES, 3, place=["Deutschland", "Germany"], **self.more(get))
        places = [urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("location") for url, _ in get.asked[:3]]
        self.assertEqual((status, places), ("ok", [["Deutschland"], ["Germany"], ["Germany"]]))
        self.assertEqual([lead["url"][-4:] for lead in leads], ["4001", "4003"])  # no job of the answer for the unknown name

    def test_with_no_answer_for_a_country_of_the_pack_the_jobs_of_the_first_name_are_taken(self):
        get = site(FIRST, (200, b""))
        status, _, leads = linkedin.search(self.items, TITLES[:1], 3, place=["Germany", "Deutschland"], **self.more(get))
        self.assertEqual((status, [lead["url"][-4:] for lead in leads], len(get.asked)), ("ok", ["4001"], 4))  # two names, the next page, the ad text
        self.assertIn("location=Germany", get.asked[2][0])  # the next page is asked with the first name

    def test_each_request_waits_and_carries_the_one_client_name_and_no_cookie(self):
        get = site(FIRST, END, SECOND, END)
        self.search(get)
        self.assertEqual(self.waits, [conditions.SLOW] * 6)  # one wait before the first request of the door, then slower than its least wait
        for _, headers in get.asked:
            self.assertEqual(headers, {"Accept": "text/html", robots.HEADER: robots.USER_AGENT})

    def test_the_skip_words_of_the_user_hold(self):
        get = site(FIRST)
        status, _, leads = self.search(get, titles=TITLES[:1], skip=["m/w/d"])
        self.assertEqual((status, leads, len(get.asked)), ("ok", [], 2))  # the first page and the page with no card

    def test_a_job_with_no_ad_text_on_its_page_stays_a_lead(self):
        get = site(FIRST, END, (200, b"<p>Another page.</p>"))
        status, _, leads = self.search(get, titles=TITLES[:1])
        self.assertEqual((status, [lead["jd"] for lead in leads]), ("ok", [None]))

    def test_a_search_has_no_limit_of_the_day(self):
        self.search(site(FIRST, END, SECOND, END))
        get = site(FIRST, END, SECOND, END)
        self.assertEqual(self.search(get)[0], "ok")
        self.assertEqual(len(get.asked), 6)  # the same day: the site is asked again

    def test_a_reader_that_is_off_makes_no_request_and_takes_no_search(self):
        self.items = [entry(on=False)]
        get = site(FIRST)
        self.assertEqual(self.search(get)[::2], ("off", []))
        self.assertEqual(get.asked, [])
        self.items = [entry()]
        self.assertEqual(self.search(get)[0], "ok")

    def test_an_error_of_the_guest_search_gets_one_more_try_and_two_errors_end_that_title_only(self):
        get = site((500, b""), FIRST, END, SECOND, END)
        status, _, leads = self.search(get)
        self.assertEqual((status, len(leads), get.asked[0]), ("ok", 2, get.asked[1]))  # the same address a second time
        self.assertEqual(self.waits[:2], [conditions.SLOW, job_fetch.RETRY_PAUSE])
        get = site((500, b""), (500, b""), SECOND, END)
        status, error, leads = self.search(get)
        self.assertEqual((status, [lead["url"][-4:] for lead in leads]), ("ok", ["4001", "4003"]))  # the next title was asked
        self.assertIn("the guest search read 1 of 2 titles", error)
        self.assertIn("the guest search left out 1 titles (status 500)", error)
        self.assertEqual(len(get.asked), 6)  # no third request for the first title; two pages and two ad texts
        get = site(*[(500, b"")] * 4)
        status, error, leads = self.search(get)
        self.assertEqual((status, leads, len(get.asked)), ("failed", [], 4))
        self.assertIn("status 500", error)


class Library(Case):
    """The first part of a search: the library, as for the other two sites of the script reader."""

    def test_the_library_reads_first_and_the_guest_search_gets_no_request(self):
        get, load = site(), library(Table(("4001", "Lagerleiter")), Table(("4003", "Teamleiter Lager")))
        status, error, leads = self.search(get, library=load)
        self.assertEqual((status, error, get.asked), ("ok", "", []))
        self.assertEqual([(lead["url"], lead["jd"]) for lead in leads],
                         [("https://www.linkedin.com/jobs/view/4001", "<p>Aus der Bibliothek.</p>"),
                          ("https://www.linkedin.com/jobs/view/4003", "<p>Aus der Bibliothek.</p>")])
        self.assertEqual([(call["site_name"], call["search_term"], call["location"]) for call in load.calls],
                         [("linkedin", "Lagerleiter", "Germany"), ("linkedin", "Teamleiter Lager", "Germany")])
        self.assertTrue(all(call["fetch_description"] is True for call in load.calls))  # the ad texts are on
        self.assertNotIn("invented-mail", json.dumps(leads))

    def test_the_ad_texts_of_the_jobs_of_the_library_come_through_the_door_at_a_slow_pace(self):
        get = site()
        load = library(Table(("4001", "Lagerleiter"), ("4002", "Buchhalter"), text=None), Table(("4003", "Teamleiter Lager"), text=None))
        status, error, leads = self.search(get, library=load)
        self.assertEqual((status, error), ("ok", ""))
        self.assertEqual([url for url, _ in get.asked],  # one request for each job that passed the title filter, and no other
                         ["%s/jobPosting/4001" % linkedin.GUEST, "%s/jobPosting/4003" % linkedin.GUEST])
        self.assertEqual([lead["jd"] for lead in leads], ["<p>Sie leiten das Lager in Musterstadt.</p>"] * 2)
        self.assertEqual(self.waits, [conditions.WAIT] + [conditions.SLOW] * 2)  # between the two calls, before the first ad text, between the two ad texts
        for _, headers in get.asked:
            self.assertEqual(headers, {"Accept": "text/html", robots.HEADER: robots.USER_AGENT})

    def test_an_ad_that_the_user_excluded_costs_no_request_for_its_text(self):
        get = site()
        load = library(Table(("4001", "Lagerleiter"), ("4003", "Teamleiter Lager"), text=None))
        with mock.patch.object(linkedin.job_flags, "not_opened", lambda title, place: title.startswith("Teamleiter")):
            self.search(get, titles=TITLES[:1], library=load, words=["Lager"])
        self.assertEqual([url for url, _ in get.asked], ["%s/jobPosting/4001" % linkedin.GUEST])

    def test_a_refusal_for_one_ad_text_at_the_door_leaves_that_job_with_no_ad_text_and_the_next_job_is_read(self):
        text = "<p>Sie leiten das Lager in Musterstadt.</p>"
        for refusal in (((403, b""), (403, b"")), ((401, b""), (401, b"")), ((429, b""), (429, b"")),
                        ((302, b"https://www.linkedin.com/authwall?x=1"),), ((200, b"<p>Verify you are human</p>"),),
                        ((500, b""), (500, b""))):
            with self.subTest(refusal=refusal):
                self.setUp()
                get = site((200, AD.encode()), *refusal)
                load = library(Table(("4001", "Lagerleiter"), ("4003", "Lagerleiter"), ("4004", "Lagerleiter"), text=None))
                status, error, leads = self.search(get, titles=TITLES[:1], library=load)
                self.assertEqual((status, error), ("ok", ""))
                self.assertEqual([lead["jd"] for lead in leads], [text, None, text])  # the third job was asked after the refusal
                self.assertEqual([url for url, _ in get.asked][-1], "%s/jobPosting/4004" % linkedin.GUEST)
                self.assertEqual(len(get.asked), 2 + len(refusal))
                self.assertFalse(os.path.exists(conditions._record()))

    def test_the_ad_texts_come_for_the_jobs_of_the_library_and_of_the_guest_search(self):
        get = site(SECOND, END)
        load = library(Table(("4001", "Lagerleiter"), text=None), Table(error="an answer that is no list"))
        status, error, leads = self.search(get, library=load)
        self.assertEqual(status, "ok")
        self.assertIn("the guest search read 1 of 2 titles", error)
        asked = [url for url, _ in get.asked]
        self.assertIn("keywords=Teamleiter+Lager", asked[0])  # the list of the title that the library did not reach
        self.assertEqual(asked[2:], ["%s/jobPosting/4001" % linkedin.GUEST, "%s/jobPosting/4003" % linkedin.GUEST])
        self.assertEqual([lead["jd"] for lead in leads], ["<p>Sie leiten das Lager in Musterstadt.</p>"] * 2)
        self.assertEqual(self.waits, [conditions.WAIT] + [conditions.SLOW] * 4)  # the two calls, the first request of the door, the next page, the two ad texts

    def test_the_guest_search_reads_only_the_titles_that_the_library_did_not_reach(self):
        get, load = site(SECOND, END), library(Table(("4001", "Lagerleiter")), Table(error="an answer that is no list"))
        status, error, leads = self.search(get, library=load)
        self.assertEqual(status, "ok")
        self.assertIn("the guest search read 1 of 2 titles", error)
        asked = [url for url, _ in get.asked]
        self.assertEqual(len(asked), 3)  # the two pages of the second title, and the ad text of the one new job
        self.assertIn("keywords=Teamleiter+Lager", asked[0])
        self.assertEqual(asked[2], "%s/jobPosting/4003" % linkedin.GUEST)  # the job of the library keeps its ad text: no request
        self.assertEqual([(lead["url"][-4:], lead["jd"]) for lead in leads],
                         [("4001", "<p>Aus der Bibliothek.</p>"), ("4003", "<p>Sie leiten das Lager in Musterstadt.</p>")])

    def test_a_title_that_the_site_refused_in_the_library_goes_to_the_guest_search(self):
        for code in (401, 403, 429):
            with self.subTest(code=code):
                self.setUp()
                refused = Table(error=f"response status code {code} (blocked: use a proxy)")
                get, load = site(SECOND, END), library(Table(("4001", "Lagerleiter")), refused)
                status, error, leads = self.search(get, library=load)
                self.assertEqual((status, len(load.calls)), ("ok", 2))  # the refusal ended no search
                self.assertIn("the guest search read 1 of 2 titles", error)
                self.assertIn(f"status {code}", error)
                self.assertNotIn("proxy", error)
                self.assertIn("keywords=Teamleiter+Lager", get.asked[0][0])
                self.assertEqual([lead["url"][-4:] for lead in leads], ["4001", "4003"])
                self.assertFalse(conditions.blocked_today("linkedin", TODAY))

    def test_each_text_of_this_part_says_that_the_guest_search_also_follows_a_refusal(self):
        for name in ("README.md", "linkedin.py", "script_reader.py", "texts.json"):
            with self.subTest(file=name):
                with open(os.path.join(HERE, name), encoding="utf-8") as f:
                    text = " ".join(f.read().split())
                self.assertRegex(text, r"also (?:after|when)[^.]*refus[^.]*one guest search of the same site")
                self.assertNotIn("no other endpoint", text)

    def test_a_refusal_for_one_ad_text_in_the_library_ends_nothing(self):
        text = "job 4001: response status code 429 (blocked: use a proxy)"
        get, load = site(), library(Table(("4001", "Lagerleiter"), warnings=[text], text=None), Table(("4003", "Teamleiter Lager")))
        status, error, leads = self.search(get, library=load)
        self.assertEqual((status, error, len(load.calls)), ("ok", "", 2))
        self.assertEqual([url for url, _ in get.asked], ["%s/jobPosting/4001" % linkedin.GUEST])  # the reader asks for that ad text itself
        self.assertEqual([lead["jd"] is not None for lead in leads], [True, True])

    def test_a_pack_with_no_country_of_the_library_is_read_by_the_guest_search(self):
        get, load = site(FIRST), library()
        status, error, leads = linkedin.search(self.items, TITLES[:1], 3, place="Atlantis", **{**self.more(get), "library": load})
        self.assertEqual((status, load.calls, [lead["url"][-4:] for lead in leads]), ("ok", [], ["4001"]))
        self.assertIn("no country", error)


class Block(Case):
    def test_a_refusal_for_a_page_of_the_guest_search_ends_its_title_and_the_next_title_and_the_ad_texts_are_asked(self):
        for answers in (((401, b""), (401, b"")), ((403, b""), (403, b"")), ((302, b"https://www.linkedin.com/authwall?x=1"),),
                        ((200, b"<p>Verify you are human</p>"),)):
            with self.subTest(answers=answers):
                self.setUp()
                get = site(FIRST, *answers, SECOND, END)  # the second page of the first title is refused
                status, error, leads = self.search(get)
                self.assertEqual(status, "ok")
                self.assertIn("the guest search read 1 of 2 titles", error)
                self.assertIn("the guest search left out 1 titles (the site refused the request", error)
                self.assertNotIn("for the run", error)
                self.assertEqual([lead["url"][-4:] for lead in leads], ["4001", "4003"])  # the job of the page before the refusal stays
                self.assertEqual([lead["jd"] is not None for lead in leads], [True, True])  # the door is not closed for the ad texts
                self.assertEqual(len(get.asked), 1 + len(answers) + 2 + 2)
                self.assertFalse(os.path.exists(conditions._record()))  # nothing is kept for the day
                self.assertEqual(self.page(VIEW, get)[0], 200)  # the read of one page on the same day asks the site

    def test_after_a_refusal_at_the_door_the_next_search_of_the_day_asks_each_part_again(self):
        self.search(site(FIRST, (403, b""), (403, b"")))
        self.assertFalse(conditions.blocked_today("linkedin", TODAY))
        get = site(FIRST, END, SECOND, END)
        status, _, leads = self.search(get)  # the guest search and the ad texts
        self.assertEqual((status, [lead["jd"] is not None for lead in leads], len(get.asked)), ("ok", [True, True], 6))
        get, load = site(), library(Table(("4001", "Lagerleiter")), Table(("4003", "Teamleiter Lager")))
        status, _, leads = self.search(get, library=load)
        self.assertEqual((status, len(load.calls), len(leads), get.asked), ("ok", 2, 2, []))

    def test_a_refusal_for_each_title_with_no_job_gives_the_status_blocked(self):
        get = site(*[(403, b"")] * 4)
        status, error, leads = self.search(get)
        self.assertEqual((status, leads, len(get.asked)), ("blocked", [], 4))  # each title: the one more try, and no third request
        self.assertIn("the guest search left out 2 titles", error)

    def test_a_refusal_at_the_read_of_one_page_does_not_stop_the_next_search(self):
        get = site((403, b""), (403, b""))
        with self.assertRaises(conditions.Blocked):
            self.page(VIEW, get)
        self.assertEqual(len(get.asked), 2)
        self.assertEqual(self.search(site(FIRST, SECOND))[0], "ok")

    def test_the_file_of_this_reader_names_no_second_reader_and_the_door_makes_the_new_try(self):
        with open(os.path.join(HERE, "linkedin.py"), encoding="utf-8") as f:
            text = f.read().lower()
        for word in ("jobspy", "retry", "prox", "cookie"):
            self.assertNotIn(word, text)
        self.assertNotIn("urllib.request", text)  # each request goes through a door of the conditions


class Page(Case):
    def test_the_page_of_one_job_is_read_at_the_guest_address(self):
        get = site((200, AD.encode()))
        status, text = self.page(VIEW.replace("&amp;", "&"), get)
        self.assertEqual((status, text), (200, AD))
        self.assertEqual([url for url, _ in get.asked], ["%s/jobPosting/4001" % linkedin.GUEST])

    def test_a_page_that_is_gone_gives_its_status(self):
        get = site((404, b""))
        self.assertEqual(self.page("https://www.linkedin.com/jobs/view/4001/", get), (404, ""))
        self.assertEqual(self.page("https://www.linkedin.com/jobs/view/4001", get)[0], 200)  # no block

    def test_each_other_address_is_refused_with_no_request(self):
        get = site()
        for url in ("https://www.linkedin.com/in/a-person", "https://www.linkedin.com/jobs/search?keywords=x",
                    "https://linkedin.other.example/jobs/view/4001", "https://jobs.other.example/jobs/view/4001",
                    "ftp://www.linkedin.com/jobs/view/4001", ""):
            with self.subTest(url=url), self.assertRaises(conditions.Refused):
                self.page(url, get)
        self.items = [entry(on=False)]
        with self.assertRaises(conditions.Refused):
            self.page(VIEW, get)
        self.assertEqual(get.asked, [])


class Switch(Case):
    """The switch opens the host for this script only."""

    ADDRESSES = ("%s/jobPosting/4001" % linkedin.GUEST, "https://www.linkedin.com/jobs/view/4001",
                 "https://de.linkedin.com/jobs/view/4001", "https://www.linkedin.com/jobs/search?keywords=x")

    def test_the_host_stays_closed_for_the_page_reader_when_the_switch_is_on(self):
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

    def test_the_host_stays_closed_for_the_agents_in_a_browser_when_the_switch_is_on(self):
        for url in self.ADDRESSES:
            for reader in ("browser", "alert", "connector", "hand"):
                self.assertFalse(sources.may_open(self.items, url, reader), (url, reader))
        self.assertIn(("linkedin.com", "browser"), sources.not_read(self.items))
        with self.assertRaises(conditions.Refused):
            conditions.door(self.items, linkedin.SOURCE, "browser")
        self.assertTrue(sources.may_open(self.items, self.ADDRESSES[0], linkedin.READER))

    def test_the_entry_is_off_and_forbidden_and_the_switch_does_not_change_the_state(self):
        off, on = entry(on=False)["status"]["api"], self.items[0]["status"]["api"]
        self.assertEqual((sources.on(off), off["state"], sources.on(on), on["state"]), (False, "forbidden", True, "forbidden"))
        self.assertEqual(sources.shown(on, TODAY).split(", ")[:2], ["forbidden", "switched on by the user"])
        self.assertFalse(sources.allowed_access(on))


class SetupTest(Case):
    """The small search for the test of setup."""

    def test_it_asks_for_one_title_one_page_and_no_ad_text_also_after_too_many_requests(self):
        calls = []

        def library():
            def scrape(**options):
                calls.append(options)
                raise OSError("429")
            return scrape, {"germany"}
        for answer, status in ((FIRST, "ok"), ((429, b""), "blocked")):
            calls.clear()
            get = site(answer, answer)
            result = linkedin.search(self.items, TITLES, 8, place="Germany", library=library, environ={}, small=True,
                                     get=get, sleep=lambda seconds: None)
            self.assertEqual((result[0], [call["search_term"] for call in calls]), (status, TITLES[:1]))
            self.assertEqual((calls[0]["results_wanted"], calls[0]["fetch_description"]), (conditions.TEST_JOBS, False))
            self.assertLessEqual(len(get.asked), 2)  # one page, and the one new try after "too many requests"
            self.assertFalse([url for url, _ in get.asked if "/jobPosting/" in url])
        self.assertLessEqual(conditions.TEST_JOBS, 10)


class Command(Case):
    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = linkedin.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_the_search_prints_one_status_line_and_one_line_for_each_job(self):
        lead = {"company": "Kranwerk", "title": "Lagerleiter", "location": "", "url": "https://www.linkedin.com/jobs/view/4001",
                "posted": None, "jd": "<p>Text</p>"}
        with mock.patch.object(linkedin.sources, "load", return_value=self.items), \
                mock.patch.object(linkedin, "search", return_value=("ok", "", [lead])) as search:
            code, out, _ = self.run_main("search", "de", "3")
        self.assertEqual((code, [json.loads(line) for line in out.splitlines()]), (0, [{"status": "ok", "error": ""}, lead]))
        self.assertEqual(search.call_args.args[2], 3)
        self.assertEqual(len(search.call_args.args), 7)  # the last two: the country names and the country codes of the pack
        self.assertFalse(search.call_args.kwargs["small"])
        with mock.patch.object(linkedin.sources, "load", return_value=self.items), \
                mock.patch.object(linkedin, "search", return_value=("ok", "", [])) as search:
            self.assertEqual(self.run_main("test", "de", "8")[0], 0)
        self.assertTrue(search.call_args.kwargs["small"])

    def test_the_read_of_one_page_prints_the_page_and_waits_before_the_next_call(self):
        with mock.patch.object(linkedin.sources, "load_all", return_value=self.items), \
                mock.patch.object(linkedin.time, "sleep") as sleep:
            with mock.patch.object(linkedin, "page", return_value=(404, "")):
                self.assertEqual(self.run_main("page", VIEW)[:2], (0, '{"status": 404, "text": ""}\n'))
            with mock.patch.object(linkedin, "page", side_effect=conditions.Blocked("stopped")):
                self.assertEqual(self.run_main("page", VIEW)[0], 3)
            with mock.patch.object(linkedin, "page", side_effect=conditions.Refused("no")):
                self.assertEqual(self.run_main("page", VIEW)[0], 3)
        self.assertEqual(sleep.call_args_list, [mock.call(conditions.WAIT)] * 3)

    def test_a_wrong_call_prints_the_help_and_makes_no_request(self):
        for args in ((), ("search", "de"), ("search", "de", "0"), ("page",), ("other", "x")):
            self.assertEqual(self.run_main(*args)[0], 2, args)


if __name__ == "__main__":
    unittest.main()
