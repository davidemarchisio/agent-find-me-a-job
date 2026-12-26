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
    Why a stated pay is under the pay floor of the profile, else None. The pay is compared only
    when it names the currency of the floor and one of hour, month and year. The top of a range
    counts. With no floor in the profile no pay is compared, and an unpaid job stays too.
hard_requirement(hard, flagged)
    (status, label) for a hard requirement that the scorer found. The job is dropped. It goes to
    the list of jobs that the user must judge ("needs_check") when the ad tried to instruct the
    model, or when the requirement names a licence of the profile: the user holds it.
seniority(title)
    The level of a title (job_levels.level).
"""
import datetime as dt
import json
import re

import job_levels
import job_state
import settings
from job_state import _fold

PERIODS = {"hour": "pay_hour_words", "month": "pay_month_words", "year": "pay_year_words"}
WEEKS, MONTHS = 52, 12  # of a year
# The marks of a currency. A code of three letters is its own mark.
MARKS = {"€": "EUR", "£": "GBP", "r$": "BRL", "us$": "USD", "$": "USD", "zł": "PLN", "¥": "JPY", "₹": "INR"}
CODES = ("EUR", "GBP", "USD", "BRL", "CHF", "PLN", "SEK", "NOK", "DKK", "CZK", "CAD", "AUD", "JPY", "INR", "TRY")
NUMBER = r"(?:\d{1,3}(?:[.,' ]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)(?:\s?k\b)?"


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


def _amount(text):
    """The number of an amount: 45.000, 45,000.00, 14,50 and 45k."""
    text = text.casefold().strip()
    times = 1000 if text.endswith("k") else 1
    text = text.rstrip("k").strip()
    cents = re.search(r"[.,](\d{1,2})$", text)
    whole = re.sub(r"\D", "", text[:cents.start()] if cents else text)
    return (int(whole) + (int(cents.group(1).ljust(2, "0")) / 100 if cents else 0)) * times


def stated_pay(text):
    """(top amount, currency, period) of a stated pay, or None when one of the three is not clear."""
    text = (text or "").casefold()
    codes = sorted({*CODES, str(_optional("profile.targets.pay_floor.currency", "")).upper()} - {""})
    mark = "|".join([*map(re.escape, sorted(MARKS, key=len, reverse=True)), *(rf"\b{code.lower()}\b" for code in codes)])
    found = None
    for money in re.finditer(rf"(?:(?:{mark})\s*)?(?P<n>{NUMBER})(?:[^\d\n]{{1,8}}?(?P<m>{NUMBER}))?(?:\s*(?:{mark}))?", text):
        found = re.search(mark, money.group())
        if found:
            break
    if not found:
        return None
    periods = [period for period, field in PERIODS.items()
               if any(re.search(rf"(?<![^\W\d_]){re.escape(word.casefold())}(?![^\W\d_])", text)
                      for word in job_state.pack_words(field))]
    if len(periods) != 1:
        return None
    top = max(_amount(money[name]) for name in ("n", "m") if money[name])
    return top, MARKS.get(found.group(), found.group().upper()), periods[0]


def _year(amount, period):
    hours = settings.get("profile.search.hours_week")
    return amount * {"hour": hours * WEEKS, "month": MONTHS, "year": 1}[period]


def pay_reason(text):
    floor = {name: _optional(f"profile.targets.pay_floor.{name}") for name in ("amount", "currency", "period")}
    if not text or not all(floor.values()):
        return None
    if _holds(_fold(text), job_state.folded("unpaid_words")):
        return "unpaid"
    pay = stated_pay(text)
    if not pay or pay[1] != floor["currency"].upper():
        return None
    return "under the pay floor" if _year(pay[0], pay[2]) < _year(floor["amount"], floor["period"]) else None


def hard_requirement(hard, flagged):
    text = f" {_fold(str(hard.get('quote')) + ' ' + str(hard.get('why')))} "
    if flagged:  # the ad tries to instruct the model, so its drop may be planted
        return "needs_check", "hard_req on a flagged ad"
    if any(f" {_fold(name)} " in text for name in _optional("profile.licences", [])):
        return "needs_check", "hard_req with a licence of the profile"
    return "dropped", "hard_req"


def seniority(title):
    return job_levels.level(title)
