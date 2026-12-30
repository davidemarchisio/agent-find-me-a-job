#!/usr/bin/env python3
"""The title levels: the one list is in the profile, and each part of the search reads it here.

The field profile.targets.levels holds entries of a level (a number, higher is more
senior) and its words, in the languages of the user. Setup builds the list. No word
and no level is in code. A profile with no list gives level 0 for each title.

level(title)       the highest level of a level word in the title, 0 with none
words(title)       the level words of the title: the duplicate check keeps two titles
                   with other words apart, also when their level is the same
floor()            the lowest level of the target titles: the filter of the higher
                   levels keeps a title from this level up
words_from(level)  the words from a level up, as the profile writes them: for a prompt
excluded_levels()  the levels that the user takes no job of (profile.targets.excluded_levels). This
                   is the one place of that answer: the search (job_pass) and the text of the scorer
                   (job_scorer.person) read it here
excluded(title)    the word of the title that names an excluded level, or None. The highest level word
                   of a title counts. A title with no level word names no level

named(words, title)  True when the title holds the words, in one of their forms
short(words)       the words with no word that is only another form of a word before it: for a screen

A word matches as a whole word, or as whole words when it has more than one. Its plural, its female form
and its short forms match too (FORMS): a word that ends with -o also finds -i, -a, -e, "-o/a", "-oa" (the
address of an ad) and "-*". A word with fewer than four letters has no other form.
A level word inside a phrase with another meaning names no level: "Quadri elettrici" are electrical panels and no
level "Quadro". The phrases are the field no_level_phrases of regions/ad-words.json, and of each pack of the user.
"""
import functools
import re

import settings
from job_state import _fold, folded as phrases, gender

KEY = "profile.targets.levels"
EXCLUDED = "profile.targets.excluded_levels"


# The regular endings, folded, in groups: setup writes an irregular form into the list of the user. A word with one ending of a group is the same word with each other ending of it.
FORMS = (
    ("o", "a", "i", "e", "os", "as", "oa", "oi", "ea", "ei", "ie", "\u0259"),  # Italian and Portuguese; two endings: a stroke lost in an address
    ("io", "ia", "i", "ie", "ioa"), ("co", "ca", "ci", "chi", "che"), ("tore", "tori", "trice", "trici"),
    ("r", "ra", "res", "ras"),  # Portuguese
    ("", "s", "in", "innen"), ("or", "oren"), ("nt", "nten"), ("nde", "nder", "nden"), ("llte", "llter", "llten"),  # English and German
    ("kraft", "krafte"), ("ling", "linge"), ("y", "ies"))
STEM = 6  # a word cut at a star ("-*") counts from this length: a shorter one can be another word
TAG = r"(?: (?:a|e|i|o|r|s|as|es|os|in|innen))? "  # between two words of a level word: the rest of "-o/a" or "-er/in"


def fold(text):
    """A title or a word in the form that is compared: no gender tag, small letters, one space."""
    return _fold(gender().sub(" ", text or ""))


def _list(key=KEY):
    try:
        return settings.get(key)
    except settings.SettingsError as error:
        if not str(error).startswith("missing"):
            raise
        return []


def _forms(word):
    """One folded word with its other forms."""
    out = {word}
    if len(word) > 3:
        for group in FORMS:
            for ending in group:
                stem = word[:len(word) - len(ending)]
                if word.endswith(ending) and len(stem) > 2:
                    out |= {stem + other for other in group}
                    if group is FORMS[0] and len(stem) >= STEM:
                        out.add(stem)
    return out


@functools.lru_cache(maxsize=None)
def _pattern(folded):
    return re.compile(r"(?<!\S)" + TAG.join("(?:%s)" % "|".join(sorted(map(re.escape, _forms(word)))) for word in folded.split())
                      + r"(?!\S)")


def named(words, title):
    folded = fold(words)
    return bool(folded) and bool(_pattern(folded).search(fold(title)))


def short(words):
    out = []
    for word in words:
        if not any(named(before, word) and named(word, before) for before in out):
            out.append(word)
    return out


def _found(title):
    """Each level word of the title as (level, the word as the profile writes it)."""
    rest = fold(title)
    for phrase in phrases("no_level_phrases"):
        rest = _pattern(phrase).sub(" ", rest)
    return [(entry["level"], word) for entry in _list() for word in entry["words"] if named(word, rest)]


def level(title):
    return max((number for number, _ in _found(title)), default=0)


def words(title):
    return tuple(sorted({fold(word) for _, word in _found(title)}))


def floor():
    return min((level(title) for title in settings.get("profile.targets.titles")), default=0)


def words_from(lowest):
    return [word for entry in sorted(_list(), key=lambda entry: entry["level"])
            if entry["level"] >= lowest for word in entry["words"]]


def excluded_levels():
    return _list(EXCLUDED)


def excluded(title):
    highest, word = max(_found(title), default=(None, None))
    return word if highest in excluded_levels() else None
