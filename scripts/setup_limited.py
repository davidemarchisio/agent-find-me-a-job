#!/usr/bin/env python3
"""Setup in a region with too few job sources: the fixed text, the jobs added by hand, and
what the score check and the trial use when the search is small or off.

Commands:
    text [PACK]      the fixed text for the state "limited" or "by hand only" of the pack
    files            make the empty file of the jobs added by hand and the empty file of the
                     open processes. A file that is there is kept.
    link URL         the visible text of the page of a link that the user gave, through the page
                     reader: the agent takes the employer and the title from it. Exit 1 when
                     the page reader did not read the page: the link can still be saved
    form URL         for the apply page of an ad, before the form browser opens it. Exit 1 when
                     the page is on a site of a job source that is off. It makes no request.
    lead--company NAME --title TITLE [--url URL] [--location PLACE] [--text-file FILE]
                     save one job added by hand, as one line of the file that the search reads
    status [PACK]    the state, the count of jobs added by hand, the plan of the trial, and
                     each open point with its count against 3. It prints no value of the user.
    trial [PACK]     what the trial uses: a search or none, if a source passed its test
                     ("works"), and the one job added by hand.
                     Exit 1 when no job was added by hand.

With no pack: the first pack of the profile.

The rules:
- The state of a region comes from the saved tests of its sources (scripts/source_works.py).
  Each source with an ad that reached the limit of a job card works from then on, and a source whose scored ads are all
  below it does not count for "ready" (source_works.follow_search).
  One rule says if a search runs, for the status, the score check and the trial (search_runs):
  at least one source is on. A source that is on and did not pass its test counts too: a search
  reads it. When no source passed its test, the status, the fixed text and the plan of the trial
  say that the search can find few ads. "search: off" means that no source is on.
- A region that is not ready gets the fixed text, and setup goes on. The text has one first
  part for "limited" and one for "by hand only". The other lines are the same.
- A site to read yourself is a source that is not on, or one that needs a reader. Each has a
  reason: the terms or the robots.txt forbid it, the terms are unclear, the site refused my request, the terms
  were not read, the system has no working reader for it.
- The user gives a job as the employer and the title, as the link of the employer, or as the
  text of the ad. The saved line always holds the employer and the title, because the search
  drops a line with none: the agent reads them from the page or from the text, or asks.
- A link is read by the page reader of the search, under its rules (scripts/job_fetch.py), and
  for a job page of one of the five sources by the reader of that source when it is on. A link
  is saved whatever its host is, also when its page was not read: a person chose the job.
- The apply page of an ad is opened by the form browser, not by a reader. A form on a site of
  a job source that is off is not opened (sources.off): the user switched that source off, the
  site blocked the readers, or it is one of the five sources with no reader that is on.
- The same job is saved one time: the same link, or the same employer and title.
- When no search runs, the score check uses the jobs added by hand: 3 at least, 10 at most.
  With fewer than 3 it is open. The open point is not a saved mark: it comes from the count
  of the lines, so it closes when the third job arrives.
- The trial uses one job added by hand: the first line that counts. When no search runs,
  the trial has no search. Its one application stops before submission.
- A line of the file counts when it holds an employer and a title.

Test: python3 scripts/test_setup_limited.py
"""
import argparse
import datetime
import json
import os
import sys

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import job_fetch  # noqa: E402
import job_pass  # noqa: E402
import job_sources  # noqa: E402
import settings  # noqa: E402
import source_works  # noqa: E402
import sources  # noqa: E402

LEAST, MOST = 3, 10  # the ads of a score check by hand
READY = source_works.READY["working"]
FIRST = {
    "limited": "{count} The search for {country} counts as complete when {ready} sites passed{one}.{missing} You can go on now: "
               "the search uses each site that it reads and the jobs that you add yourself.",
    "by hand only": "I found no job source for {country} that I am permitted to read and that works from this computer. "
                    "The automatic search is off. Everything else works.",
}
# A region with enough working sources that is still not ready: the clause of scripts/source_works.py that is open.
MISSING = {"local": " It also needs {least} sources of the country itself that permit the reading or that are on by default: "
                    "I found {have}.",
           "own_titles": " It also needs a live ad for your titles on {least} sources: I found one on {have}."}
REST = (
    "For a site whose terms or robots.txt forbid it and that has a reader, you can also read the text and switch its reader on with "
    "`/setup sources`.",
    "To add a job, give me the employer and the title, the employer's link, or the text of the ad.",
    "Try again later with `/setup sources`.",
)
LOW = " Sites that passed and gave only ads below the limit of a job card until now: {n}. They do not count here."
ONE_PLATFORM = " (sites on one platform count as one here, so you have {n})"
NOT_PASSED = ("These sites did not pass their test: {listed}. A search still reads them, but you can "
              "miss the jobs that only these sites have.")
REASONS = {"forbidden": "the terms or the robots.txt forbid it", "unclear": "the terms are unclear", "blocked": "the site refused my request"}
NO_READER, NOT_READ = "the system has no working reader for it", "the terms were not read"
UNREAD = ("the page reader did not read the page of this link ({why}). Read it with no other tool. The link can still be "
          "saved: take the employer and the title from the words of the user, or ask for them or for the text of the ad.")
FORM_OFF = "the apply page is on a site of a job source that is off. Do not open it: the user applies there."
LINK_MAX = 20_000  # the characters of the page of a link that are printed
STOPS = "one application that stops before submission"
SEARCH_OFF = "The automatic search is off."  # a sentence of FIRST: true only when no source is on
STILL_READ = "A search still reads each source that is on, and it can find few ads."


class LeadError(Exception):
    """A job added by hand that cannot be saved. The text names a field, never a value."""


class Unread(LeadError):
    """The page reader did not read the page of a link."""


def _pack(pack=None):
    return pack or settings.get("profile.regions")[0]


def _optional(key, default):
    try:
        return settings.get(key)
    except settings.SettingsError:
        return default


def state(pack):
    """The state of the region, from the saved tests of the sources of the pack."""
    return source_works.region_state(sources.load(pack))


def search_runs(pack):
    """The one rule of setup: a search runs when a source works, or when at least one source is on."""
    return works(pack) or sources_on(pack) > 0


def works(pack):
    """True when at least one source of the pack passed its test."""
    return state(pack) != "by hand only"


def sources_on(pack):
    """The number of sources of the pack that a search reads: each source that is on for a reader of the
    system, also one that did not pass the test "a source works"."""
    return sum(1 for source in job_sources.search_sources(datetime.date.today(), 1) if source["pack"] == pack and source["enabled"])


def search_line(pack):
    """The line of the status about the search. It says what a search command reads, also when no source works."""
    if works(pack):
        return "search: on"
    return f"search: no source passed its test. {STILL_READ}" if sources_on(pack) else "search: off"


def _country(pack):
    """The country as the user reads it: its name in the pack, or its code."""
    names = _optional(f"region.{pack}.country_names", []) or _optional(f"region.{pack}.countries", [])
    return names[0] if names else settings.get("profile.person.country")


def sites(items):
    """The sites to read yourself: (the name of the site, the reason), in the order of the file."""
    found = []
    for source in items:
        status = source.get("status", {}).get(source.get("reader"))
        if sources.no_reader(source):
            reason = NO_READER
        elif sources.on(status):
            continue
        else:
            reason = REASONS.get(status.get("state"), NOT_READ) if isinstance(status, dict) else NOT_READ
        found.append((sources._host(source.get("address")) or source.get("name") or "a site with no name", reason))
    return found


def fixed_text(pack):
    """The fixed text for the state of the pack. An empty text for a region that is ready."""
    items = sources.load(pack)
    first = FIRST.get(source_works.region_state(items))
    if not first:
        return ""
    listed = "; ".join(f"{name} ({reason})" for name, reason in sites(items)) or "none"
    if SEARCH_OFF in first and sources_on(pack):  # no source works, and a search command still reads the sources that are on
        first = first.replace(SEARCH_OFF, STILL_READ)
    numbers = source_works.count(items)
    n = numbers["working"]
    missing = "".join(text.format(have=numbers[name], least=source_works.READY[name]) for name, text in MISSING.items()
                      if n >= READY and numbers[name] < source_works.READY[name])
    missing = (LOW.format(n=numbers["low"]) if numbers["low"] else "") + missing
    passed, others = source_works.tested(items)
    failed = [NOT_PASSED.format(listed="; ".join(f"{name} ({why})" for name, why in others))] if others else []
    return "\n".join([first.format(count=source_works.count_line(items), country=_country(pack), ready=READY, missing=missing,
                                   one=ONE_PLATFORM.format(n=n + numbers["low"]) if n + numbers["low"] != passed else ""),
                      f"Sites to read yourself: {listed}.", *failed, *REST])


def leads():
    """The jobs added by hand that count: an employer and a title."""
    found = job_sources.inbox(settings.path("leads"))
    return [lead for lead in found if lead and lead["company"].strip() and lead["title"].strip()]


def read_link(url, check=None):
    """The visible text of the page of a link that the user gave, through the page reader of the search
    (job_sources.page_check): the agent takes the employer and the title from it. The text is cut at
    LINK_MAX characters, and a line that reads as an instruction is flagged in the last line. It raises
    Unread when the page reader does not read the page: the link can still be saved."""
    if not sources._host(url):
        raise LeadError("the link is no web address")
    try:
        status, page = (check or job_sources.page_check(sources.load_all()).asked)(url)
    except OSError as error:  # the text of a refusal can name the host
        why = "the site or its robots.txt refused it" if job_fetch.refused(error) else job_fetch.cause(error)
        raise Unread(UNREAD.format(why=why)) from None
    except ValueError:
        raise Unread(UNREAD.format(why="no page of the public web")) from None
    if status != 200:
        raise Unread(UNREAD.format(why=f"status {status}"))
    text, flag = job_pass.gate(page, "html")
    return text.strip()[:LINK_MAX] + (f"\n{flag}" if flag else "")


def _same(lead, company, title, url):
    fold = lambda text: " ".join(text.split()).casefold()  # noqa: E731
    return bool(url and lead["url"] == url) or (fold(lead["company"]), fold(lead["title"])) == (fold(company), fold(title))


def add_lead(company, title, url=None, text=None, location=None):
    """Save one job added by hand. It gives the count of the jobs that count."""
    values = {"company": company, "title": title, "location": location or "", "url": url or "", "jd": text or ""}
    for name, value in values.items():
        if not isinstance(value, str) or (name in ("company", "title") and not value.strip()):
            raise LeadError(f"not saved, the job needs a text for: {name}")
    values = {name: value.strip() for name, value in values.items()}
    for name in ("company", "title", "location", "url"):
        if "\n" in values[name]:
            raise LeadError(f"not saved, more than one line in: {name}")
    if values["url"]:
        if not sources._host(values["url"]):
            raise LeadError("not saved, the link is no web address")
    kept = leads()
    if not any(_same(lead, values["company"], values["title"], values["url"]) for lead in kept):
        row = {name: value for name, value in values.items() if value}
        if "jd" in row:
            row["jd_format"] = "text"
        target = settings.path("leads")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "a+", encoding="utf-8") as f:
            f.seek(0)
            before = f.read()
            f.write(("" if not before or before.endswith("\n") else "\n") + json.dumps(row, ensure_ascii=False) + "\n")
        kept = leads()
    return len(kept)


def score_check(pack):
    """What the score check uses: ("search", 0) the ads of the search; ("by hand", n) the first
    n jobs added by hand; ("open", n) it waits, with n jobs of the 3 that it needs."""
    if search_runs(pack):
        return "search", 0
    count = len(leads())
    return ("open", count) if count < LEAST else ("by hand", min(count, MOST))


def source_point(pack):
    """The open point of the job sources, or None."""
    working = source_works.count(sources.load(pack))["working"]
    return None if working >= READY else f"not enough job sources yet ({working} of {READY}), pack {pack}: run /setup sources"


def score_point(pack):
    """The open point of the score check, or None."""
    kind, count = score_check(pack)
    if kind != "open":
        return None
    return f"the score check is open ({count} of {LEAST}), pack {pack}: add a job by hand; it runs when the third arrives"


def trial(pack):
    """What the trial uses: a search or none, if a source passed its test, and the one job added by hand (None: not added yet)."""
    kept = leads()
    return {"search": search_runs(pack), "works": works(pack), "lead": kept[0] if kept else None}


def trial_line(pack):
    start = "one search" if search_runs(pack) else "no search"
    return f"{start}; one job added by hand and {STOPS}"


def files():
    """Make the two empty files of the trial. It gives the names of the files that it made."""
    made = []
    for name in ("leads", "processes"):
        target = settings.path(name)
        if not os.path.exists(target):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            open(target, "x", encoding="utf-8").close()
            made.append(name)
    return made


def _lead_command(args):
    parser = argparse.ArgumentParser(prog="setup_limited.py lead", add_help=False)
    for name in ("--company", "--title"):
        parser.add_argument(name, required=True)
    for name in ("--url", "--location", "--text-file"):
        parser.add_argument(name)
    try:
        options = parser.parse_args(args)
    except SystemExit:
        return 2
    text = None
    if options.text_file:
        with open(settings.given(options.text_file), encoding="utf-8") as f:
            text = f.read()
    before = len(leads())
    count = add_lead(options.company, options.title, options.url, text, options.location)
    kind, ads = score_check(_pack())
    after = {"open": f" The score check is open ({ads} of {LEAST}).",
             "by hand": f" The score check can run now, with {ads} ads."}.get(kind, "")
    done = "saved" if count > before else "not saved again, this job is there already"
    print(f"{done}: {count} job{'s' if count != 1 else ''} added by hand.{after}")
    return 0


def main(args):
    command, rest = args[:1], args[1:]
    try:
        if command == ["text"] and len(rest) <= 1:
            print(fixed_text(_pack(*rest)) or "the region is ready: this state has no text")
        elif command == ["files"] and not rest:
            print(f"made: {', '.join(files()) or 'nothing, each file is there'}")
        elif command == ["link"] and len(rest) == 1:
            print(read_link(rest[0]))
        elif command == ["form"] and len(rest) == 1:
            if not sources._host(rest[0]):
                raise LeadError("the link is no web address")
            if sources.off(sources.load_all(), rest[0]):
                raise LeadError(FORM_OFF)
            print("the apply page is on no site of a job source that is off")
        elif command == ["lead"]:
            return _lead_command(rest)
        elif command == ["status"] and len(rest) <= 1:
            pack = _pack(*rest)
            points = [point for point in (source_point(pack), score_point(pack)) if point]
            print(f"pack {pack}: {state(pack)}")
            print(search_line(pack))
            print(f"jobs added by hand: {len(leads())}")
            print(f"trial: {trial_line(pack)}")
            print(f"open points: {len(points)}")
            for point in points:
                print(f"  - {point}")
        elif command == ["trial"] and len(rest) <= 1:
            plan = trial(_pack(*rest))
            if not plan["lead"]:
                print("setup_limited: the trial needs one job added by hand: add one job by hand first", file=sys.stderr)
                return 1
            print(json.dumps({**plan, "stops": "before submission"}, ensure_ascii=False, indent=1))
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (LeadError, sources.SourcesError, settings.SettingsError) as error:
        print(f"setup_limited: {error}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:  # the text of the error can hold a path or a value: only its kind is printed
        print(f"setup_limited: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
