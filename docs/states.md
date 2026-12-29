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

A practice run is weaker than a full run: two agents with no login of the invented person make it, one as the system and one as an invented user with a fixed answer script, on a scratch copy of the personal folder. `practice-run.md` is the procedure. It is a step of each release.

Two practice runs were made on 2026-12-29. The first one found 41 faults, and 38 of them got a repair. The second one checked the repairs.

| | |
|---|---|
| The last run | 2026-12-29 |
| What it did | Austria, a country with no shipped pack: all nine steps in a real session of Claude Code, to "Setup is finished", in 1 hour and 17 minutes. The search took in 24 ads and made 4 job cards. The browser part was put off, so the trial filled no form |
| The 42 rows of the first run (41 faults and one open test) | 18 are gone, 12 are gone in part, 2 are still there, 8 were not reached or not checked. One is the planned behaviour, and one was the open test: the command that opens the CV works |
| New faults of the product | 16 |
| Faults that were open at the end of the run | 32 |
| Repaired after the run | 16, each with an automatic test. No practice run has checked these repairs |
| Open faults of the run | 16 |
| Not tested by the run | The mail parts, the form browser and the test form, the timer, the login helper, a shipped pack (the first run did the steps start to sources with the pack for Germany), the readers of the five large job sites, a CV as PDF or DOCX, a user with no CV |

At the end of the run, 32 faults were open: the 16 new ones, the 12 that are gone in part, the 2 that are still there, and 2 of the first run that need a decision about a default. After the run, 16 of them got a repair with an automatic test: 14 of the new ones, one that was still there and one that was gone in part. No practice run has checked these repairs. The other 16 are open. Seven more faults of the first run are repaired, each with an automatic test, but no practice run has checked these repairs.

The token measure of setup worked with a real session. It gave 2,252,759 tokens for the eight steps before the trial (input, output and cache writes): 1,656,781 of them for the sources step and 284,350 for the region step. The application of the trial used 303,726 tokens. The records of the whole session give 2,489,225, and the cause of the difference is not known. The trial step itself was "not measured".

The 16 open faults:

New in the last run:

- One setup sent 418 requests, 76 of them to one job site whose terms forbid automated reading. There is no limit for one site.
- The sources step does not name the large job sites that it reads before its first request.

Still there from the first run:

- The table that a search prints does not say what it counts, and its numbers do not fit the numbers of the limits.

Gone in part:

- The user still gets two questions about rules of the country whose versions are nearly the same.
- The check of the trial application needed two rounds.
- The last screen has lines that are hard to understand.
- The question about a count of years that does not fit the dates does not name the count of the dates.
- The screen of the sources shows counts that do not agree (two of the 16). The same screen was too long, and that half is repaired: it has one line for each group now.
- The list of the levels still shows a title that the user removed.
- Three cases with no fixed rule: the chat language after a command alone, the language of a short CV, and the question about a licence.
- A warning of an installer does not say that you need to do nothing.
- The list "You can add these later" asks for certificates that the CV holds already.
- Some words have no explanation, and the approval names no share of a plan and no price.

A decision about a default:

- A source whose terms forbid automated reading is switched on by default for an agent in a browser. This is the rule of this version, and you can switch each source off. The screen of the sources names such a source first.
- The same holds for a site whose robots.txt refused the page reader.

The 16 faults with a repair, the most harmful first. Each line says what the run saw. The repair came after the run, with an automatic test, and no practice run has checked it:

- Repaired: **The lowest pay of an ad is read as its highest pay.** An ad that states only "from EUR 2,535" is dropped when that value is below your lowest pay. The run lost at least 4 jobs in this way. Ads in Austria state the lowest pay.
- Repaired: **The score does not use your places and your travel answer.** A job on the road in the whole country got 89 percent and became the job of the trial, for a user who wanted Vienna and at most 10 percent travel. The screen warned only after the documents were made.
- Repaired: **The link check of the source test fails a job site that has the search word in the path of its address**, for example `/jobs/{q}`. A good source can fail its test, and the region can then be "limited".
- Repaired: **No command names the personal folder when it is not `my/`.** The session searched the environment values of the computer for it, and an access token came into the record of that session.
- Repaired: with another personal folder, the tools do not agree on the form of a path: one takes the full path only, another one the short path only.
- Repaired: the region builder saves no local name of a city: "Vienna" did not match "Wien".
- Repaired: the words that a title must hold can drop titles of your own list.
- Repaired: the rough size of the cost in the approval is too low: it names 0.6 to 0.8 million tokens, and the region and the sources used 1.9 million. The last screen shows 0 for a search and "not measured" for the trial.
- Repaired: the CV names no country when the address and the country of the search differ, and setup does not ask. The CV and the letter print different address lines.
- Repaired: the count of the job cards comes only on the last screen, and that screen has a raw command.
- Repaired: the right to work has two names in the form tools. The answers for a form by hand hold more answers than the form asks for. The check of the writing plugin does not look for the skill that the application command uses.
- Repaired: the one command that tests all sources asks a source a second time on the same day.
- Repaired: the ranked list of the score check is hard to read.
- Repaired: the tools make a cache folder of Python in the folder of the scripts, and git shows it as new.
- Repaired: the assistant opens files of the system in the sources step to learn a tool: 9 files in this run.
- Repaired: a source that finds one title only. The reader asked one page for each title in the run, but the test of such a source could fail (the link check above).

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
| A new account on a portal with the login helper, with no question for each account | `scripts/test_fill_login.py` uses local pages and a simulated password manager |
| An application by email, which the agent sends (`/apply-email`, `scripts/apply_email.py`) | No run had a real mail account |
| The submission of a form that was left open (`/apply-submit`) | Not tested on a form of an employer |
| The tracker update by mail and calendar (the skill `tracker-update`) | No run had a real mail account |
| The scheduled tracker update (`scripts/tracker_timer.py`) | No run had a real mail account, and no timer ran. Setup does not offer it: `/setup timer` starts it |
| The mail labels and the Spam list (the skill `label-job-emails`, `scripts/list_spam.py`) | No run had a real mail account. Setup does not offer the labels: `/setup-accounts labels` starts them |
| The Google Sheet storage of the tracker (`scripts/tracker_sheet.py`) | `scripts/test_tracker_sheet.py` uses a simulated Sheet |
| Batch applications in Herdr (`scripts/batch_herdr.py`) | Not tested by a user |
| The part "cowork" (`scripts/setup_cowork.py`) | No run with Claude Desktop |
| OpenCode as the agent program | No session of OpenCode ran |

## Built, not tested live

The tests of these parts use invented data in the form of the answers of the real service.

| Part | Tests |
|---|---|
| The feed readers and the API readers | `scripts/test_job_sources.py` |
| The Adzuna reader. It is off until one test with a real key | `scripts/test_job_sources.py` |
| The ATS readers | `scripts/test_fetch_ats.py` |
| The employer-page reader and the page reader | `scripts/test_job_employer.py`, `scripts/test_job_fetch.py` |
| The agents in a browser, on by default for the eight job sites of the Germany pack and for XING. No agent read one of these sites in the build | `scripts/test_job_agent_sources.py` |
| The leakage sample in the agents search: on by default, 3 sources a week. No agent read a sample in the build | `scripts/test_job_leakage.py`, `scripts/test_job_agent_sources.py` |
| The run that scores the saved roles again | `scripts/test_job_rescore.py`. No run called a model |
| The login helper with a password manager | `scripts/test_fill_login.py` uses local login pages and a simulated password manager |
| The reader for LinkedIn through the library. Its one live search of 2026-12-26 was refused at the first request | The tests of `optional/restricted-sources/` |
| The two browser readers of the five sites that are off | The tests of `optional/restricted-sources/` |

Some of these parts made live requests in the build: setup tested sources for three countries, the practice run tested sources for Austria and Germany, each reader of the five sites made one live search, and setup tested the browser reader for XING one time. The sections "Regions" and "The five sources whose terms forbid automated reading" of `README.md` have the counts of those days. A count of one day is no promise for the next day.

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
| The CV and the letter: the compile and its checks, the checks of one application | `scripts/test_latex_build.py`, `scripts/test_verify_application.py`, `scripts/test_parity_check.py` |
| The documents to attach | `scripts/test_documents.py` |
| An application on the local test form, with no extension | `scripts/test_apply_form.py` |
| The tracker with its CSV file | `scripts/test_tracker.py` |
| The board and its job cards | `scripts/test_board.py`, `scripts/test_job_cards.py` |
| Batch applications with tmux | `scripts/test_batch.py` |
| The session name of an application | `scripts/test_session_title.py` |
| The block on a write of a session to a file of the system | `scripts/test_write_guard.py` |
| The scratch copy of the personal folder, and each refusal of its remove | `scripts/test_scratch_copy.py` |
| The port way to fill a form. No test starts a browser: a stand-in takes each command of the browser program | `scripts/test_form_port.py` |
| The interview guide | `scripts/test_interview_guide.py` |
| The emails to recruiters and the contact log | `scripts/test_outreach.py` |
| The labour-law tools, for Germany | `scripts/test_law_deadline.py`, `scripts/test_law_norm.py` |
| The update | `scripts/test_update.py` |
| The checks before a commit: the scan, the hooks, the file list, the fixed values, the writes | `scripts/test_scan.py`, `scripts/test_hooks.py`, `scripts/test_lists.py`, `scripts/test_fixed_values.py`, `scripts/test_writes.py`, `scripts/test_ignore.py` |
| The fresh reader | `scripts/test_fresh_reader.py` |
| The texts: the README, the docs, the rule files, the licence, the example persons | `scripts/test_readme.py`, `scripts/test_docs.py`, `scripts/test_rules.py`, `scripts/test_licence.py`, `scripts/test_example.py` |
| All tests in a Linux container, and a fresh clone under an empty home folder | `scripts/container_tests.py` with `scripts/test_container_tests.py`, `scripts/clean_computer.py` with `scripts/test_clean_computer.py` |
| The readers of the five sites, for the Germany pack | The tests of `optional/restricted-sources/`, and one live search for each reader: see `README.md` |
