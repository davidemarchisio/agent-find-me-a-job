#!/usr/bin/env python3
"""The ATS readers: the open jobs of each employer board of a pack, with the date of the employer.

Command: fetch_ats.py PACK [--since YYYY-MM-DD] [--all-titles]
Python:  run(pack, since=None, all_titles=False)   the same lines as dicts; a job can hold "jd"
         read(items, ...)                          the same for given sources and filter values

For each board the command prints one status line as JSON
    {"source", "status", "jobs", "error"}
and then one line for each job: {"source", "title", "url", "location", "posted"}.
A board that was read has "all" in its status line too: the number of its jobs before the title filter.
"posted" is YYYY-MM-DD, or "" when the board gives no date. --since keeps the jobs of that
day and later, and each job with no date. "old" in the status line is the number of the jobs that
fit by their title and are older. One board that fails never stops the others.

The status of a board:
    ok          it was read
    truncated   it was read up to the page limit of this file
    off         no request was made: the error says why
    blocked    the site refused the request of this board; the next board is read
    failed      each other problem

The employers are the sources of the pack (sources.json) with the field "ats". No employer
and no host of a board is in this file. One board:

    {"reader": "api", "ats": "greenhouse", "name": "the employer", "country": "DE",
     "address": "the address of the public job list of the board, as its ATS documents it",
     "status": {"api": {...}}}

The values of "ats", and what the reader needs from the address:
    greenhouse, ashby, lever, recruitee   the address of the list as JSON
    personio          the address of the XML list; a job link is /job/<id> on the same host
    teamtailor        the address of the RSS feed; the reader adds the offset of the page
    smartrecruiters   the path ends with companies/<company>/postings; the reader adds
                      limit, offset and country
    workday           the path is wday/cxs/<tenant>/<site>/jobs; a job link is <site>/... on
                      the same host

The rules:
- A board is read only when its own status for the reader type api is on (scripts/sources.py)
  and its host is not on the list of hosts that are not read. Setup writes each board with
  the switch on, and the user can switch each board off.
- Each of the eight ATS is read in one way: no ATS needs a switch of its own.
- Each address is opened through scripts/robots.py with the one client name, and it gets a
  line in the log of the run. robots.txt is not asked: the list of a board is an interface
  that its ATS makes for programs. robots.txt is for the pages of a site, and the page
  reader asks it for each ad page.
- An address that gets an error (a status of 400 or more, or no answer) gets one more try
  after job_fetch.RETRY_PAUSE seconds, with the same client name. A 404 and a 410 get none.
  A block that the second request got too fails that one board. The next board is read, also
  when it is on the same host: many employers share the host of one ATS.
- lever: 1 second between two calls.
- The place filter: a job is kept when the board names no country for it, or names a country
  of the pack: a code of region.<pack>.countries or a name of region.<pack>.country_names.
  The reader does not run without these names.
- The words of a relative date ("posted 3 days ago") are region.<pack>.posted_words: the
  entries today and yesterday, and days_ago, an expression with the number as group 1 and
  the "or more" sign as group 2. Without them such a date is "".
- A job holds its ad text ("jd", Python only) when the answer of the board holds it: greenhouse
  (content, with content=true in the address), ashby, lever, personio, recruitee and teamtailor.
  Such a job needs no ad page. For each other job the search reads the ad page with the page
  reader (scripts/job_fetch.py), also when the page is on the host of the board.
- The title filter: profile.targets.title_words and profile.targets.skip_words. A title is
  kept when it holds one of the title words (or the list is empty) and no skip word. A word
  is found in each place of the title, with no difference of case. A word in capital
  letters only is found as a whole word in capital letters. A title that the user removed in
  setup (profile.targets.unwanted_titles) drops a job as whole words only, and a target title
  or a title of the title list in the same job title wins: see unwanted(). --all-titles turns the filter off.

Test: python3 scripts/test_fetch_ats.py
"""
import datetime as dt
import email.utils
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import job_fetch  # noqa: E402
import job_levels  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402

READER = "api"  # the reader type of this file in the status of the sources
WAIT = {"lever": 1.0}  # seconds between two calls to one ATS
MAX_BYTES = 64 * 1024 * 1024
TIMEOUT = 120  # seconds for one answer: the feed of a large job board holds some thousand jobs and needs most of a minute
WORKDAY_PAGE, WORKDAY_MAX_PAGES = 20, 100
SR_PAGE, SR_MAX_PAGES = 100, 100
SR_JOB = "https://jobs.smartrecruiters.com/%s/%s"  # the public link of a job: the list holds none
TT = "{https://teamtailor.com/locations}"  # the XML namespace of the feed
TT_PAGE, TT_MAX_PAGES = 100, 20


def _get(url, body=None, sleep=None):
    """A request on the real network, with one more try after an error (job_fetch.again):
    (status, body). With a body it is a POST with JSON. A redirect is not followed: its body is
    the new address."""
    return job_fetch.again(_once, sleep)(url, body)


def _once(url, body=None):
    """One request on the real network."""
    headers = {robots.HEADER: robots.USER_AGENT, "Accept": "application/json, application/xml, */*"}
    data = None
    if body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    request = urllib.request.Request(url, data=data, headers=headers)
    try:
        with job_fetch._opener(job_fetch._NoRedirect(), job_fetch._Handlers()).open(request, timeout=TIMEOUT) as answer:
            return answer.status, answer.read(MAX_BYTES)
    except urllib.error.HTTPError as error:
        with error:
            return error.code, (error.headers.get("Location") or "").encode()


def day(value):
    """ISO timestamp or ms epoch to YYYY-MM-DD; '' when missing."""
    if value in (None, ""):
        return ""
    if isinstance(value, (int, float)):
        return dt.datetime.fromtimestamp(value / 1000, dt.timezone.utc).date().isoformat()
    return str(value)[:10]


def relative_day(text, today, words):
    """A relative date of a board to a date, with the words of the pack; '' when it is not one."""
    text = (text or "").strip().casefold()
    if not text:
        return ""
    if text == str(words.get("today", "")).casefold():
        days = 0
    elif text == str(words.get("yesterday", "")).casefold():
        days = 1
    else:
        try:
            m = re.fullmatch(words["days_ago"], text, re.I)
            days = int(m.group(1)) + (1 if m.lastindex > 1 and m.group(2) else 0)  # "30+" is 31 at least
        except (KeyError, TypeError, AttributeError, IndexError, ValueError, re.error):
            return ""
    return (today - dt.timedelta(days=days)).isoformat()


def rfc_day(text):
    """RSS pubDate to YYYY-MM-DD; '' when missing or unreadable, so one bad item does not stop the feed."""
    try:
        return email.utils.parsedate_to_datetime(text).date().isoformat()
    except (TypeError, ValueError):
        return ""


def in_time(job, since, today=None):
    """True for an ad of the day since or later, an ad with no date, and an older ad whose closing date has not passed."""
    return not since or not job.get("posted") or job["posted"] >= since \
        or (job.get("deadline") or "") >= (today or dt.date.today().isoformat())


def too_old(count):
    """The part of a status line for the ads that fit by their title and that in_time left out."""
    return {"old": count} if count else {}


def in_place(countries, wanted):
    """True when the board names no country, or one that is wanted."""
    countries = {str(c).casefold() for c in countries if c}
    return not countries or bool(countries & wanted)


def _ad(job, *texts):
    """The job with its ad text ("jd") when the answer of the board holds it: such a job needs no ad page."""
    text = "".join(part for part in texts if isinstance(part, str))
    return {**job, "jd": text} if text.strip() else job


def _parts(rows, name, value):
    """The named parts of an ad as one text: a heading and the text of each part."""
    return "".join("<h3>%s</h3>%s" % (row.get(name) or "", row.get(value) or "") for row in rows or [] if isinstance(row, dict))


def parse_greenhouse(text):
    return [_ad({"title": j["title"], "url": j["absolute_url"], "location": (j.get("location") or {}).get("name", ""),
                 "posted": day(j.get("first_published"))}, j.get("content")) for j in json.loads(text)["jobs"]]


def ashby_country(place):
    return ((place.get("address") or {}).get("postalAddress") or {}).get("addressCountry")


def parse_ashby(text, wanted):
    return [_ad({"title": j["title"], "url": j["jobUrl"], "location": j.get("location", ""),
                 "posted": day(j.get("publishedAt"))}, j.get("descriptionHtml")) for j in json.loads(text)["jobs"]
            if in_place(map(ashby_country, [j, *(j.get("secondaryLocations") or [])]), wanted)]


def parse_lever(text):
    return [_ad({"title": j["text"], "url": j["hostedUrl"], "location": (j.get("categories") or {}).get("location", ""),
                 "posted": day(j.get("createdAt"))}, j.get("description"), _parts(j.get("lists"), "text", "content"),
                j.get("additional")) for j in json.loads(text)]


def parse_personio(text, address):
    return [_ad({"title": p.findtext("name", ""), "url": urllib.parse.urljoin(address, "/job/%s" % p.findtext("id")),
                 "location": p.findtext("office", ""), "posted": day(p.findtext("createdAt"))},
                _parts([{"name": d.findtext("name"), "value": d.findtext("value")} for d in p.iter("jobDescription")],
                       "name", "value"))
            for p in ET.fromstring(text).iter("position")]


def parse_smartrecruiters(text, company, wanted):
    data = json.loads(text)
    return [{"title": j["name"], "url": SR_JOB % (company, j["id"]),
             "location": (j.get("location") or {}).get("fullLocation", ""), "posted": day(j.get("releasedDate"))}
            for j in data["content"] if in_place([(j.get("location") or {}).get("country")], wanted)
            ], data.get("totalFound", 0)


def parse_workday(text, base, today, words):
    data = json.loads(text)
    return [{"title": j["title"], "url": base + j["externalPath"],
             "location": j.get("locationsText", ""), "posted": relative_day(j.get("postedOn"), today, words)}
            for j in data.get("jobPostings", [])], data.get("total", 0)


def workday_facets(text, wanted):
    """appliedFacets for the values of the board that name a wanted country, or {} when it
    has none (then each country is read)."""
    for facet in json.loads(text).get("facets", []):
        found = [value["id"] for value in facet.get("values", [])
                 if str(value.get("descriptor", "")).casefold() in wanted]
        if found:
            return {facet["facetParameter"]: found}
    return {}


def parse_recruitee(text):
    return [{"title": o["title"], "url": o["careers_url"], "location": o.get("location") or "",
             "posted": day(o.get("published_at")), "jd": (o.get("description") or "") + (o.get("requirements") or "")}
            for o in json.loads(text)["offers"]]


def parse_teamtailor(text):
    roles = []
    for item in ET.fromstring(text).iter("item"):
        place = item.find(f"{TT}locations/{TT}location")
        city = "" if place is None else place.findtext(f"{TT}city") or place.findtext(f"{TT}name") or ""
        roles.append({"title": item.findtext("title", ""), "url": item.findtext("link", ""), "location": city,
                      "posted": rfc_day(item.findtext("pubDate")),
                      "jd": item.findtext("description") or ""})
    return roles


def _with(address, **query):
    return address + ("&" if "?" in address else "?") + urllib.parse.urlencode(query)


def fetch(ats, address, http, codes=(), wanted=frozenset(), posted=None, today=None):
    """(jobs, truncated) of one board. http(url, body=None) gives the text of an address."""
    if ats == "greenhouse":
        return parse_greenhouse(http(address)), False
    if ats == "ashby":
        return parse_ashby(http(address), wanted), False
    if ats == "lever":
        return parse_lever(http(address)), False
    if ats == "personio":
        return parse_personio(http(address), address), False
    if ats == "recruitee":
        return parse_recruitee(http(address)), False
    if ats == "teamtailor":  # the feed gives 100 jobs for each call
        roles = []
        for n in range(TT_MAX_PAGES):
            page = parse_teamtailor(http(_with(address, offset=n * TT_PAGE)))
            roles += page
            if len(page) < TT_PAGE:
                return roles, False
        return roles, True
    parts = urllib.parse.urlsplit(address)
    path = parts.path.strip("/").split("/")
    if ats == "smartrecruiters":
        if len(path) < 3 or path[-3] != "companies" or path[-1] != "postings":
            raise ValueError("the address has not the form of this ATS")
        company = path[-2]
        country = {"country": codes[0]} if len(codes) == 1 else {}  # the API takes one country
        roles = []
        for n in range(1, SR_MAX_PAGES + 1):
            page, total = parse_smartrecruiters(
                http(_with(address, limit=SR_PAGE, offset=(n - 1) * SR_PAGE, **country)), company, wanted)
            roles += page
            if n * SR_PAGE >= total:  # not "not page": a page of only foreign jobs is empty after the filter
                return roles, False
        return roles, True
    if ats == "workday":
        if len(path) != 5 or path[:2] != ["wday", "cxs"] or path[4] != "jobs":
            raise ValueError("the address has not the form of this ATS")
        base = "%s://%s/%s" % (parts.scheme, parts.netloc, path[3])
        facets = workday_facets(http(address, {"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""}),
                                wanted)
        roles, total = [], 0
        for n in range(WORKDAY_MAX_PAGES):
            page, count = parse_workday(http(address, {"appliedFacets": facets, "limit": WORKDAY_PAGE,
                                                       "offset": n * WORKDAY_PAGE, "searchText": ""}),
                                        base, today, posted or {})
            total = total or count  # some boards send the total on the first page only, 0 after
            roles += page
            if not page or len(roles) >= total:
                return roles, False
        return roles, True  # shortcut: stops after 2,000 jobs
    raise ValueError("unknown ats")


ATS = ("greenhouse", "ashby", "lever", "personio", "teamtailor", "smartrecruiters", "workday", "recruitee")


def refusal(items, source):
    """The reason why a board is not read, or None. No request is made for a refused board."""
    status = source.get("status", {}).get(READER)
    if source["ats"] not in ATS:
        return "unknown ats"
    if not sources.on(status):
        return "this board is off: its status has no switch that is on"
    if not sources.may_open(items, source["address"], READER):
        return "the host is on the list of hosts that are not read"
    return None


def _holds(title, words):
    return any(re.search(r"(?<!\w)%s(?!\w)" % re.escape(word), title) if word.isupper() else word.casefold() in title.casefold()
               for word in words)


def unwanted(title, titles, gone):
    """True when a title of the list gone names the job. Only whole words count, so "Leiter Logistik" does not drop
    "Lagerleiter Logistik". At one place of the title the longest title counts, and a target title that is left wins."""
    if not gone:
        return False
    text, found = f" {job_levels.fold(title)} ", set()
    for name in sorted({job_levels.fold(name) for name in [*titles, *gone]} - {""}, key=lambda name: (-len(name), name)):
        if f" {name} " in text:
            text = text.replace(f" {name} ", " | ")
            found.add(name)
    return bool(found) and not found & {job_levels.fold(name) for name in titles}


def on_track(title, words, skip):
    title, gone = title or "", _optional("profile.targets.unwanted_titles", [])
    skip = [word for word in skip if word not in gone]  # a profile of an older version holds the unwanted titles here too
    return (not words or _holds(title, words)) and not _holds(title, skip) and not (gone and unwanted(
        title, [*_optional("profile.targets.titles", []), *_near(gone)], gone))


def _near(gone):
    """The titles of the title list of the user: a removed title takes none of them away."""
    try:
        with open(settings.path("titles"), encoding="utf-8") as f:
            found = [title for titles in json.load(f)["tracks"].values() for title in titles]
    except FileNotFoundError:
        return []
    named = {job_levels.fold(title) for title in gone}
    return [title for title in found if job_levels.fold(title) not in named]


def read(items, countries=(), names=(), posted=None, words=(), skip=(), since=None, all_titles=False,
         today=None, get=_get, sleep=time.sleep, only=None):
    """One status dict for each board of the sources, each followed by its jobs. only: the name
    of the one board to read; each other board gets no line and no request."""
    codes = [country.lower() for country in countries]
    wanted = frozenset(value.casefold() for value in (*codes, *names))
    today = today or dt.date.today()
    called = set()
    for source in items:
        ats = source.get("ats")
        if not ats:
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

        def http(url, body=None):
            if ats in WAIT and ats in called:
                sleep(WAIT[ats])
            called.add(ats)
            return robots.fetch(url, robots.INTERFACE, lambda u: get(u, body if u == url else None)).decode("utf-8", "replace")

        try:
            roles, truncated = fetch(ats, source["address"], http, codes, wanted, posted, today)
        except robots.Blocked as error:  # this board only: the next board is read, also on the same host
            yield line("blocked", error=str(error))
            continue
        except robots.Forbidden as error:
            yield line("forbidden", error=str(error))
            continue
        except Exception as error:  # one dead board must not stop the others
            yield line("failed", error=f"{type(error).__name__}: {error}")
            continue
        given = len(roles)
        fits = [r for r in roles if all_titles or on_track(r["title"], words, skip)]
        roles = [r for r in fits if in_time(r, since)]
        yield {**line("truncated" if truncated else "ok", len(roles)), "all": given, **too_old(len(fits) - len(roles))}
        for role in roles:
            yield {"source": name, **role}


def _optional(key, default):
    try:
        return settings.get(key)
    except settings.SettingsError as error:
        if not str(error).startswith("missing:"):
            raise
        return default


def run(pack, since=None, all_titles=False, **more):
    names = settings.get(f"region.{pack}.country_names")
    if not names or not all(isinstance(name, str) and name.strip() for name in names):
        raise settings.SettingsError(f"missing: region.{pack}.country_names")
    return read(sources.load(pack), settings.get(f"region.{pack}.countries"), names, _optional(f"region.{pack}.posted_words", {}),
                _optional("profile.targets.title_words", []), _optional("profile.targets.skip_words", []),
                since, all_titles, **more)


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
            print(json.dumps({k: v for k, v in line.items() if k != "jd"}, ensure_ascii=False))  # the ad text is for Python
    except (sources.SourcesError, settings.SettingsError) as error:
        print(f"fetch_ats: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
