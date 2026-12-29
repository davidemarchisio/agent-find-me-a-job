#!/usr/bin/env python3
"""The region step of setup for a user whose country has a shipped pack. Each command but `copy` works
for a pack that the region builder made too (scripts/setup_region.py), after the run of the builder ended.

Commands:
  setup_pack.py notice              the facts of the one notice before the first costly step
  setup_pack.py approve             record the yes of the user for the region step and the sources step,
                                    and save the four token values of the limits in the profile
  setup_pack.py copy [--over]       copy the shipped pack of the country to the personal folder
  setup_pack.py rules               the weak rules: those with the state "not confirmed"
  setup_pack.py rules cv            the rules of a CV, to compare with the old CV of the user
  setup_pack.py rules letter        the rules of a letter, for the one sample letter
  setup_pack.py rules all           each rule ("show all")
  setup_pack.py rule TOPIC TEXT     save the new text of one rule in the copy of the user. TOPIC is the name
                                    of the rule as the screen shows it, in quotes, or its name in the file
  setup_pack.py value TOPIC NAME NUMBER   save a new number of one rule in the copy of the user. NAME is the
                                    name of the number in the file: a wrong name prints the names of the rule
  setup_pack.py not-applied TOPIC TEXT    mark one rule as not applied in full by this version, with one
                                    sentence: what the documents do not do, or which value the user has not
  setup_pack.py photo [yes | no]    say if a photo is usual in the region; with a word, save the answer
  setup_pack.py sample              check the text of the sample letter (standard input) with the rules
  setup_pack.py documents           the documents that the region uses, and who makes each one
  setup_pack.py tokens              add the tokens that the system measured since the last measure
  setup_pack.py accept              record that the user accepted the rules, the tone and the documents
  setup_pack.py check               exit 0 when the step is done; if not, each missing part

Exit 3 means "save and stop": the token limit of the agents is reached. All that was saved stays saved.
Exit 1: a problem, with its message, or `check` found a missing part. Exit 2: the call is wrong.

The rules:
- The pack is the shipped pack that names the country of the profile (regions/<pack>/region.json,
  the list countries). With no such pack it is the pack of the user that names the country: the
  region builder made it. With no pack at all this tool does nothing.
- `copy` copies each file of the pack one time. The date of the pack is the value pack_date of the
  copy. A file that is there is kept: no two files are merged. When the shipped conventions are
  newer, `copy` names the topics that differ, and `copy --over` replaces the conventions of the
  user with the shipped ones. The job sources of the user are never replaced.
- A pack that names no language of the documents (latex_language) gets the language of the CV of the
  user in its copy, also a copy of an older setup. A value that is there stays.
- Each change is saved in the copy of the user. No command writes into the folder regions/.
- Only `notice`, `approve` and `check` work before the yes of the user. At the limit, the commands
  of the screen (rules, sample) do nothing; an answer that the user gave is still saved.
- The step counts the tokens that the system measures (scripts/setup_state.py): the agent gives no number.

Test: python3 scripts/test_setup_pack.py
"""
import contextlib
import datetime
import io
import json
import os
import re
import shutil
import sys

sys.dont_write_bytecode = True
import settings  # noqa: E402
import setup_computer  # noqa: E402
import setup_state  # noqa: E402
import verify_application  # noqa: E402

STOP = 3  # the exit code of "save and stop", as in scripts/setup_sources.py
# the limit of applications of one week is not here: it has no value until the user sets one
LIMITS = ("agents_week_tokens", "daily_search_tokens", "week_tokens", "week_max_tokens")
CV = ("cv_length", "photo_personal_data", "dates", "date_form", "paper", "section_order", "skills")
LETTER = ("letter_length", "letter_counts", "greeting_closing", "formality", "self_promotion", "words_to_avoid",
          "salary")
EXAMPLE = ("- an example of a good letter, of an invented person. Take from it the tone, the length of a sentence and the plain "
           "words. Copy no sentence and no fact of it:")
ONE_SOURCE = "I found only one source for these rules. I use a careful value until you change it."
NO_SOURCE = "No page that was read gives these rules. I use a careful value until you change it."
NOT_AGREED = ("The pages that were read do not agree on these rules, or they give no number. "
              "I use a careful value until you change it.")
NOT_APPLIED = ("This version does not apply these rules in full. Each line says what the documents do not do, "
               "or which value I do not have from you.")
# The name of each topic on the screen. The user sees no name as the file saves it.
NAMES = {
    "cv_length": "The length of a CV", "photo_personal_data": "The photo and the personal data",
    "dates": "The dates of a CV", "date_form": "The form of a full date", "paper": "The paper size",
    "section_order": "The order of the parts of a CV", "letter_length": "The length of a letter",
    "letter_counts": "The paragraphs and the words of a letter",
    "greeting_closing": "The greeting and the closing of a letter", "formality": "The tone",
    "self_promotion": "Praise of your own work", "words_to_avoid": "Words to avoid",
    "certificates": "Certificates and other documents", "salary": "The pay",
    "follow_up": "A question about a sent application", "job_titles": "Job titles",
    "outreach_emails": "An email to a person at an employer", "skills": "The skills part of a CV",
}
# The words after the number of a value, and the sentence of a value that is a word.
NUMBERS = {
    "paragraphs": "paragraphs", "words_min": "words or more", "words_max": "words or fewer", "days": "days",
    "payments_year": "payments in one year", "first_words": "words at most in a first email",
    "introduction_words": "words at most in an email after an introduction",
    "no_answer_words": "words at most in a second email", "second_email_days": "days before a second email",
    "lines": "lines of skills at most", "skills_in_a_line": "skills at most in one line",
}
WORDS = {"photo": {"usual": "a photo is usual", "not usual": "a photo is not usual"},
         "lowest_pay": {"usual": "an ad often states only a lowest pay", "not usual": "no rule about a lowest pay in an ad"},
         "address": {"full": "the header shows the full address", "city": "the header shows the town only"}}
# A value that the text of a rule names: its plain name on the screen.
VALUES = {"page_limits.cv": "page limit of the CV", "page_limits.cover-letter": "page limit of the letter", "section_order": "order of the parts", "date_format": "form of a date", "paper": "paper size",
          "headline_avoid": "list of the short forms", "payments_year": "count of payments in one year"}
# True: a shipped pack covers the country. The size of the two costly steps, and the cost of the whole setup, from
# the practice runs (docs/states.md).
SIZES = {
    True: ("A rough size, from the practice runs for a country with a ready pack: these two steps used about 400,000 tokens together.",
           "with no plan, at list prices, the whole setup of such a run would cost about 11 US dollars."),
    False: ("A rough size, from the practice runs for a country with no ready pack: these two steps used about 600,000 to 2 million "
            "tokens together.",
            "with no plan, at list prices, the whole setup of the largest run would cost about 30 to 40 US dollars."),
}
USUAL = "usual"  # the value photo of the rule photo_personal_data, where a CV has a photo as a rule


class PackError(Exception):
    """A problem that the caller can fix. The text names a field, a file or a command, never a value."""


class Stop(Exception):
    """The limit is reached: save and stop."""


def _optional(key, default):
    try:
        return settings.get(key)
    except settings.SettingsError as error:
        if not str(error).startswith("missing:"):
            raise
        return default


def _record(part):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        failed = setup_state.main(["record", part])
    if failed:
        raise PackError("the record failed: the repo of the personal folder refused it")


def _shipped(pack, name="region"):
    return os.path.join(settings.path("repo"), "regions", pack, settings.PACK_FILES[name])


def _read(place):
    try:
        with open(place, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def shipped_pack():
    """The name of the shipped pack that covers the country of the profile."""
    country = settings.get("profile.person.country")
    folder = os.path.join(settings.path("repo"), "regions")
    for pack in sorted(os.listdir(folder)):
        if settings.PACK.fullmatch(pack) and country in _read(_shipped(pack)).get("countries", []):
            return pack
    raise PackError("no shipped pack covers the country of the profile: these parts need one. "
                    "Go on with the section \"A country with no shipped pack\" of the setup text")


def own_pack():
    """The pack of the country of the profile: the shipped one, or the one that the region builder made."""
    try:
        return shipped_pack()
    except PackError:
        country = str(settings.get("profile.person.country")).upper()
        for pack in _optional("profile.regions", []):
            if country in (str(code).upper() for code in _optional(f"region.{pack}.countries", [])):
                return pack
        raise


def _approved():
    if not _optional("setup-state.agents_approved", ""):
        raise PackError("the user did not approve the costly steps: show the notice, and run `approve` after the yes")


def _pack():
    """The pack of the step, when the user approved and the copy is there."""
    _approved()
    pack = own_pack()
    if not _optional(f"region.{pack}.pack_date", ""):
        raise PackError("the personal folder has no copy of the pack: run `copy`. For a pack that the region builder "
                        "makes: the run of the builder has not ended")
    return pack


def used():
    return _optional("setup-state.region_tokens", 0)


def _limit():
    return settings.get("profile.limits.agents_week_tokens")


def _open():
    if used() >= _limit():
        raise Stop


def notice():
    try:
        size, cost = SIZES[bool(shipped_pack())]
    except PackError:
        size, cost = SIZES[False]
    return [f"the token limit of the agents: {_limit()}",
            f"used by this step: {used()}",
            f"the size: {size} This is no exact measure, and your run can use more.",
            f"the cost: {cost}",
            "the notice covers: the region step and the sources step",
            f"approved: {_optional('setup-state.agents_approved', '') or 'no'}"]


def approve(today=None):
    for name in LIMITS:  # the limits exist in the profile before the first costly step
        settings.set(f"profile.limits.{name}", settings.get(f"profile.limits.{name}"))
    settings.set("setup-state.agents_approved", (today or datetime.date.today()).isoformat())
    _record("the user approved the region step and the sources step")


def _differ(pack):
    """The topics whose shipped rule is not the rule of the copy, and each other value that differs."""
    new, own = _read(_shipped(pack)), _read(settings.path("region", pack))
    topics = [topic for topic in new.get("rules", {}) if new["rules"][topic] != own.get("rules", {}).get(topic)]
    return topics + [name for name in new if name not in ("rules", "pack_date", "about") and new[name] != own.get(name)]


def copy(over=False):
    """Copy the shipped pack. It gives the lines of the report."""
    _approved()
    pack, lines = shipped_pack(), []
    new = _read(_shipped(pack)).get("pack_date", "")
    if not new:
        raise PackError("the shipped pack has no date: region.pack_date")
    tongue = _optional(f"region.{pack}.latex_language", None)
    for name in settings.PACK_FILES:
        target = settings.path(name, pack)
        if not os.path.exists(_shipped(pack, name)):
            continue
        if os.path.exists(target) and not (over and name == "region"):
            lines.append(f"kept: the file {settings.PACK_FILES[name]} of your copy")
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(_shipped(pack, name), target)
        lines.append(f"copied: the file {settings.PACK_FILES[name]} of the shipped pack {pack}")
    language = f"region.{pack}.latex_language"
    if not _optional(language, None):  # the shipped pack names none, or the copy is of an older setup
        babel = tongue or (setup_computer.language() or {}).get("babel")
        if babel:
            settings.set(language, babel)
        else:
            lines.append("the list has no entry for the language of the CV, so a document gets English dates and hyphenation: "
                         f"run `python3 scripts/settings.py set {language} NAME`, with the name of the language for babel")
    own = _optional(f"region.{pack}.pack_date", "")
    if own < new:
        lines.append(f"the shipped pack is newer ({new}) than your copy ({own}). These parts differ: "
                     f"{', '.join(_differ(pack)) or 'none'}. `copy --over` replaces the conventions of your copy "
                     "with the shipped ones: each rule that the user changed is lost. Ask the user first.")
    packs = _optional("profile.regions", [])
    if pack not in packs:
        settings.set("profile.regions", [*packs, pack])
    _record("the shipped pack of the country is copied")
    return [*lines, f"the pack: {pack}", f"the date of the pack: {own}"]


def plain(topic):
    """The name of a topic on the screen."""
    return NAMES.get(topic, topic.replace("_", " "))


def topic_of(name, saved):
    """The topic that a name means: its name on the screen, or its name in the file."""
    return next((topic for topic in saved if name in (topic, plain(topic)) or name.strip().casefold() == plain(topic).casefold()), name)


def numbers(rule):
    """The values of a rule in plain words, in brackets, or an empty text. A number that the text of the rule holds is left out."""
    parts = [WORDS.get(name, {}).get(value) or f"{value} {NUMBERS.get(name, name.replace('_', ' '))}"
             for name, value in rule.get("values", {}).items() if not str(value).isdigit() or not re.search(rf"(?<!\d){value}(?!\d)", rule["rule"])]
    return f" ({', '.join(parts)})" if parts else ""


def said(rule):
    """The text of a rule for the screen: a value has a plain name there, not the name of the file."""
    return re.sub(r"\bthe value ([a-z_.-]*[a-z])", lambda found: "the saved " + VALUES[found[1]] if found[1] in VALUES else found[0], rule)


def _shown(topic, rule, mark=True):
    return f"- {plain(topic)}: {said(rule['rule'])}{numbers(rule)}" + (
        f" Not applied by this version: {rule['not_applied']}" if mark and "not_applied" in rule else "")


def _hosts(rule):
    return len({settings.LINK.fullmatch(link).group(1).lower() for link in rule["links"]})


def rules(which=""):
    """The lines of one screen of rules."""
    pack = _pack()
    _open()
    if settings._check_file("region", pack):  # a copy that was changed by hand
        raise PackError("a value of your copy of the pack is not valid: run `check`, it names the field")
    saved = settings.get(f"region.{pack}.rules")
    if not which:
        weak = {topic: rule for topic, rule in saved.items() if rule["state"] != "confirmed"}
        lines = []
        for sentence, group in ((ONE_SOURCE, [t for t in weak if _hosts(weak[t]) == 1]),
                                (NO_SOURCE, [t for t in weak if _hosts(weak[t]) == 0]),
                                (NOT_AGREED, [t for t in weak if _hosts(weak[t]) > 1])):
            lines += [sentence, *(_shown(topic, weak[topic], mark=False) for topic in group)] if group else []
        marked = [f"- {plain(topic)}: {rule['not_applied']}" for topic, rule in saved.items() if "not_applied" in rule]
        lines += [NOT_APPLIED, *marked] if marked else []
        return lines + [f"{len(saved) - len(weak)} more rules are confirmed by two sources or more: `rules all` shows each rule"]
    topics = {"cv": CV, "letter": LETTER, "all": tuple(saved)}[which]
    lines = [_shown(topic, saved[topic]) for topic in topics if topic in saved]
    fields = {"cv": ("paper", "page_limits", "section_order"), "letter": ("page_limits", "avoid_phrases")}.get(which, ())
    for field in fields:
        value = _optional(f"region.{pack}.{field}", None)
        if value is not None:
            lines.append(f"- the value {field}: {json.dumps(value, ensure_ascii=False)}")
    letter = _optional(f"region.{pack}.example_letter", []) if which == "letter" else []
    return lines + ([EXAMPLE, "", "\n\n".join(letter)] if letter else [])


def _rule(pack, topic):
    saved = settings.get(f"region.{pack}.rules")
    if topic not in saved:
        raise PackError(f"the pack has no rule with this name. The names: {', '.join(map(plain, saved))}")
    return saved[topic]


def change(topic, text=None, name=None, number=None, mark=None):
    """Save a new text, a new number or the mark "not applied" of one rule in the copy of the user."""
    pack = _pack()
    topic = topic_of(topic, settings.get(f"region.{pack}.rules"))
    rule = dict(_rule(pack, topic))
    if mark is not None:
        if not mark.strip():
            raise PackError("not saved: give one sentence that says what is not applied")
        have = rule.get("not_applied", "")  # a mark that the pack holds stays: the sentence of the user is added
        rule["not_applied"] = have if mark.strip() in have else f"{have} {mark.strip()}".strip()
    elif text is not None:
        rule["rule"] = text
    else:
        names = [key for key, value in rule.get("values", {}).items() if str(value).isdigit()]
        if name not in names:
            raise PackError(f"the rule has no number with this name. The names: {', '.join(names) or 'none'}")
        rule["values"] = {**rule["values"], name: str(settings._number(number, 0, 10 ** 6))}
    settings.set(f"region.{pack}.rules.{topic}", rule)
    _record("the user changed a rule of the region")


def photo(answer=None):
    pack = _pack()
    usual = _rule(pack, "photo_personal_data").get("values", {}).get("photo") == USUAL
    if answer is None:
        return "a photo is usual in this region: ask the user" if usual else "a photo is not usual in this region: do not ask"
    if not usual:
        raise PackError("a photo is not usual in this region: no answer is saved")
    settings.set("profile.cv_photo", answer)
    _record("the answer on the photo is saved")
    return "saved: profile.cv_photo. This version puts no photo on a CV by itself: say this to the user"


def sample(text):
    """The problems of the sample letter, or one line with its counts."""
    pack = _pack()
    _open()
    counts = _rule(pack, "letter_counts").get("values", {})
    result = verify_application.check_letter(verify_application.START + "\n" + text + "\n" + verify_application.END, counts)
    problems = result if isinstance(result, list) else []
    held = verify_application.found(_optional(f"region.{pack}.avoid_phrases", []), text)
    problems += [f"the letter holds a phrase that the region avoids: {phrase}" for phrase in held]
    return problems, "" if isinstance(result, list) else result


def documents():
    pack = _pack()
    uses = _optional(f"region.{pack}.documents", {})
    if not uses:
        raise PackError(f"the pack does not say which documents the region uses: region.{pack}.documents")
    made = sorted(name for name, maker in uses.items() if maker == "system")
    return [f"the region uses: {', '.join(sorted(uses))}",
            f"setup and the application command make: {', '.join(made) or 'none'}",
            f"the user gives, the system cannot make them: {', '.join(sorted(set(uses) - set(made))) or 'none'}"]


def tokens(number=None):
    """Add the tokens of the step: the count that the system measured, or a number from a record."""
    _approved()
    total = used() + (settings._number(number, 0, 10 ** 12) if number is not None else setup_state.measure("region") or 0)
    settings.set("setup-state.region_tokens", total)
    return total


def accept(today=None):
    _pack()
    settings.set("setup-state.region_accepted", (today or datetime.date.today()).isoformat())
    _record("the user accepted the rules, the tone and the documents of the region")


def check():
    """Each part of the step that is missing."""
    missing = []
    if not _optional("setup-state.agents_approved", ""):
        missing.append("the approval of the costly steps: show the notice, then `approve`")
    try:
        pack = own_pack()
    except PackError as error:
        return [*missing, str(error)]
    if not _optional(f"region.{pack}.pack_date", ""):
        missing.append("the copy of the pack with its date: `copy`, or the end of the run of the region builder")
    elif pack not in _optional("profile.regions", []):
        missing.append("the name of the pack in the profile: `copy`")
    missing += settings._check_file("region", pack)
    if not _optional("setup-state.region_accepted", ""):
        missing.append("the accept of the user for the rules, the tone and the documents: `accept`")
    return missing


def main(args, stdin=None):
    command, rest = (args[0], args[1:]) if args else ("", [])
    try:
        if command == "notice" and not rest:
            print("\n".join(notice()))
        elif command == "approve" and not rest:
            approve()
            print("approved: the region step and the sources step. The four token values of the limits are saved in the profile")
        elif command == "copy" and rest in ([], ["--over"]):
            print("\n".join(copy(over=bool(rest))))
        elif command == "rules" and rest in ([], ["cv"], ["letter"], ["all"]):
            print("\n".join(rules(*rest)))
        elif command == "rule" and len(rest) == 2:
            change(rest[0], text=rest[1])
            print(f"saved in your copy: the rule {rest[0]}")
        elif command == "value" and len(rest) == 3:
            change(rest[0], name=rest[1], number=rest[2])
            print(f"saved in your copy: the value {rest[1]} of the rule {rest[0]}")
        elif command == "not-applied" and len(rest) == 2:
            change(rest[0], mark=rest[1])
            print(f"saved in your copy: the rule {rest[0]} has the mark \"not applied by this version\", with your sentence")
        elif command == "photo" and rest in ([], ["yes"], ["no"]):
            print(photo(*rest))
        elif command == "sample" and not rest:
            problems, counts = sample((stdin or sys.stdin).read())
            print("\n".join(problems) if problems else f"the sample letter fits the rules: {counts}")
            return 1 if problems else 0
        elif command == "documents" and not rest:
            print("\n".join(documents()))
        elif command == "tokens" and len(rest) <= 1:
            total = tokens(*rest)
            print(f"tokens of this step: {setup_state.of_limit(total, _limit())}")
            _open()
        elif command == "accept" and not rest:
            accept()
            print("accepted: the rules, the tone and the documents of the region")
        elif command == "check" and not rest:
            missing = check()
            print("\n".join(f"missing: {line}" for line in missing) if missing else "the region step is done")
            return 1 if missing else 0
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except Stop:
        print("the token limit of the agents is reached: save and stop. All that was saved stays saved. "
              "To change the limit: python3 scripts/settings.py set profile.limits.agents_week_tokens NUMBER")
        return STOP
    except (PackError, settings.SettingsError) as error:
        print(f"setup: {error}", file=sys.stderr)
        return 1
    except ValueError:
        print("setup: not saved, the value is not a number", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
