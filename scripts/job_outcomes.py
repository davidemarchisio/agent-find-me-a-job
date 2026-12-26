#!/usr/bin/env python3
"""Outcomes by source and fit band: of the roles that got a job card, how many the user applied to, and how many got a reply.

It reads the state of the search (source, fit, card) and the rows of the tracker (tracker.rows():
company, role, stage). A role and a row are compared by employer and title only, like
job_applied. A row with the stage "prepared, not sent" is no application. A stage that is blank
or "No reply" is no reply yet.

  python3 scripts/job_outcomes.py    print the table
Test: python3 scripts/test_job_outcomes.py
"""
import sys
from collections import defaultdict
from pathlib import Path

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import job_state  # noqa: E402
import settings  # noqa: E402
import tracker  # noqa: E402
from job_applied import NOT_SENT, title_key  # noqa: E402


def band(fit):
    return "80+" if fit >= 80 else f"{fit // 10 * 10}-{fit // 10 * 10 + 9}"


def outcomes(jobs, rows):
    """{(source, band): [cards, applied, replied]} for the jobs with a card. rows are the rows of tracker.rows()."""
    stage = {title_key(r["company"], r["role"]): r["stage"].strip() for r in rows if r["stage"].strip() != NOT_SENT}
    out = defaultdict(lambda: [0, 0, 0])
    for j in jobs:
        if not j["card_id"] or j["fit"] is None:
            continue
        k = j["key"].rsplit("|", 1)[0]
        n = out[(j["source"] or "unknown", band(j["fit"]))]
        n[0] += 1
        if k in stage:
            n[1] += 1
            n[2] += stage[k] not in ("", tracker.NO_REPLY)
    return dict(out)


def table(result):
    lines = ["| Source | Fit | Cards | Applied | Replied |", "|---|---|---|---|---|"]
    lines += [f"| {s} | {b} | {c} | {a} | {r} |" for (s, b), (c, a, r) in sorted(result.items())]
    return "\n".join(lines)


def main():
    db = Path(settings.path("database"))
    if not db.exists():  # connect() would make an empty state file
        sys.exit("no state of the search yet: run a search first")
    con = job_state.connect(db)
    try:
        jobs = [dict(r) for r in con.execute("select key, source, fit, card_id from jobs")]
    finally:
        con.close()
    print(table(outcomes(jobs, tracker.rows())))


if __name__ == "__main__":
    main()
