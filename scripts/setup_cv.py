#!/usr/bin/env python3
"""The CV step of setup: from one read of the CV file to the profile, the facts and a compiled CV.

Commands:
  setup_cv.py text FILE              print the text of the CV file: a PDF, a DOCX or text
  setup_cv.py read                   take the read of the CV as JSON from stdin, and save it as the draft
  setup_cv.py flagged                each flagged fact that has no answer yet: its number and its flag. Then the
                                     count of years that the dates of the jobs give, for a question about such a count
  setup_cv.py answer ID --keep       the user says that the fact is correct as it is
  setup_cv.py answer ID --drop       the user removes the fact
  setup_cv.py answer ID TEXT         the user gives the new text of a line
  setup_cv.py answer ID FIELD TEXT   the user gives a new title, where or dates of a job or a training
  setup_cv.py skip                   the user says "keep all as they are": each flagged fact stays as the CV has it
  setup_cv.py open                   open the compiled CV for the user, and print its place in the form that the
                                     system of the user opens (on WSL: the path of Windows)
  setup_cv.py add ID TEXT            a new line for a job or a training, said by the user
  setup_cv.py fact PLACE TEXT [--line L] [--over]  after the CV step: one fact that the user says. PLACE is SECTION (a file name
                                     of sections with no ending, for a section with one list) or SECTION.N (job N of
                                     that section). It writes the line into the section, the fact into the facts file
                                     with the origin "said by the user" and the day, compiles the CV, and marks and
                                     names each step that repeats. --line L: the user changes a fact. The text takes
                                     the place of line L of that list, and of the row of the facts file that holds
                                     the words of the old line. --over: after the "ok" for an edited file
  setup_cv.py contact [--over]       after the one approval: the contact data and the languages go to the profile
  setup_cv.py identity [--over]      make identity.tex from the profile again, after a changed value
  setup_cv.py line FIELD [VALUE]     save one value of the contact data, or remove the field with no value,
                                     and make identity.tex again. FIELD: a name of `person` below, or tagline
  setup_cv.py write [--over]         write the facts, the sections and the CV file. --over: after the "ok" for an edited file
  setup_cv.py restyle [--over]       for the sections of an older setup: give each job the role heading, a bold
                                     first word of each line and the space after its list. Then run `compile`
  setup_cv.py compile                compile the CV twice and check it. Its last line counts the lines of the CV
                                     file that the compiled CV does not hold
  setup_cv.py missing                print each such line: the compiled CV holds at most half of its words. A line
                                     that was left out on purpose (sensitive data, a street) is in the list too
  setup_cv.py accept                 the user accepts the compiled CV
  setup_cv.py documents              each file of the documents folder, and if the list says what it is. The CV
                                     file that setup read is not in it: it needs no label
  setup_cv.py document NAME KIND LABEL  after the approval of the list: what the file is, as an entry of scripts/documents.py
  setup_cv.py check                  the problems of the step. Exit 0: the profile of the step passes, and the day is saved
  setup_cv.py parts                  after a restart: each part of the step that is saved, and the part to go on with

The read is one JSON object:
  origin     the name of the CV file in the documents folder. With none, the person gave the text
  person     name, email, phone, street, postcode, city: each as the CV writes it. Three web
             addresses are optional fields: linkedin, github, website. The field `extra` is optional
             too: a list with the remaining contact lines that the CV prints. The field `country_name`
             is optional: the country as the header of the CV writes it after the city. With none, the
             header shows the name that the pack of the country gives (its value `header_country`, the
             name in the language of the documents, or the first of its `country_names`), and `read`
             prints that name for the contact screen. With no such pack, `read` prints one question.
             For the answer "leave it out", run `line country_name` with no value after `contact`: then
             no document and no form gets a country, also when a pack of the country comes later
  tagline    one line below the name, only when the CV has one. The profile keeps it as the
             default, and an application can print another line
  languages  one object: the name of each language, and its level as the value
  sections   a list. Each: name (a file name of sections: summary, differentiators, experience,
             education, skills, languages, certifications, volunteering), heading (as the CV writes it), plain (true: a paragraph,
             not a list), entries. Each entry: title, where, dates, flag, lines. A line is a text, or
             text, flag and tag. In the text of a line, two signs ** before and after a part make it
             bold: the action at the start, and the result or the number. A line of a job with no such
             mark gets a bold first word. A tag is one of TAGS: the kind of work that the line shows.
             The line with the tag "always include" is the main result of its job
  sensitive  a list. Each: kind (one of KINDS) and text (the value as the CV writes it)

A flag is one of FLAGS: "unclear" (the CV can be read in two ways) or "inferred" (the CV does not say
the fact, and the read concluded it). A line with no number is no flagged fact: it is taken as the CV has it.
A count of years that the CV states and that differs by more than one year from the count that the dates
of its jobs give is "unclear": the line conflicts with the dates.
A read of another form is refused, and the message names the first wrong part: a field, or the number
of a section, an entry or a line. A field that this form does not name is refused too, at each level
of the read: its value would be lost with no word.

One full read, with invented values:
  {"origin": "lebenslauf.pdf",
   "person": {"name": "Max Mustermann", "email": "max.mustermann@mustermann.example", "phone": "+49 176 04069001",
              "street": "Musterstraße 12", "postcode": "12345", "city": "Musterstadt",
              "linkedin": "linkedin.com/in/max-mustermann-example", "extra": ["Führerschein: Klasse B"]},
   "tagline": "Zwölf Jahre Erfahrung in Lager und Versand",
   "languages": {"Deutsch": "Muttersprache", "Englisch": "gut"},
   "sections": [
     {"name": "summary", "heading": "Profil", "plain": true,
      "entries": [{"lines": ["Führung eines Teams im Schichtbetrieb, Bestandsführung und Arbeitssicherheit."]}]},
     {"name": "experience", "heading": "Berufserfahrung",
      "entries": [{"title": "Lagerleiter", "where": "Musterlager GmbH, Musterstadt", "dates": "seit 2019",
                   "lines": [{"text": "**Leitung** des Lagers mit **25 Mitarbeitenden**", "tag": "always include"},
                             {"text": "**Weniger** Fehler in der Kommissionierung", "tag": "tactical", "flag": "unclear"},
                             "Schichtplanung und Unterweisungen"]}]},
     {"name": "languages", "heading": "Sprachen", "entries": [{"lines": ["Deutsch: Muttersprache", "Englisch: gut"]}]}],
   "sensitive": [{"kind": "nationality", "text": "deutsch"}]}

One example of each command that takes an ID or a PLACE, for that read:
  setup_cv.py answer 2.1.2 --keep
  setup_cv.py answer 2.1.2 "**Weniger** Fehler durch Kontrolle mit Scanner"
  setup_cv.py answer 2.1 dates "2019 bis 2024"
  setup_cv.py add 2.1 "**Einführung** fester Lagerplätze"
  setup_cv.py fact experience.1 "**Einarbeitung** neuer Mitarbeitender"
  setup_cv.py line city "Musterstadt"
  setup_cv.py line website                       (no value: the field is removed)
  setup_cv.py line country_name                  (no value: no document and no form gets a country)

Sensitive data is listed, not saved: the draft keeps the kinds only. A line of the read that holds a
sensitive value is left out, and a field that holds one stops the read. The languages are not
compared: the name of a language is not sensitive. The CV file itself is a file of the user: this
tool does not change it.

The number of a fact is its place in the saved read, where a line that was left out has no number: 2.1 is entry 1 of section 2, and 2.1.3 is its line 3.
A removed fact keeps its number. The output names numbers, flags, kinds and files. It holds no text
of a fact. Three commands print more: `text` prints the text of the CV file, `missing` prints lines of it, and
`documents` prints file names. They are for the screen of the user.

A language of `languages` goes to the profile. The CV prints a language only when a line of a section holds
its name: for each language that no line holds, `read` adds one line to the section `languages`, or to the
section `skills` when the read has no such section. With neither of the two, the read is refused.

Test: python3 scripts/test_setup_cv.py
"""
import contextlib
import datetime
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata

sys.dont_write_bytecode = True
import documents as document_list  # noqa: E402
import job_flags  # noqa: E402
import latex_build  # noqa: E402
import settings  # noqa: E402
import setup_computer  # noqa: E402
import setup_start  # noqa: E402
import setup_state  # noqa: E402

FLAGS = ("unclear", "inferred")  # the rule that decides a flag: the CV can be read in two ways, or the read concluded the fact
KINDS = ("gender", "disability status", "health", "date of birth", "nationality", "marital status",
         "religion", "criminal record", "current or past salary")
PERSON = ("name", "tagline", "street", "postcode", "city", "phone", "email",
          "linkedin", "github", "website", "extra", "country_name")  # the order of identity.tex
WEB = PERSON[7:10]  # three web addresses: the CV prints the brief form, and a click opens the full one
MORE = PERSON[10]  # the remaining contact lines, as a list
LAND = PERSON[11]  # the name of the country, as the header prints it after the city
LINK_SIGNS = {"%": "\\%", "#": "\\#", "&": "\\&", "_": "\\_", "~": "\\~"}  # LaTeX takes these for commands
ENTRY_FIELDS = ("title", "where", "dates")
# The tag of a line of a job says what kind of work the line shows. A line with the first tag is the main
# result of its job: it stays in each tailored CV.
TAGS = ("always include", "strategic", "tactical", "people", "technical", "domain")
JOBS = "experience"  # the section of the jobs: each entry with a title has the role heading
MARKS = re.compile(r"\*\*(.+?)\*\*")  # in the read, two of these marks stand around a bold part of a line
GAP = "\\vspace{0.3em}"  # the space after the list of a job
OLD_ROLE = re.compile(r"(?m)^\\textbf\{([^{}]*)\}(?:, (.*?))?(?: \\hfill ([^\\\n]*))?$")  # a job as an older setup wrote it
READ_FIELDS = ("origin", "person", "tagline", "languages", "sections", "sensitive")  # the fields of a read
SECTION_FIELDS = ("name", "heading", "plain", "entries")
SAID = "said by the person in setup"  # another work writes another origin: its rows stay in the facts file
SAID_LATER = "said by the user"  # the origin of a fact of the command `fact`: its day follows
FROM_CV = "CV file"
NO_LIMIT = "999"  # the page limit until the region step gives one
IDENTITY_HEAD = "% The name and the contact data of the person. Each document reads them from here.\n"
FACTS_HEAD = """# Facts and their origins

Each line is one confirmed fact and the place it came from. The career itself is in `sections/`.
The contact data and the preferences are in `profile.json`.

| Fact | Origin |
|---|---|
"""
CV_FILE = """% The CV that setup made. scripts/setup_cv.py writes this file: never edit it by hand.
\\documentclass[11pt]{article}
\\usepackage{cvstyle_v2}

\\begin{document}

\\cvheader

SECTIONS
\\csname cvclosing\\endcsname
\\end{document}
"""


class CvError(Exception):
    """A problem of the CV step. The text never holds a value of the user."""


def _line(value):
    """One line of text with single spaces. ValueError for another value."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError
    return " ".join(value.split())


def _holds(text, value):
    """True when the text holds the value as whole words. Capital letters do not count."""
    text, value = (unicodedata.normalize("NFKC", part).casefold() for part in (text, value))
    return bool(re.search(r"(?<!\w)" + re.escape(value) + r"(?!\w)", text))


def _relative(name):
    return os.path.relpath(settings.path(name), settings.path("my"))


# ---------- the draft ----------

def _draft():
    place = settings.path("cv-read")
    if not os.path.exists(place):
        raise CvError("no read of the CV is saved: run `read` first")
    try:
        with open(place, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        raise CvError("the saved read of the CV cannot be read: run `read` again") from None


def _save(draft, part):
    with open(settings.path("cv-read"), "w", encoding="utf-8") as f:
        json.dump(draft, f, ensure_ascii=False, indent=2)
        f.write("\n")
    _record(part, _relative("cv-read"))


def _record(part, *paths):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        failed = setup_state.main(["record", part, *paths])
    if failed:
        raise CvError("the record failed: the repo of the personal folder refused it")


def _facts(draft, live=True):
    """Each fact as (number, the fact, True for an entry). live: without the removed ones."""
    for s, section in enumerate(draft["sections"], 1):
        for e, entry in enumerate(section["entries"], 1):
            if live and entry.get("dropped"):
                continue
            if entry.get("title"):
                yield f"{s}.{e}", entry, True
            for number, line in enumerate(entry["lines"], 1):
                if not (live and line.get("dropped")):
                    yield f"{s}.{e}.{number}", line, False


def flagged(draft):
    return [(number, fact["flag"]) for number, fact, _ in _facts(draft) if fact.get("flag") in FLAGS]


YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")
# An end year of two digits, such as "2012-14" or "2012/14".
SHORT_END = re.compile(r"((?:19|20)(\d\d))\s*[-–—/]\s*(\d\d)\s*$")
# The dates of a job with one year that has no end yet: a dash after the year with no number behind it, or a word such as
# "since" or "today".
NO_END = re.compile(r"(?:19|20)\d{2}\s*[-–—](?!\s*\d)|\b(?:since|from|seit|ab|dal|desde|depuis|sinds|sedan|siden|"
                    r"today|present|now|current|ongoing|heute|aktuell|laufend|oggi|presente|hoy|actualidad|hoje|atual|"
                    r"aujourd|présent|heden|nu|nuvarande)\b", re.I)


def _years(text):
    """The years of the dates of one job. A text such as "2012-14" gives two years."""
    years, short = [int(year) for year in YEAR.findall(text)], SHORT_END.search(text)
    if len(years) == 1 and short and int(short[3]) > int(short[2]):
        years.append(int(short[1]) - int(short[2]) + int(short[3]))
    return years


def job_years(draft, today=None):
    """(the first year, the last year or "today", the count) of the jobs of the read, or None with no year. A year of a
    training is not in it. The tool counts, so that no session works out a number for the question about a count of years."""
    dates = [entry.get("dates") or "" for section in draft["sections"] if section["name"] == JOBS
             for entry in section["entries"] if not entry.get("dropped")]
    years = [int(year) for text in dates for year in _years(text)]
    if not years:
        return None
    going = any(len(_years(text)) == 1 and NO_END.search(text) for text in dates)
    last = (today or datetime.date.today()).year if going else max(years)
    return min(years), "today" if going else last, last - min(years)


def _fact(draft, number, entry):
    """The fact with the number. A number of two parts names an entry, also one with no title."""
    parts = number.split(".")
    try:
        s, e, *rest = (int(part) - 1 for part in parts)
        if min(s, e, *rest) < 0 or len(parts) not in (2, 3) or (len(parts) == 2) != entry:
            raise ValueError
        found = draft["sections"][s]["entries"][e]
        return found["lines"][rest[0]] if rest else found
    except (ValueError, IndexError):
        raise CvError("no fact of this kind has this number: run `flagged`") from None


# ---------- read ----------

def _wrong(part):
    """The refusal of a read. The part is a field or a number of the read, never a value of it."""
    return ValueError(part)


def _text(value, part):
    try:
        return _line(value)
    except ValueError:
        raise _wrong(f"{part} is not a text, or it is empty") from None


def _known(item, allowed, part):
    """Refuse a field that this tool does not know: its value would be lost with no word. The message
    names the fields of the form, and not the field of the read, which can be a value."""
    if not set(item) <= set(allowed):
        raise _wrong(f"{part} holds a field that is not one of: " + ", ".join(allowed))


def _flag(item, part, default=""):
    flag = item.get("flag", default)
    if flag not in ("", *FLAGS):
        raise _wrong(f"the flag of {part} is not one of: " + ", ".join(FLAGS))
    return {"flag": flag} if flag else {}


def _entry(entry, number):
    part = f"entry {number}"
    if not isinstance(entry, dict) or not isinstance(entry.get("lines", []), list):
        raise _wrong(f"{part} is not an object with a list `lines`")
    _known(entry, (*ENTRY_FIELDS, "flag", "lines"), part)
    found = {name: _text(entry[name], f"{name} of {part}") for name in ENTRY_FIELDS if entry.get(name)}
    found.update(_flag(entry, part))
    if "flag" in found and "title" not in found:
        raise _wrong(f"{part} has a flag and no title: only a job or a training with a title is a fact of its own")
    found["lines"] = []
    for n, line in enumerate(entry.get("lines", []), 1):
        line = {"text": line} if isinstance(line, str) else line
        if not isinstance(line, dict):
            raise _wrong(f"line {number}.{n} is not a text and not an object with `text`")
        _known(line, ("text", "flag", "tag"), f"line {number}.{n}")
        text = _text(line.get("text"), f"line {number}.{n}")
        tag = line.get("tag", "")
        if tag not in ("", *TAGS):
            raise _wrong(f"the tag of line {number}.{n} is not one of: " + ", ".join(TAGS))
        found["lines"].append({"text": text, **({"tag": tag} if tag else {}), **_flag(line, f"line {number}.{n}")})
    return found


def _person(field, value):
    """The checked value for a field of `person`: plain text, a web address, or the list `extra`."""
    part = f"person.{field}"
    if field == MORE:
        if not isinstance(value, list):
            raise _wrong(f"{part} must be a list")
        return [_text(text, f"an entry in {part}") for text in value]
    text = _text(value, part)
    if field in WEB:
        try:
            return settings._checked("address", text)
        except ValueError:
            raise _wrong(f"{part} must be a web address, for example example.org/page") from None
    return text


def _checked(data):
    """The read in its saved form, with the sensitive values in a second list. ValueError: not the form;
    its text names the wrong part."""
    if not isinstance(data, dict) or not isinstance(data.get("sections"), list):
        raise _wrong("the read is not one object with a list `sections`")
    _known(data, READ_FIELDS, "the read")
    person, languages = data.get("person", {}), data.get("languages", {})
    sensitive = data.get("sensitive", [])
    for name, part, kind in (("person", person, dict), ("languages", languages, dict), ("sensitive", sensitive, list)):
        if not isinstance(part, kind):
            raise _wrong(f"`{name}` is not {'one object' if kind is dict else 'a list'}")
    _known(person, [name for name in PERSON if name != "tagline"], "`person`")
    draft = {"format": settings.FORMAT, "origin": "", "sections": [],
             "person": {name: _person(name, value) for name, value in person.items() if value},
             "languages": {_text(name, "the name of a language"): _text(level, "the level of a language")
                           for name, level in languages.items()}}
    if data.get("tagline"):
        draft["person"]["tagline"] = _text(data["tagline"], "`tagline`")
    if data.get("origin"):
        draft["origin"] = _text(data["origin"], "`origin`")
        if os.path.basename(draft["origin"]) != draft["origin"]:
            raise _wrong("`origin` is not the name of a file: it holds a folder")
    names = []
    for s, section in enumerate(data["sections"], 1):
        if not isinstance(section, dict) or not isinstance(section.get("entries"), list):
            raise _wrong(f"section {s} is not an object with a list `entries`")
        _known(section, SECTION_FIELDS, f"section {s}")
        name = section.get("name")
        if not isinstance(name, str) or not latex_build.WORD.fullmatch(name) or name in names:
            raise _wrong(f"the name of section {s} is not a file name of small letters, or a section before it has the same name")
        names.append(name)
        draft["sections"].append({"name": name, "heading": _text(section.get("heading"), f"the heading of section {s}"),
                                  "plain": section.get("plain") is True,
                                  "entries": [_entry(entry, f"{s}.{e}") for e, entry in enumerate(section["entries"], 1)]})
    values = []
    for n, item in enumerate(sensitive, 1):
        if not isinstance(item, dict) or item.get("kind") not in KINDS:
            raise _wrong(f"the kind of entry {n} of `sensitive` is not one of: " + ", ".join(KINDS))
        _known(item, ("kind", "text"), f"entry {n} of `sensitive`")
        values.append((item["kind"], _text(item.get("text"), f"the text of entry {n} of `sensitive`")))
    return draft, values


def read(data):
    """Save the read as the draft, with no sensitive value in it. It gives the lines of the report."""
    setup_start._guarded()
    try:
        draft, sensitive = _checked(data)
    except ValueError as error:
        raise CvError(f"the read does not have the form that the head of this tool names: {error}") from None
    except (AttributeError, TypeError):
        raise CvError("the read does not have the form that the head of this tool names") from None
    if draft["origin"] and not os.path.isfile(os.path.join(settings.path("documents"), draft["origin"])):
        raise CvError("the origin is not a file of the documents folder")
    fields = []
    for name, value in draft["person"].items():
        fields += [(f"person.{name}", text) for text in (value if isinstance(value, list) else [value])]
    for s, section in enumerate(draft["sections"], 1):
        fields.append((f"the heading of section {s}", section["heading"]))
        fields += [(f"{name} of entry {s}.{e}", entry[name]) for e, entry in enumerate(section["entries"], 1)
                   for name in ENTRY_FIELDS if name in entry]
    left_out = []
    for kind, value in sensitive:
        for name, text in fields:
            if _holds(text, value):
                raise CvError(f"{name} holds data of the kind {kind}: take it out of the read")
        for s, section in enumerate(draft["sections"], 1):
            for e, entry in enumerate(section["entries"], 1):
                kept = [line for line in entry["lines"] if not _holds(line["text"].replace("**", ""), value)]
                if len(kept) < len(entry["lines"]):
                    left_out.append(f"left out: lines of entry {s}.{e}: {len(entry['lines']) - len(kept)}, kind {kind}")
                    entry["lines"] = kept
    draft["sensitive"] = sorted({kind for kind, _ in sensitive})
    # The CV prints a language only when a section holds it: a language of `languages` that no line holds gets one.
    lines = [line["text"] for section in draft["sections"] for entry in section["entries"] for line in entry["lines"]]
    lost = [name for name in draft["languages"] if not any(_holds(text, name) for text in lines)]
    if lost:
        names = [section["name"] for section in draft["sections"]]
        place = next((names.index(name) for name in ("languages", "skills") if name in names), None)
        if place is None:
            raise CvError("the read has languages, and no section `languages` and no section `skills` that prints them: "
                          "give the read again with one of the two, with the heading that the CV has for it")
        draft["sections"][place]["entries"].append(
            {"lines": [{"text": " ".join(f"{name}: {draft['languages'][name]}." for name in lost)}]})
        left_out.append(f"added: one line with the languages to section {place + 1}: no section of the read held them")
    _save(draft, "the read of the CV")
    flags = flagged(draft)
    if LAND not in draft["person"] and _country_name():  # the name of a pack is no value of the user
        left_out.append(f"the header prints the country as the pack names it: {_country_name()}")
    elif _country_question(draft["person"]):
        left_out.append(f'ask the user with the contact data: "{_country_question(draft["person"])}"')
    return [f"saved: {len(draft['sections'])} sections, {sum(1 for _ in _facts(draft))} facts, {len(flags)} flagged",
            *left_out,
            *(f"sensitive, listed and not saved: {kind}" for kind in draft["sensitive"]),
            *(f"{number}: {flag}" for number, flag in flags)]


# ---------- the answers ----------

def answer(number, *words):
    """One answer of the user to one fact."""
    setup_start._guarded()
    draft = _draft()
    entry = number.count(".") == 1
    fact = _fact(draft, number, entry)
    try:
        if words in (("--keep",), ("--drop",)):
            if words == ("--drop",):
                fact["dropped"] = True
        elif entry and len(words) == 2 and words[0] in ENTRY_FIELDS:
            fact[words[0]] = _line(words[1])
            fact["origin"] = SAID
        elif not entry and len(words) == 1:
            fact["text"] = _line(words[0])
            fact["origin"] = SAID
        else:
            raise ValueError
    except ValueError:
        raise CvError("not an answer: --keep, --drop, a text for a line, or a field and a text for an entry") from None
    fact.pop("flag", None)
    _save(draft, "an answer to a fact of the CV")
    return len(flagged(draft))


def skip():
    """The user says "keep all as they are", one time: each flagged fact keeps its text and loses the flag."""
    setup_start._guarded()
    draft = _draft()
    found = [fact for _, fact, _ in _facts(draft) if fact.get("flag")]
    for fact in found:
        del fact["flag"]
    _save(draft, "each flagged fact of the CV stays as it is")
    return len(found)


def shown_place(path):
    """The path of a file in the form that the system of the user opens: on WSL the path of Windows."""
    if setup_computer._system() == "wsl" and shutil.which("wslpath"):  # a program of Windows needs the Windows form
        done = subprocess.run(["wslpath", "-w", path], capture_output=True, text=True)
        return done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else path
    return path


def show():
    """Open the compiled CV for the user. It gives the lines of the screen: the place of the PDF in the form
    that the system of the user opens, and if a program opened it."""
    pdf = _pdf()
    if not os.path.exists(pdf):
        raise CvError("no compiled CV is there: run `compile` first")
    system, place = setup_computer._system(), shown_place(pdf)
    lines = [f"the CV: {place}"]
    # On WSL the browser of Windows shows a PDF, also when Windows has no program for PDF files.
    for program in {"wsl": (["cmd.exe", "/c", "start", "", place], ["wslview", pdf]), "macos": (["open", pdf],)}.get(system, (["xdg-open", pdf],)):
        if shutil.which(program[0]):
            try:
                if subprocess.run(program, capture_output=True, timeout=30, cwd=os.path.dirname(pdf)).returncode == 0:
                    return lines + [f"opened with {program[0]}"]
            except (OSError, subprocess.SubprocessError):
                pass
    return lines + ["not opened: no program of this computer opened the file. Say the place above to the user: the user opens it."]


def add(number, text):
    setup_start._guarded()
    draft = _draft()
    entry = _fact(draft, number, True)
    if entry.get("dropped"):
        raise CvError("this job or training is removed: it takes no new line")
    try:
        entry["lines"].append({"text": _line(text), "origin": SAID})
    except ValueError:
        raise CvError("the new line has no text") from None
    _save(draft, "a new line of the CV")
    return f"{number}.{len(entry['lines'])}"


ITEM = re.compile(r"(?m)^(\s*\\item )(.*)$")
NO_OLD_ROW = ("no row of the facts file holds the words of the old line: the new fact is a new row. Read facts.md with the "
              "user when a row of it says the old fact in other words")


def fact(place, text, over=False, line=None):
    """After the CV step: one fact that the user says goes to its section, to the facts file with its
    origin and its day, and to the compiled CV. line: the fact takes the place of this line of the list, and
    of the row of the facts file that holds the words of that line. It gives the lines of the screen, with
    no text of a fact."""
    setup_start._guarded()
    if os.path.exists(settings.path("cv-read")):
        raise CvError("the CV is not accepted yet: run `add` for a new line, then `write` and `compile`")
    name, _, job = place.partition(".")
    path = os.path.join(_relative("sections"), name + ".tex")
    try:
        new = _line(text)
        if not latex_build.WORD.fullmatch(name) or (job and int(job) < 1):
            raise ValueError
        with open(os.path.join(settings.path("my"), path), encoding="utf-8") as f:
            jobs = f.read().split("\\cvrole")
        # A section with jobs takes the fact in the list of one job. Another section has one list.
        part = int(job) if job else 0
        if not job and len(jobs) > 1:
            raise ValueError
        old = None
        if line is None:
            end = jobs[part].rindex("\\end{itemize}")
            jobs[part] = jobs[part][:end] + "  \\item " + _bold(new, bool(job)) + "\n" + jobs[part][end:]
        else:
            found = list(ITEM.finditer(jobs[part]))[int(line) - 1] if int(line) > 0 else None
            old = re.sub(r"\\textbf\{(.*?)\}", r"\1", found.group(2)).strip()
            jobs[part] = jobs[part][:found.start(2)] + _bold(new, bool(job)) + jobs[part][found.end():]
    except (ValueError, IndexError, TypeError, AttributeError, OSError):
        raise CvError("the place of a fact is SECTION for a section with one list, or SECTION.N for job N of a section: "
                      "SECTION is the name of a file of sections with no ending, and the fact is one line of text. "
                      "--line L names line L of that list: the fact takes its place") from None
    with open(settings.path("facts"), encoding="utf-8") as f:
        facts = f.read()
    row = "| %s | %s, %s |\n" % (new.replace("**", "").replace("|", "\\|"), SAID_LATER, datetime.date.today().isoformat())
    rows = facts.splitlines(keepends=True)
    same = [n for n, one in enumerate(rows) if old is not None and len(re.split(r"(?<!\\)\|", one)) == 4
            and latex_build.escape(re.split(r"(?<!\\)\|", one)[1].strip().replace("\\|", "|")) == old]
    if same:
        rows[same[0]] = row
        facts = "".join(rows)
    else:
        facts += ("" if facts.endswith("\n") else "\n") + row
    _write({path: "\\cvrole".join(jobs), _relative("facts"): facts}, "a fact that the user said", over)
    pages, _ = compile_cv()
    lines = [f"written: {path}, {_relative('facts')}", f"passed: {_relative('cv')[:-4]}.pdf in the personal folder, pages: {pages}"]
    lines += [NO_OLD_ROW] if old is not None and not same else []
    names = setup_state.repeats("cv")
    for step in names:
        settings.set(f"setup-state.steps.{step}", setup_state.REPEAT)
    _record("the steps that repeat after a new fact")
    return lines + ([f"{setup_state.REPEAT}: {', '.join(names)}. {setup_state.TELL}"] if names else [])


# ---------- the files ----------

def _edited(paths):
    """The named files of the personal folder that the user changed since the last record."""
    there = [path for path in paths if os.path.exists(os.path.join(settings.path("my"), path))]
    if not there:
        return []
    done = setup_state._git("status", "--porcelain", "--", *there)
    if done.returncode:
        raise CvError("the repo of the personal folder gave no answer: no file is written")
    return [line[3:] for line in done.stdout.splitlines()]


def _write(files, part, over=False, remove=()):
    """Write each file (path below the personal folder, text), remove the named ones, and record the part."""
    setup_start._guarded()
    edited = [] if over else _edited([*files, *remove])
    if edited:
        raise CvError("edited since the last record, not written: " + ", ".join(edited) + ". Show the difference with "
                      "`python3 scripts/setup_state.py edited FILE`, and write only after the ok of the user: --over")
    for path, text in files.items():
        place = os.path.join(settings.path("my"), path)
        os.makedirs(os.path.dirname(place), exist_ok=True)
        with open(place, "w", encoding="utf-8") as f:
            f.write(text)
    for path in remove:
        os.remove(os.path.join(settings.path("my"), path))
        setup_state._git("rm", "--quiet", "--cached", "--ignore-unmatch", "--", path)
    _record(part, *files)


def web_forms(value):
    """Two forms for one web address: (brief, with no https:// and no www.; full, with https://)."""
    brief = re.sub(r"^(?:https?://)?(?:www\.)?", "", value).rstrip("/")
    return brief, value if re.match(r"https?://", value) else "https://" + value


def identity_text():
    """The text of identity.tex, made from the profile. For a web address, identity.tex gets both forms."""
    lines = []
    for name in PERSON:
        try:
            value = settings.get(f"profile.person.{name}")
        except settings.SettingsError:
            if name == "name":
                raise
            value = country_name() if name == LAND else None
            if not value:
                continue
        kind = "address" if name in WEB else "list" if name == MORE else "text"
        try:
            value = settings._checked(kind, value)
        except ValueError:  # somebody edited profile.json
            raise CvError(f"invalid: profile.person.{name}. Save it again with `settings.py set`") from None
        if name in WEB:
            brief, full = web_forms(value)
            lines.append("\\newcommand{\\person%s}{%s}\n" % (name, latex_build.escape(brief)))
            name, value = name + "url", "".join(LINK_SIGNS.get(c, c) for c in full)
        elif name == MORE:
            value = "\\\\".join(map(latex_build.escape, value))
        else:
            value = latex_build.escape(value)
        lines.append("\\newcommand{\\person%s}{%s}\n" % ("country" if name == LAND else name, value))
    return IDENTITY_HEAD + "".join(lines)


def _optional(field):
    """One optional value of the contact data. None: the profile holds none."""
    try:
        return settings.get(f"profile.person.{field}")
    except settings.SettingsError:
        return None


def country_name():
    """The name of the country of the address, for the header and for a form. None: the user gave none."""
    return _optional(LAND) or _country_name()


def _country_name():
    """The name of the country of the address from a pack of this one country: the contact screen shows it, and the user
    approves it. None: no such pack, or the user gave no country and wants none."""
    if _optional("print_country") == "off":
        return None
    try:
        pack, country = _region()[0], settings.get("profile.person.country")
    except settings.SettingsError:
        return None
    names = [latex_build._region(pack, "header_country", None), *latex_build._region(pack, "country_names", [])]
    names = [name for name in names if name]  # the name in the language of the documents comes first
    return names[0] if names and latex_build._region(pack, "countries", []) == [country] else None


def _country_question(person):
    """The one question about the country of the address, or None: the read names no country, or it names another
    country than the one of the search. A name that the system does not know gives no question."""
    if "city" not in person:  # the header prints the country after the city only
        return None
    if LAND not in person:
        return ("In which country is your address? The header of your CV and of your letters prints it after the city. "
                "(its name / leave it out)")
    words, search = job_flags._shipped("country_words"), settings.get("profile.person.country")
    codes = {code for code, names in words.items() if person[LAND].casefold() in map(str.casefold, names)}
    if not codes or search in codes:
        return None
    return (f"Your address is in {person[LAND]}, and you look for work in {words.get(search, [search])[0]}. "
            f"Does the header print {person[LAND]}? (yes / another country / leave it out)")


def identity(over=False):
    _write({_relative("identity"): identity_text()}, "identity.tex, made from the profile", over)


def line(field, value=None):
    """After the contact data is approved: one value of it changes, or goes with no value, and identity.tex follows."""
    setup_start._guarded()
    if field not in PERSON or (value is None and field == "name"):
        raise CvError("a line of the contact data is one of: " + ", ".join(PERSON) + ". The name cannot go")
    edited = _edited([_relative("identity")])  # the check comes before the profile changes: the two never differ
    if edited:
        raise CvError("edited since the last record, not written: " + ", ".join(edited) + ". Show the difference with "
                      "`python3 scripts/setup_state.py edited FILE`. The profile did not change. After the ok of the "
                      "user: `python3 scripts/setup_cv.py identity --over`, then this command again")
    if value is None:
        settings.clear(f"profile.person.{field}")
    else:
        settings.set(f"profile.person.{field}", value)
    if field == LAND:  # with no country of the user, the name of a pack does not take its place
        settings.set("profile.person.print_country", "off" if value is None else "on")
    identity()


def contact(over=False):
    """After the approval of the user: the contact data and the languages of the draft go to the profile."""
    setup_start._guarded()
    draft = _draft()
    missing = [name for name in ("name", "email") if name not in draft["person"]]
    if missing:
        raise CvError("the read has no " + " and no ".join(missing) + ": ask the user, and give the read again")
    for name, value in draft["person"].items():
        settings.set(f"profile.person.{name}", value)
    if not country_name():  # the user gave no country: a pack that comes later adds none
        settings.set("profile.person.print_country", "off")
    for name, level in draft["languages"].items():
        settings.set(f"profile.languages.{name}", level)
    identity(over)


def _region():
    """The pack of the user. With none yet: a stand-in, the shipped pack of the country or the defaults."""
    try:
        return settings.get("profile.regions")[0], "the pack of the user"
    except (settings.SettingsError, IndexError, TypeError):
        pass
    country = settings.get("profile.person.country")
    folder = os.path.join(settings.path("repo"), "regions")
    for pack in sorted(os.listdir(folder)):
        try:
            with open(os.path.join(folder, pack, "region.json"), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and country in data.get("countries", []):
            return data, f"the shipped pack {pack}, until the region step"
    tongue = setup_computer.language()
    return ({"latex_language": tongue["babel"] if tongue else "english", "page_limits": {"cv": NO_LIMIT}},
            "defaults and no page limit, until the region step")


def cv_text(names, order):
    """The text of the CV file: the sections in the order of the region, and each other section of the person."""
    more = [name for name in names if name not in order]
    first = [name for name in ("summary", "differentiators") if name in more]  # the two parts of the first page
    lines = [*first, None, *(name for name in more if name not in first)]
    body = "\\cvsections\n"
    if "summary" in order and "differentiators" in first:  # they stand after the summary: the order is written out
        body = "".join("\\InputIfFileExists{sections/%s}{}{}\n" % name for name in order).replace(
            "{sections/summary}{}{}\n", "{sections/summary}{}{}\n\\input{sections/differentiators}\n")
        lines.remove("differentiators")
    return CV_FILE.replace("SECTIONS\n", "".join(body if name is None else "\\input{sections/%s}\n" % name for name in lines))


def _bold(text, lead):
    """The escaped text of one line: each part between two marks ** is bold. lead: with no mark, the first word is."""
    text = latex_build.escape(text)
    if "**" in text or not lead:
        return MARKS.sub(r"\\textbf{\1}", text)
    return re.sub(r"^(\S*?)([,.;:]?)(?= |$)", r"\\textbf{\1}\2", text, count=1)


def _section(section):
    """The text of one section file. A job or a training with lines has the role heading of the style, a
    bold start of each line and the space of the style after its list. A training with no line is one
    line of a list. A tag of a line is a comment before it."""
    esc, blocks, short = latex_build.escape, ["\\section*{%s}" % latex_build.escape(section["heading"])], []
    for entry in section["entries"]:
        if entry.get("dropped"):
            continue
        parts = [esc(entry[name]) for name in ENTRY_FIELDS if entry.get(name)]
        lines = []
        for line in entry["lines"]:
            if not line.get("dropped"):
                lines += ["  % " + line["tag"].upper()] if line.get("tag") else []
                lines += [
                    ("" if section["plain"] else "  \\item ") + _bold(line["text"], bool(entry.get("title")) and not section["plain"])]
        if entry.get("title") and not lines and section["name"] != JOBS:
            short.append("  \\item \\textbf{%s}%s" % (parts[0], "".join(" | " + part for part in parts[1:])))
            continue
        if short:
            blocks.append("\n".join(["\\begin{itemize}", *short, "\\end{itemize}"]))
            short = []
        block = ["\\cvrole{%s}{%s}{%s}" % (*parts, "", "")[:3]] if entry.get("title") else []
        if lines and section["plain"]:
            block += lines
        elif lines:
            block += ["\\begin{itemize}", *lines, "\\end{itemize}"]
        if block:
            blocks.append("\n".join(block))
        if entry.get("title") and lines and not section["plain"]:
            blocks.append(GAP)
    if short:
        blocks.append("\n".join(["\\begin{itemize}", *short, "\\end{itemize}"]))
    return "\n\n".join(blocks) + "\n"


def restyled(text):
    """A section file of an older setup in the form of this one: the role heading for a job, a bold first word
    for a line with no bold part, and the space after the list of a job. Text in the new form stays as it is."""
    def role(found):
        parts = [part for part in found.groups() if part]
        return "\\cvrole{%s}{%s}{%s}" % (*parts, "", "")[:3]

    def item(found):
        return found.group() if "\\textbf" in found.group(2) else found.group(1) + re.sub(
            r"^(\S*?)([,.;:]?)(?= |$)", r"\\textbf{\1}\2", found.group(2), count=1)

    blocks = []
    for block in text.rstrip("\n").split("\n\n"):
        new = OLD_ROLE.sub(role, block)
        if new.startswith("\\cvrole") and "\\begin{itemize}" in new:
            new = re.sub(r"(?m)^(\s*\\item )(.*)$", item, new)
            blocks += [new, GAP]
        elif block != GAP:
            blocks.append(new)
    return "\n\n".join(blocks) + "\n"


def restyle(over=False):
    """Give each section file of the personal folder the form of this version. It gives the changed files."""
    folder = settings.path("sections")
    files = {}
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if name.endswith(".tex"):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                text = f.read()
            if restyled(text) != text:
                files[os.path.join(_relative("sections"), name)] = restyled(text)
    if files:
        _write(files, "the sections have the form of a job of this version", over)
    return sorted(files)


def _fact_rows(draft):
    default = f"{FROM_CV}, `{os.path.basename(settings.path('documents'))}/{draft['origin']}`" if draft["origin"] else SAID
    rows = []
    for _, fact, entry in _facts(draft):
        text = ", ".join(fact[name] for name in ENTRY_FIELDS if name in fact) if entry else fact["text"].replace("**", "")
        rows.append(tuple(part.replace("|", "\\|") for part in (text, fact.get("origin", default))))
    return rows


def _facts_text(rows):
    """The facts file: the rows of the CV, then each row of the file that another work added."""
    old = []
    if os.path.exists(settings.path("facts")):
        with open(settings.path("facts"), encoding="utf-8") as f:
            for line in f.read().split("|---|---|\n", 1)[-1].splitlines():
                parts = re.split(r"(?<!\\)\|", line)
                if len(parts) == 4:
                    old.append((parts[1].strip(), parts[2].strip()))
    texts = {text for text, _ in rows}
    rows = rows + [(text, origin) for text, origin in old if text not in texts and not origin.startswith((FROM_CV, SAID))]
    return FACTS_HEAD + "".join(f"| {text} | {origin} |\n" for text, origin in rows)


def write(over=False):
    """Write the facts, the sections and the CV file from the draft. Each flagged fact has an answer first."""
    setup_start._guarded()
    draft = _draft()
    open_flags = len(flagged(draft))
    if open_flags:
        raise CvError(f"{open_flags} flagged facts have no answer yet: run `flagged`")
    settings.get("profile.person.name")  # the contact data is approved first: identity.tex needs it
    files = _files(draft)
    folder = settings.path("sections")
    # A section of an earlier read that this read does not hold would stay on the CV: it is removed.
    old = [os.path.join(_relative("sections"), name) for name in (sorted(os.listdir(folder)) if os.path.isdir(folder) else [])
           if name.endswith(".tex") and os.path.join(_relative("sections"), name) not in files]
    _write(files, "the facts, the sections and the CV file", over, old)
    return sorted(files)


def _files(draft):
    """Each file that the draft gives: path below the personal folder, and text."""
    order = latex_build._region(_region()[0], "section_order", latex_build.SECTIONS)
    files = {os.path.join(_relative("sections"), section["name"] + ".tex"): _section(section) for section in draft["sections"]}
    files[_relative("facts")] = _facts_text(_fact_rows(draft))
    files[_relative("cv")] = cv_text([section["name"] for section in draft["sections"]], order)
    return files


def _pdf():
    return settings.path("cv")[:-4] + ".pdf"


def compile_cv():
    """Compile the master CV. No page limit of a pack holds for it, and a compile that fails keeps the last PDF."""
    region, origin = _region()
    pdf = _pdf()
    kept = os.path.exists(pdf)
    if kept:
        os.replace(pdf, pdf + ".last")  # the compile tool removes a PDF that did not pass
    try:
        _, pages = latex_build.build(settings.path("cv"), region=region if isinstance(region, dict) else None)
    except (latex_build.Problem, settings.SettingsError) as problem:
        if not kept:
            raise
        os.replace(pdf + ".last", pdf)
        raise latex_build.Problem(f"{problem}. The last CV that passed stays in its place: {_relative('cv')[:-4]}.pdf") from None
    if kept:
        os.remove(pdf + ".last")
    return pages, origin


LONG = re.compile(r"[^\W\d_]{4,}")  # a word that the check of the old CV compares


def missing():
    """Each line of the CV file that setup read, when the compiled CV holds at most half of its words of four
    letters or more. A line with one such word is not compared: it is a heading or a label."""
    old = _old_cv()
    place = os.path.join(settings.path("documents"), old or "")
    if not old or not os.path.isfile(place):
        raise CvError("no CV file was read, or it is gone: there is no old CV to compare")
    if not os.path.exists(_pdf()):
        raise CvError("no compiled CV is there: run `compile` first")
    new = {word.casefold() for word in LONG.findall(setup_start._text(_pdf()).replace("-\n", ""))}
    found = []
    for text in setup_start._text(place).splitlines():
        words = [word.casefold() for word in LONG.findall(text)]
        if len(words) > 1 and 2 * sum(word in new for word in words) <= len(words):
            found.append(" ".join(text.split()))
    return found


def accept():
    setup_start._guarded()
    if not os.path.exists(_pdf()):
        raise CvError("no compiled CV is there: run `compile` first")
    if os.path.exists(settings.path("cv-read")):
        draft, my = _draft(), settings.path("my")
        if flagged(draft):
            raise CvError("a flagged fact has no answer yet: run `flagged`")
        # The user accepts what the PDF shows: it must be made from the last answers.
        for path, text in _files(draft).items():
            place = os.path.join(my, path)
            if not os.path.exists(place) or open(place, encoding="utf-8").read() != text:
                raise CvError("an answer is newer than the written files: run `write` and `compile` again")
            if os.path.getmtime(place) > os.path.getmtime(_pdf()):
                raise CvError("the written files are newer than the compiled CV: run `compile` again")
        os.remove(settings.path("cv-read"))  # from now on the sections are the master of the career
        setup_state._git("rm", "--quiet", "--cached", "--ignore-unmatch", "--", _relative("cv-read"))
    settings.set("setup-state.cv_accepted", datetime.date.today().isoformat())
    _record("the user accepted the compiled CV", _relative("cv"))


# ---------- the documents ----------

# The list has one tool and one form: scripts/documents.py. This step writes each entry with that tool.

def _old_cv():
    """The name of the CV file that setup read, or None: the draft names it until the accept, then the facts file."""
    if os.path.exists(settings.path("cv-read")):
        return _draft().get("origin")
    try:
        with open(settings.path("facts"), encoding="utf-8") as f:
            found = re.search(r"\| %s, `[^/`]+/([^`]+)` \|" % re.escape(FROM_CV), f.read())
    except OSError:
        return None
    return found.group(1) if found else None


def documents():
    """One line for each file of the documents folder that an application can attach. The CV file that setup read
    is not in it: it is the source of the career, no application attaches it, and it needs no label."""
    try:
        listed = {entry["file"] for entry in document_list.load()}
    except document_list.Problem as problem:
        raise CvError(str(problem)) from None
    folder = settings.path("documents")
    own = (os.path.basename(settings.path("document-list")), document_list.SMALL)
    old = _old_cv()
    names = sorted(name for name in os.listdir(folder) if name not in own and (name != old or name in listed)) \
        if os.path.isdir(folder) else []
    return [f"{name}: {'in the list' if name in listed else 'no label yet'}" for name in names]


def document(name, kind, label):
    setup_start._guarded()
    if kind not in document_list.KINDS:
        raise CvError("the kind of a document is one of: " + ", ".join(document_list.KINDS))
    try:
        document_list.add(name, kind, label)
    except document_list.Problem:  # the text of the problem holds the name that was given
        raise CvError("a document is a file of the documents folder, and it has a label") from None
    _record("the list of the documents", _relative("document-list"))


# ---------- check ----------

def check():
    """The problems of the step: names of fields and files, never a value."""
    own = ("profile.person.", "profile.languages", "profile.licences")
    found = [line for line in settings.check() if any(name in line for name in own)]
    try:
        with open(settings.path("identity"), encoding="utf-8") as f:
            if f.read() != identity_text():
                found.append("identity.tex is not made from the profile: run `identity`")
    except (OSError, settings.SettingsError):
        found.append("identity.tex is missing: run `contact`")
    for name in ("sections", "facts", "cv"):
        place = settings.path(name)
        if not (os.listdir(place) if os.path.isdir(place) else os.path.exists(place)):
            found.append(f"missing: {_relative(name)}: run `write`")
    if os.path.exists(settings.path("cv-read")) and flagged(_draft()):
        found.append("a flagged fact has no answer yet: run `flagged`")
    try:
        settings.get("setup-state.cv_accepted")
    except settings.SettingsError:
        found.append("the user did not accept the compiled CV yet: run `compile`, then `accept`")
    return found


def _saved(key):
    try:
        return settings.get(key) not in settings.EMPTY
    except settings.SettingsError:
        return False


def parts():
    """After a restart: each part of the step that a file shows, and the part to go on with. No value."""
    accepted = _saved("setup-state.cv_accepted")
    draft = _draft() if os.path.exists(settings.path("cv-read")) else None
    read = accepted or draft is not None
    files = all(os.listdir(place) if os.path.isdir(place) else os.path.exists(place)
                for place in map(settings.path, ("sections", "facts", "cv")))
    no_label = sum(line.endswith("no label yet") for line in documents())
    contact_saved = _saved("profile.person.name")
    kinds = len(draft.get("sensitive", [])) if draft else 0
    found = [(3, "the read of the CV", read, "saved", "not saved"),
             # the screen of part 4 leaves no mark of its own: it counts as shown when part 5 is saved
             (4, "the sensitive data of the old CV", contact_saved or not kinds, "nothing to show, or shown before",
              f"kinds that are listed and not saved: {kinds}. Show the screen"),
             (5, "the contact data and the languages", contact_saved, "approved", "not approved"),
             (6, "the work permit", _saved("profile.form_answers.work_permit"), "answered", "not asked"),
             (8, "the flagged facts", read and not (draft and flagged(draft)), "answered",
              f"with no answer: {len(flagged(draft))}" if draft else "no read is saved"),
             (9, "the written files and the compiled CV", files and os.path.exists(_pdf()), "there", "not there"),
             (10, "the accept of the CV", accepted, "given", "not given"),
             (11, "the documents", not no_label, "each file has a label", f"files with no label: {no_label}"),
             (12, "the check", _saved("setup-state.cv_checked"), "passed", "not passed")]
    lines = [f"part {number}, {name}: {yes if done else no}" for number, name, done, yes, no in found]
    first = next((number for number, _, done, _, _ in found if not done), None)
    return lines + [f"go on with part {first}" if first else "each part is saved: the step is done"]


def main(args):
    command, rest = (args[0], args[1:]) if args else ("", [])
    if not args:  # the step asks for the form of the read in this way: it is no wrong call
        print(__doc__.strip())
        return 0
    try:
        if command == "text" and len(rest) == 1:
            place = settings.given(rest[0])
            if not os.path.isfile(place):
                raise CvError("not a file")
            text = setup_start._text(place)
            if not re.search(r"[^\W\d_]{3}", text):
                raise CvError("the file has no text that can be read: ask for pasted text, then use the interview")
            print(text)
        elif command == "read" and not rest:
            try:
                data = json.load(sys.stdin)
            except ValueError:
                raise CvError("stdin does not hold JSON") from None
            print("\n".join(read(data)))
        elif command == "flagged" and not rest:
            draft = _draft()
            found, years = flagged(draft), job_years(draft)
            print("\n".join(f"{number}: {flag}" for number, flag in found) or "no flagged fact is open")
            if found and years:
                print("for a question about a count of years: the jobs of the CV run from {} to {}, that is about {} years. "
                      "The years of a training are not in this count".format(*years))
        elif command == "answer" and len(rest) in (2, 3):
            print(f"saved. Flagged facts with no answer: {answer(*rest)}")
        elif command == "skip" and not rest:
            print(f"kept: {skip()} flagged facts stay as the CV has them")
        elif command == "open" and not rest:
            print("\n".join(show()))
        elif command == "add" and len(rest) == 2:
            print(f"saved: line {add(*rest)}")
        elif command == "fact" and len(rest) >= 2 and rest[2:] in (
                [], ["--over"], ["--line", rest[-1]], ["--line", rest[-2], "--over"]):
            print("\n".join(fact(rest[0], rest[1], "--over" in rest[2:], rest[3] if rest[2:3] == ["--line"] else None)))
        elif command == "restyle" and rest in ([], ["--over"]):
            print("written: " + (", ".join(restyle(bool(rest))) or "no file: each section has the form of this version"))
        elif command == "line" and len(rest) in (1, 2):
            line(*rest)
            print("saved: the profile and identity.tex")
        elif command in ("contact", "identity", "write") and rest in ([], ["--over"]):
            if command == "write":
                print("written: " + ", ".join(write(bool(rest))))
            else:
                (contact if command == "contact" else identity)(bool(rest))
                print("saved: the contact data and the languages, and identity.tex" if command == "contact" else "written: identity.tex")
        elif command == "compile" and not rest:
            pages, origin = compile_cv()
            print(f"passed: {_relative('cv')[:-4]}.pdf in the personal folder, pages: {pages}")
            print(f"the values of the region: {origin}")
            try:
                print(f"lines of the old CV that the compiled CV does not hold: {len(missing())}. `missing` prints them")
            except (CvError, setup_start.StartError):
                pass  # no CV file was read, or no program reads it: there is nothing to compare
        elif command == "missing" and not rest:
            print("\n".join(missing()) or "the compiled CV holds each line of the old CV")
        elif command == "accept" and not rest:
            accept()
            print("accepted: the sections are now the master of the career")
        elif command == "documents" and not rest:
            print("\n".join(documents()) or "the documents folder holds no file that needs a label: ask no question")
        elif command == "document" and len(rest) == 3:
            document(*rest)
            print("saved: the list of the documents")
        elif command == "check" and not rest:
            found = check()
            if not found:  # the accept is not the end of the step: this day is
                setup_start._guarded()
                settings.set("setup-state.cv_checked", datetime.date.today().isoformat())
                _record("the CV step passed its check")
            print("\n".join(found) if found else "the CV step passes its check")
            return 1 if found else 0
        elif command == "parts" and not rest:
            print("\n".join(parts()))
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (CvError, setup_start.StartError, settings.SettingsError) as error:
        print(f"setup: {error}", file=sys.stderr)
        return 1
    except (KeyError, TypeError, AttributeError):  # a saved read that another hand changed
        print("setup: the saved read of the CV does not have its form: run `read` again", file=sys.stderr)
        return 1
    except latex_build.Problem as problem:
        print(f"not passed: {problem}", file=sys.stderr)
        return 1
    except OSError as error:  # the text of the error holds a path: only its kind is printed
        print(f"setup: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
