# Glossary

The words of the system. Each word has one meaning. Use the word in bold, and not a word of the line "Not".

## People and folders

**User**:
The person who looks for a job with this system.
_Not_: owner, candidate, client

**Personal folder**:
The folder `my/`. It holds each value of the user, and git ignores it. `scripts/settings.py` knows each path in it.
_Not_: data folder, home folder

**Example person**:
An invented person in `examples/`, with the shape of the personal folder. The tests and the examples use it.
_Not_: test user, demo

**Profile**:
The file `my/profile.json`: the contact data, the targets, the limits and the preferences of the user.
_Not_: settings, config

**Contact data**:
The values of the user that the header of the CV and of the letter shows: the name, the email, the phone, the city with the country, and the optional lines (a LinkedIn address, a GitHub address, a website, other lines). The street and the postcode show only when the rule of the region asks for the full address. They are in the profile, below `person`, and `my/identity.tex` is made from them.
_Not_: personal details, header data

**Line below the name**:
One short line that the header shows below the name. The profile holds a default (`profile.person.tagline`). Each application gets its own line, written for its ad from the facts.
_Not_: headline, slogan, subtitle

**Fact**:
One confirmed statement about the career of the user, with its origin, in `my/facts.md`. A statement that is not there and not in `my/sections/` is not known.
_Not_: claim, detail

## Parts of the system

**Command**:
A text for the agent that the user starts with a slash and a name, such as `/setup`. The commands are in `.claude/commands/`.
_Not_: prompt, macro

**Skill**:
A text for the agent that it uses when the request of the user fits. The skills are in `.claude/skills/`.
_Not_: plugin, recipe

**Tool**:
A script of `scripts/` that runs as one plain command. Each part that must not depend on an agent is in a tool.
_Not_: utility, helper

**Setup**:
The command `/setup` with its nine steps. It saves after each part of a step.
_Not_: install, onboarding

**Open point**:
A thing of setup that is not finished and that stops no work: a step that is not done, too few sources, an open score check. `python3 scripts/setup_check.py` lists each one.
_Not_: issue, warning

**Trial**:
The last step of setup: one application on the local test form, stopped before submission. Its job comes from the search of the same day, or from one small search.
_Not_: demo run, dry run

**Allow rule**:
A rule in the local settings file of Claude Code that lets it run one command of this system with no question. Setup writes the rules only after the yes of the user.
_Not_: permission, whitelist

**Model call**:
One call of a script to the model, through `scripts/model_call.py`. It runs with no settings and with no tool but the ones that the caller names.
_Not_: request, prompt run

**Token**:
A piece of text of about four letters. The use of a Claude plan and each limit of the agents are counted in tokens.
_Not_: credit, word

**Context**:
The text that an agent can keep in mind in one session. A session that is full loses the oldest part.
_Not_: memory, history

**Helper**:
A second agent (a subagent) that a session starts for one long task. It works in a context of its own and gives back a short result. Its tokens count.
_Not_: worker, assistant

**Guard of the personal folder**:
The git repo of its own inside `my/`. With it, no git command of the outer folder takes a file of the user.
_Not_: backup, lock

**Token record**:
The file of the logs folder with one line for each model call of a script. The search agents in a browser are not in it: their tokens are counted in the folder of their search.
_Not_: usage log, cost file

**State of a part**:
How far one part of this version is: tested, built and not tested live, built and not tested, or missing. `docs/states.md` has the state of each part.
_Not_: status, maturity

**Version**:
One release commit. Its name is its date, and `CHANGELOG.md` has one entry for it.
_Not_: release number, build

## Region

**Script (of a language)**:
The letters in which a language is written, for example Latin or Cyrillic. This version works only with languages in Latin letters. In each other place, a script is a tool.
_Not_: alphabet, font

**Region pack**:
The conventions and the job sources of one country, in `my/region/<pack>/`. The shared data of the packs is in `regions/`.
_Not_: locale, country file, market

**Region file**:
The file `my/region/<pack>/region.json`. It holds the conventions of the region: the paper, the date format, the limits of the CV and the letter, and the words that a script looks for in an ad.
_Not_: checklist, conventions file

**State of the region**:
One of three words that say how well the search works in a region: ready, limited, or by hand only. Setup counts the working sources and sets it. After a search, a source whose ads all have a score below the limit of a job card does not count for "ready".
_Not_: status of the country, coverage

**Shipped pack**:
A pack that the repo holds in `regions/`. Setup copies it to the personal folder one time.
_Not_: default pack, template

**Region builder**:
The tool `scripts/setup_region.py` with its command. It builds the conventions of a country that has no shipped pack, each rule with the links of the pages that were read.
_Not_: researcher, generator

## Search

**Source**:
One place that lists jobs: a job board, the job page of an employer, a feed. Each source is one entry in `my/region/<pack>/sources.json`.
_Not_: portal, site, channel

**Reader type**:
The way a source is read: `api`, `pages` or `browser` by a reader of the search, and `alert`, `connector` or `hand` with no request of a reader to the site.
_Not_: method, mode

**Status**:
What the terms of a source say about one reader type: allowed, unclear, forbidden or blocked. Each status has the quoted sentence, its link and the date when it was read.
_Not_: state, permission

**Switch**:
What turns one source on or off, with each reader type of it. Setup writes it with the value "on" for each source that it finds: the source is "on by default", and its status stays. The act of the user changes it: the user can switch each source off, and on again. No agent changes it. Three groups are on by default in this way: the readers of the five sources whose terms forbid automated reading; the job sites of the region pack that a search agent reads, which have the mark "default" in the pack; and each other source that setup finds, when its terms are unclear or forbid automated reading. An allowed source is on with no switch, and a blocked source has none.
_Not_: toggle, opt-in

**Reader**:
The code that reads one kind of source: a feed and API reader, an ATS reader, the employer-page reader, the page reader, or a reader of one of the five sources.
_Not_: scraper, crawler, fetcher

**Page reader**:
The reader that reads one page, `scripts/job_fetch.py`. It is local, and it refuses each address that is not permitted.
_Not_: fetch tool, browser

**Outside reader**:
A service of another company that reads a list page in place of the local page reader. It sees the address of each page that it reads. It is an option of the user for one source.
_Not_: proxy, remote reader

**Block**:
The refusal of a site: a 401, a 403, a 429, a login page or a page with a bot check. A block is a "no" for that one request: the reader leaves the request out and asks the next one. One reader has a second way: for a job title that its library did not reach, also after a refusal, the reader for LinkedIn runs one guest search of the same site.
_Not_: ban, rate limit

**Search agent**:
One agent in a browser that reads the list pages of one source with the reader type `browser`.
_Not_: bot, worker

**Agents search**:
`python3 scripts/job_run.py agents`: the search of the search agents. The weekly search starts it. It reads each source that is on for an agent in a browser, then the leakage sample. It counts against the limit of the agents.
_Not_: browser run, agent pass

**Run list**:
The one file in the folder of the runs with one row of cost and quality numbers for each search. Each search builds it again.
_Not_: report, dashboard

**Score check**:
The last part of the sources step of setup: the user sees real scored ads as a ranked list and names the ads in the wrong place.
_Not_: calibration, review

**Lead**:
One job that a source gave, before it is scored.
_Not_: hit, result

**Lead by hand**:
A job that the user adds as one line of `my/search/inbox.jsonl`.
_Not_: manual job, inbox item

**Alert reader**:
The tool that reads the job alert emails that a site sends to the user, in the mailbox of the user. It is off until the user says yes to "May I read your job mail?". It makes no request to a site and opens no link.
_Not_: mail scraper, inbox reader

**Daily search**:
`python3 scripts/job_run.py daily`: the sources over the last 3 days (the first search of a user: 30 days) and the leads by hand. It gives only new roles.
_Not_: daily run, quick run

**Weekly search**:
`python3 scripts/job_run.py weekly`: the sources over a longer time, and the expiry sweep of the open roles.
_Not_: full run, big run

**Expiry sweep**:
The part of the weekly search that closes each role whose deadline has passed or whose pages are all gone. `python3 scripts/job_sweep.py dry` shows what the next sweep would close and changes no role and no card. `python3 scripts/job_sweep.py undo` gives the roles and the cards of the newest sweep their state from before, for a sweep that closed open roles by a fault.
_Not_: cleanup, purge

**Leakage sample**:
A few sources that agents read in full each week, to find the jobs that the search missed (`scripts/job_leakage.py`). It is on with 3 sources a week, and the agents search reads them. The user sets the number, and 0 turns it off. A source is in it only when an agent in a browser may read it.
_Not_: audit, coverage check

**Scoring rules**:
The file `my/search/scoring-rules.md`. Setup makes it from the CV and the targets of the user. Each ad is scored against it. Without it no job is scored.
_Not_: rubric, short profile

**Title list**:
The file `my/search/title-list.json`: the unusual job titles that mean a target role of the user.
_Not_: aliases, synonyms

**Score**:
A number from 0 to 100 that says how well a job fits the user. The scoring rules give it.
_Not_: rating, grade

**Flag**:
A short warning beside a job or a fact, for example a pay below the lowest pay. A flag drops nothing by itself.
_Not_: error, tag

**Hard requirement**:
A requirement of an ad that is a formal or legal barrier that the user cannot meet, such as a licence of a regulated trade. A role with one is dropped and not scored.
_Not_: knockout, must-have

**Horizon**:
When the job card of a role is worked on: now, next or later. The fit and the company limit set it.
_Not_: priority, urgency

## Applications

**Application**:
One folder below `my/applications/` with the ad, the CV and the letter for one role.
_Not_: submission, case

**Channel**:
The way that the ad names for an application: a form, an email, or another way. An application goes only through it.
_Not_: route, method

**Form browser**:
The browser in which the form of an application is filled. It is the browser that the user uses, with its extension, or a browser with a profile of its own that `scripts/form_browser.sh` starts. With an extension, the user chooses in setup. With no extension, it is the browser with a profile of its own: the user signs in there to each portal, and the agent fills a form through its debugging port (`scripts/form_port.py`).
_Not_: job browser, apply browser

**Forms by hand**:
The fallback way of an application, when no form browser answers: the system prepares the answers and the files, and the user fills the form. The answers are in `my/applications/<folder>/form-answers.md`. In each other case the agent fills the form of the employer in the form browser.
_Not_: manual mode, offline mode

**Answer file**:
The file with the answers for one form, in the folder of its application below `my/applications/`. The user can copy the answers into the form.
_Not_: cheat sheet, form data

**Local test form**:
A form on a page of this computer (`scripts/test-form.html`). The trial fills it, and it sends nothing.
_Not_: demo form, sandbox

**Portal**:
A site of an employer where a person needs an account to apply.
_Not_: job board, source

**Vault**:
A folder of logins in a password manager. The login helper reads the logins of the portals from one vault.
_Not_: safe, password list

**Form answer**:
One answer of the user for a question of a form, saved in the profile under a name. `scripts/apply_form.py` reads it. Setup asks one time for the answers that many forms want. An answer that the profile does not hold is never guessed: the field stays empty when the form does not require it, and a required field blocks the job card with that one question.
_Not_: default answer, fixed answer

**Application email**:
The email of an application whose channel is email: one address, a subject, a text and the attached files of the folder of the application. `scripts/apply_email.py` prepares it, and the mail connection of the session sends it. It is prepared and not sent when the user switched sending off (`profile.email.send`), and when the session has no mail connection that can send.
_Not_: outreach email, draft

**Company limit**:
How many applications one person may send to one company in a time. The limits that the user knows are in `my/search/open-processes.md`.
_Not_: cooldown, spacing rule

**Document list**:
The list of what each certificate and each reference in `my/documents/` is. The user approves it, and `scripts/documents.py` gives a file to attach only from an approved entry.
_Not_: attachment list, index

**Small version**:
A copy of a document with a smaller file size, for a form with a size limit. `scripts/documents.py` makes it.
_Not_: compressed file, thumbnail

**Verifier**:
The check of the CV and the letter of one application against the facts of the user and the region file: the skill `application-verifier` with `scripts/verify_application.py`.
_Not_: reviewer, linter

**Interview guide**:
The one document that prepares the user for one interview, in the folder of its application. `scripts/interview_guide.py` makes its PDF.
_Not_: cheat sheet, briefing, prep file

**Tracker**:
The one record of the applications, one row for each. The default storage is `my/tracker.csv`, and `scripts/tracker.py` reads and writes it.
_Not_: sheet, log

**Stage**:
How far one application is, as a column of the tracker. The first stage is "prepared, not sent".
_Not_: status, step

**Tracker update**:
The run that brings the stages of the tracker up to date. It reads the replies in the mail and the calendar, or the user tells a reply. Both ways can be used together.
_Not_: sync, status check

**Mail label**:
One of three labels in the mailbox of the user for the job mail: `job`, `action`, `rejection`. The names and the IDs are in the profile. Setup makes them after the yes of the user.
_Not_: tag, folder

**Mail connection**:
The connection of the agent program to the mailbox of the user. The other way is the script login: a read-only login that the user makes for the alert reader.
_Not_: mail plugin, inbox access

**Board**:
The task board in `my/board.json`. `scripts/board.py` runs it.
_Not_: kanban, task list

**Job card**:
One card of the board for one job that a search found. Its title has one fixed shape, and `scripts/board.py` is the only place that knows it.
_Not_: ticket, task

**Limit**:
One of the values of the profile for the work of one week or one search. The token limit of the agents search stops work. The limit of applications of one week has no value until the user sets one, and only then it stops work. The other values only warn. `scripts/limits.py` holds them.
_Not_: budget, quota

## For the developer

**Hook**:
One of the three files of `.githooks/` that git runs before a commit, for a commit message and before a push.
_Not_: trigger, guard

**File check**:
The check of `scripts/check_files.py`: it refuses a file of the personal folder and each file that is not on the approved list.
_Not_: lint, filter

**Approved list**:
The file `scripts/approved-files.txt`: each file that may enter the repo.
_Not_: allowlist, manifest

**Scan**:
The check of `scripts/scan.py`: it looks for a value of a person in each file, each file name and each commit. Its output never holds a value.
_Not_: audit, grep

**Private search list**:
A file of the owner of a clone, outside the repo, with the values that the scan must never find. A local git setting names it.
_Not_: blocklist, secrets file

**Fresh reader**:
An agent with no context that reads a small group of rewritten files and reports each trace of a person (`scripts/fresh_reader.py`).
_Not_: reviewer, second reader
