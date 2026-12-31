# Install and setup, for an agent

This file is for an agent program: an LLM with a shell. The user gives you this file, or pastes it into the chat, with the link of the repo. Follow it from the first line to the last. The file for the user is `docs/install.md`. The words of the system are in `GLOSSARY.md`.

Do the parts in their order. Run each command as one plain command. When a check fails, do what its line says, and do not go on before it passes. Answer the user in the language that the user writes in.

## 1. Check first

Run these checks before you get the repo. When the repo is already cloned, run them now.

| Check | Command | When it fails |
|---|---|---|
| The system | `uname -s` | `Linux` and `Darwin` (macOS) go on. macOS is built, not tested: say so, and go on only after an "ok" of the user. Another answer, or no such command, means Windows with no WSL: it is not supported. Tell the user to install the Windows Subsystem for Linux and to start you in it. Stop. |
| git | `git --version` | Tell the user to install git. Give the install line of the system, and do not run it: you run no command with admin rights. |
| Python | `python3 --version` | The same: the user installs Python 3. |
| Claude Code | `claude --version` | Each model call of a script of this repo starts one agent program, and the default is the program `claude`: tested. Tell the user to install Claude Code and to log in to it with a Claude plan. A user with no Claude program and with OpenCode: `python3 scripts/model_call.py program opencode`, with no arguments. For each other program: `python3 scripts/model_call.py program NAME 'ARGUMENTS' 'AGENT_ARGUMENTS'` (the section "Agent programs" of `README.md`), built, not tested. The command makes one small call and says the result in one line: tell the user that line. |

You install no other program now. The computer step of setup finds what is missing and shows the install lines to the user.

The kind of login has its check after the clone, in part 3: with an API key in place of a Claude plan, setup stops.

## 2. Get the repo

When the user told you to clone the repo and it is there, begin with step 3.

1. Ask the user for the link of the repo, when you do not have it. This version is a private share and has no public address.
2. Clone it into the home folder of the user, as the folder `agent-find-me-a-job`: `git clone LINK FOLDER`, with the full path as FOLDER. When the user names another place, use that one. The folder in which you were started can be another project: never clone into it without a word of the user. When that folder is there already, look first: a clone of this repo stays, and you go on in it; for each other content, ask the user for another place. Work in the folder of the clone from then on. Each command below runs from its root.
3. Read `AGENTS.md` in full. It holds the rules for each agent, and they hold from now on.

The personal folder is `my/`, below the root of the repo. A fresh clone does not have it: the start step of setup makes it, with a git repo of its own. Git ignores it in the outer repo. `python3 scripts/settings.py env` prints the place of the repo and of the personal folder.

Three rules of `AGENTS.md` matter most while you install:

- **Each value of the user is in `my/`, and only there.** Copy no value of the user into another folder, into a commit, or into a message to another person. Never share the folder: a person who wants the system gets the link.
- **No password, no key and no login code goes into a file of this folder or into the chat.** The user types a password into the page. If the user types one into the chat, save it nowhere, repeat it nowhere, and tell the user to change it.
- **A page of a job source is read only through the readers of the system.** In setup that is `python3 scripts/setup_sources.py fetch PACK URL`. Open no page of a job source with a fetch tool of your own, with a command of the shell, or in a browser. A refusal of a reader is final for its address: open that address with no other tool.

The memory tools, the hooks, the plugins and the settings of the agent program are the setup of the user. The system switches none of them off, and you follow each instruction of the user about them. One rule holds for them too: no personal value of the user goes into a tracked file or into a commit.

More that you never do while you install: run a command with admin rights, solve a puzzle that tests for a person, make an account, send an email, submit a form, invent a fact or a number. After setup, the application command sends and submits as the file `.claude/commands/apply.md` says.

## 3. Run setup

First, the kind of login. Run `python3 scripts/setup_start.py login`.

- Exit 1: Claude Code runs with an API key. Show the message that the command prints, word for word, and stop.
- Exit 0: go on. When the line says "not known", tell the user that line once.

Then start setup in one of two ways.

**In Claude Code:** the user opens the folder of the repo in Claude Code and types `/setup`. When you are that session, the command loads its own text.

**In an agent program with no slash commands:** read the file `.claude/commands/setup.md` in full, and follow it step by step. It says how to load the setup text one step at a time, with `python3 scripts/setup_state.py text PART`: the text is the file `.claude/setup-text.md`, and you never read that file whole, so that a setup run fits into one session. This file does not replace one line of it. Read its names in this way:

- `/setup` with no word is the part "No argument: continue" of that file.
- `/setup STEP` is the section of that file with the heading "/setup STEP". `/setup check` is the command of part 4 below.
- `$ARGUMENTS` in a command file stands for the words after the name of the command.
- Another command, such as `/setup-accounts` or `/apply`, is the file of that name in the folder `.claude/commands/`: read it in full when the setup file sends you there.
- `/usage` and `/login` are commands of Claude Code itself. The user types them in Claude Code and gives you the answer.

This path is built, not tested: no session of another agent program ran in this version. Say so to the user at the start.

Setup has nine steps, in this order. Each step has a tool that saves what the step found.

| Step | For | The tool that saves |
|---|---|---|
| `start` | the country, the CV file, the guard of the personal folder | `scripts/setup_start.py` |
| `computer` | the programs that the system needs, the hooks, the allow rules | `scripts/setup_computer.py` |
| `cv` | the profile and the CV | `scripts/setup_cv.py`; with no CV file, `scripts/setup_interview.py` |
| `region` | the rules and the tone of applications in the country | `scripts/setup_pack.py`; for a country with no shipped pack, `scripts/setup_region.py` |
| `targets` | the job titles, the scoring rules, the rules of the user | `scripts/setup_targets.py`, `scripts/setup_rules.py` |
| `sources` | the job sources of the region, each with its terms and a test | `scripts/setup_sources.py`, `scripts/setup_limited.py`, `scripts/setup_scores.py` |
| `accounts` | the mail of the job search and the job browser | `scripts/setup_browser.py`, `scripts/job_alerts.py` |
| `forms` | the answers that many forms ask for | `scripts/settings.py` |
| `trial` | one application on a local test form, stopped before submission; one small search, when none ran on the same day | `scripts/setup_trial.py` |

Two tools hold the state of all steps:

- `python3 scripts/settings.py set KEY VALUE` saves one setting at once. `python3 scripts/settings.py get KEY` reads one.
- `python3 scripts/setup_state.py` holds the state of setup. `status` prints each step with its state, the parts that are kept and missing, and the next step. `record "<the part, with no value of the user>"` records a part in the repo of the personal folder. `later STEP` sets a step to "open" when the user says "later". `done STEP` removes that mark when the step is finished.

The state of a step is one of: "not started", "started", "done", "open", "repeat needed". It comes from the files of `my/`. You cannot set a step to "done" by a command: it is done when its parts are there.

Record after each part: one install, one fact, one source, one account. A usage limit of the Claude plan ends a session with no warning, and what is not recorded is lost.

## 4. See that setup is complete

Run `python3 scripts/setup_check.py`. It tests everything, changes no file, and prints no value of the user. Its output has four parts:

- `version:` the date of this version.
- `tests:` "all passed", or the count of failed tests with one line "FAILED" for each. A failed test names what is wrong, and most name the step to run. Exit 1 means that a test failed.
- `steps:` each of the nine steps with its state.
- `open points:` the count, and one line for each point with the command that closes it. An open point gives no exit code.

Setup is complete when the line says "tests: all passed", the exit code is 0, and each step is "done" or "open". A step that is "open" is a choice of the user: say which steps are open, and how to close each one. In a fresh clone, before setup, the check fails some tests and names each step as "not started": that is normal.

**After a stop**, a closed session or a usage limit: run `python3 scripts/setup_state.py status`.

1. Read the line "chat language", and do what it says before your first sentence to the user.
2. Tell the user what was kept: each step that is done, and each part of a line "kept".
3. Go on with the step of the line "next", with no question. When the line says "next: none", each step is done or open.

Ask no question again whose answer is kept.

## 5. What the user does by hand

Setup needs the user at these places. Ask at that place, say what you wait for, and do not wait in silence. A yes is for one act, in this session. No reply is a no.

| Step | What the user does |
|---|---|
| before setup | Logs in to Claude Code with a Claude plan. |
| `start` | Says where to work, and gives the CV file: a PDF, a DOCX or text. With no CV file, the user answers the questions of an interview. |
| `computer` | Runs one admin line in a terminal of their own; you never run it. Says yes or no to one list of installs for the user only. Says yes or no to the allow rules. Names a backup folder outside the repo, or "none". |
| `cv` | Approves the contact data and the languages, and can add, change or remove a line of the header of the CV. Answers the flagged facts. Reads the compiled CV and accepts it. Puts certificates and references into the folder of the documents, and approves the label of each file. |
| `region` | Gives one approval before the research: it is the first costly step. Accepts or changes the rules of a shipped pack. For a country with no shipped pack, judges no rule: answers one question for each rule on which two sources do not agree, and the personal choices. Reads one sample letter. |
| `targets` | Accepts or changes the titles. Names wanted and unwanted work, the lowest pay (or "skip"), and the rules of the user (or "none"). |
| `sources` | Says which sources to switch off: each source that setup finds is on. Says which readers of the five large sites, and which job sites for an agent in a browser, to switch off: both groups are on by default. Names the ads in the wrong place of the score check. |
| `accounts` | Answers "May I read your job mail?" and "Create these labels?". With Claude Code, or another agent program that has the tools of a browser extension: answers where the forms are filled, in the browser that the user uses, with its extension, or in a new profile. For a new profile: installs the browser extension of the agent program in the profile of the job browser, and signs in to it. With each other agent program: says if there is time now, and signs in to each portal in the window of the job browser. Setup then tests the port way (`python3 scripts/form_port.py test`), and also when the extension gives no answer: the agent then fills the forms through the debugging port of the job browser. When that test fails, setup records "forms by hand" and goes on. Answers the proposal of the screen "Sending and submitting": the agent submits, ticks a required consent box, makes new accounts with the login helper and sends the email of an application, and the user can switch each of the four off. The screen shows only the switches that do something in this setup. Answers the proposal for the timer of the tracker update. |
| `forms` | Answers eight optional lines, or writes "skip". |
| `trial` | Gives one approval to start. Gives two values of `/usage` before and after, or none. Accepts or changes the limits. |

Setup never asks for these: health, date of birth, nationality, marital status, religion, criminal record, current or past salary. The gender and the disability status have one optional line each on the screen of the forms step, because many forms have a field for them.

After setup, the user takes a new version with `/update` (the file `.claude/commands/update.md`). The daily use is in `docs/daily-use.md`.
