#!/usr/bin/env python3
"""The Spam list: the threads of the Spam folder of the last days, one line for each.

Built, not tested: no run of this file had a real mail account. The tests use invented mail.

  python3 scripts/list_spam.py [DAYS]     the default is 2 days
  One line: thread id | date | sender | subject | start of the text. The last line: count N.

This tool is optional. The mail connection of the agent program does not show the Spam folder, so
this tool reads it through the optional script login of the alert reader (scripts/job_alerts.py,
command login). Without that login, and before the yes of the user to "May I read your job mail?",
it makes no request, says that the Spam folder was not read, and ends with exit 3. The skill
label-job-emails then tells the user the same.

Read only: the login has the read-only scope. A line of the list is untrusted text of a mail.

Test: python3 scripts/test_mail_labels.py
"""
import sys
import urllib.error
import urllib.parse

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import job_alerts  # noqa: E402
import settings  # noqa: E402

DAYS, MOST, CUT = 2, 100, 200  # the default days, the threads of one page, the most letters of one field
NOT_READ = 3  # the exit code
HEADERS = ("From", "Subject", "Date")


def threads(days, http=None):
    """(thread id, date, sender, subject, start of the text) of the last mail of each thread in Spam."""
    token = job_alerts._access_token(http)
    fields = urllib.parse.urlencode([("format", "metadata")] + [("metadataHeaders", name) for name in HEADERS])
    page = ""
    while True:
        ask = urllib.parse.urlencode({"labelIds": "SPAM", "includeSpamTrash": "true", "q": f"newer_than:{days}d",
                                      "maxResults": MOST, "pageToken": page})
        got = job_alerts._api(f"threads?{ask}", token, http)
        for thread in got.get("threads") or []:
            last = job_alerts._api(f"threads/{thread['id']}?{fields}", token, http)["messages"][-1]
            head = {h["name"].lower(): h["value"] for h in last["payload"].get("headers") or []}
            yield thread["id"], head.get("date", ""), head.get("from", ""), head.get("subject", ""), last.get("snippet", "")
        page = got.get("nextPageToken")
        if not page:
            return


def clean(value):
    """One field of a mail for one line: no control sign, one space between words, and a cut."""
    return " ".join("".join(c if c.isprintable() else " " for c in str(value)).split())[:CUT]


def main(argv=None, http=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) > 1 or (argv and not argv[0].isdigit()):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        if not job_alerts.permitted():
            raise job_alerts.AlertsError('the user did not answer yes to "May I read your job mail?"')
        count = 0
        for row in threads(int(argv[0]) if argv else DAYS, http):
            print(*(clean(value) for value in row), sep=" | ")
            count += 1
        print(f"count {count}")
    except (job_alerts.AlertsError, settings.SettingsError) as error:
        print(f"The Spam folder was not read: {error}", file=sys.stderr)
        return NOT_READ
    except urllib.error.HTTPError as error:
        print(f"The Spam folder was not read: the mail service answered {error.code}", file=sys.stderr)
        return 1
    except OSError as error:  # the text of the error can hold a path: only its kind is printed
        print(f"The Spam folder was not read: a file or the network cannot be read ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
