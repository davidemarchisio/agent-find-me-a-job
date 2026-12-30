"""One pass of the search: take the leads in, score each waiting role, rank the open roles.

The sources and the scorer are given by the caller (scripts/job_run.py). No place, no word and no
amount of a person is in this file: they come from the settings, through the scripts of the filters.

A source is {"name", "enabled", "fetch"}; fetch() returns leads. A lead is a dict: company, title,
location, url, posted, deadline, jd (the text of the ad), jd_format ("html" by default, or "text"),
language, pack (the pack of its source; with none, the first pack of the user), low_competition,
seniority, spacing_blocked, stand_in (true: the company is the name of the source, so another link
is another job), page (the page of the ad, when the reader of its source opened it already: {"status", "text"} or
{"error"}), and the data of a card: employer_page or company_url, contact, pay or
salary, relocation. A lead with "refused" (the reason) is not taken in: its source gets the reason.
Intake, for each lead:
- The place filter is for one kind of source only: a source with "place_filter": True
  (job_sources.search_sources: a list of each job of a board, with no country field). A lead of
  such a source with a place abroad (job_flags.foreign) is not taken in.
- The places of the user (profile.places) are a rule of the intake, for each source but the leads by
  hand: a lead whose place field names a country and no place of the user (job_flags.outside) is not
  taken in. Its ad is not read and no model is called for it. A lead with no place, with a place that
  names no known country or with a word for remote work is taken in: the scorer judges it by its ad.
- A lead with no ad text whose title names a level that the user excluded (job_flags.not_opened) is not taken in: its
  page is not read. When the source gives the text of the ad, the text decides, see below.
- The profile has no age limit by default (profile.search.max_ad_days is 0). When the user sets a
  number, a lead from a source (not a lead by hand, the source HAND) with an ad that is older
  (job_flags.too_old) is not taken in.
- The check for instructions in an ad (job_guard) removes hidden text and flags instructions. They
  are flagged, not cut.
- A lead with no ad text gets its page read: fetch(url) -> (status, page), the page reader of
  job_fetch by default. A page that cannot be read leaves the role at no_jd with the reason, and so
  does a link to a site that the user switched off: the role keeps its title and its link. It is
  not scored, and the next pass tries again. The ad is the whole text of the page.
- `applied` holds employer|title keys (job_applied.title_key), or {key: date or None}
  (job_applied.fetch), so that dated applications count for the company limit (job_spacing).

Scoring: scorer(ads) gets up to BATCH ad texts (each cut to JD_MAX characters) and returns one
answer for each ad, in the same order. An answer is
    {"parts": {must, work, level, domain, practical}, "place": {"fits", "remote", "quote"},
     "ad_level": {"level", "quote"}, "flags": [{"flag", "quote"}], "strengths", "gaps",
     "missing_specialism": {"what", "quote"}, "quotes": {the five parts}}
and this file adds the parts to the fit. A missing specialism whose quote is in the ad caps the fit at CAP
and is the first gap: it lowers a score and removes no job. A job in another field than the person (the part
"must" is MISMATCH or less, the lowest band of the scorer) has the fit FAR at most, so the other parts never lift
it to just below the limit of a card; when this lowers a score, its first gap says so. A job outside the places of the profile (profile.places) is
dropped when the quote is in the ad, or when its place field names no town of the user too. With no such quote it gets a
flag, and its fit is CAP at most. The same holds for a job whose place field names another town than those of the user when
the answer names no town of the user ("near" of "place"), and is not fully remote. A job that asks for more travel than the
saved answer of the user ("travel": {"fits": "more", "quote"}, with a quote of the ad) gets a flag, and its fit is CAP at
most. A job by hand stays, and its place lowers no fit. Or, for a hard requirement that the person does not meet,
    {"hard_requirement": {"quote", "why"}}
with a quote of 15 or more characters from the ad: the role is dropped and not scored, or it goes to
the roles that the user must judge (job_flags.hard_requirement). verify() checks the form of an
answer, never the judgement. An answer of no use gets one more try in the same pass; after that the
role is saved as score_failed, is listed with needs_check and is not scored again. A scorer call
that raises counts as no answer: it gets one more try too, and after two raised calls the roles of
its batch are saved as score_failed, with the error in drop_reason. After DEAD_AFTER batches in a
row with two raised calls each, the model is dead: scoring stops, the roles that were not sent wait
as new for the next pass, and the pass goes on. flags, strengths and gaps of a good answer are kept in fit_reasons. An answer can add
"card": {"contact", "pay", "relocation"}; each value is kept only when the ad holds it word for
word, and never in place of the value of the lead. A stated pay that says "no pay" drops the role
when the profile has a pay floor (job_flags.pay_reason): this is the one pay that code drops. Each
other stated pay is judged by the scorer, against the pay floor, as a hard requirement. A job whose highest pay
("pay_top" of the answer) is below the pay floor by job_scorer.PAY_MARGIN percent or less is no hard requirement: it
is scored, and it gets the flag NEAR_PAY with both amounts. An ad that states only a lowest pay ("pay_lowest" of the answer, or the words
of the pay: job_flags.lowest_only) states no highest pay: it is no hard requirement too, and it gets the flag LOW_PAY
when that amount is below the pay floor. An ad that states its pay after tax only ("pay_net" of the answer, or the words
of the pay: job_flags.net_pay) is no hard requirement too, and it gets the flag NET_PAY: the pay floor is before tax. The
flag RESERVED says that an ad can be for people of a protected category only, by the phrases of the packs
(job_flags.reserved): it drops no job and changes no score, and a hard requirement with such a quote,
or with a few words of it, is refused (job_flags.about_reserved). The
level of a job is the ad_level of the answer when its quote is in the ad and is no part of the title. A job
of a level that the user excluded is then dropped. When only the title names such a level (job_levels.excluded),
the job goes to the roles that the user must judge: the title alone drops no job whose ad was read. A job by hand stays.
Each saved flag has the sentence of the ad that says it, or the words "not stated in the ad".

The cards are made by scripts/job_cards.py. Test: python3 scripts/test_job_pass.py
"""
import datetime as dt
import hashlib
import html
import json
import re
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import job_applied
import job_fetch
import job_flags
import job_guard
import job_language
import job_levels
import job_same
import job_scorer
import job_spacing
import job_state
import posting_guard
import settings
import source_works
import sources
import text_script
from job_state import dedup_key

THRESHOLD = 50  # a role with a lower fit gets no card
NEXT, NOW = 60, 75  # the fit from which a role is in the horizon next, and now
CAP = NEXT - 1  # the highest fit of a job whose ad requires a special field that the person has not, whose place is not
# sure or that asks for more travel than the person takes: it keeps its card, in "later"
MISMATCH = 15  # the top of the lowest band of the part "must" (job_scorer.RULES): the job is in another field than the person
FAR = THRESHOLD - 15  # the highest fit of such a job: the other parts cannot lift it to just below the limit of a card
FAR_GAP = "outside your field: the core of this job is a profession or a special field that your scoring rules do not show"
BATCH = 10  # ads in one model call
DEAD_AFTER = 2  # batches in a row with two raised calls each: the model is dead, scoring stops
WORKERS = 5  # model calls at the same time
RECHECK_GAP = 300  # seconds before the sweep reads a page that was gone a second time: one 404 can be a short fault
SWEEP_WORKERS = 32  # pages that the expiry sweep reads at the same time
CAPS = {"must": 40, "work": 25, "level": 15, "domain": 10, "practical": 10}
# This file uses INVISIBLE, VARIATION, TAG, DROP_BLOCKS and COMMENT of the third-party guard, and the
# warning sign in its verdict: check them when that file is copied again.
INVISIBLE = {ord(c): None for c in posting_guard.INVISIBLE}
REASON_MAX = 200  # characters that are kept of each text of the model in drop_reason and fit_reasons
MIN_QUOTE = 15  # visible characters of the quote of a hard requirement, so that one short word cannot drop a role
JD_MAX = 20_000  # characters of an ad that the scorer gets: BATCH of them fit in one prompt
MIN_PAGE = 500  # visible characters of a page that was read for its ad: fewer is a cut page or a block
CARD = ("contact", "pay", "relocation")
NEAR_PAY = "pay: the highest pay of the ad is "  # the start: both amounts follow. The three flags for a pay: this file makes them (_pay_flag), never the model
LOW_PAY = "pay: the ad states only a lowest pay, and it is below yours"
NET_PAY = "pay: the ad states it after tax, and your lowest pay is before tax"
RESERVED = "reserved: this ad can be for people of a protected category only"  # this file makes it (_write_score, job_flags.reserved)
TRAVEL = "travel: more than you take"  # this file makes it too (_write_score)
NOT_SURE = "place: perhaps outside your places"  # a flag of this file (_write_score)
MISSING = "missing specialism: "  # the start of the gap for a special field that the ad requires (_missing)
FLAGS = ("relocation", "remote", "place", "the ad asks", NEAR_PAY, LOW_PAY, NET_PAY, TRAVEL, RESERVED)  # the start of each flag that a job can have
NO_QUOTE, TITLE_ONLY = "no quote", "from the title only"  # the marks of a score part with no sentence of the ad
REASONS = ("flags", "strengths", "gaps")  # kept in fit_reasons, up to 3 short texts each
HAND = "inbox"  # the source name of the leads by hand: a person chose them, so an age limit of the profile does not apply
NO_CALL = "model call failed:"  # the start of the reason of a scorer call that raised
NO_ANSWER = "the model gave no answer for this ad"  # the reason of an ad that the answer of a call left out


def gate(jd, fmt="html"):
    """The check for instructions in an ad: (the clean text, the warning line of the guard or None).

    fmt is "html" (the default: the feeds and the boards give HTML) or "text" for a source that gives
    plain text; each other value is read as HTML, the safe side. A page that is escaped as a whole
    (no "<" in it) is unescaped first. A page with real tags is not: a browser shows its escaped text
    as visible text. A line that tells the scorer what to score is not flagged here: the scorer
    ignores it.
    """
    raw = jd if isinstance(jd, str) else ""
    fmt = "text" if str(fmt or "").strip().lower() == "text" else "html"
    if fmt == "text" or "<" not in raw:
        raw = html.unescape(raw)
    text, findings = job_guard.guard(raw, fmt)
    return text, (findings["verdict"] if "\u26a0" in findings["verdict"] else None)


CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")  # a control sign of an ad must not reach the screen of the user


def _plain(text):
    """The visible text: no invisible sign, no variation sign, no control sign, NFC, one space between words."""
    if not isinstance(text, str):
        return ""
    text = CONTROL.sub("", posting_guard.VARIATION.sub("", text.translate(INVISIBLE)))
    return " ".join(unicodedata.normalize("NFC", text).split())  # after the removal, so that a split letter joins


# The model types straight quotes and three dots where an ad has the typographic signs.
QUOTES = str.maketrans({**dict.fromkeys("\u2018\u2019\u201a\u201b\u02bc\u2032\u00b4`", "'"),
                        **dict.fromkeys("\u201c\u201d\u201e\u201f\u00ab\u00bb\u2033", '"'), "\u2026": "..."})


def _norm(text):
    text = _plain(text or "").casefold().translate(QUOTES)
    return re.sub(r"-{2,}", "-", re.sub(r"[\u2010-\u2015\u2212]", "-", text))  # one dash


def _quoted(quote, text):
    """True when the quote has 15 or more visible characters, also in its compared form (a row of
    dashes cannot become one), and is in the text. The caller gives the text through _norm."""
    norm = _norm(quote)
    return len(_plain(quote)) >= MIN_QUOTE and len(norm) >= MIN_QUOTE and norm in text


def verify(score, jd):
    """The reason why an answer is of no use, else None. Of no use: not a dict; a hard requirement
    with no visible reason or with no quote of 15 or more characters from the ad; or, for a scored
    role, parts that are missing, are no whole numbers or are out of range. flags, strengths and
    gaps are optional: they are kept when they are texts, and never checked."""
    if score is None:
        return NO_ANSWER
    if not isinstance(score, dict):
        return "score is malformed"
    hard = score.get("hard_requirement")
    if hard:  # null, "" and false mean "none found": the answer is scored
        if not isinstance(hard, dict) or not all(isinstance(hard.get(k), str) for k in ("quote", "why")):
            return "hard requirement is malformed"
        if not re.search(r"[^\W_]", _norm(hard["why"])):
            return "hard requirement without a visible reason"
        if not _quoted(hard["quote"], _norm(jd)):
            return "hard requirement quote under 15 characters or not in the ad"
        if job_flags.about_reserved(hard["quote"], jd):  # the job is kept with the flag RESERVED, and nobody asks the user
            return "the ad can be for people of a protected category only: no hard requirement"
        top, floor = hard.get("pay_top"), job_flags._optional("profile.targets.pay_floor.amount")
        if floor and type(top) in (int, float) and top >= _near(floor):  # job_scorer.PAY_RULE: such a job is kept
            return f"the stated pay reaches the lowest pay or is at most {job_scorer.PAY_MARGIN} percent below it: no hard requirement"
        if floor and job_flags.about_pay(f"{hard['quote']} {hard['why']}") and _lowest_only(hard, hard["quote"]):
            return "the ad states only a lowest pay: no hard requirement"
        if floor and job_flags.about_pay(f"{hard['quote']} {hard['why']}") and _net(hard, hard["quote"]):
            return "the ad states a pay after tax, and the lowest pay is before tax: no hard requirement"
        return None
    parts = score.get("parts")
    if not isinstance(parts, dict) or set(parts) != set(CAPS) or any(
            type(parts[k]) is not int or not 0 <= parts[k] <= CAPS[k] for k in CAPS):
        return "parts missing or out of range"
    return None


def _near(floor):
    """The lowest pay less the margin (job_scorer.PAY_MARGIN): a job whose highest pay is from there up is kept."""
    return floor * (100 - job_scorer.PAY_MARGIN) / 100


def _lowest_only(score, pay):
    """True when the ad states a lowest pay and no highest pay: by the answer of the scorer, or by the words of the pay."""
    return type(score.get("pay_lowest")) in (int, float) and score.get("pay_top") is None or job_flags.lowest_only(pay)


def _net(score, pay):
    """True when the ad states its pay after tax only: by the answer of the scorer, or by the words of the pay."""
    return score.get("pay_net") is True or job_flags.net_pay(pay)


def _pay_flag(score, pay):
    """The flag of a scored job whose highest pay is below the lowest pay by the margin or less, whose ad states only a lowest pay
    that is below it, or whose ad states a pay after tax, with the pay that the ad states; else None."""
    top, floor = score.get("pay_top"), job_flags._optional("profile.targets.pay_floor.amount")
    if not floor:
        return None
    if _net(score, pay):
        return {"flag": NET_PAY, "quote": pay or ""}
    if _lowest_only(score, pay):
        low = top if score.get("pay_lowest") is None else score["pay_lowest"]
        return {"flag": LOW_PAY, "quote": pay or ""} if type(low) in (int, float) and low < floor else None
    if type(top) not in (int, float) or not _near(floor) <= top < floor:
        return None
    currency, period = (job_flags._optional(f"profile.targets.pay_floor.{name}") for name in ("currency", "period"))
    unit = (f" {currency}" if currency else "") + (f" for one {period}" if period else "")
    return {"flag": f"{NEAR_PAY}{top:.15g}{unit}, and your lowest pay is {floor:.15g}{unit}", "quote": pay or ""}


def horizon(fit, spacing_blocked):
    return "later" if spacing_blocked or fit < NEXT else "next" if fit < NOW else "now"


def _day(value):
    """The date part of a posting date or a deadline, or None when it is missing or cannot be read."""
    try:
        return dt.date.fromisoformat(value[:10]).isoformat()
    except (TypeError, ValueError):
        return None


def _date_key(day):
    return (0, -dt.date.fromisoformat(day).toordinal()) if day else (1, 0)


def rank_key(r):
    """The rank inside a horizon: level, few applicants, newest ad, deadline (fourth: it never jumps the queue), fit."""
    return (-r["seniority"], not r["low_competition"], _date_key(r["posted"]), r["deadline"] or "9999-12-31", -r["fit"])


HEAD = "Location of the role: "  # the line of the source before the text of the ad


def _said(quote, jd, title=None):
    """The quote as it is saved when the ad holds it, else None. With a title: the line of the source and the words of
    the title are no text of the ad."""
    if title is not None:
        jd = jd.split("\n\n", 1)[-1] if jd.startswith(HEAD) else jd
    if not isinstance(quote, str) or not _quoted(quote, _norm(jd)) or (title is not None and _norm(quote) in _norm(title)):
        return None
    return _plain(quote)[:REASON_MAX]


def _ad_level(score, jd, title):
    """(the level by the text of the ad, its quote), or (None, None) when the ad shows no level of the profile."""
    got = score.get("ad_level") if isinstance(score.get("ad_level"), dict) else {}
    quote = _said(got.get("quote"), jd, title)
    known = type(got.get("level")) is int and got["level"] in {entry["level"] for entry in job_levels._list()}
    return (got["level"], quote) if quote and known else (None, None)


def _remote(score, jd):
    """The quote of the ad that says that the job is fully remote, or None."""
    place = score.get("place") if isinstance(score.get("place"), dict) else {}
    return _said(place.get("quote"), jd) if place.get("remote") == "full" else None


def _flags(score, jd, title):
    """The flags as they are saved, up to 3, each with the sentence of the ad that says it. A fully remote job has no
    flag for a relocation. The title alone can say that an ad is for a protected category."""
    remote, out = _remote(score, jd), []
    if remote:
        out.append(f'remote: full (the ad says: "{remote}")')
    for flag in score.get("flags") if isinstance(score.get("flags"), list) else []:
        flag = flag if isinstance(flag, dict) else {"flag": flag}
        text, quote = _field(flag.get("flag")) or "", _said(flag.get("quote"), jd)
        if text.startswith((NEAR_PAY, LOW_PAY, NET_PAY)):  # a pay is short: "ab EUR 2.535" is a quote too
            short = _plain(flag.get("quote"))
            quote = quote or (short if short and _norm(short) in _norm(jd) else None)
        if text == RESERVED:  # as short as "L. 68/99", and also from the title
            quote = _plain(flag.get("quote")) if _norm(flag.get("quote")) in _norm(f"{title}\n\n{jd}") else None
        if text.casefold().startswith(FLAGS) and not (remote and text.casefold().startswith(("relocation", "remote"))):
            out.append(f'{text} (the ad says: "{quote}")' if quote else f"{text} (not stated in the ad)")
    return out[:3]


def _missing(score, jd):
    """The special field that the ad requires and the person has not, with its quote; None with no quote of the ad."""
    got = score.get("missing_specialism") if isinstance(score.get("missing_specialism"), dict) else {}
    what, quote = _field(got.get("what")), _said(got.get("quote"), jd)
    return f'{MISSING}{what} (the ad says: "{quote}")' if what and quote else None


def _far(parts):
    """True for a job outside the field of the person whose other parts lift it above FAR: its fit is FAR."""
    return parts["must"] <= MISMATCH and sum(parts.values()) > FAR


def _quotes(score, jd, title):
    """For each score part the sentence of the ad that it rests on, NO_QUOTE when the ad does not hold it, or
    TITLE_ONLY when only the title of the job holds it. The place stands in the line of the source too."""
    got, out = score.get("quotes") if isinstance(score.get("quotes"), dict) else {}, {}
    for part in CAPS:
        said = got.get(part)
        in_title = isinstance(said, str) and _norm(said) and _norm(said) in _norm(title)
        out[part] = (_said(said, jd, title) or (None if in_title else _said(said, jd) if part == "practical" else None)
                     or (TITLE_ONLY if in_title else NO_QUOTE))
    return out


def _reasons(score, jd, title):
    """The level by the ad (_ad_level), flags (_flags), strengths and gaps as they are saved: up to 3 visible texts each, cut; each other value is dropped."""
    def texts(v):
        return [t for t in (_field(x) for x in (v if isinstance(v, list) else [])) if t][:3]
    saved = {**{k: texts(score.get(k)) for k in REASONS}, "flags": _flags(score, jd, title), "quotes": _quotes(score, jd, title)}
    missing = _missing(score, jd)
    if missing:
        saved["gaps"] = [missing, *saved["gaps"]][:3]
    if _far(score["parts"]):
        saved["gaps"] = [FAR_GAP, *saved["gaps"]][:3]
    level, quote = _ad_level(score, jd, title)
    if quote:  # also the mark that the level of the row comes from the ad: a later lead does not change it (_take)
        saved["ad_level"] = f'{level} (the ad says: "{quote}")'
    return json.dumps(saved, ensure_ascii=False)


def _field(value, url=False):
    """A card value of a lead or of the scorer as it is saved: visible text, cut. None when it is empty
    or, for an address, not http or https."""
    text = _plain(value)[:REASON_MAX] if isinstance(value, str) else ""
    return None if not text or url and not re.match(r"https?://", text, re.I) else text


def _fetch_jd(fetch, url, page=None):
    """(the clean text of the page, the flag, None), or (None, None, why the ad was not read). page: the page that the
    reader of the source opened already: no request is made."""
    if page:
        if "error" in page:
            return None, None, f"ad page not read: {_plain(page['error'])[:REASON_MAX]}"
        fetch = lambda url: (page["status"], page["text"])  # noqa: E731
    if not url:
        return None, None, "no ad text and no address"
    try:
        status, page = fetch(url)
    except Exception as e:  # blocked, forbidden, no answer: the role waits, the pass goes on
        if str(e) == job_fetch.SITE_OFF:
            return None, None, f"ad page not read: {e}"
        return None, None, f"ad page not read: {_plain(repr(e))[:REASON_MAX]}"
    if status != 200:
        return None, None, f"ad page answered {status}"
    text, flag = gate(page, "html")  # the whole page
    if len(_plain(text)) < MIN_PAGE:
        return None, None, f"ad page too short ({len(_plain(text))} characters)"
    return text, flag, None


def _for_user(check):
    """The page reader for a link that the user gave: the leads by hand (job_fetch.make_check)."""
    return getattr(check, "asked", check)


def _save_jd(jd_dir, key, jd):
    path = Path(jd_dir) / f"{re.sub(r'[^a-z0-9]+', '-', key)[:80].strip('-')}-{hashlib.sha1(key.encode()).hexdigest()[:8]}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(jd, encoding="utf-8")
    return str(path.resolve())  # absolute: the application command reads it from each folder


def _has_jd(lead):
    return isinstance(lead.get("jd"), str) and lead["jd"].strip()


def _take(con, lead, source, applied, stamp, tried, aliases, fetch, jd_dir, pack):
    location = lead.get("location") if isinstance(lead.get("location"), str) else None
    key = dedup_key(lead["company"], lead["title"], location)
    if lead.get("stand_in") is True and isinstance(lead.get("url"), str) and lead["url"]:
        key = job_state.stand_in_key(key, lead["url"])  # no employer is known: another link is another job
    has_jd = _has_jd(lead)
    pack = lead["pack"] if isinstance(lead.get("pack"), str) else pack
    # before the duplicate check, so that a duplicate with an instruction is flagged too
    jd, flag = gate(lead["jd"], lead.get("jd_format") or "html") if has_jd else ("", None)
    language = job_language.language(lead, jd, pack)
    competition = int(job_flags.low_competition(lead, source, language, aliases))
    spacing = int(bool(lead.get("spacing_blocked")))
    try:
        seniority = int(lead.get("seniority") or 0)
    except (TypeError, ValueError):
        seniority = 0
    seniority = max(seniority, job_flags.seniority(lead["title"]))
    with con:  # one transaction for each lead
        con.execute(
            "insert or ignore into jobs(key, company, title, location, first_seen, status) values(?,?,?,?,?,'new')",
            (key, lead["company"], lead["title"], location, stamp))
        con.execute("insert or ignore into found(run_at, source, key) values(?,?,?)", (stamp, source, key))
        row = con.execute("select status, urls, jd_path from jobs where key=?", (key,)).fetchone()
        found, url = json.loads(row["urls"]), lead.get("url") if isinstance(lead.get("url"), str) else None
        # a later source fills gaps and can only raise the flags: an empty field of the first source must not rank the role
        con.execute(
            "update jobs set urls=?, last_checked=?, posted=coalesce(posted,?), deadline=coalesce(deadline,?),"
            " low_competition=max(low_competition,?), spacing_blocked=max(spacing_blocked,?),"
            " seniority=case when fit_reasons like '%\"ad_level\"%' or drop_reason like '%level: %' then seniority"
            " else max(seniority,?) end, flag=coalesce(?,flag), language=coalesce(language,?), source=coalesce(source,?),"
            " employer_page=coalesce(employer_page,?), contact=coalesce(contact,?), pay=coalesce(pay,?),"
            " relocation=coalesce(relocation,?) where key=?",
            (json.dumps(found + [url] if url and url not in found else found), stamp, _day(lead.get("posted")),
             _day(lead.get("deadline")), competition, spacing, seniority, flag, language if has_jd else None, source,
             _field(lead.get("employer_page") or lead.get("company_url"), url=True), _field(lead.get("contact")),
             _field(lead.get("pay") or lead.get("salary")), _field(lead.get("relocation")), key))
        if applied(lead["company"], lead["title"]) and row["status"] not in ("applied", "expired"):  # expired stays
            con.execute("update jobs set status='applied' where key=?", (key,))
            return
        if row["status"] not in ("new", "score_rejected", "no_jd") or key in tried:  # one scoring try for each role in a pass
            return
        if not has_jd and row["status"] == "new" and row["jd_path"]:  # a stopped pass left it waiting: its ad is kept
            return
        if not has_jd:  # read only for a role that is scored next, so a known role is not read in each pass
            jd, flag, why = _fetch_jd(fetch, url, lead.get("page"))
            if why:  # not marked as tried: a later lead for the same role can hold its ad
                con.execute("update jobs set status='no_jd', drop_reason=? where key=?", (why, key))
                return
            language = job_language.language(lead, jd, pack)
            con.execute("update jobs set flag=coalesce(?,flag), language=coalesce(language,?),"
                        " low_competition=max(low_competition,?) where key=?",
                        (flag, language, int(job_flags.low_competition(lead, source, language, aliases)), key))
        tried.add(key)  # waiting: status new with its ad saved; _score takes it
        con.execute("update jobs set status='new', jd_path=? where key=?", (_save_jd(jd_dir, key, jd), key))


def _score(con, scorer, same_role=None):
    """Score each waiting role (status new, ad saved), also the ones that a stopped pass left, in batches
    of BATCH, one time for each job (job_same): the first waiting row of a job is sent, and its other
    rows copy the score. A row whose job has a good score copies it with no call. A row of a job whose
    sent row is score_failed fails with it; a row of a job whose sent row waits, waits too.
    Up to WORKERS calls run at the same time. The calls of one window run before one of its answers
    is written, so a stop inside a window loses those answers."""
    job = job_same.jobs(con, same_role)
    new = [k for (k,) in con.execute("select key from jobs where status='new' and jd_path is not null order by rowid")]
    _copy(con, job, new)
    waiting, sent, siblings = [], {}, []
    for key, path, flag, place in con.execute("select key, jd_path, flag, location from jobs where status='new'"
                                              " and jd_path is not null order by rowid").fetchall():
        if job[key] in sent:
            siblings.append(key)
            continue
        # The place of the source comes first: many ads do not name their place, and a place that the
        # person cannot work at is a hard requirement that the model must quote. So the quote comes
        # from the data of the source. The label makes a place of one letter a quote of MIN_QUOTE.
        place = place.strip()[:REASON_MAX] if isinstance(place, str) else ""
        head = f"{HEAD}{place}\n\n" if place else ""
        try:
            with open(path, encoding="utf-8", newline="") as f:  # newline="": the exact text that was saved
                waiting.append((key, head + f.read(JD_MAX - len(head)), flag))  # longer: a whole page was saved, not an ad
            sent[job[key]] = key
        except OSError as e:  # the saved ad was moved or removed: the role waits for a lead that brings it again
            with con:
                con.execute("update jobs set status='no_jd', jd_path=null, drop_reason=? where key=?",
                            (f"saved ad not readable: {_plain(type(e).__name__)}", key))
    _batches(con, scorer, waiting)
    _copy(con, job, siblings)
    with con:
        for key in siblings:
            con.execute("update jobs set status='score_failed', drop_reason=(select drop_reason from jobs where key=?)"
                        " where key=? and status='new' and (select status from jobs where key=?)='score_failed'",
                        (sent[job[key]], key, sent[job[key]]))
    left = [key for key in siblings if con.execute("select 1 from jobs where key=? and status='new'", (key,)).fetchone()]
    if any(_place_drop(con.execute("select drop_reason from jobs where key=?", (sent[job[key]],)).fetchone()) for key in left):
        _score(con, scorer, same_role)  # the same job in another place: its own ad and its own place are judged now


COPIED = ("fit", "p_must", "p_work", "p_level", "p_domain", "p_practical", "fit_reasons")


def _place_drop(row):
    """True for a job that was dropped for its place, also when its row is a copy of another one."""
    return bool(re.match(rf"(same job as [^:]*: )?{OUTSIDE}", row["drop_reason"] or ""))


def _copy(con, job, keys):
    """Give each waiting row of keys the good score of the first scored row of its job, if there is one. It is not
    verified again. A job that was dropped for its place says nothing about the same job in another place."""
    good = {}
    for r in con.execute(f"select * from jobs where status in {job_same.USABLE} order by rowid"):
        good.setdefault(job.get(r["key"]), []).append(r)
    place = dict(con.execute("select key, location from jobs"))
    with con:
        for key in keys:
            r = next((r for r in good.get(job.get(key), []) if not _place_drop(r) or r["location"] == place.get(key)), None)
            if r is None or r["key"] == key:
                continue
            con.execute("update jobs set seniority=? where key=?", (r["seniority"], key))
            why = r["drop_reason"]
            if why and r["status"] in ("dropped", "needs_check"):
                why = f"same job as {r['key']}: {re.sub(r'^same job as [^:]*: ', '', why)}"
            con.execute(f"update jobs set status=?, drop_reason=?, {', '.join(c + '=?' for c in COPIED)},"
                        " contact=coalesce(contact,?), pay=coalesce(pay,?), relocation=coalesce(relocation,?)"
                        " where key=? and status='new'",
                        (r["status"], why, *(r[c] for c in COPIED), r["contact"], r["pay"], r["relocation"], key))


def _batches(con, scorer, waiting):
    dead = 0
    batches = [waiting[i:i + BATCH] for i in range(0, len(waiting), BATCH)]
    with ThreadPoolExecutor(WORKERS) as pool:  # only the calls run in threads: each write stays on this thread
        for w in range(0, len(batches), WORKERS):
            if dead >= DEAD_AFTER:
                print(f"scoring stopped: {dead} batches in a row failed their model calls; "
                      f"{sum(map(len, batches[w:]))} roles wait for the next pass", file=sys.stderr)
                return
            todo = dict(enumerate(batches[w:w + WORKERS]))
            raised = dict.fromkeys(todo, 0)
            for last in (False, True):
                results = list(pool.map(lambda b: _call(scorer, b), todo.values()))
                retries = {}
                for (j, batch), (answers, call_error) in zip(todo.items(), results):
                    raised[j] += bool(call_error)
                    if not isinstance(answers, list) or len(answers) != len(batch):  # one answer for each role sent
                        answers = [None] * len(batch)
                    with con:  # one transaction for each call: a stop keeps each finished score
                        for (key, jd, flag), answer in zip(batch, answers):
                            err = call_error or verify(answer, jd)
                            if not err:
                                _write_score(con, key, jd, flag, answer)
                            elif last:  # no good answer, two times: also when the call raised
                                con.execute("update jobs set status='score_failed', drop_reason=? where key=?", (err, key))
                            else:
                                retries.setdefault(j, []).append((key, jd, flag))
                todo = retries
                if not todo:
                    break
            for j in sorted(raised):  # in the order of the batches; a dead model still costs the other batches of its window
                dead = dead + 1 if raised[j] == 2 else 0
                if dead >= DEAD_AFTER:
                    break


def _call(scorer, batch):
    """(answers, None) or (None, why) for one model call on a batch. It never raises: one failed call must not stop the pass."""
    try:
        return scorer([jd for _, jd, _ in batch]), None
    except Exception as e:
        return None, f"{NO_CALL} {_plain(repr(e))[:REASON_MAX]}"


def wait_again(con, keys):
    """Set each row of keys whose model call failed two times back to waiting (status new). For a run that scores
    saved roles again outside a search: there a model that is down must not replace a saved score. A search
    does not call it."""
    marks = ",".join("?" * len(keys))
    with con:
        con.execute(f"update jobs set status='new' where status='score_failed' and drop_reason like '{NO_CALL}%'"
                    f" and key in ({marks})", list(keys))


OUTSIDE = "place: "  # the start of the reason of a job that is outside the places of the user


def _outside(score, jd, source, location):
    """The quote of the ad that puts the job outside the places of the user; "" when that is not sure: the scorer says
    so with no quote that the ad holds, or the place field names another town and the scorer names no town of the user
    for it; None when the job is not outside, or when the user chose the job by hand."""
    place = score.get("place") if isinstance(score.get("place"), dict) else {}
    if source == HAND or not job_flags._optional("profile.places"):
        return None
    other = job_flags.not_a_place_of_the_user(location)
    if place.get("fits") == "outside":
        return _said(place.get("quote"), jd) or (f"{HEAD}{_plain(location)}"[:REASON_MAX] if other else "")
    named = place.get("fits") == "inside" and job_flags.names_a_town_of_the_user(place.get("near"))
    return "" if other and place.get("fits") in ("inside", "unclear") and not named and not _remote(score, jd) else None


def _travels(score, jd):
    """The quote of the ad that asks for more travel than the user takes, or None. With no saved answer: None."""
    got = score.get("travel") if isinstance(score.get("travel"), dict) else {}
    return _said(got.get("quote"), jd) if got.get("fits") == "more" and job_flags._optional("profile.form_answers.travel") else None


def _write_score(con, key, jd, flag, score):
    hard = score.get("hard_requirement")
    if hard:
        status, label = job_flags.hard_requirement(hard, flag)
        con.execute("update jobs set status=?, drop_reason=? where key=?",
                    (status, f"{label}: {_plain(hard['quote'])[:REASON_MAX]} | {_plain(hard['why'])[:REASON_MAX]}", key))
        return
    card = score.get("card") if isinstance(score.get("card"), dict) else {}
    said = [_field(card.get(k)) for k in CARD]  # what the model read: kept only when the ad says it word for word
    said = [v if v and _norm(v) in _norm(jd) else None for v in said]
    pay = said[CARD.index("pay")]
    low = job_flags.pay_reason(pay)
    if low:  # the stated pay says "no pay": no card. The user judges it when the ad is flagged.
        con.execute("update jobs set status=?, drop_reason=?, pay=coalesce(pay,?) where key=?",
                    ("needs_check" if flag else "dropped", f"pay: {_plain(pay)[:REASON_MAX]} | {low}", pay, key))
        return
    row = con.execute("select title, source, location from jobs where key=?", (key,)).fetchone()
    level, quote = _ad_level(score, jd, row["title"])
    if level is not None:  # the text of the ad is stronger than the title
        con.execute("update jobs set seniority=? where key=?", (level, key))
    if row["source"] != HAND:  # a job by hand: the user chose it
        word = job_levels.excluded(row["title"]) if level is None else None
        if level in job_levels.excluded_levels():
            con.execute("update jobs set status=?, drop_reason=? where key=?",
                        ("needs_check" if flag else "dropped", f"level: {quote} | level {level}, a level that the user excluded", key))
            return
        if word:  # no title alone drops a job: the user judges it
            con.execute("update jobs set status='needs_check', drop_reason=? where key=?",
                        (f"level: the title says {word}, a level that the user excluded | from the title only: "
                         "no sentence of the ad shows the level", key))
            return
    outside = _outside(score, jd, row["source"], row["location"])
    if outside:
        con.execute("update jobs set status=?, drop_reason=? where key=?",
                    ("needs_check" if flag else "dropped", f"{OUTSIDE}{outside} | outside the places that the user named", key))
        return
    # The marks of this file come first: only three flags are saved. A place that is not sure is one: the job stays.
    travels = _travels(score, jd)
    reserved = job_flags.reserved(f"{row['title']}\n\n{jd}")
    marks = [{"flag": RESERVED, "quote": reserved} if reserved else None,
             {"flag": NOT_SURE, "quote": f"{HEAD}{_plain(row['location'] or '')}"} if outside == "" else None,
             {"flag": TRAVEL, "quote": travels} if travels else None, _pay_flag(score, pay)]
    score = {**score, "flags": [*filter(None, marks), *(score.get("flags") if isinstance(score.get("flags"), list) else [])]}
    p, total = score["parts"], sum(score["parts"].values())
    low = _missing(score, jd) or (row["source"] != HAND and (outside == "" or travels))
    total = min(total, CAP) if low else total
    total = FAR if _far(p) else total
    con.execute(
        "update jobs set status=?, drop_reason=null, fit=?, p_must=?, p_work=?, p_level=?, p_domain=?,"
        " p_practical=?, fit_reasons=? where key=?",
        ("open" if total >= THRESHOLD else "below_threshold", total, p["must"], p["work"],
         p["level"], p["domain"], p["practical"], _reasons(score, jd, row["title"]), key))
    if _remote(score, jd):
        said[CARD.index("relocation")] = None
        con.execute("update jobs set relocation=null where key=?", (key,))  # also the value of the source or of an older score
    con.execute("update jobs set contact=coalesce(contact,?), pay=coalesce(pay,?), relocation=coalesce(relocation,?)"
                " where key=?", (*said, key))


def _fetched(src, today):
    """(the leads to take in, the note of the source or None, failed) for one source. It never raises, so a
    blocked source cannot stop the pass. The note counts the leads that are not taken in, each kind by itself."""
    try:
        leads = list(src["fetch"]())
    except Exception as e:
        return [], repr(e), True
    formed = [ln for ln in leads if isinstance(ln, dict) and isinstance(ln.get("company"), str)
              and isinstance(ln.get("title"), str) and ln["company"] and ln["title"]]
    notes = [f"{len(leads) - len(formed)} leads without a text company and title"] if len(formed) != len(leads) else []
    for ln in formed:  # an ad that is mainly in a script that the user switched off is not taken in
        if not ln.get("refused"):
            ln["refused"] = text_script.off(f"{ln['title']} {ln.get('jd') or ''}")
    refused = [ln for ln in formed if ln.get("refused")]
    if refused:
        notes.append(f"{len(refused)} leads refused: {_plain(str(refused[0]['refused']))[:REASON_MAX]}")
    usable = [ln for ln in formed if not ln.get("refused")]
    kept = [ln for ln in usable
            if not (src.get("place_filter") is True and job_flags.foreign(ln.get("location")))
            and not (src["name"] != HAND and (job_flags.too_old(ln.get("posted"), today) or job_flags.outside(ln.get("location"))
                                              or not _has_jd(ln) and job_flags.not_opened(ln["title"], ln.get("location"))))]
    if len(kept) != len(usable):  # no mistake of the source: said on the screen, not in its note
        print(f"{src['name']}: {len(usable) - len(kept)} leads not taken in (a place abroad, older than the age limit, or a level that you excluded)",
              file=sys.stderr)
    return kept, "; ".join(notes) or None, False


def _closed_words():
    return [" ".join(word.split()).casefold() for word in job_state.pack_words("closed_words") if word.strip()]


def _gone(check, url, closed):
    """Why the page is gone ("404", "410" or "page says closed"), else None. A page that cannot be read is not gone.
    The text of the page has no script data: a live page can hold a closed word there."""
    try:
        status, page = check(url)
    except Exception:
        return None
    if status in (404, 410):
        return str(status)
    text = source_works._plain(page)
    return "page says closed" if status == 200 and any(word in text for word in closed) else None


def expiry_sweep(con, now, check, cards=None, run_at=None, dry=False):
    """Set expired, with the reason, on each open role and on each role with a card (a card counts as an
    application, sent or not) whose deadline has passed or whose pages are all gone. No model call. An
    expired role stays expired.

    check(url) returns (HTTP status, page text) and may raise. A role with no address, or with one
    address that can be read and is open, stays. A page that is gone is read again RECHECK_GAP seconds
    after its first read, and the role expires only when the page is still gone. The words of a page
    that say "closed" come from the packs (closed_words).
    Each address of a role goes to check, whatever its source is. The page reader behind check says for
    each address if it gets a request: a site that the user switched off gets none, but for a job by
    hand. An address that it does not read, and a page that the site refused, is "not gone": the role
    stays open. No age limit closes a role.
    cards is {card id: status} of the board: the page of a row whose card is done or not on the board
    is not read (a passed deadline still expires it); None reads for each row.
    Up to SWEEP_WORKERS roles are read at the same time: check must be safe for threads. Each write
    stays on this thread. For each closed row its status, its drop_reason and the status of its card
    from before the sweep go to the table swept under run_at (default: now), so that a sweep can be
    undone (scripts/job_sweep.py: the dry run and the undo). dry writes nothing. Returns {key: why} of
    the rows that it closes.
    """
    today, closed = now.date().isoformat(), _closed_words()

    def gone(r):
        found = [_gone(_for_user(check) if r["source"] == HAND else check, u, closed) for u in json.loads(r["urls"] or "[]")]
        return f"url gone: {found[0]}" if found and all(found) else None

    def first(r):
        return gone(r), time.monotonic()

    def again(look):  # each page waits RECHECK_GAP from its own first read
        r, at = look
        time.sleep(max(0.0, at + RECHECK_GAP - time.monotonic()))
        return gone(r)
    swept = con.execute("select key, urls, deadline, card_id, status, drop_reason, source from jobs"
                        " where status='open' or (card_id is not null and status!='expired')").fetchall()
    expired = {r["key"]: f"deadline passed {r['deadline']}" for r in swept if r["deadline"] and r["deadline"] < today}
    looked = [r for r in swept if r["key"] not in expired  # a done card, or one off the board, needs no read
              and (cards is None or not r["card_id"] or cards.get(str(r["card_id"]), "done") != "done")]
    with ThreadPoolExecutor(SWEEP_WORKERS) as pool:
        maybe = [(r, at) for r, (why, at) in zip(looked, pool.map(first, looked)) if why]
        expired.update((r["key"], why) for (r, _), why in zip(maybe, pool.map(again, maybe)) if why)
    if dry:
        return expired
    before, at = {r["key"]: r for r in swept}, run_at or now.isoformat(timespec="seconds")
    for key, why in expired.items():
        r = before[key]
        with con:
            con.execute("insert into swept values(?,?,?,?,?,?)", (at, key, r["status"], r["drop_reason"],
                        (cards or {}).get(str(r["card_id"])) if r["card_id"] else None, why))
            con.execute("update jobs set status='expired', drop_reason=?, last_checked=? where key=?",
                        (why, now.isoformat(timespec="seconds"), key))
    return expired


def run_pass(db, sources_, scorer, applied, now, *, backup_dir=None, sweep=None, aliases=None, fetch=None,
             jd_dir=None, limits=None, same_role=None, apps=(), cards=None, stamp=None):
    """Run one pass on the sources that are on. Returns the ranked open roles (fit THRESHOLD or more), each
    with its card_id or None, its horizon and its job (job_same).
    Each source is read at the same time, in its own thread. The leads are taken in on this thread, in
    the order of the sources.

    scorer None scores nothing: a role that waits for its score stays as it is.
    aliases is the title list (job_flags.load_aliases() by default). It is read first, and so are the
    company limits: a missing file stops the pass before a write. Then a dated copy of the state file
    is made, in the folder backups beside it when backup_dir is not given.
    fetch reads the page of a lead with no ad text (the page reader of job_fetch for the sources of the
    user by default). The clean ad of each scored role is saved in jd_dir (default: the folder ads
    beside the state file).
    limits is {company: (applications, days)}, job_spacing.load_limits() by default. A role that a
    limit blocks goes to later with its date send_after; application number 4 to one company in 2
    weeks gets a spacing_note.
    sweep is the page check of the expiry sweep (url -> (status, text)); None leaves the sweep off.
    cards is for the sweep (expiry_sweep).
    same_role(pair) answers if two ads that are almost the same are one role (job_same); None asks no model.
    apps is job_same.application_jds(): a row whose ad is the ad of an application goes to needs_check.
    stamp is the stamp of a stopped run (job_run.resumable): the new run logs under it and reads no
    source that is logged there. None stamps the run with now and skips no source.
    """
    limits = job_spacing.load_limits() if limits is None else limits
    history = [(k, d) for k, d in applied.items() if d] if isinstance(applied, dict) else []
    aliases = job_flags.load_aliases() if aliases is None else aliases
    pack = settings.get("profile.regions")[0]
    fetch = fetch or job_fetch.make_check(sources.load_all())
    job_state.backup(db, backup_dir or Path(db).parent / "backups", now)
    jd_dir = jd_dir or Path(db).parent / "ads"
    con = job_state.connect(db)
    try:
        places = job_same.places(con)  # live: the place of each lead is added before the lead is compared
        # only a run with a given stamp skips a source: "run_at = null" matches no row
        done = {n for (n,) in con.execute("select source from source_runs where run_at=?", (stamp,))}
        stamp, tried, applied = stamp or now.isoformat(timespec="seconds"), set(), job_applied.matcher(applied, places)
        with con:  # a role that the user applied to after the last run must not stay open, also when no source gives it today
            hits = [(k,) for k, co, ti in con.execute("select key, company, title from jobs"
                                                     " where status not in ('applied', 'expired')")
                    if applied(co or "", ti or "")]
            con.executemany("update jobs set status='applied' where key=?", hits)
        enabled = [s for s in sources_ if s.get("enabled", True) and s["name"] not in done]
        pool = ThreadPoolExecutor(max(1, len(enabled)))
        fetched = [pool.submit(_fetched, s, now.date()) for s in enabled]
        pool.shutdown(wait=False)
        for src, done in zip(enabled, fetched):
            usable, error, failed = done.result()
            for ln in usable:
                if isinstance(ln.get("location"), str):
                    places.add(job_state._fold(ln["location"].split(",")[0]))
                _take(con, ln, src["name"], applied, stamp, tried, aliases,
                      _for_user(fetch) if src["name"] == HAND else fetch, jd_dir, pack)
            with con:
                con.execute("insert into source_runs values(?,?,?,?,?)",
                            (stamp, src["name"], int(not failed), len(usable), error))
        job_same.applied_by_jd(con, apps, same_role)  # each ad is saved at the intake, so one time, before the scoring
        job_same.mark_applied(con, job_same.jobs(con, same_role))  # before the scoring: an applied job is not scored
        if scorer:
            _score(con, scorer, same_role)
        if sweep:
            expiry_sweep(con, now, sweep, cards, stamp)
        job = job_same.jobs(con, same_role)
        job_same.mark_applied(con, job)
        rows = [dict(r) for r in con.execute("select * from jobs where status='open'")]
    finally:
        con.close()
    out, counted = [], set()
    for r in sorted(rows, key=rank_key):  # in rank order: a better role takes the free place of a company first
        own = r["key"].rsplit("|", 1)[0]
        send_after, note = job_spacing.check(own, history, limits, now.date())
        if not r["card_id"] and not send_after and job[r["key"]] not in counted:  # its card of today counts, one time
            counted.add(job[r["key"]])  # for each job. A blocked role does not count, so two blocked roles of one
            history.append((own, now.date()))  # company share a date: the user picks one.
        out.append({"key": r["key"], "job": job[r["key"]], "company": r["company"], "title": r["title"], "location": r["location"],
                    "fit": r["fit"], "horizon": horizon(r["fit"], r["spacing_blocked"] or bool(send_after)),
                    "card_id": r["card_id"], "send_after": send_after and send_after.isoformat(), "spacing_note": note})
    return out
