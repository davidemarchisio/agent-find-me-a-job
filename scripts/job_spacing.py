#!/usr/bin/env python3
"""The company limit of the search: how many applications go to one company in a time. No model.

The history is a list of (employer|title key, date): the dated rows of the tracker and the dated job cards
(job_applied.fetch), and the roles that this search makes cards for, dated today. A fixed limit blocks a role
until the time since the application number N has passed. The user writes the fixed limits in the file of
the open processes (settings.path("processes")), below the heading HEADING, as a table: company,
applications, days. With no fixed limit, application number SOFT + 1 to one company in WINDOW days is
shown to the user with a question, and is not blocked.
"""
import datetime as dt
import re
from pathlib import Path

import settings
from job_applied import company_group, title_key

WINDOW, SOFT = 14, 3  # up to 3 applications to one company in 2 weeks need no question
ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|", re.M)
HEADING = "## Application limits"


def company(name):
    return title_key(name, "x").rsplit("|", 1)[0]


def load_limits(path=None):
    """{folded company: (applications, days)}. An empty file has no limits. A missing file, or a file with text
    and without the heading, raises: a search never runs without the limits that the user wrote."""
    path = Path(path or settings.path("processes"))
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return {}
    if HEADING not in text:
        raise ValueError(f"no section '{HEADING}' in the file {path.name}")
    section = text.split(HEADING, 1)[1].split("\n## ", 1)[0]
    return {company(c): (int(n), int(d)) for c, n, d in ROW.findall(section)}


def check(own, history, limits, today):
    """(the last blocked day or None, a note or None) for the role with the key `own`: the role is sent after that day.
    Its own entries do not count."""
    co = company_group(own.split("|")[0])  # two spellings of one company are one company, as in job_applied.matcher
    dates = sorted((d for k, d in history if k != own and company_group(k.split("|")[0]) == co), reverse=True)
    n, days = next((v for c, v in limits.items() if company_group(c) == co), (0, 0))
    recent = [d for d in dates if d > today - dt.timedelta(days)]
    if n and len(recent) >= n:  # the day after the last blocked day is free
        return recent[n - 1] + dt.timedelta(days - 1), None
    recent = [d for d in dates if d > today - dt.timedelta(WINDOW)]
    return None, f"Application {len(recent) + 1} to this company in 2 weeks: keep it?" if len(recent) >= SOFT else None
