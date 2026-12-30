#!/usr/bin/env python3
"""Tests of scripts/job_sources.py: the feed and API readers, driven by the sources of a pack.

The network is a table of invented answers: no test opens an address. Each answer has the
form that its kind of service documents, with invented values. Each host name is invented
and has no ending of a real domain. Each employer, title and place is invented.

Run: python3 scripts/test_job_sources.py
"""
import datetime as dt
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import fetch_ats  # noqa: E402
import job_sources  # noqa: E402
import robots  # noqa: E402
import sources  # noqa: E402
from test_job_flags import make_person  # noqa: E402

TODAY = dt.date(2030, 6, 6)
TITLES = ["Lagerleiter", "Teamleiter Lager"]
KEYS = {"adzuna_id": "id-of-the-test", "adzuna_key": "key-of-the-test"}
FEED = "https://stellen.amt.example/feed.xml"
API = "https://api.fernarbeit.example/jobs?offset={n}"
LEADS = "https://api.leads.example/v1/api/jobs/de/search"

# One feed of a public service: the fields of a job are in the description of the item.
FEED_ENTRY = {"kind": "rss", "pause": 30,
              "company": r"Arbeitgeber:\s*<strong>(.*?)</strong>",
              "location": r"Ort:\s*<strong>(?:\d{5}\s+)?(.*?)</strong>",
              "deadline": r"Bewerbungsfrist:\s*<strong>(?P<d>\d\d)\.(?P<m>\d\d)\.(?P<y>\d{4})"}
FEED_ITEM = ("<item><title>%s</title><link>https://stellen.amt.example/stelle/%s</link>"
             "<pubDate>%s</pubDate><description>Arbeitgeber: &lt;strong&gt;Hafenamt Musterstadt&lt;/strong&gt;"
             " Ort: &lt;strong&gt;12345 Musterstadt&lt;/strong&gt;"
             " Bewerbungsfrist: &lt;strong&gt;%s&lt;/strong&gt;</description></item>")
# One remote-job API: a paged list with no search by word.
API_ENTRY = {"kind": "json", "rows": "jobs", "title": "title", "link": "{applicationLink}", "company": "companyName",
             "location": "locationRestrictions", "countries": "locationRestrictions", "posted": "pubDate",
             "text": "description", "step": 2, "pause": 1}


def source(address, feed, state="allowed", name="Quelle", **more):
    status = {"state": state, "quote": "The deciding sentence.", "link": address, "read": "2030-06-01", **more}
    return {"reader": "api", "name": name, "feed": feed, "address": address, "country": "DE", "status": {"api": status}}


class Net:
    """The network as a table: address -> (status, body)."""

    def __init__(self, pages=None):
        self.pages, self.calls = pages or {}, []

    def __call__(self, url):
        self.calls.append(url)
        return self.pages.get(url, (404, b""))

    def asked(self, robots_too=False):
        return [url for url in self.calls if robots_too or not url.endswith("/robots.txt")]


def answer(data):
    return 200, json.dumps(data).encode()


def rss(*items):
    return 200, ("<rss><channel>%s</channel></rss>" % "".join(items)).encode()


def remote(n, title, posted=1906761600, places=(), **more):  # the number: 2030-06-04 in seconds
    return {"title": title, "companyName": "Beispiel Fernarbeit", "applicationLink": "https://fernarbeit.example/job/%d" % n,
            "locationRestrictions": list(places), "pubDate": posted, "description": "<p>The full text of ad %d.</p>" % n,
            **more}


def lead(n, title):
    return {"id": str(n), "title": title, "description": "A part of the text of the ad ...",
            "created": "2030-06-03T18:07:39Z", "redirect_url": "https://leads.example/land/ad/%d" % n,
            "location": {"area": ["Deutschland", "Musterstadt"], "display_name": "Musterstadt"},
            "company": {"display_name": "Beispiel Logistik"}}


def read(items, net, **more):
    more.setdefault("titles", TITLES)
    more.setdefault("sleep", lambda seconds: None)
    return list(job_sources.read(items, ["DE"], ["Germany", "Deutschland"], get=net, today=TODAY, **more))


def statuses(lines):
    return [(line["source"], line["status"]) for line in lines if "status" in line]


def jobs(lines):
    return [line for line in lines if "status" not in line]


class Case(unittest.TestCase):
    def setUp(self):
        robots.SEEN.clear()


class Feed(Case):
    def table(self):
        return Net({FEED: rss(FEED_ITEM % ("Lagerleiter (m/w/d)", 1, "Tue, 04 Jun 2030 08:00:00 +0200", "30.06.2030"),
                              FEED_ITEM % ("Sachbearbeitung Haushalt", 2, "Tue, 04 Jun 2030 08:00:00 +0200", "30.06.2030"),
                              FEED_ITEM % ("Teamleiter Lager", 3, "Mon, 03 Jun 2030 08:00:00 +0200", "01.06.2030"),
                              FEED_ITEM % ("Lagerleiter Nord", 4, "Sat, 01 Jun 2030 08:00:00 +0200", "kein Datum"))})

    def test_a_feed_is_read_with_the_expressions_of_its_entry(self):
        lines = read([source(FEED, FEED_ENTRY, name="Amt")], self.table(), all_titles=True, since="2030-06-04")
        self.assertEqual(statuses(lines), [("Amt", "ok")])
        self.assertEqual(lines[0]["jobs"], 2)
        self.assertEqual(jobs(lines)[0], {
            "source": "Amt", "title": "Lagerleiter (m/w/d)", "url": "https://stellen.amt.example/stelle/1",
            "location": "Musterstadt", "posted": "2030-06-04", "company": "Hafenamt Musterstadt", "deadline": "2030-06-30"})

    def test_a_feed_with_no_search_by_word_gives_the_items_for_the_titles_of_the_user(self):
        lines = read([source(FEED, FEED_ENTRY)], self.table())
        self.assertEqual([job["title"] for job in jobs(lines)], ["Lagerleiter (m/w/d)", "Lagerleiter Nord"])

    def test_a_job_with_a_closing_date_that_has_passed_is_not_kept(self):
        titles = [job["title"] for job in jobs(read([source(FEED, FEED_ENTRY)], self.table(), all_titles=True))]
        self.assertNotIn("Teamleiter Lager", titles)
        self.assertIn("Lagerleiter Nord", titles)  # a date that cannot be read is no closing date

    def test_the_description_is_the_ad_text_only_when_the_entry_says_so(self):
        self.assertNotIn("jd", jobs(read([source(FEED, FEED_ENTRY)], self.table()))[0])
        with_text = jobs(read([source(FEED, {**FEED_ENTRY, "text": True})], self.table()))[0]
        self.assertIn("Hafenamt", with_text["jd"])

    def test_a_feed_that_names_the_employer_in_a_field_of_the_item_gives_it_as_the_company(self):
        item = ("<item><title>Lagerleiter</title><link>https://stellen.amt.example/stelle/%d</link>%s"
                "<closingDate>%s</closingDate><description>The start of the ad ...</description></item>")
        net = Net({FEED: rss(
            item % (1, "<author>Hafenamt Musterstadt</author>", "Sun, 30 Jun 2030 00:00:00 GMT"),
            item % (2, '<dc:creator xmlns:dc="http://names.example/dc/">Kranwerk</dc:creator>', "Sat, 01 Jun 2030 00:00:00 GMT"),
            item % (3, "<author>stellen@amt.example (Hafenamt Nord)</author>", ""),
            item % (4, "<author>stellen@amt.example</author>", ""),
            item % (5, '<author>stellen@amt.example</author><x:creator xmlns:x="http://names.example/dc/">Kranwerk</x:creator>', ""))})
        found = jobs(read([source(FEED, {"kind": "rss"})], net))
        self.assertEqual([(job["url"][-1], job.get("company"), job.get("deadline")) for job in found],
                         [("1", "Hafenamt Musterstadt", "2030-06-30"), ("3", "Hafenamt Nord", None), ("4", None, None), ("5", "Kranwerk", None)])
        with_rule = jobs(read([source(FEED, {"kind": "rss", "company": r"The (start)"})], Net(net.pages)))
        self.assertEqual(with_rule[0]["company"], "start")  # the expression of the entry comes first

    def test_the_pause_of_the_entry_is_kept_between_two_calls_to_one_host(self):
        waits = []
        read([source(FEED, FEED_ENTRY), source(FEED, FEED_ENTRY, name="again")], self.table(), sleep=waits.append)
        self.assertEqual(waits, [30])  # after the first read of the feed: no robots.txt is asked before it


class Api(Case):
    def table(self):
        return Net({API.replace("{n}", "0"): answer({"jobs": [remote(1, "Lagerleiter Fernarbeit", places=["Germany", "Austria"]),
                                                              remote(2, "Lagerleiter Übersee", places=["Brazil"])]}),
                    API.replace("{n}", "2"): answer({"jobs": [remote(3, "Lagerleiter weltweit", 1906675200000),
                                                              remote(4, "Koch")]}),
                    API.replace("{n}", "4"): answer({"jobs": []})})

    def test_a_paged_api_is_read_with_the_paths_of_its_entry(self):
        net = self.table()
        lines = read([source(API, API_ENTRY, name="Fernarbeit")], net)
        self.assertEqual(statuses(lines), [("Fernarbeit", "ok")])
        self.assertEqual([url.rsplit("=", 1)[1] for url in net.asked()], ["0", "2", "4"])
        self.assertEqual(jobs(lines), [
            {"source": "Fernarbeit", "title": "Lagerleiter Fernarbeit", "url": "https://fernarbeit.example/job/1",
             "location": "Germany, Austria", "posted": "2030-06-04", "company": "Beispiel Fernarbeit",
             "jd": "<p>The full text of ad 1.</p>"},
            {"source": "Fernarbeit", "title": "Lagerleiter weltweit", "url": "https://fernarbeit.example/job/3",
             "location": "", "posted": "2030-06-03", "company": "Beispiel Fernarbeit",
             "jd": "<p>The full text of ad 3.</p>"}])

    def test_the_page_limit_gives_the_status_truncated(self):
        lines = read([source(API, {**API_ENTRY, "max_pages": 2})], self.table())
        self.assertEqual(statuses(lines), [("Quelle", "truncated")])

    def test_newest_first_ends_at_a_page_with_no_job_of_the_wanted_days(self):
        net = self.table()
        read([source(API, {**API_ENTRY, "newest_first": True})], net, since="2030-06-10")
        self.assertEqual(len(net.asked()), 1)

    def test_an_older_ad_stays_until_its_closing_date_and_each_other_one_is_counted(self):
        entry = {**API_ENTRY, "deadline": "due"}
        old = [remote(1, "Lagerleiter", due="2030-12-01"), remote(2, "Lagerleiter"), remote(3, "Lagerleiter", due="2030-06-01")]
        for more in ({}, {"newest_first": True}):  # the list ends at the first page with no new day, and that page counts too
            net = Net({API.replace("{n}", "0"): answer({"jobs": old}), API.replace("{n}", "2"): answer({"jobs": []})})
            lines = read([source(API, {**entry, **more})], net, since="2030-06-10")
            self.assertEqual(([job["url"][-1] for job in jobs(lines)], lines[0]["old"]), (["1"], 1), more)

    def test_an_address_with_a_search_word_is_read_one_time_for_each_title(self):
        address = "https://api.fernarbeit.example/search?q={q}"
        net = Net({address.replace("{q}", "Lagerleiter"): answer({"jobs": [remote(1, "Lagerleiter")]}),
                   address.replace("{q}", "Teamleiter%20Lager"): answer({"jobs": [remote(1, "Lagerleiter"),
                                                                                  remote(2, "Teamleiter Lager")]})})
        lines = read([source(address, API_ENTRY)], net)
        self.assertEqual(len(net.asked()), 2)
        self.assertEqual([job["title"] for job in jobs(lines)], ["Lagerleiter", "Teamleiter Lager"])
        self.assertEqual(statuses(read([source(address, API_ENTRY)], net, titles=[])), [("Quelle", "failed")])

    def test_a_feed_and_an_api_with_a_place_address_are_read_for_each_title_and_each_town(self):
        api = {**source("https://api.fernarbeit.example/search?q={q}", API_ENTRY),
               "place_address": "https://api.fernarbeit.example/search?q={q}&where={place}"}
        feed = {**source("https://stellen.amt.example/rss?q={q}", {"kind": "rss", "pause": 0}, name="Amt"),
                "place_address": "https://stellen.amt.example/rss?q={q}&where={place}"}
        item = FEED_ITEM % ("Lagerleiter", 1, "Tue, 04 Jun 2030 08:00:00 +0200", "30.06.2030")
        where = "?q=Lagerleiter&where="
        net = Net({"https://api.fernarbeit.example/search" + where + "Musterstadt": answer({"jobs": [remote(1, "Lagerleiter")]}),
                   "https://api.fernarbeit.example/search" + where + "Bad%20Probe": answer({"jobs": [remote(2, "Lagerleiter")]}),
                   "https://stellen.amt.example/rss" + where + "Musterstadt": rss(item),
                   "https://stellen.amt.example/rss" + where + "Bad%20Probe": rss(item)})
        lines = read([api, feed], net, titles=["Lagerleiter"], towns=["Musterstadt", "Bad Probe"])
        self.assertEqual(net.asked(), list(net.pages))
        self.assertEqual([(line["status"], line["jobs"]) for line in lines if "status" in line], [("ok", 2), ("ok", 1)])
        net = Net({"https://stellen.amt.example/rss?q=Lagerleiter": rss(item)})
        self.assertEqual(len(jobs(read([feed], net, titles=["Lagerleiter"]))), 1)  # no town: the address with no place
        self.assertEqual(statuses(read([feed], net, titles=[])), [("Amt", "failed")])

    def test_the_days_of_the_search_are_a_part_of_the_address_and_the_offset_grows_by_the_step(self):
        """A search interface that takes the age of an ad in days, a word and an offset: one address for each page."""
        address = "https://api.fernarbeit.example/search?q={q}&open_within_days={days}&limit=2&offset={n}"
        entry = {**API_ENTRY, "max_pages": 10}
        full = [remote(1, "Lagerleiter"), remote(2, "Lagerleiter Nord")]
        page = lambda days, n: address.replace("{q}", "Lagerleiter").replace("{days}", str(days)).replace("{n}", str(n))  # noqa: E731
        net = Net({page(8, 0): answer({"jobs": full}), page(8, 2): answer({"jobs": [remote(3, "Lagerleiter Süd")]}),
                   page(30, 0): answer({"jobs": full})})
        lines = read([source(address, entry)], net, titles=["Lagerleiter"], since=(TODAY - dt.timedelta(days=8)).isoformat())
        self.assertEqual(net.asked(), [page(8, 0), page(8, 2), page(8, 4)])
        self.assertEqual(len(jobs(lines)), 3)
        net.calls.clear()
        read([source(address, entry)], net, titles=["Lagerleiter"])  # a read with no first day: the test of a source
        self.assertEqual(net.asked()[0], page(job_sources.DAYS, 0))

    def test_an_answer_that_says_that_the_service_ignored_a_part_of_the_address_fails_the_source(self):
        """Such an answer is the whole list of the service, not the search: no job of it is taken."""
        address = "https://api.fernarbeit.example/search?q={q}"
        entry = {**API_ENTRY, "ignored": ["meta.ignored_params", "meta.ignored_values"]}
        for meta, status in (({"ignored_params": ["work_mode"]}, "failed"), ({"ignored_values": ["x"]}, "failed"),
                             ({"ignored_params": [], "total": 1}, "ok"), ({}, "ok")):
            net = Net({address.replace("{q}", "Lagerleiter"): answer({"jobs": [remote(1, "Lagerleiter")], "meta": meta})})
            lines = read([source(address, entry)], net, titles=["Lagerleiter"])
            self.assertEqual((statuses(lines), len(jobs(lines))), ([("Quelle", status)], int(status == "ok")), meta)
            self.assertEqual(len(net.asked()), 1)

    def test_a_tracking_part_is_removed_from_the_link_of_a_job_and_each_other_link_stays_as_it_is(self):
        rows = [{**remote(1, "Lagerleiter"), "applicationLink": "https://fernarbeit.example/job/1?utm_source=x&id=7&utm_medium=y"},
                {**remote(2, "Lagerleiter Nord"), "applicationLink": "https://fernarbeit.example/job/2?b=2&a=%20"}]
        found = job_sources.parse_json(json.dumps({"jobs": rows}), API_ENTRY, "https://api.fernarbeit.example/jobs")
        self.assertEqual(list(found), ["https://fernarbeit.example/job/1?id=7", "https://fernarbeit.example/job/2?b=2&a=%20"])

    def test_an_answer_with_a_changed_form_fails_the_source_and_not_the_next_one(self):
        net = self.table()
        net.pages[FEED] = answer({"rows": []})
        lines = read([source(FEED, API_ENTRY, name="changed"), source(API, API_ENTRY)], net)
        self.assertEqual(statuses(lines), [("changed", "failed"), ("Quelle", "ok")])


class Adzuna(Case):
    def table(self, rows=None):
        query = "?app_id=id-of-the-test&app_key=key-of-the-test&results_per_page=20&what="
        rows = rows or [lead(1, "**Lagerleiter** Nachtschicht")]
        return Net({LEADS + "/1" + query + "Lagerleiter": answer({"results": rows}),
                    LEADS + "/1" + query + "Teamleiter%20Lager": answer({"results": [lead(1, "x"), lead(2, "Teamleiter **Lager**")]})})

    def test_the_reader_makes_no_request_while_it_is_off(self):
        net = self.table()
        lines = read([source(LEADS, {"kind": "adzuna"})], net, keys=KEYS)
        self.assertEqual(statuses(lines), [("Adzuna", "off")])
        self.assertEqual(net.asked(robots_too=True), [])
        self.assertIn("adzuna", job_sources.UNTESTED)

    def test_the_live_test_makes_no_request_without_the_keys_of_the_user(self):
        for keys in (None, {}, {"adzuna_id": "id-of-the-test"}):
            net = self.table()
            self.assertEqual(statuses(read([source(LEADS, {"kind": "adzuna"})], net, keys=keys, live_test=True)),
                             [("Adzuna", "off")])
            self.assertEqual(net.asked(robots_too=True), [])

    def test_the_live_test_makes_no_request_for_a_source_that_is_not_on(self):
        net = self.table()
        read([source(LEADS, {"kind": "adzuna"}, state="unclear")], net, keys=KEYS, live_test=True)
        self.assertEqual(net.asked(robots_too=True), [])

    def test_a_recorded_answer_gives_leads_only_with_the_source_name(self):
        net = self.table()
        lines = read([source(LEADS, {"kind": "adzuna"}, name="another name")], net, keys=KEYS, live_test=True)
        self.assertEqual(statuses(lines), [("Adzuna", "ok")])
        self.assertEqual(jobs(lines), [
            {"source": "Adzuna", "title": "Lagerleiter Nachtschicht", "url": "https://leads.example/land/ad/1",
             "location": "Musterstadt", "posted": "2030-06-03", "company": "Beispiel Logistik"},
            {"source": "Adzuna", "title": "Teamleiter Lager", "url": "https://leads.example/land/ad/2",
             "location": "Musterstadt", "posted": "2030-06-03", "company": "Beispiel Logistik"}])
        self.assertEqual(len(net.asked(robots_too=True)), 2)  # the key covers robots.txt of the host

    def test_a_full_last_page_of_the_limit_gives_the_status_truncated(self):
        net = self.table([lead(n, "Lagerleiter %d" % n) for n in range(20)])
        lines = read([source(LEADS, {"kind": "adzuna", "max_pages": 1})], net, keys=KEYS, live_test=True, titles=TITLES[:1])
        self.assertEqual(statuses(lines), [("Adzuna", "truncated")])
        self.assertEqual(lines[0]["jobs"], 20)

    def test_an_error_line_never_holds_a_key(self):
        lines = read([source(LEADS, {"kind": "adzuna"})], Net(), keys=KEYS, live_test=True)
        self.assertEqual(statuses(lines), [("Adzuna", "failed")])
        self.assertEqual(lines[0]["error"], "OSError")
        for status, block in ((429, b""), (302, b"https://closed.example/x")):
            robots.SEEN.clear()
            table = self.table()
            table.pages = {url: (status, block) for url in table.pages}
            closed = source("https://closed.example/feed", FEED_ENTRY, state="forbidden")
            lines = read([source(LEADS, {"kind": "adzuna"}), closed], table, keys=KEYS, live_test=True)
            self.assertIn(lines[0]["status"], ("blocked", "forbidden"))
            self.assertNotIn("test", json.dumps(lines))

    def test_a_search_with_no_title_of_the_user_fails_and_makes_no_request(self):
        table = self.table()
        lines = read([source(LEADS, {"kind": "adzuna"})], table, keys=KEYS, live_test=True, titles=[])
        self.assertEqual(statuses(lines), [("Adzuna", "failed")])
        self.assertEqual(table.asked(robots_too=True), [])


class Rules(Case):
    def test_a_source_that_is_not_on_gets_no_request(self):
        net = Net()
        items = [source(FEED, FEED_ENTRY, state="unclear"), source(API, API_ENTRY, state="forbidden"),
                 source("https://api.gesperrt.example/jobs", API_ENTRY, state="blocked")]
        self.assertEqual([status for _, status in statuses(read(items, net))], ["off"] * 3)
        self.assertEqual(net.asked(robots_too=True), [])

    def test_the_robots_txt_of_a_feed_is_not_asked_and_a_host_that_forbids_all_pages_still_gives_its_jobs(self):
        """A feed is an interface for programs. robots.txt is for the pages of a site: the page reader asks it."""
        net = Net({FEED: rss(), "https://stellen.amt.example/robots.txt": (200, b"User-agent: *\nDisallow: /")})
        for one in (source(FEED, FEED_ENTRY), source(FEED, FEED_ENTRY, state="unclear", switched_on=True, by_default=True)):
            net.calls.clear()
            self.assertEqual(statuses(read([one], net)), [("Quelle", "ok")])
            self.assertEqual(net.asked(robots_too=True), [FEED])

    def test_a_block_fails_its_one_source_and_the_next_source_on_the_same_host_is_asked(self):
        other = FEED + "?b"
        net = Net({FEED: (429, b""), other: rss()})
        lines = read([source(FEED, FEED_ENTRY), source(other, FEED_ENTRY, name="again")], net)
        self.assertEqual(statuses(lines), [("Quelle", "blocked"), ("again", "ok")])
        self.assertEqual(net.asked(), [FEED, other])

    def test_only_reads_the_one_source_of_that_name(self):
        net = Net({FEED: rss()})
        lines = list(job_sources.read([source(API, API_ENTRY, name="first"), source(FEED, FEED_ENTRY)], get=net,
                                      sleep=lambda seconds: None, only="Quelle"))
        self.assertEqual((statuses(lines), net.asked()), ([("Quelle", "ok")], [FEED]))

    def test_an_error_gets_one_more_try_after_the_pause_and_a_block_two_times_fails_the_one_source(self):
        self.assertIs(inspect.signature(job_sources.read).parameters["get"].default, fetch_ats._get)  # the request with the new try
        again, pause = job_sources.job_fetch.again, job_sources.job_fetch.RETRY_PAUSE
        for first in ((403, b""), (429, b""), (500, b"")):
            with self.subTest(first=first):
                robots.SEEN.clear()
                left, waits, asked = [first], [], []

                def get(url, left=left, asked=asked):
                    asked.append(url)
                    return (404, b"") if url.endswith("/robots.txt") else left.pop(0) if left else rss()

                lines = read([source(FEED, FEED_ENTRY)], again(get, waits.append))
                self.assertEqual(statuses(lines), [("Quelle", "ok")])
                self.assertEqual(([url for url in asked if url == FEED], waits), ([FEED] * 2, [pause]))
        robots.SEEN.clear()
        net, waits = Net({FEED: (403, b"")}), []
        lines = read([source(FEED, FEED_ENTRY)], again(net, waits.append))
        self.assertEqual(statuses(lines), [("Quelle", "blocked")])
        self.assertEqual((net.asked(), len(waits)), ([FEED] * 2, 1))  # the second try, and no third request

    def test_a_redirect_to_a_host_that_refused_another_source_is_followed(self):
        net = Net({API.replace("{n}", "0"): (403, b""), FEED: (302, API.replace("{n}", "0").encode())})
        lines = read([source(API, API_ENTRY, name="first"), source(FEED, FEED_ENTRY)], net)
        self.assertEqual(statuses(lines), [("first", "blocked"), ("Quelle", "blocked")])  # the site refused each of the two requests
        self.assertEqual(net.asked(), [API.replace("{n}", "0"), FEED, API.replace("{n}", "0")])

    def test_a_redirect_to_a_host_that_is_not_read_is_not_followed(self):
        closed = "https://closed.example/feed"
        net = Net({FEED: (302, closed.encode()), closed: rss()})
        items = [source(FEED, FEED_ENTRY), source(closed, FEED_ENTRY, state="forbidden", name="closed")]
        self.assertEqual(statuses(read(items, net)), [("Quelle", "forbidden"), ("closed", "off")])
        self.assertNotIn(closed, net.asked())

    def test_the_form_of_a_feed_entry_is_checked(self):
        self.assertEqual(sources.problems([source(FEED, FEED_ENTRY), source(API, API_ENTRY),
                                           source(LEADS, {"kind": "adzuna"})]), [])
        for feed in ({}, {"kind": "atom"}, {"kind": "json", "title": "title"}, {"kind": "rss", "company": "("}, "rss",
                     {"kind": "rss", "deadline": r"(\d\d)\.(\d\d)\.(\d{4})"}):
            self.assertEqual(sources.problems([source(FEED, feed)]), ["invalid: sources[0].feed"])
        no_name = source(FEED, FEED_ENTRY)
        del no_name["name"]
        self.assertEqual(sources.problems([no_name]), ["missing: sources[0].name"])

    def test_the_file_holds_no_address(self):
        with open(os.path.join(ROOT, "scripts", "job_sources.py"), encoding="utf-8") as f:
            self.assertEqual(re.findall(r"\w+://|\b[\w-]+\.(?:com|de|me|app|eu|org|net)\b", f.read()), [])


BOARD = "https://boards.kranwerk.example/v1/boards/kranwerk/jobs"


def search_person(case, items, net):
    """A personal folder with these sources in its pack, and the network of the table for each reader."""
    text = json.dumps({"format": 1, "sources": items})
    make_person(case, files=[(os.path.join("region", "de", "sources.json"), text)])
    quiet = lambda seconds: None  # noqa: E731
    for module, get in ((fetch_ats, lambda url, body=None: net(url)), (job_sources, net)):
        patch = mock.patch.object(module, "run", partial(module.run, get=get, sleep=quiet, today=TODAY))
        patch.start()
        case.addCleanup(patch.stop)


class Search(Case):
    def board(self, name="Kranwerk", address=BOARD, state="allowed"):
        status = {"state": state, "quote": "The deciding sentence.", "link": address, "read": "2030-06-01"}
        return {"reader": "api", "ats": "greenhouse", "name": name, "address": address, "country": "DE", "status": {"api": status}}

    def table(self):
        jobs = [{"title": "Teamleiter Lager", "absolute_url": "https://boards.kranwerk.example/jobs/1",
                 "location": {"name": "Musterstadt"}, "first_published": "2030-06-05T08:00:00Z"},
                {"title": "Buchhalter", "absolute_url": "https://boards.kranwerk.example/jobs/2", "location": {"name": "Musterstadt"}}]
        return Net({BOARD: answer({"jobs": jobs}),
                    FEED: rss(FEED_ITEM % ("Lagerleiter (m/w/d)", 1, "Tue, 04 Jun 2030 08:00:00 +0200", "30.06.2030"),
                              FEED_ITEM % ("Lagerleiter Nord", 4, "Sat, 01 Jun 2030 08:00:00 +0200", "kein Datum")),
                    API.replace("{n}", "0"): (500, b"")})

    def test_each_source_of_the_pack_is_one_source_of_the_search(self):
        net = self.table()
        items = [self.board(), source(FEED, FEED_ENTRY, name="Amt"), source(API, API_ENTRY, name="Fern"),
                 source("https://api.unklar.example/jobs", API_ENTRY, state="unclear", name="Unklar")]
        search_person(self, items, net)
        found = {entry["name"]: entry for entry in job_sources.search_sources(TODAY, 3)}
        self.assertEqual({name: entry["enabled"] for name, entry in found.items()},
                         {"ats:Kranwerk": True, "feed:Amt": True, "feed:Fern": True, "feed:Unklar": False})
        self.assertEqual(net.calls, [])  # no request before a source is asked
        board = found["ats:Kranwerk"]["fetch"]()
        self.assertEqual(board, [{"company": "Kranwerk", "title": "Teamleiter Lager", "location": "Musterstadt",
                                  "url": "https://boards.kranwerk.example/jobs/1", "posted": "2030-06-05", "deadline": None,
                                  "jd": None, "pack": "de"}])  # the title filter of the profile, and the employer as the company
        self.assertEqual(found["feed:Amt"]["old"](), 0)
        feed = found["feed:Amt"]["fetch"]()  # the last 3 days: the item of 2030-06-01 is left out
        self.assertEqual((found["feed:Amt"]["old"](), found["ats:Kranwerk"]["old"]()), (1, 0))  # and it is counted
        self.assertEqual([(lead["company"], lead["title"], lead["posted"], lead["deadline"]) for lead in feed],
                         [("Hafenamt Musterstadt", "Lagerleiter (m/w/d)", "2030-06-04", "2030-06-30")])
        with self.assertRaisesRegex(RuntimeError, "^failed: "):
            found["feed:Fern"]["fetch"]()
        self.assertEqual(found["feed:Unklar"]["fetch"](), [])
        self.assertFalse([url for url in net.calls if "unklar" in url])
        self.assertNotIn("place_filter", found["ats:Kranwerk"])  # the board is filtered by its country, not by the place text
        self.assertNotIn("place_filter", found["feed:Amt"])  # an RSS feed
        self.assertNotIn("place_filter", found["feed:Fern"])  # its entry names the country field of a job

    def test_each_source_is_read_by_its_own_call_and_asks_only_its_own_address(self):
        net = self.table()
        search_person(self, [self.board(), source(FEED, FEED_ENTRY, name="Amt"), source(API, API_ENTRY, name="Fern")], net)
        found = {entry["name"]: entry for entry in job_sources.search_sources(TODAY, 3)}
        found["feed:Amt"]["fetch"]()
        self.assertEqual({urllib.parse.urlsplit(url).netloc for url in net.calls}, {urllib.parse.urlsplit(FEED).netloc})

    def test_a_feed_with_a_country_field_or_a_search_by_word_has_no_place_filter(self):
        plain = {key: value for key, value in API_ENTRY.items() if key != "countries"}
        entries = [source(API, API_ENTRY, name="Land"), source(API + "&q={q}", plain, name="Suche"), source(API, plain, name="Liste")]
        search_person(self, entries, Net({}))
        found = {entry["name"]: entry.get("place_filter") for entry in job_sources.search_sources(TODAY, 3)}
        self.assertEqual(found, {"feed:Land": None, "feed:Suche": None, "feed:Liste": True})

    WORLD, LAND = "https://welt.example/jobs?q={q}", "https://welt.example/jobs?q={q}&land=DE"

    def world(self, items, **profile):
        """The names of the sources of one search, and the addresses that they asked for, of a service with a search for
        the whole world and one for a country that holds the worldwide jobs too."""
        entry = {"kind": "json", "title": "title", "link": "{link}"}
        net = Net({url.replace("{q}", "Lagerleiter"): answer([]) for url in (self.WORLD, self.LAND, self.LAND.replace("welt.", "land."))})
        search_person(self, items, net)
        for key, value in {"targets.titles": ["Lagerleiter"], **profile}.items():
            job_sources.settings.set(f"profile.{key}", value)
        shipped = [source(self.WORLD, {**entry, "country_part": "land"}, name="Welt") | {"country": "ZZ"}]
        with mock.patch.object(job_sources, "_world_searches", return_value=shipped):
            found = job_sources.search_sources(TODAY, 3)
            for one in found:
                if one["enabled"]:
                    one["fetch"]()
        return [one["name"] for one in found], [("land" in url) for url in net.calls]

    def test_a_service_with_a_search_for_the_country_and_one_for_the_world_is_asked_one_time_for_each_title(self):
        entry = {"kind": "json", "title": "title", "link": "{link}"}
        world = source(self.WORLD, entry, name="Welt")  # a test writes the country of the run into the entry
        land = source(self.LAND, entry, name="Welt")
        self.assertEqual(self.world([land, world]), (["feed:Welt"], [True]))
        self.assertEqual(self.world([world, land]), (["feed:Welt"], [True]))
        self.assertEqual(self.world([world]), (["feed:Welt"], [False]))  # one of them alone is asked as before
        self.assertEqual(self.world([land]), (["feed:Welt"], [True]))
        off = lambda one: {**one, "status": {"api": {**one["status"]["api"], "state": "unclear", "switched_on": False}}}  # noqa: E731
        self.assertEqual(self.world([off(land), world])[1], [False])  # a country search that is off replaces nothing
        self.assertEqual(self.world([land, off(world)])[1], [True])
        self.assertEqual(self.world([off(land), off(world)])[1], [])
        other = source(self.LAND.replace("welt.", "land."), entry, name="Andere")
        self.assertEqual(self.world([other, world])[0], ["feed:Andere", "feed:Welt"])  # another service

    def test_the_search_for_the_world_stays_when_the_user_looks_in_more_countries_than_the_country_search_names(self):
        entry = {"kind": "json", "title": "title", "link": "{link}"}
        both = [source(self.LAND, entry, name="Welt"), source(self.WORLD, entry, name="Welt") | {"country": "ZZ"}]
        self.assertEqual(self.world(both, places=["Berlin", "remote"])[1], [True])
        self.assertEqual(self.world(both, places=["Berlin", "Italy"])[1], [True, False])
        named = [both[0], source(self.WORLD, {**entry, "countries": "c"}, name="Welt") | {"country": "ZZ"}]  # its reader keeps the countries of the pack only
        self.assertEqual(self.world(named, places=["Berlin", "Italy"])[1], [True])

    def test_two_packs_with_the_same_search_ask_it_one_time_and_each_keeps_the_jobs_of_its_countries(self):
        entry = source(API, API_ENTRY, name="Fern")
        jobs = [remote(1, "Lagerleiter", places=["Germany"]), remote(2, "Lagerleiter", places=["Italy"])]
        pages = {API.replace("{n}", "0"): answer({"jobs": jobs})}

        def slow(url):  # the two packs ask at the same time
            time.sleep(0.05)
            return net(url)

        for net, given in ((Net(pages), {"de": [1], "it": [2]}), (Net({}), {})):  # an answer; a refusal: each pack gets the error
            search_person(self, [entry], slow)
            folder = os.path.join(job_sources.settings.path("my"), "region")
            shutil.copytree(os.path.join(folder, "de"), os.path.join(folder, "it"))
            job_sources.settings.set("region.it.countries", ["IT"])
            job_sources.settings.set("region.it.country_names", ["Italy", "Italia"])
            job_sources.settings.set("profile.regions", ["de", "it"])
            job_sources.settings.set("profile.targets.titles", ["Lagerleiter"])
            found = job_sources.search_sources(TODAY, 3)
            self.assertEqual(len(found), 2)
            with ThreadPoolExecutor(2) as pool:
                answers = {one["pack"]: pool.submit(one["fetch"]) for one in found}
            self.assertEqual({pack: [int(job["url"].rsplit("/", 1)[1]) for job in one.result()]
                              for pack, one in answers.items() if not one.exception()}, given)
            self.assertTrue(net.calls)
            self.assertEqual(len(net.calls), len(set(net.calls)), net.calls)

    def test_the_shared_pack_for_remote_work_names_the_part_of_the_address_for_a_country(self):
        marked = {one["name"]: one["feed"]["country_part"] for one in job_sources._world_searches()}
        self.assertEqual(marked, {"Himalayas": "country", "Jobicy": "geo"})
        with open(os.path.join(job_sources.settings.ROOT, "regions", "it", "sources.json"), encoding="utf-8") as f:
            italy = json.load(f)["sources"]
        for name, part in marked.items():  # the country search of the shipped pack of Italy is found by it
            self.assertTrue([one for one in italy if one.get("name") == name and f"{part}=" in one["address"]], name)

    def test_two_entries_with_one_name_are_one_source(self):
        net = self.table()
        search_person(self, [self.board(), self.board(address=BOARD + "?b", state="unclear")], net)
        found = job_sources.search_sources(TODAY, 3)
        self.assertEqual([(entry["name"], entry["enabled"]) for entry in found], [("ats:Kranwerk", True)])

    def test_a_site_that_names_no_employer_on_its_ad_pages_gives_the_company_of_its_entry(self):
        status = {"state": "allowed", "quote": "The deciding sentence.", "link": "https://vermittler.example/terms", "read": "2030-06-01"}
        site = lambda name, **page: {"reader": "pages", "name": name, "address": f"https://{name}.example/jobs", "country": "DE",  # noqa: E731
                                     "page": {"kind": "list", "link": "x", **page}, "status": {"pages": status}}
        search_person(self, [site("vermittler", company="Vermittler Beispiel"), site("boerse")], self.table())
        lines = [{"source": name, "title": title, "url": f"https://{name}.example/jobs/1", "location": "", "posted": "", **more}
                 for name, title, more in (("vermittler", "Teamleiter Lager", {}), ("vermittler", "Lagerleiter", {"company": "Kranwerk", "page": {"status": 200, "text": "x"}}),
                                           ("boerse", "Teamleiter Lager", {"jd": "The text", "page": {"status": 200, "text": "x"}}))]
        with mock.patch.object(job_sources.job_employer, "run",
                               lambda pack, since, only, first: [line for line in lines if line["source"] == only]):
            found = {entry["name"]: entry["fetch"]() for entry in job_sources.search_sources(TODAY, 3)}
        self.assertEqual([lead["company"] for lead in found["site:vermittler"]], ["Vermittler Beispiel", "Kranwerk"])
        self.assertEqual([lead["company"] for lead in found["site:boerse"]], ["boerse"])  # no employer: the name of the source
        self.assertNotIn("page", found["site:vermittler"][0])
        self.assertEqual(found["site:vermittler"][1]["page"], {"status": 200, "text": "x"})  # read already, with no text of the ad
        self.assertNotIn("page", found["site:boerse"][0])  # its text is there
        marks = [lead.get("stand_in") for name in ("site:vermittler", "site:boerse") for lead in found[name]]
        self.assertEqual(marks, [None, None, True])  # only the lead whose company is the name of its source has the mark

    def test_a_feed_that_names_no_employer_gives_the_search_its_ads_under_the_name_of_the_source(self):
        import job_pass
        item = "<item><title>Lagerleiter</title><link>https://stellen.amt.example/stelle/%d</link><pubDate>%s</pubDate></item>"
        net = Net({FEED: rss(item % (1, "Tue, 04 Jun 2030 08:00:00 +0200"), item % (2, "Wed, 05 Jun 2030 08:00:00 +0200"))})
        search_person(self, [source(FEED, {"kind": "rss"}, name="Amt")], net)
        feed = job_sources.search_sources(TODAY, 3)[0]
        usable, note, failed = job_pass._fetched(feed, TODAY)  # the intake of the search
        self.assertEqual(([lead["company"] for lead in usable], note, failed), (["Amt", "Amt"], None, False))

    def test_one_name_in_two_packs_is_two_sources(self):
        net = self.table()
        search_person(self, [self.board()], net)
        my = os.environ[job_sources.settings.VARIABLE]
        shutil.copytree(os.path.join(my, "region", "de"), os.path.join(my, "region", "at"))
        job_sources.settings.set("profile.regions", "de,at")
        found = job_sources.search_sources(TODAY, 3)
        self.assertEqual([(entry["name"], entry["pack"]) for entry in found], [("ats:Kranwerk", "de"), ("ats:Kranwerk (at)", "at")])
        self.assertEqual([lead["pack"] for entry in found for lead in entry["fetch"]()], ["de", "at"])


class Part(Case):
    """The link to the readers of the optional part. The reader here is a stand-in that makes no request."""

    GUEST = "https://guest.linkedin/api"  # no ending of a real domain
    JOB = "https://guest.linkedin/jobs/view/4001"
    STAND_IN = ("import json, sys\n"
                "if sys.argv[1] == 'page':\n"
                "    print(json.dumps({'status': 404, 'text': sys.argv[2]}))\n"
                "    sys.exit(%d)\n"
                "print(json.dumps({'status': '%s', 'error': 'why'}))\n"
                "for n in range(%d):\n"
                "    print(json.dumps({'company': 'Kranwerk', 'title': 'Lagerleiter', 'location': '', 'posted': None,\n"
                "                      'url': sys.argv[2] + sys.argv[3], 'jd': '<p>Text</p>'}))\n")

    def person(self, on=True, reader=(0, "ok", 1)):
        status = {"state": "forbidden", "quote": "The deciding sentence.", "link": self.GUEST, "read": "2030-06-01", "switched_on": on}
        self.items = [{"reader": "api", "name": "Gast", "address": self.GUEST, "country": "DE", "status": {"api": status}}]
        search_person(self, self.items, Net({}))
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        if reader:
            with open(os.path.join(folder, "linkedin.py"), "w", encoding="utf-8") as f:
                f.write(self.STAND_IN % reader)
        real = job_sources.settings.path
        patch = mock.patch.object(job_sources.settings, "path", lambda name, *more: folder if name == "restricted-sources" else real(name, *more))
        patch.start()
        self.addCleanup(patch.stop)

    def refuse(self, url):
        raise PermissionError("the host is on the list of hosts that are not read")

    def test_a_switched_on_reader_of_the_part_is_one_source_of_the_search(self):
        self.person()
        found = job_sources.search_sources(TODAY, 3)
        self.assertEqual([(entry["name"], entry["enabled"], entry["pack"]) for entry in found], [("part:Gast", True, "de")])
        self.assertEqual(found[0]["fetch"](), [{"company": "Kranwerk", "title": "Lagerleiter", "location": "", "url": "de3",
                                               "posted": None, "deadline": None, "jd": "<p>Text</p>", "pack": "de"}])

    def test_a_second_entry_of_the_source_that_is_off_is_no_source_and_the_text_is_read_as_utf_8(self):
        self.person()
        off = json.loads(json.dumps(self.items[0]))
        off.update(name="Aus", address=self.GUEST + "/two")
        off["status"]["api"]["switched_on"] = False
        job_sources.settings.set(".".join(("sources", "de", "sources")), [*self.items, off])
        self.assertEqual([entry["name"] for entry in job_sources.search_sources(TODAY, 3)], ["part:Gast"])
        run = mock.Mock(return_value=mock.Mock(returncode=0, stdout=""))
        job_sources._part(os.devnull, "page", self.JOB, run=run)
        self.assertEqual(run.call_args.kwargs["encoding"], "utf-8")

    def test_a_reader_of_the_part_runs_with_the_python_of_the_project_environment_when_it_is_there(self):
        run = mock.Mock(return_value=mock.Mock(returncode=0, stdout=""))
        with tempfile.TemporaryDirectory() as repo, mock.patch.object(job_sources.settings, "ROOT", repo):
            job_sources._part(os.devnull, "page", self.JOB, run=run)
            self.assertEqual(run.call_args.args[0][0], sys.executable)
            python = os.path.join(repo, ".venv", "bin", "python")
            os.makedirs(os.path.dirname(python))
            os.symlink(sys.executable, python)
            job_sources._part(os.devnull, "page", self.JOB, run=run)
            self.assertEqual(run.call_args.args[0][0], python)

    def test_with_no_switch_or_no_reader_file_there_is_no_such_source(self):
        for values in ({"on": False}, {"reader": None}):
            with self.subTest(values=values):
                self.person(**values)
                self.assertEqual(job_sources.search_sources(TODAY, 3), [])
                self.assertIsNone(job_sources.part_reader(self.items, self.JOB))
                with self.assertRaises(PermissionError):
                    job_sources.page_check(self.items, self.refuse)(self.JOB)

    def test_a_block_with_no_lead_is_the_error_of_the_source_and_a_block_with_leads_gives_them(self):
        self.person(reader=(0, "blocked", 0))
        with self.assertRaisesRegex(RuntimeError, "^blocked: why$"):
            job_sources.search_sources(TODAY, 3)[0]["fetch"]()
        self.person(reader=(0, "blocked", 1))
        self.assertEqual(len(job_sources.search_sources(TODAY, 3)[0]["fetch"]()), 1)
        with self.assertRaisesRegex(RuntimeError, "^failed: "):
            job_sources.part_search(os.devnull, "de", 3)

    def test_the_first_search_takes_the_answer_of_the_setup_test_one_time_and_asks_nothing_after_a_test_with_no_ad(self):
        self.person()
        day = lambda n: (TODAY - dt.timedelta(days=n)).isoformat()  # noqa: E731
        new, old = ({"title": "Lagerleiter", "url": f"{self.JOB}{n}", "posted": day(n), "jd": "<p>Text</p>"} for n in (1, 5))
        job_sources.keep("de", self.GUEST, TODAY, "ok", "", [new, old])
        fetch = job_sources.search_sources(TODAY, 3)[0]["fetch"]
        self.assertEqual([lead["url"] for lead in fetch()], [self.JOB + "1"])  # the answer of setup: the reader is not asked
        self.assertEqual([lead["url"] for lead in fetch()], ["de3"])  # one time: the next search asks the reader
        job_sources.keep("de", self.GUEST, TODAY, "failed", "the reader gave no answer in 120 seconds and was stopped", [])
        for _ in range(2):  # after a test with no answer or a refusal: no new request on that day
            with self.assertRaisesRegex(RuntimeError, "^failed: the reader gave no answer in 120 seconds.*no second request"):
                fetch()
        later = job_sources.search_sources(TODAY + dt.timedelta(days=1), 3)[0]["fetch"]
        self.assertEqual([lead["url"] for lead in later()], ["de3"])

    def test_a_reader_that_never_answers_is_stopped_after_the_time_of_a_test_and_the_error_names_it(self):
        self.person()
        path = os.path.join(job_sources.settings.path("restricted-sources"), "linkedin.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write("import time\ntime.sleep(60)\n")
        self.assertLessEqual(job_sources.TEST_TIMEOUT, 120)
        with mock.patch.object(job_sources, "TEST_TIMEOUT", 0.5):
            with self.assertRaisesRegex(RuntimeError, "^failed: the reader gave no answer in 0.5 seconds and was stopped$"):
                job_sources.part_search(path, "de", 8, test=True)

    def test_the_test_of_setup_and_a_search_are_two_commands_with_two_times(self):
        run = mock.Mock(return_value=mock.Mock(returncode=0, stdout='{"status": "ok"}'))
        for test, word, seconds in ((True, "test", job_sources.TEST_TIMEOUT), (False, "search", job_sources.PART_TIMEOUT)):
            job_sources.part_search("one.py", "de", 8, run=run, test=test)
            self.assertEqual((run.call_args.args[0][3:], run.call_args.kwargs["timeout"]), ([word, "de", "8"], seconds))

    def test_each_search_of_a_day_asks_the_reader_and_no_lead_is_kept_for_the_day(self):
        self.person()
        day = lambda n: (TODAY - dt.timedelta(days=n)).isoformat()  # noqa: E731
        new, old = ({"title": "Lagerleiter", "url": f"https://guest.linkedin/jobs/view/{n}", "posted": day(n)} for n in (1, 5))

        def answer(*lines):
            return mock.Mock(return_value=mock.Mock(returncode=0, stdout="\n".join(map(json.dumps, lines))))
        search = lambda name, days, run: job_sources.part_search(name + ".py", "de", days, run=run)  # noqa: E731
        first, second = answer({"status": "ok"}, new, old), answer({"status": "ok"}, new)
        self.assertEqual(search("arbeitsagentur", 8, first), [new, old])  # the test of setup
        self.assertEqual(search("arbeitsagentur", 3, second), [new])  # the search of the same day: the answer of its own call
        self.assertEqual((first.call_count, second.call_count), (1, 1))
        self.assertEqual(search("arbeitsagentur", 8, answer({"status": "ok"})), [])
        self.assertEqual(os.listdir(job_sources.settings.path("logs")) if os.path.isdir(job_sources.settings.path("logs")) else [], [])

    def test_the_page_of_a_job_of_the_part_goes_to_its_reader_and_each_other_page_to_the_page_reader(self):
        self.person()
        asked = []
        check = job_sources.page_check(self.items, lambda url: asked.append(url) or (200, "page"))
        self.assertEqual(check(self.JOB), (404, self.JOB))
        self.assertEqual(check("https://de.linkedin/jobs/view/4001"), (404, "https://de.linkedin/jobs/view/4001"))
        self.assertEqual(asked, [])
        self.assertEqual(check(BOARD), (200, "page"))
        self.assertEqual(asked, [BOARD])
        self.assertIsNone(job_sources.part_reader(self.items, "https://lists.xing/jobs/1"))  # the switch of one source opens no other

    def test_the_page_reader_of_a_search_opens_a_link_of_the_user_on_a_site_that_is_off(self):
        self.person()

        def closed(url):
            raise PermissionError("off")
        closed.asked = lambda url: (200, "page")
        check = job_sources.page_check(self.items, closed)
        self.assertRaises(PermissionError, check, BOARD)
        self.assertEqual(check.asked(BOARD), (200, "page"))
        self.assertEqual(check.asked(self.JOB), (404, self.JOB))  # a job page of the part goes to its reader in both cases

    def test_a_refusal_of_the_reader_is_a_block_with_no_other_try(self):
        self.person(reader=(3, "ok", 0))
        asked = []
        check = job_sources.page_check(self.items, asked.append)
        with self.assertRaises(job_sources.job_fetch.Blocked):
            check(self.JOB)
        self.person(reader=(1, "ok", 0))
        with self.assertRaises(OSError):
            job_sources.page_check(self.items, asked.append)(self.JOB)
        self.assertEqual(asked, [])  # the page reader never gets the address


class Inbox(Case):
    def leads(self, *rows, items=()):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "inbox.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n\n".join(json.dumps(row) for row in rows) + "\n")
        return job_sources.inbox(path, list(items))

    def test_a_lead_by_hand_is_kept_with_each_title_and_date(self):
        row = {"company": "Kranwerk", "title": "Buchhalter", "location": "Musterstadt", "url": "https://www.kranwerk.example/jobs/1",
               "posted": "2020-01-01", "jd": "The text of the ad.", "jd_format": "text", "other": 1}
        self.assertEqual(self.leads(row, {"company": "Kranwerk", "title": 7}, "text"), [
            {"company": "Kranwerk", "title": "Buchhalter", "location": "Musterstadt", "url": "https://www.kranwerk.example/jobs/1",
             "posted": "2020-01-01", "deadline": None, "jd": "The text of the ad.", "jd_format": "text"},
            {"company": "Kranwerk", "title": "", "location": "", "url": None, "posted": None, "deadline": None, "jd": None,
             "jd_format": "html"}, None])

    def test_a_missing_file_gives_no_lead(self):
        self.assertEqual(job_sources.inbox(os.path.join(tempfile.gettempdir(), "no-such-folder", "inbox.jsonl"), []), [])

    def test_a_lead_with_a_link_to_a_source_that_is_off_is_kept(self):
        items = [source("https://stellen.unklar.example/suche", FEED_ENTRY, state="unclear"), source(FEED, FEED_ENTRY)]
        row = lambda url: {"company": "Kranwerk", "title": "Lagerleiter", "url": url}  # noqa: E731
        five = "https://www.%s.example/jobs/view/1" % sources.RESTRICTED[0]
        found = self.leads(row("https://stellen.unklar.example/stelle/1"), row("https://de.stellen.unklar.example/stelle/2"),
                           row(five), row("https://stellen.amt.example/stelle/3"), row("https://www.kranwerk.example/jobs/4"),
                           items=items)
        self.assertEqual(len(found), 5)  # a person chose each of them: the search takes each one in
        self.assertFalse([lead for lead in found if "refused" in lead])


class Command(Case):
    def run_it(self, *args, files=None):
        with tempfile.TemporaryDirectory() as my:
            for name, data in (files or {}).items():
                os.makedirs(os.path.dirname(os.path.join(my, name)), exist_ok=True)
                with open(os.path.join(my, name), "w", encoding="utf-8") as f:
                    json.dump({"format": 1, **data}, f)
            return subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "job_sources.py"), *args],
                                  capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                  env={**os.environ, "AFMAJ_MY": my})

    def test_the_command_prints_the_lines_as_json_and_makes_no_request_for_a_source_that_is_off(self):
        done = self.run_it("de", "--since", "2030-06-01", files={
            "region/de/sources.json": {"sources": [source(LEADS, {"kind": "adzuna"}), source(FEED, FEED_ENTRY, state="unclear")]}})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([(line["source"], line["status"]) for line in map(json.loads, done.stdout.splitlines())],
                         [("Adzuna", "off"), ("Quelle", "off")])

    def test_a_wrong_call_prints_the_usage(self):
        for args in ((), ("de", "x"), ("--since", "today", "de"), ("--unknown",)):
            self.assertEqual(self.run_it(*args).returncode, 2)

    def test_a_status_file_with_a_problem_stops_the_command(self):
        done = self.run_it("de", files={"region/de/sources.json": {"sources": [{"reader": "api"}]}})
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stdout, "")


if __name__ == "__main__":
    unittest.main()
