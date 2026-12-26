#!/usr/bin/env python3
"""The Google Sheet storage of the tracker: the second storage. The default storage is the CSV file.

State: built, not tested. The tests run on a simulated Sheet. No run of this version wrote to a real Sheet.

The setup does not ask for the Sheet. A user who wants it does these steps:

  1. Make a service account in a Google Cloud project, and switch on the Google Sheets API there.
  2. Share the Sheet with the address of the service account, as an editor.
  3. Save the key file of the service account in a place that only the user can read.
  4. Install the Python packages PyJWT and cryptography: the login signs its request with them.
  5. Set the values. Each of them goes to the file computer.json of the personal folder:
       python3 scripts/settings.py set computer.tracker.sheet_id ID      the ID in the address of the Sheet
       python3 scripts/settings.py set computer.tracker.sheet_tab NAME   the tab that holds the rows
       python3 scripts/settings.py set computer.tracker.key_file PATH    the key file of step 3
       python3 scripts/settings.py set computer.tracker.storage sheet
     Optional: computer.tracker.lists_tab NAME, a second tab with the lists. Row 1 holds two headings.
     From row 2 on, column A holds the stages in their order and column B holds the states.
     With no such tab, the lists of scripts/tracker.py are used.

The tab of the rows is empty at the start, or its row 1 holds the column names of the tracker. Keep no
empty row between two rows: the service can then put a new row before the end.
Each value is written as plain text, so a cell reads back as it was written. A date stays text.
A Sheet that cannot be reached stops the command. A new row is then queued by the tracker.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

import settings

API = "https://sheets.googleapis.com/v4/spreadsheets"
LOGIN = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/spreadsheets"
GRANT = "urn:ietf:params:oauth:grant-type:jwt-bearer"
LOGIN_SECONDS = 3600  # the service gives a login for one hour at most
TIMEOUT = 30
KEYS = "computer.tracker."
WRITE = "RAW"  # the service does not read a value as a date or a formula


class SheetError(Exception):
    """A problem with the Sheet. The text holds no value of the user."""


def _send(request):
    """The answer of the service as data. The text of an error of the network can hold an address:
    only its kind is given."""
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
            return json.loads(answer.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise SheetError(f"the Sheet service answered with the status {error.code}") from None
    except (OSError, ValueError) as error:
        raise SheetError(f"the Sheet service cannot be reached ({type(error).__name__})") from None


def login(key_file):
    """The login of the service account: a signed request gives a token for LOGIN_SECONDS."""
    try:
        import jwt  # the package PyJWT; only the Sheet storage needs it
    except ImportError:
        raise SheetError("the Python package PyJWT is missing: the Sheet storage needs it") from None
    try:
        with open(key_file, encoding="utf-8") as f:
            key = json.load(f)
        now = int(time.time())
        signed = jwt.encode({"iss": key["client_email"], "scope": SCOPE, "aud": LOGIN, "iat": now,
                             "exp": now + LOGIN_SECONDS}, key["private_key"], algorithm="RS256")
    except Exception as error:  # the text of the error can hold a path or a part of the key
        raise SheetError(f"the key file of the service account cannot be used ({type(error).__name__})") from None
    data = urllib.parse.urlencode({"grant_type": GRANT, "assertion": signed}).encode("utf-8")
    token = _send(urllib.request.Request(LOGIN, data=data)).get("access_token")
    if not token:
        raise SheetError("the login of the service account gave no token")
    return token


def call(url, token, body=None):
    """One call of the Sheets API. With a body it is a POST."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    return _send(urllib.request.Request(url, data=data, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json"}))


def cells_of(tab, cells=""):
    """The name of a tab, or of cells in it, as the service reads it."""
    return "'" + tab.replace("'", "''") + "'" + ("!" + cells if cells else "")


class SheetStorage:
    """The four actions of the tracker on one tab of a Google Sheet. A row number is the row number of
    the tab, so an empty row stays in the rows."""

    def __init__(self, columns, lists):
        """columns: the column names of the tracker. lists: the lists for a Sheet with no tab of lists."""
        self.columns, self.default_lists, self.token = list(columns), lists, None

    def _setting(self, name, needed=True):
        try:
            return settings.get(KEYS + name)
        except settings.SettingsError as error:  # its text names the field and holds no value
            if needed or not str(error).startswith("missing"):
                raise SheetError(str(error)) from None
            return ""

    def _call(self, place, body=None):
        sheet = urllib.parse.quote(self._setting("sheet_id"), safe="")
        if self.token is None:
            self.token = login(self._setting("key_file"))
        return call(f"{API}/{sheet}/values{place}", self.token, body)

    def _values(self, cells):
        return self._call("/" + urllib.parse.quote(cells, safe="")).get("values", [])

    def read(self):
        """The rows. The first row holds the column names. An empty tab: no row."""
        rows = [[str(c) for c in row] for row in self._values(cells_of(self._setting("sheet_tab")))]
        if rows and [c.strip() for c in rows[0][:len(self.columns)]] != self.columns:
            raise SheetError("the first row of the Sheet tab does not hold the column names: "
                             + ", ".join(self.columns))
        return rows

    def add(self, rows):
        """Put the rows at the end. An empty tab gets the column names first."""
        if not self.read():
            rows = [self.columns] + rows
        place = urllib.parse.quote(cells_of(self._setting("sheet_tab"), "A1"), safe="")
        self._call(f"/{place}:append?valueInputOption={WRITE}&insertDataOption=INSERT_ROWS", {"values": rows})

    def change(self, cells):
        """Set each cell: (row number, column number, value). Row 1 is the row of the column names."""
        tab = self._setting("sheet_tab")
        self._call(":batchUpdate", {"valueInputOption": WRITE, "data": [
            {"range": cells_of(tab, f"{chr(ord('A') + column)}{number}"), "values": [[value]]}
            for number, column, value in cells]})

    def lists(self):
        """The lists of permitted values: from the tab of lists, or the lists of the tracker."""
        tab = self._setting("lists_tab", needed=False)
        if not tab:
            return self.default_lists
        rows = self._values(cells_of(tab, "A2:B"))
        stages, states = ([str(row[i]).strip() for row in rows if len(row) > i and str(row[i]).strip()]
                          for i in (0, 1))
        return {"stages": stages, "states": states}
