#!/usr/bin/env python3
"""The job cards of the board: one card for each ranked job of a search, their order, and the cards of closed roles.

board(*args) runs a board command: board("add", title, ...) returns {"id": ...}, board("list") returns the
cards, each other command returns nothing. The default is board.cli, the board of the personal folder.
A date in a note has the format of the first pack of the user (the field date_format of its region file);
with no such field it is year-month-day. The language in a card title is a language name of the settings.

  python3 scripts/job_cards.py <card id> [database]    print the saved row of a card as JSON; exit 1: no row.
                                                       In fit_reasons a strength is shown only with its origin
                                                       in the scoring rules; not_shown counts the others
  python3 scripts/job_cards.py show <card id>          print one job in full: its score or the reason of its drop,
  python3 scripts/job_cards.py show --job <number>     the five parts, the reasons, the flags with the sentence of
                                                       the ad, the links and the text of the ad. Exit 1: no such job
  python3 scripts/job_cards.py jobs [<words>]          each saved job on one line, with its number for `show --job`;
                                                       with words: only the jobs that hold each word in the title,
                                                       the employer, the place or the reason of the drop
  python3 scripts/job_cards.py needs-check [database]  print the roles that the user must judge by hand
  python3 scripts/job_cards.py send-after              move each card that a company spacing limit held back in
                                                       the horizon "later", and whose day "send after" has
                                                       passed, to "now" or "next", as its fit says; print each move
Test: python3 scripts/test_job_cards.py
"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # a command of the cards writes nothing in this folder
import job_flags  # noqa: E402
import job_same  # noqa: E402
import job_state  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402
from board import ROLE_CLOSED, SWEEP_UNDONE, card_title, parse_title, title_language  # noqa: E402
from board import cli as board_cli  # noqa: E402

ORDER = {"now": 0, "next": 1, "later": 2}
ISO = "%Y-%m-%d"
BY_HAND = ("Open this ad by hand: the site forbids a program to open its link. The link leads to the page of the employer, "
           "which says if the job is still open and how to apply.")
NO_EMPLOYER = "The company of this card is the name of the job source: read the name of the employer in the ad."


def date_format():
    """The date format of the first pack of the user, or year-month-day."""
    try:
        return settings.get(f"region.{settings.get('profile.regions')[0]}.date_format")
    except settings.SettingsError as error:
        if not str(error).startswith("missing"):
            raise
        return ISO


def _day(text, fmt):
    return dt.date.fromisoformat(text).strftime(fmt)


def _note(row, now, c, fmt):
    urls = json.loads(row["urls"])
    first = next((url for url in urls if not sources.by_hand([url])), urls[0] if urls else "none")
    parts = [f"Ad: {first} (job-search {now.strftime(fmt)})."]
    if sources.by_hand(urls):
        parts.append(BY_HAND)
    if row["deadline"]:
        parts.append(f"Deadline {_day(row['deadline'], fmt)}.")
    if not row["posted"]:
        parts.append("No posting date.")
    if c.get("send_after"):
        parts.append(f"Blocked by a company spacing limit: send after {_day(c['send_after'], fmt)}.")
    elif row["spacing_blocked"]:
        parts.append("Blocked by a company spacing limit.")
    if c.get("spacing_note"):
        parts.append(c["spacing_note"])
    kind, _, name = (row["source"] or "").partition(":")
    # the stand-in of scripts/job_sources.py; a name that two packs hold has the pack in brackets
    if kind in ("feed", "site", "part") and row["company"] and re.fullmatch(re.escape(row["company"]) + r"( \([^()]*\))?", name):
        parts.append(NO_EMPLOYER)
    return " ".join(parts)


def create_cards(db, ranked, now, board=board_cli):
    """One card for each job (job_same) of the ranked roles, by horizon and then by rank. Returns the new
    (card id, key) pairs.

    ranked is the result of a search pass: for each role its key, its job and its horizon. The board is
    listed first: a list that fails or is not a list stops before a card is added.
    A job has a card when a row of it has a card_id, or when a card of the board (in each status) has its
    title. Then its new open rows get that id and, when the card is not done, one "Also at" note each.
    Each other job gets one card, made from its best row: the id goes on each row of the job, and each
    place and address goes into the first note.
    Each card id is saved before the next card, so an error of the board keeps the finished cards.
    shortcut: a stop between the add and the save leaves a card with no id in the rows; the next pass
    finds it on the board by its title. One case is different: a job of a source that names no employer
    is never found by its title, because two such jobs can have one title. After such a stop it gets a second card.
    """
    tasks = board("list")
    if not isinstance(tasks, list):
        raise RuntimeError("board list gave no card list: no card made")
    fmt = date_format()
    con = job_state.connect(db)
    made = []
    try:
        pl, job = job_same.places(con), job_same.jobs(con)
        status = {str(t["id"]): t.get("status") for t in tasks}
        on_board = {}
        for t in tasks:  # each form of the title: a card with "in <a place that no row has>" still agrees with its job
            for v in job_same.card_keys(t, pl):
                on_board.setdefault(v, str(t["id"]))
        best = {}
        for c in ranked:
            best.setdefault(c["job"], c)
        for c in sorted(best.values(), key=lambda c: ORDER[c["horizon"]]):  # the sort keeps the rank order
            rows = [r for r in con.execute("select * from jobs order by rowid") if job[r["key"]] == c["job"]]
            live = [r for r in rows if r["status"] == "open"]
            keys = {job_same.job_key(r["company"] or "", r["title"] or "", pl) for r in rows}
            # a job of a source that names no employer has the title of each other such job: only its own rows name its card
            by_title = () if all(job_state.stand_in(r["key"]) for r in rows) else sorted(keys)
            card = next((r["card_id"] for r in rows if r["card_id"]), None) or next(
                (on_board[k] for k in by_title if k in on_board), None)
            if card:
                new = [r for r in live if not r["card_id"]]  # a row on another card keeps it: the duplicate check closes the twin
                with con:
                    con.executemany("update jobs set card_id=? where key=?", [(card, r["key"]) for r in new])
                if status.get(card) not in (None, "done"):
                    for r in new:
                        urls = json.loads(r["urls"])
                        board("note", card, f"Also at {r['location'] or 'no location'}: {urls[0] if urls else 'no URL'}"
                                            f" (job-search {now.strftime(fmt)}).")
                continue
            row = con.execute("select * from jobs where key=?", (c["key"],)).fetchone()
            title = card_title(row['company'], row['title'], row['language'], row['fit'])
            card = str(board("add", title, "--initiative", "application", "--when", c["horizon"])["id"])
            with con:
                con.executemany("update jobs set card_id=? where key=?", [(card, r["key"]) for r in rows])
            note = _note(row, now, c, fmt)
            if len(live) > 1:
                note += " Locations: " + "; ".join(f"{r['location'] or 'no location'} {next(iter(json.loads(r['urls'])), 'no URL')}"
                                                   for r in live) + "."
            board("note", card, note)
            on_board.update(dict.fromkeys(by_title, card))
            made.append((card, c["key"]))
    finally:
        con.close()
    return made


def _date(text, word, fmt):
    """The first date after the word in the notes of a card, as year-month-day: written so, or in the format
    of the pack. None when no date follows the word."""
    m = re.search(rf"\b{word}:?\s+(.+)", text, re.I)
    if not m:
        return None
    for form in (ISO, fmt):
        found = " ".join(m[1].split()[:len(form.split())])
        for cut in (found, found.rstrip(".,;)")):
            try:
                return dt.datetime.strptime(cut, form).date().isoformat()
            except ValueError:
                pass
    return None


def _add_old_cards(con, tasks, aliases):
    """A row for each job card in todo or blocked that no row names (a card that the user made by hand), read
    from the card alone: company, title, language and fit from its title, the address of the ad and the dates
    from its notes. No page is opened. A row that has the key of the card gets its id and keeps its status."""
    linked = {c for (c,) in con.execute("select card_id from jobs where card_id is not null")}
    fmt = None
    for t in tasks:
        name, p = t.get("title") or "", parse_title(t.get("title"))
        if t["status"] not in ("todo", "blocked") or str(t["id"]) in linked or not p or p.fit is None:
            continue
        aliases = job_flags.load_aliases() if aliases is None else aliases
        fmt = fmt or date_format()
        title, language = p.role, title_language(name)
        notes = " ".join(h.get("text", "") for h in t.get("history", []) if h.get("type") == "note")
        url = re.search(r"Ad: (https?://\S+)", notes)
        key = job_state.dedup_key(p.company, title, None)
        with con:
            con.execute("insert or ignore into jobs(key, urls, company, title, posted, deadline, first_seen, status, fit,"
                        " low_competition, seniority, source, language, card_id) values(?,?,?,?,?,?,?,'open',?,?,?,'board',?,?)",
                        (key, json.dumps([url[1].rstrip(".,;)")] if url else []), p.company, title, _date(notes, "posted", fmt),
                         _date(notes, "deadline", fmt), t.get("created_at"), p.fit,
                         int(job_flags.low_competition({"title": title}, "board", language, aliases)),
                         job_flags.seniority(title), language, str(t["id"])))
            con.execute("update jobs set card_id=? where key=? and card_id is null", (str(t["id"]), key))


def closed_note(task):
    """True when the card has the "role closed" note and no undo of the sweep (job_sweep) came after it."""
    marks = [ROLE_CLOSED in h.get("text", "") for h in task.get("history", [])
             if h.get("type") == "note" and (ROLE_CLOSED in h.get("text", "") or SWEEP_UNDONE in h.get("text", ""))]
    return bool(marks) and marks[-1]


def sync_cards(db, board=board_cli, aliases=None, rank_key=None):
    """After a pass: add the job cards that no row names (_add_old_cards), then order each todo card that has
    a row by its when, then by the rank of its best row; note the cards of closed roles.

    rank_key gives the rank of a row; the default is the one of the search pass (job_pass.rank_key).
    A card with no row (made by hand, no job) and a card after todo keep their place. A card of a closed
    role gets one "role closed" note (one more after each undo of a sweep); a todo card then moves to done,
    each other card keeps its column, and a done card gets no note. The sorted cards move to the end of the board, so the cards with no row stay
    in front of them.
    """
    tasks = board("list")
    if rank_key is None:
        import job_pass  # here: only the order of the cards needs the search pass
        rank_key = job_pass.rank_key
    con = job_state.connect(db)
    try:
        _add_old_cards(con, tasks, aliases)
        rank = {}
        for r in con.execute("select rowid, * from jobs where card_id is not null"):  # rowid decides a tie, as in the pass
            k = (rank_key({**dict(r), "fit": r["fit"] or 0}), r["rowid"])
            rank[r["card_id"]] = min(rank.get(r["card_id"], k), k)
        expired = dict(con.execute("select card_id, drop_reason from jobs where status='expired' and card_id is not null"
                                   " and card_id not in (select card_id from jobs where status!='expired'"
                                   " and card_id is not null)"))  # a card closes when each row of it is expired
        sent = dict(con.execute("select card_id, drop_reason from jobs where card_id is not null and drop_reason like ?"
                                " and status in ('needs_check', 'applied')", (job_same.APPLIED_JD + "%",)))
    finally:
        con.close()
    todo = [t for t in tasks if t["status"] == "todo" and str(t["id"]) in rank]
    want = sorted(todo, key=lambda t: (ORDER[t.get("when") or "later"], rank[str(t["id"])]))
    if want != todo:
        for t in want:
            board("reorder", t["id"])
    for t in tasks:  # a todo card of a role that has an application under another name: the user decides
        if str(t["id"]) in sent and t["status"] == "todo":
            board("block", str(t["id"]), f"already applied? {sent[str(t['id'])]} (job-search): check before applying")
    for t in tasks:
        has_note = closed_note(t)
        if str(t["id"]) in expired and t["status"] != "done":
            if not has_note:
                board("note", str(t["id"]), f"{ROLE_CLOSED}: {expired[str(t['id'])]}")
            if t["status"] == "todo":
                board("done", str(t["id"]))


def _shown(reasons, rules):
    """The reasons of a score as a job card shows them, with the check of the list of the score check
    (job_scorer.tested): a strength is shown only with its origin in the scoring rules, and "not_shown"
    is the count of the strengths of the model with no such origin. Gaps and flags stay."""
    import job_scorer  # here: only the read of one card needs the scorer
    if rules is None:
        try:
            rules = job_scorer.rules()
        except job_scorer.ScoringRulesError:
            rules = ""  # with no rules no reason has an origin
    strengths = reasons.get("strengths") if isinstance(reasons.get("strengths"), list) else []
    fits, hidden = job_scorer.tested([" ".join(t.split()) if isinstance(t, str) else t for t in strengths], rules)
    return {**reasons, "strengths": [f'{text} (the scoring rules say: "{words}")' for text, words in fits], "not_shown": hidden}


def row_for_card(db, card_id, rules=None):
    """The saved row of the role of a card, or None (no database file, or a card made by hand). rules: the
    text of the scoring rules; the default is the file of the person."""
    if not Path(db).exists():  # connect() would make an empty database
        return None
    con = job_state.connect(db)
    try:
        r = con.execute("select * from jobs where card_id=? order by fit desc, rowid", (str(card_id),)).fetchone()
    finally:
        con.close()
    if r is None:
        return None
    row = dict(r)
    row["urls"] = json.loads(row["urls"])
    try:
        row["fit_reasons"] = json.loads(row["fit_reasons"]) if row["fit_reasons"] else None
    except ValueError:
        row["fit_reasons"] = None  # a text that is no JSON is no tested reason: it is not shown
    if isinstance(row["fit_reasons"], dict):
        row["fit_reasons"] = _shown(row["fit_reasons"], rules)
    elif row["fit_reasons"] is not None:
        row["fit_reasons"] = None
    return row


def show(db, card=None, number=None, rules=None):
    """One saved job in full, by the number of its card or by its own number of job_list; None for no such job."""
    import setup_scores  # here: the lines of a job are the ones of the score check
    if not Path(db).exists():
        return None
    con = job_state.connect(db)
    try:
        where, value = ("card_id=?", str(card)) if card is not None else ("rowid=?", number)
        row = con.execute(f"select rowid as number, * from jobs where {where} order by fit desc, rowid", (value,)).fetchone()
    finally:
        con.close()
    return "\n".join(setup_scores.in_full(row["number"], row, setup_scores._rules() if rules is None else rules)) if row else None


def job_list(db, words=""):
    """One line for each saved job that holds each of the words: its number, its score or the reason of its drop,
    the title, the employer and the place."""
    import setup_scores
    if not Path(db).exists():
        return []
    con = job_state.connect(db)
    try:
        rows = con.execute("select rowid as number, * from jobs order by rowid").fetchall()
    finally:
        con.close()
    lines = [setup_scores._line(row["number"], row)[0] for row in rows]
    return [line for line in lines if all(word in line.casefold() for word in words.casefold().split())]


def send_after(board=board_cli, today=None, horizon=None):
    """The cards that a company spacing limit held back and whose day has come: each todo card in the
    horizon "later" whose notes name a day "send after" that is before today moves to the horizon that its
    fit gives, "now" or "next". A card whose fit gives "later" stays. Returns one line for each card that moved.

    The fit is the number in the title of the card. horizon gives the horizon of a fit; the default is
    the one of the search pass (job_pass.horizon)."""
    if horizon is None:
        import job_pass  # here: only this command needs the search pass
        horizon = job_pass.horizon
    today, fmt, moved = today or dt.date.today(), None, []
    for t in board("list"):
        p = parse_title(t.get("title"))
        if t.get("status") != "todo" or (t.get("when") or "later") != "later" or not p or p.fit is None:
            continue
        fmt = fmt or date_format()
        marks = (_date(h.get("text", ""), "send after", fmt) for h in t.get("history", []) if h.get("type") == "note")
        last = max((mark for mark in marks if mark), default=None)  # the newest day of the notes holds
        new = horizon(p.fit, False)
        if last and last < today.isoformat() and new != "later":
            board("edit", str(t["id"]), "--when", new)
            moved.append(f"card {t['id']}: from later to {new}")
    return moved


def needs_check(db):
    """The roles that the user must judge by hand: a hard requirement in an ad that the guard flagged (it can
    be a false alarm), a title that names an excluded level while no sentence of the
    ad shows the level, and the roles whose answer was of no use two times (score_failed: no pass scores them again)."""
    con = job_state.connect(db)
    try:
        return [{"status": r["status"], "company": r["company"], "title": r["title"], "url": next(iter(json.loads(r["urls"])), None),
                 "flag": r["flag"], "drop_reason": r["drop_reason"]}
                for r in con.execute("select * from jobs where status in ('needs_check', 'score_failed') order by first_seen, key")]
    finally:
        con.close()


def to_judge(count):
    """The sentence for the screen of the user: the count, and the words that show these jobs."""
    return f"Jobs that you must judge: {count}." + (' Type "show the jobs to judge" to see them.' if count else "")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    settings.helped(__doc__)
    if sys.argv[1] == "jobs":
        print("\n".join(job_list(settings.path("database"), " ".join(sys.argv[2:]))) or "no such job")
        sys.exit(0)
    if sys.argv[1] == "show":
        rest = sys.argv[2:]
        by_number = rest[:1] == ["--job"]
        value = rest[1] if by_number and len(rest) == 2 else rest[0] if len(rest) == 1 else ""
        if not re.fullmatch(r"[0-9]{1,18}", value):
            print(__doc__.strip(), file=sys.stderr)
            sys.exit(2)
        text = show(settings.path("database"), **({"number": int(value)} if by_number else {"card": value}))
        print(text or "no such job", file=sys.stdout if text else sys.stderr)
        sys.exit(0 if text else 1)
    db = sys.argv[2] if len(sys.argv) > 2 else settings.path("database")
    if sys.argv[1] == "send-after":
        print("\n".join(send_after()) or "no card to move")
        sys.exit(0)
    if sys.argv[1] == "needs-check":
        print(json.dumps(needs_check(db), indent=1, ensure_ascii=False))
        sys.exit(0)
    got = row_for_card(db, sys.argv[1])
    if got is None:
        sys.exit(1)
    print(json.dumps(got, indent=1, ensure_ascii=False))
