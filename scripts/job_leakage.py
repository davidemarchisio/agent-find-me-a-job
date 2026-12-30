#!/usr/bin/env python3
"""The leakage sample: a few sources are read in full each week, to find the jobs that the search missed.

The sample is on, with 3 sources a week. The user changes the number, and 0 turns the sample off:
    python3 scripts/settings.py set profile.search.leakage_sample 0

What it costs: the sample adds that number of sources to each agents search (scripts/job_run.py agents).
Each of them is one more agent in a browser, and it reads the whole job list of its source. The start
value of the limit of the agents search (profile.limits.agents_week_tokens) is for the agents and the
sample together. The log of the agents search (pass.json) holds the report of the sample: "leakage".

Command: job_leakage.py                the sample of this week, one JSON line for each source. It starts no agent.
Python:  sample(today)                 the entries for the agents search: (source name, site name, address,
                                       prompt function, pack). Empty when the sample is off.
         candidates(packs)             each source that the sample may read
         pick(cands, today, k)         the k sources of the week of today
         report(con, stamp)            what the sample of one search found that no other source found

The rules:
- An agent in a browser reads the sample. So a source is in the sample only when its status for the reader
  type browser is on (sources.on): allowed, on by default, or switched on by the user. These are the
  sources that the agents search may read. A source with no status for this reader type is not in it, and
  a source that the user switched off is not in it.
- The host rules come from the one list of hosts that are not read (sources.may_open). One site is never
  in the sample, also when its reader is on: the site of sources.NEVER_SAMPLED. This file holds no host.
- The group of a source is the reader type that the search reads it with. The sample of one week takes
  one source of each group in turn, so each group is tested, and the weeks go through all sources.
- A sampled source is the source "leak:<group>:<name>" of the search. A job is missed when a sampled
  source found it and no other source found it, in this search or before.
- A status file with a problem gives no sample: it opens no host.
Test: python3 scripts/test_job_leakage.py
"""
import datetime as dt
import json
import sys

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import job_pass  # noqa: E402
import job_same  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402

SETTING = "profile.search.leakage_sample"  # the number of sources of one sample; 0: off
READER = "browser"  # the reader type of the sample in the status of the sources
PREFIX = "leak:"
OFF = (f"The leakage sample is off: you set it to 0. To turn it on: python3 scripts/settings.py set {SETTING} 3\n"
       "It adds that number of sources to each agents search, one agent in a browser for each. The start value of "
       "profile.limits.agents_week_tokens is for the agents and the sample together.")
FIX = {"api": "the script reader of {names} misses jobs: test the source again with setup",
       "pages": "the script reader of {names} misses jobs: test the source again with setup",
       "browser": "the searches of the agent on {names} miss jobs: check the titles of the profile (profile.targets.titles)",
       "other": "the search does not read {names}, and it has jobs for you: ask setup for a reader of it"}


def candidates(packs):
    """(group, name, address, pack) of each source that the sample may read, each name and each address one
    time. packs: (pack, the sources of the pack)."""
    out, names, urls = [], set(), set()
    for pack, items in packs:
        for source in items:
            url, name = source["address"], source.get("name") or source["address"]
            if (sources.on(source["status"].get(READER)) and sources.may_open(items, url, READER)
                    and not sources.never_sampled(url) and name.casefold() not in names and url not in urls):
                names.add(name.casefold())
                urls.add(url)
                out.append((source["reader"], name, url, pack))
    return out


def pick(cands, today, k):
    """The k sources of the week of today. The order takes one source of each group in turn, and each week
    starts where the week before ended, so the weeks go through all sources."""
    groups = {}
    for c in sorted(cands, key=lambda c: (c[0], c[1].casefold())):
        groups.setdefault(c[0], []).append(c)
    order, lists = [], list(groups.values())
    while any(lists):
        order += [g.pop(0) for g in lists if g]
    if not order:
        return []
    start = (today.toordinal() - 1) // 7 * k  # the weeks start on Monday
    return [order[(start + i) % len(order)] for i in range(min(k, len(order)))]


def prompt(name, url, days, today, port, titles=(), places=()):
    """The prompt of the agents search for this source, then the task of the full search."""
    import job_agent_sources  # here: only an agents search needs the prompt
    since = (today - dt.timedelta(days=days)).isoformat()
    return (job_agent_sources.prompt(name, url, days, today, port, titles, places)
            + "\nThis is a full search. After the searches, read the whole job list of the site with no search word: "
              f"open each page of the list, here with no limit of pages. Print each job posted on or after {since} in the same form, page by page, whatever its title, "
              'before the line {"done": true}.')


def sample(today):
    """The entries of the sample for the agents search (job_agent_sources.sources, sample=). Empty when the
    sample is off, and when a settings file or a status file has a problem."""
    try:
        k = settings.get(SETTING)
        if not k:
            return []
        cands = candidates([(pack, sources.load(pack)) for pack in settings.get("profile.regions")])
    except (settings.SettingsError, sources.SourcesError):
        return []
    return [(f"{PREFIX}{group}:{name}", name, url, prompt, pack) for group, name, url, pack in pick(cands, today, k)]


def report(con, stamp):
    """What the sample of the search stamp found, for each group: {"groups": {group: {"sampled": the site
    names, "found": the jobs that the sample found, "missed": the ones that no other source found,
    "important": the missed ones that are open with a fit for a job card, "roles": these roles, "fix": what
    to do, when a role is important}}}. None when no sampled source was read in this search."""
    like = PREFIX + "%"
    runs = [r[0] for r in con.execute("select distinct source from source_runs where run_at=? and ok and source like ?",
                                      (stamp, like))]
    if not runs:
        return None
    job = job_same.jobs(con)
    outside = con.execute("select key from found where source not like ? union select key from jobs where source not like ?",
                          (like, like))
    seen = {job[k] for (k,) in outside if k in job}
    rows = {r["key"]: r for r in con.execute("select key, company, title, status, fit, card_id from jobs")}
    groups, found = {}, {}
    for source in runs:
        group, name = source[len(PREFIX):].split(":", 1)
        g = groups.setdefault(group, {"sampled": [], "found": 0, "missed": 0, "important": 0, "roles": []})
        if name not in g["sampled"]:
            g["sampled"].append(name)
        for (k,) in con.execute("select key from found where run_at=? and source=?", (stamp, source)):
            if k in job and k in rows:
                found.setdefault(group, {}).setdefault(job[k], (name, set()))[1].add(k)
    for group, jobs in found.items():
        g = groups[group]
        g["found"] = len(jobs)
        for jid, (name, keys) in jobs.items():
            if jid in seen:
                continue
            g["missed"] += 1
            live = [rows[k] for k in keys if rows[k]["status"] == "open" and (rows[k]["fit"] or 0) >= job_pass.THRESHOLD]
            if live:
                best = max(live, key=lambda r: (bool(r["card_id"]), r["fit"]))
                g["important"] += 1
                g["roles"].append({"source": name, "company": best["company"], "title": best["title"],
                                   "fit": best["fit"], "card_id": best["card_id"]})
    for group, g in groups.items():
        if g["important"]:
            g["fix"] = FIX.get(group, FIX["other"]).format(names=", ".join(g["sampled"]))
    return {"groups": groups}


def main(today=None):
    found = sample(today or dt.date.today())
    try:
        on = settings.get(SETTING)
    except settings.SettingsError as error:
        print(f"job_leakage: {error}", file=sys.stderr)
        return 1
    if not on:
        print(OFF)
    elif not found:
        print("The leakage sample is on and has no source: no source is on for an agent in a browser, "
              "or a status file has a problem (python3 scripts/sources.py check PACK).", file=sys.stderr)
        return 1
    for source, _, url, _, pack in found:
        print(json.dumps({"source": source, "url": url, "pack": pack}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
