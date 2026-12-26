---
name: job-application-tracker
description: Record a job application of the user in the tracker, or check if the user applied to an employer before. Use it when the user says "log this application", "add it to the tracker", "did I apply to X before", or when a CV or a cover letter for an employer is finished.
---

# Job application tracker

The tracker is the one record of the applications of the user: one row for each application. One script reads it and writes it. Never read or change the tracker in another way.

## How to run the script

Try these routes in their order. Use the first one that works, and say which one you used.

**1. A tool that runs a command on the computer of the user.** Use this route when you have such a tool:

```
{RUN} list
```

Pass each value as one argument. Keep `--exec` when the command holds it: a comma or a bracket of a value then stays as it is. In PowerShell, write a value between single quotes, and write a single quote inside a value two times.

**2. Your own sandbox.** Use this route when the folder of the system is shared with you and holds the personal folder. Go to the root of that folder, then run:

```
python3 scripts/tracker.py list
```

**3. The user runs it.** When no route works, give the user the full command for the terminal:

```
{SHELL} add ...
```

## Commands

- `list` prints each row with its number. Use it for the question "did I apply to X before?".
- `add` records one application:

```
add --date YYYY-MM-DD --company "<name, address (phone)>" --role "<title>" --contact "<person>" --method "<Email or Online>"
```

| Option | Content |
|---|---|
| `--company` | Necessary. The name first, then the address and the phone when the ad gives them. |
| `--role` | Necessary. The title, word for word from the ad. |
| `--date` | The date when the application was sent. With no date, the script writes the date of today. |
| `--contact` | The person that the ad names. Leave it out when the ad names no person. |
| `--method` | How the application was sent: `Email`, `Online`, or the channel that the ad names. |
| `--stage` | Only for documents that are made and not sent: `{NOT_SENT}`. |
| `--notes` | Leave it out for a new application. |

- `sync` tries again each row that an earlier run could not write. `add` and `list` do this too.

## Rules

- Never guess a value. When the employer, the title, the contact, the method or the date is not in the conversation and not in the ad, ask the user before you run `add`.
- Record an application as sent only when the user says that it was sent.
- You can run a command again: a row with the same employer and the same title is skipped.
- You do not change a row that is there. The stage of an application changes with the update of the tracker, which the user starts in the system.

## The lines that the script prints

- `Added: ...`: the row is in the tracker. Tell the user.
- `Sent now: ...`: a row for documents that were not sent got the date and the stage of this application.
- `Skipped 1 row(s) already in the tracker.`: the application was recorded before. This is not a failure.
- `Saved N row(s) to the queue, will retry on next run.`, then an error: the row was not written and waits in the queue. Tell the user the error. The next run writes the row.
