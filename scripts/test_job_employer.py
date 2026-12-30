#!/usr/bin/env python3
"""Tests of scripts/job_employer.py: the employer-page reader, driven by the sources of a pack.

The network is a table of invented pages: no test opens an address. Each host name is
invented and has no ending of a real domain. Each employer, title and place is invented.

Run: python3 scripts/test_job_employer.py
"""
import json
import shlex
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_employer  # noqa: E402
import job_fetch  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402
from test_job_flags import make_person  # noqa: E402

PUBLIC = lambda host, port=None, **more: [(socket.AF_INET, 0, 0, "", ("93.184.216.34", 0))]  # noqa: E731
SINCE = "2030-05-20"
WORDS = ["Lager", "Logistik"]
LIST = "http://employer-one/jobs?page={n}"
JOB = "http://employer-one/job/%d"
LIST_PAGE = {"kind": "list", "link": r"/job/\d+$", "first": 1, "pause": 0}


def site(address, page, name="Musterlager GmbH", state="allowed", **more):
    status = {"state": state, "quote": "The deciding sentence.", "link": "http://terms-one/terms",
              "read": "2030-06-01", **more}
    return {"reader": "pages", "name": name, "address": address, "country": "DE", "page": page,
            "status": {"pages": status}}


def ld(**fields):
    return '<html><script type="application/ld+json">%s</script></html>' % json.dumps({"@type": "JobPosting", **fields})


def rows(*numbers, title="Lagerleiter", day="2030-06-01"):
    return "\n".join("| [%s %d](%s) | Musterstadt | %s |" % (title, n, JOB % n, day) for n in numbers)


class Net:
    """get(url) -> (status, bytes) from a table. A robots.txt that is not in it does not
    exist. Each other address that is not in it raises, as a lost connection does."""

    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def __call__(self, url):
        self.asked.append(url)
        if url not in self.pages:
            if url.endswith("/robots.txt"):
                return 404, b""
            raise OSError("down")
        status, text = self.pages[url]
        return status, text.encode()

    def opened(self):
        return [url for url in self.asked if not url.endswith("/robots.txt")]


class Browser:
    """The local reader as a table: address -> Markdown, or an iterator of Markdown texts."""

    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def __call__(self, url):
        self.calls.append(url)
        page = self.pages.get(url, "")
        return 200, url, page if isinstance(page, str) else next(page)


def read(items, pages=None, markdown=None, **more):
    """(lines, net, browser) of one run on invented pages."""
    net, browser = Net(pages or {}), Browser(markdown or {})
    check = job_fetch.make_check(items, net, PUBLIC, readers={job_employer.LIST_READER: browser})
    more.setdefault("sleep", lambda seconds: None)
    return list(job_employer.read(items, check=check, **more)), net, browser


def statuses(lines):
    return [(line["source"], line["status"], line["jobs"]) for line in lines if "status" in line]


def jobs(lines):
    return [line for line in lines if "status" not in line]


class Case(unittest.TestCase):
    def setUp(self):
        robots.SEEN.clear()


class JobData(Case):
    def test_the_job_data_of_a_page_is_found_in_a_graph_and_a_broken_block_is_skipped(self):
        page = ('<script type="application/ld+json">{broken</script><script type="application/ld+json">'
                '{"@graph": [{"@type": "WebPage"}, {"@type": ["Thing", "JobPosting"], "title": "T"}]}</script>')
        self.assertEqual(job_employer.jobposting(page)["title"], "T")
        self.assertIsNone(job_employer.jobposting("<html>no data</html>"))
        long_type = '<script type="application/ld+json">{"@type": "https://schema.org/JobPosting", "title": "I"}</script>'
        self.assertEqual(job_employer.jobposting(long_type)["title"], "I")

    def test_job_data_of_an_odd_form_gives_text_and_no_error(self):
        page = ld(title="Lagerleiter", hiringOrganization=[{"name": "Beispiel Logistik AG"}], datePosted=20300601,
                  jobLocation=[{"address": "Musterstadt"}, {"address": ["x"]}, "Probestadt",
                               {"address": {"addressLocality": "Musterstadt"}}])
        lines, _, _ = read([site(LIST, LIST_PAGE)], {JOB % 1: (200, page)}, {LIST.replace("{n}", "1"): rows(1)})
        self.assertEqual(jobs(lines), [{"source": "Musterlager GmbH", "title": "Lagerleiter", "url": JOB % 1, "page": mock.ANY,
                                        "location": "Musterstadt", "posted": "2030-06-01",
                                        "company": "Beispiel Logistik AG"}])


class SearchByWord(Case):
    SEARCH = "http://employer-one/search?q={q}"

    def test_a_page_source_with_a_search_word_asks_one_page_for_each_title_of_the_user(self):
        page = {"kind": "list", "link": r"/job/\d+$", "pause": 0}
        markdown = {"http://employer-one/search?q=lagerleiter": rows(1, 2),
                    "http://employer-one/search?q=leiter+logistik": rows(2, 3, title="Leiter Logistik")}
        lines, _, browser = read([site(self.SEARCH, page)], markdown=markdown, words=WORDS,
                                 titles=["Lagerleiter", "Leiter Logistik"])
        self.assertEqual(browser.calls, list(markdown))  # one page for each title, the title in the address
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "ok", 3)])  # a job of two titles is one job
        self.assertEqual([job["url"] for job in jobs(lines)], [JOB % 1, JOB % 2, JOB % 3])

    def test_the_search_word_has_the_form_that_a_site_leads_to_no_other_address(self):
        for address, wanted in (("http://employer-one/jobs/q-{q}/", "http://employer-one/jobs/q-capo%20magazzino/"),
                                ("http://employer-one/jobs/?job={q}&n={n}", "http://employer-one/jobs/?job=capo+magazzino&n={n}")):
            self.assertEqual(job_employer.with_word(address, "Capo Magazzino"), wanted)

    def test_a_search_word_in_the_address_and_no_title_of_the_user_fails_with_its_cause_and_no_request(self):
        lines, net, browser = read([site(self.SEARCH, {"kind": "list", "link": r"/job/\d+$"})], titles=[])
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "failed", 0)])
        self.assertIn("{q}", lines[0]["error"])
        self.assertEqual((net.opened(), browser.calls), ([], []))


class SearchByPlace(Case):
    PLACE = {"place_address": "http://employer-one/search?q={q}&where={place}"}
    PAGE = {"kind": "list", "link": r"/job/\d+$", "pause": 0}

    def source(self, page=None, **more):
        return {**site("http://employer-one/search?q={q}", page or self.PAGE), **self.PLACE, **more}

    def test_a_site_with_a_place_address_is_read_one_time_for_each_title_and_each_town_of_the_user(self):
        address = "http://employer-one/search?q=%s&where=%s"
        markdown = {address % ("lagerleiter", "Musterstadt"): rows(1), address % ("leiter+logistik", "Musterstadt"): rows(1, 2),
                    address % ("lagerleiter", "Bad+Probe"): rows(3), address % ("leiter+logistik", "Bad+Probe"): ""}
        lines, _, browser = read([self.source()], markdown=markdown, titles=["Lagerleiter", "Leiter Logistik"],
                                 towns=["Musterstadt", "Bad Probe"])
        self.assertEqual(browser.calls, list(markdown))  # each title in the first town, then each title in the next one
        self.assertEqual((statuses(lines), len(jobs(lines))), ([("Musterlager GmbH", "ok", 3)], 3))

    def test_a_user_with_no_town_gets_the_address_with_no_place(self):
        markdown = {"http://employer-one/search?q=lagerleiter": rows(1)}
        lines, _, browser = read([self.source()], markdown=markdown, titles=["Lagerleiter"], towns=[])
        self.assertEqual((browser.calls, len(jobs(lines))), (list(markdown), 1))
        lines, _, browser = read([site("http://employer-one/search?q={q}", self.PAGE)], markdown=markdown,  # and so does a
                                 titles=["Lagerleiter"], towns=["Musterstadt"])  # source with no place address
        self.assertEqual((browser.calls, len(jobs(lines))), (list(markdown), 1))

    def test_a_town_in_the_path_is_written_as_a_part_of_a_path(self):
        source = {"address": "http://employer-one/q-{q}/", "place_address": "http://employer-one/q-{q}/ci-{place}/?near={place}"}
        self.assertEqual(job_employer.searches(source, ["Koch"], ["Trezzo sull'Adda", "Köln"])[0],
                         ["http://employer-one/q-koch/ci-trezzo-sull-adda/?near=Trezzo+sull%27Adda",
                          "http://employer-one/q-koch/ci-koeln/?near=K%C3%B6ln"])

    def moving(self, place, second, titles, towns, broken=()):
        """The addresses that a site is asked for, when its town address leads to a second one: second(address) or None."""
        asked, source = [], {**self.source(), "address": "http://employer-one/q-{q}/", "place_address": place}

        def browser(url):
            asked.append(url)
            if url in broken:
                raise OSError("down")
            return 200, second(url) or url, rows(len(asked))
        check = job_fetch.make_check([source], Net({}), PUBLIC, readers={job_employer.LIST_READER: browser})
        lines = list(job_employer.read([source], check=check, sleep=lambda seconds: None, titles=titles, towns=towns))
        return asked, lines

    def test_the_second_address_of_a_town_search_gives_its_form_to_the_next_titles_of_the_same_town(self):
        def second(url):
            return url.replace("/ci-", "/re-%s/ci-" % ("nord" if "musterstadt" in url else "west")) if "/re-" not in url else None
        titles, towns = ["Lagerleiter", "Leiter Logistik", "Teamleiter Lager"], ["Musterstadt", "Probestadt"]
        asked, lines = self.moving("http://employer-one/q-{q}/ci-{place}/", second, titles, towns)
        self.assertEqual(asked, ["http://employer-one/q-%s/%s/" % (word, town) for first, town in
                                 (("ci-musterstadt", "re-nord/ci-musterstadt"), ("ci-probestadt", "re-west/ci-probestadt"))
                                 for word, town in (("lagerleiter", first), ("leiter%20logistik", town), ("teamleiter%20lager", town))])
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "ok", 6)])

    def test_the_second_address_can_hold_the_word_in_the_query_with_each_sign_for_a_space(self):
        for space in ("+", "%20"):
            def second(url, space=space):
                return url.replace("s?job", "nord/musterstadt/s?job").replace("+", space) if "/nord/" not in url else None
            asked, _ = self.moving("http://employer-one/s?job={q}&in={place}", second, ["Leiter Logistik", "Leiter Lager"], ["Musterstadt"])
            self.assertEqual(asked, ["http://employer-one/s?job=leiter+logistik&in=Musterstadt",
                                     "http://employer-one/nord/musterstadt/s?job=leiter%slager&in=Musterstadt" % space])

    def test_a_second_address_with_no_place_for_the_word_changes_nothing_and_one_that_fails_costs_no_title(self):
        first = "http://employer-one/q-%s/ci-musterstadt/"
        titles, town = ["Lagerleiter", "Leiter Logistik"], ["Musterstadt"]
        for page in ("http://employer-one/all/", "http://employer-one/lagerleiter/q-lagerleiter/"):
            asked, _ = self.moving("http://employer-one/q-{q}/ci-{place}/", lambda url, page=page: page, titles, town)
            self.assertEqual(asked, [first % "lagerleiter", first % "leiter%20logistik"])
        broken = "http://employer-one/q-leiter%20logistik/re-nord/ci-musterstadt/"
        asked, lines = self.moving("http://employer-one/q-{q}/ci-{place}/", lambda url: url.replace("ci-", "re-nord/ci-"), titles, town, [broken])
        self.assertEqual((asked[1:], statuses(lines)), ([broken, first % "leiter%20logistik"], [("Musterlager GmbH", "ok", 2)]))

    def test_the_searches_of_one_site_have_a_limit_and_each_title_keeps_the_first_town(self):
        most, towns = job_employer.MAX_SEARCHES, ["Musterstadt", "Probestadt", "Beispielstadt"]
        found, cut = job_employer.searches(self.source(), ["t%d" % n for n in range(most - 1)], towns)
        self.assertEqual((len(found), cut, sum("Probestadt" in url for url in found)), (most, True, 1))
        found, cut = job_employer.searches(self.source(), ["t%d" % n for n in range(most + 5)], towns)
        self.assertEqual((len(found), cut), (most + 5, True))
        self.assertTrue(all(url.endswith("where=Musterstadt") for url in found))
        self.assertEqual(job_employer.searches(self.source(), ["a", "b"], towns)[1], False)
        with mock.patch.object(job_employer, "MAX_SEARCHES", 1):  # the status says that a town was not asked
            lines, _, _ = read([self.source()], titles=["Lagerleiter"], towns=towns,
                               markdown={"http://employer-one/search?q=lagerleiter&where=Musterstadt": rows(1)})
        self.assertEqual((statuses(lines), lines[0]["error"]), ([("Musterlager GmbH", "truncated", 1)], job_employer.CUT))

    def test_a_town_that_the_site_does_not_know_costs_no_job_of_the_other_towns(self):
        page = {"kind": "json", "title": "title", "link": "{url}", "pause": 0}
        pages = {"http://employer-one/search?q=lagerleiter&where=Musterstadt": (404, ""),
                 "http://employer-one/search?q=lagerleiter&where=Probestadt": (200, json.dumps([{"title": "Lagerleiter", "url": JOB % 1}]))}
        lines, _, _ = read([self.source(page)], pages, titles=["Lagerleiter"], towns=["Musterstadt", "Probestadt"])
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "ok", 1)])
        lines, _, _ = read([self.source(page)], pages, titles=["Lagerleiter"], towns=["Musterstadt"])
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "failed", 0)])  # no town answered: the site failed


class ListKind(Case):
    def test_a_list_gives_the_rows_of_a_table_the_first_link_of_a_job_and_no_other_link(self):
        table = ("| [Lagerleiter (m/w/d)](http://employer-one/70011-lagerleiter/job.html) | Musterstadt | 2030-06-02 |\n"
                 "| [Aushilfe](http://employer-one/70012-aushilfe/job.html) | Probestadt |  |\n"
                 "| [Log in](http://employer-one/accounts/sign_in) |\n")
        found = job_employer.items(table, r"/\d+-[^/]+/job\.html$")
        self.assertEqual(found, {
            "http://employer-one/70011-lagerleiter/job.html": ("Lagerleiter (m/w/d)", "Musterstadt", "2030-06-02"),
            "http://employer-one/70012-aushilfe/job.html": ("Aushilfe", "Probestadt", "")})
        alone = "[Lagerleiter](http://employer-one/1-l/job.html)\n| next row | 2030-01-01 |"
        self.assertEqual(list(job_employer.items(alone, r"/job\.html$").values()), [("Lagerleiter", "", "")])
        heading = ("### [Leiter Logistik](http://employer-one/Detail/5)\n\n"
                   "[More](http://employer-one/Detail/5)\n"
                   "*   [X](http://share-one/intent?url=http%3A%2F%2Femployer-one%2FDetail%2F5)")
        self.assertEqual(list(job_employer.items(heading, r"/Detail/\d+$").values()), [("Leiter Logistik", "", "")])

    def test_a_link_with_an_image_gives_the_job_and_a_title(self):
        logo, job = "http://images-one/logo.png", "http://employer-one/job/%d"
        page = ("[![Musterlager GmbH](%s) Lagerleiter](%s)\n" % (logo, job % 1)  # an image, then the text
                + "[![Aushilfe im Lager](%s)](%s)\n" % (logo, job % 2)  # only an image: its alt text
                + '[![](%s "Leiter Logistik")](%s)\n' % (logo, job % 3)  # only an image: its title
                + '[![](/logo.png)](%s "Fahrer")\n' % (job % 4)  # only an image: the title of the link
                + "[![](%s)](%s-lager-helfer)\n" % (logo, job % 5)  # no text: the words of the address
                + "| [![Logo](%s)](%s) | [Disponent](%s) | Musterstadt |\n" % (logo, job % 6, job % 6)  # the text wins
                + "![Banner](%s)\n" % logo)
        found = job_employer.items(page, r"/job/\d+")
        self.assertEqual(found, {
            job % 1: ("Lagerleiter", "", ""), job % 2: ("Aushilfe im Lager", "", ""),
            job % 3: ("Leiter Logistik", "", ""), job % 4: ("Fahrer", "", ""),
            job % 5 + "-lager-helfer": ("5 lager helfer", "", ""),
            job % 6: ("Disponent", "Musterstadt", "")})

    def test_a_title_with_parts_is_split_only_with_the_sign_of_the_source(self):
        line = "### [Leiter Logistik * Musterstadt * Musterlager GmbH * now](http://employer-one/s?jobId=9)"
        self.assertEqual(list(job_employer.items(line, "jobId=", " * ").values()), [("Leiter Logistik", "Musterstadt", "")])
        self.assertEqual(list(job_employer.items(line, "jobId=").values())[0][1], "")

    def test_a_paged_list_steps_the_number_and_stops_on_a_page_with_nothing_new(self):
        markdown = {LIST.replace("{n}", "1"): rows(1, 2), LIST.replace("{n}", "2"): rows(3),
                    LIST.replace("{n}", "3"): rows(3)}  # the last page gives no new link
        lines, _, browser = read([site(LIST, LIST_PAGE)], {}, markdown)
        self.assertEqual([job["url"] for job in jobs(lines)], [JOB % n for n in (1, 2, 3)])
        self.assertEqual(len(browser.calls), 3)
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "ok", 3)])

    def test_a_list_with_no_page_number_is_read_one_time(self):
        address = "http://employer-one/jobs"
        lines, _, browser = read([site(address, LIST_PAGE)], {}, {address: rows(1)})
        self.assertEqual((len(jobs(lines)), browser.calls), (1, [address]))

    def test_a_list_that_is_longer_than_the_page_limit_is_truncated(self):
        markdown = {LIST.replace("{n}", str(n)): rows(n) for n in (1, 2, 3)}
        lines, _, browser = read([site(LIST, {**LIST_PAGE, "max_pages": 2})], {}, markdown)
        self.assertEqual((statuses(lines), len(browser.calls)), ([("Musterlager GmbH", "truncated", 2)], 2))
        lines, _, _ = read([site(LIST, {**LIST_PAGE, "max_ads": 1})], {}, {LIST.replace("{n}", "1"): rows(1, 2)})
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "truncated", 1)])
        self.assertEqual(lines[0]["error"], job_employer.CUT)  # the status "truncated" has its cause

    def test_a_title_with_tags_of_the_page_is_plain_text(self):
        page = ld(title="<h2>Lagerleiter<br>Standort Nord</h2>", jobLocation={"address": "Muster&shy;stadt <b>Nord</b>"})
        lines, _, _ = read([site(LIST, LIST_PAGE)], {JOB % 1: (200, page)}, {LIST.replace("{n}", "1"): rows(1)}, words=WORDS)
        self.assertEqual(jobs(lines)[0]["title"], "Lagerleiter Standort Nord")
        self.assertNotIn("<", jobs(lines)[0]["location"])

    def test_a_page_that_shows_fewer_jobs_than_it_names_is_read_one_more_time(self):
        texts = iter(["7 - 12 of 300+\n" + rows(1, 2, 3, 4), "7 - 12 of 300+\n" + rows(1, 2, 3, 4, 5, 6)])
        page = {**LIST_PAGE, "range": r"(\d+) - (\d+) of", "max_pages": 1}
        lines, _, browser = read([site(LIST, page)], {}, {LIST.replace("{n}", "1"): texts})
        self.assertEqual((len(jobs(lines)), len(browser.calls)), (6, 2))
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "truncated", 6)])  # the one page of the limit gave jobs

    def test_a_refusal_on_a_later_page_of_the_list_ends_the_list_and_keeps_the_jobs_of_the_pages_before(self):
        pages = {API.replace("jobs", "{n}").replace("{n}", "0"): (200, json.dumps(API_ROWS[:1])),
                 API.replace("jobs", "1"): (403, "")}
        lines, _, _ = read([site(API.replace("jobs", "{n}"), API_PAGE)], pages)
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "ok", 1)])

    def test_a_refusal_of_a_list_page_through_a_browser_is_the_status_blocked_of_that_site_only(self):
        def browser(url):
            return (403, url, "") if "employer-one" in url else (200, url, "")

        items = [site(LIST, LIST_PAGE, "a"), site(LIST.replace("jobs", "more"), LIST_PAGE, "b"),
                 site("http://employer-two/jobs", LIST_PAGE, "c")]
        check = job_fetch.make_check(items, Net({}), PUBLIC, readers={job_employer.LIST_READER: browser})
        lines = list(job_employer.read(items, check=check, sleep=lambda seconds: None))
        self.assertEqual(statuses(lines), [("a", "blocked", 0), ("b", "blocked", 0), ("c", "ok", 0)])  # b was asked too

    def test_a_list_page_that_robots_txt_forbids_is_not_read(self):
        pages = {"http://employer-one/robots.txt": (200, "User-agent: *\nDisallow: /jobs")}
        lines, _, browser = read([site(LIST, LIST_PAGE)], pages, {LIST.replace("{n}", "1"): rows(1)})
        self.assertEqual((statuses(lines), browser.calls), ([("Musterlager GmbH", "forbidden", 0)], []))

    def test_the_job_data_fills_the_job_and_only_a_wanted_title_costs_a_page(self):
        markdown = {LIST.replace("{n}", "1"): rows(1) + "\n| [Staplerfahrer](%s) | Probestadt | 2030-06-01 |" % (JOB % 2)}
        pages = {JOB % 1: (200, ld(title="Lagerleiter (m/w/d)", description="<p>The text</p>",
                                   hiringOrganization={"name": "Beispiel Logistik AG"}, datePosted="2030-06-03T08:00:00",
                                   validThrough="2030-07-01", jobLocation=[{"address": {"addressLocality": "Probestadt"}}]))}
        lines, net, _ = read([site(LIST, LIST_PAGE)], pages, markdown, words=WORDS)
        self.assertEqual(jobs(lines), [{"source": "Musterlager GmbH", "title": "Lagerleiter (m/w/d)", "url": JOB % 1, "page": mock.ANY,
                                        "location": "Probestadt", "posted": "2030-06-03", "deadline": "2030-07-01",
                                        "company": "Beispiel Logistik AG", "jd": "<p>The text</p>"}])
        self.assertNotIn(JOB % 2, net.asked)
        lines, _, _ = read([site(LIST, LIST_PAGE)], pages, markdown, words=WORDS, all_titles=True)
        self.assertEqual(len(jobs(lines)), 2)

    def test_a_level_or_a_country_that_the_user_does_not_want_costs_no_request(self):
        line = "| [%s](" + JOB + ") | %s | 2030-06-01 |"
        markdown = {LIST.replace("{n}", "1"): "\n".join(line % row for row in (
            ("Helfer Lager", 1, "Stuttgart"), ("Leiter Lager", 2, "Lyon, France"), ("Leiter Lager", 3, "Ulm"),
            ("Leiter Lager", 4, "Stuttgart")))}
        pages = {JOB % n: (200, ld(title="Leiter Lager")) for n in range(1, 5)}
        make_person(self, {"places": ["Stuttgart"], "targets.excluded_levels": [0], "targets.titles": ["Leiter Lager"],
                           "targets.levels": [{"level": 0, "words": ["Helfer"]}, {"level": 2, "words": ["Leiter"]}]})
        lines, net, _ = read([site(LIST, LIST_PAGE)], pages, markdown, words=WORDS)
        self.assertEqual(net.opened(), [JOB % 4, JOB % 3])
        self.assertEqual((lines[0]["jobs"], lines[0]["all"]), (2, 4))  # the test of the source knows how many ads the site gave

    def test_a_closing_date_before_the_date_of_the_ad_is_no_closing_date(self):
        markdown = {LIST.replace("{n}", "1"): rows(1, 2, 3)}
        pages = {JOB % 1: (200, ld(title="Lagerleiter", datePosted="2030-06-03", validThrough="1970-04-01")),
                 JOB % 2: (200, ld(title="Lagerleiter", validThrough="1970-04-01")),
                 JOB % 3: (200, ld(title="Lagerleiter", datePosted="2030-06-03", validThrough="2030-06-04"))}
        lines, _, _ = read([site(LIST, LIST_PAGE)], pages, markdown)
        self.assertEqual([job.get("deadline") for job in jobs(lines)], [None, None, "2030-06-04"])

    def test_a_page_with_no_job_data_and_a_dead_page_keep_the_data_of_the_list(self):
        pages = {JOB % 1: (200, "<html>no data</html>")}  # job 2 is down
        lines, _, _ = read([site(LIST, LIST_PAGE)], pages, {LIST.replace("{n}", "1"): rows(1, 2)})
        self.assertEqual([(job["url"], job["location"], job["posted"], job.get("jd")) for job in jobs(lines)],
                         [(JOB % 1, "Musterstadt", "2030-06-01", None), (JOB % 2, "Musterstadt", "2030-06-01", None)])
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "ok", 2)])

    def test_a_job_older_than_the_date_is_dropped(self):
        markdown = {LIST.replace("{n}", "1"): rows(1, day="2030-04-01") + "\n" + rows(2)}
        pages = {JOB % 2: (200, ld(title="Lagerleiter", datePosted="2030-03-01"))}  # the job page gives the older date
        lines, net, _ = read([site(LIST, LIST_PAGE)], pages, markdown, since=SINCE)
        self.assertEqual((jobs(lines), net.opened()), ([], [JOB % 2]))
        self.assertEqual(lines[0]["old"], 2)  # the site gave ads: the status line says how many are older

    def test_an_older_ad_with_a_closing_date_that_has_not_passed_is_kept(self):
        markdown = {LIST.replace("{n}", "1"): rows(1, 2, 3, day="")}
        dates = {1: "2999-01-01", 2: "2020-01-01", 3: ""}
        pages = {JOB % n: (200, ld(title="Lagerleiter", datePosted="2019-03-01", validThrough=last)) for n, last in dates.items()}
        lines, _, _ = read([site(LIST, LIST_PAGE)], pages, markdown, since=SINCE)
        self.assertEqual(([job["url"] for job in jobs(lines)], lines[0]["old"]), ([JOB % 1], 2))


class MoreAds(Case):
    """A site that was read up to a limit names the command that raises its number of ads."""

    def cut(self, page, text, **more):
        source = site(LIST, {**LIST_PAGE, **page})
        return read([source], {}, {LIST.replace("{n}", str(n)): rows(*numbers) for n, numbers in text.items()}, **more)[0][0]

    def test_the_line_names_one_command_with_the_pack_the_address_and_a_higher_number(self):
        command = f"python3 scripts/setup_sources.py ads de '{LIST}' "
        line = self.cut({"max_ads": 2}, {1: (1, 2, 3)}, pack="de")
        self.assertEqual((line["status"], line["more"]["address"]), ("truncated", LIST))
        self.assertTrue(line["error"].startswith(job_employer.CUT) and line["error"].endswith(command + "50"), line["error"])
        self.assertEqual(shlex.split(line["more"]["text"].split(": ", 1)[1])[2:], ["ads", "de", LIST, "50"])
        self.assertTrue(self.cut({"max_ads": 60}, {1: range(1, 70)}, pack="de")["error"].endswith(command + "120"))
        self.assertTrue(self.cut({"max_pages": 1}, {1: (1,)}, pack="de")["error"].endswith(command + "100"))  # the pages were the limit
        self.assertNotIn("more", self.cut({"max_ads": 3}, {1: (1, 2, 3)}, pack="de"))  # each ad was read

    def test_a_limit_of_the_searches_names_no_command_that_does_not_raise_it(self):
        address = "http://employer-one/jobs?q={q}"
        source = {**site(address, LIST_PAGE), "place_address": address + "&where={place}"}
        line = read([source], {}, {}, titles=["Lagerleiter"], towns=["Ort %d" % n for n in range(21)], pack="de")[0][0]
        self.assertEqual((line["status"], line["error"], "more" in line), ("truncated", job_employer.CUT, False))


class OneRequest(Case):
    """One read opens one address one time."""

    def one_read(self, rows_of, answers, titles=("Lagerleiter",)):
        """The jobs of one read, and each request of it. The page reader is the real one with a false net."""
        source, net = site(LIST, LIST_PAGE | {"link": "/job/"}), Net(answers)
        text = "\n".join("| [%s](%s) | Musterstadt | |" % (title, link) for title in titles for link in rows_of)
        browser = Browser({LIST.replace("{n}", "1"): text})
        real = job_fetch.make_check
        with mock.patch.object(job_employer.job_fetch, "make_check",
                               lambda items, **more: real(items, net, PUBLIC, readers={job_employer.LIST_READER: browser}, **more)):
            lines = list(job_employer.read([source], sleep=lambda seconds: None))
        return jobs(lines), net.opened()

    def test_two_forms_of_one_address_are_one_ad_and_cost_one_request(self):
        forms = [JOB % 1, JOB % 1 + "#apply", JOB % 1 + "/"]
        found, asked = self.one_read(forms, {JOB % 1: (200, ld(title="Lagerleiter"))})
        self.assertEqual(([job["url"] for job in found], asked), ([JOB % 1], [JOB % 1]))
        found, asked = self.one_read(forms[:2], {JOB % 1: (200, "no data")}, titles=("Lagerleiter", "Lagerleiter Nacht"))
        self.assertEqual(([job["title"] for job in found], asked), (["Lagerleiter"], [JOB % 1]))

    def test_a_fragment_that_names_the_job_makes_two_jobs(self):
        forms = ["http://employer-one/#/job/%d" % n for n in (1, 2)]
        found, asked = self.one_read(forms, {link: (200, "Sample") for link in forms})
        self.assertEqual(([job["url"] for job in found], asked), (forms, forms[:1]))

    def test_two_jobs_on_one_page_with_a_short_fragment_stay_two_jobs_and_cost_one_request(self):
        table = "| [Lagerleiter](http://employer-one/job/#a1) | Ort | |\n| [Lagerleiter Nacht](http://employer-one/job/#a2) | Ort | |\n" \
                "| [Lagerleiter](http://employer-one/job/#a3) | Probeheim | |"
        net = Net({"http://employer-one/job/#a%d" % n: (200, "Sample") for n in (1, 2, 3)})
        check = job_fetch.make_check([], net, PUBLIC, readers={job_employer.LIST_READER: Browser({LIST.replace("{n}", "1"): table})}, once=True)
        found = job_employer.read_site(site(LIST, LIST_PAGE | {"link": "/job/"}), check, sleep=lambda seconds: None)[0]
        self.assertEqual([job["url"][-2:] for job in found], ["a1", "a2", "a3"])
        self.assertEqual(len(net.opened()), 1)

    def test_a_redirect_costs_no_second_request_for_its_target(self):
        first, second = JOB % 1, JOB % 2
        pages = {first: (301, second), second: (200, ld(title="Lagerleiter"))}
        for forms in ([first, second], [second, first]):
            self.assertEqual(sorted(self.one_read(forms, pages)[1]), [first, second])
        with_slash = {first: (301, first + "/"), first + "/": (200, ld(title="Lagerleiter", description="The text"))}
        found, asked = self.one_read([first], with_slash)
        self.assertEqual((found[0]["jd"], asked), ("The text", [first, first + "/"]))

    def test_each_job_keeps_the_page_that_was_opened_for_it(self):
        pages = {JOB % 1: (200, "<html>Sample</html>"), JOB % 2: (404, "")}
        lines, net, _ = read([site(LIST, LIST_PAGE)], pages, {LIST.replace("{n}", "1"): rows(1, 2, 3)})
        self.assertEqual([job["page"] for job in jobs(lines)], [{"status": 200, "text": "<html>Sample</html>"},
                                                                 {"status": 404, "text": ""}, {"error": "OSError('down')"}])


class FirstSearch(Case):
    """The first search of a user opens an older ad to read its closing date."""
    OPEN, CLOSED = "2999-01-01", "2020-01-01"

    def ad(self, last, title="Lagerleiter"):
        return 200, ld(title=title, datePosted="2019-03-01", validThrough=last)

    def test_an_older_ad_of_a_list_is_opened_and_stays_when_it_is_still_open(self):
        markdown = {LIST.replace("{n}", "1"): rows(1, 2, 3, day="2030-04-01") + "\n" + rows(4) + "\n" + rows(5, title="Koch", day="2030-04-01")}
        pages = {JOB % 1: self.ad(self.OPEN), JOB % 2: self.ad(self.CLOSED), JOB % 3: (200, "<html>no data</html>"),
                 JOB % 4: (200, ld(title="Lagerleiter", datePosted="2030-06-01"))}
        lines, net, _ = read([site(LIST, LIST_PAGE)], pages, markdown, since=SINCE, words=WORDS, first=True)
        self.assertEqual(([job["url"] for job in jobs(lines)], lines[0]["old"], lines[0]["status"]), ([JOB % 4, JOB % 1], 2, "ok"))
        self.assertEqual(net.opened(), [JOB % n for n in (4, 1, 2, 3)])  # the ads in time first, and no ad of another title
        lines, net, _ = read([site(LIST, LIST_PAGE)], pages, markdown, since=SINCE, words=WORDS)  # each later search
        self.assertEqual(([job["url"] for job in jobs(lines)], lines[0]["old"], net.opened()), ([JOB % 4], 3, [JOB % 4]))

    def test_the_older_ads_have_a_small_limit_inside_the_number_of_ads_of_the_site(self):
        self.assertEqual(job_employer.OLD_ADS, 10)
        table = "\n".join([rows(*range(1, 13), day="2030-04-01"), rows(20, 21), rows(13, day="2030-04-02")])
        pages = {JOB % n: self.ad(self.OPEN) for n in range(1, 22)}
        for most, opened in ((50, 12), (5, 5), (1, 1)):
            lines, net, _ = read([site(LIST, {**LIST_PAGE, "max_ads": most})], pages, {LIST.replace("{n}", "1"): table}, since=SINCE, first=True)
            self.assertEqual((len(net.opened()), net.opened()[:3]), (opened, [JOB % 20, JOB % 21, JOB % 13][:opened]))  # the newest older ad first
            self.assertEqual((len(jobs(lines)), lines[0]["old"]), (opened, 13 - max(0, opened - 2)))

    def test_an_older_ad_of_a_list_as_json_is_opened(self):
        pages = {API: (200, json.dumps(API_ROWS)), "http://employer-one/careers/a2/": self.ad(self.OPEN, "Leiter Logistik")}
        lines, net, _ = read([site(API, API_PAGE)], pages, words=WORDS, since=SINCE, first=True)
        self.assertIn("http://employer-one/careers/a2/", [job["url"] for job in jobs(lines)])
        self.assertNotIn("old", lines[0])
        self.assertNotIn("http://employer-one/careers/a3/", net.asked)

    def test_an_older_ad_of_a_sitemap_is_opened_and_the_date_of_the_sitemap_counts_when_its_page_has_none(self):
        old = "http://employer-one/jobs/old-leiter-logistik-6"
        source = site("http://employer-one", {"kind": "sitemap", "link": "/jobs/", "pause": 0})
        for page, kept in ((self.ad(self.OPEN, "Leiter Logistik"), 1), (self.ad(self.CLOSED, "Leiter Logistik"), 0),
                           ((200, ld(title="Leiter Logistik")), 0), ((404, ""), 0)):
            lines, net, _ = read([source], {"http://employer-one/sitemap.xml": (200, SITEMAP), old: page}, words=WORDS, since=SINCE, first=True)
            self.assertEqual(([job["url"] for job in jobs(lines)], lines[0].get("old", 0)), ([old] * kept, 1 - kept), page)
            self.assertEqual(net.asked.count(old), 1)


    def test_the_first_search_of_a_pack_opens_an_older_ad_in_a_town_of_the_user_before_a_younger_one(self):
        table = "\n".join([rows(1, day="2030-04-02"), rows(2, day="2030-04-01").replace("Musterstadt", "Probeheim")])
        pages = {JOB % n: self.ad(self.OPEN) for n in (1, 2)}
        with tempfile.TemporaryDirectory() as my:
            os.makedirs(os.path.join(my, "region", "de"))
            for path, data in ((os.path.join(my, "region", "de", "sources.json"), {"sources": [site(LIST, LIST_PAGE)]}),
                               (os.path.join(my, "profile.json"), {"regions": ["de"], "places": ["Probeheim"], "targets": {"title_words": ["Lager"]}})):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"format": settings.FORMAT, **data}, f)
            with mock.patch.dict(os.environ, {settings.VARIABLE: my}):
                for first, expected in ((True, [JOB % 2, JOB % 1]), (False, [])):
                    net, browser = Net(pages), Browser({LIST.replace("{n}", "1"): table})
                    check = job_fetch.make_check(sources.load("de"), net, PUBLIC, readers={job_employer.LIST_READER: browser})
                    lines = list(job_employer.run("de", since=SINCE, check=check, sleep=lambda seconds: None, first=first))
                    self.assertEqual((net.opened(), [job["url"] for job in jobs(lines)]), (expected, expected))


class ListOnly(Case):
    """A source that permits its list but not its ad pages."""

    def test_an_ad_page_that_robots_txt_forbids_is_not_opened_and_the_job_stays(self):
        pages = {"http://employer-one/robots.txt": (200, "User-agent: *\nDisallow: /job/"),
                 JOB % 1: (200, ld(title="X"))}
        lines, net, _ = read([site(LIST, LIST_PAGE)], pages, {LIST.replace("{n}", "1"): rows(1)})
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "list only", 1)])
        self.assertEqual((jobs(lines)[0].get("jd"), net.opened()), (None, []))

    def test_an_ad_at_the_address_of_the_employer_is_opened_when_that_address_is_permitted(self):
        board, ad = "http://board-one/search?p={n}", "http://employer-two/stellen/7"
        pages = {"http://board-one/robots.txt": (200, "User-agent: *\nDisallow: /ad/"),
                 ad: (200, ld(title="Lagerleiter", description="The text"))}
        markdown = {board.replace("{n}", "0"): "| [Lagerleiter](%s) | Musterstadt | 2030-06-01 |" % ad}
        lines, net, _ = read([site(board, {"kind": "list", "link": "/stellen/", "pause": 0}, "Board One")], pages, markdown)
        self.assertEqual((statuses(lines), jobs(lines)[0]["jd"]), ([("Board One", "ok", 1)], "The text"))
        self.assertEqual(net.opened(), [ad])


SITEMAP = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           '<url><loc>http://employer-one/jobs/lagerleiter-5</loc><lastmod>\n  2030-06-04\n</lastmod></url>'
           '<url><loc>http://employer-one/jobs/old-leiter-logistik-6</loc><lastmod>2030-01-04</lastmod></url>'
           '<url><loc>http://employer-one/jobs/staplerfahrer-7</loc><lastmod>2030-06-05</lastmod></url>'
           '<url><loc>http://employer-one/jobs/leiter-logistik-8</loc></url>'
           '<url><loc>http://employer-one/about</loc><lastmod>2030-06-05</lastmod></url></urlset>')


class SitemapKind(Case):
    def test_it_follows_the_index_and_reads_the_new_pages_with_a_wanted_title(self):
        index = ('<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                 '<sitemap><loc>http://employer-one/sm1.xml</loc></sitemap><sitemap><loc>http://employer-one/sm2.xml</loc></sitemap>'
                 '<sitemap><loc>http://employer-one/broken.xml</loc></sitemap><sitemap><loc>http://employer-one/down.xml</loc></sitemap>'
                 '</sitemapindex>')
        pages = {"http://employer-one/robots.txt": (200, "User-agent: *\nSitemap: http://employer-one/sm-index.xml"),
                 "http://employer-one/sm-index.xml": (200, index), "http://employer-one/sm1.xml": (200, SITEMAP),
                 "http://employer-one/sm2.xml": (200, SITEMAP), "http://employer-one/broken.xml": (200, "<urlset><url>"),
                 "http://employer-one/jobs/leiter-logistik-8": (404, ""),
                 "http://employer-one/jobs/lagerleiter-5": (200, ld(title="Lagerleiter", datePosted="2030-06-04"))}
        page = {"kind": "sitemap", "link": "/jobs/", "pause": 0}
        lines, net, _ = read([site("http://employer-one", page)], pages, words=WORDS, since=SINCE)
        self.assertEqual([job["url"] for job in jobs(lines)], ["http://employer-one/jobs/lagerleiter-5"])
        self.assertEqual(net.asked.count("http://employer-one/jobs/lagerleiter-5"), 1)  # one job in two sitemaps
        self.assertIn("http://employer-one/jobs/leiter-logistik-8", net.asked)  # read, but a dead page is no job
        self.assertFalse([url for url in net.asked if "old" in url or "stapler" in url or "about" in url])
        self.assertEqual(lines[0]["old"], 1)  # the old address with a wanted title, one time for its two sitemaps

    def test_a_title_skips_the_id_parts_and_a_named_file_is_read_with_no_list_of_robots_txt(self):
        urls = ["http://employer-one/de/job/Lagerleiter-m_w_d-Musterstadt/7001",
                "http://employer-one/offer/leiter-logistik/0a1b2c3d-0a1b" + "-4c2d-8e3f-0a1b2c3d4e5f",  # a long ID, in two parts
                "http://employer-one/int/job/musterstadt/leiter-lager/7002/70030000001"]
        text = ('\ufeff<?xml version="1.0" encoding="utf-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                + "".join("<url><loc>%s</loc><lastmod>2030-06-05</lastmod></url>" % url for url in urls) + "</urlset>")
        net = Net({"http://employer-one/robots.txt": (200, "User-agent: *\nSitemap: http://employer-one/other.xml"),
                   "http://employer-one/de/sitemap.xml": (200, text)})
        check = job_fetch.make_check([], net, PUBLIC)
        found = job_employer.sitemap_urls("http://employer-one/de/sitemap.xml", r"/(job|offer)/", check, SINCE)
        self.assertEqual(sorted(found), sorted([("Lagerleiter m w d Musterstadt", urls[0]), ("leiter logistik", urls[1]),
                                                ("leiter lager", urls[2])]))
        self.assertNotIn("http://employer-one/other.xml", net.asked)

    def test_a_sitemap_with_an_error_in_its_form_gives_its_job_addresses(self):
        text = ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>http://employer-one/de/job/Lagerleiter/7'
                '</loc><xhtml:link href="http://employer-one/int/job/Lager-"Leitung"/8"/><lastmod>2030-06-05T10:15:00+01:00'
                '</lastmod></url><url><loc>http://employer-one/de/job/Old-Lagerleiter/9</loc><lastmod>2030-01-01</lastmod></url>'
                '<url><loc>http://employer-one/de/job/A&amp;B-Lagerleiter/10</loc></url></urlset>')
        check = job_fetch.make_check([], Net({"http://employer-one/sitemap.xml": (200, text)}), PUBLIC)
        self.assertEqual(job_employer.sitemap_urls("http://employer-one", "/job/", check, SINCE),
                         [("Lagerleiter", "http://employer-one/de/job/Lagerleiter/7"),
                          ("A&B Lagerleiter", "http://employer-one/de/job/A&B-Lagerleiter/10")])

    def test_a_sitemap_that_the_site_refuses_is_left_out_and_the_next_sitemap_is_read(self):
        pages = {"http://employer-one/robots.txt": (200, "Sitemap: http://employer-one/a.xml\nSitemap: http://employer-one/b.xml"),
                 "http://employer-one/a.xml": (403, ""),
                 "http://employer-one/b.xml": (200, "<urlset><url><loc>http://employer-one/jobs/Lagerleiter/7</loc></url></urlset>"),
                 "http://employer-one/jobs/Lagerleiter/7": (200, ld(title="Lagerleiter", description="The text"))}
        lines, net, _ = read([site("http://employer-one", {"kind": "sitemap", "link": "/jobs/", "pause": 0})], pages)
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "ok", 1)])
        self.assertIn("http://employer-one/b.xml", net.asked)


API = "http://employer-one/api/jobs"
API_PAGE = {"kind": "json", "link": "/careers/{id}/", "title": "name", "location": "office.city", "posted": "createdAt",
            "pause": 0}
API_ROWS = [{"id": "a1", "name": "Lagerleiter", "office": {"city": "Musterstadt"}, "createdAt": "2030-06-04"},
            {"id": "a2", "name": "Leiter Logistik", "office": {"city": "Probestadt"}, "createdAt": "2030-04-01"},
            {"id": "a3", "name": "Staplerfahrer", "office": {"city": "Musterstadt"}, "createdAt": "2030-06-05"},
            {"id": "a4", "name": "Leiter Lager", "office": {"city": "Probestadt"}, "createdAt": 1906761600000}]


class JsonKind(Case):
    def test_it_reads_a_list_as_json_and_opens_only_the_new_ads_with_a_wanted_title(self):
        pages = {API: (200, json.dumps(API_ROWS)),
                 "http://employer-one/careers/a1/": (200, "<html>no data</html>"),
                 "http://employer-one/careers/a4/": (200, ld(title="Leiter Lager", datePosted="2030-06-03", description="The text"))}
        lines, net, _ = read([site(API, API_PAGE)], pages, words=WORDS, since=SINCE)
        self.assertEqual([(job["title"], job["location"], job["posted"], job["url"], job.get("jd")) for job in jobs(lines)],
                         [("Lagerleiter", "Musterstadt", "2030-06-04", "http://employer-one/careers/a1/", None),
                          ("Leiter Lager", "Probestadt", "2030-06-03", "http://employer-one/careers/a4/", "The text")])
        self.assertFalse([url for url in net.asked if "a2" in url or "a3" in url])

    def test_a_refusal_on_an_ad_page_keeps_the_data_of_the_list_and_the_next_ad_page_is_read(self):
        pages = {API: (200, json.dumps(API_ROWS)), "http://employer-one/careers/a1/": (429, ""),
                 "http://employer-one/careers/a4/": (200, ld(title="Leiter Lager", description="The text"))}
        lines, net, _ = read([site(API, API_PAGE)], pages, words=WORDS, since=SINCE)
        self.assertEqual([(job["title"], job.get("jd")) for job in jobs(lines)], [("Lagerleiter", None), ("Leiter Lager", "The text")])
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "ok", 2)])

    def test_an_answer_of_another_form_fails_the_source_and_is_not_read_as_no_job(self):
        for body in (json.dumps({"jobs": API_ROWS}), "<html>no data</html>", "no json"):
            lines, _, _ = read([site(API, API_PAGE)], {API: (200, body)})
            self.assertEqual(statuses(lines), [("Musterlager GmbH", "failed", 0)], body)
        lines, _, _ = read([site(API, API_PAGE)], {API: (200, "[]")})
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "ok", 0)])

    def test_a_link_is_one_field_or_is_built_from_fields(self):
        row = {"id": "a b", "url": "ad/7?x=1", "deep": {"link": "http://employer-two/ad/8"}}
        link = lambda template: job_employer._address("http://board-one/list", template, row)  # noqa: E731
        self.assertEqual(link("{url}"), "http://board-one/ad/7?x=1")
        self.assertEqual(link("{deep.link}"), "http://employer-two/ad/8")
        self.assertEqual(link("http://board-one/ad/{id}"), "http://board-one/ad/a%20b")
        self.assertEqual(link("{none}"), "")
        self.assertEqual(job_employer._address("http://board-one/list", "{id}", {"id": 123}), "http://board-one/123")
        self.assertEqual(job_employer._address("http://board-one/list", "ad/{id}", {"id": 0}), "http://board-one/ad/0")


BOARD = "http://board-two/vagas?pagina={n}"
BOARD_PAGE = {"kind": "json", "rows": "props.pageProps.jobs", "link": "{url}", "title": "title",
              "location": "city", "posted": "published", "first": 1, "pause": 0}


def data_page(*numbers):
    """A page of a board that keeps its ad addresses in the data of the page."""
    found = [{"title": "Lagerleiter %d" % n, "url": "/vaga/%d" % n, "city": "Musterstadt", "published": "2030-06-0%d" % n}
             for n in numbers]
    return ('<html><script>window.dataLayer = [{"event": "view"}];</script><div>The list is drawn by a script.</div>'
            '<script id="__NEXT_DATA__" type="application/json">%s</script></html>'
            % json.dumps({"props": {"pageProps": {"jobs": found}}}))


class PageData(Case):
    def test_the_ad_addresses_come_from_the_data_of_the_page_over_its_pages(self):
        pages = {BOARD.replace("{n}", "1"): (200, data_page(1, 2)), BOARD.replace("{n}", "2"): (200, data_page(3)),
                 BOARD.replace("{n}", "3"): (200, data_page()),  # past the end: a page with no job
                 "http://board-two/vaga/2": (200, ld(title="Lagerleiter 2", description="The text"))}
        lines, net, browser = read([site(BOARD, BOARD_PAGE, "Board Two")], pages)
        self.assertEqual(statuses(lines), [("Board Two", "ok", 3)])
        self.assertEqual([(job["url"], job["posted"], job.get("jd")) for job in jobs(lines)],
                         [("http://board-two/vaga/1", "2030-06-01", None), ("http://board-two/vaga/2", "2030-06-02", "The text"),
                          ("http://board-two/vaga/3", "2030-06-03", None)])
        self.assertEqual(browser.calls, [])  # plain requests only
        self.assertNotIn(BOARD.replace("{n}", "4"), net.asked)

    def test_data_in_a_script_that_sets_a_name_is_read_too(self):
        body = '<script>window.__DATA__ = {"props": {"pageProps": {"jobs": [{"title": "Lagerleiter", "url": "vaga/1"}]}}};</script>'
        address = "http://board-two/vagas"
        lines, _, _ = read([site(address, BOARD_PAGE, "Board Two")], {address: (200, body)})
        self.assertEqual([job["url"] for job in jobs(lines)], ["http://board-two/vaga/1"])


class Sources(Case):
    def test_a_source_that_is_off_gets_no_request(self):
        items = [site(LIST, LIST_PAGE, "a", "unclear"), site("http://employer-two/x", LIST_PAGE, "b", "blocked"),
                 site("http://employer-three/x", LIST_PAGE, "c", "forbidden", switched_on=True)]
        markdown = {"http://employer-three/x": "| [Lagerleiter](http://employer-three/job/1) | Musterstadt | 2030-06-01 |"}
        lines, net, browser = read(items, {}, markdown)
        self.assertEqual(statuses(lines), [("a", "off", 0), ("b", "off", 0), ("c", "ok", 1)])
        self.assertEqual(browser.calls, ["http://employer-three/x"])
        self.assertTrue(all(line["error"] for line in lines[:2]))

    def test_a_source_with_no_page_entry_is_not_a_source_of_this_reader(self):
        plain = site(LIST, LIST_PAGE)
        del plain["page"]
        self.assertEqual(read([plain])[0], [])

    def test_a_site_that_is_refused_or_fails_does_not_stop_the_others_also_not_on_the_same_host(self):
        items = [site("http://employer-one/api/a", API_PAGE, "a"), site("http://employer-one/api/b", API_PAGE, "b"),
                 site("http://employer-two/api", API_PAGE, "c"), site("http://employer-three/api", API_PAGE, "d")]
        pages = {"http://employer-one/api/a": (429, ""), "http://employer-one/api/b": (200, "[]"),
                 "http://employer-three/api": (200, "[]"), "http://employer-two/api": (503, "")}
        lines, net, _ = read(items, pages)
        self.assertEqual(statuses(lines), [("a", "failed", 0), ("b", "ok", 0), ("c", "failed", 0), ("d", "ok", 0)])
        self.assertIn("http://employer-one/api/b", net.asked)
        only, _, _ = read(items, pages, only="d")
        self.assertEqual(statuses(only), [("d", "ok", 0)])

    def test_a_list_page_is_read_by_the_outside_reader_and_by_the_local_one_when_the_source_names_it(self):
        address = "http://employer-one/jobs"
        net, local, outside = Net({}), Browser({address: rows(1)}), Browser({address: rows(1, 2)})
        self.assertEqual(job_employer.LIST_READER, "jina")
        for page, count in (({**LIST_PAGE, "reader": "crawl4ai"}, 1), (LIST_PAGE, 2)):
            items = [site(address, page)]
            check = job_fetch.make_check(items, net, PUBLIC, readers={"crawl4ai": local, "jina": outside})
            lines = list(job_employer.read(items, check=check, sleep=lambda seconds: None))
            self.assertEqual(statuses(lines), [("Musterlager GmbH", "ok", count)])
        self.assertEqual((len(local.calls), len(outside.calls)), (1, 1))


class Form(Case):
    def test_the_form_of_a_page_entry_is_checked_with_the_sources(self):
        good = [LIST_PAGE, {"kind": "sitemap", "link": "/jobs/"}, API_PAGE, BOARD_PAGE]
        self.assertEqual(sources.problems([site(LIST, page) for page in good]), [])
        bad = [None, {}, {"kind": "form", "link": "x"}, {"kind": "list"}, {"kind": "list", "link": "("},
               {"kind": "list", "link": "x", "range": "("}, {"kind": "sitemap", "link": 7},
               {"kind": "json", "link": "{id}"}, {"kind": "json", "title": "name"}]
        for page in bad:
            self.assertEqual(sources.problems([site(LIST, page)]), ["invalid: sources[0].page"], page)


class Pack(Case):
    """The acceptance test: a new site is a new entry in sources.json, with no new code."""

    def test_one_entry_of_each_kind_in_a_test_sources_file_is_read_from_a_recorded_page(self):
        entries = [site("http://employer-one/jobs", {"kind": "list", "link": r"/job/\d+$", "pause": 0}, "Musterlager GmbH"),
                   site("http://employer-two", {"kind": "sitemap", "link": "/stellen/", "pause": 0}, "Probe Spedition KG"),
                   site("http://employer-three/api/jobs", {**API_PAGE, "link": "http://employer-three/careers/{id}/"},
                        "Beispiel Logistik AG"),
                   site(BOARD, BOARD_PAGE, "Board Two")]
        recorded = {
            "http://employer-two/sitemap.xml": (200, "<urlset><url><loc>http://employer-two/stellen/lagerleiter-4</loc></url></urlset>"),
            "http://employer-two/stellen/lagerleiter-4": (200, ld(title="Lagerleiter", datePosted="2030-06-02")),
            "http://employer-three/api/jobs": (200, json.dumps(API_ROWS[:1])),
            BOARD.replace("{n}", "1"): (200, data_page(1)), BOARD.replace("{n}", "2"): (200, data_page())}
        with tempfile.TemporaryDirectory() as my:
            pack = os.path.join(my, "region", "de")
            os.makedirs(pack)
            for path, data in ((os.path.join(pack, "sources.json"), {"sources": entries}),
                               (os.path.join(my, "profile.json"), {"targets": {"title_words": ["Lager"]}})):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"format": settings.FORMAT, **data}, f)
            with mock.patch.dict(os.environ, {settings.VARIABLE: my}):
                net, browser = Net(recorded), Browser({"http://employer-one/jobs": rows(1) + "\n" + rows(2, title="Staplerfahrer")})
                check = job_fetch.make_check(sources.load("de"), net, PUBLIC, readers={job_employer.LIST_READER: browser})
                lines = list(job_employer.run("de", since=SINCE, check=check, sleep=lambda seconds: None))
        self.assertEqual(statuses(lines), [("Musterlager GmbH", "ok", 1), ("Probe Spedition KG", "ok", 1),
                                           ("Beispiel Logistik AG", "ok", 1), ("Board Two", "ok", 1)])
        self.assertEqual([(job["source"], job["url"]) for job in jobs(lines)],
                         [("Musterlager GmbH", JOB % 1), ("Probe Spedition KG", "http://employer-two/stellen/lagerleiter-4"),
                          ("Beispiel Logistik AG", "http://employer-three/careers/a1/"), ("Board Two", "http://board-two/vaga/1")])


class Command(Case):
    """The command reads the pack of a personal folder. Each source is off, so it opens no address."""

    def run_command(self, *args, text=None):
        with tempfile.TemporaryDirectory() as my:
            pack = os.path.join(my, "region", "de")
            os.makedirs(pack)
            with open(os.path.join(pack, "sources.json"), "w", encoding="utf-8") as f:
                f.write(text or json.dumps({"format": settings.FORMAT, "sources": [site(LIST, LIST_PAGE, state="unclear")]}))
            return subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "job_employer.py"), *args],
                                  capture_output=True, text=True, env={**os.environ, settings.VARIABLE: my},
                                  stdin=subprocess.DEVNULL)

    def test_the_command_prints_one_status_line_for_a_source_that_is_off(self):
        done = self.run_command("de", "--since", "2030-06-01", "--all-titles")
        self.assertEqual(done.returncode, 0, done.stderr)
        line = json.loads(done.stdout)
        self.assertEqual((line["source"], line["status"], line["jobs"]), ("Musterlager GmbH", "off", 0))

    def test_a_sources_file_with_a_problem_stops_the_command_and_opens_no_address(self):
        bad = json.dumps({"format": settings.FORMAT, "sources": [site(LIST, {"kind": "list"})]})
        for text in ("{broken", bad):
            done = self.run_command("de", text=text)
            self.assertEqual((done.returncode, done.stdout), (1, ""), text)

    def test_the_command_refuses_a_bad_call(self):
        for args in ((), ("de", "more"), ("de", "--since"), ("de", "--since", "soon"), ("--days", "3")):
            self.assertEqual(self.run_command(*args).returncode, 2, args)


class Code(Case):
    def test_the_code_holds_no_site_and_no_country_value(self):
        with open(os.path.join(ROOT, "scripts", "job_employer.py"), encoding="utf-8") as f:
            code = f.read().split('"""', 2)[2]
        for value in ("www.", ".de/", ".de\"", "german", "deutsch", "gmbh", "locale", '" * "', "jina"):
            self.assertFalse(value in code.lower(), value)
        self.assertEqual(code.count("://"), 1)  # the expression for a link in Markdown, and no address


if __name__ == "__main__":
    unittest.main()
