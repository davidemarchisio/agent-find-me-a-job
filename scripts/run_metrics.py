#!/usr/bin/env python3
"""The run list: one row of cost and quality numbers for each search, in the file runs.md of the folder of the runs.

  python3 scripts/run_metrics.py record <run folder>   add this session to the run, then rebuild the list. A daily
                                                       and a weekly search do this by themselves
                                                       (scripts/job_run.py): the command is for another session
                                                       that worked on the same search
  python3 scripts/run_metrics.py render                rebuild the list only
  python3 scripts/run_metrics.py fault RUN "WHAT" [CARDS [agent|user]]
                                                       add one mistake to the file of mistakes of one search, then
                                                       rebuild the list. RUN: the name of the folder of the search.
                                                       CARDS: card numbers with commas, or "" for none. The last
                                                       word says who found it (agent when it is missing)
Python: render(runs) rebuilds the file and returns the lines to show (scripts/job_run.py calls it).

A run is a folder with a pass.json (scripts/job_run.py writes it). Its row holds the tokens of its
model calls (the field tokens of pass.json) and their cost (the files *tokens.jsonl of the folder). record(run, sid) adds the session of Claude Code that
ran the search (the variable CLAUDE_CODE_SESSION_ID) to the file session.txt of the folder: the
row then adds the tokens and the cost of that session, the messages that the user typed, the tool
calls that the user refused and the interruptions. An interruption is one time that the run
stopped to ask while the search ran: a refused tool call, a question tool, or the answer of the
user to a turn that ended with "?". Data that is missing shows "?", never 0.

The file of mistakes. A mistake of a search that is found after it (a wrong score, a wrong employer on
a card, a job that was taken in two times) is one JSON line of the file faults.jsonl in the folder of
that search: {"date": "YYYY-MM-DD", "what": "what was wrong", "cards": [card numbers], "found_by":
"the agent" or "the user"}. The command fault writes the line: the search skill runs it. The notes of the row then say
"mistakes N": the cards that the file names, each one time, plus one for each line with no card.
render reads the file again, because the search wrote the list before the mistake was found.

The cost is tokens x list price. The price table PRICES is one constant with the date of its read.
A model that the table does not hold shows "?" as the cost and is named in the notes. A line of a
token log with its own cost (cost_usd) keeps it.

runs.md ends with two more tables. The tokens of each week against the two week values of the
profile: the aim (profile.limits.week_tokens) and the most (profile.limits.week_max_tokens). A
warning comes from 80% of each value. A session in two runs of one week counts one time there. A
week is named by its first day, which the pack of the user names (scripts/limits.py). These values
only warn: no search is stopped for them. A value of 0, the default, gives no warning: the user
sets the two values.
Then one row for each source of each search: its leads, its cards, its tokens and its flags:
failed, no leads (a source that is not one employer found nothing: a gap that nobody sees),
tokens and no cards (waste), off. render returns the flagged sources of the newest search.
Test: python3 scripts/test_run_metrics.py
"""
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import job_pass  # noqa: E402
import limits  # noqa: E402
import settings  # noqa: E402

# USD for each million tokens: input, output, cache read. A cache write costs 1.25 x input (5 minutes) or
# 2 x input (1 hour). Read on PRICES_DATE on the pricing page of the Claude documentation.
# shortcut: the haiku model costs 5 times more for a prompt over 100,000 tokens; the table holds the price of the
# shorter prompt, and one call of the scorer (10 ads of 20,000 characters at most) stays under that size.
PRICES_DATE = "2026-12-25"
PRICES = {"claude-fable-5-2": (8, 40, 0.2), "claude-opus-5-6": (4, 20, 0.2), "claude-opus-5-5": (4, 20, 0.2),
          "claude-sonnet-5-6": (2, 10, 0.1), "claude-sonnet-5-5": (2, 10, 0.1), "claude-haiku-5-5": (0.1, 0.5, 0.01)}
SHORT = {"fable": "claude-fable-5-2", "opus": "claude-opus-5-6", "sonnet": "claude-sonnet-5-6", "haiku": "claude-haiku-5-5"}
TOKENS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
DENIED = "doesn't want to proceed"  # the text of Claude Code when the user refuses a tool call
COMPANY = ("ats:", "site:")  # one employer each: no open job there is normal
WARN = 0.8  # the part of a week value from which the week gets a warning
HEADER = ["Run", "Search", "Hours", "Tokens M", "Cost USD", "Sources s/p/f", "Leads", "Cards", "Typed", "Denied",
          "Longest idle h", "Interruptions", "Notes"]
# The line above each printed table: what its numbers count.
COUNTED = ("The last searches. Tokens M: the millions of tokens of the model calls of a search and of the whole session that ran "
           "it, with the text that the session read again from its cache. So a session that also did other work, such as setup, "
           "gives a high number. Cost USD: these tokens at list prices. It is no bill: a Claude plan does not charge it.")
WEEKS = ("The searches of each week, counted in the same way, against the two values of your profile that only warn. The limit that "
         "stops work counts less, only the agents of setup and of the search in a browser: python3 scripts/limits.py status")
FLAGGED = "The sources of the newest search that need a look:"


def session_logs():
    """The folder where Claude Code keeps the logs of the sessions of this folder."""
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return Path(home) / "projects" / re.sub(r"[^A-Za-z0-9]", "-", settings.path("repo"))


def jsonl(path):
    """The JSON objects of a file, one for each line; a file or a line that cannot be read is skipped."""
    for line in text(path).splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            yield item


def load(path):
    """A JSON object from a file, or {} when the file cannot be read or is not an object."""
    try:
        item = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return item if isinstance(item, dict) else {}


def text(path):
    """The text of a file, or "" when it cannot be read."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def local(stamp):
    """A datetime with a zone from an ISO time (no zone = the zone of this computer, as job_run writes it), or None."""
    try:
        when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return when if when.tzinfo else when.astimezone()


def counts(usage):
    """(input, output, cache read, cache write, the part of the write for 1 hour) of a usage block; a bad value counts 0."""
    fresh, out, read, write = (usage.get(k) if type(usage.get(k)) in (int, float) else 0 for k in TOKENS)
    split = usage.get("cache_creation") if isinstance(usage.get("cache_creation"), dict) else {}
    hour = split.get("ephemeral_1h_input_tokens")
    return fresh, out, read, write, min(write, hour if type(hour) in (int, float) else 0)  # no split: all 5 minutes


def price(model, usage):
    """The list price in USD of one usage block, or None for a model that the table does not hold."""
    name = SHORT.get(model, model) if isinstance(model, str) else ""
    found = next((p for known, p in PRICES.items() if name.startswith(known)), None)
    if not found:
        return None
    fresh, out, read, write, hour = counts(usage)
    return (found[0] * (fresh + 1.25 * (write - hour) + 2 * hour) + found[1] * out + found[2] * read) / 1e6


def typed_by_user(entry):
    """Claude Code marks the messages of the user with origin.kind = human. With no origin (an older log, a shell
    command) a turn of plain text counts; a tool result and injected text (it starts with "<", but not with
    <bash-input>) do not."""
    if entry.get("type") != "user" or entry.get("isMeta") or entry.get("isCompactSummary"):
        return False
    if "origin" in entry:
        return isinstance(entry["origin"], dict) and entry["origin"].get("kind") == "human"
    content = entry.get("message", {}).get("content") if isinstance(entry.get("message"), dict) else None
    return isinstance(content, str) and (content.startswith("<bash-input>") or not content.startswith("<"))


def work(logs=None, since=None):
    """The tokens of the work of the agent program in this folder since a time: the input, the output and the
    cache writes of each reply of each session and of its helpers (subagents), also of a helper of a helper. The
    session that runs this command counts also when it was started in another folder. A cache read is not counted:
    each reply reads the same text again, so the sum of the reads is many times the work. None: no record of a session."""
    logs, here = Path(logs or session_logs()), os.environ.get("CLAUDE_CODE_SESSION_ID")
    files = set(logs.rglob("*.jsonl"))
    if here:
        files.update(logs.parent.glob(f"*/{here}.jsonl"), logs.parent.glob(f"*/{here}/**/*.jsonl"))
    if not files:
        return None
    start, replies = local(since) if since else None, {}
    for path in sorted(files):
        for n, e in enumerate(jsonl(path)):
            msg = e.get("message") if isinstance(e.get("message"), dict) else {}
            usage, when = msg.get("usage"), local(e.get("timestamp"))
            if e.get("type") != "assistant" or not isinstance(usage, dict) or not usage or (start and when and when < start):
                continue
            if msg.get("id") not in replies or "cache_creation" in usage:  # one reply is in more than one line
                replies[msg.get("id") or (path, n)] = usage
    return sum(fresh + out + write for fresh, out, _, write, _ in map(counts, replies.values()))


def began():
    """The time of the message of the user that started setup in the running session: the first command /setup, or
    with no such command the first message. None: no record of the session."""
    here, first = os.environ.get("CLAUDE_CODE_SESSION_ID"), None
    for path in sorted(session_logs().parent.glob(f"*/{here}.jsonl")) if here else ():
        for e in jsonl(path):
            if e.get("type") == "user" and local(e.get("timestamp")):
                first = first or e["timestamp"]
                if "<command-name>/setup<" in json.dumps(e.get("message")):
                    return e["timestamp"]
    return first


def calls(since=None):
    """The tokens of the model calls of the scripts since a time, from the token record: input, output and cache writes."""
    start, used = local(since) if since else None, 0
    for row in jsonl(Path(settings.path("logs")) / "model-calls.jsonl"):
        when = local(row.get("time"))
        if not (start and when and when < start):
            used += sum(row[k] for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens") if type(row.get(k)) is int)
    return used


def session(logs, sid):
    """The numbers of one session (its main log and the logs of its subagents), or None when the log is gone."""
    main = logs / f"{sid}.jsonl"
    if not main.exists():
        return None
    replies, times, typed, denied, asks, asked = {}, [], 0, 0, [], False
    for path in [main, *(logs / sid / "subagents").rglob("*.jsonl")]:
        for n, e in enumerate(jsonl(path)):
            msg = e.get("message") if isinstance(e.get("message"), dict) else {}
            # one reply is in more than one line: it counts one time, and a line with the split of the cache write wins
            usage = msg.get("usage")
            if e.get("type") == "assistant" and isinstance(usage, dict) and usage and (
                    msg.get("id") not in replies or "cache_creation" in usage):
                replies[msg.get("id") or (path, n)] = (msg.get("model"), usage)
            if path == main:
                times += filter(None, [local(e.get("timestamp"))])  # with a zone, so each time can be compared
                you = typed_by_user(e)
                typed += you
                blocks = msg.get("content") if isinstance(msg.get("content"), list) else []
                blocks = [b for b in blocks if isinstance(b, dict)]
                no = e.get("type") == "user" and sum(b.get("is_error") is True and DENIED in json.dumps(b) for b in blocks)
                denied += no
                # the own messages of the user (a question about the state) are no interruption
                ask = sum(b.get("type") == "tool_use" and b.get("name") == "AskUserQuestion" for b in blocks)
                asks += [local(e.get("timestamp"))] * (no + ask + (you and asked))
                if e.get("type") == "assistant":
                    said = [str(b.get("text")).rstrip() for b in blocks if b.get("type") == "text"]
                    asked = msg.get("stop_reason") == "end_turn" and bool(said) and said[-1].endswith("?")
                elif you:
                    asked = False
    tokens, cost, unpriced = 0, 0.0, set()
    for model, usage in replies.values():
        used = sum(counts(usage)[:4])
        tokens += used
        paid = price(model, usage)
        cost += paid or 0
        if paid is None and used:
            unpriced.add(str(model))
    return {"times": times, "tokens": tokens, "cost": cost, "typed": typed, "denied": denied, "unpriced": unpriced,
            "asks": asks}


def calls_cost(run):
    """(the cost in USD of the model calls of a run, the models with no price). A line with its own cost keeps it."""
    cost, unpriced = 0.0, set()
    for row in (r for f in run.glob("*tokens.jsonl") for r in jsonl(f)):
        paid = row["cost_usd"] if type(row.get("cost_usd")) in (int, float) else price(row.get("model"), row)
        cost += paid or 0
        if paid is None and sum(counts(row)[:4]):
            unpriced.add(str(row.get("model")))
    return cost, unpriced


NOT_MEASURED = "not measured"  # the cell Tokens of a search whose model program reports no token count
FAULTS = "faults.jsonl"  # the file of mistakes in the folder of a search: one JSON line for each mistake that was found


def logged_faults(run):
    """The mistakes of a search that were found after it: the cards that the file of mistakes names, each one
    time, plus one for each line that names no card."""
    ids, bare = set(), 0
    for fault in jsonl(run / FAULTS):
        named = fault["cards"] if isinstance(fault.get("cards"), list) else []
        ids.update(map(str, named))
        bare += not named
    return len(ids) + bare


def source_cells(done):
    """Sources s/p/f and Leads of a search: read, read with an error (some leads of no use), failed; "?" when the
    search stopped before it logged its sources."""
    runs = done.get("sources")
    if not isinstance(runs, list):
        return ["?", "?"]
    runs = [r for r in runs if isinstance(r, dict)]
    kinds = [("f" if not r.get("ok") else "p" if r.get("error") else "s") for r in runs]
    leads = sum(r["leads"] for r in runs if type(r.get("leads")) is int)
    return ["/".join(str(kinds.count(k)) for k in "spf"), str(leads)]


def row(run, logs, shared, cache=None):
    done = load(run / "pass.json")
    ids = list(dict.fromkeys(text(run / "session.txt").split()))
    cache = {} if cache is None else cache  # render reads each session log one time
    for sid in ids:
        if sid not in cache:
            cache[sid] = session(logs, sid)
    numbers = {sid: cache[sid] for sid in ids}
    ok = [n for n in numbers.values() if n]
    cost, unpriced = calls_cost(run)
    unpriced = unpriced.union(*(n["unpriced"] for n in ok))
    notes = [f"log missing: {s[:8]}" for s, n in numbers.items() if n is None]
    notes += [f"shared session {s[:8]}" for s in ids if s in shared]
    notes += [f"no price for {m}" for m in sorted(unpriced)]
    notes += [f"closed {done['expired']}"] if type(done.get("expired")) is int else []  # by the expiry sweep
    notes += [f"mistakes {logged_faults(run)}"] if logged_faults(run) else []  # found after the search (FAULTS)
    paid = done.get("tokens") if type(done.get("tokens")) is int else None
    total = lambda key: sum(n[key] for n in ok)  # noqa: E731
    start, end = local(done.get("started")), local(done.get("finished"))
    during = lambda t: bool(start and end and t and start <= t <= end)  # noqa: E731
    # the message that started the search came before it, and one session can run more than one search
    asks = str(sum(during(t) for n in ok for t in n["asks"])) if start and end else "?"
    times = [start, *filter(during, sorted(t for n in ok for t in n["times"])), end] if start and end else []
    gap = max(((b - a).total_seconds() for a, b in zip(times, times[1:])), default=0) / 3600
    talk = [str(total("typed")), str(total("denied")), f"{gap:.1f}", asks] if ids else ["-"] * 4
    hours = (times[-1] - times[0]).total_seconds() / 3600 if times else 0
    made = str(len(done["card_ids"])) if isinstance(done.get("card_ids"), list) else "?"
    head = [run.name, text(run / "mode.txt").strip() or str(done.get("pass"))]
    if any(r.get("measured") is False for f in run.glob("*tokens.jsonl") for r in jsonl(f)):
        # a model program that reports no token count ran in this search: no number would be true
        return [*head, f"{hours:.1f}", NOT_MEASURED, "?", *source_cells(done), made, *talk,
                "; ".join([*notes, "the model program reports no tokens"])]
    if len(ok) != len(ids) or paid is None:  # a session log is gone, or the search stopped with no token count
        return [*head, "?", "?", "?", *source_cells(done), made, "?", "?", "?", "?", "; ".join(notes)]
    return [*head, f"{hours:.1f}", f"{(total('tokens') + paid) / 1e6:.1f}", "?" if unpriced else f"{total('cost') + cost:.2f}",
            *source_cells(done), made, *talk, "; ".join(notes)]


def shown(name):
    """A source name as one cell of a table: one line, and no sign that ends the cell."""
    return " ".join(str(name).split()).replace("|", "/")


def yields(folders):
    """Table lines: one for each source of each search, with its leads, its cards and its tokens. Only a source
    that runs a model has tokens: the lines of agent_tokens.jsonl that name it."""
    lines = ["| Run | Source | Status | Leads | Cards | Tokens M | Flag |", "|---|---|---|---|---|---|---|"]
    for f in folders:
        done = load(f / "pass.json")
        if not isinstance(done.get("sources"), list):
            lines.append(f"| {f.name} | (no sources logged) | ? | ? | ? | ? |  |")
            continue
        paid = {}
        for r in jsonl(f / "agent_tokens.jsonl"):
            if isinstance(r.get("source"), str):
                paid[shown(r["source"])] = paid.get(shown(r["source"]), 0) + sum(counts(r)[:4])
        for r in (r for r in done["sources"] if isinstance(r, dict)):
            name, leads, cards = shown(r.get("source")), r.get("leads"), r.get("cards")
            error = " ".join(str(r.get("error") or "").split()).replace("|", "/")[:120]
            state = "failed" if not r.get("ok") else "partial" if error else "ok"
            tokens = paid.get(name, 0)
            flags = ["failed"] if state == "failed" else ["no leads"] if leads == 0 and name != job_pass.HAND \
                and not name.startswith(COMPANY) else []
            flags += ["tokens, no cards"] if tokens and cards == 0 else []
            lines.append(f"| {f.name} | {name} | {state + (': ' + error if error else '')} | "
                         f"{leads if type(leads) is int else '?'} | {cards if type(cards) is int else '?'} | "
                         f"{tokens / 1e6:.2f} | {', '.join(flags)} |")
        for name in done.get("off") if isinstance(done.get("off"), list) else []:
            lines.append(f"| {f.name} | {' '.join(str(name).split()).replace('|', '/')} | off | - | - | - | off |")
    return lines


def status(tokens, aim, most, unknown):
    """The verdict for the tokens of one week against the aim and the most of a week (0: that value is
    off); unknown = the runs whose tokens could not be read. Each verdict is a warning only."""
    steps = ((most, f"OVER the {most / 1e6:.0f}M most"), (WARN * most, f"WARNING: {WARN:.0%} of the {most / 1e6:.0f}M most"),
             (aim, f"OVER the {aim / 1e6:.0f}M aim"), (WARN * aim, f"WARNING: {WARN:.0%} of the {aim / 1e6:.0f}M aim"))
    word = next((w for value, w in steps if value and tokens >= value and (tokens > value or value != most)),
                "ok" if aim or most else "no value")
    return word + (f", ? in {unknown} run{'s' * (unknown > 1)}" if unknown else "")


def weeks(folders, cells, cache):
    """Table lines: the tokens of each week (by the date of the folder) against the aim and the most of the profile."""
    aim, most = settings.get("profile.limits.week_tokens"), settings.get("profile.limits.week_max_tokens")
    share = lambda tokens, value: f"{tokens / value:.0%}" if value else "-"  # noqa: E731
    by_week = {}
    for f, c in zip(folders, cells):
        try:
            first = limits.week(datetime.strptime(f.name[:10], "%Y-%m-%d").date())[0]
        except ValueError:
            continue
        by_week.setdefault(str(first), []).append((f, c))
    named = lambda value: f"{value / 1e6:.0f}M" if value else "no value"  # noqa: E731
    lines = [f"| Week from | Runs | Tokens M | % of the aim ({named(aim)}) | % of the most ({named(most)}) | Status |",
             "|---|---|---|---|---|---|"]
    for name, runs in sorted(by_week.items()):
        sids = {s for f, _ in runs for s in text(f / "session.txt").split()}
        paid = [load(f / "pass.json").get("tokens") for f, _ in runs]
        tokens = sum(t for t in paid if type(t) is int) + sum(cache[s]["tokens"] for s in sids if cache.get(s))
        unknown = sum(c[3] == "?" for _, c in runs)
        lines.append(f"| {name} | {len(runs)} | {tokens / 1e6:.1f} | {share(tokens, aim)} | {share(tokens, most)} | "
                     f"{status(tokens, aim, most, unknown)} |")
    return lines


def render(runs=None, logs=None):
    """Rebuild runs.md from each run folder; return the header and the last 4 rows that the table can fill, the
    last 2 weeks and the flagged sources of the newest search."""
    runs, logs = Path(runs or settings.path("runs")), Path(logs or session_logs())
    runs.mkdir(parents=True, exist_ok=True)  # a new personal folder has no run yet
    folders = sorted(f for f in runs.iterdir() if (f / "pass.json").exists())
    ids = [s for f in folders for s in set(text(f / "session.txt").split())]
    shared = {s for s in ids if ids.count(s) > 1}  # its tokens count in two rows
    cache = {}
    cells = [row(f, logs, shared, cache) for f in folders]
    lines = ["| " + " | ".join(c) + " |" for c in [HEADER, ["---"] * len(HEADER), *cells]]
    budget = weeks(folders, cells, cache)
    sources = yields(folders)
    tmp = runs / "runs.md.tmp"
    tmp.write_text("# The searches\n\nThis file is made by `scripts/run_metrics.py`: a change by hand is lost.\n\n" + COUNTED +
                   f" The prices are those of {PRICES_DATE}. Typed and Denied: the messages of the user and the tool calls that the "
                   "user refused. Interruptions: the times that the run stopped to ask.\n\n" + "\n".join(lines) +
                   "\n\n## Tokens of each week\n\n" + "\n".join(budget) +
                   "\n\n## Sources of each search\n\n" + "\n".join(sources) + "\n", encoding="utf-8")
    os.replace(tmp, runs / "runs.md")
    last = sources[-1].split(" | ")[0] if len(sources) > 2 else None
    flagged = [s for s in sources[2:] if s.split(" | ")[0] == last and not s.endswith("|  |")]
    # The file keeps each row. The printed table leaves out a row that it cannot fill: a search with no measured
    # hours, tokens and cost (a session log that is gone). With no row that it can fill, no table is printed.
    full = [line for line, c in zip(lines[2:], cells) if c[2:5] != ["?", "?", "?"]]
    return "\n".join(([COUNTED] + lines[:2] + full[-4:] + [""] if full else []) + [WEEKS] + budget[:2] + budget[2:][-2:] +
                      (["", FLAGGED] + sources[:2] + flagged if flagged else []))


def record(run, sid):
    path = run / "session.txt"
    if path.exists() and not path.is_file():
        sys.exit("session.txt of the run is not a file")
    ids = text(path).split()
    if sid not in ids:
        path.write_text("\n".join([*ids, sid]) + "\n", encoding="utf-8")


FOUND_BY = {"agent": "the agent", "user": "the user"}


def add_fault(name, what, cards=(), by="agent", runs=None, today=None):
    """Add one mistake to the file of mistakes of one search. name: the name of the folder of the search
    in the folder of the runs. It raises ValueError for a name that is no search, an empty text or a card
    that is no number. Returns the line that was written."""
    run = Path(runs or settings.path("runs")) / name
    if Path(name).name != name or not (run / "pass.json").is_file():
        raise ValueError("no search has this name: give the name of its folder, for example 2030-06-03-daily")
    what = " ".join(str(what).split())
    if not what or by not in FOUND_BY or not all(str(card).isdigit() for card in cards):
        raise ValueError("a mistake needs a text, card numbers and the word agent or user")
    line = {"date": (today or datetime.now().date()).isoformat(), "what": what, "cards": [int(card) for card in cards],
            "found_by": FOUND_BY[by]}
    with open(run / FAULTS, "a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")
    return line


def main(args):
    if args == ["render"]:
        print(render())
    elif len(args) in (3, 4, 5) and args[0] == "fault":
        cards = [card for card in args[3].split(",") if card] if len(args) > 3 else []
        try:
            add_fault(args[1], args[2], cards, *args[4:5])
        except ValueError as error:
            sys.exit(f"run_metrics: {error}")
        print(render())
    elif len(args) == 2 and args[0] == "record" and Path(args[1]).is_dir():
        if not os.environ.get("CLAUDE_CODE_SESSION_ID"):
            sys.exit("CLAUDE_CODE_SESSION_ID is not set: run record from the session that ran the search.")
        record(Path(args[1]), os.environ["CLAUDE_CODE_SESSION_ID"])
        print(render())
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
