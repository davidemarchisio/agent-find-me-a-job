"""The SQLite state of the job search: the tables, the key of a job and the dated copies.

One row for each employer|title|place; job_same groups rows into jobs. One writer at a time.

The text fold keeps each letter and digit of the Latin script. Text in another script
is not compared in this version (see the known failures in test_job_state.py).

The words of a country are data: the legal forms of a company name, the gender tags of
a title, the spellings of a city. pack_words(field) gives the shipped words (the file
SHIPPED in the folder of the packs) and, after them, the words of each pack of the user
(the field of that name in its region file). They are read one time for each personal
folder. No such word is in code.
"""
import hashlib
import json
import os
import re
import sqlite3
import unicodedata
from pathlib import Path

import settings

VERSION = 1
SCHEMA = """
create table if not exists jobs (
  key text primary key not null,  -- employer|title|place (job_same groups rows into jobs)
  urls text not null default '[]', company text, title text, location text,
  posted text, deadline text, first_seen text, last_checked text,
  status text not null, drop_reason text, flag text,
  fit integer, p_must integer, p_work integer, p_level integer, p_domain integer, p_practical integer,
  low_competition integer not null default 0, seniority integer not null default 0,
  spacing_blocked integer not null default 0,
  source text, language text, card_id text, jd_path text, employer_page text, fit_reasons text, contact text, pay text, relocation text,
  open_check text  -- "not confirmed open": the expiry check could read no page of the job (job_pass.expiry_sweep)
);
create table if not exists source_runs (
  run_at text, source text, ok integer, leads integer, error text
);
create table if not exists found (  -- each source that gave a row in a pass
  run_at text not null, source text not null, key text not null, primary key (run_at, source, key)
);
create table if not exists same_role (  -- the answer of the model for two ads that are almost the same (job_same)
  pair text primary key not null, same integer not null, quote text, why text, asked text
);
create table if not exists swept (  -- each row that the expiry sweep closed, as it was before, so that the sweep can be undone
  run_at text not null, key text not null, status text, drop_reason text, card text, why text
);
"""
SHIPPED = ("regions", "ad-words.json")
_WORDS, _GENDER = {}, {}  # read one time for each personal folder
# The Latin letters that have no base form: Unicode does not split them into a letter and a mark.
NO_BASE = str.maketrans({"ø": "o", "ł": "l", "đ": "d", "ð": "d", "þ": "th", "œ": "oe", "æ": "ae", "ı": "i",
                         "ħ": "h", "ŧ": "t"})


def _latin(char):
    """A digit from 0 to 9 or a letter of the Latin script."""
    if char.isascii():
        return char.isalnum()
    return char.isalpha() and unicodedata.name(char, "").startswith("LATIN")


def _fold(text):
    """Small letters with no marks, the words joined by one space: ä -> a, ß -> ss, ø -> o."""
    plain = unicodedata.normalize("NFKD", (text or "").casefold())
    plain = "".join(c for c in plain if not unicodedata.combining(c)).translate(NO_BASE)
    return " ".join("".join(c if _latin(c) else " " for c in plain).split())


def _optional(key):
    try:
        return settings.get(key)
    except settings.SettingsError as error:
        if not str(error).startswith("missing"):
            raise
        return None


def pack_words(field):
    """The shipped words of a field, then the words of each pack of the user. A field of names gives a dict."""
    my = settings.path("my")
    if (my, field) not in _WORDS:
        with open(os.path.join(settings.path("repo"), *SHIPPED), encoding="utf-8") as f:
            found = [json.load(f).get(field)]
        found += [_optional(f"region.{pack}.{field}") for pack in _optional("profile.regions") or []]
        found = [part for part in found if part]
        if any(isinstance(part, dict) for part in found):
            _WORDS[(my, field)] = {name: value for part in found for name, value in part.items()}
        else:
            _WORDS[(my, field)] = list(dict.fromkeys(word for part in found for word in part))
    return _WORDS[(my, field)]


def folded(field):
    """The words of a field in the form that is compared, as a set."""
    key = (settings.path("my"), field, "folded")
    if key not in _WORDS:
        _WORDS[key] = {_fold(word) for word in pack_words(field)} - {""}
    return _WORDS[key]


def legal():
    """The legal forms of a company name."""
    return folded("company_forms")


def cities():
    """Another spelling of a city and its one name, both folded."""
    key = (settings.path("my"), "city_names", "folded")
    if key not in _WORDS:
        _WORDS[key] = {_fold(other): _fold(name) for other, name in dict(pack_words("city_names")).items()}
    return _WORDS[key]


def gender():
    """The pattern of a gender tag in a title: tags with a stroke between them, or a gender word alone in brackets."""
    my = settings.path("my")
    if my not in _GENDER:
        def any_of(field):
            return "|".join(re.escape(word).replace("\\ ", "\\s+")
                            for word in sorted(pack_words(field), key=len, reverse=True)) or "(?!)"
        tags, words = any_of("gender_tags"), any_of("gender_words")
        _GENDER[my] = re.compile(rf"\(\s*({words})\s*\)"
                                 rf"|\(?\b({tags})\b\.?(\s*[/|]\s*(({tags})\b\.?|\*)){{1,4}}\)?", re.I)
    return _GENDER[my]


def dedup_key(company, title, location):
    """The key employer|title|place. A missing place stays its own value: it never matches a named place."""
    forms = legal()
    co = " ".join(t for t in _fold(company).split() if t not in forms)
    ti = _fold(gender().sub(" ", title or ""))
    loc = _fold((location or "").split(",")[0])
    return f"{co}|{ti}|{cities().get(loc, loc) or '-'}"


STAND_IN = " ~"  # in the place of a key, before the mark of a link: see stand_in_key()


def stand_in_key(key, url):
    """The key of an ad whose company is the name of its source, because the source names no employer. Two such
    ads with one title and one place can be the jobs of two employers, so each link has its own key: the key
    ends with a mark of the link. The same link gives the same key in each search."""
    return key + STAND_IN + hashlib.sha1(url.encode()).hexdigest()[:8]


def stand_in(key):
    """The mark of the link at the end of such a key, or "" for each other key."""
    place = key.rsplit("|", 1)[-1]
    return STAND_IN + place.rsplit(STAND_IN, 1)[1] if STAND_IN in place else ""


def connect(path):
    return _ready(sqlite3.connect(path))


def read_copy(path):
    """A copy of the state in memory, with the tables of now. The file is opened read-only: no byte of it
    changes, also not for a file from before a table or a column."""
    src = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        con = sqlite3.connect(":memory:")
        src.backup(con)
    finally:
        src.close()
    return _ready(con)


def _ready(con):
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    for column in {"source", "open_check"} - {r["name"] for r in con.execute("pragma table_info(jobs)")}:
        con.execute(f"alter table jobs add column {column} text")  # a file from before the column
    if con.execute("pragma user_version").fetchone()[0] == 0:
        con.execute(f"pragma user_version={VERSION}")
    return con


def urls(row):
    return json.loads(row["urls"])


def backup(path, backup_dir, now, keep=14):
    """Copy the live file with the backup function of SQLite (safe beside WAL), then keep the newest `keep` copies."""
    path = Path(path)
    if not path.exists():
        return None
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    dest = backup_dir / f"{path.stem}-{now:%Y%m%d-%H%M%S}.db"
    src = sqlite3.connect(path)
    try:
        dst = sqlite3.connect(dest)
        try:
            with dst:
                src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    for old in sorted(backup_dir.glob(f"{path.stem}-*.db"))[:-keep]:
        old.unlink()
    return dest
