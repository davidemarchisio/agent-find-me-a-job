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
| Setup: the mail account, and the form browser with the browser extension | No run had a real mail account, and no run had the extension |
| The alert reader (`scripts/job_alerts.py`) | No run had a real mail account. `scripts/test_job_alerts.py` uses invented mail |
| An application by a form of an employer: the agent fills the form in the form browser and submits it (`/apply`) | Nothing went to a real employer. No run of this version filled or submitted a form of an employer |
| A new account on a portal with the login helper, with no question for each account | `scripts/test_fill_login.py` uses local pages and a simulated password manager |
| An application by email, which the agent sends (`/apply-email`, `scripts/apply_email.py`) | No run had a real mail account |
| The submission of a form that was left open (`/apply-submit`) | Not tested on a form of an employer |
| The tracker update by mail and calendar (the skill `tracker-update`) | No run had a real mail account |
| The scheduled tracker update (`scripts/tracker_timer.py`) | No run had a real mail account, and no timer ran |
| The mail labels and the Spam list (the skill `label-job-emails`, `scripts/list_spam.py`) | No run had a real mail account |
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

Some of these parts made live requests in the build: setup tested sources for three countries, each reader of the five sites made one live search, and setup tested the browser reader for XING one time. The sections "Regions" and "The five sources whose terms forbid automated reading" of `README.md` have the counts of those days. A count of one day is no promise for the next day.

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
| The CV and the letter: the compile and its checks, the checks of one application | `scripts/test_latex_build.py`, `scripts/test_verify_application.py` |
| The documents to attach | `scripts/test_documents.py` |
| An application on the local test form, with no extension | `scripts/test_apply_form.py` |
| The tracker with its CSV file | `scripts/test_tracker.py` |
| The board and its job cards | `scripts/test_board.py`, `scripts/test_job_cards.py` |
| Batch applications with tmux | `scripts/test_batch.py` |
| The session name of an application | `scripts/test_session_title.py` |
| The interview guide | `scripts/test_interview_guide.py` |
| The emails to recruiters and the contact log | `scripts/test_outreach.py` |
| The labour-law tools, for Germany | `scripts/test_law_deadline.py`, `scripts/test_law_norm.py` |
| The update | `scripts/test_update.py` |
| The checks before a commit: the scan, the hooks, the file list, the fixed values, the writes | `scripts/test_scan.py`, `scripts/test_hooks.py`, `scripts/test_lists.py`, `scripts/test_fixed_values.py`, `scripts/test_writes.py`, `scripts/test_ignore.py` |
| The fresh reader | `scripts/test_fresh_reader.py` |
| The texts: the README, the docs, the rule files, the licence, the example persons | `scripts/test_readme.py`, `scripts/test_docs.py`, `scripts/test_rules.py`, `scripts/test_licence.py`, `scripts/test_example.py` |
| All tests in a Linux container, and a fresh clone under an empty home folder | `scripts/container_tests.py` with `scripts/test_container_tests.py`, `scripts/clean_computer.py` with `scripts/test_clean_computer.py` |
| The readers of the five sites, for the Germany pack | The tests of `optional/restricted-sources/`, and one live search for each reader: see `README.md` |
