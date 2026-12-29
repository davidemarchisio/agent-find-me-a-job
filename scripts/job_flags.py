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
    True when the place field names a place and no place of the user, and the user named towns only. For the
    test "a source works" of setup: the search leaves this to the scorer.
too_old(posted, today)
    True when the ad is older than profile.search.max_ad_days (0: no age limit). An ad with no date stays.
pay_reason(text)
    "unpaid" when the stated pay holds a word of the packs for no pay and the profile has a pay
    floor, else None. No amount is compared here: the scorer judges each other stated pay against
    the pay floor, as a hard requirement. With no floor in the profile an unpaid job stays too.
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
    """A field of the shipped word file that no pack adds to: a dict."""
    with open(os.path.join(settings.path("repo"), *job_state.SHIPPED), encoding="utf-8") as f:
        return json.load(f).get(field) or {}


def outside(place):
    text = _fold(place if isinstance(place, str) else "")
    places = [_fold(entry) for entry in _optional("profile.places", []) or [] if isinstance(entry, str)]
    if not text or not places or _holds(text, job_state.folded("work_words")) or _holds(text, _home() | set(places)):
        return False
    names = {code: {_fold(name) for name in found} for code, found in _shipped("country_words").items()}
    wanted = {str(code).upper() for pack in _optional("profile.regions", []) for code in _optional(f"region.{pack}.countries", [])}
    for entry in places:
        wanted |= {code for code, found in names.items() if _holds(entry, found)}
        wanted |= {code for group, codes in _shipped("place_groups").items() if _holds(entry, {_fold(group)}) for code in codes}
    named = {code for code, found in names.items() if _holds(text, found)}
    return bool(named) and not named & wanted


def not_a_place_of_the_user(place):
    """True when the place field of a lead names a place and no place of the user, and each place of the user is a
    town: no place of the user names a country, a group of countries or a pack. For the test "a source works" of
    setup only, where no model reads the ad. The search does not use it: a town close to a place of the user fits, and
    the scorer judges that by the ad. A field with no place or with a word for remote work is never not_a_place_of_the_user."""
    text = _fold(place if isinstance(place, str) else "")
    work = job_state.folded("work_words")
    places = [_fold(entry) for entry in _optional("profile.places", []) or [] if isinstance(entry, str)]
    towns = {job_state.cities().get(entry, entry) for entry in places if entry and not _holds(entry, work)}
    if not text or not towns or _holds(text, work):
        return False
    wide = _home() - job_state.folded("big_cities") | {_fold(group) for group in _shipped("place_groups")}
    wide |= {_fold(name) for found in _shipped("country_words").values() for name in found}
    if any(_holds(town, wide) for town in towns):
        return False
    first = _fold(place.split(",")[0])
    return not _holds(text, towns) and job_state.cities().get(first, first) not in towns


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


def hard_requirement(hard, flagged):
    text = f" {_fold(str(hard.get('quote')) + ' ' + str(hard.get('why')))} "
    if flagged:  # the ad tries to instruct the model, so its drop may be planted
        return "needs_check", "hard_req on a flagged ad"
    if any(f" {_fold(name)} " in text for name in _optional("profile.licences", [])):
        return "needs_check", "hard_req with a licence of the profile"
    return "dropped", "hard_req"


def seniority(title):
    return job_levels.level(title)
