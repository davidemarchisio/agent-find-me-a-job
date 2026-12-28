# Reference: commands, skills and tools

Each line of this file comes from the code: the head of the file and its command line. Run a tool as one plain command from the root of the repo. The head of each tool holds the full text: read it for a detail that this file leaves out.

Exit codes that hold for most tools:

- Exit 0: the command did its work.
- Exit 1: the command failed, or the answer of a question is "no". Its line says why.
- Exit 2: the call is wrong. The tool prints its usage.
- Exit 3: "save and stop". A limit is reached, or the tool refuses.

A tool that differs says so below. PACK is the name of a region pack.

## Commands

A command is a text for the agent, in `.claude/commands/`. You type it in a session of Claude Code.

| Command | File | What it does |
|---|---|---|
| `/setup` | `.claude/commands/setup.md` | Setup. With no word it continues where it stopped. With the name of a step it runs that step: `start`, `computer`, `cv`, `region`, `targets`, `sources`, `accounts`, `forms`, `trial`. `check` tests everything and changes nothing. The parts `browser`, `permissions` and `timer` run alone. The optional parts are `portfolio` and `cowork` |
| `/setup-region` | `.claude/commands/setup-region.md` | The region builder: it reads how people apply in one country and saves each rule with its links. Arguments: the pack and the country. The region step of setup runs it for a country with no shipped pack |
| `/setup-accounts` | `.claude/commands/setup-accounts.md` | The mail parts of the accounts step. `mail`: the question "May I read your job mail?", the senders of alert emails, the read test. `labels`: the three mail labels |
| `/setup-timer` | `.claude/commands/setup-timer.md` | The timer part of setup: the scheduled tracker update, on or `off`. The accounts step offers it with "on" as the proposal, and `/setup timer` runs it alone |
| `/apply` | `.claude/commands/apply.md` | One application, from the ad to the sent application. Argument: the number of a job card or the file of an ad, then the optional word `test`. It fills the form of the employer in the form browser, submits it after its checks, or sends the email. With `test` it fills the local test form only, and nothing is submitted |
| `/apply-email` | `.claude/commands/apply-email.md` | The email of one application whose ad asks for the documents by email: it prepares the email and sends it with the mail connection. Argument: the folder of the application, or `sent` and the folder |
| `/apply-submit` | `.claude/commands/apply-submit.md` | Submits the forms that the application command filled and left open, after one warning and the words `yes, submit`. Only the user starts it |
| `/update` | `.claude/commands/update.md` | Takes the newest version with one pull, then checks the personal folder and the settings |

## Skills

A skill is a text for the agent, in `.claude/skills/`. The agent uses it when your request fits.

| Skill | File | When it is used |
|---|---|---|
| `job-search` | `.claude/skills/job-search/SKILL.md` | You ask for a search, or you give one job to check or to add |
| `application-tailor` | `.claude/skills/application-tailor/SKILL.md` | The CV and the letter for one ad, from your facts |
| `application-verifier` | `.claude/skills/application-verifier/SKILL.md` | The check of the CV and the letter of one application. In Claude Code the agent `.claude/agents/application-verifier.md` reads the same text |
| `tracker-update` | `.claude/skills/tracker-update/SKILL.md` | You say "update the tracker", or you tell about a reply |
| `label-job-emails` | `.claude/skills/label-job-emails/SKILL.md` | You say "label my job emails". It needs a mail connection in the session |
| `interview-simulator` | `.claude/skills/interview-simulator/SKILL.md` | You have an interview: it writes the interview guide |
| `positioning` | `.claude/skills/positioning/SKILL.md` | A kind of role with no ad, and the emails to recruiters |
| `german-labour-law` | `.claude/skills/german-labour-law/SKILL.md` | A problem of an employment under German law. For Germany only |

## Tools of setup

### `scripts/setup_start.py`

The start step: the kind of login, the guard of the personal folder, the system, the script.

- `login`: exit 1 with the stop message, when Claude Code runs with an API key.
- `repo`: make the personal folder and its own repo, with a local identity.
- `system`: find the system and save it: linux, wsl, macos or windows.
- `script cv SOURCE`, `script language TEXT`: find the script. Exit 3: the script is not Latin.
- `off SCRIPT`: switch off the search and the documents in that script.

### `scripts/setup_computer.py`

The computer step: the programs, the hooks, the allow rules, the backup folder, two tests.

- `look [--no-admin] [FEATURE...]`: find each program of `scripts/dependencies.json`, save its place, name what is missing. A FEATURE is `timer`, `sheet`, `pass-cli` or `herdr`.
- `install [--no-admin] [FEATURE...]`: run the installs for the user only.
- `hooks`: turn on the three hooks and prove it with a refused test message.
- `rules`, `rules write`, `rules off`: show the allow rules of `scripts/allow-rules.json`, write them into the local settings file, remove them.
- `backup FOLDER|none`: save the backup folder.
- `pdf [LANGUAGE [TEXT]]`: compile a test PDF in the language of the CV.
- `browser`: start the search browser on a local test page.

On Windows with no WSL each command stops.

### `scripts/system.py`

It finds the system of this computer and a browser for the search agents.

- `detect`: print what is found, as JSON.
- `save`: write it to the computer file. A value that is set stays.

### `scripts/setup_cv.py`

The CV step: from one read of the CV file to the profile, the facts and a compiled CV.

- `text FILE`: print the text of the CV file. Exit 1: the file gives no text.
- `read`: take the read of the CV as JSON from standard input, and save it as the draft. A read of another form is refused, also for a field that the form does not name.
- `flagged`, `answer ID ...`, `skip`, `add ID TEXT`: the flagged facts and their answers.
- `contact`, `identity`: the contact data and the languages go to the profile; make `my/identity.tex` again.
- `write [--over]`, `compile`, `accept`: write the facts, the sections and the CV file; compile; record the accept of the user.
- `documents`, `document NAME KIND LABEL`: the files of the documents folder and their labels.
- `check`: exit 0 when the profile of the step passes. Exit 1: each problem.
- `parts`: after a restart, each part that is saved.

With no argument it prints its head, with the form of the read.

### `scripts/setup_interview.py`

The interview of the CV step, for a user with no CV file.

- `paste`, `questions`, `answer KEY TEXT`, `later KEY`, `job`, `job placement`, `show`, `order`, `open`.
- `ready`: exit 0: the interview can end. Exit 1: what is missing.

### `scripts/setup_pack.py`

The region step for a user whose country has a shipped pack.

- `notice`, `approve`: the one notice before the first costly step, and the record of the yes to it.
- `copy [--over]`: copy the shipped pack to the personal folder. Exit 1: no shipped pack covers the country.
- `rules`, `rules cv`, `rules letter`, `rules all`: the rules for the screen.
- `rule TOPIC TEXT`, `value TOPIC NAME NUMBER`: save a change in the copy of the user.
- `photo [yes | no]`, `sample`, `documents`, `tokens NUMBER`, `accept`.
- `check`: exit 0 when the step is done.

Exit 3: the token limit of the agents is reached.

### `scripts/setup_region.py`

The region builder: it writes the conventions of a country into the region file of a pack, each rule with the links of the pages that were read.

- `pack [COUNTRY]`: name the pack of a country: "shipped" or "new".
- `start [PACK [COUNTRY]]`: begin a run, or go on with the run that was stopped.
- `fetch PACK URL KIND [--plain]`: the text of one page, through the page reader. KIND is `service`, `university` or `employer`.
- `rule PACK TOPIC JSON`, `words PACK JSON`, `documents PACK JSON`: save one rule, the word lists, the documents.
- `rules PACK [all]`: the screen of the region step.
- `tokens PACK NUMBER`, `end PACK`, `accept PACK`.

Exit 3: the limit is reached.

### `scripts/setup_targets.py`

The targets step: the titles, the title levels and the first scoring rules.

- `propose`, `show`, `accept [--over]`: the proposal of the titles, on standard input as JSON.
- `pay AMOUNT CURRENCY PERIOD`, `pay skip`: the lowest pay.
- `rules [--over]`, `rules show`: check and save the scoring rules, on standard input.
- `check`: exit 0 when the step is done.

With no argument it prints its head, with the form of the proposal.

### `scripts/setup_rules.py`

The rules file of the user, `my/rules.md`.

- `make`, `add TEXT`, `show`.
- `check`: exit 0: the file is there. Exit 1: it is not.

### `scripts/setup_sources.py`

The tool of the sources step: it saves each checked source, counts against the two limits, and keeps the log of each address that a run asks for.

- `start [PACK [COUNTRY]]`, `end PACK`: begin and end a run.
- `fetch PACK URL [--plain]`: the text of one page, through the page reader.
- `may PACK READER URL`: for an agent in a browser. Exit 0: it may open the address. Exit 1: it may not.
- `add PACK JSON`: save one checked source.
- `read PACK ADDRESS`, `test PACK ADDRESS [--region N,N] [--job N,N] [--links-page URL] [--form]`: the test "a source works".
- `task PACK ADDRESS`, `read PACK ADDRESS --lines`: the same test for a browser reader of the five sites that is on. `task` prints the task of the agent, and `read --lines` takes the lines of the agent from standard input.
- `tokens PACK NUMBER`.
- `log PACK [--all]`: each address of the log. Exit 1: a line names a host of the five sites that no reader of the pack is on for.
- `screen PACK`: the sources in four groups.
- `switch PACK ADDRESS show|on|off`, `remove PACK ADDRESS`, `outside PACK ADDRESS on|off`.
- `optional PACK`, `optional PACK SOURCE READER on|off`: the readers of the five sites.

Exit 3: a limit is reached.

### `scripts/setup_limited.py`

Setup in a region with too few sources, and the jobs added by hand.

- `text [PACK]`: the fixed text for the state "limited" or "by hand only".
- `files`: make the empty file of the jobs added by hand and the empty file of the open processes.
- `link URL`: the visible text of the page of a link that the user gave, through the page reader. Exit 1 when the page reader did not read the page: the link can still be saved.
- `form URL`: for the apply page of an ad, before the form browser opens it. Exit 1 when the page is on a site of a job source that is off. It makes no request.
- `lead --company NAME --title TITLE [--url URL] [--location PLACE] [--text-file FILE]`: save one job added by hand.
- `status [PACK]`: the state, the counts and each open point.
- `trial [PACK]`: what the trial uses. Exit 1 when no job was added by hand.

### `scripts/setup_scores.py`

The score check of setup.

- `list [PACK]`: the ranked list of the check.
- `round none`, `round N,N,...`: the answer of the user.
- `again`: score the ads of the check again with the scoring rules of now.
- `status`: the state of the check and its file.

### `scripts/setup_browser.py`

The job browser part of the accounts step: the form browser, its port and its device ID.

- `defaults`, `look`, `list`, `use NUMBER`, `marker`, `by-hand`.
- `device ID MARKER`: exit 1: the marker tab is not in the form browser, and nothing is saved.

Exit 1: a value is missing, the browser does not answer, or the marker tab is not there.

### `scripts/setup_trial.py`

The trial of setup: it keeps the approval, counts the tokens, and prints the last screen.

- `plan [PACK]`, `approve`, `usage before FIVE WEEK`, `usage after FIVE WEEK`, `mark search [TOKENS]`, `mark application [TOKENS]`, `limits accept`.
- `end [PACK]`: the last screen. Exit 1: the application is not marked, or the tracker has no row with the stage "prepared, not sent".

### `scripts/setup_state.py`

The state of setup: what each step kept, what is open, and what repeats.

- `status`: each step with its state and its parts, then the next step.
- `later STEP`, `changed STEP [--save]`, `done STEP`.
- `edited PATH...`: exit 1 and the difference, when the user edited a file since the last record.
- `record TEXT [PATH...]`: record a part in the repo of the personal folder.

### `scripts/setup_check.py`

The check of setup: it tests everything, changes no file, and prints no value of the user. No argument. Exit 1: a test failed. An open point gives no exit code.

### `scripts/setup_portfolio.py`

The optional part "portfolio".

- `start`, `project NAME`, `compile`.

### `scripts/setup_cowork.py`

The optional part "cowork": the tracker skill for Cowork, made from `scripts/cowork-skill.md`, and the copy hook.

- `skill`, `hook on FOLDER`, `hook off`, `copy`.

## The settings and the limits

### `scripts/settings.py`

The only reader, the only writer and the only place that knows a path.

- `get KEY`: print a value. Exit 1: the value is missing, or the field is not known.
- `set KEY VALUE`: save a value.
- `clear KEY`: remove a value. A field that is not in the file changes no file.
- `check`: test the settings files. Exit 1: each problem, by the name of its field.
- `env`: the paths as lines for a shell.

A key is a file name and a field: `profile.person.email`, `computer.ports.form_browser`. A key of a region pack holds the pack name: `region.<pack>.countries`.

### `scripts/limits.py`

The limits of the profile.

- `status`: the values, what this week used, and what each limit does.
- `application`: exit 0: one more application may start; with no limit in the profile, this is always the answer. Exit 3: the limit that the user set is reached.
- `agents`: exit 0: the agents search may go on. Exit 3: save and stop.

## Tools of the search

### `scripts/job_run.py`

The daily and the weekly search, and the agents search.

- `daily [--senior]`, `weekly [--senior]`, `agents [--senior]`.
- `due`: which search "a search" means today, in one line whose first word is `weekly` or `daily`. It is the weekly search when the last weekly search is 7 or more days old, or when none ran yet. It runs no search.

A search prints the log of the search as one JSON text, then the run list. The agents search ends with exit 3 when no tokens of the week are left. Without scoring rules no search starts.

### `scripts/job_rescore.py`

Score the saved roles again with the scoring rules of now.

- No argument: score. `--dry`: print the number of roles and of model calls, and change nothing.

No token value stops the run. Exit 0: each role was scored. Exit 3: an error stopped the scoring, or the model gave no score for some roles. Exit 1: nothing was scored.

### `scripts/job_sweep.py`

The dry run and the undo of the expiry sweep.

- `dry`: print each role that the next sweep would close.
- `undo [RUN]`: give the roles and the cards of one sweep their state from before.

Exit 1: no state file, no sweep, or no sweep with that stamp.

### `scripts/job_same.py`

One job across cities, spellings, titles and sources.

- `check "<Company>" "<Title>" [--ad <file>]`: before a card that the user adds by hand. Exit 0: no match. Exit 1: a match, one line for each. Exit 2: no check was possible.
- `dupes [--apply]`: the job cards that are twins. `--apply` keeps one card of each group (a card that is done, if not a card in work, if not the oldest) and closes each other card of the group that is still `todo`.

### `scripts/job_cards.py`

The job cards of the board: one card for each ranked job of a search.

- `<card id> [database]`: print the saved row of a card as JSON. Exit 1: no row.
- `needs-check [database]`: print the roles that the user must judge by hand.
- `send-after`: move each todo card that a company spacing limit held back in the horizon "later", and whose day "send after" has passed, to "now" or to "next", as its fit says. It prints one line for each card.

### `scripts/job_applied.py`

The applied roles of the search, and the check "never send one application twice".

- No argument: print how many applied keys the tracker and the board give. Each first word but `check` does the same: the tool has no usage and no exit 2.
- `check [--card NUMBER] [--company NAME --role TITLE]`: exit 3: the application was sent before. Exit 0: it was not sent.

### `scripts/job_outcomes.py`

Outcomes by source and fit band. No argument: print the table. Exit 1: no search ran yet. An argument is not read.

### `scripts/job_aliases.py`

Builds and reviews the title list with a model.

- `build`: ask the model for the titles of each track. With no title list yet, the list is written at once. With a list, the answer is saved as a proposal.
- `review`: ask the model what to add or to remove; the answer is saved as a proposal.
- `accept`: apply the proposal that the user has read.
- `check`: print a warning when the list is old.

Exit 1: the command did not do its work (no proposal for `accept`, no list for `review`, no usable answer of the model, a file that cannot be read); one line says why. A wrong call prints the head and ends with exit 1.

### `scripts/job_leakage.py`

The leakage sample. No argument: the sample of this week, one JSON line for each source. It starts no agent. An argument is not read. The sample is on with 3 sources a week (`profile.search.leakage_sample`; 0 turns it off). The agents search reads it, and its log `pass.json` holds the report in the field `leakage`. Exit 1: the sample is on and has no source, or a setting cannot be read.

### `scripts/job_alerts.py`

The alert reader: the jobs of the job alert emails. Built, not tested.

- `text`, `permit yes|no`, `senders ADDRESS...`, `login`, `find [--days N] WORDS`, `connect script|connector`, `take`, `read [--days N]`, `waiting`.

Without the yes of the user, each command but `text`, `permit` and `waiting` refuses. With the mail label of the user (`profile.alerts.label`), each mail under that label is read, whatever its sender is. With no label, only the mails of the saved senders are read.

### `scripts/job_agent_sources.py`

The search agents: one agent in a browser for each job site that no script can read, and for the career site of each employer that setup saved with the reader type `browser`.

- `--only NAME[,NAME] [--days N]`: one live agent for each named source. It uses tokens. The weekly search starts the agents search itself. Exit 2: the call is wrong, or a NAME is the name of no source; one line names it, and no agent starts.

### `scripts/job_sources.py`

The feed and API readers.

- `PACK [--since YYYY-MM-DD] [--all-titles] [--live-test]`: one status line as JSON for each source, then one line for each job.

Exit 1: the pack cannot be read.

### `scripts/fetch_ats.py`

The ATS readers: the open jobs of each employer board of a pack.

- `PACK [--since YYYY-MM-DD] [--all-titles]`: the same output form.

### `scripts/job_employer.py`

The employer-page reader: the open jobs on the pages of a site, by configuration.

- `PACK [--since YYYY-MM-DD] [--all-titles]`: the same output form.

### `scripts/job_scorer.py`

The scorer: one model call for each batch of ads.

- `record`: save the state of the sources as the build state of the scoring rules. A wrong call prints the head and ends with exit 1.

### `scripts/sources.py`

The status of the sources, and the one list of hosts that are not read.

- `check PACK`: exit 1: each problem of the sources file.
- `status PACK`: address, reader type, status as it is shown.
- `list PACK`: the hosts that are not read: host, reader type.
- `may PACK READER URL`: exit 0: the reader may open it. Exit 1: it may not.
- `switch PACK ADDRESS READER on|off`.

### `scripts/robots.py`

The robots.txt check and the client name: the one place that each reader uses. The page reader asks robots.txt for each page; the readers of the feeds, the job APIs and the employer boards do not ask it.

- `URL`: for an agent in a browser. Exit 0: permitted. Exit 1: forbidden. Exit 2: the call is wrong (not one address), and nothing was asked.

A wrong call prints the head and ends with exit 1.

### `scripts/source_works.py`

The check "a source works", and the state of a region.

- `state PACK COUNTRY`: save the state of the pack and print it.

### `scripts/run_metrics.py`

The run list, `runs.md` in the folder of the runs.

- `record <run folder>`: add this session to the run, then rebuild the list. A daily and a weekly search add their own session by themselves.
- `render`: rebuild the list only. It reads the file of mistakes of each search again (`faults.jsonl` in the folder of the search): the notes of the row say "mistakes N".
- `fault RUN "WHAT" [CARDS [agent|user]]`: add one mistake of a search to its file of mistakes, then rebuild the list. RUN is the name of the folder of the search, and CARDS are card numbers with commas. Exit 1: no search has this name, or a value is missing.

A wrong call prints the head and ends with exit 1.

### `scripts/job_guard.py`

The check for instructions in an ad, in three languages.

- `[--in FILE] [--html|--text] [--out FILE] [--json]`: the cleaned text and the findings.

### `scripts/posting_guard.py`

Third-party code (MIT, see `THIRD-PARTY.md`): the check that `scripts/job_guard.py` extends. The same options. Exit 0 when the input could be read. Exit 2 when the file of `--in` cannot be read.

### `scripts/text_script.py`

The script of a text.

- `FILE`: exit 3 with the reason, when the text of the file is mainly in a script that the user switched off. Exit 1: the file cannot be read.

### `scripts/browser.sh`

One browser for each search agent, with its own profile and its own debugging port.

- `start PORT`, `stop PORT`, `self-test`.

A wrong call prints the usage and ends with exit 1.

### Modules with no command

| File | What it is |
|---|---|
| `scripts/job_pass.py` | One pass of the search: take the leads in, score each waiting role, rank the open roles |
| `scripts/job_fetch.py` | The page reader: it reads one page of a job site, and it refuses what is not permitted. Its command: `read URL` prints the text of one page, `status URL` prints the status of one plain request, exit 3 says that the address is forbidden or blocked |
| `scripts/job_flags.py` | The filters of the search that need no model |
| `scripts/job_state.py` | The SQLite state of the search: the tables, the key of a job, the dated copies |
| `scripts/job_spacing.py` | The company limit of the search |
| `scripts/job_levels.py` | The title levels of the profile |
| `scripts/job_language.py` | The language of an ad, from lists of common words |
| `scripts/page_decode.py` | Third-party code (MIT): decode a saved web page by the charset that it declares |

## Tools of an application

### `scripts/apply_form.py`

The answers of a form, the answer file of "forms by hand", and the local test form.

- `answer KEY...`: print the answers as JSON. Exit 3: the profile holds no answer for one field or more. The saved answers are printed, and each other field is named.
- `remember KEY VALUE`: save an answer that the user gave, for each later form.
- `by-hand FOLDER [KEY...]`: write the answer file of the application.
- `page`: show the local test form, `scripts/test-form.html`, at a free port. Exit 1 says that a form was submitted.

### `scripts/apply_email.py`

The email of an application. Built, not tested.

- `prepare FOLDER --to ADDRESS --subject "..." --language CODE --company "..." --role "..." [--attach FILE ...]`: the text comes on standard input.
- `show FOLDER`, `send FOLDER`, `sent FOLDER`. `send` prints the email as one JSON line for the mail connection of the agent, one time for the email as it is.

Exit 3: the tool refuses, and its line says why. With `profile.email.send` set to `off`, `send` refuses. The tool sends nothing itself.

### `scripts/latex_build.py`

The one compile script.

- `compile FILE [--pages N]`: compile twice, then check the page limit, the fonts and the text of the PDF. Exit 1: the PDF did not pass, and no PDF stays.
- `escape`: the text of standard input with each special character of LaTeX escaped.

### `scripts/verify_application.py`

The checks of one application that a script can make.

- `FOLDER`: each line of the output is `passed:`, `FAILED:` or `CHECK:`. Exit 0: no line with FAILED. Exit 1: one or more.

### `scripts/documents.py`

The documents to attach, and the document list.

- `add FILE --kind KIND --label LABEL`, `remove FILE`, `list`, `approve`, `small`.
- `pick FILE... [--max-kb NUMBER]`: print the path of each named file. Exit 1: no file is given, and the output is empty.

Exit 2: the call is wrong, or a file cannot be read.

### `scripts/batch.py`

Batch applications: one session for each job card, side by side in tmux.

- `start [test] CARD...`, `sent CARD...`, `loop [CYCLES]`.

A session runs in the automatic permission mode; `computer.batch.permissions` with the value `ask` changes that. The loop starts 5 cards of the horizon "now" in a cycle and waits 480 seconds (`computer.loops.batch_sessions`, `computer.loops.batch_pause_seconds`).

Exit 3: the limit of applications of the week that the user set is reached; with no value there is no such limit. Exit 1: an error of the settings, the tracker or the batch.

### `scripts/batch_herdr.py`

The same in Herdr. Built, not tested by a user. It runs only after `computer.batch.program` is `herdr`.

- `start [test] CARD...`, `sent CARD...`, `waiting CARD...`, `loop [CYCLES]`. The loop starts 9 cards of each horizon in a cycle, in the order of the board, and waits 600 seconds (`computer.loops.herdr_sessions`, `computer.loops.herdr_pause_seconds`).

### `scripts/form_browser.sh`

Starts the form browser when nothing answers on its port. No argument. Exit 0: the browser answers. Exit 1: a value is missing, or the browser did not answer.

### `scripts/fill_login.js`

The login helper, an option: it types a login from a password manager into the open login tab of the form browser.

- `node scripts/fill_login.js "<item title>" [--port N]`
- `node scripts/fill_login.js --create "<item title>" --url "<portal URL>" --email <address> --yes <host> [--port N]`

It prints `ok` (exit 0) or `failed: <code>` (exit 1). Exit 2: the usage is wrong. The first lines of the file explain each code.

### `scripts/interview_guide.py`

- `render FILE.md`: make the PDF of an interview guide. Exit 1: it was not made, and no PDF stays.
- `page URL`: the text of one web page, through the page reader. Exit 1: the page was not read.

### `scripts/outreach.py`

The emails to recruiters and the contact log.

- `check KIND FILE`: exit 1: the email is not ready.
- `log --date DATE --firm FIRM --person PERSON --kind KIND [--role ROLE] [--channel CHANNEL] [--state STATE] [--note NOTE]`, `list`.

### `scripts/session_title.py`

The hook that names a session of Claude Code after its job card. `.claude/settings.json` calls it at each prompt. It always ends with exit 0.

## The tracker and the board

### `scripts/tracker.py`

The tracker: one row for each application.

- `add --company "..." --role "..." [--date YYYY-MM-DD] [--contact ...] [--method ...] [--stage ...] [--notes ...]`
- `list`, `stages`, `no-news`.
- `reply --company "..." --role "..." [--stage ...] [--closed]`: the user tells a reply.
- `prepare-update`, `finish-update`: the two commands of the update run by mail.
- `set-stage [--file FILE]`: write the stages of an evidence file.
- `sync`: retry the rows that an earlier run could not write.

An error ends with exit 1 and a line that starts with "Error:".

### `scripts/tracker_timer.py`

The scheduled tracker update. Linux and WSL only. Built, not tested.

- `on --day DAY --hour HOUR`, `off`, `status`, `run`.

Exit 3: the timer cannot be used here, or the user did not permit the reading of the job mail.

### `scripts/tracker_sheet.py`

No command. The Google Sheet storage of the tracker: the second storage. Built, not tested. Its head lists the steps that switch it on.

### `scripts/list_spam.py`

- `[DAYS]`: the threads of the Spam folder of the last days, one line for each. The default is 2 days. Exit 3: the Spam folder was not read: the user gave no yes, the mail login is missing, or the mail login was refused.

### `scripts/board.py`

The launcher of the board, and the one place that knows the title of a job card.

- `<command> [args]`: run a board command. With no command: the list of the commands.
- `serve <port>`: show the page of the board, `scripts/board.html`.

The board commands: `add`, `list`, `ready`, `show`, `claim`, `move`, `done`, `block`, `note`, `edit`, `reorder`, `rm`, `serve`, `file`. A wrong call ends with exit 1.

### `scripts/board.js`

Third-party code (MIT, see `THIRD-PARTY.md`): the board itself. Run it through its launcher, `scripts/board.py`.

## Labour law, for Germany only

### `scripts/law_deadline.py`

Deadlines and notice periods of German labour law. Arithmetic only.

- `deadline --event DATE --length 3w --state STATE`, or `--type NAME` in place of `--length`.
- `notice --received DATE [--start DATE] [--by employer|employee] [--trial]`
- `types`, `states`.

### `scripts/law_norm.py`

The current text of a German federal norm.

- `"§ 4 KSchG" [--absatz N] [--satz N]`, `--list`.

Exit 0: found. Exit 1: the norm was not found. Exit 2: bad input, a refusal or a network error.

## The model call

### `scripts/model_call.py`

The one place that starts a model call.

- `[--source NAME] [--model NAME] [--tools LIST] [--allowed LIST]`: the prompt comes on standard input, and the answer goes to standard output.

## The update

### `scripts/update.py`

Six steps: stop at a local change, note the commit, one pull, the tests of the personal folder, the check of the settings, and the one command that returns. No argument. Exit 0: this folder has the newest version and each check passed.

## Tools for a developer

| Tool | What it does | Exit codes |
|---|---|---|
| `scripts/run_tests.py` | Runs each test file of `scripts/`, then of each folder of `optional/`. `-v`: one line for each test | 0: each test passed. 1: a test failed |
| `scripts/container_tests.py` | Runs all tests in the Linux container of `scripts/Containerfile`, with no network | The result of the tests. 2: no container program answers |
| `scripts/clean_computer.py` | The clean-computer test: `[--container] [REPO]`. A fresh clone under an empty home folder | 0: each step passed. 1: a step failed. 2: the arguments are wrong, or no container program answers |
| `scripts/check_files.py` | The file check of the hooks. With no argument: the git index. With one argument: the tree of that commit | It ends with a message when a file is refused |
| `scripts/scan.py` | The scan of the gate: `scan.py`, `scan.py COMMIT`, `scan.py --message FILE`, `scan.py --commits REV..` | It ends with a message when it has a finding |
| `scripts/fresh_reader.py` | The fresh reader: `make FOLDER FILE...`, `check FOLDER REPORT`, `shared REWRITTEN SOURCE_ROOT SOURCE`. Its task text is `scripts/fresh-reader-task.md` | `check`: 0 when each planted hint is found and nothing else. A wrong call prints the head and ends with exit 1 |
| `scripts/make_cv_file.py` | Makes the CV file of an example person from its text: `TEXT_FILE PDF_FILE` | A wrong call prints the head and ends with exit 1 |
| `scripts/writes.py` | No command. The write test: it runs a command under an empty home folder and names each file that it writes | |

## The readers of the optional folder

These files are in `optional/restricted-sources/`. The search runs a reader as a command. Nothing in the base install imports this folder.

| File | What it is | Commands |
|---|---|---|
| `optional/restricted-sources/conditions.py` | The eight conditions of the readers, as code. No command | |
| `optional/restricted-sources/linkedin.py` | The reader for LinkedIn: the library of the script reader first, then the guest search of the site for the titles that the library did not reach | `search PACK DAYS`, `page URL`. Exit 3: blocked or refused. Exit 1: each other problem |
| `optional/restricted-sources/arbeitsagentur.py` | The reader for the Bundesagentur für Arbeit | `search PACK DAYS`, `page URL`. The same exit codes |
| `optional/restricted-sources/indeed.py` | The script reader for Indeed | `search PACK DAYS`, `page URL`. Exit 3: refused. Exit 1: each other problem |
| `optional/restricted-sources/glassdoor.py` | The script reader for Glassdoor | `search PACK DAYS`, `page URL`. Exit 3: refused. Exit 1: each other problem |
| `optional/restricted-sources/script_reader.py` | The reader behind the two files above, and the first part of the reader for LinkedIn: one search through a library that is installed, not copied. No command of its own | |
| `optional/restricted-sources/install_script_reader.py` | The install step for that library | No argument: say if the install is needed. `run`: install. Exit 3: no switch, so nothing was installed. Exit 1: the install failed |
| `optional/restricted-sources/browser_agent.py` | The browser reader for Indeed, Glassdoor and XING: the task and the rules for one agent in a browser | `task SOURCE PACK DAYS` (exit 3: no search now), `may SOURCE PACK URL` (exit 0 or 1), `blocked SOURCE`, `leads SOURCE PACK` |

## Data files of the tools

| File | What it holds |
|---|---|
| `scripts/dependencies.json` | The dependency list of the computer step |
| `scripts/allow-rules.json` | The allow rules that the repo ships, by purpose |
| `scripts/write-places.json` | The named places: the only places where the system may write |
| `scripts/approved-files.txt` | The approved list: each file that may enter the repo |
| `scripts/public-names.json` | The list of public names that the scan permits |
| `scripts/scan-exceptions.json` | The one exception list of the scan |
| `scripts/shared-values.json` | The list of shared values of the fresh reader |
| `examples/invented-values.json` | The invented values that the scan permits |
| `regions/default-rules.json` | The careful default of each topic of a region |
| `regions/ad-words.json`, `regions/language-words.json`, `regions/login-words.json` | The shipped word lists of the packs |
