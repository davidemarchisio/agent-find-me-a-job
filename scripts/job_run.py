#!/usr/bin/env python3
"""The daily and the weekly search, one command each. Each path comes from scripts/settings.py.

  python3 scripts/job_run.py daily [--senior] [--no-cards]
  python3 scripts/job_run.py weekly [--senior]
  python3 scripts/job_run.py agents [--senior]
  python3 scripts/job_run.py due                 which search "a search" means today, in one line. It runs none.

  python3 scripts/job_run.py cards               make the job cards of the open roles that have none. It reads no
                                                 source and calls no model
--no-cards is for the first search of setup: the roles are scored, and no job card is made before the user
accepted the scoring. The command cards, or the next search, makes the cards.

"A search" with no name is the weekly search when the last weekly search is WEEKLY_EVERY (7) days old or
older, or when no weekly search ran yet. If not, it is the daily search. The command due says which, and
why: its first word is the name of the search. The search skill asks it and starts that search, so the
weekly search, the agents search and the expiry sweep run each week with no order by name.

The weekly search starts the agents search in its own process, when one source of the user is on for
an agent in a browser (scripts/job_agent_sources.py); the output of that process is the file agents.log
in the folder of the weekly search. The agents search reads each of its sources at the same time,
then it takes the lock and runs one pass with the leads. It counts against the agents value of the
week (scripts/limits.py agents): with no tokens left it does not start and ends with exit 3, and its
agents stop when the value is reached. A source that the value stopped is read first by the next
agents search. The agents search reads the leakage sample of the week too (scripts/job_leakage.py:
3 sources at the start, read last). Only one agents search runs at a time (the lock file AGENTS_LOCK), and a search that
was stopped is not continued: the next one gets a new folder. Its tokens are the file
agent_tokens.jsonl of its folder, one line for each message of an agent.

A search reads the applied roles from the tracker and the board first (job_applied.fetch: the
search stops when one of them cannot be read). Then it runs one pass (job_pass.run_pass) with the
scorer, makes a dated copy of the state file, and makes and orders the job cards (job_cards).
daily reads the sources of the last DAILY_DAYS days. weekly reads them over WEEKLY_DAYS days and
runs the expiry sweep. The first search of a user (no search came to its end yet) looks back over
profile.search.first_days (30), so it finds the ads that were open before setup (search_days). The alert emails and
the agents search keep their days. An older ad stays when it names a closing date that has not
passed: the first search opens up to 10 older ads of a site to read it (job_employer.OLD_ADS). The report counts the ads that a source left out for their age. --senior keeps only the titles from the lowest level of the target titles
up (job_levels.floor); each lead by hand is kept.

The sources are the sources of the packs of the user that a reader of the system reads
(job_sources.search_sources), the leads by hand (the file settings.path("leads")), and the job alert
emails of the user when the alert reader is on (job_alerts.source). A source
with a status that is off is not read and is listed as "off". A source that fails is recorded,
and the search goes on. Each lead by hand is kept, whatever the host of its link is.
After a daily or a weekly search, each source with an ad that reached the limit of a job card works for the state of
its pack, also when it did not pass its setup test, and a source whose scored ads are all below that limit does not
count for the state "ready" (follow_sources); the search names both.

Searches take turns: a search writes the state file only while it holds the lock file LOCK in the
folder of the runs. A search that was stopped before its end (Ctrl-C, a crash, a dead model) and
is started again on the same day continues in its own folder: the sources that it read are not
read again, and the saved ads and scores are kept. The choice is made under the lock, so a search
that still runs is never joined.

The folder of one search, settings.path("runs")/<date>-<daily, weekly or agents>[-N]:
  mode.txt      the name of the search
  tokens.jsonl  one line for each model call of the scorer
  alert-tokens.jsonl  one line for each model call of the alert reader
  fetch.jsonl   one line for each address that a reader asked for, with the robots.txt result
                (scripts/robots.py). A forbidden address is in the log and is not opened.
  pass.json     the log of the run, written whole (a new file, then a rename). It holds: the name,
                the start and the end, the days that it looked back (days), each source with its leads, its cards,
                its error and the number of ads that it left out for their age (old), the sources that are off, the failed sources, the open roles, the new cards and their numbers (card_ids), the
                count of the roles to judge by hand (needs_check), the tokens,
                the error of the run if there is one, score_errors (the error of each failed call
                of the scorer: the mistakes log), expired (weekly: the roles that the sweep closed),
                test_again (each source that gave no ad in the last QUIET searches: setup tests it
                again), leakage (agents: what the leakage sample found that no other source found,
                scripts/job_leakage.py), rubric_warning and limit_warning (the tokens of the search are over the daily
                value of the profile: a warning only, the search is never stopped for it. The value
                is 0 by default: no warning. The first search of a new user gets no such warning.
                scripts/limits.py holds the limits).
  session.txt   the session of the agent program that started a daily or a weekly search (the
                variable CLAUDE_CODE_SESSION_ID), written by the search itself: the run list
                then adds the tokens and the interruptions of that session to the row of the
                search. A search that a plain shell started has no such file. The agents search
                writes none: the weekly search started it, and its session would count two times.
Each search ends with the rebuild of the run list (the file runs.md in the folder of the runs) from
the logs of all runs. After it, a daily and a weekly search make the backup of the day, when the user
named a backup folder (scripts/backup.py): one line says that it is made, or why it failed, and a failure
stops nothing. Then they say in one line when a new version of this folder is there (scripts/update.py
look: one answer a day).

Three parts of a search are loaded only when a search runs: the scorer (job_scorer: rules,
make_scorer, make_same_role, rubric_warning), the age warning of the title list
(job_aliases.age_warning) and the run list (run_metrics.render). Without the scorer and without
scoring rules no search starts, and it leaves no folder.
Test: python3 scripts/test_job_run.py
"""
import argparse
import contextlib
import datetime as dt
import errno
import fcntl
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import backup  # noqa: E402
import job_agent_sources  # noqa: E402
import job_alerts  # noqa: E402
import job_applied  # noqa: E402
import job_cards  # noqa: E402
import job_flags  # noqa: E402
import job_leakage  # noqa: E402
import job_levels  # noqa: E402
import job_pass  # noqa: E402
import job_same  # noqa: E402
import job_sources  # noqa: E402
import job_state  # noqa: E402
import limits  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402
import source_works  # noqa: E402
import sources  # noqa: E402
import update  # noqa: E402

DAILY_DAYS, WEEKLY_DAYS = 3, 8  # one day of overlap
QUIET = 3  # searches in a row with no ad, after which a source is tested again
TOKEN_KEYS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
WEEKLY_EVERY = 7  # days: "a search" is the weekly search when the last weekly search is this old or older
LOCK = "pass.lock"  # in the folder of the runs: the state file has one writer
SESSION = "CLAUDE_CODE_SESSION_ID"  # the agent program sets it in each session
AGENTS_LOCK = "agents.lock"  # in the folder of the runs: an agents search holds it from its start to its end
LOCKED = {errno.EAGAIN, errno.EACCES}  # the lock file is held by another process
NO_DIR_SYNC = {errno.EINVAL, errno.ENOTSUP, errno.EOPNOTSUPP}  # a file system that cannot sync a folder
UMASK = os.umask(0)  # read one time at the import, while no thread runs
os.umask(UMASK)


def _folders(runs, today, label):
    """(the newest folder of today for this search or None, the next free name): <date>-<search>, then -2, -3 ..."""
    base, newest, n = Path(runs) / f"{today:%Y-%m-%d}-{label}", None, 1
    path = base
    while path.exists():
        newest, n = path, n + 1
        path = base.with_name(f"{base.name}-{n}")
    return newest, path


def _log(folder):
    """The pass.json of the folder, or {} when there is none or it cannot be read."""
    try:
        log = json.loads((Path(folder) / "pass.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return log if isinstance(log, dict) else {}


def run_folder(runs, today, label):
    """A new folder <date>-<search>; a second run on the same day gets -2, -3 ..."""
    path = _folders(runs, today, label)[1]
    path.mkdir(parents=True)
    return path


def resumable(runs, today, label):
    """(folder, stamp) of the newest folder of today for this search when that run stopped before its end
    (its pass.json has no sources yet), else None. The new run uses both, so the sources that were read
    are not read again. No pass.json: stopped before the start, so a new folder."""
    newest = _folders(runs, today, label)[0]
    log = _log(newest) if newest else {}
    return (newest, log["started"]) if "sources" not in log and log.get("started") else None


def _lines(path):
    """The JSON lines of a file that are dicts. A line that a stopped run cut is left out."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return []
    rows = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def tokens(folder):
    return sum(row[k] for log in Path(folder).glob("*tokens.jsonl") for row in _lines(log)
               for k in TOKEN_KEYS if isinstance(row.get(k), int))


def agents_state(runs, today):
    """"running" when an agents search holds AGENTS_LOCK, "finished" when one of today came to its end, else None.
    The question never waits. An agents search that finds the lock held ends at once."""
    Path(runs).mkdir(parents=True, exist_ok=True)
    with open(Path(runs) / AGENTS_LOCK, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)  # free when the file closes
        except OSError as e:
            if e.errno not in LOCKED:
                raise
            return "running"
        done = any("sources" in _log(d) for d in Path(runs).glob(f"{today:%Y-%m-%d}-agents*") if d.is_dir())
    return "finished" if done else None


def budget_skipped(runs, current):
    """The sources that the newest earlier agents search stopped or never started for the agents value."""
    logs = [_log(d) for d in Path(runs).glob("*-agents*") if d.is_dir() and d != Path(current)]
    logs = [log for log in logs if isinstance(log.get("started"), str)]
    if not logs:
        return set()
    newest = max(logs, key=lambda log: log["started"])
    return {r["source"] for r in newest.get("sources") or [] if isinstance(r, dict) and isinstance(r.get("error"), str)
            and job_agent_sources.BUDGET_SKIP in r["error"]}


def agents_sources(today, folder):
    """The sources of the agents search in folder. Its agents share one meter: what is left of the agents value
    of the week. Their tokens go to the file limits.AGENT_LOG of the folder, which the limit counts."""
    folder = Path(folder)
    left = settings.get("profile.limits.agents_week_tokens") - limits.agents_tokens(today, folder.parent)
    meter = job_agent_sources.Meter(left)
    print(f"the agents search may use {max(0, left) / 1e6:.1f}M tokens", file=sys.stderr)

    def agent(text, port, timeout, source=None):
        return job_agent_sources.claude_agent(text, port, timeout, folder / limits.AGENT_LOG, source=source, meter=meter)
    return job_agent_sources.sources(today, WEEKLY_DAYS, agent, meter=meter, first=budget_skipped(folder.parent, folder),
                                     sample=job_leakage.sample(today))  # read last: the sources of the search come first


def search_days(label, folder=None):
    """The days that a search looks back. folder: the folder of the search. The first daily or weekly search of a user
    looks back over profile.search.first_days, and never over fewer days than the search has by itself."""
    days = DAILY_DAYS if label == "daily" else WEEKLY_DAYS
    return max(days, settings.get("profile.search.first_days")) if _is_first(label, folder) else days


def _is_first(label, folder):
    """True for the folder of the first daily or weekly search of a user."""
    return folder is not None and label != "agents" and first_search(Path(folder).parent, folder)


def pass_sources(label, today, folder=None):
    """The leads by hand, then each source of the user, then the alert emails when the alert reader is on.
    folder: the folder of the search, for the log of the model calls of the alert reader."""
    hand ={"name": job_pass.HAND, "enabled": True,
            "fetch": lambda: job_sources.inbox(settings.path("leads"))}
    alerts = job_alerts.source(search_days(label), folder)  # each email costs a model call: the first search reads no more of them
    return [hand] + job_sources.search_sources(today, search_days(label, folder), _is_first(label, folder)) + ([alerts] if alerts else [])


def prefetched(srcs):
    """Read each source that is on now, all at the same time. Returns sources that give those leads back, or
    raise that error, so the pass that reads them later does not wait while it holds the lock."""
    def grab(s):
        try:
            return list(s["fetch"]()), None
        except Exception as e:  # run_pass records it as a failed source
            return None, e

    def replay(leads, error):
        def fetch():
            if error is not None:
                raise error
            return leads
        return fetch
    on = [s for s in srcs if s.get("enabled", True)]
    with ThreadPoolExecutor(max(1, len(on))) as pool:
        got = list(pool.map(grab, on))
    done = {s["name"]: {**s, "fetch": replay(*g)} for s, g in zip(on, got)}
    return [done.get(s["name"], s) for s in srcs]  # a source that is off stays in the list, as off


@contextlib.contextmanager
def pass_lock(runs, name=LOCK, wait=True):
    """Wait until no other search writes the state file, then hold the lock to the end of the block.
    name=AGENTS_LOCK marks an agents search that runs. wait=False raises OSError (errno in LOCKED) when
    the lock is held."""
    Path(runs).mkdir(parents=True, exist_ok=True)
    with open(Path(runs) / name, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))  # free when the file closes or the process ends
        yield


def start_agents(folder, popen=subprocess.Popen, senior=False):
    """Start the agents search in its own session, so that it lives longer than the weekly search. Its output
    goes to the file agents.log of folder."""
    with open(Path(folder) / "agents.log", "w", encoding="utf-8") as log:
        popen([sys.executable, "-B", str(Path(__file__).resolve()), "agents", *(["--senior"] if senior else [])],
              cwd=settings.path("repo"), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
              start_new_session=True)


def agents_wanted(today):
    """True when one source of the user is on for an agent in a browser. A problem of the settings or of the
    status file gives False: the weekly search goes on with no agents search, and says why."""
    try:
        return any(s["enabled"] for s in job_agent_sources.sources(today))
    except (settings.SettingsError, sources.SourcesError) as error:
        print(f"the agents search was not started: {error}", file=sys.stderr)
        return False


def write_log(folder, summary, **opts):
    """Write pass.json whole: a new temporary file beside it, synced to the disk, then renamed over the old
    log, and the folder synced. So a stopped run and a power cut leave no half log. The temporary files
    of a stopped run are removed first: only this run writes its folder."""
    folder = Path(folder)
    for old in folder.glob(".pass.json.*"):
        if not old.is_dir():
            old.unlink(missing_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".pass.json.")
    try:
        try:
            f = os.fdopen(fd, "w", encoding="utf-8")
        except BaseException:
            with contextlib.suppress(OSError):
                os.close(fd)
            raise
        with f:
            os.fchmod(f.fileno(), 0o666 & ~UMASK)  # mkstemp alone makes a file that only the user reads
            f.write(json.dumps(summary, **opts) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, folder / "pass.json")
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    try:
        dirfd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dirfd)  # the rename itself is safe after a power cut
        finally:
            os.close(dirfd)
    except OSError as e:
        if e.errno not in NO_DIR_SYNC:  # the log is in place: only a real error of the disk is raised
            raise


@contextlib.contextmanager
def fetch_log(folder):
    """The log of the addresses of this run: the file fetch.jsonl in its folder, when the caller named no other file."""
    if os.environ.get(robots.LOG):
        yield
        return
    os.environ[robots.LOG] = str(Path(folder) / "fetch.jsonl")
    try:
        yield
    finally:
        del os.environ[robots.LOG]


def senior_only(srcs):
    """--senior: the leads of a source below the lowest level of the target titles are dropped before
    an ad is read or scored. The leads by hand are all kept."""
    floor = job_levels.floor()

    def only(fetch):
        return lambda: [ln for ln in fetch() if not isinstance(ln, dict) or job_flags.seniority(ln.get("title")) >= floor]
    return [s if s["name"] == job_pass.HAND else {**s, "fetch": only(s["fetch"])} for s in srcs]


def quiet_sources(con, names):
    """The sources of names that gave no ad in each of their last QUIET searches."""
    quiet = []
    for name in names:
        last = [n for (n,) in con.execute("select leads from source_runs where source=? order by rowid desc limit ?",
                                          (name, QUIET))]
        if len(last) == QUIET and not any(last):
            quiet.append(name)
    return quiet


def follow_sources(srcs, runs, today):
    """The state of each pack follows the scores of this search (source_works.follow_search, with its two lists of
    names). An ad that the search dropped does not count. srcs: the sources of the search; runs: their lines of the
    summary. A line of two sources with one name is left out: its count names no one source."""
    by_name, read = {s["name"]: s for s in srcs}, {}
    for r in runs:
        s = by_name.get(r["source"], {})
        if r["ok"] and r.get("fit") and len(s.get("addresses", ())) == 1:
            read.setdefault(s["pack"], {})[s["addresses"][0]] = (r["fit"], r["reached"])
    return source_works.follow_search(read, today) if read else ([], [])


def first_search(runs, folder):
    """No other search came to its end yet: this one is the first search of a new user."""
    return not any("sources" in _log(f) for f in Path(runs).iterdir() if f != Path(folder))


def record_session(folder, label):
    """Add the session of the agent program that started a daily or a weekly search to the run folder,
    for the run list. With no session (a plain shell) and for the agents search, nothing is written."""
    sid = os.environ.get(SESSION)
    if not sid or label == "agents":
        return
    try:
        import run_metrics  # here: the run list comes with the stage of the metrics
        run_metrics.record(folder, sid)
    except (Exception, SystemExit) as e:  # the search goes on with no session in its row
        print(f"the session was not added to the run: {type(e).__name__}", file=sys.stderr)


def run(label, now, folder, db, srcs, scorer, applied, board, warning=None, stamp=None, first=False, make_cards=True, **opts):
    """One search: the pass, the cards, then pass.json in the folder. opts go to run_pass (the sweep, and
    stand-ins in tests). warning (old scoring rules) is printed and kept in pass.json; the pass still scores.
    stamp is the start of a stopped run (resumable): run_pass then skips the sources that it read.
    first: the first search of a new user, which gets no warning for the daily value of the tokens.
    make_cards=False makes no new job card (--no-cards): the open roles wait for the next search or for new_cards.
    pass.json is written at the start, so a stopped run leaves its stamp, and again at the end, also when
    the run stops with an error, so the tokens that were used are in the log."""
    (folder / "mode.txt").write_text(f"{label}\n", encoding="utf-8")
    started = stamp or now.isoformat(timespec="seconds")  # run_pass stamps source_runs with the same value
    summary = {"pass": label, "started": started, "days": search_days(label, folder)}
    write_log(folder, summary)
    if warning:
        print(warning, file=sys.stderr)
        summary["rubric_warning"] = warning
    tasks = None
    if opts.get("sweep"):  # the sweep skips the done cards; with no card list it checks each row
        try:
            tasks = board("list")
            opts["cards"] = {str(t["id"]): t.get("status") for t in tasks} if isinstance(tasks, list) else None
        except Exception as e:
            print(f"the board gave no card list, the sweep checks each row: {type(e).__name__}", file=sys.stderr)
    try:
        ranked = job_pass.run_pass(db, srcs, scorer, applied, now, stamp=stamp, **opts)
        made = job_cards.create_cards(db, ranked, now, board) if make_cards else []
        job_cards.sync_cards(db, board, opts.get("aliases"), job_pass.rank_key)
        ids = [card for card, _ in made]
        con = job_state.connect(db)
        try:
            runs = [dict(r) for r in con.execute("select source, ok, leads, error from source_runs where run_at=?", (started,))]
            closed = con.execute("select count(*) from swept where run_at=?", (started,)).fetchone()[0]
            # an ad that the search scored fits a title and a place of the user: each other one was dropped before the score
            fits = dict(con.execute("select f.source, count(*) from found f join jobs j on j.key = f.key where f.run_at=?"
                                    " and j.status in ('open', 'below_threshold', 'applied') group by f.source", (started,)))
            # the sources with an ad that reached the limit of a job card, in this search or an earlier one
            reached = {name for (name,) in con.execute("select distinct f.source from found f join jobs j on j.key = f.key where"
                                                       " j.status in ('open', 'applied') or j.status = 'expired' and j.fit >= ?",
                                                       (job_pass.THRESHOLD,))}
            of_source = {}  # a card counts for each source that found one of its rows in this pass
            for name, card in con.execute(f"select distinct f.source, j.card_id from found f join jobs j on j.key = f.key where"
                                          f" f.run_at=? and j.card_id in ({','.join('?' * len(ids))})", [started, *ids]):
                of_source.setdefault(name, []).append(card)
            again = quiet_sources(con, [s["name"] for s in srcs if s["name"] != job_pass.HAND and s.get("enabled", True)])
            try:  # the report of the leakage sample: a fault of it never stops the log of the search
                leakage = job_leakage.report(con, started) if label == "agents" else None
            except Exception as e:
                leakage = {"error": repr(e)}
        finally:
            con.close()
        olds = {s["name"]: s["old"]() for s in srcs if callable(s.get("old"))}  # the ads that a source left out for their age
        mores = {s["name"]: s["more"]() for s in srcs if callable(s.get("more"))}  # the sites that were read up to a limit
        again = [name for name in again if not olds.get(name)]  # a source with older ads works: no new test
        cuts = {s["name"]: s["cut_reason"] for s in srcs if callable(s.get("cut_reason"))}  # an agent that stopped early
        for r in runs:
            r["card_ids"] = sorted(of_source.get(r["source"], []), key=ids.index)
            r["cards"], r["fit"], r["old"] = len(r["card_ids"]), fits.get(r["source"], 0), olds.get(r["source"], 0)
            r["reached"] = r["source"] in reached
            if mores.get(r["source"]):
                r["more"] = mores[r["source"]]
            cut = cuts[r["source"]]() if r["ok"] and r["source"] in cuts else None
            if cut:  # its leads count; the error makes it partial in the run list and, for the budget, first next time
                r["error"] = "; ".join(e for e in (r["error"], cut) if e)
        summary.update(sources=runs, off=[s["name"] for s in srcs if not s.get("enabled", True)],
                       failed=[r["source"] for r in runs if not r["ok"]], open_roles=len(ranked),
                       new_cards=len(made), card_ids=ids, needs_check=len(job_cards.needs_check(db)), test_again=again)
        if opts.get("sweep"):  # the roles that the expiry sweep closed
            summary["expired"] = closed
        if again:
            print(f"no ad in the last {QUIET} searches, test again with setup: {', '.join(again)}", file=sys.stderr)
        if leakage:
            summary["leakage"] = leakage
            for group in leakage.get("groups", {}).values():
                if group.get("fix"):
                    print(f"the leakage sample: {group['fix']}", file=sys.stderr)
        return summary
    except Exception as e:
        summary["error"] = repr(e)
        raise
    finally:
        summary.update(finished=dt.datetime.now().isoformat(timespec="seconds"), tokens=tokens(folder),
                       score_errors=[r["error"] for r in _lines(folder / "tokens.jsonl") if r.get("error")])
        try:
            over = limits.daily_warning(summary["tokens"], first)
        except settings.SettingsError:  # the log of the run is written in each case
            over = ""
        if over:
            print(over, file=sys.stderr)
            summary["limit_warning"] = over
        write_log(folder, summary, indent=1, ensure_ascii=False)


HAND_NAME = "jobs that you added by hand"  # the name of the source of the leads by hand (job_pass.HAND) in the report


def report(summary, folder=None):
    """The lines of the report of a search for a person: no JSON. The whole log stays in pass.json of the folder.
    A source that gave no ad and has no error is in one line of names. The source of the jobs by hand is named as
    what it is, and it is left out when the user added none."""
    read = [r for r in summary.get("sources", []) if isinstance(r, dict)]
    lines = [f"Search: {summary.get('pass')}, started {summary.get('started')}"]
    if summary.get("error"):
        lines.append(f"The search stopped with an error: {summary['error']}")
    given = [r for r in read if r["source"] != job_pass.HAND]
    lines.append(f"Sources read: {sum(bool(r['ok']) for r in given)} of {len(given)}. Ads taken in: {sum(r['leads'] or 0 for r in read)}.")
    left, days = sum(r.get("old") or 0 for r in read), summary.get("days")
    if left:
        lines.append(f"Ads left out because they are older than {days} days: {left}")
    for r in read:
        name = HAND_NAME if r["source"] == job_pass.HAND else r["source"]
        old = f"{r['old']} ad{' is' if r['old'] == 1 else 's are'} older than {days} days" if r.get("old") else ""
        if not r["ok"]:
            lines.append(f"  not read: {name}: {r['error'] or 'no cause was given'}")
        elif r["leads"]:
            fit = f", {r['fit']} for your titles and places" if "fit" in r else ""
            fit += ", none reached the limit of a job card" if r.get("fit") and r.get("reached") is False else ""
            cards = f", job cards {', '.join(map(str, r['card_ids']))}" if r.get("card_ids") else ""
            lines.append(f"  {name}: {r['leads']} ad{'' if r['leads'] == 1 else 's'}{fit}{cards}"
                         + (f" ({r['error']})" if r["error"] else "") + (f". {old}" if old else ""))
        elif old:
            lines.append(f"  {name}: no newer ad. {old}")
        if r["ok"] and r.get("more"):
            lines.append(f"    it was read up to a limit; {r['more']['text']}")
    quiet = [r["source"] for r in given if r["ok"] and not r["leads"] and not r.get("old")]
    if quiet:
        lines.append(f"Sources that gave no ad: {', '.join(quiet)}")
    if summary.get("off"):
        lines.append(f"Sources that are off: {', '.join(summary['off'])}")
    if "open_roles" in summary:
        ids = ", ".join(str(card) for card in summary.get("card_ids", []))
        lines.append(f"Open jobs: {summary['open_roles']}. New job cards: {summary.get('new_cards', 0)}"
                     + (f" (card numbers: {ids})" if ids else "") + f". {job_cards.to_judge(summary.get('needs_check', 0))}")
    if "expired" in summary:
        lines.append(f"Jobs that were closed as expired: {summary['expired']}")
    if summary.get("test_again"):
        lines.append(f"Sources with no ad in the last {QUIET} searches: {', '.join(summary['test_again'])}")
    if summary.get("score_errors"):
        lines.append(f"Calls of the scorer that failed: {len(summary['score_errors'])}")
    lines += [f"Warning: {summary[name]}" for name in ("rubric_warning", "limit_warning") if summary.get(name)]
    if isinstance(summary.get("tokens"), int):
        lines.append(f"Tokens of this search: {summary['tokens']:,} (its own model calls only, such as the scores)")
    if folder is not None:
        lines.append(f"The whole log of this search: {os.path.relpath(Path(folder) / 'pass.json', settings.path('my'))}")
    return lines


def last_weekly(runs):
    """The day of the newest weekly search that has a folder, or None. A weekly search that was stopped counts too."""
    days = []
    for path in Path(runs).glob("*-weekly*"):
        try:
            days.append(dt.date.fromisoformat(path.name.split("-weekly")[0]))
        except ValueError:
            continue
    return max(days, default=None)


def due(runs, today):
    """(the search that "a search" means today, the line that says why): the weekly search when the last
    weekly search is WEEKLY_EVERY days old or older, or when none ran yet; else the daily search."""
    last = last_weekly(runs)
    if last is None:
        return "weekly", "weekly: no weekly search ran yet"
    age = (today - last).days
    label = "weekly" if age >= WEEKLY_EVERY else "daily"
    return label, f"{label}: the last weekly search was on {last.isoformat()} ({age} days ago)"


def new_cards(now):
    """Make and order the job cards of the open roles that have none, and give their count. No source is read. A
    role that has no score yet stays as it is and waits for the next search: no model is called."""
    runs, db = Path(settings.path("runs")), Path(settings.path("database"))
    if not db.exists():
        return 0
    with pass_lock(runs):
        made = job_cards.create_cards(db, job_pass.run_pass(db, [], None, job_applied.fetch(), now), now, job_cards.board_cli)
        job_cards.sync_cards(db, job_cards.board_cli, rank_key=job_pass.rank_key)
    return len(made)


def parse(argv=None):
    p = argparse.ArgumentParser(description="Run the daily or the weekly job search, or the agents search.")
    p.add_argument("label", choices=("daily", "weekly", "agents", "due", "cards"),
                   help="the search to run (weekly starts agents); due only says which search is due, and runs none; "
                        "cards makes the job cards of the open roles that have none")
    p.add_argument("--no-cards", action="store_true", help="make no new job card (the first search of setup)")
    p.add_argument("--senior", action="store_true",
                   help="only titles from the lowest level of the target titles up (each lead by hand is kept)")
    return p.parse_args(argv)


def main(argv=None):
    args, now = parse(argv), dt.datetime.now()
    if args.label == "due":  # a question only: no search starts, and nothing is written
        print(due(settings.path("runs"), now.date())[1])
        return
    if args.label == "cards":
        print(f"new job cards: {new_cards(now)}")
        db = settings.path("database")
        judge = len(job_cards.needs_check(db)) if os.path.exists(db) else 0
        if judge:
            print(job_cards.to_judge(judge))
        return
    import job_aliases  # here: only a search needs the title warning and the scorer
    import job_scorer
    job_scorer.rules()  # before the folder of the run, like the applied roles: a search that cannot start leaves nothing
    stale = job_aliases.age_warning(now)
    if stale:
        print(stale, file=sys.stderr)
    applied = job_applied.fetch()
    runs, db = Path(settings.path("runs")), Path(settings.path("database"))
    db.parent.mkdir(parents=True, exist_ok=True)
    agents = args.label == "agents"
    with contextlib.ExitStack() as held:
        if agents:  # hours of work in a browser before the lock of the state file, so that no other search waits
            reason = limits.agents_stop(now.date())
            if reason:  # before the folder: a search that cannot start leaves nothing
                print(reason, file=sys.stderr)
                raise SystemExit(limits.STOP)
            try:  # a weekly search reads this lock (agents_state)
                held.enter_context(pass_lock(runs, AGENTS_LOCK, wait=False))
            except OSError as e:
                if e.errno not in LOCKED:
                    raise
                raise SystemExit("an agents search runs now: this one stops") from None
            folder, stamp, resumed = run_folder(runs, now.date(), args.label), None, None
        else:  # a stopped search continues in its own folder; decided under the lock
            held.enter_context(pass_lock(runs))
            resumed = resumable(runs, now.date(), args.label)
            folder, stamp = resumed if resumed else (run_folder(runs, now.date(), args.label), None)
            if args.label == "weekly" and agents_wanted(now.date()):  # never two agents searches at the same time
                state = agents_state(runs, now.date())
                if state is None or (state == "finished" and not resumed):
                    try:
                        start_agents(folder, senior=args.senior)
                    except OSError as e:  # the weekly search goes on with no agents search
                        print(f"the agents search was not started: {type(e).__name__}", file=sys.stderr)
        record_session(folder, args.label)
        srcs = agents_sources(now.date(), folder) if agents else pass_sources(args.label, now.date(), folder)
        if args.senior:
            srcs = senior_only(srcs)
        if agents:
            srcs = prefetched(srcs)
            held.enter_context(pass_lock(runs))
            applied, now = job_applied.fetch(), dt.datetime.now()  # hours later: the roles applied to in that time count
        log = folder / "tokens.jsonl"
        try:
            check = job_sources.page_check(sources.load_all())  # the page reader, and the readers of the optional part
            with fetch_log(folder):
                summary = run(args.label, now, folder, db, srcs, job_scorer.make_scorer(log), applied, job_cards.board_cli,
                              stamp=stamp, make_cards=not args.no_cards, warning=job_scorer.rubric_warning(),
                              first=agents or first_search(runs, folder),  # the daily value is for a search by scripts
                              fetch=check, sweep=check if args.label == "weekly" else None,
                              same_role=job_scorer.make_same_role(log), apps=job_same.application_jds())
            print("\n".join(report(summary, folder)))
            try:
                works, low = ([], []) if agents else follow_sources(srcs, summary["sources"], now.date())
            except (settings.SettingsError, sources.SourcesError) as e:  # the search is done: its result stays
                works = low = []
                print(f"the state of the sources was not updated: {type(e).__name__}", file=sys.stderr)
            if works:
                print("this search found ads that reached the limit of a job card on sources that did not pass their setup "
                      f"test. They count as working now: {', '.join(works)}", file=sys.stderr)
            if low:
                print("no scored ad of these sources reached the limit of a job card. They stay on, and they do not count for "
                      f"the state \"ready\" of your region: {', '.join(low)}", file=sys.stderr)
        finally:  # under the lock, so two searches never rebuild the run list at the same time
            try:
                import run_metrics  # here: the run list comes with the stage of the metrics
                print(run_metrics.render(runs))
            except Exception as e:  # never hide the result or the error of the search
                print(f"the run list was not rebuilt: {type(e).__name__}", file=sys.stderr)
    if not agents:  # after the locks, so no other search waits. The weekly search starts the agents search: one line is enough
        saved = backup.daily()
        if saved:
            print(saved)
        update.say_look()


if __name__ == "__main__":
    main()
