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
import json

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
