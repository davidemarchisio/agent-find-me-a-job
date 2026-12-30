#!/usr/bin/env python3
"""The employer-page reader: the open jobs on the pages of a site, by configuration.

Command: job_employer.py PACK [--since YYYY-MM-DD] [--all-titles]
Python:  run(pack, since=None, all_titles=False)   the same lines as dicts; a job can hold "jd"
         read(items, ...)                          the same for given sources and filter values

For each site the command prints one status line as JSON
    {"source", "status", "jobs", "error"}
and then one line for each job: {"source", "title", "url", "location", "posted"}, with
"company" and "deadline" when the page of the job gives them. "posted" is YYYY-MM-DD, or ""
when the site gives no date. --since keeps the jobs of that day and later, each job with
no date, and an older job whose page names a closing date that has not passed. An older job whose
date is on the list already is opened in the first search of a user only (first=True). One site gets
OLD_ADS (10) such requests at most, inside its "max_ads" and after the jobs that are in time: first
the towns of the user, and then by date with the youngest first. "old" in the status line is the number of the older jobs
that fit by their title and that were left out. "more" is there when a higher number of ads gives more
of the site: its address, and the sentence with the command that raises it (more_ads). One site that
fails never stops the others.

The status of a site:
    ok          it was read
    truncated   it was read up to a limit of its entry
    list only   its list was read; the site does not permit its ad pages, and none was opened
    off         no request was made: the error says why
    forbidden   robots.txt does not permit the list
    blocked     the site refused the read of its list page through a browser; the next site is read
    failed      each other problem, also a list as JSON that the site refused

The sites are the sources of the pack (sources.json) with the field "page". A new site is a
new entry there: this file holds no site, no employer and no country value. One site:

    {"reader": "pages", "name": "the employer or the board", "country": "DE",
     "address": "see the kinds", "page": {"kind": "list", ...}, "status": {"pages": {...}}}

The three kinds of "page", and the address of each:
    list     A list page, read as Markdown through a browser. "link" is an expression that
             finds the address of a job. An image in the text of a link is no part of the
             title; a link with only an image gets the text of the image. The place and the date come from the table cells
             after the link. Optional: "split", the sign between the parts of a link text
             "title, place, ..."; "range", an expression with two groups (first, last) for
             the text of the page that names its jobs ("7 - 12 of 300+"): a page that shows
             fewer jobs is read one more time; "reader", the name of a reader of
             scripts/job_fetch.py for the list page: the outside service, or the local
             browser (the names are in that file). With no name it is the outside service: it
             needs no browser on this computer, and it sees the address of the list page.
             The user can pick the local one (setup_sources.py outside PACK ADDRESS off).
    sitemap  The address of the site, or of one sitemap file (.xml). The job addresses come
             from the sitemaps that robots.txt names, the newest first. "link" is an
             expression that finds the address of a job. Only a page with job data is a job.
    json     An address that gives JSON, or a page that holds JSON in a script element (the
             data of the page). "rows" is the path to the list of jobs (a.b.c); without it
             the JSON itself is the list. "title", "location" and "posted" are the paths in
             one job. "link" is the address of the job: one path as {a.b}, or a text with
             {path} parts. A link with no host is on the host of the list.
For list and json: an address with {q} has a search by word: the site is read one time for each
title of the user (profile.targets.titles), with the title in place of {q}, and a job that two
titles find is one job. The title is written in small letters, and a space in the query is "+": many
sites lead each other form to this one, and that costs a second request for each title. So one entry serves each title: a fixed list page of one title finds
that title only. {q} has no meaning for the kind sitemap.
A search by place is a second field of the entry: "place_address", the same search with {place}
at the place of the town, on the same host. A user who named towns (profile.places) gets it in
place of "address": one search for each title and each town, with the local name of the town
(job_flags.search_towns). Each other user (a whole country, remote work only, no place) gets
"address", and so does a source with no such field. In the path of the address the town has the
form of a path (reggio-nell-emilia, koeln), after the "?" it is the name itself.
    example: "address": "https://musterstellen.example/search?q={q}",
             "place_address": "https://musterstellen.example/search?q={q}&where={place}"
One read of a site makes at most MAX_SEARCHES (20) such searches: each title in the first town,
then each title in the next town. With more than 20 titles, each title is asked in the first town
only. The status is then "truncated". Each search can have "max_pages" pages. A town whose search
fails is left out, and the site fails when no search gave an answer. Some sites lead the address
with a town to a second address, with the region of the town. The reader keeps the form of the second
address after the first title, and it asks for the next titles of that town there: one request for
each title. This holds for one read of the kind list with no {n}, and for a reader that names the
last address (the local browser).
For list and json: an address with {n} is a paged list. n starts at "first" (0) and grows by
"step" (1), for "max_pages" (10) pages, and the list ends at a page with no new job.
For each kind: "pause", the seconds between two requests (3), and "max_ads" (50). Also
"company": the company of each job whose page names no employer, for the job page of one
employer and for a recruiter that names no client. Without it the search drops such a job.

The rules:
- A site is read only when its own status for the reader type pages is on (scripts/sources.py).
- Each address is opened through scripts/job_fetch.py: no private address, no host on the
  list of hosts that are not read, robots.txt for each address, and one more try after an
  error of a plain request. A refusal counts for its one page: the next page is asked.
- One read opens one address one time, also when two titles, two towns, two forms of the address or a
  redirect lead to it. A job that was opened has the field "page": the status and the text of its page, or
  the error of the read. The search takes the ad from it, and setup tests the ad with it: no second request.
- The page of each job with a wanted title is opened for its job data (JSON-LD, the type
  JobPosting): title, place, dates, employer and the full text. A page with no job data, a
  dead page, a page that the site refused and a page that must not be opened keep the data
  of the list, with no text. The page of the next job is opened as each other page.
- The title filter is the one of scripts/fetch_ats.py: profile.targets.title_words and
  profile.targets.skip_words. --all-titles turns it off.

Test: python3 scripts/test_job_employer.py
"""
import datetime as dt
import html
import json
import re
import shlex
import sys
import time
import urllib.parse

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import fetch_ats  # noqa: E402
import job_fetch  # noqa: E402
import job_flags  # noqa: E402
import job_state  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402

READER = job_fetch.READER
MAX_PAGES, MAX_ADS, MAX_SITEMAPS, PAUSE = 10, 50, 20, 3
OLD_ADS = 10  # the older ads that the first search of a user opens on one site, to read their closing date
MAX_SEARCHES = 20  # the searches of one read of a site with a place address: titles times towns
LIST_READER = job_fetch.LIST_READER  # the reader of a list page whose entry names none: the outside service
SCRIPT = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.S | re.I)
IMAGE = re.compile(r'!\[([^\]]*)\]\([^)\s]*(?:\s+"([^"]*)")?\s*\)')  # an image: its alt text, its title
LINK = re.compile(r'\[((?:!\[[^\]]*\]\([^)]*\)|[^\]])+)\]\((https?://[^)\s]+)(?:\s+"([^"]*)")?[^)]*\)')  # the text can hold images
CELLS = re.compile(r"[ \t]*\|[ \t]*([^|\n]*)\|[ \t]*(\d{4}-\d\d-\d\d)?")  # the cells after a link, same line: place, date
PART = re.compile(r"\{([\w.]+)\}")


def _day(value, number=False):
    """A date value as YYYY-MM-DD, or "". A number is a time in milliseconds, when numbers count."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float) if number else str):
        return ""
    day = fetch_ats.day(value)
    return day if sources.DATE.fullmatch(day) else ""


def _dig(data, path):
    """The value at a path (a.b.c) of nested JSON objects, or None."""
    for name in filter(None, (path or "").split(".")):
        data = data.get(name) if isinstance(data, dict) else None
    return data


def jobposting(page):
    """The first schema.org JobPosting in the JSON-LD blocks of a page, or None."""
    for attributes, block in SCRIPT.findall(page):
        if "ld+json" not in attributes.lower():
            continue
        try:
            todo = [json.loads(block)]
        except ValueError:
            continue
        while todo:
            x = todo.pop()
            if isinstance(x, list):
                todo += x
            elif isinstance(x, dict):
                kinds = x.get("@type") if isinstance(x.get("@type"), list) else [x.get("@type")]
                if any(str(kind).rsplit("/", 1)[-1] == "JobPosting" for kind in kinds):  # the type can be a full address
                    return x
                todo += [x["@graph"]] if "@graph" in x else []
    return None


def _place(post):
    places = post.get("jobLocation") or []
    places = places if isinstance(places, list) else [places]
    addresses = [p.get("address") for p in places if isinstance(p, dict)]
    names = [a.get("addressLocality") if isinstance(a, dict) else a for a in addresses]
    return ", ".join(dict.fromkeys(n for n in names if isinstance(n, str) and n))


def _text(value):
    """A JSON-LD value as text: the name of an object, the first of a list, '' for anything else."""
    value = value[0] if isinstance(value, list) and value else value
    value = value.get("name") if isinstance(value, dict) else value
    return value if isinstance(value, str) else ""


def items(text, link, split=None):
    """{address: (title, place, posted)} for the job links of a list in Markdown. The first link to a job counts.
    A link with no text of its own gets the alt text or the title of its image, the title of the link, or the
    words of the address, until a later link to the same job has a text."""
    found, no_text = {}, set()
    for m in LINK.finditer(text):
        title, url = IMAGE.sub("", m[1]).strip(), m[2]
        if not re.search(link, url) or url in found and not (title and url in no_text):
            continue
        no_text.discard(url)
        if not title:
            image = IMAGE.search(m[1])
            title = (image and (image[1] or image[2]) or m[3] or _slug(url)).strip()
            no_text.add(url)
        place, posted = "", ""
        if split and split in title:
            title, place = [part.strip() for part in title.split(split)][:2]
        elif (cell := CELLS.match(text[m.end():m.end() + 300])):
            place, posted = cell[1].strip(), cell[2] or ""
        found[url] = (title, place, posted)
    return found


def _list_page(url, page, check, sleep, moved=None):
    def text():
        return check.read(url, page.get("reader", LIST_READER), moved)

    first = text()
    found = items(first, page["link"], page.get("split"))
    named = re.search(page["range"], first) if page.get("range") else None
    if named and len(found) < int(named[2]) - int(named[1]) + 1:  # a page can show fewer jobs than it names
        sleep(page.get("pause", PAUSE))
        found = {**found, **items(text(), page["link"], page.get("split"))}
    return found


def _rows(body, page):
    """The list of jobs of a JSON answer, or of the data of a page: the first script element
    with JSON that holds a list at the path "rows". With no path, the list must hold a job."""
    path = page.get("rows")
    try:
        found = _dig(json.loads(body), path)
    except ValueError:
        for _, text in SCRIPT.findall(body):
            start = re.search(r"[\[{]", text)
            try:
                found = _dig(json.JSONDecoder().raw_decode(text, start.start())[0], path) if start else None
            except ValueError:
                continue
            if isinstance(found, list) and (path or any(isinstance(row, dict) and _dig(row, page["title"]) for row in found)):
                return found
        found = None
    if not isinstance(found, list):  # a changed form must fail the source, not read as no job
        raise ValueError("the address gives no list of jobs")
    return found


def _field(row, path):
    """One field of a job as text: a text or a number, '' for each other value."""
    value = _dig(row, path)
    return str(value) if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""


def _address(base, template, row):
    """The address of one job: one field of the job, or a text with fields. '' when the field is empty."""
    whole = PART.fullmatch(template)
    if whole:
        value = _field(row, whole[1])
        return urllib.parse.urljoin(base, value) if value else ""
    return urllib.parse.urljoin(base, PART.sub(lambda m: urllib.parse.quote(_field(row, m[1])), template))


def _data_page(url, page, check):
    status, body = check(url)
    if status != 200:
        raise OSError("status %s" % status)
    found = {}
    for row in _rows(body, page):
        link = _address(url, page["link"], row) if isinstance(row, dict) else ""
        if urllib.parse.urlsplit(link).scheme in ("http", "https"):
            text = lambda key: str(_dig(row, page[key]) or "") if page.get(key) else ""  # noqa: E731
            found.setdefault(link, (text("title"), text("location"), _day(_dig(row, page.get("posted")), True)
                                    if page.get("posted") else ""))
    return found


def _paged(address, page, one, sleep):
    """({address: ...}, truncated) over the pages of a list. It ends at a page with no new job."""
    urls = [address]
    if "{n}" in address:
        urls = [address.replace("{n}", str(page.get("first", 0) + i * page.get("step", 1)))
                for i in range(page.get("max_pages", MAX_PAGES))]
    found = {}
    for url in urls:
        try:
            new = {key: job for key, job in one(url).items() if key not in found}
        except PermissionError:
            raise
        except (OSError, ValueError):  # a page past the end can be an error page: the list ends there
            if not found:
                raise
            new = {}
        if not new:
            return found, False
        found.update(new)
        sleep(page.get("pause", PAUSE))
    return found, "{n}" in address  # the last page of the limit still gave a new job


def sitemap_urls(address, link, check, since=None, older=None):
    """(title, address) of the job pages in the sitemaps that robots.txt names, the newest first.
    A page with no date is kept. An address that is a .xml file is the one sitemap to start from.
    older: a dict that gets the address and the date of each page that was left out for its date."""
    root = address.rstrip("/")
    if root.endswith(".xml"):
        todo = [root]
    else:
        _, rules = check(root + "/robots.txt")
        todo = re.findall(r"(?im)^sitemap:\s*(\S+)", rules) or [root + "/sitemap.xml"]
    urls, seen = {}, set()
    while todo and len(seen) < MAX_SITEMAPS:
        place = todo.pop(0)
        if place in seen:
            continue
        seen.add(place)
        try:
            status, body = check(place)
        except (OSError, ValueError):  # down or not permitted: skip it, keep the others
            continue
        if status != 200:  # also a sitemap that the site refused: the other sitemaps are read
            continue
        # An expression and no XML reader: one sign that is not valid XML must not lose the whole file.
        todo += [html.unescape(m) for m in re.findall(r"<(?:\w+:)?sitemap>\s*<(?:\w+:)?loc>\s*([^<\s]+)", body)]
        for block in re.findall(r"<(?:\w+:)?url>(.*?)</(?:\w+:)?url>", body, re.S):
            page = re.search(r"<(?:\w+:)?loc>\s*([^<\s]+)", block)
            mod = re.search(r"<(?:\w+:)?lastmod>\s*([^<\s]{10})", block)
            page, mod = html.unescape(page[1]) if page else "", mod[1] if mod else ""
            if not re.search(link, page):
                continue
            if not mod or not since or mod >= since:
                urls[page] = max(mod, urls.get(page, ""))  # one address in two sitemaps is one job
            elif older is not None:
                older[page] = max(mod, older.get(page, ""))
    for page in urls.keys() & (older or {}).keys():
        del older[page]
    return [(_slug(page), page) for page, _ in sorted(urls.items(), key=lambda entry: entry[1], reverse=True)]


def _slug(url):
    """The title words of a job address: its last path part with a letter that is no long ID."""
    parts = [urllib.parse.unquote(part) for part in urllib.parse.urlsplit(url).path.split("/") if part]
    words = [part for part in parts if re.search(r"[A-Za-z]", part) and not re.fullmatch(r"[0-9a-fA-F-]{32,36}", part)]
    return re.sub(r"[-_]+", " ", (words or parts or [""])[-1])


def _clean(value):
    """A title, a place or a company of a job as plain text: no tag of the page (<br>, <h2>), one space between words."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value)).split())


CUT = ("it was read up to a limit (max_pages pages or max_ads ads of its entry, or %d searches for your titles and towns): "
       "it can hold more jobs" % MAX_SEARCHES)


def more_ads(pack, source):
    """The sentence with the command that raises the number of ads of a site: to MAX_ADS, or to the double of the number."""
    number = max(MAX_ADS, 2 * source["page"].get("max_ads", MAX_ADS))
    return f"to read up to {number} ads: python3 scripts/setup_sources.py ads {pack} {shlex.quote(source['address'])} {number}"


UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})


def with_word(address, word):
    """The address of a search with the word in place of {q}, in the form that a site does not lead to another address."""
    path, mark, query = address.partition("?")
    word = word.lower()
    return path.replace("{q}", urllib.parse.quote(word)) + mark + query.replace("{q}", urllib.parse.quote_plus(word))


def second_form(address, word):
    """A function that gives the address for another word, from the second address that a site leads the search for
    this word to. None when the address does not hold the word one time only."""
    plain = lambda form, other: form.replace("{q}", urllib.parse.quote(other.lower()))  # noqa: E731 - a site can write a space as %20
    for fill in (with_word, plain):
        for coded in (urllib.parse.quote(word.lower()), urllib.parse.quote_plus(word.lower())):
            form = address.replace(coded, "{q}")
            if address.count(coded) == 1 and fill(form, word) == address:
                return lambda other: fill(form, other)
    return None


def searches(source, titles=(), towns=(), page=True):
    """(the addresses of one read of a source, True when the limit left a search out): one address for each title of
    the user, and with a place address one for each title and each town. {n} and {days} stay in the address.
    page: the address is a page of a site (with_word). With False it is an API: each word stays as it is written."""
    place = source.get("place_address") if towns else None
    address = place or source["address"]
    words = titles if "{q}" in address else [""]
    path, mark, query = address.partition("?")
    slug = lambda town: "-".join(job_state._fold(town.casefold().translate(UMLAUTS)).split())  # noqa: E731
    near = [path.replace("{place}", slug(town)) + mark + query.replace("{place}", (urllib.parse.quote_plus if page else urllib.parse.quote)(town))
            for town in (towns if place else [""])]
    found = [with_word(url, word) if page else url.replace("{q}", urllib.parse.quote(word)) for url in near for word in words]
    most = max(MAX_SEARCHES, len(words))
    return found[:most], len(found) > most


def read_searches(urls, one, by_town):
    """({address: job}, truncated) over the searches of one source. one(url) reads one search. by_town: the searches
    name a town, and a town that the site does not know is left out. A refusal is never left out."""
    found, cut, error, answered = {}, False, None, False
    for url in urls:
        try:
            new, more = one(url)
        except (PermissionError, robots.Blocked, robots.Forbidden):
            raise
        except (OSError, ValueError) as problem:
            if not by_town:
                raise
            error = problem
            continue
        answered = True
        for link, job in new.items():  # the first search that names a job keeps it
            found.setdefault(link, job)
        cut = cut or more
    if error and not answered:
        raise error
    return found, cut


def read_site(source, check, keep=lambda title: True, since=None, sleep=time.sleep, titles=(), towns=(),
              closed=lambda title, place: False, first=False):
    """(jobs, status, the number of ads of the list before the title filter, the number of ads that fit and are older than
    since, True when a higher number of ads gives more of it) of one site. `keep` is the title filter. titles: the titles
    of the user, for an address with {q}. towns: the towns of the user, for a source with a place address. closed(title,
    place): True for an ad of the list that is not opened. first: the first search of the user, which opens OLD_ADS older ads."""
    address, page = source["address"], source["page"]
    by_sitemap, pause, older = page["kind"] == "sitemap", page.get("pause", PAUSE), {}
    if by_sitemap:  # the words of the address stand for the title until the page is read
        found, cut = {url: (title, "", "") for title, url in sitemap_urls(address, page["link"], check, since, older)}, False
        left_out = False
    else:
        moved, forms = [], {}  # the second address of the last read, and the form of it for each town
        one = _data_page if page["kind"] == "json" else lambda url, page, check: _list_page(url, page, check, sleep, moved)
        if "{q}" in address and not titles:
            raise ValueError("the address has a search word ({q}) and the profile has no title (profile.targets.titles)")
        urls, left_out = searches(source, titles, towns)
        place = source.get("place_address") if towns else None

        def search(url):
            return _paged(url, page, lambda url: one(url, page, check), sleep)

        def by_town(url):
            """One search with a town. A site can lead its address to a second one, with the region of the town. The
            next titles are then asked at the second address, so each title costs one request."""
            town, number = divmod(urls.index(url), len(titles))
            if forms.get(town):
                try:
                    return search(forms[town](titles[number]))
                except PermissionError:
                    raise
                except (OSError, ValueError):  # the second address does not serve this title: ask the first one
                    pass
            moved.clear()
            answer = search(url)
            forms[town] = second_form(moved[-1], titles[number]) if moved else None
            return answer

        found, cut = read_searches(urls, by_town if place and "{q}" in place and "{n}" not in place else search, bool(place))
    every = {**found, **{url: (_slug(url), "", day) for url, day in older.items()}}
    fits = {}
    for url, job in every.items():
        if keep(job[0]) and not closed(job[0], job[1]):
            # two forms of one address are one job only with the same title and place: a page can hold more than one job,
            # and on a site with one page the fragment is the address of the job
            one_page = "#/" in url or "#!" in url
            fits.setdefault(url if one_page else (job_fetch.one_form(url), job[0], job[1]), (url, job))
    fits = list(fits.values())
    in_time = lambda one: fetch_ats.in_time({"posted": one[1][2]}, since)  # noqa: E731
    elsewhere = lambda one: not job_flags.names_a_town_of_the_user(one[1][1])  # noqa: E731
    wanted = sorted(filter(in_time, fits), key=elsewhere)  # max_ads cuts the other places first
    limit = page.get("max_ads", MAX_ADS)
    past = sorted((one for one in fits if not in_time(one)), key=lambda one: one[1][2], reverse=True)
    past.sort(key=elsewhere)
    extra = past[:min(OLD_ADS, max(0, limit - len(wanted)))] if first else []  # opened for their closing date
    old = len(past) - len(extra)
    jobs, opened, refused = [], 0, 0
    for url, (title, place, posted) in wanted[:limit] + extra:
        job, status, text = {"title": title, "url": url, "location": place, "posted": posted}, 0, ""
        try:
            status, text = check(url)
            opened += 1
            job["page"] = {"status": status, "text": text}
            sleep(pause)
        except PermissionError:
            refused += 1
        except (OSError, ValueError) as error:  # a dead page, or an address that is not public
            job["page"] = {"error": repr(error)}
            sleep(pause)
        post = jobposting(text) if status == 200 else None
        if post:
            more = {"title": _text(post.get("title")), "location": _place(post), "posted": _day(post.get("datePosted")),
                    "deadline": _day(post.get("validThrough")), "company": _text(post.get("hiringOrganization")),
                    "jd": _text(post.get("description"))}
            job.update({key: value for key, value in more.items() if value})
            if job.get("deadline") and job["deadline"] < (job["posted"] or "2000"):  # some sites fill the field with 1970
                del job["deadline"]
        elif by_sitemap:  # the words of an address alone are no job
            old += not in_time((url, (title, place, posted)))
            continue
        if not keep(job["title"]):
            continue
        if fetch_ats.in_time(job, since):
            jobs.append({key: _clean(value) if key in ("title", "location", "company") else value
                         for key, value in job.items()})
        else:
            old += 1
    status = "list only" if refused and not opened else "truncated" if cut or left_out or len(wanted) > limit else "ok"
    return jobs, status, len(found), old, cut or len(wanted) > limit


def refusal(items, source):  # noqa: A002 - the same name as in scripts/sources.py
    """The reason why a site is not read, or None. No request is made for a refused site."""
    if not sources.on(source.get("status", {}).get(READER)):
        return "the status of this source is not allowed, and the user did not switch it on"
    if not sources.may_open(items, source["address"], READER):
        return "the host is on the list of hosts that are not read"
    return None


def read(items, words=(), skip=(), since=None, all_titles=False, check=None, sleep=time.sleep, only=None, titles=None,  # noqa: A002
         towns=(), first=False, pack=None):
    """One status dict for each site of the sources, each followed by its jobs. only: the name
    of the one site to read; each other site gets no line and no request. titles: the titles of the
    user for an address with {q} (None: profile.targets.titles). towns: the towns of the user, for a
    source with a place address (job_flags.search_towns). first: the first search of the user (OLD_ADS).
    pack: the name of the pack, for the command of more_ads."""
    titles = fetch_ats._optional("profile.targets.titles", []) if titles is None else titles
    own = check
    keep = lambda title: all_titles or fetch_ats.on_track(title, words, skip)  # noqa: E731
    for source in items:
        if not source.get("page"):
            continue
        name = source.get("name") or source["address"]
        if only is not None and name != only:
            continue

        def line(status, jobs=0, error=""):
            return {"source": name, "status": status, "jobs": jobs, "error": error}

        reason = refusal(items, source)
        if reason:
            yield line("off", error=reason)
            continue
        try:
            check = own or job_fetch.make_check(items, once=True)  # its pages are those of this site
            jobs, status, given, old, more = read_site(source, check, keep, since, sleep, titles, towns,
                                            (lambda title, place: False) if all_titles else job_flags.not_opened, first)
        except job_fetch.Blocked as error:
            yield line("blocked", error=str(error))
            continue
        except PermissionError as error:
            yield line("forbidden", error=str(error))
            continue
        except Exception as error:  # one dead site must not stop the others
            yield line("failed", error=f"{type(error).__name__}: {error}")
            continue
        more = more_ads(pack, source) if pack and more and status == "truncated" else ""
        yield {**line(status, len(jobs), "" if status != "truncated" else f"{CUT}; {more}" if more else CUT), "all": given,
               **fetch_ats.too_old(old), **({"more": {"address": source["address"], "text": more}} if more else {})}
        for job in jobs:
            yield {"source": name, **job}


def run(pack, since=None, all_titles=False, **more):
    return read(sources.load(pack), fetch_ats._optional("profile.targets.title_words", []),
                fetch_ats._optional("profile.targets.skip_words", []), since, all_titles,
                **{"towns": job_flags.search_towns(pack), "pack": pack, **more})


def main(args):
    since, all_titles = None, "--all-titles" in args
    args = [a for a in args if a != "--all-titles"]
    try:
        if "--since" in args:
            i = args.index("--since")
            since = dt.date.fromisoformat(args[i + 1]).isoformat()
            del args[i:i + 2]
        if len(args) != 1 or args[0].startswith("-"):
            raise ValueError
    except (ValueError, IndexError):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        for line in run(args[0], since, all_titles):
            # the text of the ad and its page are for Python
            print(json.dumps({k: v for k, v in line.items() if k not in ("jd", "page")}, ensure_ascii=False))
    except (sources.SourcesError, settings.SettingsError) as error:
        print(f"job_employer: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
