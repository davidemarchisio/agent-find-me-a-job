#!/usr/bin/env python3
"""One job across cities, spellings, titles and sources. A row stays one for each employer|title|place
(job_state.dedup_key); a job is a group of rows, and the scoring, the applied check, the company limit and
the cards work on jobs. Each caller groups through this module, so all get the same answer.

A row joins a job by its job_key (the group of the employer and the folded title: the same title in another
city or spelling), or by its saved ad inside one group of an employer. Two titles over one ad with the same
text are asked to same_role(pair): a recruiter or a general page can hold one text for more than one role.
An ad that shares 90% or more of its word triples, at one level (the level of the title and its level
words, from job_levels), is asked too. Each answer is kept in the table same_role, so a pair is asked one
time. same_role=None asks nothing: kept answers only.
A title with other words after a dash is asked at one level, also when the ad texts differ (a translation).
The ad of a source that names no employer (the company of its row is the name of the source, and its key
has the mark of its link) is a job of its own: two such ads with one title are two jobs, and only the same
ad text joins them.
One title over one ad below two company names (a recruiter and its client, a brand and its legal name) is
asked too. A row joins a group of ads only when it agrees with the first job of the group (no chain): up to
JDS ads of each job, and kept answers only after the first pair.
Two names are one employer when they agree with no space between their words, with or without a legal
form, or when one is the address of a site of the other. A title that exactly two employers hold is one job,
with any ad texts, when one name starts the other or, in one city, when one name is the first letters of
the other or is a job platform of a pack. "<title> - <place>" is the title.

The words of a country come from job_state.pack_words: the legal forms, the gender tags, the words for the
place of work, the words of a site address and the job platforms.

  python3 scripts/job_same.py check "<Company>" "<Title>" [--ad <file>]   before a card that the user adds by hand
      exit 0 = no match; 1 = match (one line for each); 2 = no check was possible (board, tracker, database, ad file or model)
  python3 scripts/job_same.py dupes [--apply]   job cards that are twins; --apply closes each other todo card: the
      kept card is a done one, else one in progress, else the oldest todo
Test: python3 scripts/test_job_same.py
"""
import argparse
import datetime as dt
import hashlib
import itertools
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import job_levels  # noqa: E402
import job_state  # noqa: E402
import settings  # noqa: E402
from job_applied import company_group, title_key  # noqa: E402

SIMILAR = 0.9  # the share of word triples that two ads of maybe one role have in common
SAME_MAX = 50  # questions to the model in one call of jobs()
JD_MAX = 20_000  # characters of each ad that same_role gets
JDS = 3  # ads of one job that are compared with the ads of another job (kept answers only after the first pair)
AD = "ad.md"  # the ad in the folder of an application
# a reference number: 6 or more characters with 4 or more digits, but not the name of a standard, so that two
# titles with two standards stay two titles
REQ = re.compile(r"(?i)(?!(?:(?:iso|iec|en|din|iatf|vda|sae|nist|bs|ansi|ieee|soc)[\W_]?)+\d)(?=(?:\D*\d){4})\S{6,}")
USABLE = ("open", "below_threshold", "dropped", "needs_check")  # a score that another row of the job may copy


def _parse_title(title):
    import board  # here: only the functions that read cards need the board
    return board.parse_title(title)


def _work():
    return job_state.folded("work_words")


def places(con):
    """Each folded place that a title may end with: the place of each row (the part before the first comma)
    and each city name of the packs."""
    found = {job_state._fold((loc or "").split(",")[0]) for (loc,) in con.execute("select distinct location from jobs")}
    cities = job_state.cities()
    return (found | set(cities) | set(cities.values())) - {""}


def _bracket(m):
    """The text of a bracket stays (it may name another role), but not when it is only a place of work or a
    reference number."""
    inner = m.group(0)[1:-1]
    return " " if job_state._fold(inner) in _work() or REQ.fullmatch(inner.strip()) else f" {inner} "


def level(title):
    """(the level of the title, its level words): two level words of one level are two levels."""
    return job_levels.level(title), job_levels.words(title)


def job_title(title, places=()):
    """The title as one job: no gender tag, no reference number, no bracket with a place of work, and no place
    of work or "in <place>" at the end. Other text in brackets stays."""
    text = job_state.gender().sub(" ", title or "")
    # one place word after a dash, maybe before brackets
    tail = re.search(r"\s[-–—|]\s*(\w+)\s*((?:[(\[][^()\[\]]*[)\]]\s*)*)[^\w()\[\]]*$", text)
    if tail and job_state._fold(tail.group(1)) in places:
        text = text[:tail.start()] + " " + tail.group(2)
    text = re.sub(r"\([^()]*\)|\[[^\]]*\]", _bracket, text)
    folded = job_state._fold(text)
    tails, work = sorted(places, key=len, reverse=True), _work()
    while folded:
        last = folded.rsplit(" ", 1)
        cut = last[0] if len(last) == 2 and REQ.fullmatch(last[1]) else None  # a reference number ends a title
        cut = cut or next((folded[:-len(w)].rstrip() for w in work if folded.endswith(" " + w)), None)
        cut = cut or next((folded[:-len(p) - 4] for p in tails if folded.endswith(" in " + p)), None)
        if not cut:
            break
        folded = cut
    return folded or job_state._fold(title)


def _letters(co):
    """A company key with no space, no legal form and no legal form at its end with no space before it;
    None below 3 characters."""
    legal = job_state.legal()
    # a number at the end of a word is a counter of a portal; a number that stands alone is part of the name
    s = re.sub(r"[^a-z0-9]", "", "".join(re.sub(r"(?<=[a-z])\d+$", "", w) for w in co.split() if w not in legal))
    glued = sorted((form for form in legal if len(form) >= 3), key=len, reverse=True)  # a short form ends real words
    s = next((s[:-len(g)] for g in glued if s.endswith(g) and len(s) - len(g) >= 3), s)
    return s if len(s) >= 3 else None


def _related(a, b, one_place):
    """True when the company keys of two employers (sets) name one employer that posts one title: one first
    word starts the other and the rest has 3 or more letters, or, with one_place (the rows share a place), one is
    the first letters of the 3 or more words of the other, or exactly one is a job platform of a pack."""
    legal, platforms = job_state.legal(), job_state.folded("platforms")
    for x in a:
        for y in b:
            if not x or not y:  # a row with no company names no employer
                continue
            if one_place and (x.split()[0] in platforms) != (y.split()[0] in platforms):
                return True
            # by the group of the company: a longer first word with a short rest is another employer
            lx, ly = _letters(" ".join(company_group(x))), _letters(" ".join(company_group(y)))
            if lx and ly and any(len(long) - len(short) >= 3 and long.startswith(short)
                                 for short, long in ((lx, ly), (ly, lx))):
                return True
            for one, many in ((x, y), (y, x)):
                words = [w for w in many.split() if w not in legal]
                if one_place and len(words) >= 3 and _letters(one) == "".join(w[0] for w in words):
                    return True
    return False


def one_employer(a, b):
    """True when two raw company names are one employer by the name rules of jobs() (no city: a platform needs one)."""
    ka, kb = company_key(a), company_key(b)
    return (company_group(ka) == company_group(kb) or (_letters(ka) or 1) == _letters(kb)
            or _related({ka}, {kb}, False))


def company_key(company):
    """The folded company. The address of a site that stands for the company loses its site words."""
    co = title_key(company or "", "x").rsplit("|", 1)[0]
    if re.fullmatch(r"\S+\.[a-z]{2,7}", (company or "").strip().casefold()):
        site = job_state.folded("site_words")
        co = " ".join(w for w in co.split() if w not in site) or co
    return co


def job_key(company, title, places=()):
    return " ".join(company_group(company_key(company))) + "|" + job_title(title, places)


def variants(company, title, places=()):
    """The keys that an applied role (a row of the tracker or a card, with no place) may stand for: also
    without "in <1-3 words>" at the end. Accepted cost: a role "in <field>" also blocks the role with no field
    at that company."""
    key = job_key(company, title, places)
    co, ti = key.split("|", 1)
    short = re.sub(r" in( \S+){1,3}$", "", ti)
    return {key, f"{co}|{short}"} if short else {key}


def _text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return " ".join(f.read().split())
    except (OSError, TypeError, ValueError):  # moved, deleted or no text: the row is grouped by its job_key only
        return None


def _triples(text):
    w = text.casefold().split()
    return {tuple(w[i:i + 3]) for i in range(len(w) - 2)}


class _Jd:
    def __init__(self, title, text):
        self.title, self.text = title, text
        self.hash, self.triples, self.level = hashlib.sha1(text.encode()).hexdigest(), _triples(text), level(title)


def _answer(got):
    """(same, quote, why) from a usable answer of same_role, else None."""
    if isinstance(got, dict) and isinstance(got.get("same"), bool) and all(isinstance(got.get(k), str) for k in ("quote", "why")):
        return got["same"], got["quote"][:200], got["why"][:200]
    return None


APPLIED_JD = "same job as applications/"  # the drop_reason of a row that applied_by_jd set to needs_check
OVERLAP = 0.8  # the share of the word triples of the shorter ad that the ad of an application holds


def application_jds(root=None):
    """[(folder, _Jd)] for the ad of each application folder; its title is the first line without "# "."""
    out = []
    for f in sorted(Path(root or settings.path("applications")).glob(f"*/{AD}")):
        try:
            raw = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if raw.split():
            out.append((f.parent.name, _Jd(raw.lstrip().split("\n", 1)[0].lstrip("# ").strip(), " ".join(raw.split()))))
    return out


def _app_hits(con, apps, rows, same_role, budget):
    """{row key: folder} of the rows (key, title, jd_path) whose ad is the ad of an application, by the answer
    of the model. Only a title at the same level is asked: one text can stand below titles of two levels."""
    if not apps:
        return {}
    index = {}
    for i, (_, jd) in enumerate(apps):
        for t in jd.triples:
            index.setdefault(t, []).append(i)
    hit = {}
    for r in rows:
        text = _text(r["jd_path"]) if r["jd_path"] else None
        if not text:
            continue
        mine, shared = _Jd(r["title"] or "", text), {}
        for t in mine.triples:
            for i in index.get(t, ()):
                shared[i] = shared.get(i, 0) + 1
        for i, n in sorted(shared.items(), key=lambda x: -x[1]):
            folder, jd = apps[i]
            if (n / min(len(mine.triples), len(jd.triples)) >= OVERLAP and mine.level == jd.level
                    and _ask(con, jd, mine, same_role, budget)):
                hit[r["key"]] = folder
                break
    return hit


def applied_by_jd(con, apps, same_role, budget=None):
    """Set needs_check for each new or open row whose ad is the ad of an application folder, by the answer of
    the model (kept like same_jd). Any company: a recruiter copies the text of the employer. A row with
    needs_check gets no card and is on the list of jobs that the user must judge, so a wrong answer or a
    planted ad loses no job with no notice. Returns {row key: folder}."""
    rows = con.execute("select key, title, jd_path from jobs where status in ('new','open') and jd_path is not null")
    hit = _app_hits(con, apps, rows, same_role, [SAME_MAX] if budget is None else budget)
    with con:
        con.executemany("update jobs set status='needs_check', drop_reason=? where key=?",
                        [(f"{APPLIED_JD}{f}? Already applied, check before applying", k) for k, f in hit.items()])
    return hit


def _reworded(a, b):
    """True when one title, cut at its first dash or bar, starts the other: a new posting with other words
    at the end. Their ads may share no text (a translation)."""
    def head(t):
        return job_title(re.split(r"\s[-–—|]\s", job_state.gender().sub(" ", t or ""), maxsplit=1)[0])
    return any(len(h.split()) >= 2 and h != job_title(x.title) and (job_title(y.title) + " ").startswith(h + " ")
               for x, y in ((a, b), (b, a)) for h in [head(x.title)])


def _match(ajds, jds, test, same_role):
    """test(an ad, an ad, same_role) on the ads of two jobs: each pair with kept answers only, then the first
    pair with the model. A merge by company name can change the first row of a job, and an answer that was
    kept on another row still counts."""
    return any(test(a, b, None) for a in ajds for b in jds) or test(ajds[0], jds[0], same_role)


def same_jd(con, a, b, same_role, budget):
    """True when two ads below two titles are one role, by the answer of the model (kept for each pair of ad
    and title). An ad with the same text below another title is always asked. One title over one ad text is one
    role with no question: only two ads of a source that names no employer come here so, because each other
    pair with one title in one group of an employer is one job by its key. An ad that is almost the same, or a title with other
    words after a dash (_reworded), is asked only at one level. budget is a list with one item: the questions
    that are left."""
    if a.hash == b.hash and job_title(a.title) == job_title(b.title):
        return True  # one title over one ad text at two links (a source that names no employer): one job, with no question
    if a.hash != b.hash:
        inter = len(a.triples & b.triples)
        if a.level != b.level or not (_reworded(a, b) or inter and inter / len(a.triples | b.triples) >= SIMILAR):
            return False
    return _ask(con, a, b, same_role, budget)


def _ask(con, a, b, same_role, budget):
    """The answer of the model to the question if two ads below two titles are one role, kept for each pair."""
    pair = "|".join(sorted(hashlib.sha1(f"{j.hash}|{job_title(j.title)}".encode()).hexdigest() for j in (a, b)))
    row = con.execute("select same from same_role where pair=?", (pair,)).fetchone()
    if row:
        return bool(row[0])
    if same_role is None or budget[0] <= 0:
        return False
    budget[0] -= 1
    try:
        got = _answer(same_role((a.title, a.text[:JD_MAX], b.title, b.text[:JD_MAX])))
    except Exception:  # a failed call is two jobs, asked again in the next search; it never stops the search
        got = None
    if got is None:
        return False
    with con:
        con.execute("insert or replace into same_role values(?,?,?,?,?)",
                    (pair, int(got[0]), got[1], got[2], dt.datetime.now().isoformat(timespec="seconds")))
    return got[0]


def jobs(con, same_role=None):
    """{row key: job id}. The job id is the job_key of the first row of the job (in the order of rowid)."""
    pl = places(con)
    rows = con.execute("select key, company, title, status, jd_path, location from jobs order by rowid").fetchall()
    # the ad of a source that names no employer is a job of its own (job_state.stand_in_key): only its ad text joins it to another
    out = {r["key"]: job_key(r["company"] or "", r["title"] or "", pl) + job_state.stand_in(r["key"]) for r in rows}
    # one employer: one group of the company, or one name with no space
    boss, first = {}, {}

    def find(g):
        while boss[g] != g:
            g = boss[g]
        return g
    for r in rows:
        group = out[r["key"]].split("|", 1)[0]
        boss.setdefault(group, group)
        if letters := _letters(company_key(r["company"])):
            a, b = find(first.setdefault(letters, group)), find(group)
            if a != b:
                boss[b] = a
    out = {k: find(j.split("|", 1)[0]) + "|" + j.split("|", 1)[1] for k, j in out.items()}
    own = {k: j.removesuffix(job_state.stand_in(k)) for k, j in out.items()}  # the own title, with no mark of a link
    by_co = {}
    for r in rows:
        by_co.setdefault(out[r["key"]].split("|", 1)[0], []).append(r)
    budget = [SAME_MAX]
    for group in by_co.values():
        if not any(r["status"] in ("new", "open") for r in group):
            continue
        reps, live = {}, set()  # job id -> its first JDS readable ads; the jobs with a new or open row
        for r in group:
            jid = out[r["key"]]
            if r["status"] in ("new", "open"):
                live.add(jid)
            if len(reps.get(jid, ())) < JDS and r["jd_path"] and (text := _text(r["jd_path"])):
                reps.setdefault(jid, []).append(_Jd(r["title"] or "", text))
        anchors = []  # (job id, its ads) of each group of ads, in order
        merged = {}
        for jid, jds in reps.items():  # the model is asked only when one side is new or open
            hit = next((a for a, ajds in anchors if _match(ajds, jds, lambda x, y, ask: same_jd(con, x, y, ask, budget),
                                                           same_role if a in live or jid in live else None)), None)
            if hit is None:
                anchors.append((jid, jds))
            else:
                merged[jid] = hit
        for k, jid in out.items():
            if jid in merged:
                out[k] = merged[jid]
    _across_companies(con, rows, own, out, same_role, budget)
    return out


def _across_companies(con, rows, own, out, same_role, budget):
    """One title over one ad below two company names (a recruiter and its client, a brand and its legal name,
    the address of a site that stands for the company) is one job, by the answer of the model: the same level,
    and OVERLAP of the word triples of the shorter ad. Grouped by the own title of each row (own), because a
    job that was merged by its ad may hold another title. Merges into the first job, in place."""
    by_title = {}
    for r in rows:
        by_title.setdefault(own[r["key"]].split("|", 1)[1], {}).setdefault(out[r["key"]], []).append(r)
    merged = {}  # only a root ever points to another root: no cycle, root() ends
    cities = job_state.cities()

    def root(j):
        while j in merged:
            j = merged[j]
        return j
    for group in by_title.values():
        live = {j for j, rs in group.items() if any(r["status"] in ("new", "open") for r in rs)}
        if len(group) < 2 or not live:
            continue
        emps = {}  # a title that exactly two employers with related names hold is one job, with any ad texts
        for jid, rs in group.items():
            for r in rs if job_state.STAND_IN not in jid else ():  # the name of a source is no name of an employer
                e = emps.setdefault(own[r["key"]].split("|", 1)[0], (set(), set()))
                e[0].add(company_key(r["company"]))
                place = job_state._fold((r["location"] or "").split(",")[0])
                e[1].add(cities.get(place, place))  # two spellings of one city
        (c1, p1), (c2, p2) = emps.values() if len(emps) == 2 else ((set(), set()), (set(), set()))
        if c1 and _related(c1, c2, bool(p1 & p2 - {""})):
            named = [jid for jid in group if job_state.STAND_IN not in jid]
            target = root(named[0])
            for jid in named:
                if root(jid) != target:
                    merged[root(jid)] = target
        anchors = []

        def near(x, y, ask):
            return (x.level == y.level and len(x.triples & y.triples) / min(len(x.triples), len(y.triples)) >= OVERLAP
                    and _ask(con, x, y, ask, budget))
        for jid, rs in group.items():
            jds = list(itertools.islice((jd for r in rs if r["jd_path"] and (t := _text(r["jd_path"]))
                                         and (jd := _Jd(r["title"] or "", t)).triples), JDS))
            if not jds:
                continue
            hit = next((a for a, ajds in anchors if root(a) == root(jid)
                        or _match(ajds, jds, near, same_role if a in live or jid in live else None)), None)
            if hit is None:
                anchors.append((jid, jds))
            elif root(hit) != root(jid):  # a job that was merged in the group of another title joins through its root
                merged[root(jid)] = root(hit)
    for k, jid in out.items():
        out[k] = root(jid)


def mark_applied(con, job):
    """Set applied on each row whose job holds an applied row. An expired row stays expired."""
    hit = {job[k] for (k,) in con.execute("select key from jobs where status='applied'")}
    with con:
        con.executemany("update jobs set status='applied' where key=? and status not in ('applied', 'expired')",
                        [(k,) for k, j in job.items() if j in hit])


def _board_cli():
    import board
    return board.cli("list")


def _tracker():
    import tracker
    return tracker.rows()


def card_keys(task, pl):
    p = _parse_title(task.get("title"))
    return variants(p.company, p.role, pl) if p else set()


def check(db, company, title, jd=None, board=_board_cli, tracker=_tracker, same_role=None, apps=()):
    """(exit code, lines of the matches) for a role that the user is about to add a card for.
    0 no match, 1 match, 2 no check was possible."""
    if not Path(db).exists():  # connect() would make an empty database
        return 2, ["no database of the search"]
    try:
        tasks, rows = board(), tracker()
    except Exception as e:
        return 2, [f"the board or the tracker cannot be read: {type(e).__name__}"]
    if not isinstance(tasks, list) or not isinstance(rows, list):
        return 2, ["the board or the tracker gave no list"]
    rows = [r for r in rows if isinstance(r, dict) and r.get("company") and r.get("role")]
    con = job_state.connect(db)
    try:
        pl = places(con)
        want = job_key(company, title, pl)
        import job_applied  # here: job_applied imports this module inside matcher

        def sent(co, ti):  # the company rule of the applied matcher, and the employer rule of jobs()
            return (job_applied.matcher({title_key(co, ti)}, pl)(company, title)
                    or job_title(ti, pl) == job_title(title, pl) and one_employer(co, company))
        hits = [f"card #{t['id']} [{t.get('status')}] {t['title']}" for t in tasks if want in card_keys(t, pl)
                or ((p := _parse_title(t.get("title"))) and sent(p.company, p.role))]
        hits += [f"tracker {r.get('date')}: {r['company']} | {r['role']}" for r in rows
                 if r.get("stage") != job_applied.NOT_SENT
                 and (want in variants(r["company"], r["role"], pl) or sent(r["company"], r["role"]))]
        found = con.execute("select key, company, title, status, card_id, jd_path from jobs order by rowid").fetchall()
        hits += [f"db {r['key']} [{r['status']}] card {r['card_id']}" for r in found
                 if job_key(r["company"] or "", r["title"] or "", pl) == want or sent(r["company"] or "", r["title"] or "")]
        text = _text(jd) if jd else None
        if jd and not text:
            return 2, ["the ad file cannot be read or is empty"]
        budget, failed = [SAME_MAX], []

        def ask(pair):  # a call that raised or an answer of no use is "no check was possible", never "no match"
            try:
                got = same_role(pair)
            except Exception:
                failed.append(pair[2])
                raise
            if _answer(got) is None:
                failed.append(pair[2])
            return got
        if text and not hits:
            hits += [f"applications/{f}: same ad" for f in _app_hits(con, apps, [{"key": "", "title": title, "jd_path": jd}],
                                                                     same_role and ask, budget).values()]
        if text and not hits:
            mine = _Jd(title, text)
            for r in found:
                if (sent(r["company"] or "", title) and r["jd_path"]
                        and (other := _text(r["jd_path"])) and same_jd(con, _Jd(r["title"] or "", other), mine,
                                                                       same_role and ask, budget)):
                    hits.append(f"db {r['key']} [{r['status']}] card {r['card_id']}: same ad")
    finally:
        con.close()
    if not hits and (failed or budget[0] <= 0):
        return 2, [f"the model could not compare the ad with {len(failed)} saved ad(s), or reached its limit of {SAME_MAX} questions"]
    return (1 if hits else 0), list(dict.fromkeys(hits))


def _closed_as_dupe(task):
    """The id of the kept card when the task is done and its newest twin note says "duplicate of #<id>", else None."""
    if task.get("status") != "done":
        return None
    return next((m.group(1) for h in reversed(task.get("history") or []) if h.get("type") == "note"
                 and (m := re.match(r"duplicate of #(\d+)", h.get("text", "")))), None)


def dupes(db, board, now, apply=False, backup_dir=None, same_role=None, apps=()):
    """The groups of 2 or more job cards for one job with a card that is not done: [{"keep", "drop", "title"}].
    The kept card is a done one (applied or closed) if there is one, else one in progress, else the oldest
    todo. apply (after a dated copy of the database) writes "duplicate of #<keep>" as a note on each other todo
    card, sets it to done and saves the kept id on its rows. A card in progress or blocked is never changed.
    A card that was closed as a twin before is left out, and apply moves each row that is still on it to the
    kept card, so a second run finishes a run that stopped.
    A todo card whose row has the ad of an application (apps), by the answer of the model, is a group of its
    own, kept "applications/<folder>": apply writes "duplicate of applications/<folder>: already
    applied" as a note and sets it to done."""
    tasks = board("list")
    if not isinstance(tasks, list):
        raise RuntimeError("board list gave no card list: nothing changed")
    if apply:
        job_state.backup(db, backup_dir or Path(db).parent / "backups", now)
    con = job_state.connect(db)
    try:
        if apply:  # a run that stopped between the done card and the save left rows on the closed card: move them now
            ids, closed = {str(t["id"]) for t in tasks}, {str(t["id"]): k for t in tasks if (k := _closed_as_dupe(t))}
            moves = []
            for card, kept in closed.items():
                seen = {card}
                while kept in closed and kept not in seen:  # a chain of twins
                    seen.add(kept)
                    kept = closed[kept]
                if kept in ids and kept not in closed:  # never onto a missing card or into a loop
                    moves.append((kept, card))
            with con:
                con.executemany("update jobs set card_id=? where card_id=?", moves)
        pl, job = places(con), jobs(con, same_role)
        rows = con.execute("select key, company, title, card_id from jobs order by rowid").fetchall()
        by_card = {r["card_id"]: job[r["key"]] for r in reversed(rows) if r["card_id"]}
        by_key = {}
        for r in rows:
            by_key.setdefault(job_key(r["company"] or "", r["title"] or "", pl), job[r["key"]])
        groups = {}
        for t in tasks:
            p = _parse_title(t.get("title"))
            if not p:
                continue
            jk = job_key(p.company, p.role, pl)
            hit = next((by_key[v] for v in sorted(card_keys(t, pl)) if v in by_key), jk)
            groups.setdefault(by_card.get(str(t["id"])) or hit, []).append(t)
        out, gone = [], set()
        if apps:
            todo = {str(t["id"]): t for t in tasks if _parse_title(t.get("title")) and t.get("status") == "todo"}
            found = con.execute("select key, title, jd_path, card_id from jobs where card_id is not null order by rowid").fetchall()
            hits = _app_hits(con, apps, [r for r in found if r["card_id"] in todo], same_role, [SAME_MAX])
            for r in found:
                if r["key"] in hits and r["card_id"] not in gone:
                    gone.add(r["card_id"])
                    out.append({"keep": f"applications/{hits[r['key']]}", "drop": [r["card_id"]], "title": todo[r["card_id"]]["title"]})
                    if apply:
                        board("note", r["card_id"], f"duplicate of applications/{hits[r['key']]}: already applied")
                        board("done", r["card_id"])
        for ts in groups.values():
            ts = [t for t in ts if str(t["id"]) not in gone and not _closed_as_dupe(t)]
            if len(ts) < 2 or all(t.get("status") == "done" for t in ts):
                continue
            # keep a done card (applied or closed) first, then one in progress, then the oldest todo
            ts.sort(key=lambda t: ({"done": 0, "todo": 2}.get(t.get("status"), 1), t.get("created_at") or "", int(t["id"])))
            keep = str(ts[0]["id"])
            drop = [str(t["id"]) for t in ts[1:] if t.get("status") == "todo"]
            out.append({"keep": keep, "drop": drop, "title": ts[0]["title"]})
            for card in drop if apply else ():
                board("note", card, f"duplicate of #{keep}")
                board("done", card)
                with con:
                    con.execute("update jobs set card_id=? where card_id=?", (keep, card))
        return out
    finally:
        con.close()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("company")
    c.add_argument("title")
    c.add_argument("--ad")
    d = sub.add_parser("dupes")
    d.add_argument("--apply", action="store_true")
    args = p.parse_args(argv)
    db, runs = Path(settings.path("database")), Path(settings.path("runs"))
    import job_scorer  # here: the modules of the scoring and of the cards are needed only by the commands
    if args.cmd == "check":
        code, hits = check(db, args.company, args.title, args.ad, apps=application_jds(),
                           same_role=job_scorer.make_same_role(runs / "check_tokens.jsonl"))
        print("\n".join(hits) or "no match")
        return code
    import job_cards
    ask = job_scorer.make_same_role(runs / "dupes_tokens.jsonl")
    for g in dupes(db, job_cards.board_cli, dt.datetime.now(), apply=args.apply, same_role=ask, apps=application_jds()):
        print(f"keep {'' if g['keep'].startswith('applications/') else '#'}{g['keep']}, close {', '.join('#' + i for i in g['drop']) or 'none (not todo)'}: {g['title']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
