#!/usr/bin/env python3
"""Tests of the tracker (scripts/tracker.py) on the CSV storage, in a personal folder that each test makes new.

Each employer is one of the invented values and each role is invented.

Run: python3 scripts/test_tracker.py
"""
import contextlib
import csv
import fcntl
import io
import json
import os
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_applied  # noqa: E402
import settings  # noqa: E402
import tracker  # noqa: E402
from test_job_flags import PERSON  # noqa: E402
from tracker import EVIDENCE  # noqa: E402

NOT_SENT, NO_REPLY, REJECTED, FIRST, SECOND, FINAL = tracker.STAGES[:6]
LAGER, SPEDITION, LOGISTIK, KRAN, HAFEN = ("Musterlager GmbH", "Probe Spedition KG", "Beispiel Logistik AG",
                                           "Kranwerk", "Nordhafen Umschlag Betrieb")
STAGE, STATE = tracker.STAGE, tracker.STATE


def line(company, role, stage="", state="", date=""):
    return [date, company, role, "", "", stage, state, ""]


class Case(unittest.TestCase):
    def setUp(self):
        self.my = tempfile.mkdtemp()
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: self.my})
        patch.start()
        self.addCleanup(patch.stop)
        self.file = settings.path("tracker")

    def run_tracker(self, *argv):
        """The exit code of one command. Its printed text is in self.out."""
        self.out = io.StringIO()
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.out):
            try:
                tracker.main(list(argv))
                return 0
            except SystemExit as e:
                if e.code:
                    print(e.code)
                return 1 if e.code else 0

    def put(self, *rows):
        """Write the file as a user does it by hand."""
        with open(self.file, "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows([list(tracker.COLUMNS), *rows])

    def sheet(self):
        """The rows of the file with no row of column names, each with 8 cells or more."""
        return [row + [""] * (len(tracker.COLUMNS) - len(row)) for row in tracker.storage().read()[1:]]

    def cells(self, column):
        return [row[column] for row in self.sheet()]

    def apps(self, *items, name="ev.json"):
        """Write an evidence file. An item: (company, role, proposed stage, last written stage) or a dict."""
        self.evidence = os.path.join(self.my, name)
        with open(self.evidence, "w", encoding="utf-8") as f:
            json.dump({"applications": [i if isinstance(i, dict) else dict(zip(
                ("company", "role", "proposed_stage", "last_written_stage"), i)) for i in items]}, f)

    def set_stage(self):
        return self.run_tracker("set-stage", "--file", self.evidence)

    def saved(self):
        with open(self.evidence, encoding="utf-8") as f:
            return json.load(f)["applications"]

    def backups(self):
        folder = settings.path("tracker-files")
        return sorted(f for f in os.listdir(folder) if f.startswith("backup-")) if os.path.isdir(folder) else []


class Down:
    """A storage that cannot be reached."""

    def read(self):
        raise OSError("down")

    add = change = lists = read


class Add(Case):
    def test_the_first_add_makes_the_file_with_the_column_names(self):
        self.assertEqual(self.run_tracker("add", "--company", LAGER + ", Musterstadt", "--role", "Lagerleiter",
                                          "--date", "2026-10-01", "--method", "Email"), 0)
        with open(self.file, encoding="utf-8", newline="") as f:
            self.assertEqual(list(csv.reader(f)), [list(tracker.COLUMNS),
                             ["2026-10-01", LAGER + ", Musterstadt", "Lagerleiter", "", "Email", "", "", ""]])
        self.assertEqual(tracker.rows(), [{"date": "2026-10-01", "company": LAGER + ", Musterstadt",
                                           "role": "Lagerleiter", "contact": "", "method": "Email", "stage": "",
                                           "state": "", "notes": ""}])

    def test_no_file_and_an_empty_file_give_no_row(self):
        self.assertEqual(tracker.rows(), [])
        open(self.file, "w").close()
        self.assertEqual(tracker.rows(), [])
        self.assertEqual(self.run_tracker("list"), 0)

    def test_the_same_add_again_does_nothing(self):
        self.put(line(LAGER + ", Musterstadt", "Lagerleiter", state="by hand"))
        self.assertEqual(self.run_tracker("add", "--company", LAGER + ", Musterstadt", "--role", "Lagerleiter"), 0)
        # another address and another case still match the row, and the row is not touched
        self.assertEqual(self.run_tracker("add", "--company", LAGER.lower() + " (Tor 3)", "--role", "lagerleiter "), 0)
        self.assertEqual(self.sheet(), [line(LAGER + ", Musterstadt", "Lagerleiter", state="by hand")])
        self.assertIn("Skipped 1", self.out.getvalue())

    def test_a_row_that_cannot_be_written_is_queued_and_the_next_run_writes_it(self):
        with mock.patch.object(tracker, "storage", Down):
            self.assertEqual(self.run_tracker("add", "--company", SPEDITION, "--role", "Disponent"), 1)
            self.assertEqual(self.run_tracker("add", "--company", SPEDITION, "--role", "Disponent"), 1)
        self.assertEqual(len(tracker.load_pending()), 2)
        self.assertFalse(os.path.exists(self.file))
        self.assertNotIn("down", self.out.getvalue())  # the text of the error can hold a path
        self.assertEqual(self.run_tracker("sync"), 0)  # the same row two times in the queue is added once
        self.assertEqual(self.cells(tracker.COMPANY), [SPEDITION])
        self.assertFalse(os.path.exists(tracker.beside(tracker.PENDING)))

    def test_a_second_run_waits_while_another_run_holds_the_lock(self):
        with open(tracker.beside(tracker.LOCK), "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            t = threading.Thread(target=tracker.main, args=(["add", "--company", KRAN, "--role", "Disponent"],))
            with contextlib.redirect_stdout(io.StringIO()):
                t.start()
                t.join(0.3)
                self.assertTrue(t.is_alive())
                self.assertEqual(tracker.rows(), [])
                fcntl.flock(held, fcntl.LOCK_UN)
                t.join(5)
        self.assertFalse(t.is_alive())
        self.assertEqual(self.cells(tracker.COMPANY), [KRAN])

    def test_a_stage_that_is_not_in_the_list_stops_the_add(self):
        self.assertEqual(self.run_tracker("add", "--company", KRAN, "--role", "Disponent", "--stage", "Made up"), 1)
        self.assertEqual(tracker.rows(), [])
        self.assertEqual(tracker.load_pending(), [])

    def test_a_file_with_other_columns_is_not_changed(self):
        with open(self.file, "w", encoding="utf-8") as f:
            f.write("when;where\n2026-10-01;" + KRAN + "\n")
        self.assertEqual(self.run_tracker("add", "--company", KRAN, "--role", "Disponent"), 1)
        with open(self.file, encoding="utf-8") as f:
            self.assertEqual(f.read(), "when;where\n2026-10-01;" + KRAN + "\n")
        self.assertIn("column names", self.out.getvalue())
        with self.assertRaises(tracker.TrackerError):  # a search must stop, not run with no applied role
            tracker.rows()


class NotSent(Case):
    def applied(self):
        board = types.SimpleNamespace(parse_title=lambda title: None)
        with mock.patch.dict(os.environ, {settings.VARIABLE: self.my}):
            rows = tracker.rows()
        with mock.patch.dict(os.environ, {settings.VARIABLE: PERSON}), mock.patch.dict(sys.modules, {"board": board}):
            return job_applied.keys(rows, [])

    def test_a_row_with_the_stage_prepared_not_sent_is_not_a_duplicate(self):
        self.assertEqual(NOT_SENT, job_applied.NOT_SENT)
        self.assertEqual(self.run_tracker("add", "--company", LOGISTIK, "--role", "Lagerleiter", "--stage", NOT_SENT), 0)
        self.assertEqual(self.cells(STAGE), [NOT_SENT])
        self.assertEqual(self.applied(), set())
        self.assertEqual(self.run_tracker("add", "--company", LAGER, "--role", "Disponent"), 0)
        self.assertEqual(len(self.applied()), 1)

    def test_an_add_of_the_same_role_sends_the_prepared_row(self):
        self.put(line(LOGISTIK, "Lagerleiter", NOT_SENT, date="2026-10-01") + ["by hand"])
        self.assertEqual(self.run_tracker("add", "--company", LOGISTIK, "--role", "Lagerleiter", "--stage", NOT_SENT), 0)
        self.assertEqual(self.cells(STAGE), [NOT_SENT])  # prepared two times: nothing changes
        self.assertEqual(self.run_tracker("add", "--company", LOGISTIK, "--role", "Lagerleiter",
                                          "--date", "2026-10-09"), 0)
        self.assertEqual(self.sheet(), [line(LOGISTIK, "Lagerleiter", date="2026-10-09") + ["by hand"]])
        self.assertEqual(len(self.backups()), 1)
        self.assertEqual(len(self.applied()), 1)
        self.assertEqual(self.run_tracker("add", "--company", LOGISTIK, "--role", "Lagerleiter",
                                          "--date", "2026-10-20"), 0)
        self.assertEqual(self.cells(tracker.DATE), ["2026-10-09"])  # sent already: the row is skipped

    def test_prepared_and_sent_in_one_queue_give_one_sent_row(self):
        with mock.patch.object(tracker, "storage", Down):
            self.run_tracker("add", "--company", LOGISTIK, "--role", "Lagerleiter", "--stage", NOT_SENT)
            self.run_tracker("add", "--company", LOGISTIK, "--role", "Lagerleiter", "--date", "2026-10-09")
        self.assertEqual(self.run_tracker("sync"), 0)
        self.assertEqual(self.sheet(), [line(LOGISTIK, "Lagerleiter", date="2026-10-09")])

    def test_the_update_run_leaves_a_prepared_row_alone(self):
        self.put(line(LOGISTIK, "Lagerleiter", NOT_SENT, date="01.01.2020"), line(LAGER, "Disponent"))
        self.assertEqual(self.run_tracker("prepare-update"), 0)
        with open(tracker.beside(tracker.CONTEXT), encoding="utf-8") as f:
            self.assertEqual([a["company"] for a in json.load(f)["applications"]], [LAGER])
        self.apps((LOGISTIK, "Lagerleiter", FIRST, None))
        self.assertEqual(self.set_stage(), 0)
        self.assertEqual(self.sheet()[0][STAGE:STATE + 1], [NOT_SENT, ""])


class Stages(Case):
    def setUp(self):
        super().setUp()
        self.put(line(LAGER + ", Musterstadt", "Lagerleiter"),
                 line(SPEDITION, "Disponent", FINAL),
                 line(LOGISTIK, "Schichtleiter", FIRST),
                 line(KRAN, "Schichtleiter", REJECTED),
                 line(HAFEN, "Schichtleiter"),
                 line(HAFEN, "Schichtleiter"))

    def test_only_stage_and_state_are_written_and_a_row_is_found_by_company_and_role(self):
        self.apps((LAGER + ", Nordstadt", "Lagerleiter", FIRST, None),  # empty cell, other address: written
                  (SPEDITION, "Disponent", FIRST, None),                # an edit by hand: kept
                  (LOGISTIK, "Schichtleiter", NO_REPLY, FIRST),         # backwards: kept
                  (KRAN, "Schichtleiter", FIRST, REJECTED),             # final stage: kept
                  (HAFEN, "Schichtleiter", NO_REPLY, None),             # two rows of one role: both written
                  (HAFEN, "Kranfahrer", NO_REPLY, None))                # not in the tracker: nothing
        before = [row[:STAGE] + row[STATE + 1:] for row in self.sheet()]
        self.assertEqual(self.set_stage(), 0)
        self.assertEqual([row[:STAGE] + row[STATE + 1:] for row in self.sheet()], before)
        self.assertEqual(self.cells(STAGE), [FIRST, FINAL, FIRST, REJECTED, NO_REPLY, NO_REPLY])
        # the state follows the stage that the row holds now
        self.assertEqual(self.cells(STATE), ["Open", "Open", "Open", "Close", "Open", "Open"])
        self.assertIn("Kept your edit, row 3", self.out.getvalue())
        saved = self.saved()
        self.assertEqual([a["last_written_stage"] for a in saved], [FIRST, None, FIRST, REJECTED, NO_REPLY, None])
        self.assertEqual(len(self.backups()), 1)
        with open(os.path.join(settings.path("tracker-files"), self.backups()[0]), encoding="utf-8", newline="") as f:
            self.assertEqual(tracker.cell(list(csv.reader(f))[1], STAGE), "")  # the rows before the write

        # a second run changes nothing, also after the user sorted the rows another way
        rows = list(reversed(self.sheet()))
        self.put(*rows)
        self.assertEqual(self.set_stage(), 0)
        self.assertEqual(self.sheet(), rows)
        self.assertEqual(len(self.backups()), 1)

    def test_a_stage_that_is_not_in_the_list_stops_the_run_before_a_write(self):
        self.apps((HAFEN, "Schichtleiter", NO_REPLY, None), (LAGER, "Lagerleiter", "Made up", None))
        before = self.sheet()
        self.assertEqual(self.set_stage(), 1)
        self.assertEqual(self.sheet(), before)

    def test_no_reply_typed_by_hand_gives_way_to_a_real_stage(self):
        self.put(line(LAGER, "Lagerleiter", NO_REPLY))
        self.apps((LAGER, "Lagerleiter", FIRST, None))
        self.assertEqual(self.set_stage(), 0)
        self.assertEqual(self.cells(STAGE), [FIRST])

    def test_an_edit_made_by_hand_is_kept(self):
        # the user typed a later stage, a state, a note and a column of their own
        self.put(line(LAGER, "Lagerleiter", SECOND, "wait") + ["my column"],
                 [*line(SPEDITION, "Disponent")[:-1], "call back, on Monday", "x"])
        self.apps((LAGER, "Lagerleiter", FIRST, None), (SPEDITION, "Disponent", FIRST, None))
        self.assertEqual(self.set_stage(), 0)
        self.assertEqual(self.sheet(), [line(LAGER, "Lagerleiter", SECOND, "wait") + ["my column"],
                                        [*line(SPEDITION, "Disponent", FIRST, "Open")[:-1], "call back, on Monday", "x"]])

    def test_a_rejection_closes_an_open_row_and_a_closed_row_is_not_opened_again(self):
        self.put(line(LAGER, "Lagerleiter", FIRST, "Open"), line(SPEDITION, "Disponent", FIRST, "Close"),
                 line(KRAN, "Disponent", FIRST, "maybe"))
        same = {"proposed_stage": FIRST, "last_written_stage": FIRST}
        self.apps({"company": LAGER, "role": "Lagerleiter", "closed": True, **same},
                  {"company": SPEDITION, "role": "Disponent", **same}, {"company": KRAN, "role": "Disponent", **same})
        self.assertEqual(self.set_stage(), 0)
        self.assertEqual(self.cells(STATE), ["Close", "Close", "maybe"])

    def test_no_reply_for_more_than_the_days_closes_and_a_real_reply_after_that_opens_again(self):
        self.put(line(LAGER, "Lagerleiter", NO_REPLY, "Open", "01.01.2020"),
                 line(SPEDITION, "Disponent", NO_REPLY, "Close", "01.01.2020"),
                 line(KRAN, "Disponent", NO_REPLY, "", "2999-01-01"),
                 line(HAFEN, "Disponent", NO_REPLY, "", "01.01.2020"))
        self.apps((LAGER, "Lagerleiter", NO_REPLY, NO_REPLY), (SPEDITION, "Disponent", FIRST, NO_REPLY),
                  (KRAN, "Disponent", NO_REPLY, NO_REPLY),
                  {"company": HAFEN, "role": "Disponent", "proposed_stage": NO_REPLY, "last_written_stage": NO_REPLY,
                   "future_interview": "2999-01-01"})
        self.assertEqual(self.set_stage(), 0)
        self.assertEqual([row[STAGE:STATE + 1] for row in self.sheet()],
                         [[NO_REPLY, "Close"], [FIRST, "Open"], [NO_REPLY, "Open"], [NO_REPLY, "Open"]])

    def test_a_cell_with_a_stage_of_another_name_is_kept(self):
        self.put(line(LAGER, "Lagerleiter", "Old name"))
        self.apps((LAGER, "Lagerleiter", NO_REPLY, "Old name"))
        self.assertEqual(self.set_stage(), 0)
        self.assertEqual(self.cells(STAGE), ["Old name"])

    def test_a_tracker_that_changed_during_the_run_stops_before_a_write(self):
        self.apps((LAGER, "Lagerleiter", NO_REPLY, None))
        store = tracker.storage()
        read, reads = store.read, []

        def changing():
            rows = read()
            reads.append(1)
            if len(reads) == 1:  # the user adds a row after the first read
                store.add([line(KRAN, "Kranfahrer")])
            return rows

        store.read = changing
        with mock.patch.object(tracker, "storage", lambda: store):
            self.assertEqual(self.set_stage(), 1)
        self.assertEqual(self.cells(STAGE), ["", FINAL, FIRST, REJECTED, "", "", ""])
        self.assertIn("changed during this run", self.out.getvalue())
        self.assertIsNone(self.saved()[0]["last_written_stage"])


OLD, BOOKED, UP, DONE, DOUBT, RECENT = "Lagerleiter", "Disponent", "Schichtleiter", "Teamleiter", "Kranfahrer", "Packer"


class Update(Case):
    def setUp(self):
        super().setUp()
        self.put(line(LAGER, OLD, date="01.01.2020"), line(LAGER, BOOKED, date="01.01.2020"),
                 line(LAGER, UP, FIRST, date="01.01.2020"), line(LAGER, DONE, FINAL, date="01.01.2020"),
                 line(LAGER, DOUBT, date="01.01.2020"), line(LAGER, RECENT, date="31.12.2999"))
        self.evidence = tracker.beside(EVIDENCE)
        with open(self.evidence, "w", encoding="utf-8") as f:
            json.dump({"last_successful_run": "2026-10-30", "applications": [
                {"company": LAGER, "role": BOOKED, "proposed_stage": "", "future_interview": "2999-01-01",
                 "last_written_stage": None, "evidence": []},
                {"company": LAGER, "role": UP, "proposed_stage": FIRST, "last_written_stage": FIRST,
                 "evidence": [{"id": "gmail:1"}]},
                {"company": LAGER, "role": DONE, "proposed_stage": FINAL, "last_written_stage": FINAL,
                 "evidence": []}]}, f)

    def context(self):
        with open(tracker.beside(tracker.CONTEXT), encoding="utf-8") as f:
            return json.load(f)

    def findings(self, text):
        with open(tracker.beside(tracker.UPDATES), "w", encoding="utf-8") as f:
            f.write(text)

    def test_a_new_row_joins_the_evidence_file_and_a_stage_only_moves_forward_and_no_stage_stays_empty(self):
        self.assertEqual(self.run_tracker("prepare-update"), 0)
        context = self.context()
        self.assertEqual(context["since"], "2026-10-27")
        names = {a["role"]: a["app"] for a in context["applications"]}
        self.assertEqual(set(names), {OLD, BOOKED, UP, DONE, DOUBT, RECENT})

        def finding(role, **extra):
            return {"app": names[role], "company": LAGER, "role": role, **extra}

        item = {"id": "gmail:2", "date": "2026-10-30", "source": "gmail", "summary": "s", "stage": SECOND}
        self.findings("Here are the findings:\n```json\n" + json.dumps({"updates": [
            finding(UP, stage=SECOND, confidence="high", evidence=[item, {"id": "gmail:1"}]),
            finding(DONE, stage=FINAL, closed=True, confidence="high", evidence=[item]),
            finding(RECENT, stage=NO_REPLY, closed=True, confidence="low", evidence=[item]),
            finding(DOUBT, stage=SECOND, confidence="low", future_interview="2999-01-01", evidence=[item]),
            finding(RECENT, stage=SECOND, confidence="high", evidence=[]),
            finding(RECENT, stage=SECOND, confidence="high", evidence=["not a dict", {"id": "../../etc"}]),
            {"app": 999, "company": LAGER, "role": UP, "stage": "Offer", "confidence": "high", "evidence": [item]},
            {"app": names[RECENT], "company": LAGER, "role": UP, "stage": "Offer", "confidence": "high",
             "evidence": [item]},
            finding(RECENT, stage="Made up", confidence="high", evidence=[item]),
            finding(RECENT, stage=NOT_SENT, confidence="high", evidence=[item]),
            finding(BOOKED, stage=SECOND, confidence="high", future_interview=None,
                    evidence=[{"id": "calendar:ev1", "summary": "x" * 999}])],
            "unclear": ["something"]}) + "\n```\nDone.")
        self.assertEqual(self.run_tracker("finish-update"), 0)
        rows = {row[tracker.ROLE]: row for row in self.sheet()}
        self.assertEqual({role: row[STAGE] for role, row in rows.items()},
                         {OLD: NO_REPLY, BOOKED: SECOND, UP: SECOND, DONE: FINAL, DOUBT: NO_REPLY, RECENT: NO_REPLY})
        # a rejection after an interview keeps the stage and closes the row; one of low confidence changes nothing
        self.assertEqual({role: row[STATE] for role, row in rows.items()},
                         {OLD: "Close", BOOKED: "Open", UP: "Open", DONE: "Close", DOUBT: "Close", RECENT: "Open"})
        with open(self.evidence, encoding="utf-8") as f:
            saved = json.load(f)
        self.assertTrue(saved["last_successful_run"])
        by_role = {a["role"]: a for a in saved["applications"]}
        self.assertEqual([e["id"] for e in by_role[UP]["evidence"]], ["gmail:1", "gmail:2"])
        self.assertIsNone(by_role[BOOKED]["future_interview"])
        self.assertEqual(len(by_role[BOOKED]["evidence"][0]["summary"]), 300)
        self.assertTrue(all(a.get("source") != "tracker" for a in saved["applications"]))

        self.assertEqual(self.run_tracker("prepare-update"), 0)
        context = self.context()
        self.assertFalse(any(a["new"] for a in context["applications"]))
        day = tracker.datetime.date.fromisoformat(saved["last_successful_run"]) - tracker.datetime.timedelta(days=3)
        self.assertEqual(context["since"], day.isoformat())
        self.assertFalse(os.path.exists(tracker.beside(tracker.UPDATES)))

    def test_the_first_run_searches_from_the_oldest_application(self):
        os.remove(self.evidence)
        self.assertEqual(self.run_tracker("prepare-update"), 0)
        self.assertEqual(self.context()["since"], "2020-01-01")
        self.assertEqual(len(self.context()["applications"]), 6)

    def test_a_reply_with_no_json_fails_the_run(self):
        self.findings("The mail cannot be read")
        with self.assertRaises(ValueError):
            tracker.finish_update(self.evidence, tracker.storage())

    def test_with_no_findings_the_run_fails_and_the_date_of_the_last_run_stays(self):
        with self.assertRaises(FileNotFoundError):
            tracker.finish_update(self.evidence, tracker.storage())
        with open(self.evidence, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["last_successful_run"], "2026-10-30")
        self.assertEqual(self.cells(STAGE), ["", "", FIRST, FINAL, "", ""])


class MailFiles(Case):
    """The update by mail, on invented mail files: the reader of the mail writes one finding for each
    reply, with the id of the mail as its evidence."""

    MAILS = {"m1": ("Bewerbung " + OLD, "Leider haben wir uns für eine andere Person entschieden."),
             "m2": ("Einladung " + UP, "Wir laden Sie zum ersten Gespräch am Dienstag ein.")}

    def test_a_rejection_and_an_interview_of_invented_mail_files_change_the_stage(self):
        folder = os.path.join(self.my, "mail")
        os.makedirs(folder)
        for name, (subject, text) in self.MAILS.items():
            with open(os.path.join(folder, name + ".json"), "w", encoding="utf-8") as f:
                json.dump({"id": name, "from": "personal@musterlager.example", "subject": subject, "text": text}, f)
        self.put(line(LAGER, OLD, date="01.01.2020"), line(LAGER, UP, date="2999-01-01"),
                 line(LAGER, DONE, date="2999-01-01"))
        self.assertEqual(self.run_tracker("prepare-update"), 0)
        with open(tracker.beside(tracker.CONTEXT), encoding="utf-8") as f:
            names = {a["role"]: a["app"] for a in json.load(f)["applications"]}
        stage_of = {"m1": (OLD, REJECTED), "m2": (UP, FIRST)}  # what a reader of the two mails finds
        updates = []
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                mail = json.load(f)
            role, stage = stage_of[mail["id"]]
            updates.append({"app": names[role], "company": LAGER, "role": role, "stage": stage, "confidence": "high",
                            "evidence": [{"id": "gmail:" + mail["id"], "source": "gmail", "summary": mail["subject"]}]})
        with open(tracker.beside(tracker.UPDATES), "w", encoding="utf-8") as f:
            json.dump({"updates": updates, "unclear": []}, f)
        self.assertEqual(self.run_tracker("finish-update"), 0)
        self.assertEqual([row[STAGE:STATE + 1] for row in self.sheet()],
                         [[REJECTED, "Close"], [FIRST, "Open"], [NO_REPLY, "Open"]])


class Reply(Case):
    """The word of the user: no mail connection, no evidence file before the first reply."""

    def setUp(self):
        super().setUp()
        self.put(line(LAGER + ", Musterstadt", OLD, date="2999-01-01"), line(SPEDITION, BOOKED, SECOND, "Open"),
                 line(KRAN, UP, NOT_SENT), line(HAFEN, DONE, NO_REPLY, "Close", "01.01.2020"))

    def reply(self, company, role, *more):
        return self.run_tracker("reply", "--company", company, "--role", role, *more)

    def test_the_user_tells_a_reply_and_the_stage_of_the_row_changes(self):
        before = [row[:STAGE] + row[STATE + 1:] for row in self.sheet()]
        self.assertEqual(self.reply(LAGER, OLD, "--stage", FIRST), 0)
        self.assertEqual(self.sheet()[0][STAGE:STATE + 1], [FIRST, "Open"])
        self.assertEqual(self.reply(LAGER, OLD, "--stage", SECOND), 0)  # a second reply: the stage moves on
        self.assertEqual(self.sheet()[0][STAGE:STATE + 1], [SECOND, "Open"])
        self.assertEqual([row[:STAGE] + row[STATE + 1:] for row in self.sheet()], before)
        self.assertEqual(self.sheet()[1:], [line(SPEDITION, BOOKED, SECOND, "Open"), line(KRAN, UP, NOT_SENT),
                                            line(HAFEN, DONE, NO_REPLY, "Close", "01.01.2020")])
        self.assertTrue(self.backups())

    def test_a_rejection_before_an_interview_is_the_rejection_stage_and_after_one_it_keeps_the_stage(self):
        self.assertEqual(self.reply(LAGER, OLD, "--stage", REJECTED), 0)
        self.assertEqual(self.sheet()[0][STAGE:STATE + 1], [REJECTED, "Close"])
        self.assertEqual(self.reply(SPEDITION, BOOKED, "--stage", REJECTED), 0)
        self.assertEqual(self.sheet()[1][STAGE:STATE + 1], [SECOND, "Close"])

    def test_closed_with_no_stage_closes_the_row(self):
        self.assertEqual(self.reply(SPEDITION, BOOKED, "--closed"), 0)
        self.assertEqual(self.sheet()[1][STAGE:STATE + 1], [SECOND, "Close"])

    def test_a_stage_typed_by_hand_gives_way_to_a_later_stage_and_an_earlier_stage_is_not_written(self):
        self.assertEqual(self.reply(SPEDITION, BOOKED, "--stage", FIRST), 0)
        self.assertEqual(self.sheet()[1][STAGE], SECOND)
        self.assertIn("later stage", self.out.getvalue())
        self.assertEqual(self.reply(SPEDITION, BOOKED, "--stage", FINAL), 0)
        self.assertEqual(self.sheet()[1][STAGE], FINAL)

    def test_a_reply_opens_a_row_that_was_closed_for_silence(self):
        self.assertEqual(self.reply(HAFEN, DONE, "--stage", FIRST), 0)
        self.assertEqual(self.sheet()[3][STAGE:STATE + 1], [FIRST, "Open"])

    def test_no_row_a_row_that_was_not_sent_a_wrong_stage_and_no_news_change_nothing(self):
        before = self.sheet()
        self.assertEqual(self.reply(HAFEN, "Packer", "--stage", FIRST), 1)
        self.assertEqual(self.reply(KRAN, UP, "--stage", FIRST), 1)
        self.assertIn("nothing was sent", self.out.getvalue())
        self.assertEqual(self.reply(LAGER, OLD, "--stage", "Made up"), 1)
        self.assertIn(FIRST, self.out.getvalue())  # the message names the stages
        self.assertEqual(self.reply(LAGER, OLD, "--stage", NOT_SENT), 1)
        self.assertEqual(self.reply(LAGER, OLD, "--stage", NO_REPLY), 1)
        self.assertEqual(self.reply(LAGER, OLD), 1)
        self.assertEqual(self.sheet(), before)

    def test_the_word_of_the_user_and_the_update_by_mail_work_on_one_evidence_file(self):
        self.assertEqual(self.reply(LAGER, OLD, "--stage", FIRST), 0)
        self.assertEqual(self.run_tracker("prepare-update"), 0)
        with open(tracker.beside(tracker.CONTEXT), encoding="utf-8") as f:
            context = {a["role"]: a for a in json.load(f)["applications"]}
        self.assertEqual(context[OLD]["stage"], FIRST)  # the run by mail starts from what the user told
        with open(tracker.beside(tracker.UPDATES), "w", encoding="utf-8") as f:
            json.dump({"updates": [{"app": context[OLD]["app"], "company": LAGER + ", Musterstadt", "role": OLD,
                                    "stage": SECOND, "confidence": "high", "evidence": [{"id": "gmail:9"}]}]}, f)
        self.assertEqual(self.run_tracker("finish-update"), 0)
        self.assertEqual(self.sheet()[0][STAGE], SECOND)
        self.assertEqual(self.reply(LAGER, OLD, "--stage", FINAL), 0)
        self.assertEqual(self.sheet()[0][STAGE], FINAL)


class NoNews(Case):
    def test_the_list_holds_each_open_row_with_no_reply_and_the_oldest_is_first(self):
        self.put(line(LAGER, OLD, NO_REPLY, "Open", "2999-01-01"), line(SPEDITION, BOOKED, date="01.01.2020"),
                 line(KRAN, UP, NOT_SENT), line(HAFEN, DONE, NO_REPLY, "Close", "01.01.2020"),
                 line(LOGISTIK, DOUBT, FIRST, "Open", "01.01.2020"), line(KRAN, RECENT, NO_REPLY, "", "no date"))
        before = self.sheet()
        self.assertEqual(self.run_tracker("no-news"), 0)
        lines = self.out.getvalue().splitlines()
        self.assertEqual([text.split(" | ")[1] for text in lines[:-1]], [SPEDITION, LAGER, KRAN])
        self.assertIn("days", lines[0])
        self.assertTrue(lines[-1].startswith("3 "))
        self.assertEqual(self.sheet(), before)

    def test_the_stages_are_printed_in_their_order(self):
        self.assertEqual(self.run_tracker("stages"), 0)
        self.assertEqual(self.out.getvalue().splitlines(), list(tracker.STAGES))


class Memory:
    """A second storage: the four actions on a list, with a stage list of its own."""

    def __init__(self):
        self.rows = [list(tracker.COLUMNS)]

    def read(self):
        return [list(row) for row in self.rows]

    def add(self, rows):
        self.rows += [list(row) for row in rows]

    def change(self, cells):
        for number, column, value in cells:
            self.rows[number - 1][column] = value

    def lists(self):
        return {"stages": [NOT_SENT, NO_REPLY, "Phone call"], "states": ["Open", "Close"]}


class SecondStorage(Case):
    def test_the_logic_runs_on_another_storage_with_the_same_four_actions(self):
        memory = Memory()
        with mock.patch.object(tracker, "storage", lambda: memory):
            self.assertEqual(self.run_tracker("add", "--company", LAGER, "--role", "Lagerleiter"), 0)
            self.assertEqual(self.run_tracker("add", "--company", LAGER, "--role", "Lagerleiter"), 0)
            self.apps((LAGER, "Lagerleiter", "Phone call", None))
            self.assertEqual(self.set_stage(), 0)
            self.assertEqual([(r["company"], r["stage"], r["state"]) for r in tracker.rows()],
                             [(LAGER, "Phone call", "Open")])
            self.apps((LAGER, "Lagerleiter", FIRST, "Phone call"))  # not a stage of this storage
            self.assertEqual(self.set_stage(), 1)
        self.assertFalse(os.path.exists(self.file))

    def test_a_storage_with_no_open_and_close_stops_the_run(self):
        memory = Memory()
        memory.lists = lambda: {"stages": [NO_REPLY], "states": ["Open"]}
        memory.add([line(LAGER, "Lagerleiter")])
        self.apps((LAGER, "Lagerleiter", NO_REPLY, None))
        with mock.patch.object(tracker, "storage", lambda: memory):
            self.assertEqual(self.set_stage(), 1)
        self.assertEqual(memory.rows[1][STAGE], "")


if __name__ == "__main__":
    unittest.main()
