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
    more = {"address": SEARCH, "links": LINKS, **more}
    return source_works.works(source or board(), items, TODAY, check or pages(), **more)


class Clauses(unittest.TestCase):
    def test_a_source_with_each_clause_works(self):
        result = test(ads())
        self.assertEqual(result["state"], "works")
        self.assertEqual(result["clauses"], {"address": True, "ads": True, "region": True, "first": True, "live": True})

    def test_four_different_ads_are_too_few(self):
        result = test(ads(4))
        self.assertEqual((result["state"], result["clauses"]["ads"]), ("fails", False))

    def test_the_same_ad_two_times_is_one_ad(self):
        items = ads(4) + [ad(0), ad(1, url="http://board-one/ad/1#top")]
        result = test(items)
        self.assertEqual((result["ads"], result["clauses"]["ads"]), (4, False))

    def test_an_ad_with_no_address_is_not_counted(self):
        self.assertEqual(test(ads(4) + [ad(9, url="")])["ads"], 4)

    def test_eight_of_ten_in_the_region_are_enough(self):
        items = ads(8) + [ad(8, in_region=False), ad(9, in_region=False)]
        self.assertTrue(test(items)["clauses"]["region"])

    def test_seven_of_ten_in_the_region_are_too_few(self):
        items = ads(7) + [ad(n, in_region=False) for n in (7, 8, 9)]
        result = test(items)
        self.assertEqual((result["state"], result["clauses"]["region"]), ("fails", False))

    def test_an_ad_with_no_region_mark_is_not_in_the_region(self):
        items = ads(5)
        for item in items[:2]:
            del item["in_region"]
        self.assertFalse(test(items)["clauses"]["region"])

    def test_three_of_the_first_five_for_the_job_are_enough(self):
        items = [ad(0, for_job=False), ad(1, for_job=False)] + [ad(n) for n in (2, 3, 4, 5)]
        self.assertTrue(test(items)["clauses"]["first"])

    def test_two_of_the_first_five_for_the_job_are_too_few(self):
        items = [ad(n, for_job=False) for n in (0, 1, 2)] + [ad(n) for n in (3, 4, 5, 6, 7)]
        result = test(items)
        self.assertEqual((result["state"], result["clauses"]["first"]), ("fails", False))

    def test_two_live_ads_are_too_few(self):
        gone = {ad(n)["url"]: (404, "") for n in (0, 2, 4)}
        result = test(ads(), check=pages(gone))
        self.assertEqual((result["state"], result["clauses"]["live"]), ("fails", False))

    def test_the_check_opens_no_more_pages_after_three_live_ads(self):
        check = pages()
        test(ads(8), check=check)
        self.assertEqual(len(check.asked), source_works.LIVE)

    def test_the_check_opens_at_most_five_pages(self):
        check = pages(default=(404, ""))
        result = test(ads(9), check=check)
        self.assertEqual((len(check.asked), result["clauses"]["live"]), (source_works.OPENED, False))

    def test_no_page_is_opened_when_another_clause_fails(self):
        check = pages()
        result = test(ads(4), check=check)
        self.assertEqual((check.asked, result["clauses"]["live"]), ([], None))

    def test_the_samples_are_the_live_ads(self):
        check = pages({ad(0)["url"]: (410, "")})
        self.assertEqual(test(ads(), check=check)["samples"], [ad(n)["url"] for n in (1, 2, 3)])

    def test_the_date_of_each_ad_is_recorded_also_when_it_is_old(self):
        items = ads(5) + [ad(5, posted="2022-01-03"), ad(6, posted="")]
        result = test(items)
        self.assertEqual(result["state"], "works")  # no age limit is set
        self.assertEqual(result["dates"][-2:], ["2022-01-03", ""])
        self.assertEqual(len(result["dates"]), 7)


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
        result = test(self.items(), self.feed(), check, search=False)
        self.assertEqual((result["state"], check.asked), ("works", []))

    def test_the_clause_of_the_first_five_does_not_apply_to_a_feed(self):
        items = [ad(n, for_job=False, jd="Text.") for n in range(5)] + [ad(n, jd="Text.") for n in range(5, 10)]
        result = test(items, self.feed(), search=False)
        self.assertEqual((result["state"], result["clauses"]["first"], result["ads"]), ("works", None, 5))

    def test_a_feed_with_four_items_for_the_titles_does_not_work(self):
        items = self.items(4) + [ad(n, for_job=False, jd="Text.") for n in range(4, 20)]
        result = test(items, self.feed(), search=False)
        self.assertEqual((result["state"], result["clauses"]["ads"]), ("fails", False))

    def test_a_feed_needs_no_search_address(self):
        result = test(self.items(), self.feed(), search=False, address=None, links=())
        self.assertEqual((result["state"], result["clauses"]["address"]), ("works", None))

    def test_an_item_with_a_closing_date_that_has_passed_is_not_live(self):
        items = self.items(3, deadline="2030-06-29") + [ad(n, jd="Text.", deadline="2030-06-30") for n in (3, 4)]
        result = test(items, self.feed(), search=False)
        self.assertEqual((result["state"], result["clauses"]["live"]), ("fails", False))

    def test_an_item_with_no_closing_date_is_live(self):
        self.assertTrue(source_works.item_live(ad(0, jd="Text."), TODAY))

    def test_an_item_that_is_not_in_the_feed_of_today_is_not_live(self):
        self.assertFalse(source_works.item_live(ad(0, jd="Text.", read="2030-06-29"), TODAY))
        self.assertTrue(source_works.item_live(ad(0, jd="Text.", read="2030-06-30"), TODAY))

    def test_a_lead_of_a_feed_with_no_text_is_opened_as_a_page(self):
        check = pages()
        test(ads(), self.feed(), check, search=False)
        self.assertEqual(len(check.asked), source_works.LIVE)

    def test_an_item_of_an_employer_board_with_the_full_text_is_an_opened_ad(self):
        check = pages()
        one = board("http://ats-one/list", "api", ats="greenhouse", name="Employer one")
        self.assertEqual((test(self.items(), one, check, search=False)["state"], check.asked), ("works", []))

    def test_the_text_of_a_page_source_does_not_replace_the_read_of_its_page(self):
        check = pages()
        test(self.items(), check=check)
        self.assertEqual(len(check.asked), source_works.LIVE)


class ListOnly(unittest.TestCase):
    def items(self, count=6):
        return [ad(n, employer_url="http://employer-%d/jobs/7" % n) for n in range(count)]

    def test_it_works_when_three_ads_open_at_the_address_of_the_employer(self):
        check = pages()
        result = test(self.items(), check=check, list_only=True)
        self.assertEqual((result["state"], result["list_only"]), ("works", True))
        self.assertEqual(check.asked, ["http://employer-%d/jobs/7" % n for n in range(3)])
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
        self.assertEqual((result["state"], result["clauses"]["live"]), ("fails", False))


    def test_an_item_with_the_full_text_of_a_list_only_feed_needs_the_address_of_the_employer_too(self):
        feed = board("http://feed-one/all.json", "api", name="Feed one", feed={"kind": "rss"})
        check = pages()
        result = test(ads(jd="The full text of the ad."), feed, check, search=False, list_only=True)
        self.assertEqual((result["state"], check.asked), ("fails", []))


class SearchAddress(unittest.TestCase):
    def test_an_address_of_a_link_of_the_site_with_another_word_is_from_the_site(self):
        self.assertTrue(source_works.from_links(SEARCH, LINKS))

    def test_a_guessed_address_is_refused_and_nothing_is_opened(self):
        check = pages()
        result = test(ads(), check=check, address="http://board-one/search?q=nurse")
        self.assertEqual((result["state"], result["clauses"]["address"], check.asked), ("fails", False, []))

    def test_a_guessed_query_name_is_refused(self):
        self.assertFalse(source_works.from_links("http://board-one/jobs?q=nurse&where=x", LINKS))
        self.assertFalse(source_works.from_links("http://board-one/jobs", LINKS))

    def test_another_host_is_refused(self):
        self.assertFalse(source_works.from_links("http://board-two/jobs?q=nurse", LINKS))

    def test_a_search_with_no_address_is_refused(self):
        self.assertFalse(test(ads(), address=None)["clauses"]["address"])
        self.assertFalse(source_works.from_links(SEARCH, []))

    def test_a_search_that_needs_a_form_needs_a_reader_and_nothing_is_opened(self):
        check = pages()
        result = test(ads(), check=check, form=True)
        self.assertEqual((result["state"], check.asked, result["ads"]), ("needs a reader", [], 0))


class OwnTitles(unittest.TestCase):
    def test_a_test_with_a_title_of_the_user_and_a_live_ad_for_it_counts(self):
        self.assertTrue(test(ads(), own=True)["own_titles"])

    def test_a_test_with_a_common_job_does_not_count(self):
        self.assertFalse(test(ads())["own_titles"])

    def test_a_test_with_too_few_ads_still_opens_them_for_a_title_of_the_user(self):
        check = pages()
        result = test(ads(2), check=check, own=True)
        self.assertEqual((result["state"], result["own_titles"], len(check.asked)), ("fails", True, 2))

    def test_a_guessed_address_opens_nothing_also_for_a_title_of_the_user(self):
        check = pages()
        result = test(ads(), check=check, own=True, address="http://board-one/search?q=nurse")
        self.assertEqual((result["own_titles"], check.asked), (False, []))

    def test_a_live_ad_for_another_job_does_not_count(self):
        items = [ad(n, for_job=False) for n in (0, 1)] + [ad(n) for n in (2, 3, 4, 5)]
        gone = {ad(n)["url"]: (404, "") for n in (2, 3, 4, 5)}
        self.assertFalse(test(items, check=pages(gone), own=True)["own_titles"])


class Record(unittest.TestCase):
    def test_the_test_is_saved_in_the_source_with_its_date_and_country(self):
        one = board()
        source_works.record(one, [test(ads())], TODAY, "de")
        self.assertEqual((one["tested"], one["country"], one["ads"]), ("2030-06-30", "DE", 6))
        self.assertEqual(one["samples"], [ad(n)["url"] for n in range(3)])
        self.assertEqual(one["test"]["state"], "works")
        self.assertEqual(one["test"]["dates"], ["2030-06-%02d" % (n + 1) for n in range(6)])
        self.assertEqual(sources.problems([one]), [])

    def test_one_test_that_passes_is_enough(self):
        one = board()
        source_works.record(one, [test(ads(4)), test(ads())], TODAY, "DE")
        self.assertEqual((one["test"]["state"], one["test"]["own_titles"], one["ads"]), ("works", False, 6))

    def test_the_own_test_decides_for_the_titles_of_the_user(self):
        one = board()
        source_works.record(one, [test(ads()), test(ads(2), own=True)], TODAY, "DE")
        self.assertEqual((one["test"]["state"], one["test"]["own_titles"]), ("works", True))

    def test_needs_a_reader_is_saved(self):
        one = board()
        source_works.record(one, [test(ads(), form=True)], TODAY, "DE")
        self.assertEqual((one["test"]["state"], one["ads"], one["samples"]), ("needs a reader", 0, []))
        self.assertEqual(sources.problems([one]), [])

    def test_a_test_of_another_form_is_a_problem_of_the_file(self):
        for bad in ({"state": "ready"}, {"state": "works", "own_titles": "yes"}, {"state": "works", "dates": [3]}, []):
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
            self.assertEqual(source_works.count(items), {"working": 3, "local": 1, "own_titles": 3})
            self.assertEqual(source_works.region_state(items), "limited")

    def test_a_local_reader_that_is_on_by_default_counts_as_local_and_its_state_stays(self):
        def reader(address, **more):
            one = tested(address, "forbidden", switched_on=True, **more)
            one["status"]["pages"]["by_default"] = True
            return one
        items = [reader("http://board-one/jobs"), reader("http://board-two/jobs"), reader("http://world-one/jobs", local=False)]
        self.assertEqual(source_works.count(items), {"working": 3, "local": 2, "own_titles": 3})
        self.assertEqual(source_works.region_state(items), "ready")
        self.assertEqual({one["status"]["pages"]["state"] for one in items}, {"forbidden"})

    def test_the_default_reader_of_a_site_with_one_site_for_each_country_counts_as_local(self):
        def reader(address, **more):
            one = tested(address, "forbidden", reader="api", switched_on=True, local=None, **more)
            one["status"]["api"]["by_default"] = True
            return one
        indeed, linkedin = reader("https://api.indeed.example/search"), reader("https://www.linkedin.example/search")
        items = [tested("http://board-one/jobs"), indeed, linkedin]
        self.assertEqual(source_works.count(items), {"working": 3, "local": 2, "own_titles": 3})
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
        self.assertEqual(source_works.count(named), {"working": 1, "local": 1, "own_titles": 1})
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
