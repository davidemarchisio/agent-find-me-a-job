#!/usr/bin/env python3
"""Tests of scripts/fetch_ats.py: the ATS readers, driven by the sources of a pack.

The network is a table of invented answers: no test opens an address. Each host name is
invented and has no ending of a real domain. Each employer, title and place is invented.

Run: python3 scripts/test_fetch_ats.py
"""
import datetime as dt
import inspect
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import fetch_ats  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402

TODAY = dt.date(2030, 6, 6)
WANTED = frozenset(("de", "germany", "deutschland"))
POSTED = {"today": "Posted Today", "yesterday": "Posted Yesterday", "days_ago": r"Posted (\d+)(\+?) Days? Ago"}
PACK = "de"
RSS = "<rss><channel>%s</channel></rss>"
ITEM = "<item><title>x</title></item>"


def board(ats, address, state="allowed", name=None, **more):
    status = {"state": state, "quote": "The deciding sentence.", "link": address, "read": "2030-06-01", **more}
    one = {"reader": "api", "ats": ats, "address": address, "country": "DE", "status": {"api": status}}
    return {**one, "name": name} if name else one


class Net:
    """The network as a table: address -> (status, body), or a function of (address, body)."""

    def __init__(self, pages=None):
        self.pages, self.calls = pages or {}, []

    def __call__(self, url, body=None):
        self.calls.append((url, body))
        page = self.pages.get(url, (404, b""))
        return page(url, body) if callable(page) else page

    def asked(self, robots_too=False):
        return [url for url, _ in self.calls if robots_too or not url.endswith("/robots.txt")]


def text(*lines):
    return 200, "\n".join(lines).encode()


def answer(data):
    return 200, json.dumps(data).encode()


def read(items, net, **more):
    more.setdefault("countries", ["DE"])
    more.setdefault("names", ["Germany", "Deutschland"])
    more.setdefault("sleep", lambda seconds: None)
    return list(fetch_ats.read(items, get=net, today=TODAY, **more))


def statuses(lines):
    return [(line["source"], line["status"]) for line in lines if "status" in line]


class Case(unittest.TestCase):
    def setUp(self):
        robots.SEEN.clear()


class Parsers(Case):
    """The self-test of the source file, on invented data."""

    def test_a_relative_date_is_read_with_the_words_of_the_pack(self):
        day = lambda words: fetch_ats.relative_day(words, TODAY, POSTED)  # noqa: E731
        self.assertEqual(day("Posted Today"), "2030-06-06")
        self.assertEqual(day("Posted Yesterday"), "2030-06-05")
        self.assertEqual(day("Posted 3 Days Ago"), "2030-06-03")
        self.assertEqual(day("Posted 30+ Days Ago"), "2030-05-06")
        self.assertEqual(day("Neu"), "")
        self.assertEqual(day(None), "")

    def test_a_relative_date_is_empty_without_the_words_or_with_a_bad_expression(self):
        self.assertEqual(fetch_ats.relative_day("Posted Today", TODAY, {}), "")
        self.assertEqual(fetch_ats.relative_day("Posted 3 Days Ago", TODAY, {}), "")
        for bad in ("(", "Posted .*", r"(Posted) \d+ Days Ago", 7):
            self.assertEqual(fetch_ats.relative_day("Posted 3 Days Ago", TODAY, {"days_ago": bad}), "", bad)

    def test_greenhouse(self):
        found = fetch_ats.parse_greenhouse(json.dumps({"jobs": [
            {"title": "Lagerleiter", "absolute_url": "http://g/1", "location": {"name": "Musterstadt"},
             "first_published": "2030-06-02T10:30:55-04:00"}]}))
        self.assertEqual(found, [{"title": "Lagerleiter", "url": "http://g/1", "location": "Musterstadt",
                                  "posted": "2030-06-02"}])

    def test_ashby(self):
        found = fetch_ats.parse_ashby(json.dumps({"jobs": [
            {"title": "Lagerleiter", "jobUrl": "http://a/1", "location": "Musterstadt Office",
             "publishedAt": "2030-05-13T13:48:21.468+00:00"}]}), WANTED)
        self.assertEqual((found[0]["posted"], found[0]["url"]), ("2030-05-13", "http://a/1"))

    def test_lever_gives_the_date_from_milliseconds(self):
        found = fetch_ats.parse_lever(json.dumps([
            {"text": "Lagerleiter", "hostedUrl": "http://l/1", "categories": {"location": "Remote"},
             "createdAt": 1762387200123}]))
        self.assertEqual((found[0]["posted"], found[0]["location"]), ("2025-11-06", "Remote"))

    def test_personio_makes_the_job_link_on_the_host_of_the_board(self):
        found = fetch_ats.parse_personio(
            "<workzag-jobs><position><id>42</id><office>Musterstadt</office><name>Lagerleiter</name>"
            "<createdAt>2030-06-06T12:21:26+00:00</createdAt></position></workzag-jobs>", "http://one.ats-two/xml")
        self.assertEqual(found, [{"title": "Lagerleiter", "url": "http://one.ats-two/job/42",
                                  "location": "Musterstadt", "posted": "2030-06-06"}])

    def test_a_job_holds_its_ad_text_when_the_answer_of_the_board_holds_it(self):
        green = fetch_ats.parse_greenhouse(json.dumps({"jobs": [
            {"title": "Lagerleiter", "absolute_url": "http://g/1", "content": "&lt;p&gt;The ad.&lt;/p&gt;"},
            {"title": "Teamleiter Lager", "absolute_url": "http://g/2", "content": " "}]}))
        self.assertEqual((green[0]["jd"], "jd" in green[1]), ("&lt;p&gt;The ad.&lt;/p&gt;", False))
        ashby = fetch_ats.parse_ashby(json.dumps({"jobs": [
            {"title": "Lagerleiter", "jobUrl": "http://a/1", "descriptionHtml": "<p>The ad.</p>"}]}), WANTED)
        self.assertEqual(ashby[0]["jd"], "<p>The ad.</p>")
        lever = fetch_ats.parse_lever(json.dumps([
            {"text": "Lagerleiter", "hostedUrl": "http://l/1", "description": "<p>About.</p>", "additional": "<p>More.</p>",
             "lists": [{"text": "Tasks", "content": "<li>Lead the team</li>"}, "no part"]}]))
        self.assertEqual(lever[0]["jd"], "<p>About.</p><h3>Tasks</h3><li>Lead the team</li><p>More.</p>")
        personio = fetch_ats.parse_personio(
            "<workzag-jobs><position><id>42</id><name>Lagerleiter</name><jobDescriptions>"
            "<jobDescription><name>Aufgaben</name><value><![CDATA[<p>Das Team leiten</p>]]></value></jobDescription>"
            "<jobDescription><name>Profil</name><value>Erfahrung</value></jobDescription>"
            "</jobDescriptions></position></workzag-jobs>", "http://one.ats-two/xml")
        self.assertEqual(personio[0]["jd"], "<h3>Aufgaben</h3><p>Das Team leiten</p><h3>Profil</h3>Erfahrung")

    def test_smartrecruiters(self):
        found, total = fetch_ats.parse_smartrecruiters(json.dumps({"totalFound": 1, "content": [
            {"id": "7", "name": "Lagerleiter", "location": {"fullLocation": "Musterstadt"},
             "releasedDate": "2030-06-04T20:31:10.815Z"}]}), "musterlager", WANTED)
        self.assertEqual(total, 1)
        self.assertEqual(found[0]["url"], fetch_ats.SR_JOB % ("musterlager", "7"))

    def test_workday(self):
        found, total = fetch_ats.parse_workday(json.dumps({"total": 1, "jobPostings": [
            {"title": "Lagerleiter", "externalPath": "/L_R1", "locationsText": "Musterstadt",
             "postedOn": "Posted 2 Days Ago"}]}), "http://ats-four/Ext", TODAY, POSTED)
        self.assertEqual((found[0]["url"], found[0]["posted"]),
                         ("http://ats-four/Ext/L_R1", "2030-06-04"))

    def test_recruitee_keeps_the_ad_text(self):
        found = fetch_ats.parse_recruitee(json.dumps({"offers": [
            {"title": "Lagerleiter", "careers_url": "http://r/o/1", "location": "Musterstadt",
             "published_at": "2030-06-06 09:12:16 UTC", "description": "<p>About</p>",
             "requirements": "<p>Needs</p>"}]}))
        self.assertEqual(found, [{"title": "Lagerleiter", "url": "http://r/o/1", "location": "Musterstadt",
                                  "posted": "2030-06-06", "jd": "<p>About</p><p>Needs</p>"}])

    def test_teamtailor(self):
        space = fetch_ats.TT[1:-1]
        found = fetch_ats.parse_teamtailor(
            '<rss xmlns:tt="%s"><channel><item><title>Lagerleiter</title>'
            '<description>&lt;p&gt;JD&lt;/p&gt;</description><pubDate>Mon, 21 Oct 2030 16:04:13 +0200'
            '</pubDate><link>http://t/jobs/1</link><tt:locations><tt:location>'
            '<tt:name>HQ</tt:name><tt:city>Musterstadt</tt:city></tt:location></tt:locations></item>'
            '<item><title>Teamleiter</title><link>http://t/jobs/2</link></item></channel></rss>' % space)
        self.assertEqual(found, [
            {"title": "Lagerleiter", "url": "http://t/jobs/1", "location": "Musterstadt", "posted": "2030-10-21",
             "jd": "<p>JD</p>"},
            {"title": "Teamleiter", "url": "http://t/jobs/2", "location": "", "posted": "", "jd": ""}])

    def test_a_date_of_a_feed_that_cannot_be_read_is_empty(self):
        self.assertEqual((fetch_ats.rfc_day("not a date"), fetch_ats.rfc_day(None)), ("", ""))


class Pages(Case):
    def test_teamtailor_reads_the_next_page_after_a_full_one(self):
        calls = []

        def http(url, body=None):
            calls.append(url)
            return RSS % (ITEM * (fetch_ats.TT_PAGE if len(calls) == 1 else 3))

        found, truncated = fetch_ats.fetch("teamtailor", "http://ats-five/jobs.rss", http)
        self.assertEqual((len(found), truncated), (fetch_ats.TT_PAGE + 3, False))
        self.assertEqual(calls[1], "http://ats-five/jobs.rss?offset=%d" % fetch_ats.TT_PAGE)

    def test_teamtailor_stops_at_the_page_limit(self):
        calls = []

        def http(url, body=None):
            calls.append(url)
            return RSS % (ITEM * fetch_ats.TT_PAGE)

        found, truncated = fetch_ats.fetch("teamtailor", "http://ats-five/jobs.rss", http)
        self.assertTrue(truncated)
        self.assertEqual(len(calls), fetch_ats.TT_MAX_PAGES)

    def test_recruitee_with_no_job(self):
        self.assertEqual(fetch_ats.fetch("recruitee", "http://ats-six/api/offers/", lambda url: '{"offers": []}'),
                         ([], False))

    def test_workday_reads_all_pages_when_the_total_is_on_the_first_page_only(self):
        bodies = []

        def http(url, body=None):
            bodies.append(body)
            return json.dumps({"total": 45 if body["offset"] == 0 else 0, "jobPostings": [
                {"title": "x", "externalPath": "/b%d" % i}
                for i in range(body["limit"] if body["offset"] < 40 else 5)]})

        found, truncated = fetch_ats.fetch("workday", "http://ats-four/wday/cxs/tenant/Ext/jobs", http,
                                           ["de"], WANTED, POSTED, TODAY)
        self.assertEqual((len(found), truncated, len(bodies)), (45, False, 4))  # the facet question, then 3 pages
        self.assertTrue(all(body["appliedFacets"] == {} for body in bodies))  # no country value: each country
        self.assertEqual(found[0]["url"], "http://ats-four/Ext/b0")

    def test_workday_asks_for_the_country_of_the_pack_when_the_board_has_that_value(self):
        bodies = []

        def http(url, body=None):
            bodies.append(body)
            return json.dumps({"total": 1, "facets": [{"facetParameter": "Country", "values": [
                {"descriptor": "France", "id": "fr1"}, {"descriptor": "Germany", "id": "de1"}]}],
                "jobPostings": [{"title": "x", "externalPath": "/b1"}]})

        found, _ = fetch_ats.fetch("workday", "http://ats-four/wday/cxs/tenant/Ext/jobs", http,
                                   ["de"], WANTED, POSTED, TODAY)
        self.assertEqual((len(found), bodies[-1]["appliedFacets"]), (1, {"Country": ["de1"]}))

    def test_smartrecruiters_reads_on_after_a_page_of_only_foreign_jobs(self):
        calls = []

        def http(url, body=None):
            calls.append(url)
            return json.dumps({"totalFound": 150, "content": [
                {"id": str(len(calls)), "name": "x", "location": {"country": "fr" if len(calls) == 1 else "de"}}]})

        address = "http://ats-three/v1/companies/musterlager/postings"
        found, _ = fetch_ats.fetch("smartrecruiters", address, http, ["de"], WANTED)
        self.assertEqual([job["url"] for job in found], [fetch_ats.SR_JOB % ("musterlager", "2")])
        self.assertEqual(calls, [address + "?limit=100&offset=0&country=de", address + "?limit=100&offset=100&country=de"])

    def test_smartrecruiters_asks_for_no_country_when_the_pack_has_two(self):
        calls = []

        def http(url, body=None):
            calls.append(url)
            return json.dumps({"totalFound": 1, "content": []})

        fetch_ats.fetch("smartrecruiters", "http://ats-three/v1/companies/musterlager/postings", http, ["de", "at"])
        self.assertNotIn("country", calls[0])

    def test_smartrecruiters_stops_at_the_page_limit(self):
        calls = []

        def http(url, body=None):
            calls.append(url)
            return json.dumps({"totalFound": 10 ** 9, "content": []})

        found, truncated = fetch_ats.fetch("smartrecruiters", "http://ats-three/v1/companies/musterlager/postings", http)
        self.assertEqual((truncated, len(calls)), (True, fetch_ats.SR_MAX_PAGES))

    def test_an_address_of_another_form_is_refused_before_a_request(self):
        for ats, address in (("workday", "http://ats-four/Ext"), ("smartrecruiters", "http://ats-three/musterlager"),
                             ("nothing", "http://ats-nine/jobs")):
            with self.assertRaises(ValueError):
                fetch_ats.fetch(ats, address, lambda *a: self.fail("a request was made"))


class PlaceFilter(Case):
    def test_a_job_is_kept_with_a_country_of_the_pack_or_with_no_country(self):
        place = lambda country, *more: {  # noqa: E731
            "address": {"postalAddress": {"addressCountry": country}},
            "secondaryLocations": [{"address": {"postalAddress": {"addressCountry": c}}} for c in more]}
        found = fetch_ats.parse_ashby(json.dumps({"jobs": [{"title": t, "jobUrl": t, "location": "", **where}
                                                           for t, where in (
            ("here", place("Germany")), ("abroad", place("France")), ("two places", place("Spain", "Germany")),
            ("far", place("United States")), ("none", {}))]}), WANTED)
        self.assertEqual([job["title"] for job in found], ["here", "two places", "none"])
        found, total = fetch_ats.parse_smartrecruiters(json.dumps({"totalFound": 3, "content": [
            {"id": "1", "name": "here", "location": {"country": "de"}},
            {"id": "2", "name": "abroad", "location": {"country": "es"}},
            {"id": "3", "name": "none", "location": {}}]}), "x", WANTED)
        self.assertEqual(([job["title"] for job in found], total), (["here", "none"], 3))

    def test_the_countries_come_from_the_caller_and_not_from_the_code(self):
        jobs = json.dumps({"jobs": [
            {"title": "one", "jobUrl": "u", "address": {"postalAddress": {"addressCountry": "Germany"}}},
            {"title": "two", "jobUrl": "u", "address": {"postalAddress": {"addressCountry": "Portugal"}}}]})
        net = Net({"http://ats-one/list": (200, jobs.encode())})
        lines = read([board("ashby", "http://ats-one/list")], net, countries=["PT"], names=["Portugal"])
        self.assertEqual([line["title"] for line in lines[1:]], ["two"])


class TitleFilter(Case):
    def test_a_title_is_kept_with_a_title_word_and_without_a_skip_word(self):
        words, skip = ["lager", "logisti", "PM", "C++"], ["praktik", "junior"]
        for title in ("Lagerleiter (m/w/d)", "Leiter Lagerlogistik", "Head of LOGISTICS", "Senior PM", "C++ Entwickler"):
            self.assertTrue(fetch_ats.on_track(title, words, skip), title)
        for title in ("Buchhalter (m/w/d)", "Junior Lagerleiter", "Praktikum Logistik", "Shipment planner", None):
            self.assertFalse(fetch_ats.on_track(title, words, skip), title)

    def test_no_title_word_keeps_each_title_that_has_no_skip_word(self):
        self.assertTrue(fetch_ats.on_track("Buchhalter", [], ["junior"]))
        self.assertFalse(fetch_ats.on_track("Junior Buchhalter", [], ["junior"]))

    def test_an_unwanted_title_drops_whole_words_only_and_the_longest_title_decides(self):
        unwanted = ["Leiter Logistik", "Stellvertretender Lagerleiter"]
        values = {"profile.targets.titles": ["Lagerleiter", "Stellvertretender Leiter Logistik"], "profile.targets.unwanted_titles": unwanted}
        with mock.patch.object(fetch_ats, "_optional", lambda key, default: values.get(key, default)):
            for skip in ([], unwanted):  # a profile of an older accept holds the unwanted titles in the skip words too
                for title in ("Lagerleiter Logistik (m/w/d)", "Leiter Logistikzentrum", "Lagerleiter / Leiter Logistik",
                              "Stellvertretender Leiter Logistik", "Teamleiter Logistik"):
                    self.assertTrue(fetch_ats.on_track(title, ["leiter"], skip), title)
                for title in ("Leiter Logistik (m/w/d)", "LEITER  LOGISTIK Nord", "Stellvertretender Lagerleiter", "Leiter - Logistik"):
                    self.assertFalse(fetch_ats.on_track(title, ["leiter"], skip), title)

    def test_the_reader_filters_the_titles_and_all_titles_turns_the_filter_off(self):
        jobs = json.dumps({"jobs": [{"title": t, "absolute_url": "http://g/" + t, "first_published": day}
                                    for t, day in (("Lagerleiter", "2030-06-01"), ("Buchhalter", "2030-06-01"),
                                                   ("Lagerist", "2030-01-01"), ("Lagerhelfer", None))]})
        items = [board("greenhouse", "http://ats-one/v1/boards/one/jobs", name="Musterlager")]
        net = Net({"http://ats-one/v1/boards/one/jobs": (200, jobs.encode())})
        lines = read(items, net, words=["lager"], since="2030-05-01")
        self.assertEqual(lines[0], {"source": "Musterlager", "status": "ok", "jobs": 2, "error": "", "all": len(json.loads(jobs)["jobs"]), "old": 1})
        self.assertEqual([(line["source"], line["title"]) for line in lines[1:]],
                         [("Musterlager", "Lagerleiter"), ("Musterlager", "Lagerhelfer")])  # no date: kept
        robots.SEEN.clear()
        self.assertEqual(read(items, net, words=["lager"], all_titles=True)[0]["jobs"], 4)


class Status(Case):
    """Which board is read. The acceptance tests of the reader."""

    BOARDS = {"smartrecruiters": "http://ats-three/v1/companies/musterlager/postings",
              "workday": "http://ats-four/wday/cxs/tenant/Ext/jobs", "recruitee": "http://ats-six/api/offers/"}

    def test_each_ats_is_read_by_default_and_no_ats_needs_a_switch_of_its_own(self):
        """A board of each of the eight systems is read as setup writes it: allowed, or unclear and on by default."""
        self.assertEqual(len(fetch_ats.ATS), 8)
        for ats, address in self.BOARDS.items():
            for state, more in (("allowed", {}), ("unclear", {"switched_on": True, "by_default": True})):
                net = Net()
                lines = read([board(ats, address, state, **more)], net)
                self.assertNotEqual(statuses(lines), [(address, "off")], (ats, state))
                self.assertTrue(net.calls and all(url.startswith(address) for url, _ in net.calls), (ats, state))

    def test_a_board_of_these_three_systems_is_read_and_gives_its_jobs(self):
        address = self.BOARDS["recruitee"]
        offer = {"title": "Lagerleiter", "careers_url": "http://ats-six/o/lagerleiter", "published_at": "2030-06-01 08:00:00 UTC"}
        lines = read([board("recruitee", address, name="one")], Net({address: answer({"offers": [offer]})}))
        self.assertEqual(statuses(lines), [("one", "ok")])
        self.assertEqual([line["title"] for line in lines[1:]], ["Lagerleiter"])

    def test_the_user_can_switch_one_board_off_and_the_other_board_is_read(self):
        address = self.BOARDS["recruitee"]
        net = Net({address: answer({"offers": []})})
        off = board("recruitee", "http://ats-six/other/api/offers/", "unclear", switched_on=False, name="other")
        lines = read([board("recruitee", address, "unclear", switched_on=True, by_default=True, name="one"), off], net)
        self.assertEqual(statuses(lines), [("one", "ok"), ("other", "off")])
        self.assertEqual(net.asked(robots_too=True), [address])

    def test_a_board_with_no_switch_that_is_on_is_off(self):
        for state in ("unclear", "forbidden", "blocked"):
            net = Net()
            lines = read([board("greenhouse", "http://ats-one/list", state)], net)
            self.assertEqual((statuses(lines), net.calls), ([("http://ats-one/list", "off")], []), state)

    def test_a_board_with_no_status_or_an_unknown_ats_is_off(self):
        no_status = {**board("lever", "http://ats-one/list"), "status": {}}
        net = Net()
        lines = read([no_status, board("nothing", "http://ats-nine/list")], net)
        self.assertEqual(([status for _, status in statuses(lines)], net.calls), (["off", "off"], []))

    def test_a_blocked_source_on_the_host_closes_the_host_for_each_board(self):
        net = Net()
        lines = read([board("greenhouse", "http://ats-one/a"), board("greenhouse", "http://ats-one/b", "blocked")], net)
        self.assertEqual(([status for _, status in statuses(lines)], net.calls), (["off", "off"], []))

    def test_a_source_that_is_no_employer_board_is_not_read(self):
        feed = {key: value for key, value in board("x", "http://feed-one/jobs").items() if key != "ats"}
        net = Net()
        self.assertEqual((read([feed], net), net.calls), ([], []))


class Robots(Case):
    def test_the_robots_txt_of_a_board_is_not_asked_and_a_host_that_forbids_all_pages_still_gives_its_jobs(self):
        """The list of a board is an interface for programs. robots.txt is for the pages of a site:
        the page reader asks it, and this reader does not."""
        xml = b"<workzag-jobs><position><id>1</id><name>Lagerleiter</name></position></workzag-jobs>"
        net = Net({"http://one.ats-two/xml": (200, xml), "http://two.ats-two/xml": (200, xml),
                   "http://one.ats-two/robots.txt": text("User-agent: *", "Allow: /"),
                   "http://two.ats-two/robots.txt": text("User-agent: *", "Disallow: /")})
        lines = read([board("personio", "http://one.ats-two/xml", name="one"),
                      board("personio", "http://two.ats-two/xml", name="two")], net)
        self.assertEqual(statuses(lines), [("one", "ok"), ("two", "ok")])
        self.assertEqual([line["url"] for line in lines if "url" in line], ["http://one.ats-two/job/1", "http://two.ats-two/job/1"])
        self.assertEqual(net.asked(robots_too=True), ["http://one.ats-two/xml", "http://two.ats-two/xml"])

    def test_a_rule_for_the_name_of_the_tool_and_a_robots_txt_that_cannot_be_read_stop_no_board(self):
        net = Net({"http://ats-five/jobs.rss?offset=0": (200, (RSS % ITEM).encode()), "http://ats-one/list": (200, b"[]"),
                   "http://ats-five/robots.txt": text("User-agent: " + robots.USER_AGENT, "Disallow: /*?offset="),
                   "http://ats-one/robots.txt": (500, b"")})
        lines = read([board("teamtailor", "http://ats-five/jobs.rss", name="five"), board("lever", "http://ats-one/list", name="one")], net)
        self.assertEqual(statuses(lines), [("five", "ok"), ("one", "ok")])
        self.assertFalse([url for url in net.asked(robots_too=True) if url.endswith("/robots.txt")])

    def test_each_address_of_a_board_gets_a_line_in_the_log_of_the_run_that_says_that_robots_txt_is_not_asked(self):
        with tempfile.TemporaryDirectory() as folder:
            log = os.path.join(folder, "fetch.jsonl")
            with mock.patch.dict(os.environ, {robots.LOG: log}):
                read([board("lever", "http://ats-one/list", name="one")], Net({"http://ats-one/list": (200, b"[]")}))
            with open(log, encoding="utf-8") as f:
                lines = [json.loads(line) for line in f]
        self.assertEqual([(line["address"], line["robots"]) for line in lines], [("http://ats-one/list", robots.INTERFACE)])

    def test_a_block_fails_its_one_board_and_the_next_board_on_the_same_host_is_read(self):
        for status in (401, 403, 429):
            robots.SEEN.clear()
            net = Net({"http://ats-one/a": (status, b""), "http://ats-one/b": answer({"jobs": []}),
                       "http://ats-two/c": answer({"jobs": []})})
            lines = read([board("greenhouse", "http://ats-one/a", name="a"), board("greenhouse", "http://ats-one/b", name="b"),
                          board("greenhouse", "http://ats-two/c", name="c")], net)
            self.assertEqual(statuses(lines), [("a", "blocked"), ("b", "ok"), ("c", "ok")])
            self.assertEqual(net.asked(), ["http://ats-one/a", "http://ats-one/b", "http://ats-two/c"])

    def test_only_reads_the_one_board_of_that_name(self):
        net = Net({"http://ats-one/a": answer({"jobs": []}), "http://ats-one/b": answer({"jobs": []})})
        lines = list(fetch_ats.read([board("greenhouse", "http://ats-one/a", name="a"), board("greenhouse", "http://ats-one/b", name="b")],
                                    get=net, only="b"))
        self.assertEqual((statuses(lines), net.asked()), ([("b", "ok")], ["http://ats-one/b"]))

    def test_an_error_gets_one_more_try_after_the_pause_and_the_board_is_read(self):
        again, pause = fetch_ats.job_fetch.again, fetch_ats.job_fetch.RETRY_PAUSE
        for first in ((403, b""), (429, b""), (500, b""), urllib.error.URLError("the connection was lost"), TimeoutError()):
            with self.subTest(first=first):
                robots.SEEN.clear()
                left, waits = [first], []

                def page(url, body, left=left):
                    one = left.pop(0) if left else answer({"jobs": []})
                    if isinstance(one, Exception):
                        raise one
                    return one

                net = Net({"http://ats-one/a": page})
                lines = read([board("greenhouse", "http://ats-one/a", name="a")], again(net, waits.append))
                self.assertEqual(statuses(lines), [("a", "ok")])
                self.assertEqual((net.asked(), waits), (["http://ats-one/a"] * 2, [pause]))  # no new try for a missing robots.txt

    def test_a_block_two_times_fails_the_board_with_no_third_request_and_the_next_board_is_read(self):
        waits = []
        net = Net({"http://ats-one/a": (403, b""), "http://ats-one/b": answer({"jobs": []})})
        lines = read([board("greenhouse", "http://ats-one/a", name="a"), board("greenhouse", "http://ats-one/b", name="b")],
                     fetch_ats.job_fetch.again(net, waits.append))
        self.assertEqual(statuses(lines), [("a", "blocked"), ("b", "ok")])
        self.assertEqual((net.asked(), len(waits)), (["http://ats-one/a"] * 2 + ["http://ats-one/b"], 1))

    def test_the_request_of_this_file_makes_the_new_try_with_the_same_body(self):
        waits = []
        with mock.patch.object(fetch_ats, "_once", side_effect=[(500, b""), (200, b"{}")]) as once:
            self.assertEqual(fetch_ats._get("http://ats-one/list", {"limit": 1}, waits.append), (200, b"{}"))
        self.assertEqual(once.call_args_list, [mock.call("http://ats-one/list", {"limit": 1})] * 2)
        self.assertEqual(waits, [fetch_ats.job_fetch.RETRY_PAUSE])
        self.assertIs(inspect.signature(fetch_ats.read).parameters["get"].default, fetch_ats._get)  # the request of a search

    def test_a_board_that_fails_does_not_stop_the_others(self):
        net = Net({"http://ats-one/a": (200, b"no json"), "http://ats-one/b": (500, b""),
                   "http://ats-one/c": answer({"jobs": []})})
        lines = read([board("greenhouse", "http://ats-one/" + name, name=name) for name in "abc"], net)
        self.assertEqual(statuses(lines), [("a", "failed"), ("b", "failed"), ("c", "ok")])

    def test_a_question_with_a_body_goes_to_the_board_only_and_never_to_a_robots_txt(self):
        address = "http://ats-four/wday/cxs/tenant/Ext/jobs"
        net = Net({address: answer({"total": 0, "jobPostings": []})})
        lines = read([board("workday", address, "unclear", switched_on=True, name="one")], net)
        self.assertEqual(statuses(lines), [("one", "ok")])
        self.assertTrue(all(body is not None for url, body in net.calls if url == address))
        net = Net({address: (302, b"http://ats-seven/jobs"), "http://ats-seven/jobs": answer({"total": 0})})
        read([board("workday", address, "unclear", switched_on=True, name="one")], net)
        self.assertEqual([(url, body) for url, body in net.calls if url != address],  # the first question and one page
                         [("http://ats-seven/jobs", None)] * 2)


class Wait(Case):
    def test_lever_waits_one_second_between_two_calls_and_the_others_do_not_wait(self):
        waits = []
        net = Net({"http://ats-one/%s" % name: (200, b"[]") for name in "abc"})
        net.pages["http://ats-two/list"] = answer({"jobs": []})
        items = [board("lever", "http://ats-one/a"), board("greenhouse", "http://ats-two/list"),
                 board("lever", "http://ats-one/b"), board("greenhouse", "http://ats-two/list"),
                 board("lever", "http://ats-one/c")]
        lines = read(items, net, sleep=waits.append)
        self.assertEqual([status for _, status in statuses(lines)], ["ok"] * 5)
        self.assertEqual(waits, [1.0, 1.0])


class Request(Case):
    def test_a_request_sends_the_one_client_name_and_follows_no_redirect(self):
        sent = {}

        class Answer:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, size):
                return b"{}"

        class Opener:
            def open(self, request, timeout):
                sent.update(request.header_items(), method=request.get_method(), data=request.data)
                return Answer()

        real = fetch_ats.job_fetch._opener
        fetch_ats.job_fetch._opener = lambda *handlers: sent.update(handlers=handlers) or Opener()
        try:
            self.assertEqual(fetch_ats._get("http://ats-one/list"), (200, b"{}"))
            self.assertEqual((sent[robots.HEADER.capitalize()], sent["method"], sent["data"]), (robots.USER_AGENT, "GET", None))
            self.assertTrue(any(isinstance(h, fetch_ats.job_fetch._NoRedirect) for h in sent["handlers"]))
            fetch_ats._get("http://ats-one/list", {"limit": 1})
            self.assertEqual((sent["method"], sent["data"], sent["Content-type"]),
                             ("POST", b'{"limit": 1}', "application/json"))
        finally:
            fetch_ats.job_fetch._opener = real


class Command(Case):
    """The command reads the pack of a personal folder. Each board is off, so it opens no address."""

    def run_command(self, *args, region=None, profile=None):
        with tempfile.TemporaryDirectory() as my:
            pack = os.path.join(my, "region", "de")
            os.makedirs(pack)
            files = {os.path.join(my, "profile.json"): profile or {},
                     os.path.join(pack, "region.json"): region or {"countries": ["DE"], "country_names": ["Germany"]},
                     os.path.join(pack, "sources.json"): {"sources": [
                         board("workday", "http://ats-four/wday/cxs/tenant/Ext/jobs", "unclear", name="Musterlager")]}}
            for path, data in files.items():
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"format": settings.FORMAT, **data}, f)
            return subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "fetch_ats.py"), *args],
                                  capture_output=True, text=True, env={**os.environ, settings.VARIABLE: my},
                                  stdin=subprocess.DEVNULL)

    def test_the_command_prints_one_status_line_for_a_board_that_is_off(self):
        done = self.run_command("de", "--since", "2030-06-01", "--all-titles")
        self.assertEqual(done.returncode, 0, done.stderr)
        line = json.loads(done.stdout)
        self.assertEqual((line["source"], line["status"], line["jobs"]), ("Musterlager", "off", 0))

    def test_the_command_does_not_run_without_the_country_names_of_the_pack(self):
        for names in ({}, {"country_names": []}, {"country_names": [" "]}):
            done = self.run_command("de", region={"countries": ["DE"], **names})
            self.assertEqual((done.returncode, done.stdout), (1, ""), names)
            self.assertIn("missing: region.%s.country_names" % PACK, done.stderr)

    def test_the_command_refuses_a_bad_call(self):
        for args in ((), ("de", "more"), ("de", "--since"), ("de", "--since", "soon"), ("--self-test",)):
            self.assertEqual(self.run_command(*args).returncode, 2, args)


class Settings(Case):
    def test_the_filter_values_are_fields_of_the_settings(self):
        for key in ("profile.targets.title_words", "profile.targets.skip_words", "region.%s.country_names" % PACK,
                    "region.%s.posted_words.today" % PACK):
            settings._split(key)

    def test_the_example_pack_holds_the_country_values(self):
        with open(os.path.join(ROOT, "examples", "person-de", "region", "de", "region.json"), encoding="utf-8") as f:
            pack = json.load(f)
        self.assertTrue(pack["country_names"])
        self.assertEqual(fetch_ats.relative_day("Posted 30+ Days Ago", TODAY, pack["posted_words"]), "2030-05-06")

    def test_the_code_holds_no_country_value(self):
        with open(os.path.join(ROOT, "scripts", "fetch_ats.py"), encoding="utf-8") as f:
            code = f.read().split('"""', 2)[2]
        for value in ("german", "deutsch", "country=de", '"de"', "days ago", ".de/", ".de\""):
            self.assertNotIn(value, code.lower(), value)


if __name__ == "__main__":
    unittest.main()
