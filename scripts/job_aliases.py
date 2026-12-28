#!/usr/bin/env python3
"""Builds and reviews the title list (job_flags.is_alias) with a model.

  python3 scripts/job_aliases.py build    ask the model for the unusual titles of each track. With no title list
                                          yet, the list is written at once. With a list, the answer is a proposal
  python3 scripts/job_aliases.py review   ask the model what to add or to remove; saved as a proposal
  python3 scripts/job_aliases.py accept   apply the proposal that the user has read
  python3 scripts/job_aliases.py check    print a warning when the list is older than MAX_AGE_DAYS days

The title list is the file settings.path("titles"): {"tracks": {track: [titles]}} with the dates
"built" and "reviewed". A proposal is the file PROPOSAL beside it. The first build writes the list
with no accept step: a search needs the list. After that, no command changes the list but accept.

Exit 0: the command did its work. Exit 1: it did not (no proposal for accept, no list for review, no
usable answer of the model, a file that cannot be read), and one line on stderr says why; a call
with no command or an unknown one prints this text and ends with exit 1 too.

Each value of a prompt comes from the profile: the tracks and their descriptions
(profile.targets.tracks), the plain titles (profile.targets.titles), the languages
(profile.languages) and the level words from the lowest level of the target titles up
(job_levels). The model is given as ask(prompt) -> text; the default is one model call through
scripts/model_call.py, with no tool and a filtered environment.
Test: python3 scripts/test_job_aliases.py
"""
import datetime as dt
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import job_flags  # noqa: E402
import job_levels  # noqa: E402
import model_call  # noqa: E402
import settings  # noqa: E402

MAX_AGE_DAYS = 28
PROPOSAL = "title-list-proposal.json"
COMMAND = "python3 scripts/job_aliases.py"


def _list(path=None):
    return Path(path or settings.path("titles"))


def proposal_path(path=None):
    return _list(path).with_name(PROPOSAL)


def model_ask(prompt):
    return model_call.ask(prompt, source="title-list")[0]


def _json(text, kind):
    """The first JSON value of the wanted kind (list or dict) in the answer of the model, which may put text or a code block around it."""
    open_, close = ("[", "]") if kind is list else ("{", "}")
    start, end = text.find(open_), text.rfind(close)
    try:
        value = json.loads(text[start:end + 1])
    except ValueError:
        value = None
    if not isinstance(value, kind):
        raise ValueError(f"the model did not answer with a JSON {kind.__name__}: {text[:200]!r}")
    return value


def _titles(value):
    """The texts that are not blank, trimmed; the first spelling is kept."""
    seen = {}
    for t in value:
        if isinstance(t, str) and t.strip():
            seen.setdefault(t.strip(), None)
    return list(seen)


def _dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _write(path, tracks, now, built=False):
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    day = now.date().isoformat()
    built = day if built else old.get("built") if isinstance(old, dict) else None
    _dump(path, {"format": settings.FORMAT, "tracks": tracks, **({"built": built} if built else {}), "reviewed": day})


def build(ask, now, path=None):
    """One model call for each track of the profile. Nothing is written unless each track gets a list of titles.
    With no title list yet, the result is written as the list. With a list, it is a proposal: the list
    changes with accept()."""
    languages = ", ".join(job_flags._optional("profile.languages", {})) or "the language of the plain titles"
    plain = ", ".join(settings.get("profile.targets.titles"))
    levels = ", ".join(job_levels.words_from(job_levels.floor()))
    tracks, taken = {}, set()
    for track, kind in settings.get("profile.targets.tracks").items():
        titles = _titles(_json(ask(
            f"List job titles that fit the career track \"{track}\": {kind}. Write them in these languages: {languages}. "
            f"The titles are unusual, so that a search for the plain titles misses them. Do not list the plain titles: {plain}. "
            f"Each title must be specific to this track: leave out a title that fits another track too. "
            + (f"The level of each title is the level of one of these words: {levels}. " if levels else "")
            + "Answer with a JSON list of title strings only, 8 to 15 items."), list))
        tracks[track] = [t for t in titles if t.casefold() not in taken]  # the first track that names a title keeps it
        taken.update(t.casefold() for t in titles)
    if _list(path).exists():
        _dump(proposal_path(path), {"tracks": tracks})
    else:
        _list(path).parent.mkdir(parents=True, exist_ok=True)
        proposal_path(path).unlink(missing_ok=True)  # a proposal with no list belongs to no list
        _write(_list(path), tracks, now, built=True)
    return tracks


def review(ask, now, path=None):
    """Asks what to add or to remove and saves it as a proposal. The list stays as it is until accept()."""
    current = job_flags.load_aliases(_list(path))
    kinds = job_flags._optional("profile.targets.tracks", {})
    answer = _json(ask(
        "This is the title list of a job search, {track: [titles]}. Tracks: "
        + "; ".join(f"{t} = {kinds.get(t, t)}" for t in current)
        + ". Propose titles to add (unusual titles that fit a track and are not in the list) and titles to remove (too "
        "general, wrong track or out of use). Answer with JSON only: {\"add\": {track: [titles]}, \"remove\": {track: [titles]}}.\n\n"
        + json.dumps(current, ensure_ascii=False)), dict)
    proposal = {"add": {}, "remove": {}}
    for kind in proposal:
        wanted = answer.get(kind)
        for track, titles in (wanted.items() if isinstance(wanted, dict) else ()):
            if track not in current or not isinstance(titles, list):
                continue
            keep = [t for t in _titles(titles) if (t in current[track]) == (kind == "remove")]
            if keep:
                proposal[kind][track] = keep
    _dump(proposal_path(path), proposal)
    return proposal


def accept(now, path=None):
    """Apply the proposal: a build becomes the list, a review adds and removes titles. Then the proposal is removed."""
    path = _list(path)
    proposal = json.loads(proposal_path(path).read_text(encoding="utf-8"))
    if isinstance(proposal.get("tracks"), dict):
        tracks = {str(track): _titles(titles) for track, titles in proposal["tracks"].items() if isinstance(titles, list)}
        _write(path, tracks, now, built=True)
    else:
        tracks = job_flags.load_aliases(path)
        for track, titles in (proposal.get("remove") or {}).items():
            if track in tracks:
                tracks[track] = [t for t in tracks[track] if t not in titles]
        for track, titles in (proposal.get("add") or {}).items():
            if track in tracks:
                tracks[track] = tracks[track] + [t for t in titles if t not in tracks[track]]
        _write(path, tracks, now)
    proposal_path(path).unlink()
    return tracks


def age_warning(now, path=None):
    """A line to show when the list was last built or reviewed more than MAX_AGE_DAYS days ago, or has no date; else None."""
    try:
        reviewed = dt.date.fromisoformat(json.loads(_list(path).read_text(encoding="utf-8"))["reviewed"])
    except (OSError, ValueError, KeyError, TypeError):
        return (f"The title list was never built or reviewed with a model: run {COMMAND} build when there is no list, "
                f"and {COMMAND} review when there is one")
    days = (now.date() - reviewed).days
    return f"The title list is {days} days old: run {COMMAND} review" if days > MAX_AGE_DAYS else None


def _run(cmd, now, ask, path):
    if cmd == "review" and not _list(path).exists():
        raise ValueError(f"there is no title list to review: run {COMMAND} build first")
    if cmd == "accept" and not proposal_path(path).exists():
        raise ValueError(f"there is no proposal to apply: run {COMMAND} build or {COMMAND} review first")
    if cmd in ("build", "review"):
        first = cmd == "build" and not _list(path).exists()
        print(json.dumps((build if cmd == "build" else review)(ask, now, path), ensure_ascii=False, indent=2))
        print("The title list is written." if first else f"Read it, then run: {COMMAND} accept")
    elif cmd == "accept":
        accept(now, path)
        print("Applied.")
    else:
        print(age_warning(now, path) or "The title list is current.")


def main(argv, ask=model_ask, path=None):
    cmd = (argv + [""])[0]
    if cmd not in ("build", "review", "accept", "check"):
        sys.exit(__doc__)
    try:
        _run(cmd, dt.datetime.now(), ask, path)
        return 0
    except json.JSONDecodeError:
        problem = "the title list or the proposal is not a JSON file"
    except (model_call.ModelCallError, settings.SettingsError, ValueError) as error:
        problem = str(error)
    except (OSError, KeyError, TypeError, AttributeError) as error:  # the text of the error can hold a path: only its kind is printed
        problem = f"the title list or the proposal cannot be read or written ({type(error).__name__})"
    print(f"job_aliases: {problem}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
