# agent-find-me-a-job

A job search and application system for one person, on the computer of that person. An agent program runs it. It finds job ads, scores them against your profile, writes a CV and a letter for one ad from your facts, fills the form of the employer in a browser of its own, and submits the application. You can switch the submission off: then it stops before the last button. Start with `/setup` in Claude Code.

This file is the entry page. It says what works, what was tested and what it costs, before your first step. The folder `docs/` has the full documentation.

## Install

Open your agent program (Claude Code, or OpenCode) in the folder where you want the system, and paste this sentence:

```
Clone https://github.com/davidemarchisio/agent-find-me-a-job into this folder, then read the file INSTALL-FOR-AGENTS.md of the clone and follow it from the first line to the last, to install and set up the system with me.
```

- The agent makes the folder `agent-find-me-a-job`, checks your computer and runs the setup. It asks you where it needs you, for example for your CV, for a login and for an install line that needs admin rights.
- Setup runs in the same session. After it, start your agent program in the folder `agent-find-me-a-job`: the commands of the system, such as `/apply`, are there.
- The repo is a private share. Your GitHub account needs access to it, and git on your computer must be signed in to that account.

## Documentation

For the user:

- [Install and first setup](docs/install.md): what you need, and the nine steps of setup.
- [The daily use](docs/daily-use.md): the search, the job cards, one application from the ad to the sent form, the tracker, the timer, the mail labels, the interview guide.
- [Sources and regions](docs/sources-and-regions.md): add, remove and switch a source, the five large sites, and the three states of a region.
- [Limits, cost and your data](docs/limits-cost-privacy.md): the limits, what the system costs, the folder `my/`, and what leaves your computer.
- [When a step fails](docs/when-a-step-fails.md): each fixed message that stops work, with the one step that you do.

For the user and the developer:

- [Reference](docs/reference.md): each command, each skill and each tool, with its sub-commands and its exit codes.
- [The states](docs/states.md): what is tested, what is built and not tested, and what is missing.

For the developer:

- [For the developer](docs/developer.md): how the parts fit, a region pack, a new reader, the tests, the hooks and the privacy check, the release.
- [The practice run of setup](docs/practice-run.md): one whole run of setup for an invented person, as a step of each release, with [its answer script](docs/practice-run-answers.md).

For an agent program:

- [Install and setup, for an agent](INSTALL-FOR-AGENTS.md): one file that you give to an LLM with a shell, or paste into its chat, with the link of the repo. It says what to check first, how to get the repo, how to run setup with and without slash commands, how to see that setup is complete, and where the agent must ask you.

`GLOSSARY.md` holds the words of the system. `AGENTS.md` holds the rules for each agent. `CHANGELOG.md` has one entry for each version.

## Before you start

- **The scripts need one agent program for their model calls.** The default is Claude Code: setup checks the kind of login in its first turn, and the system works with a Claude plan, not with an API key. A user with no Claude program names another program in the computer file (the section "Agent programs"). With OpenCode, one real call was tested. With each other program, that path is built, not tested.
- **Your text goes to the model provider.** The text of your CV, of your profile and of each ad goes to the model provider in each model call. The part "What leaves your computer" of `docs/limits-cost-privacy.md` lists each other thing that leaves it.
- **The session logs of Claude Code hold the text of your CV** and of the ads. They are outside `my/`, in the home folder. A backup or a copy of the home folder holds them too.
- **A backup is made only when you name a backup folder.** Setup asks for it. Then the first search of each day saves your folder `my/` there as one ZIP file that is not encrypted, and `python3 scripts/backup.py` makes one now. A folder of a cloud service sends your CV and your applications to that service. With "none" there is no second copy of your data.
- **Share the link, never the folder.** Your folder holds `my/` with your personal data. A person who wants the system gets the link of the repo.
- **Never send the folder or a run log.** To report a fault, send the output of `/setup check` and your own words. That output holds field names only and no value of yours. Setup changes your folder `my/` only: it notes a fault of the system in the file `my/setup-faults.md` and goes on. Read that file before you send it.
- **The application command sends an application with no question to you.** It fills the form of the employer, ticks a required box of the data and privacy policy, and submits the form after its checks: the pay floor, never twice, each required field. It sends the email of an application with the mail connection of the session. The login helper makes a new account on a portal that needs one. Each of these four parts is on by default. You switch each one off with one value of your profile: `profile.apply.submit`, `profile.apply.consent`, `profile.apply.accounts` and `profile.email.send`, for example `python3 scripts/settings.py set profile.apply.submit off`. Setup asks for each value one time.

## What works in this version

Each row has one of four states:

- **tested**: an automatic test of this repo runs the part on invented data, and the row names the test. `python3 -B scripts/run_tests.py` runs all tests.
- **built, not tested**: the code is there. No run used it with a real account or a real service, or no test ran it on that system.
- **built, not tested live**: the tests run on invented data in the form of the answers of the real service. No request went to the real service.
- **not in this version**: do not expect it.

Read this first: the three full runs of this version are missing. In such a run an agent with no context acts as an invented person, from a fresh clone to a stopped submission. A full run needs the Claude login of the owner of the build and the browser extension, so the agents of the build could not make it: the runs were never made, and they did not fail. The agents of the build made three weaker runs, with no Claude login of the test person and with no browser extension: each weaker run failed one point or more, and no weaker run filled the test form. The faults that these runs found were repaired after them, and `CHANGELOG.md` names the repairs. So "tested" means the automatic tests only, and the first row has the state "built, not tested".

| Part | System | State | Proof |
|---|---|---|---|
| The whole path, from a fresh clone to a stopped submission | Windows with WSL 2 | built, not tested | The three full runs are missing: they need the login of the owner of the build and the browser extension. Each of the three weaker runs failed one point or more |
| All automatic tests | Windows with WSL 2 | tested | `scripts/run_tests.py`, `scripts/test_system.py` |
| All automatic tests, for each part that needs no desktop browser | Linux in a container | tested | `scripts/container_tests.py`, `scripts/test_container_tests.py` |
| A fresh clone under an empty home folder, with no `my/` folder: the setup commands that need no agent, for the example person, then `/setup check` and all automatic tests | Windows with WSL 2 | tested | `scripts/clean_computer.py`, `scripts/test_clean_computer.py` |
| The same fresh clone, for each part that needs no desktop browser | Linux in a container | tested | `scripts/clean_computer.py` with the option for the container, `scripts/test_clean_computer.py` |
| All parts | macOS | built, not tested | The code has the macOS branches. `scripts/test_system.py` runs them with a simulated system |
| All parts | Windows with no WSL | not in this version | Each command of the computer step of setup stops there with a fixed message |
| Setup: the start step, the computer step, the state after a stop, `/setup check` | Windows with WSL 2 | tested | `scripts/test_setup_start.py`, `scripts/test_setup_computer.py`, `scripts/test_setup_state.py`, `scripts/test_setup_check.py` |
| The backup of the folder `my/` into the folder that you named | all | tested | `scripts/test_backup.py`, on folders of Linux. One run by hand on a Windows disk, on 2026-12-29, made, read back and deleted the files. No test used a folder of a cloud service |
| Setup: the interview for a user with no CV file | all | tested | `scripts/test_setup_interview.py` |
| Setup: the conventions of a region, with the links of the pages that were read | all | tested | `scripts/test_setup_region.py` |
| Setup: the status of each source, the robots.txt check, the rule "a source works" | all | tested | `scripts/test_setup_sources.py`, `scripts/test_sources.py`, `scripts/test_robots.py`, `scripts/test_source_works.py` |
| Setup in a region with too few sources: the search by hand | all | tested | `scripts/test_setup_limited.py` |
| Setup: the CV step, the targets, the rules file of the user, the score check with the origin of each reason, the trial | all | tested | `scripts/test_setup_cv.py`, `scripts/test_setup_targets.py`, `scripts/test_setup_rules.py`, `scripts/test_setup_scores.py`, `scripts/test_setup_trial.py` |
| Setup: the mail account and the job browser | all | built, not tested | The job mail part had one run on a real mailbox, on 2026-12-28. No run had the browser extension |
| A CV in a script other than Latin: the fixed message, the search is off | all | tested | `scripts/test_short_check.py` |
| The search, the CV and the letter for text in a script other than Latin | all | not in this version | Latin letters only |
| Search: the feed readers, the API readers, the ATS readers, the employer-page reader, the page reader | all | built, not tested live | `scripts/test_job_sources.py`, `scripts/test_fetch_ats.py`, `scripts/test_job_employer.py`, `scripts/test_job_fetch.py`. No test of this repo makes a live request. In the build, setup tested sources of three countries live on 2026-12-26, and the practice runs tested sources of Austria, Germany and Italy live on 2026-12-29: the section "Regions" has the counts |
| Search: the Adzuna reader | all | built, not tested live | `scripts/test_job_sources.py`. The reader is off until one test with a real key |
| Search: the agents in a browser | all | built, not tested live | `scripts/test_job_agent_sources.py`. The Germany pack and the Italy pack have eight job sites each for an agent, on by default: the section "Change your sources" names them. No agent read one of them in the build |
| Search: the leakage sample, 3 sources a week that an agent reads in full | all | built, not tested live | `scripts/test_job_leakage.py`, `scripts/test_job_agent_sources.py`. It is on by default, and no agent read a sample in the build |
| Search: the reader of job alert emails | all | built, not tested | `scripts/test_job_alerts.py`, on invented mail. One run on a real mailbox, on 2026-12-28, read 23 of 24 jobs right. Its fault is repaired, and no second run has checked the repair |
| Search: the filters, the scores, one job across sources, the daily and the weekly search, the applied roles against the job cards | all | tested | The skill `.claude/skills/job-search/SKILL.md` says how an agent runs a search. `scripts/test_job_flags.py`, `scripts/test_job_scorer.py`, `scripts/test_job_same.py`, `scripts/test_job_pass.py`, `scripts/test_job_run.py`, `scripts/test_job_sweep.py`, `scripts/test_job_applied.py` |
| Search: score the saved roles again after the scoring rules changed (`python3 scripts/job_rescore.py`, `--dry` for the counts only) | all | built, not tested live | `scripts/test_job_rescore.py`. No run called a model |
| The check for instructions in an ad | all | tested | `scripts/test_job_guard.py`, `scripts/test_posting_guard.py` |
| The limits of tokens and of applications | all | tested | `scripts/test_limits.py` |
| CV and letter: the compile and its checks, the checks of one application | all | tested | `scripts/test_latex_build.py`, `scripts/test_verify_application.py`, `scripts/test_parity_check.py` |
| CV and letter: the lines of the header that you can add (a LinkedIn address, a GitHub address, a website, other lines), and the line below the name that one application has for itself | all | tested | `scripts/test_latex_build.py`, `scripts/test_setup_cv.py`, `scripts/test_verify_application.py`. No agent wrote such a line for a real ad in the build |
| Application by a form: the local test form | Windows with WSL 2 | tested | `scripts/test_apply_form.py` |
| A form with no browser extension, for another agent program: the port way (`scripts/form_port.py`) | Windows with WSL 2 | tested | On 2026-12-30, a run by hand in the three supported browsers of Windows, with no window, filled the local test form, uploaded files and read each value back. `scripts/test_form_port.py` tests each command with a stand-in |
| The browser part of setup, and one application with the word `test`, by another agent program (OpenCode) | Windows with WSL 2 | tested | On 2026-12-30, one run for an invented person, in a browser with no window: the CV, the letter, their check and the filled test form with both files. Nothing was submitted. The automatic tests of the parts start no agent: `scripts/test_setup_browser.py`, `scripts/test_form_port.py` |
| The port way in Firefox, version 150 or newer, with the login helper | Windows with WSL 2, Linux | tested | On 2026-12-30, a run by hand with no window filled the local test form, uploaded files and read each value back in the Firefox of Windows and in one of Linux. One run in Firefox of Windows had a visible window. The login helper typed a login of a simulated password manager on local pages. `scripts/test_form_port.py`, `scripts/test_fill_login.py` |
| The port way in Firefox | macOS | built, not tested | No Mac was there |
| The port way in another browser | Linux | built, not tested | `scripts/test_form_port.py` tests each command with a stand-in. One run by hand filled the local test form in a browser with no window |
| Application by a form of an employer: the agent fills the form and submits it | all | built, not tested | Nothing went to a real employer. `scripts/test_apply_form.py` tests the answers, the local test form and the text of the command |
| Application by email, which the agent sends | all | built, not tested | `scripts/test_apply_email.py`. No run had a real mail account |
| The login helper with a password manager | Windows with WSL 2 | built, not tested live | `scripts/test_fill_login.py` uses local login pages and a simulated password manager |
| The tracker with its CSV file | all | tested | `scripts/test_tracker.py` |
| Google Sheet as the second storage of the tracker | all | built, not tested | `scripts/test_tracker_sheet.py` uses a simulated Sheet. The head of `scripts/tracker_sheet.py` says how to switch it on |
| The scheduled tracker update, the mail labels, the Spam list | all | built, not tested | `scripts/test_tracker_timer.py`, `scripts/test_mail_labels.py`. No run had a real mail account, and no timer ran |
| The board with its job cards | all | tested | `scripts/test_board.py`, `scripts/test_job_cards.py` |
| Batch applications with tmux | all | tested | `scripts/test_batch.py` |
| The interview guide | all | tested | `scripts/test_interview_guide.py` |
| The emails to recruiters and the contact log | all | tested | `scripts/test_outreach.py` |
| The labour-law skill, for Germany | all | tested | `scripts/test_law_deadline.py`, `scripts/test_law_norm.py` |
| A labour-law skill for another country | all | not in this version | |
| `/update`, and the line that tells you about a new version: one request a day to the remote of your clone, and a new one at the next session when no answer came | all | tested | `scripts/test_update.py`, with a remote on the same computer |
| The checks before a commit: the scan, the file list, the fixed values | all | tested | `scripts/test_scan.py`, `scripts/test_hooks.py`, `scripts/test_fixed_values.py` |
| The documentation: it names each tool, each command and each skill, and each file that it names is there | all | tested | `scripts/test_docs.py` |
| The readers of the five sources (the optional folder) | all | tested | The tests of the folder `optional/restricted-sources/`, on invented data: one test file for the conditions and one for each reader. One live search for each reader on 2026-12-26: the section "The five sources whose terms forbid automated reading" has the counts |
| Cowork: the tracker skill for Claude Desktop | all | built, not tested | `scripts/test_setup_cowork.py` |
| OpenCode as the agent program, for each other part | all | built, not tested | The browser part of setup, one test application, the model calls and one small search are the only parts that ran: each has a row of its own |
| The model calls of the scripts with Claude Code | all | tested | `scripts/test_model_call.py` |
| The model calls of the scripts with OpenCode, with no tool | Windows with WSL 2 | tested | `scripts/test_model_call.py`, and one real call on 2026-12-30, with its tokens in the record |
| The search agents in Firefox, through a copy that opens no file of this computer | Windows with WSL 2 | tested | On 2026-12-30, runs by hand with no window, with a stand-in of the model: the block held at each start, and two agents at one time ended only their own browsers. One run read a job site whose terms permit it, and 2 jobs arrived in the search. `scripts/test_firefox_agent.py` |
| The search agents in Firefox | Linux, macOS | built, not tested | On Linux, the start, the block of local files and the stop ran by hand. No Mac was there |
| The search agents with OpenCode | Windows with WSL 2 | tested | `scripts/test_job_agent_sources.py`, `scripts/test_agent_shell.py`. One small live search on 2026-12-30, for an invented person: one site whose terms permit it, one job title, 2 jobs arrived in the search, 0.3 million tokens. No other site ran |
| The model calls of the scripts with each other program | all | built, not tested | `scripts/test_model_call.py`, with a stand-in program: a scoring call, a title list call and one search agent |

### Regions

No region of this version is called "ready" for all professions or for your titles. Tests of the build gave the state "ready" for five regions, each for the titles of one invented person on one day, and no more than that. In the first practice run of 2026-12-29 the state was "ready" for Austria and for Germany, and the first search then kept no ad: "ready" is not a promise of a job. After that run the test of a source became stricter: it uses your places and the levels that you excluded. In the fourth practice run of that day the state was "ready" for Italy, and 2 of 45 ads fit. The state of a region is found on your computer, for your titles, on that day: "ready" needs 3 working sources, and 2 of them must be sources of the country itself. If not, the state is "limited" or "by hand only". The Indeed reader counts as a source of the country, because it searches the Indeed site of your country. The LinkedIn reader does not count: LinkedIn has one address for all countries. In each state you can go on with the jobs that you add by hand.

- **Germany** has a source pack, `regions/de/sources.json`. It is not "ready" for all professions. In the test of 2026-12-26, with the titles of a warehouse manager, 4 sources worked, and each of them gave the search job cards: the readers of the Bundesagentur für Arbeit, Glassdoor, Indeed and LinkedIn. No source of the pack file itself gave 5 ads for these titles. The eight job sites of the pack that an agent in a browser reads were not part of that test. One daily search gave 22 job cards. For these titles on that day the state on the test computer was "ready"; this is no promise for your titles. The pack file holds the state of its last test. In the third practice run of 2026-12-29, with the same titles, Leipzig as the place and the readers of the five large sites off, none of 16 tested sources passed: without those readers, the pack had no working source for this user. Setup tests each source again on your computer.
- **The UK** has a source pack, `regions/uk/sources.json`. It is not "ready" for all professions: it was made with the titles of a nurse, and the two working sources of the pack file are for health work. In the test of 2026-12-26, 4 sources worked: NHS Jobs, the job pages of the care employer Priory, and the readers of Indeed and LinkedIn. One daily search gave 36 job cards: 34 from Indeed, 1 from NHS Jobs and 1 from LinkedIn. Priory gave none: it had no ad for these titles in the 3 days of the search. For these titles on that day the state on the test computer was "ready"; this is no promise for your titles. Setup tests each source again on your computer.
- **Italy** has a source pack, `regions/it/sources.json`, with 21 sources. It is not "ready" for all professions or for your titles. Its test of 2026-12-29 was made for an invented person: the title "Contabile" (an accountant) for the Italian sites, the title "Product Manager" for the three job APIs, and all of Italy as the place. 9 of 10 sources worked: the staffing agencies Randstad, Gi Group, Manpower, Synergie, Orienta and Lavoropiù, and the job APIs freehire.me, Himalayas and Jobicy. One failed, because its ads give no place as data: inPA, the portal of the public sector. The search still reads it. So the state of the pack file is "ready" for that test only; with one town as your place, fewer sources can work. Not tested: the eight job sites that an agent in a browser reads, TrovoLavoro (its terms forbid automated reading) and Adzuna (it needs a key of yours). SIISL, the platform of the ministry of labour, needs a login: you read it by hand. Two practice runs of 2026-12-29 made a first search with this pack, for a warehouse manager in Milan. The first one read 64 ads and kept 2, the second one kept 2 of 45. No kept job came from an Italian site of the pack: they came from freehire.me and from one site that setup found. One cause was that the first search took only ads of the last 3 days. The first search looks back 30 days now, and no practice run has checked this. Of the 18 rules of an application, 14 have links of two hosts or more; the other 4 are careful defaults. Setup tests each source again on your computer.
- **Remote work** has a source pack, `regions/global-remote/sources.json`, and it is not "ready": three job boards for remote work (Remote OK, Jobicy, Himalayas), each with the quoted sentence of its terms, read on 2026-12-28. One has a test: Remote OK on 2026-12-28, with the titles of one user, 1 ad and the result "fails". In the practice runs of 2026-12-29, none of the three passed its test or gave a job. When one of your places holds the word "remote", setup adds these sources to your pack with no research, and tests each on your computer.
- **US, the Nordic countries:** conventions only, with no source pack. Setup looks for the sources. No test was made for them.
- **Each other country:** setup builds the conventions and the sources on your computer. Tested live for Brazil and Austria only. Brazil: in the test of 2026-12-26, with the titles of an accountant, 4 sources worked (one recruiter, one job board, and the readers of Indeed and LinkedIn). One daily search gave 29 job cards: 19 from Indeed, 8 from the recruiter and 2 from the job board. LinkedIn gave none. For these titles on that day the state on the test computer was "ready"; this is no promise for your titles. Austria: in the first practice run of 2026-12-29, with the titles of a warehouse manager and with the five large job sites off, 4 of 7 sources passed the test of that day, and the first search found 4 ads and kept none. In the second run of that day, with the stricter test, 2 of 10 sources passed, and the first search took in 24 ads and gave 4 job cards. In the third run, 2 of 8 sources passed, and the first search read 10 ads and gave 3 job cards. No other country was tested live.

## What it costs

This version states no cost figure. A figure in this file must come from the three runs of this version, not from the use of one person, and the three full runs were not made. The three weaker runs gave no figure for a user: their agents were not the product alone.

What is known with no figure:

- Each step uses the tokens of your Claude plan. The provider publishes no token number for a plan.
- The cost grows with the number of sources and of ads, not with the plan.
- The limit of the agents search stops the work before a costly step: `python3 scripts/limits.py status` shows it and the values that only warn. Its start value is in `docs/limits-cost-privacy.md`: 60 million tokens a week for the agents in a browser, which holds the agents and the leakage sample. The applications of one week have no limit, unless you set one.
- Setup saves after each part. A usage limit of the plan loses nothing.

## Job sources: the duty to name them

Some sources permit the reading and ask for a name or a link. The system keeps these duties in its output, and you keep them when you show a job from such a source to another person.

- **arbeitnow:** a link back to https://www.arbeitnow.com/.
- **Adzuna:** "Adzuna" as the source name.
- **Remotive:** "Remotive" as the source name, with its link, https://remotive.com/. No pack of this version holds this source. The duty holds when setup adds it.
- **Himalayas:** a link to Himalayas. Two packs hold this source: the pack for remote work (`regions/global-remote/sources.json`) and the pack for Italy (`regions/it/sources.json`).
- **freehire.me:** freehire.me is for your own search only. Show its ads to no other person. The packs for Germany and Italy hold this source: without a plan of the service, its interface is for personal and non-commercial use.
- **inPA:** "inPA" as the source name, with a link to the notice. The legal notes of the ministry that runs the portal name the licence CC-BY 3.0, which asks for the source. The Italy pack holds this source.
- **EURES:** if you switch it on, EURES / ELA is named as the source.

## Change your sources

The sources of your pack are in your own file, `my/region/<pack>/sources.json`. Change it with these three commands only, from the root of the repo. PACK is the name of your pack, and ADDRESS is the address of the source as `python3 scripts/setup_sources.py screen PACK quotes` shows it.

- **Add a source:** `python3 scripts/setup_sources.py add PACK JSON`, in a run of `/setup sources`. The easy way: ask your assistant to add the site. It reads the terms of the site first and saves the source with its status.
- **Remove a source that you added:** `python3 scripts/setup_sources.py remove PACK ADDRESS`. A source of the shared pack and a reader of the five sites are not removed: switch them off.
- **Switch a source on or off:** `python3 scripts/setup_sources.py switch PACK ADDRESS on` or `off`. For a reader of the five sites: `python3 scripts/setup_sources.py optional PACK SOURCE READER on` or `off`. A blocked source and a source with no reader have no switch.

Each source that setup finds is on by default, and so is each source of the pack. The status of a source stays as its terms say: a source whose terms are unclear or forbid automated reading is shown as "unclear, on by default" or "forbidden, on by default", with the quoted sentence, and never as "allowed". The use of such a source is your own choice, and you can switch each off. Three more facts of the search:

- robots.txt is asked by the page reader, for each page of a site. It is not asked for a feed, a job API or the list of an employer board, which a service makes for programs.
- A site that you switch off gets no request from a search: not for its list, and not for an ad page that another source links to. Two pages are still read there: a link that you give yourself, and the ad of an application. A blocked host gets no request.
- A source that is read as a list page is read through an outside reader (`r.jina.ai`, a service of another company with no account) when you picked no reader for it. That service sees the address of the list page. `python3 scripts/setup_sources.py outside PACK ADDRESS off` reads the source with the local reader.

The Germany pack reads two feeds beside its other sources: freehire.me, and the RSS feed of the job offers of service.bund.de. The second has the status "unclear". It was read on 2026-12-29: it gave 9107 ads, and none had a title of a warehouse manager.

### The job sites that an agent in a browser reads

The weekly search starts one agent in a browser for each of these sites of your pack. Each is on by default: setup writes the switch into your sources file at the start of the sources step, with no question. You can switch each off with the `switch` command above. The status of a site stays as the pack names it, with the quoted sentence: the switch never makes it "allowed". No agent read one of these sites in the build of this version.

The sites of the Germany pack:

| Site | Status | What was read on 2026-12-28, or before |
|---|---|---|
| StepStone | unclear, on by default | The robots.txt. The page of the terms showed no text of the terms |
| Interamt | unclear, on by default | The robots.txt. It closes the path of the terms, so the terms were not read |
| JOIN | unclear, on by default | The terms for candidates, and the robots.txt. No sentence permits automated reading |
| Wellfound | forbidden, on by default | The terms |
| Welcome to the Jungle | unclear, on by default | Nothing. The page reader could not read the robots.txt of the site, so it opened no page |
| Experteer | forbidden, on by default | The terms |
| t3n | unclear, on by default | The terms, and the robots.txt |
| academics.de | forbidden, on by default | The robots.txt, which holds the deciding sentence. The page of the terms was not found |
| XING | forbidden, on by default | The terms. Its reader is in the folder `optional/restricted-sources/`: see the next section |

The sites of the Italy pack:

| Site | Status | What was read on 2026-12-29 |
|---|---|---|
| Adecco | unclear, on by default | The robots.txt. The page of the terms showed no text of the terms |
| Umana | forbidden, on by default | The terms |
| MAW | forbidden, on by default | The terms |
| Hays | forbidden, on by default | The terms |
| HelpLavoro | unclear, on by default | The terms, and the robots.txt, which closes the site to named readers of AI companies |
| LavoroTurismo | unclear, on by default | The terms, and the robots.txt, which closes the site to named readers of AI companies |
| IDO Regione Lombardia | unclear, on by default | The public list. The robots.txt is empty, and no page of the terms was found |
| Regione Lazio | unclear, on by default | The legal notes, and the robots.txt. No sentence permits automated reading |

The two regional sites hold the ads of one region only, Lombardy or Lazio. When you look for no job there, switch them off: each agent uses tokens of your plan.

The agent reads list pages only and uses no login. The page reader then reads the ad page of each job that the agent found, when the robots.txt of the host permits it. Each of these sites has a second status, for the reader type `pages`, with the same state and the same switch by default. An employer whose career site no script can read is read in the same way: setup saves it with the reader type `browser`, and the weekly search starts one agent for it.

## The five sources whose terms forbid automated reading

This section and the texts of the folder of the readers report what the terms say and what happens in practice. They are not legal advice.

**Notice.** The terms of these five sites forbid automated reading. Most job ads are on these sites, so the search reads them. The readers for them are in the folder `optional/restricted-sources/`, and one reader for each site is on by default, for the packs that the reader is made for (the sections below name them): setup writes it into your sources file with the switch on, and its screen says so in one line. The text for each source comes when you type "show the terms". You can switch each reader off: `python3 scripts/setup_sources.py optional PACK` shows the readers, and `python3 scripts/setup_sources.py optional PACK SOURCE READER off` switches one off. The status of each source stays "forbidden", with the quoted sentence: "on by default" never changes the status to "allowed". Each reader uses no login and no proxy, and reads at a low volume. A request that a site refuses is left out. One reader has a second way after a refusal, the reader for LinkedIn: its section below names it. The use is your own choice. The project is not connected with these sites, and no site approved it.

**Removal requests.** A site that wants a reader removed sends a removal request to the publisher of the repo: the page of the repo names the account. This version is a private share and has no public address. The first answer to a removal request is the removal of the folder of the readers. The talk comes after.

State of the readers: tested live on 2026-12-26, one search for each reader, with the three job titles of the invented person of `examples/person-de/` for the Germany pack. Each site below has the count of that day. A site can change its answer at any time: a count of one day is no promise for the next day. The readers for Indeed and LinkedIn also read live for Brazil and for the UK on that day: the section "Regions" has the job cards. No other pack and neither of the two browser readers that are off was tested live. You can delete the folder. When the folder is not there, setup writes no such reader and shows no switch, these five sites get no request, and all else works.

For each of the five sites these steps by hand work with no reader:

- Set a job alert on the site. When you connect your mailbox in setup, the system reads the alert emails. It makes no request to the site and does not click the links.
- Add a job by hand: give the employer and the title, the link of the employer, or the text of the ad.

The terms were read on 2026-12-23.

### LinkedIn

Status: forbidden by its terms. User Agreement 8.2 says that the user will not "Develop, support or use software ... to scrape or copy the Services".

Reader: on by default, for each pack. It reads the public job search for visitors. It asks the same library as the reader for Indeed first, with the ad texts, and it needs the same install. Without the library, and for a job title that the library did not reach, also after a refusal of the site, it runs one guest search of the same site itself, with the client name of this system. This is the designed fallback of this one reader. It then reads the ad text of each job that has none, one slow request for each job. A request that the site refuses is left out, and the search goes on: a refusal stops no search for the day. Tested live on 2026-12-28: 22 ads, 17 of them with an ad text, and 14 job cards, in one daily search for Germany with the titles of a warehouse manager and a window of 3 days. In an earlier form the reader stopped for the day after the first refusal: on 2026-12-27 it gave 6 ads.

By hand: read the job search of the site yourself, set a job alert, add a job by hand. Never give this system your login of the site.

### Indeed

Status: forbidden by its terms. They forbid "any automated system (bots, scrapers, spiders, AI or Agentic AI)" without written permission.

Reader: the script reader is on by default, for each pack. Its search gives ads only for a pack whose country the library knows. It needs one install, and setup asks before it. Tested live on 2026-12-26: 70 ads, each with its ad text. The browser reader is off and was not tested live.

By hand: Indeed's own connector for Claude is the path that the terms permit. No script and no skill of this version calls it. You use it by hand in a Claude session, with your account of the site and your claude.ai login. The connector is in beta. A job that you find there enters as a job that you add by hand. The alert emails are the second path.

### Glassdoor

Status: forbidden by its terms. They forbid "software or automated agents" that scrape or mine data without written permission.

Reader: the script reader is on by default, for the Germany pack. It uses the same install as the reader for Indeed. Tested live on 2026-12-26: 96 ads, each with its ad text. The browser reader is off and was not tested live.

By hand: read the site yourself, set a job alert, add a job by hand. The site belongs to the same company as Indeed, so many ads can be the same.

### XING

Status: forbidden by its terms. Clause 4.2 a forbids software and scripts on its sites. This line reports the clause: this file holds no word-for-word sentence of it. The robots.txt of the site closes the job search.

Reader: the browser reader is on by default, for the Germany pack. An agent in a browser that is logged in to nothing reads the job lists one time a week, in the weekly agents search. The page reader then reads the job page of a job that the search took in. Tested live on 2026-12-26: 50 leads from the 3 list pages of the search, with no login wall and no puzzle, and one job page read by the page reader. Setup tests this reader in its sources step; in that test on the same day 47 ads passed, and the reader counted as a working source.

By hand: read the site yourself, set a job alert, add a job by hand.

### Bundesagentur für Arbeit

Status: forbidden by its terms. Clause 2a (3) forbids robots and the use of programming interfaces without authorisation. This line reports the clause: this file holds no word-for-word sentence of it.

Reader: on by default, for the Germany pack. It calls the search interface of the job board of the agency, page after page for each of your titles. Each search asks the site: it has no limit of the day. Tested live on 2026-12-26: 75 ads, and the ad text of one job.

By hand: read the job search of the agency yourself, set a job alert, add a job by hand.

### France Travail

France Travail is not one of the five. Its API is not open to a private person, and this system has no reader for it. Its website is a source like any other, with the status that setup finds. Its alert emails are read like the others.

## Licence

The licence of this repo is the PolyForm Noncommercial License 1.0.0. The file `LICENSE` holds the full text, and its first line names the owner. In short:

- You may use, change and share this repo for each purpose that is not commercial.
- You may not sell it, and you may not use it in a paid product or for a paid service.
- When you share it or a part of it, give the text of the licence, or its link, and the line "Required Notice" with it.
- There is no warranty.

The short form explains, and the file `LICENSE` counts. You want to use this repo for a commercial purpose? You need a separate licence from the owner: ask first.

The owner gives two extra permissions. They are in addition to the licence. They restrict nothing.

1. **Your own job search is non-commercial use.** You may use this repo to search for a job and to apply for a job for yourself, also when the job pays you.
2. **Your documents are yours.** A CV or a letter that you make with this repo belongs to you. You owe no credit for it, and it is not under the licence of this repo.

Some files of this repo are third-party code under the MIT licence. They are outside the licence of this repo. `THIRD-PARTY.md` names each file and holds its notice.

You want to send a change? By sending it you give the owner the right to use and re-license it. `CONTRIBUTING.md` holds the full terms.

## Labour law: Germany only

The skill `german-labour-law` analyses a problem of an employment under German law: a dismissal, a fixed-term contract, a rejected application and more. Its deadlines, its statutes and its sources are German. It writes each case to the folder `legal` of your personal folder.

A user in another country gets no such skill in this version. Do not use the skill for the law of another country: a wrong date in a legal matter does harm.

The skill analyses. It gives no legal advice, and it does not replace a lawyer.

## Agent programs

Each model call of a script of this repo (the scoring of an ad, the title list, an alert email with no named reader, a search agent) starts one agent program. The default is Claude Code: tested.

OpenCode: tested on 2026-12-30 with one real call. One command is enough, and you type no arguments:

```
python3 scripts/model_call.py program opencode
```

- The model is the one that you have in OpenCode. The tokens go into the record, so your limits count them.
- A call loads none of your plugins, connections, instructions and skills.
- A search agent runs only the commands of its own browser. Each search proves this before the first agent starts, with no token. With no proof, no agent starts, and the report says why.

Another program: built, not tested. The tests use a stand-in program. One command saves the program and its arguments in the computer file, makes one small call, and says the result in one line. When the call gives no answer, the command saves the program and the arguments from before again:

```
python3 scripts/model_call.py program NAME 'ARGUMENTS' 'AGENT_ARGUMENTS'
```

- `NAME` is the program. `ARGUMENTS` is the JSON list of its arguments for a call with no tool. `AGENT_ARGUMENTS` is the list for a search agent, which runs shell commands for its own browser. In an argument, `{model}` becomes the model name of the settings (`computer.models.default`, `computer.models.scoring`): set these two to names that your program knows.
- The program gets the prompt on its standard input, and all that it prints is the answer.
- The same rules hold as for Claude Code: a filtered environment, no key and no token of yours. One part is yours: give the program no tool in `ARGUMENTS`, because an ad is untrusted text.
- Such a program, and OpenCode with arguments of your own, reports no token count to the scripts. The run list shows "not measured" for its searches, the token limits of a search and of a week count nothing for it, and a search agent stops by its idle time only.
- One part needs Claude Code and does not run with another program: the scheduled tracker update, because it reads the mail through the connections of the Claude account.
- `python3 scripts/model_call.py program claude` goes back to the default.

An agent program that starts with only the link of the repo gets the file [Install and setup, for an agent](INSTALL-FOR-AGENTS.md). It also says how a program with no slash commands runs setup: it reads `.claude/commands/setup.md` and follows it. That path is built, not tested.

OpenCode as the program in which you type: on 2026-12-30, one real session did the browser part of setup and one application with the word `test`. Each other part is built, not tested. This repo holds no copy of a file for OpenCode and no tool that makes one. OpenCode reads `AGENTS.md` and the skills below `.claude/skills/` by itself. A text that is an agent in Claude Code is a skill in OpenCode: the agent file in `.claude/agents/` holds one line that names the skill file, and the skill file holds the text. Expect faults in the parts that did not run. The block that refuses a write of a session to a file of the system is a hook of Claude Code: OpenCode does not have it.
