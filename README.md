# agent-find-me-a-job

A job search and application system for one person, on the computer of that person. An agent program runs it. It finds job ads, scores them against your profile, writes a CV and a letter for one ad from your facts, fills the form of the employer in a browser of its own, and submits the application. You can switch the submission off: then it stops before the last button. Start with `/setup` in Claude Code.

This file is the entry page. It says what works, what was tested and what it costs, before your first step. The folder `docs/` has the full documentation.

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

For an agent program:

- [Install and setup, for an agent](INSTALL-FOR-AGENTS.md): one file that you give to an LLM with a shell, or paste into its chat, with the link of the repo. It says what to check first, how to get the repo, how to run setup with and without slash commands, how to see that setup is complete, and where the agent must ask you.

`GLOSSARY.md` holds the words of the system. `AGENTS.md` holds the rules for each agent. `CHANGELOG.md` has one entry for each version.

## Before you start

- **Claude Code is required.** Each model call of a script of this repo goes through it. Setup checks the kind of login in its first turn: the system works with a Claude plan, not with an API key.
- **Your text goes to the model provider.** The text of your CV, of your profile and of each ad goes to the model provider in each model call. Nothing else leaves your computer without your yes.
- **The session logs of Claude Code hold the text of your CV** and of the ads. They are outside `my/`, in the home folder. A backup or a copy of the home folder holds them too.
- **Share the link, never the folder.** Your folder holds `my/` with your personal data. A person who wants the system gets the link of the repo.
- **Never send the folder or a run log.** To report a fault, send the output of `/setup check` and your own words. That output holds field names only and no value of yours.
- Nothing is sent to an employer without your yes for that one submission.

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
| Setup: the interview for a user with no CV file | all | tested | `scripts/test_setup_interview.py` |
| Setup: the conventions of a region, with the links of the pages that were read | all | tested | `scripts/test_setup_region.py` |
| Setup: the status of each source, the robots.txt check, the rule "a source works" | all | tested | `scripts/test_setup_sources.py`, `scripts/test_sources.py`, `scripts/test_robots.py`, `scripts/test_source_works.py` |
| Setup in a region with too few sources: the search by hand | all | tested | `scripts/test_setup_limited.py` |
| Setup: the CV step, the targets, the rules file of the user, the score check with the origin of each reason, the trial | all | tested | `scripts/test_setup_cv.py`, `scripts/test_setup_targets.py`, `scripts/test_setup_rules.py`, `scripts/test_setup_scores.py`, `scripts/test_setup_trial.py` |
| Setup: the mail account and the job browser | all | built, not tested | No run had a real mail account |
| A CV in a script other than Latin: the fixed message, the search is off | all | tested | `scripts/test_short_check.py` |
| The search, the CV and the letter for text in a script other than Latin | all | not in this version | Latin letters only |
| Search: the feed readers, the API readers, the ATS readers, the employer-page reader, the page reader | all | built, not tested live | `scripts/test_job_sources.py`, `scripts/test_fetch_ats.py`, `scripts/test_job_employer.py`, `scripts/test_job_fetch.py`. No test of this repo makes a live request. In the build, setup tested sources of three countries live on 2026-12-26: the section "Regions" has the counts |
| Search: the Adzuna reader | all | built, not tested live | `scripts/test_job_sources.py`. The reader is off until one test with a real key |
| Search: the agents in a browser | all | built, not tested live | `scripts/test_job_agent_sources.py`. The Germany pack has eight job sites for an agent, on by default: the section "Change your sources" names them. No agent read one of them in the build |
| Search: the leakage sample, 3 sources a week that an agent reads in full | all | built, not tested live | `scripts/test_job_leakage.py`, `scripts/test_job_agent_sources.py`. It is on by default, and no agent read a sample in the build |
| Search: the reader of job alert emails | all | built, not tested | `scripts/test_job_alerts.py`. No run had a real mail account |
| Search: the filters, the scores, one job across sources, the daily and the weekly search, the applied roles against the job cards | all | tested | The skill `.claude/skills/job-search/SKILL.md` says how an agent runs a search. `scripts/test_job_flags.py`, `scripts/test_job_scorer.py`, `scripts/test_job_same.py`, `scripts/test_job_pass.py`, `scripts/test_job_run.py`, `scripts/test_job_sweep.py`, `scripts/test_job_applied.py` |
| Search: score the saved roles again after the scoring rules changed (`python3 scripts/job_rescore.py`, `--dry` for the counts only) | all | built, not tested live | `scripts/test_job_rescore.py`. No run called a model |
| The check for instructions in an ad | all | tested | `scripts/test_job_guard.py`, `scripts/test_posting_guard.py` |
| The limits of tokens and of applications | all | tested | `scripts/test_limits.py` |
| CV and letter: the compile and its checks, the checks of one application | all | tested | `scripts/test_latex_build.py`, `scripts/test_verify_application.py` |
| Application by a form: the local test form | Windows with WSL 2 | tested | `scripts/test_apply_form.py` |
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
| `/update` | all | tested | `scripts/test_update.py` |
| The checks before a commit: the scan, the file list, the fixed values | all | tested | `scripts/test_scan.py`, `scripts/test_hooks.py`, `scripts/test_fixed_values.py` |
| The documentation: it names each tool, each command and each skill, and each file that it names is there | all | tested | `scripts/test_docs.py` |
| The readers of the five sources (the optional folder) | all | tested | The tests of the folder `optional/restricted-sources/`, on invented data: one test file for the conditions and one for each reader. One live search for each reader on 2026-12-26: the section "The five sources whose terms forbid automated reading" has the counts |
| Cowork: the tracker skill for Claude Desktop | all | built, not tested | `scripts/test_setup_cowork.py` |
| OpenCode as the agent program | all | built, not tested | No session of OpenCode ran |

### Regions

No region of this version is called "ready" for all professions or for your titles. A test of the build gave the state "ready" for three regions, each for the titles of one invented person on one day, and no more than that. The state of a region is found on your computer, for your titles, on that day: "ready" needs 3 working sources, and 2 of them must be sources of the country itself. If not, the state is "limited" or "by hand only". The Indeed reader counts as a source of the country, because it searches the Indeed site of your country. The LinkedIn reader does not count: LinkedIn has one address for all countries. In each state you can go on with the jobs that you add by hand.

- **Germany** has a source pack, `regions/de/sources.json`. It is not "ready" for all professions. In the test of 2026-12-26, with the titles of a warehouse manager, 4 sources worked, and each of them gave the search job cards: the readers of the Bundesagentur für Arbeit, Glassdoor, Indeed and LinkedIn. No source of the pack file itself gave 5 ads for these titles. The eight job sites of the pack that an agent in a browser reads were not part of that test. One daily search gave 22 job cards. For these titles on that day the state on the test computer was "ready"; this is no promise for your titles. The pack file holds the state of its last test. Setup tests each source again on your computer.
- **The UK** has a source pack, `regions/uk/sources.json`. It is not "ready" for all professions: it was made with the titles of a nurse, and the two working sources of the pack file are for health work. In the test of 2026-12-26, 4 sources worked: NHS Jobs, the job pages of the care employer Priory, and the readers of Indeed and LinkedIn. One daily search gave 36 job cards: 34 from Indeed, 1 from NHS Jobs and 1 from LinkedIn. Priory gave none: it had no ad for these titles in the 3 days of the search. For these titles on that day the state on the test computer was "ready"; this is no promise for your titles. Setup tests each source again on your computer.
- **US, the Nordic countries, remote work:** conventions only, with no source pack. Setup looks for the sources. No test was made for them.
- **Each other country:** setup builds the conventions and the sources on your computer. Tested live for Brazil only: in the test of 2026-12-26, with the titles of an accountant, 4 sources worked (one recruiter, one job board, and the readers of Indeed and LinkedIn). One daily search gave 29 job cards: 19 from Indeed, 8 from the recruiter and 2 from the job board. LinkedIn gave none. For these titles on that day the state on the test computer was "ready"; this is no promise for your titles. No other country was tested live.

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
- **Himalayas:** a link to Himalayas. No pack of this version holds this source. The duty holds when setup adds it.
- **freehire.me:** freehire.me is for your own search only. Show its ads to no other person. The Germany pack holds this source: without a plan of the service, its interface is for personal and non-commercial use.
- **EURES:** if you switch it on, EURES / ELA is named as the source.

## Change your sources

The sources of your pack are in your own file, `my/region/<pack>/sources.json`. Change it with these three commands only, from the root of the repo. PACK is the name of your pack, and ADDRESS is the address of the source as `python3 scripts/setup_sources.py screen PACK` shows it.

- **Add a source:** `python3 scripts/setup_sources.py add PACK JSON`, in a run of `/setup sources`. The easy way: ask your assistant to add the site. It reads the terms of the site first and saves the source with its status.
- **Remove a source that you added:** `python3 scripts/setup_sources.py remove PACK ADDRESS`. A source of the shared pack and a reader of the five sites are not removed: switch them off.
- **Switch a source on or off:** `python3 scripts/setup_sources.py switch PACK ADDRESS on` or `off`. For a reader of the five sites: `python3 scripts/setup_sources.py optional PACK SOURCE READER on` or `off`. A blocked source and a source with no reader have no switch.

Each source that setup finds is on by default, and so is each source of the pack. The status of a source stays as its terms say: a source whose terms are unclear or forbid automated reading is shown as "unclear, on by default" or "forbidden, on by default", with the quoted sentence, and never as "allowed". The use of such a source is your own choice, and you can switch each off. Three more facts of the search:

- robots.txt is asked by the page reader, for each page of a site. It is not asked for a feed, a job API or the list of an employer board, which a service makes for programs.
- The switch of a source is for its list. The search reads the ad page of a job, and the page of an open role in the weekly check, also when the source of that host is off. A blocked host gets no request.
- A source that is read as a list page is read through an outside reader (`r.jina.ai`, a service of another company with no account) when you picked no reader for it. That service sees the address of the list page. `python3 scripts/setup_sources.py outside PACK ADDRESS off` reads the source with the local reader.

The Germany pack reads two feeds beside its other sources: freehire.me, and the RSS feed of the job offers of service.bund.de. The second has the status "unclear" and was not read in the build of this version: one earlier test of its address got no answer.

### The job sites that an agent in a browser reads

The weekly search starts one agent in a browser for each of these sites of the Germany pack. Each is on by default: setup writes the switch into your sources file at the start of the sources step, with no question. You can switch each off with the `switch` command above. The status of a site stays as the pack names it, with the quoted sentence: the switch never makes it "allowed". No agent read one of these sites in the build of this version.

| Site | Status | What was read on 2026-12-28, or before |
|---|---|---|
| StepStone | unclear, on by default | The robots.txt. The page of the terms showed no text of the terms |
| Interamt | unclear, on by default | The robots.txt. It closes the path of the terms, so the terms were not read |
| JOIN | allowed | The terms for candidates, and the robots.txt |
| Wellfound | forbidden, on by default | The terms |
| Welcome to the Jungle | unclear, on by default | Nothing. The page reader could not read the robots.txt of the site, so it opened no page |
| Experteer | forbidden, on by default | The terms |
| t3n | unclear, on by default | The terms, and the robots.txt |
| academics.de | forbidden, on by default | The robots.txt, which holds the deciding sentence. The page of the terms was not found |
| XING | forbidden, on by default | The terms. Its reader is in the folder `optional/restricted-sources/`: see the next section |

The agent reads list pages only and uses no login. The page reader then reads the ad page of each job that the agent found, when the robots.txt of the host permits it. Each of these sites has a second status, for the reader type `pages`, with the same state and the same switch by default. An employer whose career site no script can read is read in the same way: setup saves it with the reader type `browser`, and the weekly search starts one agent for it.

## The five sources whose terms forbid automated reading

This section and the texts of the folder of the readers report what the terms say and what happens in practice. They are not legal advice.

**Notice.** The terms of these five sites forbid automated reading. Most job ads are on these sites, so the search reads them. The readers for them are in the folder `optional/restricted-sources/`, and one reader for each site is on by default, for the packs that the reader is made for (the sections below name them): setup writes it into your sources file with the switch on, and it shows you the text for that source. You can switch each reader off: `python3 scripts/setup_sources.py optional PACK` shows the readers, and `python3 scripts/setup_sources.py optional PACK SOURCE READER off` switches one off. The status of each source stays "forbidden", with the quoted sentence: "on by default" never changes the status to "allowed". Each reader uses no login, reads at a low volume, and has no way around a refusal. The use is your own choice. The project is not connected with these sites, and no site approved it.

**Removal requests.** A site that wants a reader removed sends a removal request to the publisher of the repo: the page of the repo names the account. This version is a private share and has no public address. The first answer to a removal request is the removal of the folder of the readers. The talk comes after.

State of the readers: tested live on 2026-12-26, one search for each reader, with the three job titles of the invented person of `examples/person-de/` for the Germany pack. Each site below has the count of that day. A site can change its answer at any time: a count of one day is no promise for the next day. The readers for Indeed and LinkedIn also read live for Brazil and for the UK on that day: the section "Regions" has the job cards. No other pack and neither of the two browser readers that are off was tested live. You can delete the folder. When the folder is not there, setup writes no such reader and shows no switch, these five sites get no request, and all else works.

For each of the five sites these steps by hand work with no reader:

- Set a job alert on the site. When you connect your mailbox in setup, the system reads the alert emails. It makes no request to the site and does not click the links.
- Add a job by hand: give the employer and the title, the link of the employer, or the text of the ad.

The terms were read on 2026-12-23.

### LinkedIn

Status: forbidden by its terms. User Agreement 8.2 says that the user will not "Develop, support or use software ... to scrape or copy the Services".

Reader: on by default, for each pack. It reads the public job search for visitors. It asks the same library as the reader for Indeed first, with the ad texts, and it needs the same install. Without the library, and for a job title that the library did not reach, it reads the guest search of the site itself. It then reads the ad text of each job that has none, one slow request for each job. A request that the site refuses is left out, and the search goes on: a refusal stops no search for the day. Tested live on 2026-12-28: 22 ads, 17 of them with an ad text, and 14 job cards, in one daily search for Germany with the titles of a warehouse manager and a window of 3 days. In an earlier form the reader stopped for the day after the first refusal: on 2026-12-27 it gave 6 ads.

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

The licence of this repo is the Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International licence (CC BY-NC-SA 4.0). The file `LICENSE` holds the full text. That file is not in the repo yet. The licence permits no commercial use.

The licensor gives two extra permissions. They are separate from the licence, as its section 7(b) permits. They restrict nothing.

1. **Your own job search is non-commercial use.** You may use this repo to search for a job and to apply for a job for yourself, also when the job pays you.
2. **Your documents are yours.** A CV or a letter that you make with this repo belongs to you. You owe no credit for it, and it is not under the licence of this repo.

Some files of this repo are third-party code under the MIT licence. They are outside the licence of this repo. `THIRD-PARTY.md` names each file and holds its notice.

## Labour law: Germany only

The skill `german-labour-law` analyses a problem of an employment under German law: a dismissal, a fixed-term contract, a rejected application and more. Its deadlines, its statutes and its sources are German. It writes each case to the folder `legal` of your personal folder.

A user in another country gets no such skill in this version. Do not use the skill for the law of another country: a wrong date in a legal matter does harm.

The skill analyses. It gives no legal advice, and it does not replace a lawyer.

## Agent programs

Claude Code is required: each model call of a script of this repo goes through it.

An agent program that starts with only the link of the repo gets the file [Install and setup, for an agent](INSTALL-FOR-AGENTS.md). It also says how a program with no slash commands runs setup: it reads `.claude/commands/setup.md` and follows it. That path is built, not tested.

OpenCode: built, not tested. This repo holds no copy of a file for OpenCode and no tool that makes one. OpenCode reads `AGENTS.md` and the skills below `.claude/skills/` by itself. A text that is an agent in Claude Code is a skill in OpenCode: the agent file in `.claude/agents/` holds one line that names the skill file, and the skill file holds the text. No session of OpenCode ran in this version, so expect faults.
