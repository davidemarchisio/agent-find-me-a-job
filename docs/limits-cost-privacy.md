# Limits, cost and your data

This file is for the user. It says what stops work, what the system costs, where your data is, and what leaves your computer.

## The four limits

The limits are four values of your profile. Two stop work, and two only warn.

```
python3 scripts/limits.py status
```

| Limit | Field of the profile | Start value | What it does |
|---|---|---|---|
| The applications of one week | `profile.limits.applications_week` | 5 | It stops work. The application command asks before it starts work on one application |
| The tokens of the agents in one week | `profile.limits.agents_week_tokens` | 60 million | It stops work. The agents search with its leakage sample and the agent steps of setup count against it. The value holds 12 agents, each up to its ceiling: the 9 job sites of the Germany pack and the 3 sources of the sample |
| The tokens of one search by scripts | `profile.limits.daily_search_tokens` | 4 million | It only warns. The search prints the warning and keeps it in its log |
| The tokens of all searches of one week | `profile.limits.week_tokens` | 90 million | It only warns. The run list shows it |

- The count of applications is the number of rows of the tracker with a date in the week, in each stage. A row that is prepared and not sent counts, because its documents are made.
- The value 0: a limit that stops work permits nothing, and a limit that warns gives no warning.
- The first search of a new user is not held to the value of one search.
- One run is held to the value of one search: the run that scores the saved roles again stops when its tokens reach it.
- The week starts on the day that your region pack names. With no such day it starts on Monday.

Two commands ask a limit. Exit 0: the work may go on. Exit 3: the limit is reached.

```
python3 scripts/limits.py application
python3 scripts/limits.py agents
```

Change a limit with the name of its field:

```
python3 scripts/settings.py set profile.limits.applications_week NUMBER
```

Other values that bound work, in the computer file: one search agent stops at 5 million tokens (`computer.loops.agent_ceiling_tokens`), and the sources step of setup checks at most 20 candidates (`computer.loops.source_candidates`).

## What the system costs

This version states no cost figure for a user. The section "What it costs" of `README.md` says why. What is known with no figure:

- Each step uses the tokens of your Claude plan. The system works with a plan, not with an API key: with a key, each search and each application is paid at API prices, and the limits of this system do not count that cost.
- Applications are the main cost, not the search.
- The cost grows with the number of sources and of ads.
- When you reach the limit of your Claude plan, the session ends with no warning. Your work is saved after each part.
- When usage credits are on in your account, work goes on at API prices. Check this before you start many applications.

Where you see what was used:

- The trial of setup shows the tokens of setup, of one search and of one application, and the share of your plan that you read with `/usage`.
- `my/search/runs/runs.md` is the run list: one row for each search with its tokens, then the tokens of each week against the week limit, then one row for each source of each search.
- `my/logs/model-calls.jsonl` is the token record: one line for each model call of a script. The tokens of the search agents in a browser are in the file `agent_tokens.jsonl` of the folder of their search.

The costly parts, and what holds them:

| Part | What holds it |
|---|---|
| The region step and the sources step of setup | The limit of the agents. At the limit: save and stop |
| The agents search (agents in a browser) | The limit of the agents, and the ceiling of one agent |
| The leakage sample | On with 3 sources a week: 3 more agents in each agents search. The limit of the agents holds it. `python3 scripts/settings.py set profile.search.leakage_sample 0` turns it off |
| One application | The limit of applications of the week |
| The timer | Off until you turn it on |

## The personal folder

`my/` is your personal folder. Each value of yours is there, and only there. Git ignores it, and it has a git repo of its own, so that no command of the outer repo takes a file of it. The hook before a commit refuses each file of `my/`.

| Place | What it holds |
|---|---|
| `my/profile.json` | The profile: your contact data, your targets, your limits and your preferences |
| `my/computer.json` | The values of this computer: the system, the programs, the browsers, the ports |
| `my/setup-state.json` | The marks of setup: a step set to "later", a step that must repeat |
| `my/rules.md` | Your own rules. Each agent reads them last |
| `my/facts.md` | The confirmed facts of your career, each with its origin |
| `my/sections/` | The career, as the sections of the CV. It is the master |
| `my/identity.tex` | Your contact data for LaTeX. It is made from the profile: never edit it |
| `my/cv.tex` | The CV that setup makes. Its PDF is beside it |
| `my/documents/` | Your CV file, your certificates and your references, with the document list |
| `my/applications/` | One folder for each application: the ad, the CV, the letter |
| `my/region/<pack>/` | Your region pack: the conventions and the sources |
| `my/search/` | The leads by hand, the open processes, the title list, the scoring rules, the state of the search and the folder of the runs |
| `my/tracker.csv` | The tracker |
| `my/board.json` | The board |
| `my/contact-log.csv` and `my/outreach/` | The contact log and the emails to recruiters |
| `my/logs/` | The logs |
| `my/legal/` | The cases of the labour-law skill |
| `my/portfolio/` and `my/cowork/` | The two optional parts of setup |

`scripts/settings.py` is the only place that knows a path. The variable `AFMAJ_MY` names another personal folder: the default is `my/` in the repo.

The secrets are not in `my/` and not in the repo. A key or a login file of yours is in the folder `.config/agent-find-me-a-job` of your home folder, and you write it there yourself. A password, a key or a token never goes into the chat.

The places outside `my/` where the system writes are named in `scripts/write-places.json`: the local settings of Claude Code in this folder, the local git settings, the Python environment, the Node.js packages, and the caches of the installed tools in your home folder.

Make a backup of `my/`. The computer step of setup asks for a backup folder outside the repo. A folder of a cloud service stores your CV and your applications at that service.

## What leaves your computer

A value of yours leaves your computer in two cases only: in an application that you approved, and in a model call of the system.

| What | Where it goes | When |
|---|---|---|
| The text of your CV, of your profile and of each ad | The model provider | In each model call |
| Your scoring rules and three facts of your profile (home, languages, pay floor) | The model provider | In each call of the scorer. The scorer never gets the CV |
| A request for a page or a feed | The job source | When a reader reads a source that is on. The request carries one client name, no login and no cookie |
| The address of each page of one source | The outside reader, a service of another company | Only when you switched it on for that source |
| An application | The employer | Only after your yes for that one submission |
| An email | The address of the ad | Only when you switched sending on, and after your yes to that one email |
| The PDF files of your applications | A folder that you named | Only when you turned on the copy hook of the part "cowork" |
| A read request to your mailbox and your calendar | Your mail service | Only after your yes to "May I read your job mail?" |

What stays on your computer but outside `my/`:

- **The session logs of Claude Code** hold the text of your CV and of the ads. They are in the home folder. A backup or a copy of the home folder holds them too.
- The profile of the form browser, with the sessions of the portals that you signed in to.

## What a model call can see

A model call of a script goes through `scripts/model_call.py`. It runs filtered:

- no settings, no project file, no skill, no hook, no saved session, no memory;
- no tool, but the ones that the caller names;
- few environment values;
- never your API key or a login token.

An ad, a web page and an email are untrusted text. A sentence in them that tells an agent what to do is never followed. `scripts/job_guard.py` removes hidden text from an ad and flags each line that reads as an instruction.

Two callers name tools. A search agent in a browser gets the shell tool for the commands of its own browser only. The scheduled tracker update gets four tools that only read the mail and the calendar, and the settings file of your home folder, because the mail connection loads only with it: this is the one exception to "no settings". So a hook or a plugin of that file runs too.

## When you report a fault

Never send the folder or a run log. Send the output of `/setup check` and your own words. That output holds field names only and no value of yours.
