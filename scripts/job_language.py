#!/usr/bin/env python3
"""The language of an ad, from lists of common words. The lists are data: no name is in code.

A pack gives its lists in the field language_words of its region file: the name of a
language and its common words, with one space between two words. A pack with no such
field gets the shipped lists (the file SHIPPED in the folder of the packs).

lists(pack)                 each language name and its set of words
language(lead, text, pack)  the name for the task title: the language that the lead
                            names when the lists know it, else the language with the
                            most words in the text. With no word, or with the same
                            count: the first language of the lists.
names(pack)                 the names that a task title may hold: the languages of
                            the profile, then the languages of the lists
"""
import json
import os
import re

import settings

SHIPPED = ("regions", "language-words.json")
FIELD = "language_words"
WORD = re.compile(r"[^\W\d_]+")


def lists(pack):
    try:
        found = settings.get(f"region.{pack}.{FIELD}")
    except settings.SettingsError as error:
        if not str(error).startswith("missing"):
            raise
        found = None
    if not found:  # no field, or an empty one
        with open(os.path.join(settings.path("repo"), *SHIPPED), encoding="utf-8") as f:
            found = json.load(f)[FIELD]
    return {name: set(words.casefold().split()) for name, words in found.items()}


def language(lead, text, pack):
    known = lists(pack)
    if lead.get("language") in known:
        return lead["language"]
    found = WORD.findall((text or "").casefold())
    return max(known, key=lambda name: sum(word in known[name] for word in found))


def names(pack):
    try:
        own = list(settings.get("profile.languages"))
    except settings.SettingsError as error:
        if not str(error).startswith("missing"):
            raise
        own = []
    return list(dict.fromkeys([*own, *lists(pack)]))
