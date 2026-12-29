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

A word matches as a whole word, or as whole words when it has more than one.
"""
import settings
from job_state import _fold, gender

KEY = "profile.targets.levels"
EXCLUDED = "profile.targets.excluded_levels"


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


def _found(title):
    """Each level word of the title as (level, folded word)."""
    text = f" {fold(title)} "
    return [(entry["level"], fold(word)) for entry in _list() for word in entry["words"]
            if f" {fold(word)} " in text]


def level(title):
    return max((number for number, _ in _found(title)), default=0)


def words(title):
    return tuple(sorted({word for _, word in _found(title)}))


def floor():
    return min((level(title) for title in settings.get("profile.targets.titles")), default=0)


def words_from(lowest):
    return [word for entry in sorted(_list(), key=lambda entry: entry["level"])
            if entry["level"] >= lowest for word in entry["words"]]


def excluded_levels():
    return _list(EXCLUDED)


def excluded(title):
    text = f" {fold(title)} "
    found = [(entry["level"], word) for entry in _list() for word in entry["words"] if f" {fold(word)} " in text]
    highest, word = max(found, default=(None, None))
    return word if highest in excluded_levels() else None
