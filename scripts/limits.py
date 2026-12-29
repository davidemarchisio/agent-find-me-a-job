#!/usr/bin/env python3
"""The limits of the profile. One of them stops work by default, one stops work only when the user sets it, and
the others only warn.

  python3 scripts/limits.py status        the values, what this week used, and what each limit does
  python3 scripts/limits.py application   exit 0: one more application may start. Exit 3: the limit that the user set is reached
  python3 scripts/limits.py agents        exit 0: the agents search may go on. Exit 3: save and stop
Exit 1: the settings or the tracker cannot be read, so there is no count: no new work. Exit 2: the call is wrong.

This one stops work:
  profile.limits.agents_week_tokens   the tokens of the agents in one week: the lines of the files
                                      agent_tokens.jsonl in the run folders of the week, and the tokens that
                                      the agents of setup reported in the week (the region step and the
                                      sources step). The agents search asks before each part of its work.
                                      The value 0 permits nothing.
This one has no value by default, and then the applications of one week have no limit:
  profile.limits.applications_week    the applications of one week. Only the user sets it
                                      (python3 scripts/settings.py set profile.limits.applications_week NUMBER),
                                      and `clear` in place of `set` removes it. With a value, the count is the
                                      number of rows of the tracker with a date in the week, in each stage: a
                                      row that is prepared and not sent counts, because its documents are
                                      made. The application command asks before it starts work on one
                                      application. The value 0 permits nothing.
These only warn, and the work goes on:
  profile.limits.daily_search_tokens  the tokens of one search by scripts (scripts/job_run.py prints the
                                      warning and keeps it in pass.json). The first search of a new user is
                                      not held to this value: it is larger than a later one.
  profile.limits.week_tokens          the aim for the tokens of all searches of one week, and
  profile.limits.week_max_tokens      the most tokens of one week (the table of the weeks in runs.md,
                                      scripts/run_metrics.py). A warning comes from 80% of each value.
Each of these three is 0 by default, and 0 gives no warning: the number of tokens that a user plans
for one search and for one week is a value of that user, so the user sets it in the profile.

The week starts on the day that the first pack of the user names (region.<pack>.week_start, a day name
in English and in small letters). A pack that names no day starts the week on Monday.
Test: python3 scripts/test_limits.py
"""
import datetime as dt
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import settings  # noqa: E402
import tracker  # noqa: E402

STOP = 3  # the exit code of "save and stop", as in scripts/setup_sources.py
AGENT_LOG = "agent_tokens.jsonl"  # in the folder of one search: one line for each model call of an agent
TOKEN_KEYS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
CHANGE = "To change it: python3 scripts/settings.py set profile.limits.{} NUMBER"


def week(day=None):
    """(the first day, the day after the last day) of the week of day, by the first weekday of the pack."""
    day = day or dt.date.today()
    try:  # before the region step there is no pack: the week starts on Monday
        name = settings.get(f"region.{settings.get('profile.regions')[0]}.week_start")
    except settings.SettingsError as error:
        if not str(error).startswith("missing:"):
            raise
        name = settings.WEEKDAYS[0]
    first = day - dt.timedelta(days=(day.weekday() - settings.WEEKDAYS.index(name)) % 7)
    return first, first + dt.timedelta(days=7)


def applications(day=None):
    """The number of rows of the tracker with a date in the week of day. It raises when the tracker cannot be read."""
    first, end = week(day)
    dates = (tracker.applied_on(row["date"]) for row in tracker.rows())
    return sum(1 for date in dates if date and first <= date < end)


def applications_limit():
    """The limit of applications of one week that the user set, or None: no value, so no limit."""
    try:
        return settings.get("profile.limits.applications_week")
    except settings.SettingsError as error:
        if not str(error).startswith("missing:"):
            raise
        return None


def application_stop(day=None):
    """Why no new application may start, or an empty text. With no limit of the user it is always empty."""
    limit = applications_limit()
    if limit is None:
        return ""
    used, (first, end) = applications(day), week(day)
    if used < limit:
        return ""
    return (f"The limit of applications is reached: {used} of {limit} in the week from {first}. This limit stops work: "
            f"no new application starts before {end}. " + CHANGE.format("applications_week"))


def setup_tokens(day=None):
    """The tokens that the agents of setup reported in the week of day: the run of the region step and the run
    of the sources step of each pack of the user (the commands `tokens` of scripts/setup_region.py and
    scripts/setup_sources.py), when the run started in the week."""
    first, end = week(day)
    total = 0
    try:
        packs = settings.get("profile.regions")
    except settings.SettingsError as error:
        if not str(error).startswith("missing:"):
            raise
        return 0  # before the region step no agent of setup ran
    for pack in packs:
        for step in ("region", "sources"):
            try:
                run = settings.get(f"{step}.{pack}.run")
                started = dt.date.fromisoformat(run["started"])
                total += int(run["tokens"]) if first <= started < end else 0
            except (settings.SettingsError, KeyError, TypeError, ValueError):  # no run, or a run with no count
                continue
    return total


def agents_tokens(day=None, runs=None):
    """The tokens of the agents in the week of day: each line of AGENT_LOG in a run folder of the week, and the
    tokens that the agents of setup reported (setup_tokens)."""
    first, end = week(day)
    total = setup_tokens(day)
    runs = Path(runs or settings.path("runs"))
    for folder in runs.iterdir() if runs.is_dir() else []:
        try:
            date = dt.datetime.strptime(folder.name[:10], "%Y-%m-%d").date()
            lines = (folder / AGENT_LOG).read_text(encoding="utf-8").splitlines() if first <= date < end else []
        except (OSError, ValueError):
            continue
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:  # a line that a stopped run cut
                continue
            if isinstance(row, dict):
                total += sum(row[k] for k in TOKEN_KEYS if type(row.get(k)) is int)
    return total


def agents_stop(day=None, runs=None):
    """Why the agents search must save and stop, or an empty text."""
    limit, used, end = settings.get("profile.limits.agents_week_tokens"), agents_tokens(day, runs), week(day)[1]
    if used < limit:
        return ""
    return (f"The token limit of the agents search is reached: {used / 1e6:.1f}M of {limit / 1e6:.1f}M in this week. This "
            f"limit stops work: save and stop. The agents search goes on from {end}. " + CHANGE.format("agents_week_tokens"))


def daily_warning(tokens, first=False):
    """The warning for the tokens of one search by scripts, or an empty text. first: the first search of a new user."""
    limit = settings.get("profile.limits.daily_search_tokens")
    if first or not limit or tokens <= limit:  # 0, the default: no warning for one search
        return ""
    return (f"WARNING: this search used {tokens / 1e6:.1f}M tokens. The daily value is {limit / 1e6:.1f}M. "
            "This value only warns: the search was not stopped.")


def status(day=None):
    first = week(day)[0]
    get = lambda name: settings.get(f"profile.limits.{name}")  # noqa: E731
    used, setup, most = agents_tokens(day), setup_tokens(day), applications_limit()
    warns = lambda name: f"{get(name) / 1e6:.1f}M tokens. This value only warns." if get(name) else "no value: no warning."  # noqa: E731
    return "\n".join([
        f"The week started on {first}.",
        f"applications: {applications(day)} in this week. " + ("No limit is set: no application is stopped." if most is None
                                                            else f"The limit that you set is {most}. This limit stops work."),
        f"agents search: {used / 1e6:.1f}M of {get('agents_week_tokens') / 1e6:.1f}M tokens in this week"
        + (f" ({used} tokens, {setup} of them reported by setup)" if setup else "") + ". This limit stops work.",
        f"one search by scripts: {warns('daily_search_tokens')}",
        f"all searches of one week, the aim: {warns('week_tokens')}",
        f"all searches of one week, the most: {warns('week_max_tokens')}",
    ])


def main(args, day=None):
    try:
        if args == ["status"]:
            print(status(day))
            return 0
        if args in (["application"], ["agents"]):
            reason = application_stop(day) if args == ["application"] else agents_stop(day)
            print(reason or "ok")
            return STOP if reason else 0
    except (settings.SettingsError, tracker.TrackerError) as error:  # no count: no new work
        print(f"limits: {error}", file=sys.stderr)
        return 1
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
