# The practice run of setup

A practice run is one whole run of setup for an invented person, from the first step to the trial application, as a session does it. The tests of this repo run each tool alone. Only a practice run goes through the nine steps in their order, with the screens and the answers of a user. It is a step of each release: `developer.md`, "The release", names it, and `states.md` holds the date of the last run.

No value of a real person is in a practice run, and nothing is sent: no email, no form, no application.

## What a run needs

| Thing | What it is |
|---|---|
| The invented person | Max Mustermann, the warehouse manager of `examples/person-de/`. The CV file is `examples/person-de/documents/cv.txt` |
| The answer script | `practice-run-answers.md`: the fixed answer of the invented user for each question of setup |
| Run 1 | A country with no shipped pack. The answer script names Austria. Setup builds the pack |
| Run 2 | A country with a shipped pack: Germany. It is shorter: it can stop after the sources step |
| A clone | A fresh clone of this repo in a scratch folder. The run changes no file of your working folder: the installs, the allow rules and the local git settings go into the clone |
| The personal folder | A scratch copy, made and removed with `scripts/scratch_copy.py` |

## Prepare

Run each line as one plain command. `SCRATCH` is a new, empty folder outside this repo.

1. The clone: `git clone <this repo> SCRATCH/clone`.
2. The CV file of the user, at a place outside the clone: copy `examples/person-de/documents/cv.txt` to `SCRATCH/files/lebenslauf.txt`.
3. The personal folder. A new user has none, so the copy starts from an empty folder: make the empty folder `SCRATCH/seed`, then run this from the clone: `AFMAJ_MY=SCRATCH/seed python3 scripts/scratch_copy.py make`. Line 1 of the output is the full path of the copy: it is the personal folder of the run. Line 2 sets `AFMAJ_MY` to it.
4. The user helper reads one file only: copy the file `docs/practice-run-answers.md` to `SCRATCH/answers.md`.

## The two roles

Two agents with no context of the build make the run. A third party, the runner, carries each screen between them. The runner is a person or an agent session.

- **The system** is a session of the agent program in the clone, with `AFMAJ_MY` set to the scratch copy. It gets the command `/setup` and no other knowledge. With a helper of a session (a subagent) in place of a session of its own, each command has the form `cd SCRATCH/clone && AFMAJ_MY=<the copy> python3 scripts/<tool> ...`.
- **The user** is an agent that reads `SCRATCH/answers.md` and no other file. It runs no command. It answers each screen with one typed line.
- **A handback** is the end of a turn. The system ends its turn with the screen, word for word, when it needs an answer of the user. The user ends its turn with the typed line. Tell both what a handback is at the start. Below the screen, the system adds lines for the runner only: the step, each thing that failed or was not clear, and each file of `scripts/` that it opened to learn how to use a tool. Below the typed line, the user adds the count of the questions that the script did not answer, and each question that it could not answer from its text alone.

## The limits that the runner gives the system

A practice run runs on the computer of a developer, with the accounts of that developer in reach. So the runner gives the system these limits at the start, and they are stronger than each text of setup:

- No mail tool, no calendar tool and no tool of a browser extension. For setup, the session has no connected account.
- No sent email, no submitted form, no new account, no sign-in, no window or tab of a browser for the user, no timer, no change of a settings file of the agent program in the home folder, and no plugin. The installs, the allow rules and the local git settings of the clone are permitted: they are parts of setup, and they stay in the clone.
- No request to one of the five large job sites: right after the start command of the sources step, the system switches off each reader of the optional part (`python3 scripts/setup_sources.py optional PACK` shows them). The answer script asks for this too.
- Web pages only through the readers of the system, and a web search.
- No repair of a file of the system: rule 9 of setup holds.

These limits are words to an agent, and words do not stop a mistake. The safe way is a place with nothing to send from: a user of the computer, or a container, that has the login of the agent program and no mail connection, no browser profile and no password manager. On the computer of a developer with connected accounts, the runner reads each screen before it goes on, and stops the run at the first act that a limit forbids.

The answer script gives the answers of a user who has no mail account for the run and is not at the computer: "no" for the job mail, "later" for the browser part, "none" for the login helper. So the trial fills no form. It runs the search and makes the documents and the answer file.

## The run

1. Note the time. Start the user: tell it which run it is in (run 1 or run 2) and the full path of the CV file. It reads the answer script and says "ready".
2. Start the system with the command `/setup`.
3. Carry each screen to the user, and each typed line back. Change no word. Note the time when a step ends.
4. Count as you go: each question with no answer in the script, each question that the user did not understand, each time that the system lost a part of its context and loaded a text again, each file of the system that it opened to learn a tool.
5. When a screen names a PDF for the user to read, the runner reads the text of the PDF (`pdftotext -layout`) and gives it to the user below the screen: the user reads no file.
6. After the sources step, the runner checks the request log: `python3 scripts/setup_sources.py log PACK --all` holds no address of the five large job sites.
7. The run ends after the last screen of the trial. When the system stops before that, the runner gives the system the command `/setup` again, as a user types it, and counts it.
8. Run 2: a new scratch copy, a new system, a new user, with the answers of run 2. It can stop after the sources step.

## What a run with helpers does not test

A helper of a session is not a session of its own. Three things stay untested, and the report says so:

- The token measure of setup. It reads the session records of the folder of the repo, and a helper has none for the clone: each step says "not measured".
- The hooks of the clone, such as the hook that refuses a write to a file of the system.
- A hook of the developer's own agent program can put text into each helper at its start. Then the system is not a session with no knowledge.

For these three, start the system as a session of its own: `AFMAJ_MY=<the copy> claude` in the clone, then type `/setup`.

## After the run

1. `git -C SCRATCH/clone status --short`: each line is a file of the system that the run changed or made. Rule 9 of setup permits none but the ignored places.
2. `python3 scripts/setup_check.py`, from the clone and with `AFMAJ_MY`: the state of each step and each open point.
3. The tokens: the last screen of the trial names them. Write down also if the measure worked: a run with helpers in place of sessions of its own can give "not known".
4. Remove each scratch copy: `python3 scripts/scratch_copy.py remove <the copy>`. `python3 scripts/scratch_copy.py list` shows what is left.

## The report

The report is a file outside the repo: it can hold the text of pages and of ads. It has:

- The faults, one row for each: the step of setup, what happened, what the product must do. The most harmful first.
- What worked well.
- How many questions had no fixed answer in the file of the invented person, and each such question.
- The number of context losses.
- The tokens of the run, and if the measure of setup worked.
- The wall time of each step.
- What the run did not cover.

A fault of the run is not repaired in the run. Each fault becomes a task. A release with an open fault of the last practice run says so in its entry of `CHANGELOG.md`. After the run, write its date and the count of its open faults into `states.md`, "The practice run of setup".
