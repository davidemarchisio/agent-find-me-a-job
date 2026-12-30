# The states: what is tested, what is built, what is missing

This file says how far each part of this version is. The table of `README.md`, "What works in this version", has one row for each part with its proof. This file sorts the same parts by their state and adds what is missing.

## The four words

| State | What it means |
|---|---|
| tested | An automatic test of this repo runs the part on invented data. `python3 -B scripts/run_tests.py` runs all tests |
| built, not tested live | The tests run on invented data in the form of the answers of the real service. No request went to the real service |
| built, not tested | The code is there. No run used it with a real account or a real service, or no test ran it on that system |
| missing | The part is not in this version, or the run was never made. Do not expect it |

"tested" means the automatic tests only. No row of this file says that a real user ran the part.

## Missing

### The three full runs

In a full run, an agent with no context acts as an invented person, from a fresh clone to a stopped submission, with a Claude login for that person and with the browser extension.

**The three full runs are missing. They are not "failed": they were never made.** They need a login that only the owner of the build can give.

The agents of the build made three weaker runs, with no Claude login of the test person and with no browser extension. Each weaker run failed one point or more, and no weaker run filled the test form. So the whole path, from a fresh clone to a stopped submission, has the state "built, not tested".

What follows from this:

- No cost figure for a user. `README.md` states none.
- No proof that an agent fills the local test form in the form browser with the extension. The test of the form (`scripts/test_apply_form.py`) uses the page and the answers, with no extension.

### The practice run of setup

A practice run is weaker than a full run: two agents with no login of the invented person make it, one as the system and one as an invented user with a fixed answer script. `practice-run.md` is the procedure. It is a step of each release.

Four practice runs were made on 2026-12-29. The first one found 41 faults, and the second one 16 new ones. Each later run looked at the repairs of the run before it. The third run had three parts: Austria, Germany and Italy.

| | |
|---|---|
| The last run | 2026-12-29 |
| What it did | The fourth run. Italy, a country with a shipped pack, for a warehouse manager in Milan: all nine steps in a real session of Claude Code, to "Setup is finished", in 42 minutes. The search kept 45 ads in its database, gave 6 of them a score, and 2 of them fit |
| The bad news | None of the 2 jobs came from an Italian site of the pack. The search opened a fitting ad of such a site and left it out, because the ad was older than 3 days. That is repaired since, with tests only |
| The 11 rows of the third run for Italy | 6 are gone, 3 were gone in part, 1 was not reached (a pay after tax), and 1 is a list of small points, most of them gone |
| New faults of the product | 7, and a list of small points |
| Repaired after the run | The 7 faults, and the 10 smaller ones that the version 2026-12-29 named as open. Each repair has an automatic test. No practice run has checked these repairs |
| Open faults of the run | 0 |
| Not tested by the run | The mail parts, the form browser and the test form, the timer, the login helper, the job sites that an agent in a browser reads, the readers of the five large job sites, Adzuna, the weekly search, a CV as PDF or DOCX, a user with no CV, a stop in the middle of a step |

The 10 faults that the version 2026-12-29 named as open have a repair now. Each has an automatic test, and no practice run has checked them:

1. A region is "ready" only because of sites with an ad that reached the limit of a job card. Before the first score of a site, its test counts. A site with low scores only stays on.
2. The first search opens up to 10 older ads of a site whose list shows the dates, and keeps an ad whose closing date has not passed. Each later search counts such an ad and does not open it.
3. An ad that can be for people of a protected category only has a flag with its sentence, for Italy and Germany. The phrases are a list: a sentence in other words gets no flag.
4. The flag for a pay below your lowest pay names both amounts.
5. Himalayas and Jobicy get one request for one title. The search for your country stands for the search of the whole world.
6. One read opens the page of an ad one time.
7. The report of a search and the last screen of setup name the command that raises the number of ads of a site: `python3 scripts/setup_sources.py ads PACK ADDRESS NUMBER`.
8. The first screen, the word before each question, the example of an answer and the reason of a dropped ad are in the language of the user. This repair is text for the agent, and the tests read the text only.
9. `python3 scripts/setup_sources.py optional` takes capital and small letters, and a wrong name prints the names that exist.
10. Setup says that the backup folder is saved, with its path. This repair is text for the agent too.

The 7 faults with a repair after the last run. No practice run has checked these repairs:

- Repaired: **the first search showed only the ads of the last 3 days**, and it dropped an older ad that was still open with no message. It looks back 30 days now, and the report counts the ads that are too old.
- Repaired: the search opened ads of an excluded level when the title had another form of the word, such as "addetti" for "addetto".
- Repaired: a job site that leads an address with a town to a second address got two requests for each title.
- Repaired: the test of a source, the scorer and the screen had three different rules for a town beside your town.
- Repaired: a near title of the proposal could be of a lower level, and its removal took other titles and a word of a level away.
- Repaired: a change of the number of ads of a site deleted the test of that site.
- Repaired: a tailored CV could lose a licence of the same field of work. The repair is text for the agent, and the test reads the text only.

What these repairs do not do:

- The first search now opens and scores more ads, up to 10 older ones for one site too. Its cost was not measured, and the size that setup names before the costly steps comes from runs with the short search.
- A level word inside a phrase with another meaning, such as "Quadri elettrici" (electrical panels), names no level. The tools know only the phrases of the field `no_level_phrases` in `regions/ad-words.json` and in your pack. Another phrase can still leave out an ad when you exclude that level. A title that you want wins.
- The tools do not know an irregular form, such as "Kaufmann" and "Kauffrau". The setup text asks the agent to write such forms into the proposal.
- In Germany, the flag for a protected category needs a clear condition. A sentence with "wenn", "falls" or "sofern" gets no flag.
- The second address of a town search is kept only when the local browser reads the list. With the outside reader, each title can still cost two requests.

The third run:

| | Austria | Germany | Italy |
|---|---|---|---|
| The pack | None: setup built it | Shipped | Shipped |
| Time | 76 minutes | 61 minutes | 61 minutes |
| The search | 10 ads, 3 job cards | No search ran: none of the 16 tested sources passed. The readers of the five large job sites were off | 64 ads, 2 kept, both from one feed |
| New rows of faults | 13 | 15 | 11 |

- The third run saw each of the 14 repairs of the second run work in one part or more. Two of them left a rest in the part for Austria: the token numbers of the last screen, and the country of the address. Both got one more repair.
- Each of the 39 rows of the third run got a repair with an automatic test. The fourth run looked at the rows of the part for Italy only. **No practice run has checked the repairs of the parts for Austria and Germany.**
- In Germany, with the readers of the five large job sites off, the pack had no working source for this user. The screen of the sources now names the sites that worked in the last test of the pack, before you switch one off. No repair makes more sites work.
- In the part for Austria, 8 of 16 found sites were left out, to save time. In the part for Germany, 3 of 7 proposed sites were left out. In the part for Italy, a limit of the run gave each site few requests.

Points of the third run that no repair names, and that the fourth run did not judge:

- Some words have no explanation: "plugin", "pack", "batch", "robots.txt", "token" and more.
- The user did not know how to open a path of the form `\\wsl.localhost\...`.
- One site can stand in more than one list of the sources screen.
- New sites are checked one after the other. That took 5 to 6 minutes for each site in Germany.
- The counts of the installs and of the allow rules do not fit the lists above them.
- After the region step, the CV gets a new header, and no screen names the place of the new file.
- The sentence that no page limit holds before the region step is hard to understand.

Designed behaviour, not a fault. This version works in this way by design. One command switches a source off: `python3 scripts/setup_sources.py switch PACK ADDRESS off`. For a reader of the five large job sites it is `python3 scripts/setup_sources.py optional PACK SOURCE READER off`.

- A source whose terms forbid automated reading is on by default. The screen of the sources names such a source first.
- A site whose robots.txt refused the page reader is on by default for an agent in a browser.
- No limit holds for the requests to one site. The second run sent 418 requests, 76 of them to one job site whose terms forbid automated reading. The fourth run sent 217, 29 at most to one site.
- The sources step sends its first requests, also to the large job sites, before it asks you about them. The approval of the costly steps says so, and "show the job sites" shows the list first.

The token measure of setup worked with a real session in the last three runs. The fourth run used 765,726 tokens (input, output and cache writes), with the first search and the trial. The second run, for Austria, is the largest: 2,489,225 tokens by the records of the session. At the list prices of `scripts/run_metrics.py`, those records come to 30 to 38 US dollars, with the text that was read again from the cache (58.5 million tokens). The range comes from the two prices of a cache write. A Claude plan does not charge this sum.

The notice before the two costly steps gives a size for the case of the user. For a country with a shipped pack, it is about 400,000 tokens for the region step and the sources step together: a run for Germany used 393,075, and two runs for Italy used 369,011 and 426,149. The records of the whole run for Germany come to about 11 US dollars at list prices. For a country with no shipped pack, it is about 600,000 to 2 million tokens: two runs for Austria used 604,920 and 1,941,131.

### Parts that are not in this version

| Part | What holds in its place |
|---|---|
| Windows with no WSL | Each command of the computer step stops with a fixed message |
| The search, the CV and the letter in a script other than Latin | A fixed message in the start step. After your "ok", the search and the documents in that script are off |
| The solving of a puzzle that tests for a person | The job card is blocked, and you solve the puzzle in the form browser |
| A reader for a search that needs a form | Such a source gets the state "needs a reader" |
| A labour-law skill for a country other than Germany | None |
| The timer on macOS | The tool stops with a message |
| A photo on a CV | Setup saves your answer. This version puts no photo on a CV by itself |
| A key for the Adzuna reader, and the connector of Indeed | Setup asks for no key and offers no connector. The connector is a way by hand |
| A reader for France Travail | Its website is a source like any other. Its alert emails are read like the others |
| The file `LICENSE` | `README.md` names the licence. The file with its full text is not in the repo yet: `scripts/test_licence.py` skips its check until the file is there |
| A release tool in the repo | The release commit of the build was made by a script outside the repo |
| A copy of a file for OpenCode | OpenCode reads `AGENTS.md` and the skills by itself |

## Built, not tested

No run used these parts with a real account, a real service, or on that system.

| Part | Why |
|---|---|
| The whole path, from a fresh clone to a stopped submission | The three full runs are missing |
| All parts on macOS | The code has the macOS branches. `scripts/test_system.py` runs them with a simulated system |
| Setup: the mail account, and the form browser with the browser extension | The job mail part had one run on a real mailbox, on 2026-12-28. No run had the extension |
| The alert reader (`scripts/job_alerts.py`) | One run on a real mailbox, on 2026-12-28. It read 23 of 24 jobs right, and it changed nothing in the mailbox. The fault of that run, a wrong first job in many alert emails of one large job site, is repaired. No run on a real mailbox has checked the repair: `scripts/test_job_alerts.py` uses invented mail |
| An application by a form of an employer: the agent fills the form in the form browser and submits it (`/apply`) | Nothing went to a real employer. No run of this version filled or submitted a form of an employer |
| The steps of setup other than the browser part, and an application on a page of an employer, by an agent program other than Claude Code | On 2026-12-30, one real session of OpenCode did the browser part of setup and one application with the word `test`, for an invented person: it filled the local test form with both files, and nothing was submitted. No other part ran with it |
| The forms in Firefox on macOS, with the real password manager, or on a page of an employer | On 2026-12-30, one run by hand on Windows with WSL 2, in the Firefox of Windows and in one of Linux, with no window: it filled the local test form, uploaded files and read each value back, and the login helper typed a login of a simulated password manager. The Snap package is refused |
| A new account on a portal with the login helper, with no question for each account | `scripts/test_fill_login.py` uses local pages and a simulated password manager |
| An application by email, which the agent sends (`/apply-email`, `scripts/apply_email.py`) | No run had a real mail account |
| The submission of a form that was left open (`/apply-submit`) | Not tested on a form of an employer |
| The tracker update by mail and calendar (the skill `tracker-update`) | No run had a real mail account |
| The scheduled tracker update (`scripts/tracker_timer.py`) | No run had a real mail account, and no timer ran. Setup does not offer it: `/setup timer` starts it |
| The mail labels and the Spam list (the skill `label-job-emails`, `scripts/list_spam.py`) | No run had a real mail account. Setup does not offer the labels: `/setup-accounts labels` starts them |
| The Google Sheet storage of the tracker (`scripts/tracker_sheet.py`) | `scripts/test_tracker_sheet.py` uses a simulated Sheet |
| Batch applications in Herdr (`scripts/batch_herdr.py`) | Not tested by a user |
| The part "cowork" (`scripts/setup_cowork.py`) | No run with Claude Desktop |

## Built, not tested live

The tests of these parts use invented data in the form of the answers of the real service.

| Part | Tests |
|---|---|
| The search agents in Firefox, version 150 or newer | `scripts/test_firefox_agent.py`. On 2026-12-30, on Windows with WSL 2, two agents at one time read a page of this computer in Firefox, with no window and with a stand-in of the model. One more run read a job site whose terms permit it, and 2 jobs arrived in the search. On Linux, the start, the block of local files and the stop ran. macOS: not tested |
| The limits of a search agent of Claude Code, with a real model | `scripts/test_agent_shell.py`. On 2026-12-30, the real Claude Code ran with a stand-in of the model: of 53 attempts, only the commands of its own browser ran |
| The feed readers and the API readers | `scripts/test_job_sources.py` |
| The Adzuna reader. It is off until one test with a real key | `scripts/test_job_sources.py` |
| The ATS readers | `scripts/test_fetch_ats.py` |
| The employer-page reader and the page reader | `scripts/test_job_employer.py`, `scripts/test_job_fetch.py` |
| The agents in a browser, on by default for the eight job sites of the Germany pack, for the eight of the Italy pack and for XING. No agent read one of these sites in the build | `scripts/test_job_agent_sources.py` |
| The leakage sample in the agents search: on by default, 3 sources a week. No agent read a sample in the build | `scripts/test_job_leakage.py`, `scripts/test_job_agent_sources.py` |
| The run that scores the saved roles again | `scripts/test_job_rescore.py`. No run called a model |
| The login helper with a password manager | `scripts/test_fill_login.py` uses local login pages and a simulated password manager |
| The reader for LinkedIn through the library. Its one live search of 2026-12-26 was refused at the first request | The tests of `optional/restricted-sources/` |
| The two browser readers of the five sites that are off | The tests of `optional/restricted-sources/` |

Some of these parts made live requests in the build: setup tested sources for three countries, the practice runs tested sources for Austria, Germany and Italy, each reader of the five sites made one live search, and setup tested the browser reader for XING one time. The sections "Regions" and "The five sources whose terms forbid automated reading" of `README.md` have the counts of those days. A count of one day is no promise for the next day.

## Tested

An automatic test runs each of these parts on invented data.

| Part | Tests |
|---|---|
| The settings and the paths | `scripts/test_settings.py` |
| The system module, with a simulated system for macOS | `scripts/test_system.py` |
| Setup: the start step, the computer step, the state, the check | `scripts/test_setup_start.py`, `scripts/test_setup_computer.py`, `scripts/test_setup_state.py`, `scripts/test_setup_check.py` |
| Setup: the CV step and the interview | `scripts/test_setup_cv.py`, `scripts/test_setup_interview.py`, `scripts/test_short_check.py` |
| Setup: the region step and the region builder | `scripts/test_setup_pack.py`, `scripts/test_setup_region.py` |
| Setup: the targets and the rules of the user | `scripts/test_setup_targets.py`, `scripts/test_setup_rules.py` |
| Setup: the sources, the status, robots.txt, the rule "a source works" | `scripts/test_setup_sources.py`, `scripts/test_sources.py`, `scripts/test_robots.py`, `scripts/test_source_works.py` |
| Setup in a region with too few sources, and the score check | `scripts/test_setup_limited.py`, `scripts/test_setup_scores.py` |
| Setup: the tool of the form browser. No test starts a browser: a small server of this computer answers as its port does | `scripts/test_setup_browser.py` |
| Setup: the trial tool, the portfolio | `scripts/test_setup_trial.py`, `scripts/test_setup_portfolio.py` |
| The search: the filters, the scores, one job across sources, the pass, the daily and the weekly search, the expiry sweep | `scripts/test_job_flags.py`, `scripts/test_job_scorer.py`, `scripts/test_job_same.py`, `scripts/test_job_pass.py`, `scripts/test_job_run.py`, `scripts/test_job_sweep.py` |
| The search: the state, the levels, the language, the title list, the leakage sample, the applied roles, the outcomes | `scripts/test_job_state.py`, `scripts/test_job_levels.py`, `scripts/test_job_language.py`, `scripts/test_job_aliases.py`, `scripts/test_job_leakage.py`, `scripts/test_job_applied.py`, `scripts/test_job_outcomes.py` |
| The run list | `scripts/test_run_metrics.py` |
| The check for instructions in an ad | `scripts/test_job_guard.py`, `scripts/test_posting_guard.py` |
| The limits | `scripts/test_limits.py` |
| The model call: what a call can see | `scripts/test_model_call.py` |
| The search agents with OpenCode, on Windows with WSL 2 | `scripts/test_job_agent_sources.py`, `scripts/test_agent_shell.py`. One small live search on 2026-12-30, for an invented person: one site whose terms permit it, one job title, 2 jobs arrived in the search, 0.3 million tokens. No other site ran. Linux and macOS: not tested |
| The CV and the letter: the compile and its checks, the checks of one application | `scripts/test_latex_build.py`, `scripts/test_verify_application.py`, `scripts/test_parity_check.py` |
| The documents to attach | `scripts/test_documents.py` |
| An application on the local test form, with no extension | `scripts/test_apply_form.py` |
| The tracker with its CSV file | `scripts/test_tracker.py` |
| The board and its job cards | `scripts/test_board.py`, `scripts/test_job_cards.py` |
| Batch applications with tmux | `scripts/test_batch.py` |
| The session name of an application | `scripts/test_session_title.py` |
| The block on a write of a session to a file of the system | `scripts/test_write_guard.py` |
| The backup of the personal folder: what is in it, what is deleted, each failure. The tests use folders of Linux; one run by hand used a Windows disk, on 2026-12-29. No test used a folder of a cloud service | `scripts/test_backup.py` |
| The scratch copy of the personal folder, and each refusal of its remove | `scripts/test_scratch_copy.py` |
| The port way to fill a form. No automatic test starts a browser: a stand-in takes each command of the browser program. On 2026-12-30, one run by hand on Windows with WSL 2 filled the local test form in the three supported browsers of Windows, with no window: each value and each file was read back, and nothing was submitted | `scripts/test_form_port.py` |
| The interview guide | `scripts/test_interview_guide.py` |
| The emails to recruiters and the contact log | `scripts/test_outreach.py` |
| The labour-law tools, for Germany | `scripts/test_law_deadline.py`, `scripts/test_law_norm.py` |
| The update, and the daily look for a new version. The tests use a remote on the same computer | `scripts/test_update.py` |
| The checks before a commit: the scan, the hooks, the file list, the fixed values, the writes | `scripts/test_scan.py`, `scripts/test_hooks.py`, `scripts/test_lists.py`, `scripts/test_fixed_values.py`, `scripts/test_writes.py`, `scripts/test_ignore.py` |
| The fresh reader | `scripts/test_fresh_reader.py` |
| The texts: the README, the docs, the rule files, the licence, the example persons | `scripts/test_readme.py`, `scripts/test_docs.py`, `scripts/test_rules.py`, `scripts/test_licence.py`, `scripts/test_example.py` |
| All tests in a Linux container, and a fresh clone under an empty home folder | `scripts/container_tests.py` with `scripts/test_container_tests.py`, `scripts/clean_computer.py` with `scripts/test_clean_computer.py` |
| The readers of the five sites, for the Germany pack | The tests of `optional/restricted-sources/`, and one live search for each reader: see `README.md` |
