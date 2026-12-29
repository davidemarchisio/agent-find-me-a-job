#!/usr/bin/env python3
"""The check for instructions in an ad, in each language that has its phrases.

An ad is untrusted text. The third-party file posting_guard.py removes hidden text and
flags each line that looks like an instruction to an agent. Its patterns are English.
This file adds the phrases of other languages and changes nothing else: the same call,
the same findings, the same command options. The phrases are data, not code: the file
SHIPPED in the folder of the packs holds the languages of no one shipped pack, and a
pack holds the phrases of its language in the field guard_phrases of its region file.
The check uses the shipped phrases and the phrases of each pack of the user. For an ad
in a language with no phrases the check is weaker: it still removes hidden text, and it
flags only the phrases that it has. languages() names the languages.

A phrase is one regular expression of Python, compared with no regard to capital
letters. A phrase that is no expression is left out: the check never stops a search.

guard(raw, mode)    the cleaned text and the findings; mode is "html", "text" or "auto"
phrases(packs)      each language and its phrases: the shipped ones, then those of the
                    packs (none named: the packs of the profile)
languages(packs)    English, then the languages of phrases(packs)
main(argv)          the command of posting_guard.py, with the phrases of this file

Usage: python3 scripts/job_guard.py [--in FILE] [--html|--text] [--out FILE] [--json]
"""
import json
import os
import re
import sys

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import posting_guard  # noqa: E402
import settings  # noqa: E402

SHIPPED = ("regions", "guard-phrases.json")
FIELD = "guard_phrases"


def phrases(packs=None):
    """{language: [phrase]}: the shipped phrases, then the phrases of each pack. A pack that cannot be
    read gives none: with no personal folder the check still has the shipped phrases."""
    with open(os.path.join(settings.ROOT, *SHIPPED), encoding="utf-8") as f:
        found = {name: list(lines) for name, lines in json.load(f)[FIELD].items()}
    try:
        packs = settings.get("profile.regions") if packs is None else packs
    except (settings.SettingsError, OSError):
        packs = []
    for pack in packs:  # a pack with no phrases, or one that cannot be read, stops no other pack
        try:
            for name, lines in settings.get(f"region.{pack}.{FIELD}").items():
                found[name] = found.get(name, []) + [line for line in lines if line not in found.get(name, [])]
        except (settings.SettingsError, OSError, AttributeError, TypeError):
            continue
    return found


def languages(packs=None):
    return ("English", *phrases(packs))


def _patterns(packs=None):
    compiled = []
    for lines in phrases(packs).values():
        for line in lines:
            try:
                compiled.append(re.compile(line, re.I))
            except (re.error, TypeError):
                pass
    return compiled


def _with_patterns(call, *args):
    """Runs a call of the third-party file with the phrases of each language."""
    english = posting_guard.INSTRUCTION_PATTERNS
    posting_guard.INSTRUCTION_PATTERNS = english + _patterns()
    try:
        return call(*args)
    finally:
        posting_guard.INSTRUCTION_PATTERNS = english


def guard(raw, mode="auto"):
    return _with_patterns(posting_guard.guard, raw, mode)


def main(argv=None):
    return _with_patterns(posting_guard.main, [settings.given(word) for word in (sys.argv[1:] if argv is None else argv)])


if __name__ == "__main__":
    sys.exit(main())
