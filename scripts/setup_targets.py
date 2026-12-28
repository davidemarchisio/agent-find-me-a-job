#!/usr/bin/env python3
"""The targets step of setup: the titles, the title levels and the first scoring rules.

Commands:
  setup_targets.py propose         check the proposal (JSON on standard input) and keep it as a proposal
  setup_targets.py show            the proposal, for the screen
  setup_targets.py accept [--over] after the "ok" of the user: save the titles, the levels and the tracks in
                                   the profile, and make the title list. --over: after the "ok" for an edited file
  setup_targets.py pay AMOUNT CURRENCY PERIOD   save the lowest pay; the period is hour, month or year
  setup_targets.py pay skip        no lowest pay
  setup_targets.py rules [--over]  check the scoring rules (text on standard input) and save them
  setup_targets.py rules show      the scoring rules, when the user asks for them
  setup_targets.py check           exit 0 when the step is done; if not, each missing part

The proposal is one JSON object:
  {"titles": ["<a plain title that the search looks for>", ...],
   "title_words": ["<a word of the titles: a reader keeps an ad whose title holds one of these>", ...],
   "levels": [{"level": 0, "words": ["<a word of a title for this level>", ...]}, ...],
   "tracks": {"<a career track>": "<one line that says what the track is>", ...},
   "title_list": {"<the same track>": ["<a title of this track, also an unusual one>", ...], ...}}
A level is a number, and a higher number is more senior. The words are in the languages of the user.

The rules:
- `propose` writes the proposal file only. The profile and the title list change with `accept`:
  in setup, the user reads the titles and the title list on one screen.
- Each target title holds one of the title words, so no reader drops a title that the user wants.
- The scoring rules are text with these parts: "## The person", "## High fit", "## Medium fit",
  "## Low fit", "## Hard requirements", "## The user must judge". They are saved after the accept of the titles, with the
  state of their sources (scripts/job_scorer.py). The user does not approve their text.
- The answers on wanted and unwanted work are the fields profile.targets.wanted and
  profile.targets.unwanted. They are sources of the scoring rules.

Test: python3 scripts/test_setup_targets.py
"""
import contextlib
import datetime
import io
import json
import os
import re
import sys

sys.dont_write_bytecode = True
import job_aliases  # noqa: E402
import job_levels  # noqa: E402
import job_scorer  # noqa: E402
import settings  # noqa: E402
import setup_state  # noqa: E402

PROPOSAL = "targets-proposal.json"  # beside the title list, until the user accepts
PARTS = ("## The person", "## High fit", "## Medium fit", "## Low fit", "## Hard requirements",
         "## The user must judge")
PAY_EFFECT = "I drop ads that state less. I keep ads that state no pay. Type 'skip' for no limit."
FLOOR = "profile.targets.pay_floor"


class TargetsError(Exception):
    """A problem that the caller can fix. The text names a field, a file or a command, never a value."""


def proposal_path():
    return os.path.join(os.path.dirname(settings.path("titles")), PROPOSAL)


def _own(place):
    return os.path.relpath(place, settings.path("my"))


def _record(part, *places):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        failed = setup_state.main(["record", part, *map(_own, places)])
    if failed:
        raise TargetsError("the record failed: the repo of the personal folder refused it")


def _unchanged(place, over):
    """Rule 7 of setup: a file that the user changed since the last record is written only after an ok."""
    if over or not os.path.exists(place):
        return
    done = setup_state._git("status", "--porcelain", "--", _own(place))
    if done.returncode:
        raise TargetsError("the repo of the personal folder gave no answer: no file is written")
    if done.stdout:
        raise TargetsError(f"edited since the last record, not written: {_own(place)}. Show the difference with "
                           "`python3 scripts/setup_state.py edited FILE`, and write only after the ok of the user: --over")


def _texts(value, name):
    try:
        return settings._checked("list", value if isinstance(value, list) else None)
    except ValueError:
        raise TargetsError(f"the part {name} of the proposal is not a list of texts with one entry or more") from None


def checked(data):
    """The proposal in its saved form. TargetsError names the part that is wrong."""
    if not isinstance(data, dict):
        raise TargetsError("the proposal is not one JSON object")
    titles, words = _texts(data.get("titles"), "titles"), _texts(data.get("title_words"), "title_words")
    folded = [job_levels.fold(word) for word in words]
    if not all(any(word in job_levels.fold(title) for word in folded) for title in titles):
        raise TargetsError("the part title_words of the proposal: a target title holds none of the words, "
                           "so a reader drops the ads of that title")
    try:
        levels = settings._checked("levels", data.get("levels"))
    except ValueError:
        levels = []
    if not levels:
        raise TargetsError("the part levels of the proposal is not a list of entries, each with a number `level` and a list `words`")
    tracks, lists = data.get("tracks"), data.get("title_list")
    if not isinstance(tracks, dict) or not tracks or not all(
            isinstance(text, str) and text.strip() and "\n" not in text and name and name == name.strip() and "." not in name and "\n" not in name
            for name, text in tracks.items()):
        raise TargetsError("the part tracks of the proposal is not an object of track names, each with one line of text; "
                           "a track name holds no dot")
    if not isinstance(lists, dict) or sorted(lists) != sorted(tracks):
        raise TargetsError("the part title_list of the proposal does not hold each track of the part tracks, and no other")
    return {"titles": titles, "title_words": words, "levels": levels,
            "tracks": {name: text.strip() for name, text in tracks.items()},
            "title_list": {name: _texts(lists[name], "title_list") for name in tracks}}


def propose(text):
    try:
        data = checked(json.loads(text))
    except ValueError:
        raise TargetsError("the proposal is not JSON") from None
    os.makedirs(os.path.dirname(proposal_path()), exist_ok=True)
    job_aliases._dump(job_aliases.Path(proposal_path()), data)
    return data


def _proposal():
    try:
        with open(proposal_path(), encoding="utf-8") as f:
            return checked(json.load(f))
    except (OSError, ValueError):
        raise TargetsError("no proposal waits for an accept: run `propose`") from None


def show():
    data = _proposal()
    lines = [f"titles: {', '.join(data['titles'])}", f"title words: {', '.join(data['title_words'])}", "title levels:"]
    lines += [f"- {entry['level']}: {', '.join(entry['words'])}" for entry in sorted(data["levels"], key=lambda e: e["level"])]
    for track, text in data["tracks"].items():
        lines += [f"track {track}: {text}", f"- {', '.join(data['title_list'][track])}"]
    return lines


def accept(over=False, now=None):
    """Save the proposal that the user accepted: the profile first, then the title list."""
    data, place = _proposal(), settings.path("titles")
    _unchanged(place, over)
    for name in ("titles", "title_words", "levels"):
        settings.set(f"profile.targets.{name}", data[name])
    settings.clear("profile.targets.tracks")  # a track of an older accept does not stay
    for track, text in data["tracks"].items():
        settings.set(f"profile.targets.tracks.{track}", text)
    job_aliases._dump(job_aliases.proposal_path(), {"tracks": data["title_list"]})
    job_aliases.accept(now or datetime.datetime.now())
    _record("the user accepted the titles, the title levels and the title list", place)
    os.unlink(proposal_path())  # after the record: an accept whose record failed can run again


def pay(answer):
    if answer == ["skip"]:
        for name in ("amount", "currency", "period"):
            settings.clear(f"{FLOOR}.{name}")
        _record("the user set no lowest pay")
        return "saved: no lowest pay. No ad is dropped for its pay"
    amount, currency, period = answer
    settings._number(amount, 1, 10 ** 12)
    if not re.fullmatch(r"[A-Za-z]{3}", currency):
        raise TargetsError("not saved: the currency is not a code of three letters")
    for name, value in (("amount", amount), ("currency", currency.upper()), ("period", period)):
        settings._checked(settings.FIELDS[f"{FLOOR}.{name}"][0], value)  # all three are checked before one is saved
    for name, value in (("amount", amount), ("currency", currency.upper()), ("period", period)):
        settings.set(f"{FLOOR}.{name}", value)
    _record("the lowest pay is saved")
    return f"saved: {FLOOR}"


def _accepted():
    try:
        settings.get("profile.targets.titles")
    except settings.SettingsError:
        raise TargetsError("the user did not accept the titles: `propose`, then `accept` after the ok") from None


def rules(text, over=False, now=None):
    _accepted()
    if not text.strip():
        raise TargetsError("the scoring rules have no text")
    starts = [line.strip() for line in text.splitlines()]
    missing = [part for part in PARTS if not any(line.startswith(part) for line in starts)]
    if missing:
        raise TargetsError("not saved, the scoring rules have no part with this heading: " + ", ".join(missing))
    place = settings.path("scoring-rules")
    _unchanged(place, over)
    os.makedirs(os.path.dirname(place), exist_ok=True)
    with open(place, "w", encoding="utf-8") as f:
        f.write(text if text.endswith("\n") else text + "\n")
    job_scorer.record_sources(now)
    _record("the first scoring rules are saved", place, str(job_scorer._meta()))


def check():
    """Each part of the step that is missing."""
    missing = []
    if os.path.exists(proposal_path()):
        missing.append("a proposal waits: `accept` after the ok of the user")
    for name in ("titles", "title_words", "levels", "tracks"):
        try:
            settings.get(f"profile.targets.{name}")
        except settings.SettingsError:
            missing.append(f"profile.targets.{name}: `propose`, then `accept` after the ok of the user")
    if not os.path.exists(settings.path("titles")):
        missing.append("the title list: `propose`, then `accept` after the ok of the user")
    try:
        job_scorer.rules()
    except job_scorer.ScoringRulesError:
        missing.append("the scoring rules: `rules`")
    if not os.path.exists(settings.path("rules")):  # each agent reads this file last (AGENTS.md)
        missing.append("the rules file of the user: `python3 scripts/setup_rules.py make`")
    return missing


def main(args, stdin=None):
    command, rest = (args[0], args[1:]) if args else ("", [])
    try:
        if command == "propose" and not rest:
            data = propose((stdin or sys.stdin).read())
            print(f"kept as a proposal: {len(data['titles'])} titles, {len(data['levels'])} title levels, "
                  f"{len(data['tracks'])} tracks. Nothing is saved before `accept`")
        elif command == "show" and not rest:
            print("\n".join(show()))
        elif command == "accept" and rest in ([], ["--over"]):
            accept(over=bool(rest))
            print("accepted the titles: the profile holds the titles, the title words, the title levels and the tracks, "
                  "and the title list is made")
        elif command == "pay" and (rest == ["skip"] or len(rest) == 3):
            print(pay(rest))
        elif command == "rules" and rest == ["show"]:
            print(job_scorer.rules(), end="")
        elif command == "rules" and rest in ([], ["--over"]):
            rules((stdin or sys.stdin).read(), over=bool(rest))
            print("saved: the scoring rules, with the state of their sources")
        elif command == "check" and not rest:
            missing = check()
            print("\n".join(f"missing: {line}" for line in missing) if missing else "the targets step is done")
            return 1 if missing else 0
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (TargetsError, settings.SettingsError, job_scorer.ScoringRulesError) as error:
        print(f"setup: {error}", file=sys.stderr)
        return 1
    except ValueError:
        print("setup: not saved, the pay is not an amount above 0 with a period of hour, month or year", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
