#!/usr/bin/env python3
"""The other sources of the career: a profile on a network, a code account, a blog, articles, talks,
a website, a portfolio, an older CV, a reference letter, a project document.

The CV step of setup asks for them one time, and each command works after setup too.

  career_sources.py add KIND WHERE   save one source. KIND is a short name in small letters: linkedin,
                                     github, blog, article, talk, website, portfolio, cv, reference,
                                     project, other. WHERE is a link, or a file of the user: an export
                                     file, or a text that the user pasted and that is saved as a file.
  career_sources.py read N           print the text of source N, for the agent that reads it. A link is
                                     read with the page reader of a link, with no login. A file is read
                                     as text: a PDF, a DOCX, a text file, or a zip file of an export.
                                     Exit 1: the source is not read. The line names the cause and the
                                     one step of the user, and the source is kept as "not read".
  career_sources.py facts N          take the new facts of source N as JSON from stdin: the facts that
                                     the CV and the facts file do not have. They do not count yet.
  career_sources.py new              the screen: each new fact with its number, then each question
  career_sources.py confirm [N...]   after the one answer of the user: the new facts count. They go to
                                     the facts file, each with its origin. With no number: each new
                                     fact that contradicts nothing.
  career_sources.py choose N cv|source   the answer to a question: the CV is correct, or the source is
  career_sources.py drop N           the user does not want this fact
  career_sources.py list             each source with its state, and each confirmed fact for the portfolio

The facts of a source are one JSON list. Each entry: use ("cv": a role, a date, a result, a skill, a
certificate; "portfolio": a project, an article, a talk), text (the fact in the words of the source),
link (optional: the address of the project, the article or the talk), conflict (optional: the fact of
the CV that this fact contradicts, in the words of the CV).

Nothing is invented: a fact is in the words of its source. A fact that contradicts the CV is a question
for the user, and no command chooses for the user. The list is the file career-sources.json of the
personal folder: the portfolio and the positioning skill read it with `list`.
The outputs of `read`, `new` and `list` hold text of the user: they are for the screen of the user.

Test: python3 scripts/test_career_sources.py
"""
import json
import os
import re
import sys
import zipfile

sys.dont_write_bytecode = True
import settings  # noqa: E402

KIND = re.compile(r"[a-z][a-z0-9-]*")
USES = ("cv", "portfolio")
NOT_READ = "not read"
MOST = 40000  # the most characters of one source that `read` prints
STEP = ("The one step of the user: export it to a file, or paste its text, and give that file with `add`. "
        "No login and no other tool is used. Setup goes on.")
HEAD = ("# Facts and their origins\n\nEach line is one confirmed fact and the place it came from. The career itself is "
        "in `sections/`.\nThe contact data and the preferences are in `profile.json`.\n\n| Fact | Origin |\n|---|---|\n")


class CareerError(Exception):
    """A problem that the caller can fix. The text holds no value of the user."""


def _load():
    try:
        with open(settings.path("career-sources"), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"format": 1, "sources": [], "facts": []}


def _save(data):
    with open(settings.path("career-sources"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _is_link(where):
    return where.startswith(("http://", "https://"))


def _one(items, number, name):
    if not number.isdigit() or not 1 <= int(number) <= len(items):
        raise CareerError(f"the list has no {name} with this number: it has {len(items)}")
    return items[int(number) - 1]


def add(kind, where):
    if not KIND.fullmatch(kind):
        raise CareerError("the kind is a short name in small letters, for example: linkedin, github, blog, talk, other")
    if not _is_link(where):
        where = os.path.abspath(os.path.expanduser(settings.given(where)))
        if not os.path.isfile(where):
            raise CareerError("not a link and not a file: give a web address, or the path of a file of the user")
    data = _load()
    if not any(source["where"] == where for source in data["sources"]):
        data["sources"].append({"kind": kind, "where": where, "state": "added"})
        _save(data)
    return next(n for n, source in enumerate(data["sources"], 1) if source["where"] == where)


def _file_text(place):
    # An export of a network: one text file for each part of the profile. A DOCX file is a zip file too: it is read as a document.
    if place.lower().endswith(".zip") and zipfile.is_zipfile(place):
        with zipfile.ZipFile(place) as pack:
            names = [name for name in pack.namelist() if name.lower().endswith((".csv", ".txt", ".json", ".md"))]
            return "\n\n".join(f"{name}\n{pack.read(name).decode('utf-8', 'replace')}" for name in sorted(names))
    import setup_start  # here: only a file needs the readers of the CV step
    return setup_start._text(place)


def read(number, link=None):
    """The text of one source. CareerError with the cause and the one step when it is not read."""
    data = _load()
    source = _one(data["sources"], number, "source")
    try:
        if _is_link(source["where"]):
            import setup_limited
            text = (link or setup_limited.read_link)(source["where"])
        else:
            text = _file_text(source["where"])
        if not re.search(r"[^\W\d_]{3}", text or ""):
            raise ValueError("the source gives no text")
    except Exception as error:  # a login, a refusal, a file that is gone or of another type
        cause = str(error) if type(error).__name__ in ("Unread", "LeadError", "ValueError") else type(error).__name__
        source.update(state=NOT_READ, cause=cause)
        _save(data)
        raise CareerError(f"source {number} ({source['kind']}) is not read: {cause}. {STEP}") from None
    source.update(state="read")
    source.pop("cause", None)
    _save(data)
    return text[:MOST]


def facts(number, given):
    """Save the new facts of one source. They wait for the answer of the user. (new facts, questions)."""
    data = _load()
    _one(data["sources"], number, "source")
    if not isinstance(given, list):
        raise CareerError("the facts are one JSON list")
    made = []
    for n, item in enumerate(given, 1):
        if not isinstance(item, dict) or set(item) - {"use", "text", "link", "conflict"} or item.get("use") not in USES \
                or not all(isinstance(item.get(name, ""), str) for name in ("text", "link", "conflict")) \
                or not item.get("text", "").strip() or "\n" in item["text"]:
            raise CareerError(f"fact {n} does not have the form: use (cv or portfolio), text (one line), link, conflict")
        made.append({"source": int(number), "state": "new",
                     **{name: item[name].strip() for name in ("use", "text", "link", "conflict") if item.get(name, "").strip()}})
    # A second read of a source replaces its facts that still wait; a fact that the user answered stays.
    data["facts"] = [fact for fact in data["facts"] if fact["source"] != int(number) or fact["state"] != "new"] + made
    _save(data)
    return len([fact for fact in made if "conflict" not in fact]), len([fact for fact in made if "conflict" in fact])


def _shown(fact):
    """The text of a fact, with its address in brackets when it has one."""
    address = fact.get("link")
    return fact["text"] + (f" ({address})" if address else "")


def _origin(source):
    where = source["where"]
    return f"source: {source['kind']}, " + (where if _is_link(where) else f"`{os.path.basename(where)}`")


def new():
    """The screen: each new fact, then each question."""
    data = _load()
    waiting = [(n, fact) for n, fact in enumerate(data["facts"], 1) if fact["state"] == "new"]
    plain = [(n, fact) for n, fact in waiting if "conflict" not in fact]
    lines = [f"New facts that your CV does not have: {len(plain)}"]
    lines += [f"  {n}. [{fact['use']}] {_shown(fact)}"
              + f". From: {_origin(data['sources'][fact['source'] - 1])}" for n, fact in plain]
    if plain:
        lines.append("Do these facts count? (ok: all / the numbers that do not count)")
    for count, (n, fact) in enumerate([item for item in waiting if "conflict" in item[1]], 1):
        lines.append(f"Question {count}: fact {n}. Your CV says: {fact['conflict']}. "
                     f"The source ({data['sources'][fact['source'] - 1]['kind']}) says: {fact['text']}. "
                     "Which one is correct? (CV / source)")
    return lines


def _to_facts_file(rows):
    place = settings.path("facts")
    old = ""
    if os.path.exists(place):
        with open(place, encoding="utf-8") as f:
            old = f.read()
    with open(place, "w", encoding="utf-8") as f:
        f.write((old or HEAD) + ("" if not old or old.endswith("\n") else "\n")
                + "".join("| {} | {} |\n".format(*(part.replace("|", "\\|") for part in row)) for row in rows))


def confirm(numbers=()):
    """The new facts count: they go to the facts file with their origin. The count."""
    data = _load()
    chosen = [_one(data["facts"], number, "fact") for number in numbers] if numbers else \
        [fact for fact in data["facts"] if fact["state"] == "new" and "conflict" not in fact]
    if any("conflict" in fact for fact in chosen):
        raise CareerError("a fact that contradicts the CV is a question for the user: answer it with `choose N cv|source`")
    chosen = [fact for fact in chosen if fact["state"] == "new"]
    _to_facts_file([(_shown(fact),
                     _origin(data["sources"][fact["source"] - 1])) for fact in chosen])
    for fact in chosen:
        fact["state"] = "confirmed"
    _save(data)
    return len(chosen)


def choose(number, answer):
    """The answer of the user to one question. The lines for the screen."""
    data = _load()
    fact = _one(data["facts"], number, "fact")
    if "conflict" not in fact or fact["state"] != "new" or answer not in ("cv", "source"):
        raise CareerError("give the number of a fact that waits with a question, and the answer: cv or source")
    fact["state"] = "dropped" if answer == "cv" else "confirmed"
    old = fact.pop("conflict")
    if answer == "source":
        _to_facts_file([(fact["text"], _origin(data["sources"][fact["source"] - 1]) + ", chosen by the person")])
    _save(data)
    return ["saved: the CV is correct, and the fact of the source is dropped"] if answer == "cv" else \
        ["saved: the fact of the source counts, and it is in the facts file",
         f"The CV still holds the old fact: {old}. Change that line of the CV with the user."]


def listed():
    data = _load()
    lines = [f"{n}. {source['kind']}: {source['where']} ({source['state']}"
             + (f": {source['cause']}" if source.get("cause") else "") + ")" for n, source in enumerate(data["sources"], 1)]
    shown = [fact for fact in data["facts"] if fact["state"] == "confirmed" and fact["use"] == "portfolio"]
    return (lines or ["no source is saved"]) + [f"portfolio: {_shown(fact)}"
                                                for fact in shown]


def main(args):
    command, rest = (args[0], args[1:]) if args else ("", [])
    try:
        if command == "add" and len(rest) == 2:
            print(f"saved: source {add(*rest)}. Read it: python3 scripts/career_sources.py read {add(*rest)}")
        elif command == "read" and len(rest) == 1:
            print(read(rest[0]))
        elif command == "facts" and len(rest) == 1:
            try:
                given = json.load(sys.stdin)
            except ValueError:
                raise CareerError("the facts are one JSON list on the standard input") from None
            plain, questions = facts(rest[0], given)
            print(f"saved, not counted yet: {plain} new facts, {questions} questions. Show them: python3 scripts/career_sources.py new")
        elif command == "new" and not rest:
            print("\n".join(new()))
        elif command == "confirm":
            print(f"confirmed: {confirm(rest)} facts are in the facts file, each with its origin")
        elif command == "choose" and len(rest) == 2:
            print("\n".join(choose(*rest)))
        elif command == "drop" and len(rest) == 1:
            data = _load()
            fact = _one(data["facts"], rest[0], "fact")
            if fact["state"] != "new":  # a confirmed fact is in the facts file: the user changes it there
                raise CareerError("only a fact that still waits can be dropped: this one has an answer already")
            fact["state"] = "dropped"
            _save(data)
            print("dropped")
        elif command == "list" and not rest:
            print("\n".join(listed()))
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (CareerError, settings.SettingsError) as error:
        print(f"career_sources: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
