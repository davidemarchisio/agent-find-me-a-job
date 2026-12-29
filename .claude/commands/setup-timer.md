---
description: The timer part of setup. It turns the scheduled tracker update on, with the day and the hour of the user, or off. Linux and WSL only.
argument-hint: "[off]"
---

# /setup-timer

Argument: `$ARGUMENTS`

For: the scheduled tracker update. One time each week, with no session open, a run reads the replies to the applications in the job mail and writes the stages into the tracker.
Time: short. The user answers one proposal.

The accounts step of setup runs this part in its main order, and `/setup timer` runs it alone at a later time. The proposal is: on. The tool is `scripts/tracker_timer.py`. Run each command as one plain command from the root of the repo.

Setup offers this part only after its one run on a real mailbox: `python3 scripts/setup_state.py tested tracker-timer` ends with exit 0 then. With exit 1, the accounts step does not run this part, and it runs only when the user types `/setup timer`. Then say one time, at the start: "This is the first run of the timer on a real mailbox. Tell me what it does wrong."

## Rules

1. **Linux and WSL only.** On macOS, say "The timer is not in this version", and stop.
2. **One proposal, and the user answers it.** Write no unit before the "ok" of step 3. "later" and no answer leave the timer off.
3. **Exit 3 means stop.** Say the message of the tool to the user, and stop. Do not try another way to make a timer.
4. Never write or change a unit by hand. Only the tool writes the two units, and only the tool removes them.

## With the argument `off`

```
python3 scripts/tracker_timer.py off
```

Tell the user the output, and stop.

## Step 1. The state

```
python3 scripts/tracker_timer.py status
```

When the timer is on, tell the user its day and its hour, and ask if the user wants another time. With a no, stop.

## Step 2. The time

The proposed time is friday at 18: the end of a working week, when the replies of the week are in the mailbox. The user can name another day of the week and another hour from 0 to 23. The computer must be on at that time.

## Step 3. What the user must know, and the proposal

Tell the user two sentences only, before the proposal: "One time each week, I read the replies to your applications in your job mail and write them into the tracker. The run only reads your mail, and it uses tokens of your plan." Then show the proposal, and add: "Type 'more' to read the details first." Show the list below only when the user types "more" or asks a question about the timer:

- Each week at that time, a run reads the job mail and the calendar with four tools that only read. It has no shell and no file tool. It cannot label, move, answer or delete a mail.
- The run uses tokens of the plan of the user. Its count is in the token record, with the source `tracker-timer`.
- The run starts the model program with the settings file of the user in the home folder, because the mail connection loads only with it. So a hook or a plugin of that file runs too.
- On WSL the timer runs only while WSL runs. A run that was missed starts at the next start.
- The run writes its lines to the file `tracker-update.log` in the logs folder of the personal folder.
- `/setup timer off` removes the timer.

The proposal: "The timer for the tracker update: on, each friday at 18. (ok / change / later)"

- "ok": go to step 4 with the proposed time.
- "change": take the day and the hour of the user, and go to step 4. When the user wants no timer, stop: nothing was written.
- "later", or no answer: stop. Nothing was written, and `/setup timer` offers the timer again.

## Step 4. Turn it on

```
python3 scripts/tracker_timer.py on --day <day in English, for example friday> --hour <hour>
```

The tool writes the two units of the user with the real paths of this computer, and starts the timer. Tell the user the output.

- "the user did not say yes to the question about the job mail": the run reads mail, so that yes comes first. Say that `/setup-accounts mail` asks the question.
- "systemd for the user did not take the timer": nothing is left of the timer. On WSL, systemd must be switched on. Say so, and stop.

## Report

- The state of the timer: on with its day and hour, or off.
- When this was the first run on a real mailbox: what worked and what did not.
