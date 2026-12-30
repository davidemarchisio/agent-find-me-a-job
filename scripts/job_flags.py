#!/usr/bin/env python3
"""The filters of the search that need no model: each one reads its values from the settings.

No place, no word and no amount is in code. The words of a country come from the packs of the
user and from the shipped words (job_state.pack_words). The amounts come from the profile.

low_competition(lead, source, language, aliases)
    True when the lead says so or one signal holds: the source is the job board of an employer
    (a source name that starts with "ats:"), the city is named and is not a big city of a pack,
    the ad is in a language that a pack names for this, or the title is on the title list.
foreign(place)
    True when the place holds a foreign place of a pack and no country name or big city of a pack.
outside(place)
    True when the place field of a lead names a country and no place of the user: the user named places
    (profile.places), the field holds a country name of the shipped word file (country_words), and none of
    the named countries is a country of a pack of the user, a country that a place of the user names, or a
    country of a group that a place of the user names (place_groups: EU, Europe, DACH and others). A field
    with a word for remote work, with a place of the user or with a name of a pack is never outside: the
    ad decides there, and the scorer reads it. A field that names no known country is never outside.
not_a_place_of_the_user(place)
    True when the place field names a place and no place of the user, and the user named towns only. The test
    "a source works" of setup drops such an ad, but not an ad of a search of the site for a town of the user. The search
    drops none for this: a town around a place of the user fits. There
    the scorer must name that place (names_a_town_of_the_user), or the job gets a flag and a lower score (job_pass).
not_opened(title, place)
    True when a list gives no text of an ad and the ad is not worth a request: the title names a level that the
    user excluded (job_levels.excluded) and no title that the user wants, or the place is outside(place).
search_towns(pack)
    The towns of the user, with their local names, for the address of a source that has a search by place.
too_old(posted, today)
    True when the ad is older than profile.search.max_ad_days (0: no age limit). An ad with no date stays.
pay_reason(text)
    "unpaid" when the stated pay holds a word of the packs for no pay and the profile has a pay
    floor, else None. No amount is compared here: the scorer judges each other stated pay against
    the pay floor, as a hard requirement. With no floor in the profile an unpaid job stays too.
lowest_only(text)
    True when a stated pay is one amount after a word for a lowest pay ("from", "mindestens", the shipped
    list lowest_pay_words), and no range: then the ad states no highest pay.
net_pay(text)
    True when a stated pay is after tax only (the shipped lists net_pay_words and gross_pay_words): it cannot be
    compared with the lowest pay of the user, which is before tax.
about_pay(text)
    True when a text speaks of money: it holds a sign or the name of a currency, or a word for a pay (the shipped
    list pay_words). "At least 1000 hours of SAP" is an amount and no pay.
reserved(text)
    The sentence of an ad that says that the job can be for people of a protected category only (a disability; in Italy
    the law 68/99), else None. The phrases are the field reserved_phrases of each pack of the user. A sentence counts when
    it holds a phrase of "reserved", or a phrase of "reserved_unless_friendly" and none of "friendly" (an ad that is open
    to these people too). A copy of a pack with no such field gets the phrases of the shipped pack of the same name, so
    an older copy has them too. A pack with none finds nothing. It drops no job and changes no score.
about_reserved(quote, text)
    True when a quote of an ad is such a sentence, or holds a word of the phrase that makes it one ("schwerbehinderte
    Menschen"). Another requirement of the ad is not about it.
hard_requirement(hard, flagged)
    (status, label) for a hard requirement that the scorer found. The job is dropped. It goes to
    the list of jobs that the user must judge ("needs_check") when the ad tried to instruct the
    model, or when the requirement names a licence of the profile: the user holds it.
seniority(title)
    The level of a title (job_levels.level).
"""
import datetime as dt
import functools
import json
import os
import re
import unicodedata

import job_levels
import job_state
import settings
from job_state import _fold


def _optional(key, default=None):
    try:
        return settings.get(key)
    except settings.SettingsError as error:
        if not str(error).startswith("missing"):
            raise
        return default


def load_aliases(path=None):
    """{track: [title, ...]} of the title list. A missing or unreadable file raises, so the search stops and does not rank without it."""
    with open(path or settings.path("titles"), encoding="utf-8") as f:
        return json.load(f)["tracks"]


def is_alias(title, aliases):
    words = f" {job_levels.fold(title)} "
    return any(f" {job_levels.fold(alias)} " in words for titles in aliases.values() for alias in titles)


def _holds(text, words):
    """True when the folded text holds one of the folded words as whole words."""
    return any(f" {word} " in f" {text} " for word in words)


def _home():
    """The names of the countries and the big cities of the packs, folded."""
    names = {_fold(name) for pack in _optional("profile.regions", [])
             for name in _optional(f"region.{pack}.country_names", [])}
    return names | job_state.folded("big_cities")


def _small_city(place):
    """True for a named city that is not a big one. A part of a big city counts as that city: its name comes first.
    A country, a region or a place of work at home names no city, so it is no signal."""
    city = _fold(place.split(",")[0] if isinstance(place, str) else "")
    city = job_state.cities().get(city, city)
    no_city = _home() - job_state.folded("big_cities") | job_state.folded("no_city_words") | job_state.folded("work_words")
    named = bool(city) and not _holds(city, job_state.folded("work_words")) and city not in no_city
    big = job_state.folded("big_cities")
    big = big | {other for other, name in job_state.cities().items() if name in big}
    return named and bool(big) and not any(city == name or city.startswith(name + " ") for name in big)


def low_competition(lead, source, language, aliases):
    # shortcut: judged by the source of this lead, not by each place where the job is; a job that is also on a large
    # job board keeps the flag
    return bool(lead.get("low_competition")) or source.startswith("ats:") or _small_city(lead.get("location")) \
        or language in job_state.pack_words("low_competition_languages") or is_alias(lead["title"], aliases)


def foreign(place):
    text = _fold(place if isinstance(place, str) else "")
    return _holds(text, job_state.folded("foreign_places")) and not _holds(text, _home())


@functools.lru_cache(maxsize=None)
def _shipped(field):
    """A field of the shipped word file that no pack adds to."""
    with open(os.path.join(settings.path("repo"), *job_state.SHIPPED), encoding="utf-8") as f:
        return json.load(f).get(field) or {}


def _country_names():
    """{the code of a country: its names, folded}, of the shipped word file."""
    return {code: {_fold(name) for name in found} for code, found in _shipped("country_words").items()}


def wanted_countries():
    """The codes of the countries where the user looks: those of the packs, and those that a place of the user names."""
    names = _country_names()
    wanted = {str(code).upper() for pack in _optional("profile.regions", []) for code in _optional(f"region.{pack}.countries", [])}
    for entry in (_fold(entry) for entry in _optional("profile.places", []) or [] if isinstance(entry, str)):
        wanted |= {code for code, found in names.items() if _holds(entry, found)}
        wanted |= {code for group, codes in _shipped("place_groups").items() if _holds(entry, {_fold(group)}) for code in codes}
    return wanted


def outside(place):
    text = _fold(place if isinstance(place, str) else "")
    places = [_fold(entry) for entry in _optional("profile.places", []) or [] if isinstance(entry, str)]
    if not text or not places or _holds(text, job_state.folded("work_words")) or _holds(text, _home() | set(places)):
        return False
    named = {code for code, found in _country_names().items() if _holds(text, found)}
    return bool(named) and not named & wanted_countries()


def _towns():
    """The towns of the user, each in all its spellings. Empty when a place of the user is wider than a town: it names a
    country, a group of countries or a pack. A place with a word for remote work is no town."""
    work = job_state.folded("work_words")
    places = [_fold(entry) for entry in _optional("profile.places", []) or [] if isinstance(entry, str)]
    towns = {entry for entry in places if entry and not _holds(entry, work)}
    names = {job_state.cities().get(entry, entry) for entry in towns}  # each name of a town counts, in both directions
    towns |= names | {other for other, name in job_state.cities().items() if name in names}
    wide = _home() - job_state.folded("big_cities") | {_fold(group) for group in _shipped("place_groups")}
    wide |= {_fold(name) for found in _shipped("country_words").values() for name in found}
    return set() if any(_holds(town, wide) for town in towns) else towns


def search_towns(pack):
    """The towns of the user for a search address with a place: each town one time, as the pack writes it
    (region.<pack>.city_names), else as the user wrote it. Empty when a place of the user is wider than a town."""
    if not _towns():
        return []
    local = {_fold(other): name for other, name in _optional(f"region.{pack}.city_names", {}).items()}
    work = job_state.folded("work_words")
    named = [local.get(_fold(entry), entry) for entry in _optional("profile.places", []) if _fold(entry) and not _holds(_fold(entry), work)]
    return list({_fold(town): town for town in named}.values())


def names_a_town_of_the_user(text):
    """True when the text names a town of the user, in one of its spellings."""
    folded, towns = _fold(text if isinstance(text, str) else ""), _towns()
    first = _fold(text.split(",")[0]) if isinstance(text, str) else ""
    return bool(folded) and (_holds(folded, towns) or job_state.cities().get(first, first) in towns)


def not_a_place_of_the_user(place):
    """True when the place field of a lead names a place and no place of the user, and each place of the user is a
    town (_towns). A field with no place or with a word for remote work is never not_a_place_of_the_user."""
    text = _fold(place if isinstance(place, str) else "")
    return bool(text and _towns()) and not _holds(text, job_state.folded("work_words")) and not names_a_town_of_the_user(place)


def not_opened(title, place):
    if job_levels.excluded(title) and not any(job_levels.named(wanted, title) for wanted in _optional("profile.targets.titles", [])):
        return True
    return outside(place)


def too_old(posted, today):
    days = settings.get("profile.search.max_ad_days")
    try:
        day = dt.date.fromisoformat(str(posted)[:10])
    except ValueError:
        return False
    return bool(days) and (today - day).days > days


def pay_reason(text):
    floor = [_optional(f"profile.targets.pay_floor.{name}") for name in ("amount", "currency", "period")]
    if text and all(floor) and _holds(_fold(text), job_state.folded("unpaid_words")):
        return "unpaid"
    return None


def lowest_only(text):
    """Amounts below 1000 (a pay for one hour) are left to the model: a small number can be a time or a count."""
    amount = r"\d{1,3}(?:[.,'’\s]\d{3})+|\d{4,}"
    words = "|".join(re.escape(word) for word in _shipped("lowest_pay_words"))
    text = text if isinstance(text, str) else ""
    return len(re.findall(amount, text)) == 1 and bool(re.search(rf"\b(?:{words})\b[^\d.!?;]{{0,60}}(?:{amount})", text, re.I))


def net_pay(text):
    """True when the words of a pay say that it is after tax, and none of them says that an amount is before tax."""
    text = _fold(re.sub(r"\.net\b", " ", text, flags=re.I) if isinstance(text, str) else "")  # .NET is no pay
    return _holds(text, set(map(_fold, _shipped("net_pay_words")))) and not _holds(text, set(map(_fold, _shipped("gross_pay_words"))))


def about_pay(text):
    own = _optional("profile.targets.pay_floor.currency", "")
    return bool(re.search("[€$£]", text)) or _holds(_fold(text), {_fold(word) for word in [*_shipped("pay_words"), own] if word})


# The end of a sentence: an empty line, a new line that starts with no small letter, or a mark and a capital letter. The dot
# of a short form of one letter ("L. 68/99", "D. Lgs.") is no end.
SENTENCE = re.compile(r"\n\s*\n|\n(?=\s*[^\sa-zà-öø-ÿ])|(?<=[.!?])(?<!\b\w\.)\s+(?=[A-ZÀ-ÖØ-Þ])")
QUOTE_MAX = 190  # characters of a long sentence that are given: the flag of a job is cut at 200 (job_pass.REASON_MAX)


def _reserved_phrases(pack):
    found = _optional(f"region.{pack}.reserved_phrases")
    if found is None:  # an own pack, or a copy that is older than the field
        try:
            with open(os.path.join(settings.path("repo"), "regions", pack, settings.PACK_FILES["region"]), encoding="utf-8") as f:
                found = json.load(f).get("reserved_phrases")
        except (OSError, ValueError):
            found = None
    return found or {}


def _match(phrases, sentence):
    """The first match of a phrase. A phrase that is no expression is left out: it never stops a search."""
    for phrase in phrases:
        try:
            match = re.search(phrase, sentence, re.I)
        except re.error:
            continue
        if match:
            return match
    return None


def _reserved(text):
    """(the sentence, the match of its phrase) for each such sentence of a text."""
    lists = [_reserved_phrases(pack) for pack in _optional("profile.regions", []) or []]
    for part in SENTENCE.split(unicodedata.normalize("NFC", text if isinstance(text, str) else "")):
        sentence = " ".join(part.split())
        for phrases in lists:
            match = _match(phrases.get("reserved", []), sentence)
            if not match and not _match(phrases.get("friendly", []), sentence):
                match = _match(phrases.get("reserved_unless_friendly", []), sentence)
            if match:
                yield sentence, match


def reserved(text):
    for sentence, match in _reserved(text):
        end = max(match.end(), QUOTE_MAX)
        return sentence[:end] if end == QUOTE_MAX else sentence[:end][-QUOTE_MAX:].split(" ", 1)[-1]
    return None


def about_reserved(quote, text):
    if reserved(quote):
        return True
    words = " ".join(unicodedata.normalize("NFC", quote).split()).lower()
    for sentence, match in _reserved(text):
        start = sentence.lower().find(words) if words else -1
        if start >= 0 and start < match.end() and match.start() < start + len(words):
            return True
    return False


def hard_requirement(hard, flagged):
    text = f" {_fold(str(hard.get('quote')) + ' ' + str(hard.get('why')))} "
    if flagged:  # the ad tries to instruct the model, so its drop may be planted
        return "needs_check", "hard_req on a flagged ad"
    if any(f" {_fold(name)} " in text for name in _optional("profile.licences", [])):
        return "needs_check", "hard_req with a licence of the profile"
    return "dropped", "hard_req"


def seniority(title):
    return job_levels.level(title)
