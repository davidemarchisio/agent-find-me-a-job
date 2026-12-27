#!/usr/bin/env python3
"""The region builder: the tool that writes the conventions of a country into the region
file of a pack, each rule with the links of the pages that were read for it.

The agent of the command finds the pages and writes the text of a rule. This file does each
part that must not depend on an agent: the read of a page, the record of what was read, the
state of a rule, the careful default, the save after each rule and the stop at the limit.

Commands:
    pack [COUNTRY]            name the pack of a country. With no country: the country of the
                              person. "shipped": a pack of the folder regions/ names the
                              country, and the builder is not needed. "new": no pack is
                              shipped. Then the pack gets the code of the country as its
                              name and one more folder in the personal folder, and the
                              builder makes it. One call is for one country.
    start [PACK [COUNTRY]]    begin a run, or go on with the run that was stopped. With no
                              pack: the first pack of the profile. With no country: the
                              country of the person when the pack covers it, else the first
                              country of the pack. It prints the topics that are done and
                              the topics that are left.
    fetch PACK URL KIND [--plain]
                              the text of one page, through the page reader. KIND is the kind
                              of its site: service (the national employment service),
                              university, or employer. A job site has no kind: it is not read.
                              --plain: one plain request, with its status. A page that was
                              read is kept in the record of the run.
    rule PACK TOPIC JSON      save the rule of one topic: {"rule": "the text", "links":
                              ["https://..."], "values": {"name": "number"}}. The block
                              values is only for a number that a script or an agent needs.
    words PACK JSON           save the word lists of the pack in the language of the region:
                              {"language_words": {"Portuguese": "e o a de"}, "login_submit_words":
                              ["entrar"], "login_create_words": ["criar"], "login_failure_words":
                              ["incorret"], "mail_words": ["candidatura"]}. It says when the check
                              for instructions in an ad is weaker for a language of the pack.
    rules PACK [all]          the screen of the region step: the rules that are not confirmed,
                              each group below its fixed sentence, then the count of the other
                              rules. With "all": each rule.
    documents PACK JSON       save the documents that the region uses, each with the one who
                              makes it: {"cv": "system", "cover-letter": "system",
                              "certificates": "user"}. It prints the documents that the
                              system cannot make.
    tokens PACK NUMBER        add the tokens that the work on one topic used
    end PACK                  give each topic that has no rule its careful default, save
                              the values that the scripts need, and end the run
    accept PACK               after the "ok" of the user for the rules and the documents of
                              a pack whose run has ended: the region step is done

Exit 3 means "save and stop": the limit is reached. All that was saved stays saved.

The rules:
- The topics are TOPICS: those of the pack that was written by hand (regions/de/region.json).
- A link of a rule must be a page that this run read with `fetch`. A link that the run did
  not read is refused: a rule has no source that nobody opened.
- The tool sets the state, not the agent. Links of two hosts or more: "confirmed", and the
  text of the agent is saved. If not: "not confirmed", and the careful default of the topic
  is saved (regions/default-rules.json) with the links that were read. Two pages of one host
  are one source.
- A value of a rule has one of the names of its topic in regions/default-rules.json: a script
  reads a value by its name. A topic with no value there takes none.
- Each `rule` saves at once, with one new file that replaces the old one. A forced stop loses
  no saved rule. `start` goes on with the same topics, the same tokens and the same record.
- The limit is profile.limits.agents_week_tokens (15M at the start). The run counts the
  tokens that the command reports with `tokens`. At the limit `rule` and `fetch` do nothing,
  and `end` still gives a whole file.
- A page is read by the rules of scripts/job_fetch.py: the list of hosts that are not read,
  robots.txt, one client name, no login. The log of the run holds each address that was
  asked for. A block is a "no": the host gets no new request in this run.
- A job site is no source of advice: a job board, a recruiter, a site with the ads of many
  employers. Its terms can forbid automated reading, and the builder reads no terms. So each
  `fetch` names the kind of the site, and the kinds are KINDS only. A host that the sources file
  of the pack names is read only when a status of it there is "allowed": the sources step read
  its terms.
- The word lists are WORDS. The words of a language are no fact of a page: the agent writes
  them, with no link. A language has its name in English, as in regions/language-words.json.
  The check for instructions in an ad (scripts/job_guard.py) knows its own languages only:
  for each other language of the pack the check is weaker, and the tool says so.
- A document that is not the CV or the letter is a document of the user: the system cannot
  make it.

Test: python3 scripts/test_setup_region.py
"""
import datetime as dt
import json
import os
import re
import sys

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import job_fetch  # noqa: E402
import job_guard  # noqa: E402
import latex_build  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402
import setup_computer  # noqa: E402
import sources  # noqa: E402

STOP = 3  # the exit code of "save and stop", as in scripts/setup_sources.py
TOPICS = ("cv_length", "photo_personal_data", "dates", "date_form", "paper", "section_order", "letter_length",
          "letter_counts", "greeting_closing", "formality", "self_promotion", "words_to_avoid", "certificates",
          "salary", "follow_up", "job_titles", "outreach_emails", "skills")
KINDS = ("service", "university", "employer")  # the kinds of a site that gives advice. A job site is none of them
NO_JOB_SITE = ("a job site is no source of advice (a job board, a recruiter, a site with the ads of many employers): "
               "its terms can forbid automated reading. Leave it out")
MAKERS = ("system", "user")
MADE = ("cv", "cover-letter")  # the documents that the system makes
NAME = re.compile(r"[a-z][a-z0-9-]*")
LANGUAGE = re.compile(r"[A-Za-z]+")  # the name of a language in English, as in regions/language-words.json
LIMIT = "profile.limits.agents_week_tokens"
# The word lists that the builder makes for the language of the region: the common words of each language of
# the ads (scripts/job_language.py), the words of a login page (scripts/fill_login.js), and the words of a
# mail about an application (the skill tracker-update).
WORDS = ("language_words", "login_submit_words", "login_create_words", "login_failure_words", "mail_words")
# The fixed sentences of the screen of the region step.
ONE_SOURCE = "I found only one source for these rules. I use a careful value until you change it."
NO_SOURCE = "No page that was read gives these rules. I use a careful value until you change it."


class SetupError(Exception):
    """A problem that the caller can fix. The text names a field or a rule."""


class Stop(Exception):
    """The limit is reached: save and stop."""


def _optional(key, default):
    try:
        return settings.get(key)
    except settings.SettingsError as error:
        if not str(error).startswith("missing:"):
            raise
        return default


def defaults():
    """The careful defaults: the rule of each topic, and the values that the scripts use."""
    with open(os.path.join(settings.path("repo"), "regions", "default-rules.json"), encoding="utf-8") as f:
        return json.load(f)


def _file(pack, name):
    """A file of the run in the folder of the logs. The folder is made."""
    settings.path("region", pack)  # refuses a name that is no pack
    os.makedirs(settings.path("logs"), exist_ok=True)
    return os.path.join(settings.path("logs"), f"setup-region-{pack}{name}")


def _run(pack, needed=True):
    run = dict(_optional(f"region.{pack}.run", {}))
    if needed and run.get("state") != "open":
        raise SetupError("no run is open: start one with the command start")
    return run


def _note(pack, **values):
    for name, value in values.items():
        settings.set(f"region.{pack}.run.{name}", str(value))


def _done(pack):
    return [topic for topic in _run(pack).get("done", "").split() if topic in TOPICS]


def read_links(pack):
    """Each address that this run read with `fetch`."""
    try:
        with open(_file(pack, "-read.txt"), encoding="utf-8") as f:
            return set(f.read().split())
    except FileNotFoundError:
        return set()


def stop_reason(pack):
    """Why the run must save and stop, or an empty text."""
    if int(_run(pack)["tokens"]) >= settings.get(LIMIT):
        return "the token limit of the agents is reached"
    return ""


def pack(country=None):
    """The pack of a country: a shipped one, or a new one of the user with one more folder."""
    country = (country or settings.get("profile.person.country")).upper()
    folder = os.path.join(settings.path("repo"), "regions")
    for name in sorted(os.listdir(folder)):
        try:
            with open(os.path.join(folder, name, settings.PACK_FILES["region"]), encoding="utf-8") as f:
                countries = json.load(f).get("countries", [])
        except (OSError, ValueError, AttributeError):
            continue
        if country in countries:
            return {"pack": name, "kind": "shipped"}
    packs = _optional("profile.regions", [])
    name = next((one for one in packs if country in _optional(f"region.{one}.countries", [])), country.lower())
    if not _optional(f"region.{name}.countries", []):  # first: a text that is no country code is refused here
        settings.set(f"region.{name}.countries", [country])
    if name not in packs:
        settings.set("profile.regions", [*packs, name])
    return {"pack": name, "kind": "new"}


def _own_country(pack):
    """The country of a run with no named country: the country of the person when the pack covers it,
    else the first country of the pack."""
    listed = settings.get(f"region.{pack}.countries")
    own = str(_optional("profile.person.country", "")).upper()
    return own if own in [str(code).upper() for code in listed] else listed[0]


def start(pack=None, country=None, today=None):
    """Begin a run or go on with the open one. It gives what is done and what is left."""
    pack = pack or settings.get("profile.regions")[0]
    if not _optional(f"region.{pack}.countries", []):
        settings.set(f"region.{pack}.countries", [country or settings.get("profile.person.country")])
    new = _run(pack, needed=False).get("state") != "open"
    if new:  # the state comes last: a stop in the middle of these lines begins the run again
        for name in (".jsonl", "-read.txt"):  # the log and the record are those of one run
            if os.path.exists(_file(pack, name)):
                os.remove(_file(pack, name))
        _note(pack, started=(today or dt.date.today()).isoformat(),
              country=(country or _own_country(pack)).upper(),
              tokens=0, done="-", stopped="-", state="open")
    run, done = _run(pack), _done(pack)
    return {"pack": pack, "country": run["country"], "run": "new" if new else "continued", "done": done,
            "left": [topic for topic in TOPICS if topic not in done], "tokens": int(run["tokens"]),
            "token_limit": settings.get(LIMIT), "stop": stop_reason(pack)}


def fetch(pack, url, plain=False, check=None):
    """(status, text) of one page through the page reader. A page with the status 200 is kept as read."""
    if stop_reason(pack):
        raise Stop(stop_reason(pack))
    if not isinstance(url, str) or not settings.LINK.fullmatch(url):
        raise SetupError("not read: this is no address of the web")
    stopped = _run(pack).get("stopped", "").split()
    if job_fetch._host(url) in stopped:
        raise job_fetch.Blocked("this host is stopped for the run")
    statuses = sources._hosts(_optional(f"sources.{pack}.sources", [])).get(job_fetch._host(url))
    if statuses is not None and not any(sources.allowed_access(one) for found in statuses.values() for one in found):
        raise SetupError("not read: the sources file of the pack has this host as a job source, and no status of it "
                         "is allowed. " + NO_JOB_SITE[0].upper() + NO_JOB_SITE[1:])
    os.environ[robots.LOG] = _file(pack, ".jsonl")
    check = check or job_fetch.make_check(_optional(f"sources.{pack}.sources", []))
    try:
        status, text = check(url) if plain else (200, check.read(url))
    except job_fetch.Blocked:  # a block is a "no", also for the next command of the run
        _note(pack, stopped=" ".join([*stopped, job_fetch._host(url) or "-"]))
        raise
    if status == 200:
        with open(_file(pack, "-read.txt"), "a", encoding="utf-8") as f:
            f.write(url + "\n")
    return status, text


def rule(pack, topic, entry):
    """Save the rule of one topic. It gives the state that the tool set."""
    _run(pack)
    if stop_reason(pack):
        raise Stop(stop_reason(pack))
    if topic not in TOPICS:
        raise SetupError("not saved: this is no topic of the builder. The topics: " + ", ".join(TOPICS))
    if not isinstance(entry, dict) or not {"rule", "links"} <= entry.keys() <= {"rule", "links", "values"}:
        raise SetupError("not saved: a rule has the fields rule and links, and values when a number is needed")
    links = entry["links"]
    if not isinstance(links, list) or not all(isinstance(link, str) and settings.LINK.fullmatch(link) for link in links):
        raise SetupError("not saved: links is a list of addresses of the web")
    names = sorted(defaults()["rules"][topic].get("values", {}))
    if not isinstance(entry.get("values", {}), dict) or not set(entry.get("values", {})) <= set(names):
        raise SetupError("not saved: the values of this topic have these names only: " + (", ".join(names) or "none"))
    not_read = len(set(links) - read_links(pack))
    if not_read:
        raise SetupError(f"not saved: {not_read} link(s) were not read in this run. Read each page with the command fetch")
    hosts = {settings.LINK.fullmatch(link).group(1).lower() for link in links}
    state = settings.RULE_STATES[0] if len(hosts) >= 2 else settings.RULE_STATES[1]
    saved = entry if state == settings.RULE_STATES[0] else defaults()["rules"][topic]
    settings.set(f"region.{pack}.rules.{topic}", {**saved, "links": links, "state": state})
    _note(pack, done=" ".join([*(t for t in _done(pack) if t != topic), topic]))
    return state


def weaker(pack):
    """The languages of the pack that the check for instructions in an ad does not know."""
    known = {name.casefold() for name in job_guard.LANGUAGES}
    return sorted(name for name in _optional(f"region.{pack}.language_words", {}) if name.casefold() not in known)


def words(pack, entry):
    """Save the word lists of the pack. It gives the languages for which the check of an ad is weaker."""
    if not _optional(f"region.{pack}.countries", []):  # also after the end of a run: `end` names a missing list
        raise SetupError("not saved: the personal folder has no pack with this name")
    if not isinstance(entry, dict) or set(entry) != set(WORDS) or not all(entry.values()):
        raise SetupError("not saved: give each of these word lists, and no other field: " + ", ".join(WORDS))
    languages = entry["language_words"]
    try:
        if not isinstance(languages, dict) or not all(LANGUAGE.fullmatch(name) for name in languages):
            raise ValueError
        for name in WORDS:
            for value in (languages.values() if name == "language_words" else [entry[name]]):
                settings._checked("text" if name == "language_words" else "list", value)
    except ValueError:
        raise SetupError("not saved: language_words holds each language of the ads, by its name in English, with "
                         "its common words as one text. Each other word list is a list of texts") from None
    for name in WORDS[1:]:
        settings.set(f"region.{pack}.{name}", entry[name])
    settings.clear(f"region.{pack}.language_words")  # a language of an earlier call does not stay
    for name, value in languages.items():
        settings.set(f"region.{pack}.language_words.{name}", value)
    return weaker(pack)


def screen(pack, everything=False):
    """The lines of the screen of the region step: the weak rules first, the other rules only on request."""
    saved = _optional(f"region.{pack}.rules", {})
    if not saved:
        raise SetupError("the pack has no rule: run the region builder first")
    shown = lambda topic: f"- {topic}: {saved[topic]['rule']}" + "".join(  # noqa: E731
        f" ({name} = {number})" for name, number in saved[topic].get("values", {}).items())
    if everything:
        return [shown(topic) for topic in saved]
    weak = [topic for topic in saved if saved[topic]["state"] != settings.RULE_STATES[0]]
    one = [topic for topic in weak if saved[topic]["links"]]
    lines = []
    for sentence, group in ((ONE_SOURCE, one), (NO_SOURCE, [topic for topic in weak if topic not in one])):
        lines += [sentence, *map(shown, group)] if group else []
    others = len(saved) - len(weak)
    return lines + ([f"{others} more rule{'s have' if others != 1 else ' has'} two sources or more. "
                     "Type 'show all' to read them."] if others else [])


def documents(pack, entry):
    """Save the documents that the region uses. It gives those that the system cannot make."""
    _run(pack)
    if not isinstance(entry, dict) or not entry:
        raise SetupError("not saved: name each document with the one who makes it")
    for name, maker in entry.items():
        if not NAME.fullmatch(name) or maker not in MAKERS:
            raise SetupError("not saved: a document has a name in small letters, and its maker is system or user")
        if maker == "system" and name not in MADE:
            raise SetupError("not saved: the system makes the CV and the letter only. Each other document is of the user")
    for name, maker in entry.items():
        settings.set(f"region.{pack}.documents.{name}", maker)
    return _by_user(pack)


def _by_user(pack):
    return sorted(name for name, maker in _optional(f"region.{pack}.documents", {}).items() if maker != "system")


def tokens(pack, number):
    """Add the tokens of one part of the work. It gives the sum of the run."""
    total = int(_run(pack)["tokens"]) + settings._number(number, 0, 10 ** 12)
    _note(pack, tokens=total)
    return total


def end(pack, today=None):
    """Give each topic with no rule its careful default, save the values that the scripts need, and end the run."""
    run = _run(pack)
    careful = defaults()
    rules = _optional(f"region.{pack}.rules", {})
    for topic in TOPICS:
        if topic not in rules:
            settings.set(f"region.{pack}.rules.{topic}",
                         {**careful["rules"][topic], "links": [], "state": settings.RULE_STATES[1]})
    for name, value in careful["values"].items():
        have = _optional(f"region.{pack}.{name}", {} if isinstance(value, dict) else None)
        if not isinstance(value, dict):
            if have is None:
                settings.set(f"region.{pack}.{name}", value)
            continue
        for entry, one in value.items():
            if entry not in have:
                settings.set(f"region.{pack}.{name}.{entry}", one)
    tongue = setup_computer.language()  # the documents of a new pack are in the language of the CV
    if tongue and not _optional(f"region.{pack}.latex_language", None):
        settings.set(f"region.{pack}.latex_language", tongue["babel"])
    settings.set(f"region.{pack}.pack_date", (today or dt.date.today()).isoformat())
    rules = settings.get(f"region.{pack}.rules")
    _note(pack, state="ended")
    problems = settings._check_file("region", pack)
    try:  # a value that stops each compile is a problem of the pack
        latex_build.region_commands(pack)
    except latex_build.Problem as problem:
        problems.append(f"region.{pack}: {problem}")
    return {"confirmed": sum(rules[topic]["state"] == settings.RULE_STATES[0] for topic in TOPICS),
            "not confirmed": [topic for topic in TOPICS if rules[topic]["state"] != settings.RULE_STATES[0]],
            "documents that the system cannot make": _by_user(pack), "tokens": int(run["tokens"]),
            "word lists that are missing": [name for name in WORDS if not _optional(f"region.{pack}.{name}", None)],
            "the check for instructions in an ad is weaker for": weaker(pack),
            "problems": problems}


def accept(pack, today=None):
    """The user accepted the rules and the documents of the pack: the state of setup keeps the day."""
    if not _optional(f"region.{pack}.pack_date", ""):
        raise SetupError("the run of the pack has not ended: run the command end first")
    settings.set("setup-state.region_accepted", (today or dt.date.today()).isoformat())


def main(args):
    show = lambda value: print(json.dumps(value, ensure_ascii=False, indent=1))  # noqa: E731
    command, rest = args[:1], args[1:]
    try:
        if command == ["pack"] and len(rest) <= 1:
            show(pack(*rest))
        elif command == ["words"] and len(rest) == 2:
            weak = words(rest[0], json.loads(rest[1]))
            print("saved: the word lists of the pack.")
            for language in weak:
                print(f"For ads in {language} this check is weaker: the check for instructions in an ad knows "
                      f"{', '.join(job_guard.LANGUAGES)} only. It still removes hidden text, and it flags no "
                      f"instruction that is written in {language}. Say this to the user.")
        elif command == ["rules"] and len(rest) in (1, 2) and rest[1:] in ([], ["all"]):
            print("\n".join(screen(rest[0], len(rest) == 2)))
        elif command == ["start"] and len(rest) <= 2:
            show(start(*rest))
        elif command == ["fetch"] and len(rest) in (3, 4) and rest[3:] in ([], ["--plain"]):
            if rest[2] not in KINDS:
                raise SetupError(f"not read: the kind of the site is one of: {', '.join(KINDS)}. No other kind is read: "
                                 + NO_JOB_SITE)
            status, text = fetch(rest[0], rest[1], len(rest) == 4)
            print(f"status {status}\n{text}")
        elif command == ["rule"] and len(rest) == 3:
            state = rule(rest[0], rest[1], json.loads(rest[2]))
            note = "" if state == settings.RULE_STATES[0] else ": the careful default of the topic is the rule"
            print(f"saved: {rest[1]}, {state}{note}. You can leave now.")
        elif command == ["documents"] and len(rest) == 2:
            by_user = documents(rest[0], json.loads(rest[1]))
            print("saved. The system cannot make: " + (", ".join(by_user) or "none") + ". The user gives these documents.")
        elif command == ["tokens"] and len(rest) == 2:
            print(f"tokens of this run: {tokens(*rest)} of {settings.get(LIMIT)}")
            if stop_reason(rest[0]):
                raise Stop(stop_reason(rest[0]))
        elif command == ["end"] and len(rest) == 1:
            show(end(rest[0]))
        elif command == ["accept"] and len(rest) == 1:
            accept(rest[0])
            print("accepted: the rules and the documents of the pack")
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except Stop as reason:
        print(f"save and stop: {reason}. All that was saved stays saved. Run the command end.", file=sys.stderr)
        return STOP
    except (SetupError, settings.SettingsError) as error:
        print(f"setup_region: {error}", file=sys.stderr)
        return 1
    except (ValueError, IndexError):
        print("setup_region: an argument has the wrong form", file=sys.stderr)
        return 2
    except PermissionError as error:  # refused or blocked: the text is one of scripts/job_fetch.py
        print(f"setup_region: not read: {error}", file=sys.stderr)
        return 1
    except OSError as error:  # the text of the error can hold a path: only its kind is printed
        print(f"setup_region: not read or not written ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
