#!/usr/bin/env python3
"""Tests of the Sheet storage of the tracker (scripts/tracker_sheet.py) on a simulated Sheet.

The tests of scripts/test_tracker.py run again here with the Sheet as the storage. No test makes a
request to the network: the simulated Sheet answers each call, and the login is replaced.

Run: python3 scripts/test_tracker_sheet.py
"""
import io
import json
import os
import re
import sys
import types
import unittest
import urllib.error
import urllib.parse
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import test_tracker  # noqa: E402
import tracker  # noqa: E402
import tracker_sheet  # noqa: E402
from test_tracker import KRAN, LAGER, LOGISTIK, NOT_SENT, SPEDITION, line  # noqa: E402

SHEET, TOKEN, TAB, LISTS = "sheet-of-the-test", "token-of-the-test", "The user's rows", "Lists"
PLACE = re.compile(r"'((?:[^']|'')*)'(?:!([A-Z])(\d+)(?::([A-Z]))?)?")


class FakeSheet:
    """A simulated Sheet: the three calls that the storage makes, on tabs in memory. As the real service,
    it gives no empty cell at the end of a row and no empty row at the end of a tab."""

    def __init__(self):
        lists = [["stage", "state"]] + [[stage] for stage in tracker.STAGES]
        lists[1] += ["Open"]
        lists[2] += ["Close"]
        self.tabs = {TAB: [], LISTS: lists}
        self.down = False

    def values(self, tab):
        rows = [list(row) for row in self.tabs[tab]]
        for row in rows:
            while row and row[-1] == "":
                row.pop()
        while rows and not rows[-1]:
            rows.pop()
        return rows

    def call(self, url, token, body=None):
        if self.down:
            raise tracker_sheet.SheetError("the Sheet service cannot be reached (URLError)")
        start = f"{tracker_sheet.API}/{SHEET}/values"
        assert url.startswith(start) and token == TOKEN, "another Sheet or another login"
        place, _, query = urllib.parse.unquote(url[len(start):]).partition("?")
        if place == ":batchUpdate":
            assert body["valueInputOption"] == "RAW"
            for item in body["data"]:
                tab, column, number, _ = self.place(item["range"])
                rows = self.tabs[tab]
                rows.extend([] for _ in range(number - len(rows)))
                row = rows[number - 1]
                row.extend([""] * (column + 1 - len(row)))
                row[column] = item["values"][0][0]
            return {}
        if place.endswith(":append"):
            assert "valueInputOption=RAW" in query and body["values"]
            tab = self.place(place[1:-len(":append")])[0]
            self.tabs[tab] = self.values(tab) + [list(row) for row in body["values"]]
            return {}
        assert body is None
        tab, column, number, last = self.place(place[1:])
        rows = self.values(tab)
        if number:  # some columns, from one row on
            rows = [row[column:last + 1] for row in rows[number - 1:]]
        return {"values": rows} if rows else {}

    @staticmethod
    def place(text):
        """A place in the form of the service as (tab, first column, first row, last column)."""
        tab, column, number, last = PLACE.fullmatch(text).groups()
        return (tab.replace("''", "'"), ord(column or "A") - ord("A"), int(number or 0),
                ord(last or column or "A") - ord("A"))


class OnSheet:
    """Runs the tests of a class of scripts/test_tracker.py with the simulated Sheet as the storage."""

    def setUp(self):
        self.fake = FakeSheet()
        for name, new in (("call", self.fake.call), ("login", lambda key_file: TOKEN)):
            patch = mock.patch.object(tracker_sheet, name, new)
            patch.start()
            self.addCleanup(patch.stop)
        super().setUp()
        for name, value in (("storage", "sheet"), ("sheet_id", SHEET), ("sheet_tab", TAB), ("lists_tab", LISTS),
                            ("key_file", "key.json")):
            settings.set(tracker_sheet.KEYS + name, value)

    def put(self, *rows):
        """Fill the tab as a user does it by hand."""
        self.fake.tabs[TAB] = [list(tracker.COLUMNS), *[list(row) for row in rows]]


class SheetAdd(OnSheet, test_tracker.Add):
    def test_the_first_add_makes_the_file_with_the_column_names(self):
        self.assertIsInstance(tracker.storage(), tracker_sheet.SheetStorage)
        self.assertEqual(self.run_tracker("add", "--company", LAGER + ", Musterstadt", "--role", "Lagerleiter",
                                          "--date", "2026-10-01", "--method", "Email"), 0)
        self.assertEqual(self.fake.tabs[TAB], [list(tracker.COLUMNS),
                         ["2026-10-01", LAGER + ", Musterstadt", "Lagerleiter", "", "Email", "", "", ""]])
        self.assertEqual(tracker.rows()[0]["method"], "Email")
        self.assertFalse(os.path.exists(self.file))

    def test_no_file_and_an_empty_file_give_no_row(self):
        self.assertEqual(tracker.rows(), [])
        self.assertEqual(self.run_tracker("list"), 0)

    def test_a_file_with_other_columns_is_not_changed(self):
        self.fake.tabs[TAB] = [["when", "where"], ["2026-10-01", KRAN]]
        self.assertEqual(self.run_tracker("add", "--company", KRAN, "--role", "Disponent"), 1)
        self.assertEqual(self.fake.tabs[TAB], [["when", "where"], ["2026-10-01", KRAN]])
        self.assertIn("column names", self.out.getvalue())
        with self.assertRaises(tracker_sheet.SheetError):
            tracker.rows()

    def test_a_row_is_queued_while_the_sheet_is_offline(self):
        self.fake.down = True
        self.assertEqual(self.run_tracker("add", "--company", SPEDITION, "--role", "Disponent"), 1)
        self.assertIn("Saved 1 row(s) to the queue", self.out.getvalue())
        self.assertEqual(self.run_tracker("list"), 1)
        self.assertEqual(self.fake.tabs[TAB], [])
        self.fake.down = False
        self.assertEqual(self.run_tracker("sync"), 0)
        self.assertEqual(self.cells(tracker.COMPANY), [SPEDITION])
        self.assertEqual(tracker.load_pending(), [])

    def test_a_row_that_was_queued_offline_with_a_stage_that_is_not_in_the_list_is_dropped(self):
        self.fake.down = True
        self.assertEqual(self.run_tracker("add", "--company", SPEDITION, "--role", "Disponent", "--stage", "Made up"), 1)
        self.assertEqual(self.run_tracker("add", "--company", KRAN, "--role", "Disponent", "--stage", NOT_SENT), 1)
        self.assertEqual(len(tracker.load_pending()), 2)
        self.fake.down = False
        self.assertEqual(self.run_tracker("sync"), 0)
        self.assertIn("Dropped from the queue", self.out.getvalue())
        self.assertEqual(self.cells(tracker.COMPANY), [KRAN])
        self.assertEqual(tracker.load_pending(), [])

    def test_an_empty_row_keeps_the_row_numbers_of_the_tab(self):
        self.put(line(LAGER, "Lagerleiter"), [], line(LOGISTIK, "Disponent", NOT_SENT, date="2026-10-01"))
        self.assertEqual(self.run_tracker("add", "--company", LOGISTIK, "--role", "Disponent",
                                          "--date", "2026-10-09"), 0)
        self.assertEqual(self.fake.tabs[TAB][2], [])
        self.assertEqual(self.fake.tabs[TAB][3][:tracker.STAGE + 1], ["2026-10-09", LOGISTIK, "Disponent", "", "", ""])
        self.assertEqual([row["company"] for row in tracker.rows()], [LAGER, LOGISTIK])

    def test_a_missing_setting_stops_the_command_and_the_row_is_queued(self):
        computer = settings.path("computer")
        with open(computer, encoding="utf-8") as f:
            data = json.load(f)
        del data["tracker"]["sheet_id"]
        with open(computer, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertEqual(self.run_tracker("add", "--company", KRAN, "--role", "Disponent"), 1)
        self.assertIn("missing: computer.tracker.sheet_id", self.out.getvalue())
        self.assertEqual(len(tracker.load_pending()), 1)

    def test_a_storage_name_that_is_not_known_stops_the_command(self):
        settings.set(tracker_sheet.KEYS + "storage", "paper")
        self.assertEqual(self.run_tracker("list"), 1)
        self.assertIn("not csv and not sheet", self.out.getvalue())


class SheetNotSent(OnSheet, test_tracker.NotSent):
    pass


class SheetStages(OnSheet, test_tracker.Stages):
    pass


class SheetUpdate(OnSheet, test_tracker.Update):
    pass


class SheetLists(OnSheet, test_tracker.Case):
    def test_the_lists_come_from_the_second_tab_and_with_no_such_tab_from_the_tracker(self):
        self.fake.tabs[LISTS] = [["stage", "state"], [NOT_SENT, "Open"], ["Phone call", "Close"], ["", ""], ["Offer"]]
        self.assertEqual(tracker.storage().lists(),
                         {"stages": [NOT_SENT, "Phone call", "Offer"], "states": ["Open", "Close"]})
        self.assertEqual(self.run_tracker("add", "--company", KRAN, "--role", "Disponent", "--stage", "Phone call"), 0)
        self.assertEqual(self.run_tracker("add", "--company", LAGER, "--role", "Disponent", "--stage",
                                          tracker.REJECTED), 1)
        del self.fake.tabs[LISTS]  # a call for this tab fails the test
        computer = settings.path("computer")
        with open(computer, encoding="utf-8") as f:
            data = json.load(f)
        del data["tracker"]["lists_tab"]
        with open(computer, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertEqual(tracker.storage().lists(), tracker.CsvStorage("").lists())


class Answer(io.BytesIO):
    """The answer of a request, as urlopen gives it."""

    def __enter__(self):
        return self

    def __exit__(self, *error):
        return False


class Login(test_tracker.Case):
    """The real login and the real call, with the network and the signing package replaced."""

    def setUp(self):
        super().setUp()
        self.key_file = os.path.join(self.my, "key.json")
        with open(self.key_file, "w", encoding="utf-8") as f:
            json.dump({"client_email": "robot@sheet.example", "private_key": "signing-words"}, f)
        self.requests = []

    def network(self, answer):
        def urlopen(request, timeout):
            self.requests.append(request)
            if isinstance(answer, Exception):
                raise answer
            return Answer(json.dumps(answer).encode("utf-8"))
        return mock.patch.object(tracker_sheet.urllib.request, "urlopen", urlopen)

    def signing(self):
        encode = mock.Mock(return_value="signed")
        return encode, mock.patch.dict(sys.modules, {"jwt": types.SimpleNamespace(encode=encode)})

    def test_the_login_signs_a_request_for_the_sheets_and_gives_the_token(self):
        encode, package = self.signing()
        with package, self.network({"access_token": TOKEN}):
            self.assertEqual(tracker_sheet.login(self.key_file), TOKEN)
        claims, key = encode.call_args.args
        self.assertEqual((claims["iss"], claims["scope"], claims["aud"], key),
                         ("robot@sheet.example", tracker_sheet.SCOPE, tracker_sheet.LOGIN, "signing-words"))
        self.assertEqual(claims["exp"] - claims["iat"], 3600)
        self.assertEqual(self.requests[0].full_url, tracker_sheet.LOGIN)
        self.assertEqual(urllib.parse.parse_qs(self.requests[0].data.decode())["assertion"], ["signed"])

    def test_an_error_of_the_login_names_no_path_and_no_part_of_the_key(self):
        encode, package = self.signing()
        with package, self.network({}):
            for text in ("no token", "cannot be used"):
                with self.assertRaisesRegex(tracker_sheet.SheetError, text) as raised:
                    tracker_sheet.login(self.key_file)
                self.assertNotIn(self.my, str(raised.exception))
                self.assertNotIn("signing-words", str(raised.exception))
                self.key_file += ".gone"  # the second turn: no such file
        with mock.patch.dict(sys.modules, {"jwt": None}):  # the package is not installed
            with self.assertRaisesRegex(tracker_sheet.SheetError, "PyJWT"):
                tracker_sheet.login(self.key_file)

    def test_a_call_sends_the_token_and_an_error_of_the_network_gives_only_its_kind(self):
        with self.network({"values": [["a"]]}):
            self.assertEqual(tracker_sheet.call("https://sheets.example/x", TOKEN, {"values": []}), {"values": [["a"]]})
        request = self.requests[0]
        self.assertEqual((request.get_method(), request.get_header("Authorization")), ("POST", "Bearer " + TOKEN))
        refused = urllib.error.HTTPError("https://sheets.example/" + SHEET, 403, "Forbidden", {}, None)
        for answer, text in ((refused, "status 403"), (urllib.error.URLError("no route to " + SHEET), "URLError")):
            with self.network(answer), self.assertRaisesRegex(tracker_sheet.SheetError, text) as raised:
                tracker_sheet.call("https://sheets.example/" + SHEET, TOKEN)
            self.assertNotIn(SHEET, str(raised.exception))

    def test_the_storage_logs_in_one_time_and_asks_for_the_tab_by_its_name(self):
        for name, value in (("storage", "sheet"), ("sheet_id", SHEET), ("sheet_tab", TAB), ("key_file", self.key_file)):
            settings.set(tracker_sheet.KEYS + name, value)
        store = tracker.storage()
        with mock.patch.object(tracker_sheet, "login", mock.Mock(return_value=TOKEN)) as login, \
                self.network({"values": [list(tracker.COLUMNS)]}):
            self.assertEqual(store.read(), [list(tracker.COLUMNS)])
            store.change([(2, tracker.STAGE, NOT_SENT)])
        login.assert_called_once_with(self.key_file)
        self.assertEqual(self.requests[0].full_url, f"{tracker_sheet.API}/{SHEET}/values/%27The%20user%27%27s%20rows%27")
        self.assertEqual(json.loads(self.requests[1].data)["data"],
                         [{"range": "'The user''s rows'!F2", "values": [[NOT_SENT]]}])


if __name__ == "__main__":
    unittest.main()
