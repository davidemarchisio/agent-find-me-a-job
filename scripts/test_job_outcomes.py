#!/usr/bin/env python3
"""Tests of the outcomes by source and fit band (scripts/job_outcomes.py).

The settings are those of a copy of the example person. Each employer and title is invented.

Run: python3 scripts/test_job_outcomes.py
"""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_outcomes  # noqa: E402
import job_state  # noqa: E402
import settings  # noqa: E402
import tracker  # noqa: E402
from job_applied import NOT_SENT  # noqa: E402
from test_job_flags import PERSON  # noqa: E402

JOBS = (  # company, title, source, fit, card
    ("Kranwerk GmbH", "Lagerleiter (m/w/d)", "ats:Kranwerk", 85, "1"),  # applied, a reply
    ("Hafenamt Musterstadt", "Teamleiter Lager", "feed:Amt", 62, "2"),  # applied, no reply yet
    ("Nordhafen Umschlag Betrieb", "Schichtleiter Lager", "feed:Amt", 68, "3"),  # prepared, not sent
    ("Musterlager GmbH", "Leiter Logistik", "feed:Amt", 61, "4"),  # a card, no application
    ("Musterlager GmbH", "Lagerleiter", None, 80, "5"),  # a row from before the source was saved
    ("Kranwerk GmbH", "Fachkraft Lager", "ats:Kranwerk", 30, None),  # no card
    ("Kranwerk GmbH", "Disponent", "ats:Kranwerk", None, "6"),  # not scored
)
ROWS = (("Kranwerk GmbH, Musterstadt", "Lagerleiter", "First interview"), ("Hafenamt Musterstadt", "Teamleiter Lager", tracker.NO_REPLY),
        ("Nordhafen Umschlag Betrieb", "Schichtleiter Lager", NOT_SENT))


class OutcomesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        self.my = os.path.join(folder, "my")
        shutil.copytree(PERSON, self.my)
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: self.my})
        patch.start()
        self.addCleanup(patch.stop)

    def fill(self):
        con = job_state.connect(settings.path("database"))
        with con:
            for company, title, source, fit, card in JOBS:
                con.execute("insert into jobs (key, company, title, status, source, fit, card_id) values (?,?,?,?,?,?,?)",
                            (job_state.dedup_key(company, title, "Musterstadt"), company, title, "scored", source, fit, card))
        con.close()
        for company, role, stage in ROWS:
            tracker.main(["add", "--company", company, "--role", role, "--stage", stage])

    def printed(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            job_outcomes.main()
        return out.getvalue()

    def test_the_table_counts_cards_applications_and_replies_by_source_and_band(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.fill()
        self.assertEqual(self.printed().splitlines()[2:], [
            "| ats:Kranwerk | 80+ | 1 | 1 | 1 |",
            "| feed:Amt | 60-69 | 3 | 1 | 0 |",
            "| unknown | 80+ | 1 | 0 | 0 |"])

    def test_the_bands(self):
        self.assertEqual([job_outcomes.band(fit) for fit in (100, 80, 79, 50, 9)], ["80+", "80+", "70-79", "50-59", "0-9"])

    def test_no_state_file_stops_the_command_and_makes_none(self):
        with self.assertRaises(SystemExit) as stop:
            job_outcomes.main()
        self.assertNotIn(self.my, str(stop.exception.code))
        self.assertFalse(os.path.exists(settings.path("database")))


if __name__ == "__main__":
    unittest.main()
