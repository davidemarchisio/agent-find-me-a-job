#!/usr/bin/env python3
"""The script of a text: the writing system of its letters, such as LATIN, CYRILLIC, GREEK, ARABIC or CJK.

Python:  main_script(text)  the script of most letters of the text; None for a text with no letter
         off(text)          the reason, when the text is mainly in a script that the user switched off; if not: None.
                            The text can be HTML: its tags do not count
Command: text_script.py FILE        exit 3 with the reason, when the text of the file (an ad) is mainly in a script
                                    that the user switched off. Then no document is made for that ad

This version works only with languages written in Latin letters. The start step of setup finds
another script and, after the "ok" of the user, saves its name in the field profile.scripts_off.
The search and the source test of setup ask off() and take in no ad that is mainly in such a script.
The tailoring skill asks the command for an ad that the user gives by hand.

The name of a script is the first word of the Unicode name of its letters. The two syllable scripts
of Japanese count as CJK, so one name covers a Japanese text.

Test: python3 scripts/test_setup_start.py
"""
import collections
import html
import re
import sys
import unicodedata

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import settings  # noqa: E402

FIELD = "profile.scripts_off"
LATIN = "LATIN"
SAME = {"HIRAGANA": "CJK", "KATAKANA": "CJK", "KATAKANA-HIRAGANA": "CJK"}
TAG = re.compile(r"<[^>]*>")  # the text of an ad can be HTML: the names of its tags are no words of the ad
REASON = ("the ad is mainly in a script that is switched off ({script}): the search would take different jobs "
          "for one job and drop them with no message")


def _count(text):
    """The number of letters of each script."""
    found = collections.Counter()
    for char in unicodedata.normalize("NFKC", text or ""):
        if char.isalpha():
            name = unicodedata.name(char, "").split(" ")[0]
            found[SAME.get(name, name)] += 1
    return found


def main_script(text):
    found = _count(text).most_common(1)
    return found[0][0] if found else None


def off(text):
    try:
        names = settings.get(FIELD)
    except settings.SettingsError:
        return None
    found = _count(html.unescape(TAG.sub(" ", text or "")))
    for name in names:
        if found[name] * 2 > sum(found.values()):
            return REASON.format(script=name)
    return None


def main(args):
    if len(args) != 1:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        with open(settings.given(args[0]), encoding="utf-8") as f:
            reason = off(f.read())
    except (OSError, ValueError) as error:  # the text of the error holds a path: only its kind is printed
        print(f"script: the file cannot be read as text ({type(error).__name__})", file=sys.stderr)
        return 1
    if reason:
        print(reason)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
