# Install and first setup

This file is for the user. It says what you need, how you get the system, and what each step of setup does. The words of the system are in `GLOSSARY.md`.

An agent program has a file of its own: [Install and setup, for an agent](../INSTALL-FOR-AGENTS.md). Give that file and the link of the repo to an LLM with a shell, and it does the checks, the clone and the setup with you. It asks you at each place that needs you.

## What you need

- **Claude Code, with a Claude plan.** Each model call of a script goes through Claude Code. Setup checks the kind of login first: with an API key it stops.
- **One of these systems.** The file `states.md` of this folder says what was tested on each.
  - Windows with WSL 2: the tests of the build ran here.
  - Linux: each part that needs no desktop browser was tested in a container.
  - macOS: built, not tested.
  - Windows with no WSL: not supported. Each command of the computer step stops there.
- **A CV file**, as a PDF, a DOCX or text. With no CV file, setup makes a CV from an interview.
- **A language written in Latin letters.** The search, the CV and the letter work only for such a language.

You do not install the other programs before setup. The computer step finds what is missing and shows you the install lines. The list of the programs is `scripts/dependencies.json`: git, jq, pandoc, the PDF tools, Ghostscript, curl, tmux, Node.js, Python with a virtual environment, LaTeX, the local page reader and the browser tool of the search agents.

## Get the system

1. Clone the repo with the link that you got. This version is a private share and has no public address.
2. Open the folder of the repo in Claude Code.
3. Type `/setup`.

Never share the folder after this: it holds `my/`, your personal folder. A person who wants the system gets the link of the repo.

## How setup works

Setup has nine steps, in this order: `start`, `computer`, `cv`, `region`, `targets`, `sources`, `accounts`, `forms`, `trial`.

- Setup saves after each part of a step. A stop, a closed session or a usage limit of your plan loses nothing.
- `/setup` with no word continues where it stopped, and it says first what was kept.
- `/setup` with the name of a step runs that step again, also when it is done. When an answer changes, setup names the steps that repeat.
- Each proposal takes one of three replies: ok, change, later. "later" makes the step open, and setup goes on.
- The state of a step on the screen is one of: "not started", "started", "done", "open", "repeat needed".
- Four good places to stop: after the computer step, after the CV compiles, after the sources are saved, before the trial.

`/setup check` tests everything and changes nothing. Its output holds names of fields, steps, packs and commands, and counts. It holds no value of yours, so you can send it to another person when you report a fault. The command behind it is:

```
python3 scripts/setup_check.py
```

Exit 1 means that a test failed. An open point gives no exit code.

## The nine steps

### 1. start

For: the country, the CV file and the guard of the personal folder. Short, two questions.

- Setup makes `my/` with a git repo of its own. With this repo, no git command of the outer folder takes a file of `my/`.
- It finds the system and saves it.
- It asks: "Where do you want to work?" and for the CV file. It copies the CV file to `my/documents/`.
- It finds the script of the CV and of the main language of job ads in your country. When one of them is not Latin, it shows a fixed message: see `when-a-step-fails.md`.

### 2. computer

For: the programs that the system needs. Long when LaTeX is not installed. You give two approvals.

- **Approval 1** is one admin line. Setup shows it, and you run it in a terminal of your own. Setup never runs a command with admin rights. With no admin rights, say so: LaTeX is then installed for you only.
- **Approval 2** is one list of installs for you only: the local page reader, its browser, the browser tool of the search agents.
- Setup turns on the three hooks of the repo. The hook before a commit refuses a file of `my/`.
- Setup shows the allow rules by purpose and writes them only after your yes. They let Claude Code run the commands of this system with no question for each one. The list never holds these acts: send, submit, make an account, install, push. Claude Code asks before each of those, unless the session runs in the automatic permission mode, as each session of a batch does. `/setup permissions off` removes the rules.
- Setup asks for a backup folder outside the repo. "none" is a valid answer.
- The step is done when a test PDF compiles in the language of your CV, a search browser starts on a local page, the hooks are on, and your answer about the backup folder is saved.

### 3. cv

For: the profile and the CV. Long. You answer the flagged facts and read the CV one time.

- Setup reads the CV one time. It writes each fact in the words of your CV, and it adds nothing.
- Sensitive data on the old CV is listed and not saved, unless you say a clear yes: gender, disability status, health, date of birth, nationality, marital status, religion, criminal record, current or past salary.
- You approve the contact data and the languages on one screen.
- You answer only the flagged facts: a fact that is unclear, a fact that setup concluded, and a line with no number. You can skip the missing numbers.
- Setup writes `my/facts.md`, the files of `my/sections/` and `my/cv.tex`, and it compiles the CV. You read `my/cv.pdf` and accept it. A short CV is normal: setup never adds content to fill a page.
- You put certificates and references into `my/documents/`. You approve the label of each file: a wrong label sends the wrong file to an employer.
- With no CV file, the interview asks 7 fixed questions and 2 for each job. Each question can be "later".

### 4. region

For: the rules and the tone of applications in your country. Long: it is agent work with a token limit.

- One approval comes before the research, because this is the first costly step. From here on the limits hold, also for setup itself.
- When a folder of `regions/` names your country, setup copies that pack to `my/region/<pack>/`. Each change that you make is saved in your copy.
- When no pack is shipped for your country, setup builds one on your computer: it reads how people apply, on the pages of the employment service, of universities and of employers. Each rule keeps the links of the pages that were read.
- You see the weak rules first: those with one source or none. You accept the rules, or you change them.
- You read one sample letter and say if the tone is right.

### 5. targets

For: the job titles that the search looks for, and your own rules. Short, four questions.

- Setup proposes the titles from your CV. You accept them or change them.
- It asks which work you want more of and which you want no more.
- It asks for the lowest pay that you take. You can skip it. Ads that state less are dropped, and ads that state no pay are kept.
- It writes the first scoring rules to `my/search/scoring-rules.md`. Without scoring rules no job is scored.
- It makes `my/rules.md` and asks one time for your rules. Each agent reads this file last.

### 6. sources

For: the job sources of the region, each with its terms and a test. Long: it is agent work with a token limit.

- Setup finds candidates, reads their terms and their robots.txt, and saves each source with its status: allowed, unclear, forbidden or blocked.
- It tests each source that is on, and it saves the state of the region: ready, limited or by hand only. The file `sources-and-regions.md` says what these words mean.
- Each source that setup finds is on by default, and its status stays as its terms say. You see the sources in four groups: on, your choice, off, blocked. You can switch each source off: it is then in the group "your choice".
- You see the readers of the five large job sites with their texts. They are on by default, and you can switch each off. The job sites of the pack that an agent in a browser reads are on by default too: for Germany these are eight sites, such as StepStone and Interamt. An employer whose career site no script can read is saved for an agent in a browser in the same way.
- Last comes the score check: you see 10 real scored ads as a ranked list, and you name the ads in the wrong place. It has 2 rounds at most.
- A limit, a region with too few sources and an open score check never stop setup.

### 7. accounts

For: the mail of the job search and the form browser. Short. On the screen, setup calls the form browser "the job browser".

- Setup asks "May I read your job mail?". With a yes it finds the senders of job alert emails and makes a read test. With a no, no mail is read.
- After a yes it asks "Create these labels?" for the three mail labels.
- It finds a supported browser, gives it a profile of its own and a free port, and saves them in `my/computer.json`.
- You install the browser extension of Claude Code in that profile by hand, and you sign in to it. Setup never reads, types or copies a password.
- When the extension gives no answer, setup records "forms by hand" and goes on. `/setup browser` tries again at any time.
- Setup shows one screen about sending and submitting, one time. Four parts of an application are on: the agent submits the filled form, it ticks a required box of a data and privacy policy, it makes a new account on a portal with the login helper, and it sends the email of an application. You answer "ok", or you switch each part off. The agent solves no captcha, with each answer.
- On Linux and WSL, and after your yes to the job mail, setup offers the timer of the tracker update, with "on" as the proposal: one run each week. You answer ok, another time, or later.

### 8. forms

For: the answers that many forms ask for. One optional screen.

- The seven lines: the salary that you expect, the earliest start, if you move for a job, if you agree to a background check, how much you travel, and what the agent chooses in the fields "gender" and "disability status" of a form. For the last two, "prefer not to say" is an answer.
- "skip" is a valid answer. An empty answer stays empty: the application then leaves that field empty, and for a field that the form requires it blocks the job card with that one question.

### 9. trial

For: one small search and one application on a local test form, stopped before submission. Long: it is the first full cost.

- One approval starts it. The trial opens no real form, makes no account, and sends and submits nothing.
- Setup asks you for two values of `/usage` before and after, because no script can read the share of your plan.
- The last screen shows the tokens of the trial, the limits, each open point and the next commands. You accept the limits or change them.

## Parts that run alone

| What you type | What it does |
|---|---|
| `/setup check` | Tests everything and changes nothing |
| `/setup browser` | The form browser parts of the accounts step |
| `/setup permissions` | Shows the allow rules and writes them after your yes |
| `/setup permissions off` | Removes the allow rules of this system |
| `/setup-accounts mail` | The question about the job mail, the senders and the read test |
| `/setup-accounts labels` | The three mail labels |
| `/setup timer` | The timer of the tracker update, which the accounts step offers. `/setup timer off` removes it. Linux and WSL only. State: built, not tested |

## Optional parts

Setup offers them after the trial. They are never in the main order.

| What you type | What it does | State |
|---|---|---|
| `/setup portfolio` | Makes `my/portfolio/` from the templates of `latex/`, one page for each project | tested |
| `/setup cowork` | A tracker skill for Claude Desktop, and a hook that copies the PDF files of your applications to a folder that you name | built, not tested |

## What setup never asks

- **Never in setup:** health, date of birth, nationality, marital status, religion, criminal record, current or past salary. When a form requires one of them, the job card is blocked with that one question, and your answer is saved for the later forms.
- **One optional line each, on the screen of the forms step:** the gender and the disability status.
- **Never in the chat:** a password, an API key or a login code. You type a password into the page, and you write a key into a file that only you can read.
- **A clear yes each time:** an install, the allow rules, the reading of your mail, a label in your mailbox, the timer.
- **One answer in setup, and then no question for each time:** a submitted form, a required box of a data and privacy policy, a new account on a portal with the login helper, the email of an application.

## After setup

- Take a new version with `/update`. `CHANGELOG.md` has one entry for each version, with the line "What you must do".
- The daily use is in `daily-use.md`.
