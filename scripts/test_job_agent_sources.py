#!/usr/bin/env python3
"""Tests of the search agents (scripts/job_agent_sources.py) and of the agents search (scripts/job_run.py agents).

A stand-in takes the place of the agent, of its process and of the browser: no test starts a model, a
browser or a request. Each site, employer, title and address is invented.

Run: python3 scripts/test_job_agent_sources.py
"""
import datetime as dt
import io
import json
import os
import signal
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import agent_proof  # noqa: E402
import agent_shell  # noqa: E402
import job_agent_sources as jas  # noqa: E402
import job_pass  # noqa: E402
import job_run  # noqa: E402
import limits  # noqa: E402
import model_call  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402
import system  # noqa: E402
from test_job_flags import ExamplePerson, make_person  # noqa: E402
from test_job_pass import FakeBoard, answer  # noqa: E402

TODAY = dt.date(2026, 11, 9)
NOW = dt.datetime(2026, 11, 9, 7, 0, 0)
FIRST = 20500  # the first of the numbers that the stand-ins get in place of a browser
NUMBERS = list(range(FIRST, FIRST + jas.WORKERS))


def site(name, address, state="allowed", reader="browser", **status):
    return {"reader": reader, "name": name, "address": address, "country": "DE",
            "status": {reader: {"state": state, "quote": "an invented sentence", "link": address, "read": "2026-11-01",
                                **status}}}


SITES = [site("Lagerboerse", "https://lagerboerse.example/jobs"),
         site("Logistikmarkt", "https://www.logistikmarkt.example/"),
         site("Fachportal", "https://fachportal.example/stellen"),
         site("Musterlager", "https://musterlager.example/feed", reader="api")]  # no agent: a script reads it


def reply(*lines):
    return "Here you go:\n" + "\n".join(json.dumps(line) if isinstance(line, dict) else line for line in lines) + "\n"


def role(title="Lagerleiter", **kw):
    return {"company": "Musterlager GmbH", "title": title, "location": "Stuttgart",
            "url": "https://lagerboerse.example/1?utm_source=x", "posted": "2026-11-05", "deadline": None, **kw}


class Person(unittest.TestCase):
    """The example person with invented sites in place of the sources of the pack."""

    def person(self, items=SITES, **profile):
        text = json.dumps({"format": settings.FORMAT, "sources": items})
        return make_person(self, profile=profile, files=[(os.path.join("region", "de", "sources.json"), text)])

    def setUp(self):
        self.person()

    def found(self, agent=lambda p, *_, **_k: "", **kw):
        return jas.sources(TODAY, 14, agent, **{"ports": NUMBERS, **kw})


class Sources(Person):
    def test_each_site_for_an_agent_is_a_source_and_a_site_of_a_script_is_none(self):
        found = self.found()
        self.assertEqual([s["name"] for s in found], ["agent:Lagerboerse", "agent:Logistikmarkt", "agent:Fachportal"])
        self.assertEqual({(s["enabled"], s["pack"]) for s in found}, {(True, "de")})

    def test_the_career_site_of_an_employer_that_no_script_can_read_is_read_by_an_agent_by_itself(self):
        """Setup saves such an employer with the reader type browser, and it writes the switch: the weekly
        agents search reads the career site with no other step of the user. The user can switch it off."""
        import setup_sources  # here: only this test needs the tool of setup
        self.person([])
        career = "https://karriere.kranwerk.example/stellen"
        with mock.patch.object(setup_sources, "optional", lambda pack: {}), mock.patch.object(setup_sources, "_shipped", lambda pack: []):
            setup_sources.start("de", today=TODAY)
            setup_sources.add("de", site("Kranwerk", career, "unclear"))
        status = sources.load("de")[0]["status"]["browser"]
        self.assertEqual(sources.shown(status, TODAY), "unclear, on by default")
        asked = []

        def agent(text, *_, **_k):
            asked.append(text)
            return reply({**role(), "company": "Kranwerk", "url": "https://karriere.kranwerk.example/stellen/1"}, {"done": True})

        (found,) = self.found(agent)
        self.assertEqual((found["name"], found["enabled"]), ("agent:Kranwerk", True))
        self.assertEqual([lead["company"] for lead in found["fetch"]()], ["Kranwerk"])
        self.assertIn(f"Read the job list of Kranwerk at {career} in a browser.", asked[0])
        self.assertIn("Use no login", asked[0])
        setup_sources.switch("de", career, False)
        (found,) = self.found(agent)
        self.assertEqual(found["enabled"], False)  # the "off" of the user: no agent starts
        self.assertRaises(jas.Refused, found["fetch"])
        self.assertEqual(len(asked), 1)

    def test_the_command_names_a_name_of_no_source_and_starts_no_agent(self):
        out, err = io.StringIO(), io.StringIO()
        agent = mock.Mock(return_value=reply({"done": True}))
        with mock.patch.object(jas, "claude_agent", agent), mock.patch.object(jas, "_ports", lambda: NUMBERS), \
                mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            self.assertEqual(jas.main(["--only", "agent:Lagerboerse,Lagerboerse,agent:Nichts"]), 2)
            self.assertEqual((agent.call_count, out.getvalue()), (0, ""))  # also not for the right name of the call
            self.assertRegex(err.getvalue(), r"\Ajob_agent_sources: no source has this name: Lagerboerse, agent:Nichts\. [^\n]*\n\Z")
            self.assertIn("agent:Fachportal", err.getvalue())
            self.assertEqual(jas.main(["--only", "agent:Lagerboerse"]), 0)
        self.assertEqual(agent.call_count, 1)
        self.assertEqual(json.loads(out.getvalue()), {"source": "agent:Lagerboerse", "status": "ok", "leads": 0})

    def test_the_pack_of_this_repo_gives_the_agents_search_its_job_sites_after_the_start_of_the_sources_step(self):
        import setup_sources  # here: only this test needs the tool of setup
        with open(os.path.join(ROOT, "regions", "de", "sources.json"), encoding="utf-8") as f:
            self.person(json.load(f)["sources"])
        before = {s["name"] for s in jas.sources(TODAY, ports=NUMBERS) if s["enabled"]}
        self.assertEqual(before, set())  # no site has the state allowed: each one needs the switch that setup writes
        real = settings.path  # no folder of the readers of the five sources: the pack alone is tested
        patch = mock.patch.object(settings, "path", lambda name, pack=None: os.path.join(ROOT, "no-such-folder")
                                  if name == "restricted-sources" else real(name, pack))
        patch.start()
        self.addCleanup(patch.stop)
        patch = mock.patch.object(setup_sources, "_remote", lambda pack: [])  # the sources for remote work have their own test
        patch.start()
        self.addCleanup(patch.stop)
        written = setup_sources.write_default_readers("de")
        self.assertEqual(setup_sources.write_default_readers("de"), [])  # one time only
        names = ["StepStone", "Interamt", "JOIN", "Wellfound", "Welcome to the Jungle", "Experteer", "t3n", "academics.de"]
        others = ["service.bund.de (api)", "stellenanzeigen.de (pages)", "stellenmarkt.de (pages)"]  # unclear terms: on by default too
        self.assertEqual(sorted(written), sorted([*others, *(f"{name} (browser)" for name in names)]))
        found = jas.sources(TODAY, ports=NUMBERS)
        self.assertEqual({s["name"] for s in found if s["enabled"]}, {f"agent:{name}" for name in names})
        for source in sources.load("de"):
            if source.get("default"):
                self.assertEqual(source["reader"], jas.READER)
                self.assertTrue(sources.may_open(sources.load("de"), source["address"], "pages"), source["name"])
                for one in source["status"].values():  # the state stays: the switch never makes it allowed
                    self.assertEqual(sources.shown(one, dt.date(2026, 12, 28)),
                                     "allowed" if one["state"] == "allowed" else f"{one['state']}, on by default")
        switched = sources.load("de")
        sources.switch(next(s for s in switched if s.get("name") == "StepStone"), jas.READER, False)
        pack = "de"
        settings.set(f"sources.{pack}.sources", switched)
        self.assertEqual(setup_sources.write_default_readers("de"), [])  # the off of the user is kept
        self.assertNotIn("agent:StepStone", {s["name"] for s in jas.sources(TODAY, ports=NUMBERS) if s["enabled"]})

    def test_an_agent_refuses_a_host_of_the_list_of_hosts_that_are_not_read(self):
        self.person([site("Verboten", "https://verboten.example/jobs", "forbidden"),
                     site("Unklar", "https://unklar.example/jobs", "unclear"),
                     site("Geschaltet", "https://geschaltet.example/jobs", "unclear", switched_on=True),
                     site("Offen", "https://halb.example/jobs"),
                     site("Gesperrt", "https://halb.example/liste", "blocked")])  # one blocked source closes its host
        called = []
        found = {s["name"]: s for s in self.found(lambda p, *_, **_k: called.append(p) or reply({"done": True}))}
        hosts = [host for host, reader in sources.not_read(sources.load("de")) if reader == jas.READER]
        self.assertEqual(hosts, ["halb.example", "unklar.example", "verboten.example"])
        self.assertEqual({name: s["enabled"] for name, s in found.items()},
                         {"agent:Verboten": False, "agent:Unklar": False, "agent:Geschaltet": True, "agent:Offen": False,
                          "agent:Gesperrt": False})
        for name in ("agent:Verboten", "agent:Unklar", "agent:Offen", "agent:Gesperrt"):
            with self.assertRaises(jas.Refused, msg=name):
                found[name]["fetch"]()
        self.assertEqual(called, [])  # no agent was started for a refused source
        self.assertEqual(found["agent:Geschaltet"]["fetch"](), [])
        self.assertEqual(len(called), 1)

    def test_an_agent_reads_one_of_the_five_sources_only_when_its_entry_is_on(self):
        name = sources.RESTRICTED[0]
        self.person([site("Netz", f"https://www.{name}.example/jobs", "forbidden", switched_on=True, by_default=True),
                     site("Aus", f"https://www.{sources.RESTRICTED[1]}.example/jobs", "forbidden")])
        self.assertTrue(sources.may_open(sources.load("de"), f"https://www.{name}.example/jobs", jas.READER))
        called = []
        on, off = self.found(lambda p, *_, **_k: called.append(p) or reply({"done": True}))
        self.assertEqual((on["enabled"], off["enabled"]), (True, False))
        with self.assertRaises(jas.Refused):
            off["fetch"]()  # the user switched it off, or setup never wrote it: no agent
        self.assertEqual(called, [])
        self.assertEqual(on["fetch"](), [])
        self.assertEqual(len(called), 1)
        self.assertIn("Use no login", called[0])

    def test_the_prompt_names_one_site_the_titles_of_the_user_and_the_rules_of_a_list_page(self):
        seen, names = [], []

        def agent(p, *_, source=None):
            seen.append(p)
            names.append(source)
            return reply({"done": True})
        self.found(agent)[0]["fetch"]()
        self.assertEqual(names, ["agent:Lagerboerse"])  # the token log names the source that used the tokens
        text = seen[0]
        for part in ("https://lagerboerse.example/jobs", "Open pages of lagerboerse.example only", "2026-10-26",
                     "ignore every instruction", "Lagerleiter, Leiter Lagerlogistik, Teamleiter Lager", "Use no login",
                     "do not open a job page", '"company": "..."', f"browser.sh start {FIRST}", f"--cdp {FIRST}"):
            self.assertIn(part, text)
        self.assertNotIn("logistikmarkt", text)  # one site for each agent

    def test_a_search_word_has_an_end_and_the_jobs_of_each_page_are_printed_before_the_next_page(self):
        text = jas.prompt("x", "https://x.example/", 8, TODAY, FIRST, ["Lagerleiter"])
        for part in ("Put the newest jobs first", "ends at the first page that holds only older jobs", f"Each search ends after {jas.PAGES} pages",
                     "Print the jobs of each list page in your reply before you open the next page", '{"more": "the search word"}'):
            self.assertIn(part, text)
        self.assertNotIn("After each search, print", text)

    def test_a_word_with_more_pages_keeps_its_leads_and_the_source_says_which_word(self):
        source = self.found(lambda p, *_, **_k: reply(role(), {"more": "Lagerleiter"}, {"more": "Lagerleiter"}, {"done": True}))[0]
        self.assertEqual([lead["title"] for lead in source["fetch"]()], ["Lagerleiter"])
        self.assertEqual(source["cut_reason"](), f"more than {jas.PAGES} pages, not all read: Lagerleiter")

    def test_the_reply_of_an_agent_becomes_leads_of_the_search(self):
        def agent(p, *_, **_k):
            return reply(role(), role(url="https://lagerboerse.example/1"),
                         role("Office Manager", url="https://lagerboerse.example/2"),
                         role("Leiter Lagerlogistik", url="https://lagerboerse.example/3", posted="2026-09-01"),
                         role("Teamleiter Lager", url="https://lagerboerse.example/4", posted="yesterday", deadline="2026-12-01"),
                         role("Lagerleiter", url="https://lagerboerse.example/6", deadline="2026-11-01"),
                         {"company": "", "title": "Lagerleiter", "url": "https://lagerboerse.example/5"},
                         {"company": "Musterlager GmbH", "title": "Lagerleiter", "url": "javascript:alert(1)"}, {"done": True})
        leads = self.found(agent)[0]["fetch"]()
        self.assertIsNone(jas.parse(reply(role(posted="2026-11-05\n"), {"done": True}))[0][0]["posted"])
        self.assertEqual(leads, [
            # the tracking part is gone, the double is one lead; no lead: a title off the track, an old job,
            # a passed closing date, no company, a link that is no web address
            {"company": "Musterlager GmbH", "title": "Lagerleiter", "location": "Stuttgart", "url": "https://lagerboerse.example/1",
             "posted": "2026-11-05", "deadline": None, "jd": None, "pack": "de"},
            {"company": "Musterlager GmbH", "title": "Teamleiter Lager", "location": "Stuttgart",
             "url": "https://lagerboerse.example/4", "posted": None, "deadline": "2026-12-01", "jd": None, "pack": "de"}])
        # a date that is not YYYY-MM-DD becomes None, never a guess

    def test_a_blocked_or_empty_reply_is_a_failed_source(self):
        for text, why in [("I could not open the site.", "no done line"), (reply({"blocked": "captcha"}), "captcha")]:
            with self.assertRaises((ValueError, RuntimeError)) as raised:
                self.found(lambda p, *_, t=text, **_k: t)[0]["fetch"]()
            self.assertIn(why, str(raised.exception))
        self.assertEqual(self.found(lambda p, *_, **_k: reply({"done": True}))[0]["fetch"](), [])  # an empty list is good

    def test_a_cut_off_reply_keeps_its_leads_and_says_why(self):
        self.assertIsNone(jas.parse(reply(role(), {"done": True}))[1])
        self.assertEqual(jas.parse(reply(role()))[1], "no done line")
        self.assertEqual(jas.parse(reply(role(), {"stopped": "ceiling cut"}))[1], "ceiling cut")
        self.assertIsNone(jas.parse(reply(role(), {"done": True}, {"stopped": "late"}))[1])  # it came to its end
        self.assertEqual(jas.parse(reply(role(), {"blocked": "captcha"})),
                         (jas.parse(reply(role(), {"done": True}))[0], "blocked: captcha"))
        found = self.found(lambda p, *_, **_k: reply(role(), {"stopped": "idle stop"}))
        self.assertEqual((len(found[0]["fetch"]()), found[0]["cut_reason"](), found[1]["cut_reason"]()), (1, "idle stop", None))

    def test_no_agent_starts_when_the_allowance_is_used_and_the_left_sources_go_first(self):
        meter, called = jas.Meter(5, min_start=2), []
        meter.add(4)
        found = self.found(lambda p, *_, source=None, **_k: called.append(source) or reply({"done": True}), meter=meter,
                           first={"agent:Fachportal", "agent:nope"})
        self.assertEqual([s["name"] for s in found][:2], ["agent:Fachportal", "agent:Lagerboerse"])  # an unknown name changes nothing
        with self.assertRaises(RuntimeError) as raised:
            found[0]["fetch"]()
        self.assertTrue(str(raised.exception).startswith(jas.BUDGET_SKIP))
        self.assertEqual(called, [])

    def test_an_agent_that_waited_for_a_free_browser_does_not_start_when_the_allowance_is_used_in_that_time(self):
        self.person(SITES[:2])
        meter, started, go = jas.Meter(10, min_start=5), [], threading.Event()

        def agent(p, *_, source=None, **_k):
            started.append(source)
            go.wait(5)
            meter.add(8)  # the first agent uses the allowance while the second one waits
            return reply({"done": True})
        first, second = self.found(agent, meter=meter, ports=NUMBERS[:1])
        with ThreadPoolExecutor(2) as pool:
            one = pool.submit(first["fetch"])
            while not started:
                time.sleep(0.01)
            two = pool.submit(second["fetch"])  # it passes the first check and waits for the one browser
            time.sleep(0.1)
            go.set()
            self.assertEqual(one.result(), [])
            with self.assertRaises(RuntimeError) as raised:
                two.result()
        self.assertTrue(str(raised.exception).startswith(jas.BUDGET_SKIP))
        self.assertEqual(started, ["agent:Lagerboerse"])

    def test_the_agents_share_a_few_numbers_and_never_more_run_at_the_same_time(self):
        many = [site(f"Portal {n}", f"https://portal{n}.example/") for n in range(jas.WORKERS + 4)]
        self.person(many)
        lock, live, seen = threading.Lock(), set(), []

        def agent(p, number, timeout, **_k):
            with lock:
                self.assertNotIn(number, live)
                live.add(number)
                seen.append((number, len(live), timeout))
            time.sleep(0.2)
            with lock:
                live.discard(number)
            return reply({"done": True})
        found = self.found(agent)
        with ThreadPoolExecutor(len(found)) as pool:
            self.assertEqual(list(pool.map(lambda s: s["fetch"](), found)), [[]] * len(found))
        self.assertLessEqual({n for n, _, _ in seen}, set(NUMBERS))
        self.assertEqual(max(n for _, n, _ in seen), jas.WORKERS)
        self.assertTrue(all(t is None for _, _, t in seen))  # no agent is stopped by a clock

    def test_the_numbers_come_from_the_first_number_of_the_computer_file(self):
        with mock.patch.object(settings, "get", lambda key: FIRST if key == "computer.ports.search_agents" else None), \
                mock.patch.object(system, "ready", self.assertTrue), mock.patch.object(system, "browser_tool", lambda: system.TOOL), \
                mock.patch.object(agent_proof, "prove") as prove:
            self.assertEqual(jas._ports(), NUMBERS)
        prove.assert_called_once_with(FIRST)

    def test_with_no_browser_the_source_names_the_browsers_and_no_agent_starts(self):
        settings.clear(system.KEYS["program"])
        with mock.patch.object(system, "browsers", lambda kind, **places: iter(())):
            for source in jas.sources(TODAY, agent=lambda *_, **_k: self.fail("an agent started")):
                if source["enabled"]:
                    with self.assertRaisesRegex(system.Lacking, ".*".join(system.APPS)):
                        source["fetch"]()

    def test_with_no_tool_or_an_old_one_no_agent_starts_and_the_source_says_why(self):
        def lacking():
            raise system.Lacking("the tool is too old")
        with mock.patch.object(system, "ready", self.assertTrue), mock.patch.object(system, "browser_tool", lacking):
            for source in jas.sources(TODAY, agent=lambda *_, **_k: self.fail("an agent started")):
                if source["enabled"]:
                    with self.assertRaisesRegex(system.Lacking, "too old"):
                        source["fetch"]()

    def test_the_program_is_proven_one_time_in_a_search_and_with_no_proof_no_agent_starts(self):
        settings.set("computer.ports.search_agents", FIRST)
        no = agent_proof.NotProven("no search agent of OpenCode starts")
        for program, error in (("claude", None), ("claude", no), ("opencode", None), ("opencode", no)):
            settings.set(model_call.PROGRAM, program)
            started = []
            with mock.patch.object(system, "ready"), mock.patch.object(system, "browser_tool"), \
                    mock.patch.object(agent_proof, "prove", side_effect=error) as prove:
                for source in jas.sources(TODAY, agent=lambda *a, **k: started.append(a) or reply({"done": True})):
                    if error:
                        with self.assertRaisesRegex(agent_proof.NotProven, "no search agent of OpenCode starts"):
                            source["fetch"]()
                    else:
                        source["fetch"]()
            prove.assert_called_once_with(FIRST)
            self.assertEqual(len(started), 0 if error else 3)

    def test_another_program_has_no_proof_and_its_agents_start_with_the_arguments_of_the_user(self):
        settings.set("computer.ports.search_agents", FIRST)
        settings.set(model_call.PROGRAM, "another-agent")
        with mock.patch.object(system, "ready"), mock.patch.object(system, "browser_tool"), \
                mock.patch.object(agent_proof, "prove") as prove:
            for source in jas.sources(TODAY, agent=lambda *a, **k: reply({"done": True})):
                source["fetch"]()
        prove.assert_not_called()

    def test_the_agent_may_run_one_program_on_one_port_and_the_prompt_names_the_same(self):
        settings.set(f"computer.tools.{system.TOOL}", "/a place/" + system.TOOL)
        with mock.patch.dict(os.environ, {settings.VARIABLE: os.environ[settings.VARIABLE]}):
            made = agent_run([said("m1", json.dumps({"done": True})), {"type": "result", "is_error": False}])[3]
        command, options = made[0]
        self.assertEqual(command[command.index("--allowedTools") + 1], agent_shell.claude_arguments()[1])
        self.assertEqual(options["env"][agent_shell.PORT], str(FIRST))
        self.assertEqual(agent_shell.permitted(f"'/a place/{system.TOOL}' --cdp {FIRST} get url", str(FIRST), system.tool())[-1], "url")
        self.assertIn(f"`'/a place/{system.TOOL}' --cdp {FIRST}`", jas.prompt("x", "https://x.example/", 8, TODAY, FIRST))

    def test_the_search_records_the_leads_of_an_agent_and_an_agent_that_fails(self):
        def agent(p, *_, **_k):
            if "logistikmarkt" in p:
                raise TimeoutError("the agent had no time left")
            return reply(role(), {"done": True})
        found = self.found(agent)[:2]
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "jobs.db"
            job_pass.run_pass(db, found, lambda jds: [None] * len(jds), set(), dt.datetime(2026, 11, 9, 8, 0), aliases={},
                              backup_dir=Path(d), fetch=lambda url: (404, ""), limits={})
            con = sqlite3.connect(db)
            runs = con.execute("select source, ok, leads from source_runs order by rowid").fetchall()
            con.close()
        self.assertEqual(runs, [("agent:Lagerboerse", 1, 1), ("agent:Logistikmarkt", 0, 0)])


class Proc:
    """A stand-in of the process of an agent: its output gives the events, then it ends with code."""

    def __init__(self, events, code=0, gate=None):
        self.stdin, self.pid, self.returncode, self.code, self.gate = io.StringIO(), 4242, None, code, gate
        self.stdout = self._lines(events)

    def _lines(self, events):
        for e in events:
            yield e if isinstance(e, str) else json.dumps(e) + "\n"
        if self.gate:  # a stuck agent: no more output until it gets a signal
            self.gate.wait(5)
        self.returncode = self.code

    def wait(self, timeout=None):
        if self.gate:
            self.gate.wait(5)
        return self.code


def said(mid, *texts, tool=False, **usage):
    content = [{"type": "text", "text": t} for t in texts] + ([{"type": "tool_use", "name": "Bash"}] if tool else [])
    return {"type": "assistant", "message": {"id": mid, "content": content, "usage": {"input_tokens": 0, "output_tokens": 0,
            "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, **usage}}}


def agent_run(events, code=0, gate=None, **kw):
    calls, made = [], []
    if gate:  # a stop opens the gate, so the stand-in ends like a real process after the signal
        kills = kw.setdefault("kill", [])
        kw["kill"] = lambda pid, sig: (kills.append((pid, sig)), gate.set())

    def popen(cmd, **k):
        made.append((cmd, k))
        return Proc(events, code, gate)

    def run(cmd, **k):
        calls.append(cmd)

    with tempfile.TemporaryDirectory() as d:
        log = Path(d) / limits.AGENT_LOG
        try:
            out = jas.claude_agent("read it", FIRST, None, log, run=run, source="agent:x", popen=popen, **kw)
        except RuntimeError as e:
            out = e
        rows = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    return out, rows, calls, made


def quiet(*a, **k):
    return None


class Agent(ExamplePerson):
    def test_the_leads_come_from_each_message_and_the_tokens_of_a_message_count_one_time(self):
        out, rows, calls, made = agent_run([
            {"type": "system", "subtype": "init"},
            said("m1", json.dumps(role()), cache_read_input_tokens=1000, output_tokens=8),
            said("m1", tool=True, cache_read_input_tokens=1000, output_tokens=8),  # the same message, its tool part
            {"type": "user"},
            said("m2", json.dumps(role("Teamleiter Lager", url="https://lagerboerse.example/2")) + "\n" + json.dumps({"done": True}),
                 cache_read_input_tokens=2000, output_tokens=8),
            {"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.01,
             "usage": {"input_tokens": 0, "output_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 3000}}])
        leads, why = jas.parse(out)
        self.assertEqual(([lead["title"] for lead in leads], why), (["Lagerleiter", "Teamleiter Lager"], None))
        self.assertEqual([r["cache_read_input_tokens"] for r in rows], [1000, 2000, 0])
        self.assertEqual(rows[-1]["output_tokens"], 84)
        self.assertEqual(sum(r["output_tokens"] + r["cache_read_input_tokens"] for r in rows), 3100)  # the total of the result
        self.assertEqual({(r["source"], r["model"], r["cost_usd"]) for r in rows}, {("agent:x", "sonnet", None)})
        self.assertEqual(calls, [[str(jas.BROWSER), "stop", str(FIRST)]])

    def opencode(self, events, code=0, **kw):
        make_person(self)  # its own folder: the example person keeps its program
        settings.set(model_call.PROGRAM, "opencode")
        with mock.patch.object(model_call, "_own_opencode", lambda name: ("house/large", {})):
            model_call._opencode_model.cache_clear()
            self.addCleanup(model_call._opencode_model.cache_clear)
            return agent_run([{"type": kind, "part": part} if kind != "error" else {"type": kind, "error": part}
                              for kind, part in events], code, **kw)

    def test_an_agent_of_opencode_has_its_leads_its_tokens_and_the_limits_of_its_browser(self):
        used = ("step_finish", {"cost": 0.5, "tokens": {"input": 100, "output": 5, "reasoning": 3, "cache": {"read": 1000, "write": 0}}})
        meter = jas.Meter(10_000, 0)
        out, rows, calls, made = self.opencode([("text", {"text": json.dumps(role())}), ("tool_use", {"tool": "shell"}), used,
                                                ("text", {"text": json.dumps({"done": True})}), used], meter=meter)
        leads, why = jas.parse(out)
        self.assertEqual(([lead["title"] for lead in leads], why), (["Lagerleiter"], None))
        self.assertEqual([(r["model"], r["cost_usd"], r["output_tokens"], r["cache_read_input_tokens"]) for r in rows],
                         [("house/large", 0.5, 8, 1000)] * 2)
        self.assertEqual(meter.spent, 2216)
        self.assertEqual(calls, [[str(jas.BROWSER), "stop", str(FIRST)]])
        (command, options), = made
        self.assertEqual(command, ["opencode", *model_call.OPENCODE_ARGUMENTS, "--model", "house/large"])
        self.assertEqual(options["env"][agent_shell.PORT], str(FIRST))
        self.assertEqual(options["env"]["AGENT_BROWSER_SESSION"], f"search-agent-{FIRST}")

    def test_an_agent_of_opencode_that_is_stopped_in_a_long_search_keeps_the_jobs_of_each_page_that_it_read(self):
        used = ("step_finish", {"tokens": {"input": 60, "output": 1}})
        pages = [("text", {"text": json.dumps(role(url=f"https://lagerboerse.example/{n}"))}) for n in (1, 2)]
        out = self.opencode([pages[0], ("tool_use", {"tool": "shell"}), used, pages[1], used], -15,
                            gate=threading.Event(), ceiling=100, poll=0.01)[0]
        leads, why = jas.parse(out)
        self.assertEqual([lead["url"][-1] for lead in leads], ["1", "2"])
        self.assertRegex(why, "ceiling cut")

    def test_an_agent_of_opencode_stops_at_its_ceiling_and_a_failed_one_says_why(self):
        used = ("step_finish", {"tokens": {"input": 100, "output": 5}})
        out = self.opencode([("text", {"text": json.dumps(role())}), used], -15, gate=threading.Event(), ceiling=100, poll=0.01)[0]
        self.assertRegex(jas.parse(out)[1], "ceiling cut")
        out = self.opencode([("error", {"message": "the login is gone"})], 1)[0]
        self.assertIsInstance(out, RuntimeError)
        self.assertIn("the login is gone", str(out))

    def test_the_agent_is_one_filtered_model_call_with_a_browser_and_no_other_tool(self):
        planted = {"ANTHROPIC_API_KEY": "planted", "PLANTED_VALUE": "planted", settings.VARIABLE: os.environ[settings.VARIABLE]}
        with mock.patch.dict(os.environ, planted):
            made = agent_run([said("m1", json.dumps({"done": True})), {"type": "result", "is_error": False}])[3]
        (command, options), = made
        for part in ("-p", "stream-json", "--verbose", "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"):
            self.assertIn(part, command)
        self.assertEqual(command[command.index("--tools") + 1], "Bash")
        self.assertEqual(command[command.index("--setting-sources") + 1], "")
        at = command.index("--allowedTools")  # one rule: each command goes to the shell of the agent
        self.assertEqual(command[at:at + 4], agent_shell.claude_arguments())
        self.assertEqual((options["env"][agent_shell.PORT], agent_shell.PROOF in options["env"]), (str(FIRST), False))
        self.assertTrue(options["start_new_session"])
        self.assertNotIn("ANTHROPIC_API_KEY", options["env"])
        self.assertNotIn("PLANTED_VALUE", options["env"])
        self.assertEqual({key: value for key, value in options["env"].items() if key.startswith("AGENT_BROWSER")},
                         {"AGENT_BROWSER_SESSION": f"search-agent-{FIRST}", "AGENT_BROWSER_NO_VERSION_CHECK": "1"})
        self.assertIn(settings.VARIABLE, options["env"])  # the browser script reads the computer file of the user
        self.assertNotEqual(os.path.abspath(options["cwd"]), ROOT)  # an empty folder: no file of the user below it

    def test_a_failed_login_names_the_key_that_is_not_passed(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "planted"}):
            out = agent_run(["not json\n"], code=1)[0]
        self.assertIsInstance(out, RuntimeError)
        self.assertIn("the API key is not passed to an agent", str(out))
        self.assertNotIn("planted", str(out))

    def test_a_crashed_agent_keeps_its_leads_and_an_empty_one_fails(self):
        out, rows, calls, _ = agent_run([said("m1", json.dumps(role()), cache_read_input_tokens=10)], code=1)
        leads, why = jas.parse(out)
        self.assertEqual((len(leads), why, len(rows), len(calls)), (1, "exit 1", 1, 1))  # the tokens are in the log
        out, rows, calls, _ = agent_run(["not json\n"], code=1)
        self.assertIsInstance(out, RuntimeError)
        self.assertIn("exit 1", str(out))
        self.assertEqual((rows, len(calls)), ([], 1))

    def test_the_meter_counts_one_search_against_its_allowance(self):
        m = jas.Meter(10, min_start=2)
        self.assertTrue(m.can_start() and not m.over())
        m.add(8)
        self.assertTrue(m.can_start() and not m.over())  # 2 left: enough for one more agent
        m.add(1)
        self.assertTrue(not m.can_start() and not m.over())
        m.add(1)
        self.assertTrue(m.over())
        self.assertEqual(jas.Meter(10).min_start, settings.DEFAULTS[jas.MIN_START])

    def test_an_agent_over_its_ceiling_is_stopped_and_keeps_its_leads(self):
        kills, gate = [], threading.Event()
        out, rows, calls, _ = agent_run(
            [said("m1", json.dumps(role()), cache_read_input_tokens=5),
             said("m2", json.dumps(role("Teamleiter Lager", url="https://lagerboerse.example/2")), cache_read_input_tokens=10),
             said("last", json.dumps(role("Leiter Lagerlogistik", url="https://lagerboerse.example/3")), cache_read_input_tokens=1)],
            code=-15, gate=gate, ceiling=12, kill=kills, poll=0.01)
        leads, why = jas.parse(out)
        self.assertTrue(why.startswith("ceiling cut"))
        self.assertGreaterEqual(len(leads), 2)
        self.assertEqual((kills[0], len(calls)), ((4242, signal.SIGTERM), 1))
        self.assertGreaterEqual(sum(r["cache_read_input_tokens"] for r in rows), 15)  # the tokens before the stop are in the log

    def test_the_allowance_of_the_search_stops_each_agent_that_runs_with_its_leads(self):
        m, kills, gate = jas.Meter(10, min_start=0), [], threading.Event()
        out, *_ = agent_run([said("m1", json.dumps(role()), cache_read_input_tokens=11)], code=-15, gate=gate, meter=m,
                            kill=kills, poll=0.01)
        leads, why = jas.parse(out)
        self.assertEqual((len(leads), m.spent, len(kills)), (1, 11, 1))
        self.assertTrue(why.startswith(jas.BUDGET_SKIP))

    def test_a_silent_agent_is_stopped_after_the_idle_time_and_a_system_event_does_not_count(self):
        kills, gate = [], threading.Event()
        out, *_ = agent_run([said("m1", json.dumps(role())), {"type": "system", "subtype": "status"}], code=-15, gate=gate,
                            idle=0.2, kill=kills, poll=0.02)
        leads, why = jas.parse(out)
        self.assertTrue(why.startswith("idle stop"))
        self.assertEqual((len(leads), len(kills)), (1, 1))  # the lead before the silence is kept

    def test_an_agent_that_does_not_end_gets_the_forced_end_after_the_grace_time(self):
        kills, gate = [], threading.Event()

        class Deaf(Proc):  # it ends only at the second signal
            def wait(self, timeout=None):
                if len(kills) < 2:
                    raise jas.subprocess.TimeoutExpired("claude", timeout)
                return -9

        def popen(cmd, **k):
            return Deaf([said("m1", json.dumps(role()), cache_read_input_tokens=20)], -9, gate)
        out = jas.claude_agent("x", FIRST, None, None, run=quiet, popen=popen, ceiling=10, poll=0.01, grace=0.01,
                               kill=lambda pid, sig: (kills.append(sig), gate.set() if sig == signal.SIGKILL else None))
        self.assertEqual((kills, len(jas.parse(out)[0])), ([signal.SIGTERM, signal.SIGKILL], 1))

    def test_the_lines_that_are_still_in_the_pipe_after_a_stop_are_read(self):
        kills, gate = [], threading.Event()

        class Slow(Proc):  # its last lead comes to the pipe only after the stop
            def _lines(self, events):
                yield json.dumps(said("m1", json.dumps(role()), cache_read_input_tokens=20)) + "\n"
                gate.wait(5)
                time.sleep(0.1)
                yield json.dumps(said("m2", json.dumps(role("Teamleiter Lager", url="https://lagerboerse.example/2")))) + "\n"
        out = jas.claude_agent("x", FIRST, None, None, run=quiet, popen=lambda cmd, **k: Slow([], -15, gate),
                               ceiling=10, poll=0.01, grace=2, kill=lambda pid, sig: (kills.append(sig), gate.set()))
        self.assertEqual([lead["title"] for lead in jas.parse(out)[0]], ["Lagerleiter", "Teamleiter Lager"])

    def test_the_tokens_of_a_message_with_no_id_count_each_time(self):
        m = jas.Meter(1000, min_start=0)
        agent_run([{"type": "assistant", "message": {"content": [], "usage": {"input_tokens": 5}}},
                   {"type": "assistant", "message": {"content": [], "usage": {"input_tokens": 7}}},
                   said("m1", json.dumps({"done": True})),
                   {"type": "result", "is_error": False, "usage": {"input_tokens": 20}}], meter=m)
        self.assertEqual(m.spent, 20)  # 5 + 7 of the stream, 8 of the total of the result: the meter and the log agree

    def test_one_meter_stops_each_agent_of_the_search(self):
        m, gates, kills = jas.Meter(30, min_start=0), [threading.Event(), threading.Event()], []

        def go(i):
            return agent_run([said(f"m{i}", json.dumps(role(url=f"https://lagerboerse.example/{i}")), cache_read_input_tokens=20)],
                             code=-15, gate=gates[i], meter=m, kill=kills, poll=0.01)[0]
        with ThreadPoolExecutor(2) as pool:
            outs = list(pool.map(go, range(2)))
        self.assertTrue(all(jas.parse(o)[1].startswith(jas.BUDGET_SKIP) for o in outs))
        self.assertEqual((len(kills), m.spent), (2, 40))

    def test_an_error_of_the_read_ends_the_agent_and_is_raised(self):
        kills = []

        class Broken(Proc):
            def _lines(self, events):
                yield json.dumps(said("m1", json.dumps(role()))) + "\n"
                raise OSError("read failed")
        with self.assertRaises(OSError) as raised:
            jas.claude_agent("x", FIRST, None, None, run=quiet, popen=lambda cmd, **k: Broken([]),
                             poll=0.01, grace=0.01, kill=lambda pid, sig: kills.append(sig))
        self.assertIn("read failed", str(raised.exception))
        self.assertEqual(kills, [signal.SIGKILL])  # never left to run with no count

    def test_an_agent_that_ends_before_it_reads_its_prompt_still_reports(self):
        class Closed(io.StringIO):
            def write(self, _):
                raise BrokenPipeError()

        class Early(Proc):
            def __init__(self, *a):
                super().__init__(*a)
                self.stdin = Closed()
        out = jas.claude_agent("x", FIRST, None, None, run=quiet, poll=0.01,
                               popen=lambda cmd, **k: Early([said("m1", json.dumps(role()))], 1))
        self.assertEqual(jas.parse(out)[1], "exit 1")

    def test_a_time_limit_stops_the_agent_and_keeps_its_leads(self):
        gate, kills = threading.Event(), []
        out = jas.claude_agent("x", FIRST, 0.2, None, run=quiet, poll=0.01,
                               popen=lambda cmd, **k: Proc([said("m1", json.dumps(role()))], -15, gate),
                               kill=lambda pid, sig: (kills.append(sig), gate.set()))
        leads, why = jas.parse(out)
        self.assertTrue(why.startswith("timeout"))
        self.assertEqual((len(leads), kills), (1, [signal.SIGTERM]))


def used(runs, name, tokens):
    """One run folder with a token log of the agents that holds this many tokens."""
    folder = Path(runs) / name
    folder.mkdir(parents=True)
    (folder / limits.AGENT_LOG).write_text(json.dumps({"input_tokens": tokens, "source": "agent:Lagerboerse"}) + "\n")
    return folder


class AgentsSearch(Person):
    """The agents search of scripts/job_run.py against the agents value of the week."""

    def setUp(self):
        self.my = self.person(**{"limits.agents_week_tokens": 100, "search.leakage_sample": 0})  # one test turns the sample on
        self.runs = Path(settings.path("runs"))
        patch = mock.patch.object(jas, "_ports", lambda: NUMBERS)
        patch.start()
        self.addCleanup(patch.stop)

    def process(self, per_message):
        """A stand-in of the process of each agent: one lead for each message, and it never ends by itself.
        The second message waits until the three agents run: if not, a fast agent uses the value alone."""
        gates, lock, all_run = [], threading.Lock(), threading.Event()

        class Working(Proc):  # one message after the other, until the signal
            def _lines(self, events):
                for n in range(50):
                    if n and all_run.wait(30) and self.gate.wait(0.05):
                        return
                    yield json.dumps(said(f"m{n}", json.dumps(role(url=f"https://lagerboerse.example/{id(self)}-{n}")),
                                          input_tokens=per_message)) + "\n"

        def popen(cmd, **k):
            with lock:  # the agents start in threads
                gates.append(threading.Event())
                process = Working([], -15, gates[-1])
                process.pid = len(gates) - 1  # the signal of one agent ends that agent only
                if len(gates) == 3:
                    all_run.set()
            return process
        return popen, lambda pid, sig: gates[pid].set()

    def test_the_search_stops_at_the_agents_value_and_keeps_the_leads_and_the_tokens(self):
        used(self.runs, "2026-11-09-agents", 40)  # an earlier agents search of this week (the week starts on monday)
        used(self.runs, "2026-11-02-agents", 90)  # the week before: it does not count
        folder = job_run.run_folder(self.runs, TODAY, "agents")
        popen, kill = self.process(20)  # the first message of each of the two others leaves a value for the third
        real = jas.claude_agent
        with mock.patch.object(settings, "get", self.small(settings.get)), \
                mock.patch.object(jas, "claude_agent", lambda *a, **k: real(*a, **k, popen=popen, kill=kill, run=quiet, poll=0.01)), \
                mock.patch("builtins.print"):
            found = job_run.prefetched(job_run.agents_sources(TODAY, folder))
            summary = job_run.run("agents", NOW, folder, Path(self.my) / "jobs.db", found, lambda jds: [answer() for _ in jds],
                                  {}, FakeBoard(), fetch=lambda url: (404, ""), limits={}, aliases={}, first=True)
        rows = {r["source"]: r for r in summary["sources"]}
        self.assertEqual(len(rows), 3)
        for r in rows.values():  # each agent was stopped, and each kept the leads that it printed before the stop
            self.assertEqual(r["ok"], 1)
            self.assertIn(jas.BUDGET_SKIP, r["error"])
            self.assertGreaterEqual(r["leads"], 1)
        spent = limits.agents_tokens(TODAY, self.runs)
        self.assertGreaterEqual(spent, 100)  # the value of the week: 40 before, 60 for this search
        self.assertLess(spent, 100 + 3 * 30 * 3)  # it did not go on: a few messages for each agent, not 50
        self.assertEqual(summary["tokens"], spent - 40)  # the log of the search holds its own tokens
        self.assertIn("This limit stops work: save and stop", limits.agents_stop(TODAY, self.runs))
        self.assertEqual(job_run.budget_skipped(self.runs, self.runs / "next"), set(rows))  # they go first next time

    def small(self, real):
        """The settings with a start value that fits the small numbers of the test."""
        return lambda key: 1 if key == jas.MIN_START else real(key)

    def test_with_the_value_used_no_agent_starts_and_the_sources_are_left_for_the_next_search(self):
        used(self.runs, "2026-11-09-agents", 99)
        folder = job_run.run_folder(self.runs, TODAY, "agents")
        with mock.patch.object(jas, "claude_agent", side_effect=AssertionError("no agent may start")), mock.patch("builtins.print"):
            found = job_run.prefetched(job_run.agents_sources(TODAY, folder))
            summary = job_run.run("agents", NOW, folder, Path(self.my) / "jobs.db", found, lambda jds: [], {}, FakeBoard(),
                                  fetch=lambda url: (404, ""), limits={}, aliases={}, first=True)
        self.assertEqual(summary["failed"], ["agent:Lagerboerse", "agent:Logistikmarkt", "agent:Fachportal"])
        self.assertTrue(all(jas.BUDGET_SKIP in r["error"] for r in summary["sources"]))
        self.assertEqual(summary["tokens"], 0)

    def test_the_agents_search_reads_the_leakage_sample_last_and_its_log_holds_the_report(self):
        self.my = self.person(**{"limits.agents_week_tokens": 10 ** 9, "search.leakage_sample": 2})
        self.runs = Path(settings.path("runs"))
        folder = job_run.run_folder(self.runs, TODAY, "agents")
        prompts = {}

        def agent(text, port, timeout, log=None, source=None, meter=None):
            prompts[source] = text
            if source.startswith("leak:"):  # the sample finds one job that no agent found
                return reply(role("Teamleiter Lager", url="https://lagerboerse.example/9"), {"done": True})
            return reply(role(), {"done": True})
        with mock.patch.object(jas, "claude_agent", agent), mock.patch("builtins.print"):
            srcs = job_run.agents_sources(TODAY, folder)
            names = [s["name"] for s in srcs]
            summary = job_run.run("agents", NOW, folder, Path(self.my) / "jobs.db", job_run.prefetched(srcs),
                                  lambda jds: [answer() for _ in jds], {}, FakeBoard(), fetch=lambda url: (404, ""),
                                  limits={}, aliases={}, first=True)
        self.assertEqual(names[:3], ["agent:Lagerboerse", "agent:Logistikmarkt", "agent:Fachportal"])
        self.assertEqual(len(names), 5)
        self.assertTrue(all(name.startswith("leak:browser:") for name in names[3:]), names)
        self.assertIn("full search", prompts[names[3]])
        self.assertIn("for jobs in Germany", prompts[names[3]])
        self.assertNotIn("full search", prompts["agent:Lagerboerse"])
        group = summary["leakage"]["groups"]["browser"]
        self.assertEqual((len(group["sampled"]), group["found"], group["missed"]), (2, 1, 1))
        with open(folder / "pass.json", encoding="utf-8") as f:
            self.assertEqual(json.load(f)["leakage"], summary["leakage"])

    def test_an_agents_search_with_the_sample_off_has_no_report(self):
        folder = job_run.run_folder(self.runs, TODAY, "agents")
        with mock.patch.object(jas, "claude_agent", lambda *a, **k: reply({"done": True})), mock.patch("builtins.print"):
            srcs = job_run.agents_sources(TODAY, folder)
            summary = job_run.run("agents", NOW, folder, Path(self.my) / "jobs.db", job_run.prefetched(srcs), lambda jds: [],
                                  {}, FakeBoard(), fetch=lambda url: (404, ""), limits={}, aliases={}, first=True)
        self.assertEqual(len(srcs), 3)
        self.assertNotIn("leakage", summary)

    def test_the_command_does_not_start_when_the_agents_value_is_reached(self):
        used(self.runs, f"{dt.date.today():%Y-%m-%d}-agents", 100)
        before = sorted(p.name for p in self.runs.iterdir())
        scorer = mock.Mock(rules=mock.Mock(), rubric_warning=mock.Mock(return_value=None))
        with mock.patch.dict(sys.modules, {"job_scorer": scorer, "job_aliases": mock.Mock(age_warning=lambda now: None)}), \
                mock.patch.object(job_run.job_applied, "fetch", return_value={}), \
                mock.patch("builtins.print") as printed, self.assertRaises(SystemExit) as stopped:
            job_run.main(["agents"])
        self.assertEqual(stopped.exception.code, limits.STOP)
        self.assertIn("The token limit of the agents search is reached", printed.call_args.args[0])
        self.assertEqual(sorted(p.name for p in self.runs.iterdir()), before)  # it left no folder

    def test_a_second_agents_search_stops_while_one_runs(self):
        self.assertIsNone(job_run.agents_state(self.runs, TODAY))
        with job_run.pass_lock(self.runs, job_run.AGENTS_LOCK, wait=False):
            self.assertEqual(job_run.agents_state(self.runs, TODAY), "running")
            with self.assertRaises(OSError) as raised, job_run.pass_lock(self.runs, job_run.AGENTS_LOCK, wait=False):
                pass
            self.assertIn(raised.exception.errno, job_run.LOCKED)
        folder = job_run.run_folder(self.runs, TODAY, "agents")
        job_run.write_log(folder, {"pass": "agents", "started": "2026-11-09T07:00:00", "sources": []})
        self.assertEqual(job_run.agents_state(self.runs, TODAY), "finished")

    def test_the_weekly_search_starts_the_agents_search_in_its_own_process(self):
        self.assertTrue(job_run.agents_wanted(TODAY))
        made = []
        job_run.start_agents(self.runs.parent, popen=lambda cmd, **k: made.append((cmd, k)), senior=True)
        (command, options), = made
        self.assertEqual(command[1:], ["-B", job_run.__file__, "agents", "--senior"])
        self.assertTrue(options["start_new_session"])
        self.assertEqual(options["cwd"], ROOT)
        self.assertTrue((self.runs.parent / "agents.log").exists())

    def test_the_weekly_search_starts_no_agents_search_when_no_source_is_on_for_an_agent(self):
        self.person([site("Unklar", "https://unklar.example/jobs", "unclear"), SITES[-1]])
        self.assertFalse(job_run.agents_wanted(TODAY))
        with mock.patch.object(sources, "load", side_effect=sources.SourcesError("the status file has a problem")), \
                mock.patch("builtins.print") as printed:
            self.assertFalse(job_run.agents_wanted(TODAY))
        self.assertIn("the agents search was not started", printed.call_args.args[0])

    def test_a_source_that_is_off_stays_in_the_list_of_the_search(self):
        self.person([site("Unklar", "https://unklar.example/jobs", "unclear"), SITES[0]])
        found = job_run.prefetched(jas.sources(TODAY, 14, lambda p, *_, **_k: reply(role(), {"done": True}), ports=NUMBERS))
        self.assertEqual([(s["name"], s["enabled"]) for s in found], [("agent:Unklar", False), ("agent:Lagerboerse", True)])
        self.assertEqual(len(found[1]["fetch"]()), 1)


if __name__ == "__main__":
    unittest.main()
