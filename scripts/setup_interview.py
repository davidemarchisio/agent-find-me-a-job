#!/usr/bin/env python3
"""The interview of the CV step of setup: for a user with no CV file.

Commands:
  setup_interview.py paste             save a text that the user has, from stdin: an old CV, a profile page
  setup_interview.py questions         each question with its key, its state and its example answers
  setup_interview.py answer KEY TEXT   save one answer, in the words of the user
  setup_interview.py later KEY         the user says "later" to one question
  setup_interview.py job               add one job: it prints the keys of its two questions
  setup_interview.py job placement     add one placement: the same two questions
  setup_interview.py ready             exit 0: the interview can end. Exit 1: what is missing
  setup_interview.py show              the saved text and each answer, for the one read of the CV step
  setup_interview.py order             training comes first on the CV when the user has little work history
  setup_interview.py open              what the user can add later: each fixed question with no answer that the
                                      profile and the sections of the career do not hold. For a user with a CV
                                      file, the list names only what the CV does not hold

There are 7 fixed questions, and 2 for each job. Each answer is saved and recorded when it is
given. The interview can end when the user has a name, one way of contact, and one job or one
training with a year.

A question shows example answers. An example is never an answer: `answer` refuses a text that is
an example. The examples are invented values of the repo: each holds an invented name, place or phone number,
so no user has one as a true answer. They are English values. A user in a country of GERMAN
gets German values in their place. An answer is saved as one line with single spaces.

Little work history: fewer than MANY_JOBS jobs. Then the section education comes before the
section experience on each CV of the user (profile.early_sections, read by scripts/latex_build.py).
A placement is a part of a training. It has its two questions and its place on the CV, and it is
no job in this count: a new graduate with one job and two placements has little work history.
Regular unpaid work is a job.

Only `show` prints an answer of the user. Each other command prints keys and states.

Test: python3 scripts/test_setup_interview.py
"""
import contextlib
import io
import json
import os
import re
import sys
import unicodedata

sys.dont_write_bytecode = True
import settings  # noqa: E402
import setup_start  # noqa: E402
import setup_state  # noqa: E402

# Each fixed question: its key, the question, and its example answers.
QUESTIONS = (
    ("name", "What is your full name, as it must stand on the CV?", ("Joe Bloggs",)),
    ("contact", "How can an employer reach you? An email address, a phone number, or both.",
     ("joe.bloggs@bloggs.example",)),
    ("town", "In which town do you live?", ("Sampleford",)),
    ("training", "Which school, training or degree did you finish? Where, and in which years?",
     ("BSc (Hons) Adult Nursing, University of Sampleford, 2023 to 2026",)),
    ("certificates", "Do you have a licence, a registration or a certificate? Its name and its year.",
     ("First aid certificate, University of Sampleford, 2025",)),
    ("languages", "Which languages do you speak, and how well?", ("English: first language. Spanish: good, course in Sampleford",)),
    ("skills", "What can you do well that an employer can use? Tools, machines, programs, tasks.",
     ("Observations, wound care, records at Sampleford General Hospital",)),
)
# The two questions of each job and of each placement.
JOB_QUESTIONS = (
    ("what", "What was the job, where, and from when to when?",
     ("Healthcare Assistant, Sampleford General Hospital, Sampleford, 2024 to 2026",)),
    ("did", "What did you do there? Add a number or a result if you know one.",
     ("I cared for the patients of a medical ward at Sampleford General Hospital",)),
)
# The examples of a user in a country where job ads are in German, by the key of the question.
GERMAN = ("DE", "AT")
GERMAN_EXAMPLES = {
    "name": ("Max Mustermann",),
    "contact": ("max.mustermann@mustermann.example", "+49 176 04069001"),
    "town": ("Musterstadt",),
    "training": ("Ausbildung zur Fachkraft für Lagerlogistik, Berufskolleg Musterstadt, 2009 to 2012",),
    "certificates": ("Staplerschein, Berufskolleg Musterstadt, 2012",),
    "languages": ("German: first language. English: good, course in Musterstadt",),
    "skills": ("Forklift, stock counts, shift plans at Probe Spedition KG",),
    "what": ("Schichtführer Lager, Probe Spedition KG, Musterstadt, 2014 to 2019",),
    "did": ("I led the shift of ten employees at Probe Spedition KG",),
}
KEYS = tuple(key for key, _, _ in QUESTIONS)
LATER = "later"
NEEDED = ("name", "contact")  # the interview cannot end with no answer to these
MANY_JOBS = 2  # with fewer jobs, training comes first
PLACEMENT = "placement"
MOST_JOBS = 99
EARLY = "profile.early_sections"
YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")
JOB_KEY = re.compile(r"job\.([1-9]\d?)\.(what|did)")


class InterviewError(Exception):
    """A problem of the interview. The text never holds a value of the user."""


def _fold(text):
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", text).casefold())


EXAMPLES = {_fold(example) for examples in (*GERMAN_EXAMPLES.values(), *(row[2] for row in (*QUESTIONS, *JOB_QUESTIONS)))
            for example in examples}


def _load():
    place = settings.path("interview")
    if not os.path.exists(place):
        return {"format": settings.FORMAT, "text": "", "answers": {}, "later": [], "jobs": 0, "placements": []}
    try:
        with open(place, encoding="utf-8") as f:
            data = json.load(f)
        data.setdefault("placements", [])  # a file of an older version has none
        if not (isinstance(data["text"], str) and isinstance(data["answers"], dict)
                and isinstance(data["later"], list) and type(data["jobs"]) is int and 0 <= data["jobs"] <= MOST_JOBS
                and isinstance(data["placements"], list) and all(type(n) is int for n in data["placements"])
                and all(isinstance(text, str) for text in (*data["answers"].values(), *data["later"]))):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        raise InterviewError("the saved interview cannot be read, or it does not have its form") from None
    return data


def _save(data, part):
    setup_start._guarded()
    place = settings.path("interview")
    with open(place + ".new", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(place + ".new", place)  # a stop in the middle of the write leaves the old answers whole
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        failed = setup_state.main(["record", part, os.path.relpath(place, settings.path("my"))])
    if failed:
        raise InterviewError("the record failed: the repo of the personal folder refused it")


def _key(data, key):
    """The key when the interview has such a question."""
    job = JOB_KEY.fullmatch(key)
    if key not in KEYS and not (job and int(job.group(1)) <= data["jobs"]):
        raise InterviewError("no question has this key: run `questions`")
    return key


def _keys(data):
    """Each key with its question and its examples, in the order of the interview."""
    try:
        german = str(settings.get("profile.person.country")).upper() in GERMAN
    except settings.SettingsError:
        german = False
    shown = lambda name, examples: GERMAN_EXAMPLES[name] if german else examples  # noqa: E731
    found = [(key, question, shown(key, examples)) for key, question, examples in QUESTIONS]
    for number in range(1, data["jobs"] + 1):
        found += [(f"job.{number}.{name}", question, shown(name, examples)) for name, question, examples in JOB_QUESTIONS]
    return found


def _state(data, key):
    return "answered" if key in data["answers"] else LATER if key in data["later"] else "open"


def paste(text):
    if not text.strip():
        raise InterviewError("stdin holds no text")
    data = _load()
    data["text"] = text.strip() + "\n"
    _save(data, "a text of the user for the interview")


def answer(key, text):
    data = _load()
    key, text = _key(data, key), " ".join(text.split())
    if not _fold(text) or _fold(text) == LATER:
        raise InterviewError("no answer: for a question that the user answers later, run `later KEY`")
    if key == "contact" and not re.search(r"@|\d", text):
        raise InterviewError("no way of contact: the answer holds no email address and no phone number")
    if _fold(text) in EXAMPLES:
        raise InterviewError("this text is an example of a question, not an answer of the user: it is not saved")
    data["answers"][key] = text
    data["later"] = [name for name in data["later"] if name != key]
    _save(data, f"the answer to the question {key} of the interview")


def later(key):
    data = _load()
    key = _key(data, key)
    data["answers"].pop(key, None)
    data["later"] = sorted({*data["later"], key})
    _save(data, f"the question {key} of the interview is for later")


def job(placement=False):
    data = _load()
    if data["jobs"] >= MOST_JOBS:
        raise InterviewError("the interview holds no more jobs")
    data["jobs"] += 1
    if placement:
        data["placements"].append(data["jobs"])
    _save(data, f"one more {PLACEMENT if placement else 'job'} of the interview")
    return data["jobs"]


def jobs(data, placements=True):
    """The numbers of the jobs that have an answer to their first question. placements: count each placement too."""
    return [number for number in range(1, data["jobs"] + 1)
            if f"job.{number}.what" in data["answers"] and (placements or number not in data["placements"])]


def missing(data):
    """What the interview needs before it can end. Empty: it can end."""
    found = [f"an answer to the question {key}" for key in NEEDED if key not in data["answers"]]
    dated = [key for key in ("training", *(f"job.{number}.what" for number in jobs(data)))
             if YEAR.search(data["answers"].get(key, ""))]
    if not dated:
        found.append("one job or one training with a year")
    return found


def order(data):
    """Save the order of the sections for this user. True: training comes first."""
    setup_start._guarded()
    first = len(jobs(data, placements=False)) < MANY_JOBS  # a placement is a part of the training
    if first:
        settings.set(EARLY, ["education"])
    else:
        with contextlib.suppress(settings.SettingsError):
            settings.clear(EARLY)
    return first


# What answers a fixed question for a user whose CV came from a CV file: a field of the profile, or a section file.
HELD = {"name": ("profile.person.name",), "contact": ("profile.person.email", "profile.person.phone"),
        "town": ("profile.person.city",), "training": ("education",), "certificates": ("certifications",),
        "languages": ("profile.languages", "languages"), "skills": ("skills",)}


MORE = "a licence, a registration or a certificate that is not on your CV yet"


def _sections():
    try:
        return os.listdir(settings.path("sections"))
    except OSError:  # no CV yet
        return []


def _held(key):
    """True when the profile or a section of the career holds what the question asks for."""
    for place in HELD.get(key, ()):
        try:
            if "." in place and settings.get(place) not in settings.EMPTY:
                return True
        except settings.SettingsError:
            continue
        if "." not in place and os.path.exists(os.path.join(settings.path("sections"), place + ".tex")):
            return True
    return False


def open_points(data):
    """What the user can add later: each question with no answer that the CV does not hold, and each job with no number.
    A CV can hold a certificate in another section, such as the skills. With a CV, the line about them names only
    those that are not on it."""
    more = {"certificates": MORE} if any(name.endswith(".tex") for name in _sections()) else {}
    found = [f"{key}: {more.get(key, question)}" for key, question, _ in _keys(data)
             if key not in data["answers"] and not _held(key)]
    found += [f"job.{number}.did: a number or a result for this job" for number in jobs(data)
              if f"job.{number}.did" in data["answers"] and not re.search(r"\d", data["answers"][f"job.{number}.did"])]
    return found


def main(args):
    command, rest = (args[0], args[1:]) if args else ("", [])
    try:
        if command == "paste" and not rest:
            paste(sys.stdin.read())
            print("saved: the text")
        elif command == "questions" and not rest:
            data = _load()
            for key, question, examples in _keys(data):
                print(f"{key} [{_state(data, key)}]: {question}")
                print("  examples, never saved: " + " / ".join(examples))
            print("One more job, or regular unpaid work: run `job`. A placement: run `job placement`. "
                  "Each gives two more questions.")
        elif command == "answer" and len(rest) == 2:
            answer(*rest)
            print(f"saved: {rest[0]}")
        elif command == "later" and len(rest) == 1:
            later(rest[0])
            print(f"later: {rest[0]}")
        elif command == "job" and rest in ([], [PLACEMENT]):
            number = job(bool(rest))
            print(f"{PLACEMENT if rest else 'job'} {number}: " + ", ".join(f"job.{number}.{name}" for name, _, _ in JOB_QUESTIONS))
        elif command == "ready" and not rest:
            found = missing(_load())
            print("\n".join(f"missing: {line}" for line in found) if found else "the interview can end")
            return 1 if found else 0
        elif command == "show" and not rest:
            data = _load()
            if data["text"]:
                print("The text of the user:\n" + data["text"])
            for key, question, _ in _keys(data):
                if _state(data, key) != "open":
                    print(f"{key}: {question}\n  {data['answers'].get(key, LATER)}")
        elif command == "order" and not rest:
            first = order(_load())
            print(f"training comes first: the interview has fewer than {MANY_JOBS} jobs. A placement is no job in this count"
                  if first else "the order of the region: the interview has jobs enough")
        elif command == "open" and not rest:
            print("\n".join(open_points(_load())) or "no question is open")
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (InterviewError, setup_start.StartError, settings.SettingsError) as error:
        print(f"setup: {error}", file=sys.stderr)
        return 1
    except OSError as error:  # the text of the error holds a path: only its kind is printed
        print(f"setup: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
