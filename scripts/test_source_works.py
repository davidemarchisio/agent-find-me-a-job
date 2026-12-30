#!/usr/bin/env python3
"""Tests of scripts/source_works.py: the check "a source works" and the state of a region.

No test opens an address. Each host name is invented and has no ending of a real domain.

Run: python3 scripts/test_source_works.py
"""
import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import source_works  # noqa: E402
import sources  # noqa: E402

TODAY = datetime.date(2030, 6, 30)
READ = "2030-06-01"
SEARCH = "http://board-one/jobs?q=nurse"
PACK = "de"
SOURCES, STATE = f"sources.{PACK}.sources", f"sources.{PACK}.state"
LINKS = ["http://board-one/about", "http://board-one/jobs?q=cook"]


def status(state, **more):
    return {"state": state, "quote": "The deciding sentence.", "link": "http://board-one/terms", "read": READ, **more}


def board(address="http://board-one/jobs", reader="pages", state="allowed", **more):
    return {"reader": reader, "address": address, "country": "DE", "status": {reader: status(state)}, **more}


def ad(n, **more):
    return {"title": "Nurse %d" % n, "url": "http://board-one/ad/%d" % n, "posted": "2030-06-%02d" % (n + 1),
            "in_region": True, "for_job": True, **more}


def ads(count=6, **more):
    return [ad(n, **more) for n in range(count)]


def pages(answers=None, default=(200, "<p>Apply now</p>")):
    """A page check with fixed answers. It keeps the addresses that it was asked for."""
    asked = []

    def check(url):
        asked.append(url)
        answer = (answers or {}).get(url, default)
        if isinstance(answer, Exception):
            raise answer
        return answer

    check.asked = asked
    return check


def test(items, source=None, check=None, **more):
    return source_works.works(source or board(), items, TODAY, check or pages(), **more)


class Rule(unittest.TestCase):
    """RULE: at least one open ad in the region for a title of the user."""

    def test_twelve_ads_of_which_four_fit_are_a_source_that_works(self):
        """The case of a real setup run: a reader gave 12 ads, some for other jobs, and its test said "fails"."""
        items = [ad(n, for_job=n < 4, jd="The full text of the ad.") for n in range(12)]
        result = test(items, board(reader="api"), feed=True)
        self.assertEqual((result["state"], result["why"], result["ads"], result["own_titles"]), ("works", "", 4, True))

    def test_one_open_ad_that_fits_is_enough_and_no_more_page_is_opened(self):
        check = pages()
        result = test([ad(0, for_job=False), ad(1, in_region=False), ad(2), ad(3)], check=check)
        self.assertEqual((result["state"], check.asked, result["samples"]), ("works", [ad(2)["url"]], [ad(2)["url"]]))

    def test_each_cause_of_a_fail_is_one_plain_line(self):
        gone = pages(default=(404, ""))
        cases = (([], None, {}, "it gave no ad"),
                 ([ad(0, for_job=False), ad(1, in_region=False), ad(2, in_region=False)], None, {},
                  "it gave 3 ads, none for your titles and places. Of these: 2 for your titles, 1 in your region, none with both"),
                 ([], None, {"given_all": 0}, "it gave no ad"),
                 ([], None, {"given_all": 9107}, "it gave 9107 ads, none for your titles and places"),
                 ([ad(0, in_region=False)], None, {"given_all": 40}, "it gave 40 ads, none for your titles and places. "
                  "Of the 1 that the test judged: 1 for your titles, 0 in your region, none with both"),
                 (ads(3), gone, {}, "3 of its ads fit, and none of them could be opened as an open ad"),
                 (ads(3), None, {"address": "http://board-one/search?q=nurse", "links": LINKS}, "the search address is no link of the website"))
        for items, check, more, why in cases:
            result = test(items, check=check, **more)
            self.assertEqual((result["state"], result["why"], result["own_titles"]), ("fails", why, False))

    def test_a_search_word_in_the_path_of_the_address_is_compared_without_the_word(self):
        for address, link in (("http://board-one/jobs/{q}", "http://board-one/jobs/lager-logistik"),
                              ("http://board-one/jobs/{q}/", "http://board-one/jobs/lager/"),
                              ("http://board-one/jobs-{q}.html?page=1", "http://board-one/jobs-koch.html?page=3"),
                              ("http://board-one/search?q={q}", "http://board-one/search?q=koch")):
            self.assertTrue(source_works.from_links(address, ["http://board-one/about", link]), address)
        for link in ("http://board-one/jobs", "http://board-one/jobs/", "http://board-one/stellen/lager", "http://board-two/jobs/lager",
                     "http://board-one/jobs/lager/wien", "https://board-one/jobs/lager", "http://board-one/jobs/lager?page=2"):
            self.assertFalse(source_works.from_links("http://board-one/jobs/{q}", [link]), link)

    def test_an_ad_with_no_mark_does_not_fit(self):
        items = ads(2)
        del items[0]["in_region"], items[1]["for_job"]
        self.assertEqual(test(items)["ads"], 0)

    def test_the_same_ad_two_times_is_one_ad_and_an_ad_with_no_address_is_none(self):
        self.assertEqual(test([ad(0), ad(0), ad(1), ad(1, url="http://board-one/ad/1#top"), ad(9, url="")])["ads"], 2)

    def test_the_check_opens_at_most_five_pages(self):
        check = pages(default=(404, ""))
        self.assertEqual((test(ads(9), check=check)["state"], len(check.asked)), ("fails", source_works.OPENED))

    def test_the_date_of_each_ad_is_recorded_also_when_it_is_old(self):
        result = test(ads(2) + [ad(5, posted="2022-01-03"), ad(6, posted="")])
        self.assertEqual((result["state"], result["dates"][-2:], len(result["dates"])), ("works", ["2022-01-03", ""], 4))


class PageLive(unittest.TestCase):
    def live(self, answer, closed=("no longer open",)):
        return source_works.page_live(pages(default=answer), "http://board-one/ad/1", closed)

    def test_an_open_page_is_live(self):
        self.assertTrue(self.live((200, "<h1>Nurse</h1>")))

    def test_a_page_that_is_gone_is_not_live(self):
        self.assertFalse(self.live((404, "")))
        self.assertFalse(self.live((410, "")))

    def test_a_page_that_says_closed_is_not_live(self):
        self.assertFalse(self.live((200, "<p>This job is No Longer&nbsp;Open.</p>")))

    def test_a_closed_word_in_the_data_of_a_script_does_not_count(self):
        self.assertTrue(self.live((200, "<script>var t = 'no longer open';</script><!-- no longer open --><p>Apply</p>")))

    def test_a_page_that_cannot_be_read_is_not_confirmed_live(self):
        self.assertFalse(self.live(OSError("no answer")))
        self.assertFalse(self.live(PermissionError("robots.txt")))
        self.assertFalse(self.live((500, "")))

    def test_with_no_closed_words_the_answer_of_the_site_decides(self):
        self.assertTrue(self.live((200, "no longer open"), closed=()))


class FeedRule(unittest.TestCase):
    def feed(self, **more):
        return board("http://feed-one/all.json", "api", name="Feed one", feed={"kind": "rss"}, **more)

    def items(self, count=6, **more):
        return ads(count, jd="The full text of the ad.", **more)

    def test_an_item_with_the_full_text_is_an_opened_ad_and_no_page_is_read(self):
        check = pages()
        self.assertEqual((test(self.items(), self.feed(), check)["state"], check.asked), ("works", []))

    def test_an_interface_for_programs_needs_no_link_of_a_website(self):
        one = board("http://feed-one/search?q={q}", "api", name="Feed one", feed={"kind": "json", "link": "a", "title": "b"})
        self.assertEqual(test(self.items(), one, address="http://feed-one/search?q={q}")["state"], "works")

    def test_an_item_with_a_closing_date_that_has_passed_is_not_live(self):
        self.assertEqual(test(self.items(3, deadline="2030-06-29"), self.feed())["state"], "fails")
        self.assertEqual(test(self.items(3, deadline="2030-06-30"), self.feed())["state"], "works")

    def test_an_item_with_no_closing_date_is_live(self):
        self.assertTrue(source_works.item_live(ad(0, jd="Text."), TODAY))

    def test_an_item_that_is_not_in_the_feed_of_today_is_not_live(self):
        self.assertFalse(source_works.item_live(ad(0, jd="Text.", read="2030-06-29"), TODAY))
        self.assertTrue(source_works.item_live(ad(0, jd="Text.", read="2030-06-30"), TODAY))

    def test_a_lead_of_a_feed_with_no_text_is_opened_as_a_page(self):
        check = pages()
        test(ads(), self.feed(), check)
        self.assertEqual(len(check.asked), 1)

    def test_an_item_of_an_employer_board_with_the_full_text_is_an_opened_ad(self):
        check = pages()
        one = board("http://ats-one/list", "api", ats="greenhouse", name="Employer one")
        self.assertEqual((test(self.items(), one, check)["state"], check.asked), ("works", []))

    def test_the_text_of_a_page_source_does_not_replace_the_read_of_its_page(self):
        check = pages()
        test(self.items(), check=check)
        self.assertEqual(len(check.asked), 1)


class ListOnly(unittest.TestCase):
    def items(self, count=6):
        return [ad(n, employer_url="http://employer-%d/jobs/7" % n) for n in range(count)]

    def test_it_works_when_an_ad_opens_at_the_address_of_the_employer(self):
        check = pages()
        result = test(self.items(), check=check, list_only=True)
        self.assertEqual((result["state"], result["list_only"]), ("works", True))
        self.assertEqual(check.asked, ["http://employer-0/jobs/7"])
        self.assertEqual(result["samples"], check.asked)

    def test_no_ad_page_of_the_source_is_opened(self):
        check = pages()
        result = test(ads(), check=check, list_only=True)
        self.assertEqual((result["state"], check.asked), ("fails", []))

    def test_an_address_on_the_host_of_the_source_is_not_the_address_of_the_employer(self):
        items = [ad(n, employer_url="http://www.board-one/out/%d" % n) for n in range(6)]
        check = pages()
        self.assertEqual((test(items, check=check, list_only=True)["state"], check.asked), ("fails", []))

    def test_an_address_of_the_employer_that_is_not_permitted_does_not_count(self):
        refused = {"http://employer-%d/jobs/7" % n: PermissionError("robots.txt") for n in range(6)}
        result = test(self.items(), check=pages(refused), list_only=True)
        self.assertEqual(result["state"], "fails")

    def test_an_item_with_the_full_text_of_a_list_only_feed_needs_the_address_of_the_employer_too(self):
        feed = board("http://feed-one/all.json", "api", name="Feed one", feed={"kind": "rss"})
        check = pages()
        result = test(ads(jd="The full text of the ad."), feed, check, list_only=True)
        self.assertEqual((result["state"], check.asked), ("fails", []))


class SearchAddress(unittest.TestCase):
    def test_an_address_of_a_link_of_the_site_with_another_word_is_from_the_site(self):
        self.assertTrue(source_works.from_links(SEARCH, LINKS))

    def test_a_guessed_address_is_refused_and_nothing_is_opened(self):
        check = pages()
        result = test(ads(), check=check, address="http://board-one/search?q=nurse", links=LINKS)
        self.assertEqual((result["state"], check.asked), ("fails", []))
        self.assertEqual(test(ads(), address=SEARCH, links=LINKS)["state"], "works")

    def test_a_guessed_query_name_is_refused(self):
        self.assertFalse(source_works.from_links("http://board-one/jobs?q=nurse&where=x", LINKS))
        self.assertFalse(source_works.from_links("http://board-one/jobs", LINKS))

    def test_another_host_is_refused(self):
        self.assertFalse(source_works.from_links("http://board-two/jobs?q=nurse", LINKS))

    def test_a_search_with_no_address_is_refused(self):
        self.assertEqual(test(ads(), address=None, links=LINKS)["state"], "fails")
        self.assertFalse(source_works.from_links(SEARCH, []))

    def test_a_search_that_needs_a_form_needs_a_reader_and_nothing_is_opened(self):
        check = pages()
        result = test(ads(), check=check, form=True)
        self.assertEqual((result["state"], check.asked, result["ads"]), ("needs a reader", [], 0))


class Record(unittest.TestCase):
    def test_the_test_is_saved_in_the_source_with_its_date_country_and_cause(self):
        one = board()
        source_works.record(one, test(ads()), TODAY, "de")
        self.assertEqual((one["tested"], one["country"], one["ads"], one["samples"]), ("2030-06-30", "DE", 6, [ad(0)["url"]]))
        self.assertEqual((one["test"]["state"], one["test"]["why"], one["test"]["own_titles"]), ("works", "", True))
        self.assertEqual(one["test"]["dates"], ["2030-06-%02d" % (n + 1) for n in range(6)])
        self.assertEqual(sources.problems([one]), [])
        source_works.record(one, test([]), TODAY, "de")
        self.assertEqual((one["test"]["state"], one["test"]["why"], sources.problems([one])), ("fails", "it gave no ad", []))

    def test_needs_a_reader_is_saved(self):
        one = board()
        source_works.record(one, test(ads(), form=True), TODAY, "DE")
        self.assertEqual((one["test"]["state"], one["ads"], one["samples"]), ("needs a reader", 0, []))
        self.assertEqual(sources.problems([one]), [])

    def test_the_count_names_each_source_that_did_not_pass_with_its_cause(self):
        items = [board("http://board-%d/jobs" % n, name="Board %d" % n) for n in range(5)]
        for one, found in zip(items, (test(ads()), test([]), test(ads(), form=True), test([]))):
            source_works.record(one, found, TODAY, "DE")
        del items[3]["test"]["why"]  # a test that an earlier version saved
        self.assertEqual(source_works.tested(items), (1, [("Board 1", "it gave no ad"), ("Board 3", source_works.NO_CAUSE)]))
        items[1]["status"]["pages"] = status("forbidden", switched_on=False)
        self.assertEqual(source_works.tested(items), (1, [("Board 3", source_works.NO_CAUSE)]))  # a source that is off is not counted

    def test_one_count_adds_up_and_a_site_with_two_lists_counts_one_time(self):
        items = [tested("http://ats-one/a", name="Clinic"), tested("http://ats-one/b", works="fails", name="clinic"),
                 tested("http://ats-one/c", name="Home"), tested("http://board-one/jobs", works="fails"), board("http://board-two/jobs"),
                 tested("http://board-three/jobs", works="needs a reader"), tested("http://board-four/jobs", "blocked")]
        self.assertEqual(source_works.sites(items), {"clinic": "", "home": "", "board-one": source_works.NO_CAUSE, "board-two": None})
        self.assertEqual(source_works.count_line(items),
                         "Job sites that the search reads: 4. Passed their test: 2. Did not pass: 1. Not tested: 1.")
        self.assertEqual(source_works.tested(items), (2, [("board-one", source_works.NO_CAUSE)]))

    def test_a_test_of_another_form_is_a_problem_of_the_file(self):
        for bad in ({"state": "ready"}, {"state": "works", "own_titles": "yes"}, {"state": "works", "dates": [3]}, {"state": "fails", "why": 3}, []):
            self.assertEqual(sources.problems([board(test=bad)]), ["invalid: sources[0].test"])
        self.assertEqual(sources.problems([board(local="yes")]), ["invalid: sources[0].local"])
        self.assertEqual(sources.problems([board(platform=" ")]), ["invalid: sources[0].platform"])


def tested(address, state="allowed", local=True, works="works", own=True, reader="pages", switched_on=None, **more):
    one = board(address, reader, state, local=local, test={"state": works, "own_titles": own}, **more)
    if switched_on is not None:
        one["status"][reader]["switched_on"] = switched_on
    return one


class RegionState(unittest.TestCase):
    def test_three_working_sources_two_local_and_allowed_are_ready(self):
        items = [tested("http://board-one/jobs"), tested("http://board-two/jobs"),
                 tested("http://world-one/jobs", local=False, own=False)]
        self.assertEqual(source_works.region_state(items), "ready")

    def test_never_ready_with_only_global_sources(self):
        items = [tested("http://world-%d/jobs" % n, local=False) for n in range(5)]
        self.assertEqual(source_works.region_state(items), "limited")

    def test_one_local_source_is_not_enough_for_ready(self):
        items = [tested("http://board-one/jobs"), tested("http://world-one/jobs", local=False),
                 tested("http://world-two/jobs", local=False)]
        self.assertEqual(source_works.region_state(items), "limited")

    def test_two_working_sources_are_limited(self):
        items = [tested("http://board-one/jobs"), tested("http://board-two/jobs")]
        self.assertEqual(source_works.region_state(items), "limited")

    def test_one_working_source_is_limited(self):
        items = [tested("http://board-one/jobs"), tested("http://board-two/jobs", works="fails")]
        self.assertEqual(source_works.region_state(items), "limited")

    def test_no_working_source_is_by_hand_only(self):
        items = [tested("http://board-one/jobs", works="fails"), tested("http://board-two/jobs", works="needs a reader"),
                 board("http://board-three/jobs")]
        self.assertEqual(source_works.region_state(items), "by hand only")
        self.assertEqual(source_works.region_state([]), "by hand only")

    def test_the_titles_of_the_user_must_give_ads_on_two_sources(self):
        items = [tested("http://board-one/jobs"), tested("http://board-two/jobs", own=False),
                 tested("http://board-three/jobs", own=False)]
        self.assertEqual(source_works.region_state(items), "limited")

    def test_a_source_that_the_user_switched_on_works_but_is_not_local_with_allowed_access(self):
        for state in ("unclear", "forbidden"):
            items = [tested("http://board-one/jobs"), tested("http://board-two/jobs", state, switched_on=True),
                     tested("http://board-three/jobs", state, switched_on=True)]
            self.assertEqual(source_works.count(items), {"working": 3, "local": 1, "own_titles": 3, "low": 0})
            self.assertEqual(source_works.region_state(items), "limited")

    def test_a_local_reader_that_is_on_by_default_counts_as_local_and_its_state_stays(self):
        def reader(address, **more):
            one = tested(address, "forbidden", switched_on=True, **more)
            one["status"]["pages"]["by_default"] = True
            return one
        items = [reader("http://board-one/jobs"), reader("http://board-two/jobs"), reader("http://world-one/jobs", local=False)]
        self.assertEqual(source_works.count(items), {"working": 3, "local": 2, "own_titles": 3, "low": 0})
        self.assertEqual(source_works.region_state(items), "ready")
        self.assertEqual({one["status"]["pages"]["state"] for one in items}, {"forbidden"})

    def test_the_default_reader_of_a_site_with_one_site_for_each_country_counts_as_local(self):
        def reader(address, **more):
            one = tested(address, "forbidden", reader="api", switched_on=True, local=None, **more)
            one["status"]["api"]["by_default"] = True
            return one
        indeed, linkedin = reader("https://api.indeed.example/search"), reader("https://www.linkedin.example/search")
        items = [tested("http://board-one/jobs"), indeed, linkedin]
        self.assertEqual(source_works.count(items), {"working": 3, "local": 2, "own_titles": 3, "low": 0})
        self.assertEqual(source_works.region_state(items), "ready")
        self.assertEqual(source_works.count([linkedin])["local"], 0)  # one address serves each country
        indeed["status"]["api"].pop("by_default")  # switched on by the user: working, not local
        self.assertEqual(source_works.count(items)["local"], 1)
        other = reader("https://indeedjobs.example/api")  # the name is one part of the host, between two dots
        self.assertEqual(source_works.count([other])["local"], 0)

    def test_a_source_that_is_off_does_not_work(self):
        items = [tested("http://board-one/jobs", "unclear"), tested("http://board-two/jobs", "blocked")]
        self.assertEqual(source_works.region_state(items), "by hand only")

    def test_sources_on_one_platform_count_as_one(self):
        boards = [tested("http://ats-one/employer-%d" % n, reader="api", ats="greenhouse", name="Employer %d" % n)
                  for n in range(4)]
        self.assertEqual(source_works.count(boards)["working"], 1)
        self.assertEqual(source_works.region_state(boards), "limited")
        named = [tested("http://city-%d/jobs" % n, platform="One network") for n in range(4)]
        self.assertEqual(source_works.count(named), {"working": 1, "local": 1, "own_titles": 1, "low": 0})
        hosts = [tested("http://board-one/jobs"), tested("http://www.board-one/other")]
        self.assertEqual(source_works.count(hosts)["working"], 1)

    def test_a_platform_is_local_when_one_of_its_sources_is(self):
        items = [tested("http://ats-one/a", reader="api", ats="lever", name="A", local=False, own=False),
                 tested("http://ats-one/b", reader="api", ats="lever", name="B"),
                 tested("http://board-two/jobs"), tested("http://world-one/jobs", local=False)]
        self.assertEqual(source_works.region_state(items), "ready")


class Saved(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.old = os.environ.get(settings.VARIABLE)
        os.environ[settings.VARIABLE] = self.folder.name
        self.addCleanup(lambda: os.environ.pop(settings.VARIABLE) if self.old is None
                        else os.environ.__setitem__(settings.VARIABLE, self.old))

    def test_the_state_is_saved_with_the_date_and_the_country_of_the_test(self):
        settings.set(SOURCES, [tested("http://board-one/jobs")])
        self.assertEqual(source_works.save_state(PACK, TODAY, "de"), "limited")
        self.assertEqual(settings.get(STATE),
                         {"state": "limited", "date": "2030-06-30", "country": "DE", "working": "1"})
        self.assertEqual(settings._check_file("sources", PACK), [])

    def test_a_source_that_a_search_read_an_ad_from_works_whatever_its_test_said(self):
        addresses = ["http://board-%s/jobs" % name for name in ("one", "two", "three", "four")]
        items = [tested(addresses[0], works="fails", own=False), tested(addresses[1], works="fails"),
                 tested(addresses[2], "unclear", works="fails"), board(addresses[3])]
        settings.set(SOURCES, items)
        self.assertEqual(source_works.save_state(PACK, TODAY, "de"), "by hand only")
        later = TODAY + datetime.timedelta(days=1)
        changed = source_works.follow_search({PACK: dict(zip(addresses, ((12, True), (0, False), (4, True), (1, True))))}, later)
        self.assertEqual(changed, (["board-one", "board-four"], []))
        one, two, three, four = sources.load(PACK)
        self.assertEqual(one["test"], {"state": "works", "own_titles": True, "list_only": False, "dates": [],
                                       "why": "a search found 12 ads for your titles and places on it on 2030-07-01"})
        self.assertEqual((four["test"]["state"], four["test"]["why"], four["tested"]),
                         ("works", "a search found 1 ad for your titles and places on it on 2030-07-01", "2030-07-01"))
        self.assertEqual((two["test"]["state"], three["test"]["state"]), ("fails", "fails"))  # no ad, and a source that is off
        self.assertEqual(settings.get(STATE), {"state": "limited", "date": "2030-07-01", "country": "DE", "working": "2"})
        self.assertEqual(settings._check_file("sources", PACK), [])
        self.assertEqual(source_works.follow_search({PACK: {addresses[0]: (12, True)}}, later), ([], []))

    def test_a_site_whose_ads_are_all_below_the_limit_of_a_job_card_does_not_make_a_region_ready(self):
        addresses = ["http://board-%s/jobs" % name for name in ("one", "two", "three", "four")]
        settings.set(SOURCES, [tested(address, local=True) for address in addresses[:3]] + [tested(addresses[3], works="fails", local=True)])
        self.assertEqual(source_works.save_state(PACK, TODAY, "de"), "ready")  # no ad has a score yet: the tests count
        changed = source_works.follow_search({PACK: {addresses[0]: (3, True), addresses[1]: (2, False), addresses[3]: (1, False)}}, TODAY)
        self.assertEqual(changed, ([], ["board-two"]))
        self.assertEqual([source.get("reached") for source in sources.load(PACK)], [True, False, None, False])
        self.assertEqual([source["test"]["state"] for source in sources.load(PACK)], ["works"] * 3 + ["fails"])  # its test stays, and so does its switch
        self.assertEqual(settings.get(STATE)["state"], "limited")
        self.assertEqual(source_works.count(sources.load(PACK)), {"working": 2, "local": 2, "own_titles": 2, "low": 1})
        self.assertEqual(settings._check_file("sources", PACK), [])
        source_works.follow_search({PACK: {address: (1, False) for address in addresses}}, TODAY)
        self.assertEqual(settings.get(STATE)["state"], "limited")  # never "by hand only": the sites passed their test
        self.assertEqual(source_works.follow_search({PACK: {address: (1, True) for address in addresses}}, TODAY), (["board-four"], []))
        self.assertEqual(settings.get(STATE)["state"], "ready")

    def test_the_command_saves_and_prints_the_state(self):
        settings.set(SOURCES, [])
        done = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "source_works.py"), "state", PACK, "DE"],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "by hand only"))
        self.assertEqual(json.loads(json.dumps(settings.get(STATE)))["state"], "by hand only")

    def test_the_command_refuses_a_country_that_is_no_code(self):
        settings.set(SOURCES, [])
        done = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "source_works.py"), "state", PACK, "Germany"],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 1)
        self.assertRaises(settings.SettingsError, settings.get, STATE)


if __name__ == "__main__":
    unittest.main()
