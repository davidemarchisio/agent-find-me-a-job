#!/usr/bin/env python3
"""The tracker: one row for each application. The default storage is a CSV file in the personal folder.

  python3 scripts/tracker.py add --company "..." --role "..." [--date YYYY-MM-DD] [--contact ...]
                                 [--method ...] [--stage ...] [--notes ...]
  python3 scripts/tracker.py list
  python3 scripts/tracker.py sync               retry the rows that an earlier run could not write
  python3 scripts/tracker.py set-stage [--file FILE]    write the stages of an evidence file
  python3 scripts/tracker.py prepare-update     update run: write what to search for
  python3 scripts/tracker.py finish-update      update run: check the findings, then write the stages
  python3 scripts/tracker.py reply --company "..." --role "..." [--stage ...] [--closed]
                                                the user tells a reply: no mail connection is needed
  python3 scripts/tracker.py no-news            list each open application with no reply
  python3 scripts/tracker.py stages             print the stages in their order

The stages are updated in two ways, and both can be used together: the update run reads the replies in
the mail and the calendar (the skill tracker-update), or the user tells a reply (`reply`). Both write
through one evidence file.

Python: rows() gives each row as a dict with the names of COLUMNS. A script outside the tracker calls
this function, and applied_on(date) for the day of a row (scripts/limits.py).

A row that is in the tracker (same company name and role) is skipped, so each command can run again.
One case changes a row: a row with the stage NOT_SENT gets the date and the stage of an `add` of the
same role, because the application is sent now. A row that cannot be written is queued and tried again
on the next run of each command. Only set-stage, reply and the update run change other rows, and only the
columns stage and state (Open or Close: Close when a rejection came or the process ended).
Two runs at one time wait for each other on a file lock.

The storage is behind four actions: read() the rows, add(rows), change(cells) and lists(). The logic
of this file knows no other thing about the storage. CsvStorage is the default. A second storage is a
class with the same four actions; storage() gives the one that is in use. The second storage is a Google
Sheet (scripts/tracker_sheet.py; built, not tested): the user sets computer.tracker.storage to sheet.
"""
import argparse
import csv
import datetime
import fcntl
import json
import os
import re
import sys
import tempfile

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import settings  # noqa: E402
import tracker_sheet  # noqa: E402
from job_applied import NOT_SENT  # noqa: E402

COLUMNS = ("date", "company", "role", "contact", "method", "stage", "state", "notes")
DATE, COMPANY, ROLE, STAGE, STATE = (COLUMNS.index(c) for c in ("date", "company", "role", "stage", "state"))
# The stages in their order: a stage moves forward only. A storage may give its own list.
NO_REPLY = "No reply"
REJECTED = "Direct rejection"
STAGES = (NOT_SENT, NO_REPLY, REJECTED, "First interview", "Second interview", "Final interview", "Offer",
          "Job declined", "Contract signed")
FINAL_STAGES = (REJECTED, "Job declined", "Contract signed")
OPEN, CLOSE = "Open", "Close"
OVERLAP_DAYS = 3  # the update run searches again the last days of the run before it
NO_REPLY_CLOSE_DAYS = 30  # no reply after this number of days closes the row
# The work files of the tracker, in the folder that settings.path("tracker-files") names.
PENDING, EVIDENCE, CONTEXT, UPDATES, LOCK = "pending.jsonl", "evidence.json", "run-context.json", "updates.json", "lock"


class TrackerError(Exception):
    """A problem that stops a command before it writes."""


STOP = (TrackerError, tracker_sheet.SheetError)  # the text of these errors holds no value and is printed


def _write(path, rows):
    """Write the rows as one CSV file: the file is complete or it is not changed."""
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows(rows)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


class CsvStorage:
    """The four actions on a local CSV file. The user may edit the file by hand: a row is a list of text
    of any length, and a column that the user added at the right side stays."""

    def __init__(self, path):
        self.path = path

    def read(self):
        """The rows. The first row holds the column names. No file or an empty file: no row."""
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8-sig", newline="") as f:
            rows = [row for row in csv.reader(f) if any(c.strip() for c in row)]
        if rows and [c.strip() for c in rows[0][:len(COLUMNS)]] != list(COLUMNS):
            raise TrackerError("the first row of the tracker file does not hold the column names: "
                               + ", ".join(COLUMNS))
        return rows

    def add(self, rows):
        """Put the rows at the end."""
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        _write(self.path, (self.read() or [list(COLUMNS)]) + rows)

    def change(self, cells):
        """Set each cell: (row number, column number, value). Row 1 is the row of the column names."""
        rows = self.read()
        for number, column, value in cells:
            row = rows[number - 1]
            row.extend([""] * (column + 1 - len(row)))
            row[column] = value
        _write(self.path, rows)

    def lists(self):
        """The lists of permitted values: the stages in their order, and the states."""
        return {"stages": list(STAGES), "states": [OPEN, CLOSE]}


def storage():
    """The storage that the settings name. No setting: the CSV file."""
    kind = settings.get("computer.tracker.storage")
    if kind == "sheet":
        return tracker_sheet.SheetStorage(COLUMNS, {"stages": list(STAGES), "states": [OPEN, CLOSE]})
    if kind != "csv":
        raise TrackerError("the setting computer.tracker.storage is not csv and not sheet")
    return CsvStorage(settings.path("tracker"))


def rows():
    """Each application as a dict with the names of COLUMNS. It raises when the storage cannot be read."""
    return [dict(zip(COLUMNS, [c.strip() for c in row] + [""] * len(COLUMNS))) for row in storage().read()[1:]
            if any(c.strip() for c in row)]  # a Sheet can hold an empty row


def beside(name):
    """The path of a work file of the tracker."""
    folder = settings.path("tracker-files")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, name)


def normalize(val):
    return " ".join(str(val).split()).lower()


def cell(row, i):
    return row[i].strip() if len(row) > i else ""


def key(row):
    """Company name (before the first comma or bracket) + role.

    Address, phone, contact, date and stage can be edited by hand without breaking the match.
    """
    return (normalize(re.split(r"[,(]", cell(row, COMPANY))[0]), normalize(cell(row, ROLE)))


def app_key(app):
    return key(["", str(app.get("company")), str(app.get("role"))])


def write_cells(store, sheet, cells):
    """Change cells of rows that exist: a backup first, then the write, then a read that checks it.
    sheet is the read that the cells were decided on."""
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    _write(beside(f"backup-{stamp}.csv"), sheet)
    # shortcut: a sort in the moment between this read and the write can still hit the wrong row; the check
    # after the write reports it
    if store.read() != sheet:
        raise TrackerError("the tracker changed during this run. Nothing written, run again.")
    store.change(cells)
    after = store.read()
    for number, column, value in cells:
        row = after[number - 1] if number <= len(after) else []
        if cell(row, column) != value or key(row) != key(sheet[number - 1]):
            raise TrackerError(f"row {number}, column {COLUMNS[column]}, does not read back as '{value}'.")


def push(new, store):
    """Add the rows that the tracker does not hold yet. A row with the stage NOT_SENT that is added again
    with another stage is sent now: it gets the new date and stage. Returns (added rows, sent rows)."""
    sheet = store.read()
    index = {}
    for number, row in enumerate(sheet[1:], start=2):
        index.setdefault(key(row), []).append((number, row))
    added, sent, cells, changed = [], [], [], set()
    for row in new:
        found = index.setdefault(key(row), [])
        waiting = [(number, old) for number, old in found
                   if cell(old, STAGE) == NOT_SENT and number not in changed]
        if not found:
            found.append((None, row))
            added.append(row)
        elif waiting and cell(row, STAGE) != NOT_SENT:
            sent.append(row)
            for number, old in waiting:
                if number is None:  # a row of this same call: it is not written yet
                    old[DATE], old[STAGE] = row[DATE], row[STAGE]
                else:
                    changed.add(number)
                    cells += [(number, DATE, row[DATE]), (number, STAGE, row[STAGE])]
    if cells:
        write_cells(store, sheet, cells)
    if added:
        store.add(added)
    return added, sent


def load_pending():
    if not os.path.exists(beside(PENDING)):
        return []
    with open(beside(PENDING), encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def save_pending(pending):
    with open(beside(PENDING), "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in pending)


def _save(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def open_close(app, stage=None):
    """The state: Close when a rejection came or the process ended, otherwise Open.

    stage is what the stage cell holds after this run, which can be a later stage that the user typed."""
    return CLOSE if app.get("closed") or (stage or app.get("proposed_stage")) in FINAL_STAGES else OPEN


def applied_on(text):
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def set_stages(path, store):
    """Write the proposed stages and the state. The rows as they are now decide what is safe to change.

    A row is found by company + role on each run, so a sort or a new row does no harm.
    Stage: a value that differs from what this command last wrote is an edit of the user and is kept,
    except NO_REPLY.
    State: only an empty cell or OPEN is written, and each other value is kept. CLOSE is opened again only
    when a row that was closed for silence (NO_REPLY) gets a real reply in this run.
    NO_REPLY more than NO_REPLY_CLOSE_DAYS after the date of the row closes the row, unless an interview
    is booked.
    """
    with open(path, encoding="utf-8") as f:
        evidence = json.load(f)
    lists = store.lists()
    stages = [s for s in lists["stages"] if s.strip()]
    if not {OPEN, CLOSE} <= set(lists["states"]):
        raise TrackerError(f"the list of states does not hold {OPEN} and {CLOSE}. Nothing written.")
    sheet = store.read()
    found_rows = {}
    for number, row in enumerate(sheet[1:], start=2):
        found_rows.setdefault(key(row), []).append(
            (number, cell(row, STAGE), cell(row, STATE), applied_on(cell(row, DATE))))

    writes = {}
    state_writes = {}
    done = []
    for app in evidence["applications"]:
        stage = app.get("proposed_stage")
        if not stage:
            continue
        found = found_rows.get(app_key(app))
        if not found:
            print(f"Not in the tracker: {app['company']} | {app['role']}")
            continue
        if stage not in stages:
            raise TrackerError(f"'{stage}' is not in the list of stages ({app['company']}). Nothing written.")
        last = app.get("last_written_stage") or ""
        for number, current, current_state, applied in found:
            if current == stage:
                done.append(app)
            elif current != last and current != NO_REPLY:  # NO_REPLY only means nothing so far: a real reply replaces it
                print(f"Kept your edit, row {number}: '{current}' (proposed '{stage}')")
            elif current and current not in stages:
                print(f"Kept value not in the list of stages, row {number}: '{current}'")
            elif current in FINAL_STAGES or (current and stages.index(stage) < stages.index(current)):
                print(f"Kept later stage, row {number}: '{current}' (proposed '{stage}')")
            else:
                writes[number] = stage
                done.append(app)
            if writes.get(number, current) == NOT_SENT:
                continue  # nothing was sent: the row has no state
            want = open_close(app, writes.get(number, current))
            if writes.get(number, current) == NO_REPLY and applied and not app.get("future_interview") \
                    and (datetime.date.today() - applied).days > NO_REPLY_CLOSE_DAYS:
                want = CLOSE
            if current_state in ("", OPEN) and current_state != want:  # empty or OPEN: a rejection closes it
                state_writes[number] = want
            elif current_state == CLOSE and want == OPEN and current == NO_REPLY and number in writes:
                state_writes[number] = want  # closed for silence, then a real reply came
            elif current_state != want:
                print(f"Kept the state, row {number}: '{current_state}' (proposed '{want}')")

    cells = [(n, STAGE, s) for n, s in writes.items()] + [(n, STATE, s) for n, s in state_writes.items()]
    if cells:
        write_cells(store, sheet, cells)
    for app in done:
        app["last_written_stage"] = app["proposed_stage"]
    _save(path, evidence)
    print(f"Wrote {len(writes)} cell(s) in the column stage and {len(state_writes)} in the column state.")


def prepare_update(path, store):
    """Add the rows that the evidence file does not know yet, and write what the update run must search for.
    A row with the stage NOT_SENT is left out: nothing was sent, so no reply can come."""
    evidence = {"applications": []}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            evidence = json.load(f)
    known = {app_key(a) for a in evidence["applications"]}
    sheet = store.read()[1:]
    for row in sheet:
        if cell(row, COMPANY) and cell(row, STAGE) != NOT_SENT and key(row) not in known:
            known.add(key(row))
            evidence["applications"].append({
                "company": row[COMPANY], "role": cell(row, ROLE), "proposed_stage": cell(row, STAGE),
                "confidence": "", "future_interview": None, "last_written_stage": None,
                "evidence": [], "note": "", "source": "tracker"})
    today = datetime.date.today()
    if evidence.get("last_successful_run"):
        since = datetime.date.fromisoformat(evidence["last_successful_run"]) - datetime.timedelta(days=OVERLAP_DAYS)
    else:  # the first run: from the oldest application
        since = min(filter(None, (applied_on(cell(row, DATE)) for row in sheet)), default=today)
    context = {"today": today.isoformat(), "since": since.isoformat(), "applications": [
        {"app": n, "company": a["company"], "role": a["role"], "stage": a["proposed_stage"],
         "future_interview": a.get("future_interview"), "closed": open_close(a) == CLOSE,
         "new": a.get("source") == "tracker"}
        for n, a in enumerate(evidence["applications"])]}
    with open(beside(CONTEXT), "w", encoding="utf-8") as f:
        json.dump(context, f, ensure_ascii=False, indent=0)
    _save(path, evidence)
    if os.path.exists(beside(UPDATES)):
        os.remove(beside(UPDATES))
    print(f"Search since {context['since']} for {len(context['applications'])} applications.")


def valid_evidence(e):
    return isinstance(e, dict) and re.fullmatch(r"(gmail|calendar):[\w@.-]{1,200}", str(e.get("id")))


def clean_evidence(e):
    """Findings come from email: keep the known fields and cap their size."""
    return {k: str(e.get(k, ""))[:300] for k in ("id", "date", "source", "summary", "stage")}


def finish_update(path, store):
    """Check the findings of the update run, apply the safe ones, and write the stages and the states.
    The findings come from email, so they are not trusted."""
    with open(path, encoding="utf-8") as f:
        evidence = json.load(f)
    with open(beside(UPDATES), encoding="utf-8") as f:
        text = f.read()
    # The findings are the printed reply of the run, which can have text around the JSON.
    updates = json.loads(text[text.find("{"):text.rfind("}") + 1])
    stages = [s for s in store.lists()["stages"] if s.strip()]
    if not stages:
        raise TrackerError("the list of stages is empty. Nothing changed.")
    applications = evidence["applications"]
    for item in updates.get("unclear", []):
        print(f"Unclear: {item}")
    for item in updates["updates"]:
        n, stage = item.get("app"), item.get("stage")
        items = [clean_evidence(e) for e in item.get("evidence") or [] if valid_evidence(e)]
        same_app = isinstance(n, int) and not isinstance(n, bool) and 0 <= n < len(applications) \
            and app_key(item) == app_key(applications[n])
        if not same_app or stage not in stages or stage == NOT_SENT or not items:
            print(f"Unclear, rejected: {str(item)[:300]}")
            continue
        app = applications[n]
        seen = {e["id"] for e in app["evidence"]}
        app["evidence"] += [e for e in items if e["id"] not in seen]
        if item.get("confidence") == "low":
            print(f"Unclear, low confidence: {app['company']} | {app['role']} -> {stage}: {item.get('note', '')}")
            continue
        # A rejection closes the process at any stage, even when the stage itself does not move.
        over = item.get("closed")
        if (over is True or stage == REJECTED) and not app.get("closed"):
            app["closed"] = True
            print(f"Closed: {app['company']} | {app['role']}")
        if "future_interview" in item and (item["future_interview"] is None
                                           or re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(item["future_interview"]))):
            app["future_interview"] = item["future_interview"]
        current = app["proposed_stage"]
        if current in FINAL_STAGES or (current in stages and stages.index(stage) <= stages.index(current)):
            continue
        app.update(proposed_stage=stage, confidence=str(item.get("confidence", ""))[:10],
                   note=str(item.get("note", ""))[:300])
        print(f"Stage: {app['company']} | {app['role']}: '{current}' -> '{stage}'")

    for app in applications:
        if app.get("source") == "tracker":
            app["source"] = "tracker_checked"
        # No empty stage is left: an application with nothing so far is NO_REPLY, even a day old.
        if not app["proposed_stage"]:
            app["proposed_stage"] = NO_REPLY
            print(f"Stage: {app['company']} | {app['role']}: '' -> '{NO_REPLY}'")

    evidence["last_successful_run"] = datetime.date.today().isoformat()
    _save(path, evidence)
    set_stages(path, store)


def reply(path, store, company, role, stage, closed):
    """The word of the user about one reply: the stage of the row moves forward, and a rejection closes it.
    The reply joins the evidence file, so the update by mail and the word of the user work on one record.
    A rejection after an interview keeps the stage of the interview."""
    stages = [s for s in store.lists()["stages"] if s.strip()]
    if stage and (stage not in stages or stage in (NOT_SENT, NO_REPLY)):
        raise TrackerError(f"'{stage}' is not a stage of a reply. Nothing written. The stages: "
                           + ", ".join(s for s in stages if s not in (NOT_SENT, NO_REPLY)))
    if not stage and not closed:
        raise TrackerError("no news: give --stage, --closed, or both. Nothing written.")
    wanted = key(["", company, role])
    found = [row for row in store.read()[1:] if key(row) == wanted and cell(row, STAGE) != NOT_SENT]
    if not found:
        raise TrackerError(f"no row of a sent application has this company and this role (a row with the stage "
                           f"'{NOT_SENT}' does not count: nothing was sent). Nothing written.")
    current = cell(found[0], STAGE)
    evidence = {"applications": []}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            evidence = json.load(f)
    app = next((a for a in evidence["applications"] if app_key(a) == wanted), None)
    if app is None:
        app = {"company": found[0][COMPANY], "role": cell(found[0], ROLE), "proposed_stage": current,
               "source": "tracker", "confidence": "", "future_interview": None, "evidence": [], "note": ""}
        evidence["applications"].append(app)
    if closed or stage == REJECTED:
        app["closed"] = True
    known = max((s for s in (app.get("proposed_stage"), current) if s in stages), key=stages.index, default="")
    if stage and known not in FINAL_STAGES and (not known or stages.index(stage) > stages.index(known)):
        known = stage
    elif stage and stage != known:
        print(f"Kept the stage '{known}': it is a later stage or a last stage (told: '{stage}')")
    today = datetime.date.today().isoformat()
    app.update(proposed_stage=known or NO_REPLY, last_written_stage=current)  # the row as it is now is no edit to keep
    app.setdefault("evidence", []).append({"id": f"user:{today}", "date": today, "source": "user",
                                           "summary": "told by the user", "stage": stage or known})
    _save(path, evidence)
    set_stages(path, store)


def no_news(store):
    """Each open application with no reply, as (days since the date or None, row); the oldest first."""
    today = datetime.date.today()
    waiting = []
    for row in store.read()[1:]:
        if cell(row, COMPANY) and cell(row, STAGE) in ("", NO_REPLY) and cell(row, STATE) != CLOSE:
            day = applied_on(cell(row, DATE))
            waiting.append(((today - day).days if day else None, row))
    return sorted(waiting, key=lambda item: -item[0] if item[0] is not None else float("inf"))


def _run(args):
    new = []
    if args.cmd == "add":
        new = [[v.strip() for v in (args.date, args.company, args.role, args.contact, args.method, args.stage,
                                    "", args.notes)]]
    pending = load_pending() + new
    try:
        store = storage()
        stages = store.lists()["stages"] if any(row[STAGE] for row in pending) else []
        if new and new[0][STAGE] and new[0][STAGE] not in stages:
            sys.exit(f"Error: '{new[0][STAGE]}' is not in the list of stages. Nothing written.")
        for row in [row for row in pending if row[STAGE] and row[STAGE] not in stages]:
            # queued while the storage gave no list of stages
            pending.remove(row)
            print(f"Dropped from the queue, '{row[STAGE]}' is not in the list of stages: {row[COMPANY]} | {row[ROLE]}")
        added, sent = push(pending, store) if pending else ([], [])
    except Exception as e:
        if pending:
            save_pending(pending)
            print(f"Saved {len(pending)} row(s) to the queue, will retry on next run.")
        # the text of another error can hold a path: only its kind is printed
        sys.exit(f"Error: {e if isinstance(e, STOP) else type(e).__name__}")
    if os.path.exists(beside(PENDING)):
        os.remove(beside(PENDING))

    for row in added:
        print(f"Added: {row[DATE]} | {row[COMPANY]} | {row[ROLE]}")
    for row in sent:
        print(f"Sent now: {row[DATE]} | {row[COMPANY]} | {row[ROLE]}")
    if len(pending) > len(added) + len(sent):
        print(f"Skipped {len(pending) - len(added) - len(sent)} row(s) already in the tracker.")

    try:
        if args.cmd == "set-stage":
            set_stages(args.file or beside(EVIDENCE), store)
        if args.cmd == "prepare-update":
            prepare_update(beside(EVIDENCE), store)
        if args.cmd == "finish-update":
            finish_update(beside(EVIDENCE), store)
        if args.cmd == "reply":
            reply(beside(EVIDENCE), store, args.company, args.role, args.stage.strip(), args.closed)
        if args.cmd == "no-news":
            waiting = no_news(store)
            for days, row in waiting:
                print(" | ".join([cell(row, DATE), cell(row, COMPANY), cell(row, ROLE),
                                  "no date" if days is None else f"{days} days"]))
            print(f"{len(waiting)} open application(s) with no reply.")
        if args.cmd == "stages":
            print("\n".join(s for s in store.lists()["stages"] if s.strip()))
        if args.cmd == "list":
            for i, row in enumerate(store.read(), start=1):
                print(f"{i}: " + " | ".join(row))
    except STOP as e:
        sys.exit(f"Error: {e}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Log job applications to the tracker.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add", help="log one application")
    add.add_argument("--date", default=datetime.date.today().isoformat())
    add.add_argument("--company", required=True, help='"Name, Address (Phone)"')
    add.add_argument("--role", required=True)
    add.add_argument("--contact", default="")
    add.add_argument("--method", default="", help="Email, Online, ...")
    add.add_argument("--stage", default="", help=f"'{NOT_SENT}': the documents are made, nothing was sent")
    add.add_argument("--notes", default="")
    sub.add_parser("list", help="print all rows")
    sub.add_parser("sync", help="retry the queued rows only")
    stage = sub.add_parser("set-stage", help="write the proposed stages and the states")
    stage.add_argument("--file", help="the evidence file; the default is the one of the update run")
    sub.add_parser("prepare-update", help="update run: write what to search for")
    sub.add_parser("finish-update", help="update run: apply the findings and write the stages and the states")
    told = sub.add_parser("reply", help="the user tells a reply: the stage of the row changes")
    told.add_argument("--company", required=True)
    told.add_argument("--role", required=True)
    told.add_argument("--stage", default="", help="the stage that the application reached")
    told.add_argument("--closed", action="store_true", help="a rejection came, or the process ended")
    sub.add_parser("no-news", help="list each open application with no reply")
    sub.add_parser("stages", help="print the stages in their order")
    args = parser.parse_args(argv)

    # One run at a time: two runs would write over the queue of each other and could add one row two times
    with open(beside(LOCK), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _run(args)


if __name__ == "__main__":
    main()
