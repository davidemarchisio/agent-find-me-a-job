# For the developer

This file says how the parts fit, how to build a region pack, how to add a reader, how to run the tests, and what the hooks check. `AGENTS.md` holds the rules for each agent that works in this folder: read it first. `reference.md` lists each tool.

## The folders

| Folder | What it holds |
|---|---|
| `.claude/commands/` | The commands: one text for the agent for each command |
| `.claude/skills/` | The skills: one folder with a file `SKILL.md` for each skill |
| `.claude/agents/` | One agent file. It holds one line that names its skill file, so that each agent program reads the same text |
| `scripts/` | The tools and their tests. Each tool has a head that says what it does |
| `regions/` | The shared data of the region packs |
| `latex/` | The styles and the templates of the CV, the letter and the portfolio |
| `examples/` | Invented people. `examples/person-de/` has the shape of the personal folder |
| `optional/restricted-sources/` | The readers of the five sites. The base install works with this folder deleted |
| `.githooks/` | The three hooks |
| `my/` | The personal folder of the user. Git ignores it. No shared file holds a value of it |

## How the parts fit

A command or a skill is a text. It tells the agent which tool to run, in which order, and where to stop. A tool is a script. Each part that must not depend on an agent is in a tool: a save, a limit, a refusal, a count, a check.

### The settings and the paths

`scripts/settings.py` is the only reader and the only writer of the settings, and the only place that knows a path.

- The settings files are `my/profile.json`, `my/computer.json` and `my/setup-state.json`. A region pack has `region.json` and `sources.json` in `my/region/<pack>/`.
- A tool asks `settings.path(name)` for a place and `settings.get(key)` for a value. No tool builds a path of the personal folder by itself.
- The variable `AFMAJ_MY` names the personal folder. The default is `my/` in the repo. Each test sets it to a folder of its own.
- The default block of the file holds the values that belong to no user: the model names, the loop sizes, the start values of the limits.
- A value of one computer (a path, a port, a device ID, a browser) is in `my/computer.json`. `scripts/test_fixed_values.py` fails on such a value in a shared file.

### Setup

`.claude/commands/setup.md` holds the nine steps. The step `forms` saves its answers with `scripts/settings.py`. Each other step has a tool: `scripts/setup_start.py`, `scripts/setup_computer.py`, `scripts/setup_cv.py` with `scripts/setup_interview.py`, `scripts/setup_pack.py` or `scripts/setup_region.py`, `scripts/setup_targets.py` with `scripts/setup_rules.py`, `scripts/setup_sources.py` with `scripts/setup_limited.py` and `scripts/setup_scores.py`, `scripts/setup_browser.py`, and `scripts/setup_trial.py`.

- `scripts/setup_state.py` gives the state of each step. The state comes from the files of the personal folder. The state file holds what they cannot show: a step set to "later", a step that must repeat, the days of the approvals and the accepts, and the values of the trial.
- Each part is recorded as a commit in the repo of the personal folder. So a later part can tell if the user edited a file.
- `scripts/setup_check.py` tests everything and changes nothing.

### The search

`scripts/job_run.py` runs one search:

1. It reads the applied roles from the tracker and the board (`scripts/job_applied.py`).
2. It collects the sources: the leads by hand, then `search_sources` of `scripts/job_sources.py` (the feed and API readers of that file, the ATS readers of `scripts/fetch_ats.py`, the employer-page reader of `scripts/job_employer.py`, the readers of the optional folder), then the alert reader of `scripts/job_alerts.py`.
3. It runs one pass (`scripts/job_pass.py`): take the leads in, read the page of a lead with no ad text (`scripts/job_fetch.py`), check each ad for instructions (`scripts/job_guard.py`), score each waiting role (`scripts/job_scorer.py`), rank the open roles.
4. It makes and orders the job cards (`scripts/job_cards.py`).
5. It writes the log of the search and rebuilds the run list (`scripts/run_metrics.py`).

- The filters that need no model are in `scripts/job_flags.py`. Each one reads its values from the settings: no place, no word and no amount is in code.
- The state of the search is one SQLite file (`scripts/job_state.py`): one row for each employer, title and place. `scripts/job_same.py` groups the rows into jobs, and each caller groups through it.
- The weekly search starts the agents search in its own process (`scripts/job_agent_sources.py`): one agent in a browser for each source with the reader type `browser`, each with its own browser (`scripts/browser.sh`). A source of a shared pack with `"default": true` is on by default for it: `scripts/setup_sources.py start` writes the switch. The agents search reads the leakage sample last (`scripts/job_leakage.py`), and the report of the sample is the field `leakage` of its log.
- A search writes the state file only while it holds the lock file in the folder of the runs.

### The readers and the check before each request

Three checks stand before a request to a job source: the first and the third for each reader, the second for the page reader. No reader goes around them.

1. **The status.** `scripts/sources.py` is the one place that decides if a reader may open a host. A reader of a list (a feed, an API, an employer board, a list page, an agent in a browser) asks `may_open(items, url, reader)` first. The page reader asks `page_open(items, url)` for the page of one job: the ad page of a lead and the page of a role in the weekly check are read on each host, also when the source of that host is off or has a status for another reader type only. A host of one of the five sites and a host that is blocked for pages stay closed there. The file holds the one list of hosts that are not read, and the names of the five sites (`RESTRICTED`). No other file holds a list of hosts.
2. **robots.txt.** The page reader asks `permitted()` of `scripts/robots.py` before each page: a list page, an ad page, the page of a role. One group of the file counts: the group for the name of the tool when the file has one, else the group for all agents. A status from 400 to 499 that is not 401 or 403 says that the host has no robots.txt. The readers of the feeds, the job APIs and the employer boards open an address with `fetch(url, robots.INTERFACE)`: robots.txt is not asked for an interface that a service makes for programs, and the log of the run says so. The same file sets the one client name of each request. With the switch of the user for the reader type pages of a source, the robots.txt of the host of that source is not asked.
3. **The block.** A 401, a 403 or a 429 is a block of that one request. One more try comes first for a plain request that got an error: a status of 400 or more that is not 404 or 410, or no answer. The reader waits 3 seconds and asks the same address one more time with the same client name (`again` in `scripts/job_fetch.py`). A block that the second request got too fails that one page, that one employer board or that one feed. The reader stops no host: the next page, the next board and the next feed are asked, also on the same host. The page reader gives the status of a refused page back to its caller, and it does not follow a redirect to a login page.

More rules of the readers:

- The page reader (`scripts/job_fetch.py`) opens only http and https, and only a host of the public network. A redirect goes through the same checks.
- When the variable `AFMAJ_FETCH_LOG` names a file, each address that a reader asks for gets one line there, with its robots.txt result. A search sets it to the file `fetch.jsonl` of its folder.
- A reader uses no login and no cookie.

### The model calls

`scripts/model_call.py` is the one place that starts a model call. It starts the program of Claude Code with no settings, no project file, no skill, no hook, no saved session and no memory, with few environment values and with no tool but the ones that the caller names. The API key and the login tokens are never passed. Each call that waits for its answer writes one line to the token record, `model-calls.jsonl` in the logs folder. A search agent in a browser is started and not waited for: its tokens are in the file `agent_tokens.jsonl` of the folder of its search.

The callers: the scorer, the title list (`scripts/job_aliases.py`), the alert reader, the search agents, and the scheduled tracker update (`scripts/tracker_timer.py`). Two of them get tools. A search agent gets the shell tool for the commands of its own browser only (`scripts/job_agent_sources.py`). The scheduled tracker update gets four tools that only read the mail and the calendar, and it is the one caller that gets the settings file of the home folder.

The scorer gets the scoring rules and three facts of the profile, never the CV. Its answer is parsed and never trusted: `verify()` of `scripts/job_pass.py` checks the form of each answer.

### One application

`.claude/commands/apply.md` holds the steps, from the ad to the sent application. Its tools: `scripts/job_cards.py`, the command of the page reader (`scripts/job_fetch.py`), `scripts/limits.py`, `scripts/job_applied.py`, `scripts/apply_form.py`, `scripts/form_browser.sh`, the login helper `scripts/fill_login.js`, `scripts/documents.py`, `scripts/tracker.py` and `scripts/board.py`. The email of an application is the file `.claude/commands/apply-email.md` with `scripts/apply_email.py`. Four values of the profile switch a part off: `profile.apply.submit`, `profile.apply.consent`, `profile.apply.accounts` and `profile.email.send`. The documents come from the skill `application-tailor`; for a senior role the skill `positioning` runs before it, and the letter is written with the skill `writing-process:cover-letter` when the plugin is installed. It compiles with `scripts/latex_build.py`, and the verifier runs `scripts/verify_application.py`.

- The limits of a CV and a letter are values of the region file, never of a skill or a script.
- `scripts/latex_build.py` gives LaTeX three places to search: the folder of the file, the personal folder, and `latex/`.

### The tracker and the board

- `scripts/tracker.py` is the tracker. Its storage is behind four actions: read, add, change and lists. The default is a CSV file. `scripts/tracker_sheet.py` is the second storage.
- A script outside the tracker reads the rows only with its function `rows()`. `scripts/limits.py` also uses `applied_on()`, which reads the date of one row.
- `scripts/board.py` is the launcher of the board, `scripts/board.js` with its page `scripts/board.html`. The launcher gives the board file and the actor, and it is the one place that knows the title of a job card.

## A region pack

A pack is a folder of `regions/` with one or two files:

- `region.json`: the conventions. Fields that a script reads: `countries` (the country codes that the pack is for), `country_names`, `paper`, `date_format`, `week_start`, `latex_language`, `section_order`, `page_limits`, `documents`, the word lists (`posted_words`, `closed_words`, the words for no pay, the login words, the city names) and the phrase lists (`avoid_phrases`, `gap_phrases`, `offer_phrases`). The block `rules` holds one rule for each topic: its text, its links and its state, "confirmed" or "not confirmed".
- `sources.json`: the job sources, and the state of the region of the last test. `regions/de/` and `regions/uk/` have one.

Four more files of `regions/` hold shipped data for each pack: `regions/default-rules.json` (the careful default and the value names of each topic), and the word lists `regions/ad-words.json`, `regions/language-words.json` and `regions/login-words.json`.

Setup copies a shipped pack to `my/region/<pack>/` one time. Each change of the user is saved in the copy. No command writes into `regions/`.

### Build a new pack

The region builder makes a pack for a country with no shipped pack. It makes the pack in the personal folder of the one who runs it. To ship a pack, build it for an invented person and copy the result to `regions/`.

1. Make a scratch copy of an example person, and name it with `AFMAJ_MY`. Set the country of the person.
2. `python3 scripts/setup_region.py pack XX` names the pack. For a new country, the pack gets the code of the country as its name.
3. Follow `.claude/commands/setup-region.md`. The agent finds the pages and writes the text of each rule. The tool reads each page (`fetch`), keeps the record, sets the state of each rule (`rule`), and saves after each rule.
4. A rule needs links of two hosts to be "confirmed". If not, the tool saves the careful default of the topic.
5. `python3 scripts/setup_region.py end PACK` gives each topic with no rule its careful default, and saves the values that the scripts need.
6. For the sources, follow the sources step of `.claude/commands/setup.md` with `python3 scripts/setup_sources.py start PACK`.
7. Copy `region.json`, and `sources.json` when it holds sources that work, to `regions/<pack>/`. Add each new file to the approved list. A pack file holds no value of a person.
8. Run the tests. `scripts/test_setup_pack.py` and `scripts/test_setup_region.py` test the two tools of the region step.

The topics of a pack are those of `regions/de/region.json`, the pack that was written by hand.

## Add a reader

First ask: does the source need new code? Most sources need none.

### A source with no new code

A new source is a new entry of a sources file. `scripts/sources.py` holds the form of an entry. The reader is chosen by one field:

| Field of the entry | Reader | The form is in |
|---|---|---|
| `feed`, with `kind` `json`, `rss` or `adzuna` | The feed and API reader | `scripts/job_sources.py` |
| `ats` and `name` | The ATS reader, for one of the systems that the file knows | `scripts/fetch_ats.py` |
| `page`, with `kind` `list`, `sitemap` or `json` | The employer-page reader | `scripts/job_employer.py` |
| the reader type `browser` | An agent in a browser | `scripts/job_agent_sources.py` |

A source of the reader type `api` or `pages` with none of the three fields gets the state "needs a reader".

### A new ATS, or a new kind of feed

1. Write a parse function in the file of the reader: `parse_<name>` in `scripts/fetch_ats.py`, or in `scripts/job_sources.py`. It gets the text of the answer and returns the jobs.
2. Add the name to the function `fetch` of that file. For an ATS, add it also to the list `ATS`. No ATS has a switch of its own: each board has the status and the switch of its entry.
3. Make no request by yourself: the function gets `http`, and the caller opens each address through `scripts/robots.py` after the check of `scripts/sources.py`.
4. Write the tests on invented data in the form of the answers of the real service: `scripts/test_fetch_ats.py`, `scripts/test_job_sources.py`.
5. A kind that never ran against the real service stays in the list `UNTESTED` of `scripts/job_sources.py`: it is off until one live test.
6. Put no host, no employer and no country value into the code: they are values of an entry.

### A reader for one of the five sites

Such a reader is a file of `optional/restricted-sources/`. The base install imports no code of that folder: the search runs the file as a command.

1. The file has the name of the source, as `RESTRICTED` of `scripts/sources.py` holds it. It has two commands: `search PACK DAYS` prints one status line as JSON, then one JSON line for each lead. `page URL` prints the status and the text of one job page, and ends with exit 3 after a block or a refusal.
2. Each request goes through one door of `optional/restricted-sources/conditions.py`. The eight conditions are code there: no login, a refusal counts for its one request and has no way around it, no proxy, a least wait between two requests, own use only, the status stays true, an honest client name, no contact data behind a puzzle.
3. Add one file to `optional/restricted-sources/entries/`: the source entry that setup writes into the sources file of the user. `"default": true` makes the reader on by default.
4. Add the fixed text of the source to `optional/restricted-sources/texts.json`. Setup shows it with the reader.
5. Write the tests in the same folder, on invented data. `scripts/run_tests.py` runs them when the folder is there.
6. `optional/restricted-sources/README.md` holds the rules of the folder and the state of each reader.

The scan refuses the reader strings of these sites in each file outside that folder: `scripts/scan-exceptions.json` holds them.

## The tests

```
python3 -B scripts/run_tests.py
```

It runs each file `test_*.py` of `scripts/`, then of each folder of `optional/` that is there. Exit 0: each test passed. One file alone: `python3 -B scripts/test_limits.py`.

- Most tools have a test file with their name: `scripts/tracker.py` has `scripts/test_tracker.py`. The head of many tools names its test.
- The tests run on invented data: the example persons of `examples/`, and answers in the form of the real services. No test makes a request to a job source.
- Run Python with `-B`, or remove each cache folder that a run made. An untracked cache folder in `scripts/` fails `scripts/test_fixed_values.py`.
- `python3 scripts/container_tests.py` runs all tests (`scripts/run_tests.py`: those of `scripts/` and of each folder of `optional/`) in the Linux container of `scripts/Containerfile`, with no network. Only a committed change is in the container.
- `python3 scripts/clean_computer.py` clones the repo under an empty home folder, runs the setup commands that need no agent for the example person, then the check of setup and all tests.

Tests that keep the texts true:

| Test | What it keeps |
|---|---|
| `scripts/test_readme.py` | The table of states of `README.md`, the sentences that it must hold |
| `scripts/test_docs.py` | The docs: each tool, command and skill is named, and each named file is there |
| `scripts/test_rules.py` | The texts of the commands, the skills and the agents |
| `scripts/test_fixed_values.py` | No shared file holds a fixed path, a user name, a port, a device ID or a browser name |
| `scripts/test_writes.py` | A command writes only to the named places of `scripts/write-places.json` |
| `scripts/test_licence.py` | The third-party notices and the two permissions of the README |
| `scripts/test_example.py` | The example persons |

## The hooks and the privacy check

The hooks are in `.githooks/`. `python3 scripts/setup_computer.py hooks` turns them on for this clone. Never bypass a hook.

| Hook | What it runs |
|---|---|
| `.githooks/pre-commit` | The file check and the scan, on the git index |
| `.githooks/commit-msg` | It refuses a co-author trailer of an agent and a session link. Then the scan of the message, the author, the committer and the branch name |
| `.githooks/pre-push` | The file check and the scan on each commit that the push sends, then all tests |

**The file check** (`scripts/check_files.py`) reads git objects, never the working folder. It refuses each file of the personal folder, each symlink, each nested repo entry, each file that is not on the approved list, each file type that it does not name, and each binary file. So each new file gets one line in `scripts/approved-files.txt`: the kind (new, rewritten or copied), one tab, the path.

**The scan** (`scripts/scan.py`) has three kinds of check:

- **The private search list**, when a local git setting names it. The list is a file of the owner of a clone, outside the repo. A string is compared after folding: case, spaces, punctuation and accents are removed. This check has no exception. Never print the path of the list or a value of it, and never write one into a file, a commit or a note.
- **The reader strings** of the five sites. They are in `scripts/scan-exceptions.json`, and only the excused files hold them.
- **Patterns.** Each email, phone number, domain, company and person name must be in `examples/invented-values.json` or in `scripts/public-names.json`. A task number, a label ID and a long mixed token are refused.

The output of the scan never holds a value. A finding names the file, the line when it is known, and the kind.

When the scan refuses a common word of your text, change your wording.

**The fresh reader** (`scripts/fresh_reader.py`) is for a file that was rewritten from another repo. An agent with no context reads a small group of files and reports each trace of a person. The run counts only when each planted hint is found.

## The release

A version is one release commit, and its name is its date. `CHANGELOG.md` has one entry for each version, with the date, the changes and the line "What you must do". The newest version is first. `scripts/setup_check.py` prints the newest date as the version, and `/update` takes a new version with one pull.

The release tool is not a file of this repo. In the build of this version, a script outside the repo made the release commit from a commit that passed the checks. So this repo holds no command for a release: see `states.md`.

## Third-party code

`THIRD-PARTY.md` names each copied file and holds its notice. A copied file has the kind "copied" in the approved list, and a notice line in its first three lines. `scripts/test_licence.py` tests both. A library that is installed and not copied has its notice in `optional/restricted-sources/THIRD-PARTY.md`.

## The language of the texts

Each text for the user and for an agent uses short sentences and one word for one thing. `GLOSSARY.md` holds the words. Use the word in bold, and not a word of its line "Not".
