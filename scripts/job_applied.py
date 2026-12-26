#!/usr/bin/env python3
"""The applied roles of the search: each row of the tracker and each job card of the board, in each status
(a card means: found, maybe not sent yet). No one of the two records a place, so a role is compared by
employer and title only: the same title at the same employer is blocked in each city.

A row of the tracker is a dict with the names "date", "company" and "role", as tracker.rows() gives it. A row
with the stage NOT_SENT is no applied role. A card is an entry of the card list of the board; its title is
read by board.parse_title.

  python3 scripts/job_applied.py    print how many applied keys the tracker and the board give
  python3 scripts/job_applied.py check [--card NUMBER] [--company NAME --role TITLE]
      The check "never send one application twice" for one application. It prints each row of the tracker
      that is for this application. Exit 3: one of them has a stage after "prepared, not sent", so the
      application was sent before. Exit 0: it was not sent. NAME and TITLE are the names of the ad. With a
      card, the names of the card and of its rows in the state of the search are compared too, and the
      names of the ad are saved for the card (the file card-names.json beside the state file): a later
      check with the card alone still finds the row that has the names of the ad.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import job_state  # noqa: E402
from job_state import dedup_key  # noqa: E402

NOT_SENT = "prepared, not sent"  # a stage of the tracker: the documents are made, nothing was sent
SENT = 3  # the exit code of the command check: the application was sent before


def title_key(company, title):
    """employer|title, folded like the key of a job. A company cell may hold an address after ',' or '('."""
    return dedup_key(re.split(r"[,(]", company)[0], title, None).rsplit("|", 1)[0]


def company_group(company_key):
    """The words that name an employer in a folded company key: one, or two when the first is short or is a
    first word that many employers share (the field shared_first_words)."""
    words = company_key.split()
    shared = job_state.folded("shared_first_words")
    return tuple(words[:2] if words and (words[0] in shared or len(words[0]) < 3) else words[:1])


def joined(company_key):
    """The letters of the first two words of a folded company key, with no space: a name in one word and the
    same name in two words agree."""
    letters = re.sub(r"[^a-z]", "", "".join(company_key.split()[:2]))
    return ("~" + letters) if letters else ("~|" + company_key)  # no letters: the key agrees only with itself


def matcher(keys, places=None):
    """applied(company, title) -> bool for the raw company and title of a role. The tracker, the cards and the
    job boards write one employer in many ways, so the title must agree and the company only by its first
    word, or by its first two words with no space.
    A title of the database may hold one more '(...)' that the card does not have, so it is tried without it
    too. Both sides are also tried in the form of job_same (no reference number, no place of work, no
    "in <place>"; places: the places of the database)."""
    from job_same import job_title, variants  # here: job_same imports this module
    index = {}
    for k in keys:
        co, ti = k.rsplit("|", 1)
        titles = {ti} | {v.split("|", 1)[1] for v in variants("x", ti, () if places is None else places)}
        # a key is folded, so a place after a dash is only a last word here: the title is tried without it too
        titles |= {ti[:-len(p) - 1] for p in places or () if ti.endswith(" " + p) and ti[:-len(p) - 1]}
        for t in titles:
            index.setdefault(t, set()).update({company_group(co), joined(co)})

    def applied(company, title):
        titles = {title_key("x", t).split("|", 1)[1] for t in (title, re.sub(r"\([^()]*\)", " ", title))}
        titles.add(job_title(title, () if places is None else places))
        co = title_key(company, "x").rsplit("|", 1)[0]
        return bool({company_group(co), joined(co)} & set().union(*(index.get(t, ()) for t in titles)))
    return applied


def _date(text):
    """A date as year-month-day (also the start of a time stamp), as day.month.year, or as the day number of a
    spreadsheet. Any other text gives None."""
    text = str(text if text is not None else "").strip()
    if re.fullmatch(r"\d{5}", text):
        return dt.date(1899, 12, 30) + dt.timedelta(int(text))
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return dt.datetime.strptime(text[:10], fmt).date()
        except ValueError:
            pass
    return None


def dated(rows, cards):
    """{employer|title: date or None}. A card has the date of its field created_at. A role that is in both
    lists, or that was sent two times, keeps its newest date."""
    import board  # here: the board is needed only for the titles of the cards
    found = [(c.get("created_at"), p.company, p.role) for c in cards if (p := board.parse_title(c.get("title")))]
    found += [(r.get("date"), r.get("company") or "", r.get("role") or "") for r in rows
              if isinstance(r, dict) and r.get("stage") != NOT_SENT]
    out = {}
    for day, co, ti in found:
        k, d = title_key(co, ti), _date(day)
        if not k.startswith("|") and not k.endswith("|"):
            out[k] = max(filter(None, (d, out.get(k))), default=None)
    return out


def keys(rows, cards):
    return set(dated(rows, cards))


def fetch():
    """dated() of the tracker and of the board. It raises when one of them cannot be read: a search must not
    run without them."""
    import board
    import tracker
    rows = tracker.rows()
    cards = board.cli("list")
    if not isinstance(rows, list) or not isinstance(cards, list):
        raise RuntimeError("the tracker or the board gave no list")
    return dated(rows, cards)


def _names_file():
    import settings
    return os.path.join(os.path.dirname(settings.path("database")), "card-names.json")


def card_names(card, company=None, role=None):
    """The (employer, role) pairs of one job card: the names of its title, the names of its rows in the state of
    the search, and the names of the ad that an earlier check saved for it. Given names are saved for the card."""
    import board
    import job_cards
    import settings
    try:
        with open(_names_file(), encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        saved = {}
    saved = saved if isinstance(saved, dict) else {}
    kept = saved.get(str(card))
    kept = [pair for pair in (kept if isinstance(kept, list) else []) if isinstance(pair, list) and len(pair) == 2]
    if company and role and [company, role] not in kept:
        kept.append([company, role])
        os.makedirs(os.path.dirname(_names_file()), exist_ok=True)
        with open(_names_file() + ".new", "w", encoding="utf-8") as f:
            json.dump({**saved, str(card): kept}, f, ensure_ascii=False, indent=1)
        os.replace(_names_file() + ".new", _names_file())
    pairs = [tuple(pair) for pair in kept]
    task = next((t for t in board.cli("list") if str(t.get("id")) == str(card)), None)
    parsed = board.parse_title(task.get("title")) if task else None
    if parsed:
        pairs.append((parsed.company, parsed.role))
    row = job_cards.row_for_card(settings.path("database"), card)
    if row:
        pairs.append((row["company"] or "", row["title"] or ""))
    return pairs


def tracker_rows(pairs):
    """The rows of the tracker for one application that has these (employer, role) pairs. The title must agree
    and the employer by its first word, as in matcher: the tracker has the names of the ad, a job card has
    the names of the search, and the two can differ."""
    import tracker
    found = {title_key(str(co), str(ti)) for co, ti in pairs}
    applied = matcher({k for k in found if not k.startswith("|") and not k.endswith("|")})
    return [row for row in tracker.rows() if applied(row.get("company") or "", row.get("role") or "")]


def check(args):
    """The command `check`: 3 when the application was sent before, else 0. It prints each row that it found."""
    parser = argparse.ArgumentParser(prog="job_applied.py check")
    for name in ("--company", "--role", "--card"):
        parser.add_argument(name)
    options = parser.parse_args(args)
    if bool(options.company) != bool(options.role) or not (options.card or options.company):
        parser.error("give --card, or --company and --role, or the three of them")
    pairs = card_names(options.card, options.company, options.role) if options.card else [(options.company, options.role)]
    rows = tracker_rows(pairs)
    for row in rows:
        print(" | ".join(row.get(name) or "" for name in ("date", "company", "role", "stage")))
    if any(row.get("stage") != NOT_SENT for row in rows):
        print("sent before: this application is in the tracker with a stage after \"prepared, not sent\". Do not send it again.")
        return SENT
    print("not sent before." + (" The row above is the row of this application: use its company and its role, letter for letter, "
                               "in each tracker command for it." if rows else " The tracker has no row for this application."))
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"]:
        sys.exit(check(sys.argv[2:]))
    print(f"{len(fetch())} applied keys")
