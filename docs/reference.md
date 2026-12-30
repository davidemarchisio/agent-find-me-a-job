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
| `/setup` | `.claude/commands/setup.md` | Setup. With no word it continues where it stopped. With the name of a step it runs that step: `start`, `computer`, `cv`, `region`, `targets`, `sources`, `accounts`, `forms`, `trial`. `check` tests everything and changes nothing. The parts `browser`, `helper`, `permissions` and `timer` run alone. The optional parts are `portfolio` and `cowork` |
| `/setup-region` | `.claude/commands/setup-region.md` | The region builder: it reads how people apply in one country and saves each rule with its links. Arguments: the pack and the country. The region step of setup runs it for a country with no shipped pack |
| `/setup-accounts` | `.claude/commands/setup-accounts.md` | The mail parts of the accounts step. `mail`: the question "May I read your job mail?", the senders of alert emails, the read test. `labels`: the three mail labels |
| `/setup-timer` | `.claude/commands/setup-timer.md` | The timer part of setup: the scheduled tracker update, on or `off`. The accounts step does not offer it before its one run on a real mailbox: you start it by name, with `/setup timer` |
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
- `repo`: make the personal folder and its own repo, with a local identity. For a new repo, it saves the time of your message that started setup: the tokens of setup are counted from there.
- `system`: find the system and save it: linux, wsl, macos or windows.
- `agent`: one line with the hook events and the plugins of your own agent program that run in this folder (Claude Code: the settings file of the home folder and the local settings file of this folder), and the way to switch them off for this folder only. It changes no file.
- `take FILE`: copy your CV file into the folder `my/documents/`, readable for you only, and print the path of the copy. On WSL the path can have the form of Windows. A file of that name with another content is not overwritten.
- `script cv SOURCE`, `script language TEXT`: find the script. Exit 3: the script is not Latin.
- `off SCRIPT`: switch off the search and the documents in that script.

### `scripts/setup_computer.py`

The computer step: the programs, the hooks, the allow rules, the backup folder, two tests.

- `look [--no-admin] [FEATURE...]`: find each program of `scripts/dependencies.json`, save its place, name what is missing. A FEATURE is `timer`, `sheet`, `pass-cli` or `herdr`.
- `install [--no-admin] [FEATURE...]`: run the installs for the user only.
- `hooks`: turn on the three hooks and prove it with a refused test message.
- `rules`, `rules write`, `rules off`: show the allow rules of `scripts/allow-rules.json`, write them into the local settings file, remove them.
- `backup FOLDER|none`: save the backup folder. On WSL the folder can be a path in the form of Windows. `scripts/backup.py` makes the backups in it.
- `pdf [LANGUAGE [TEXT]]`: compile a test PDF in the language of the CV.
- `browser`: start the search browser on a local test page.

On Windows with no WSL each command stops.

### `scripts/system.py`

It finds the system of this computer, a browser for the search agents and the form browser. Firefox (version 150 or newer, not the Snap package) comes last. `sign search|form` is for the scripts that start or ask a browser: it prints how that browser answers on its port. `start` is for `scripts/form_browser.sh`: it prints the options of the start.

- `detect`: print what is found, as JSON.
- `save`: write it to the computer file. A value that is set stays.
- `tool`: print the program of the browser tool. Exit 1, with one line: it is not installed, or it is too old.
- `ready search|form`: exit 1, with one line, when the search agents or the forms have no browser to start.

### `scripts/setup_cv.py`

The CV step: from one read of the CV file to the profile, the facts and a compiled CV.

- `text FILE`: print the text of the CV file. Exit 1: the file gives no text.
- `read`: take the read of the CV as JSON from standard input, and save it as the draft. A read of another form is refused, also for a field that the form does not name. A language that no line of the read holds gets one line in the section `languages` or `skills`, so that the CV prints it.
- `flagged`, `answer ID ...`, `skip`, `add ID TEXT`: the flagged facts and their answers. A fact is flagged when it is unclear or concluded, never for a missing number. `skip` keeps each flagged fact as the CV has it.
- `open`: open the compiled CV, and print its place in the form that the system opens (on WSL the path of Windows).
- `contact`, `identity`: the contact data and the languages go to the profile; make `my/identity.tex` again. The contact data holds the optional lines of the header too: `linkedin`, `github`, `website` and the list `extra`. After a change of a value of `profile.person`, `identity` is the one command that brings it into the documents.
- `line FIELD [VALUE]`: save one value of the contact data and make `my/identity.tex` again. With no value: remove the field. The name cannot go.
- `fact PLACE TEXT [--line L] [--over]`: after the CV step, one fact that you say. With `--line L` you change a fact: the text takes the place of line L of that list, and of the row of `my/facts.md` that holds the words of the old line. PLACE is the name of a file of `my/sections/` with no ending (a section with one list), or that name, a dot and the number of a job (`experience.2`). The command writes the line into the section and the fact into `my/facts.md` with the origin "said by the user" and the day, compiles the CV, and marks each step that repeats: its last line names them.
- `restyle [--over]`: for the sections of an older setup. Each job gets the heading of the style (`\cvrole`), each line with no bold part gets a bold first word, and the list of a job gets the space after it. No word changes. A line of the read can hold `**` around a bold part and a `tag`: the head of the tool names the tags.
- `write [--over]`, `compile`, `accept`: write the facts, the sections and the CV file; compile; record the accept of the user. The last line of `compile` counts the lines of the CV file that the compiled CV does not hold.
- `missing`: print each such line: the compiled CV holds at most half of its words. A line that was left out on purpose is in the list too.
- `documents`, `document NAME KIND LABEL`: the files of the documents folder and their labels. The CV file that setup read is not listed: it needs no label.
- `check`: exit 0 when the profile of the step passes. Exit 1: each problem.
- `parts`: after a restart, each part that is saved.

With no argument it prints its head, with the form of the read.

### `scripts/setup_interview.py`

The interview of the CV step, for a user with no CV file.

- `paste`, `questions`, `answer KEY TEXT`, `later KEY`, `job`, `job placement`, `show`, `order`, `open`.
- `ready`: exit 0: the interview can end. Exit 1: what is missing.

### `scripts/setup_pack.py`

The region step for a user whose country has a shipped pack. Each command but `copy` works for a pack that the region builder made too, after the run of the builder ended.

- `notice`, `approve`: the one notice before the first costly step, and the record of the yes to it.
- `copy [--over]`: copy the shipped pack to the personal folder. Exit 1: no shipped pack covers the country.
- `rules`, `rules cv`, `rules letter`, `rules all`: the rules for the screen.
- `rule TOPIC TEXT`, `value TOPIC NAME NUMBER`: save a change in the copy of the user. The screens name each rule in plain words, and TOPIC is that name in quotes or the name in the file.
- `not-applied TOPIC TEXT`: mark one rule as not applied in full by this version, with one sentence. The screen of the rules shows each marked rule.
- `photo [yes | no]`, `sample`, `documents`, `tokens NUMBER`, `accept`.
- `check`: exit 0 when the step is done.

Exit 3: the token limit of the agents is reached.

### `scripts/setup_region.py`

The region builder: it writes the conventions of a country into the region file of a pack, each rule with the links of the pages that were read.

- `pack [COUNTRY]`: name the pack of a country: "shipped" or "new".
- `start [PACK [COUNTRY]]`: begin a run, or go on with the run that was stopped.
- `fetch PACK URL KIND [--plain]`: the text of one page, through the page reader. KIND is `service`, `university`, `public` or `employer`. It prints the main text, with no menu and no footer. The read of a page ends after 45 seconds.
- `fetch PACK URL KIND URL KIND ...`: up to 8 pages. The pages of different sites are read at the same time, and those of one site one after the other. Each text goes into a file of the logs folder, and one line for each page gives its path or the cause when it was not read. Exit 1: no page was read.
- `rule PACK TOPIC JSON`, `words PACK JSON`, `documents PACK JSON`: save one rule, the word lists, the documents. The word lists can hold `city_names`, the local name of each city of the user.
- `rules PACK [all]`: the screen of the region step, with the name of each rule in plain words. A rule on which two sources do not agree is one line that starts with "Question". It ends with the sentence "These are the rules that I use".
- `choose PACK TOPIC 1|2`: the version that the user chose for a rule on which two sources do not agree.
- `tokens PACK NUMBER`, `end PACK`, `accept PACK`.

Exit 3: the limit is reached.

### `scripts/setup_targets.py`

The targets step: the titles, the title levels and the first scoring rules.

- `propose`, `show`, `accept [--over]`: the proposal of the titles, on standard input as JSON. The accept saves the titles that you removed (`profile.targets.unwanted_titles`). The title filter drops an ad with such a title: it compares whole words, and a title that you want or a title of your title list wins. It saves the senior level too: the highest level of a title that you want.
- `remove TITLE...`, `search TITLE...`: change the proposal that waits. `remove` takes away the titles that you name and no other one, and names the similar titles that stay. `search` adds titles that a search asks for too. The numbers of the levels stay. `show` names each near title that no search asks for.
- `exclude LEVEL,LEVEL`, `exclude none`: the levels that the user takes no job of. The search and the scorer read them.
- `places`: the places of the user, in one line.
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
- `fetch PACK URL [--plain]`: the text of one page, through the page reader. The page is kept for the run: a second look makes no request.
- `may PACK READER URL`: for an agent in a browser. Exit 0: it may open the address. Exit 1: it may not.
- `add PACK JSON`: save one checked source.
- `test PACK`: read and test each source that is on and that has a reader. One line for each, with its time in seconds and the cause of each "fails". It asks a source one time on one day, unless your titles, places or levels changed since that test.
- `read PACK ADDRESS`, `test PACK ADDRESS [--region N,N] [--job N,N] [--links-page URL] [--form]`: the test "a source works" for one source. With no numbers the filter judges the ads, with the places of the user and the levels that the user excluded. A test with numbers is a test by hand: `test PACK` keeps it in the same run. `--links-page` is saved as the field `links_page`, so `test PACK` can use it later.
- `task PACK ADDRESS`, `read PACK ADDRESS --lines`: the same test for a browser reader of the five sites that is on. `task` prints the task of the agent, and `read --lines` takes the lines of the agent from standard input.
- `fit PACK [ADDRESS yes|no]`: the employers of the shared pack, each with what it does. `no`: the employer does not fit your direction, so `test PACK` leaves it out. It stays on, and a search still reads it.
- `tokens PACK NUMBER`.
- `log PACK [--all]`: each address of the log. Exit 1: a line names a host of the five sites that no reader of the pack is on for.
- `screen PACK [quotes]`: the sources in plain words: one count, then one line for each group with the names of its sites, first the sources that are on against their terms. `quotes`: the full text, with one line for each site, its address, the quoted sentence of its terms and the fixed text of a reader of the five large sites.
- `switch PACK ADDRESS show|on|off`: `off` also prints which sites worked in the last test of the shared pack, and which of them are not on.
- `ads PACK ADDRESS NUMBER`: the most ads that one read of a site opens. The number is a whole number above 0. The test of the site stays. The report of a search and the last screen of setup name this command for each site that can hold more jobs.
- `remove PACK ADDRESS`, `outside PACK ADDRESS on|off`.
- `optional PACK`, `optional PACK SOURCE READER on|off`: the readers of the five sites. Capital letters do not count, and a wrong name prints the names that exist.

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

- `ads [PACK]`: begin a check with the 10 best scored ads. `ad NUMBER`: one of them in full, with its score. The list waits until each ad was printed.
- `list [PACK]`: the ranked list of the check.
- `round none`, `round N,N,...`: the answer of the user.
- `again`: score the ads of the check again with the scoring rules of now.
- `status`: the state of the check and its file.

### `scripts/setup_browser.py`

The job browser part of the accounts step: the form browser, its port and its device ID.

- `defaults`, `look`, `list`, `use NUMBER`, `marker`, `by-hand`. With Firefox there is no marker and no device ID: `list` and `use` say in their last line that setup goes the port way.
- `device ID MARKER`: exit 1: the marker tab is not in the form browser, and nothing is saved.
- `own ID [SECONDS]`: the form browser is the browser that the user uses. It prints the address of a page of this computer and waits until the browser with this device ID opens it. Exit 1: no browser opened the page, and nothing is saved.
- `helper`: one line: the login helper is on, off, or not asked. `helper PROGRAM VAULT` turns it on, `helper none` turns it off.
- `helper-test`: it proves on a page of this computer that the login helper types a login. Exit 1: the line names the one step that repairs it.
- `switches [mail]`: the screen "Sending and submitting" with the switches that do something in this setup now and have no answer yet. The word `mail`: the session has a mail connection that can send.

Exit 1: a value is missing, the browser does not answer, or the marker tab is not there.

### `scripts/career_sources.py`

The other sources of the career: a profile on a network, a code account, a blog, articles, talks, a website, an older CV. The list is `my/career-sources.json`.

- `add KIND WHERE`, `read N`, `facts N` (JSON on stdin), `new`, `confirm [N...]`, `choose N cv|source`, `drop N`, `list`.
- Exit 1 of `read`: the source is not read. The line names the cause and the one step of the user.

### `scripts/setup_trial.py`

The trial of setup: it keeps the approval, counts the tokens, and prints the last screen.

- `plan [PACK]`, `approve`, `usage before FIVE WEEK`, `usage after FIVE WEEK`, `mark search [TOKENS]`, `mark application [TOKENS]`, `limits accept`.
- The tokens are measured by the system: `mark` takes no number of the agent, and the plan share of `usage` is optional.
- `best`: the job card for the application when you give no ad of your own: the best one with no flag, and each better one that was left out, with its flag. With a flag on each card, it prints the question for you. Exit 1: the search made no job card.
- `documents`: the CV and the letter of the application of the trial, each as a path in the form that your system opens, and the one question about the letter. `letter ok`: after your ok to that question.
- `end [PACK]`: the last screen. Its first line is the folder of the application and how you send it. It shows one sum of the measured tokens and the number of each step. Exit 1: the application is not marked, a document changed after its last check, the tracker has no row with the stage "prepared, not sent", or you did not read the documents of the trial yet.

### `scripts/setup_state.py`

The state of setup: what each step kept, what is open, and what repeats.

- `status`: each step with its state and its parts, the chat language, then the next step. With no saved chat language, it names the language of this computer for the first screen. When a step has the mark "repeat needed", one line names each such step for the user.
- `later STEP`, `changed STEP [--save]`, `done STEP`.
- `edited PATH...`: exit 1 and the difference, when the user edited a file since the last record.
- `record TEXT [PATH...]`: record a part in the repo of the personal folder.
- `fault STEP WHAT [WORDS]`: note a fault of the system in the file `my/setup-faults.md`: the step (or `other`), what is wrong, and the words of the user. A setup session changes no file of the system: it notes the fault and goes on.
- `faults`: the place of that file and the number of its notes.
- `text PART [NUMBER]`: one part of the setup text, the file `.claude/setup-text.md`: `rules`, or the name of a step. A long step has more parts, each with a number. `text sizes`: the number of characters of each part.

### `scripts/setup_check.py`

The check of setup: it tests everything, changes no file, and prints no value of the user. No argument. Exit 1: a test failed. An open point gives no exit code.

### `scripts/setup_portfolio.py`

The optional part "portfolio".

- `start`, `project NAME`, `compile`. The style `latex/portfoliostyle.sty` gives the look: the name and one line for the portfolio on the left of the header, the contact data on the right, and one project after the other on a page. `\portfoliogroup{HEADING}` in the main file starts a group of projects. `compile` says "not finished" while a project file or the header of the main file holds a word of the template.

### `scripts/setup_cowork.py`

The optional part "cowork": the tracker skill for Cowork, made from `scripts/cowork-skill.md`, and the copy hook.

- `skill`, `hook on FOLDER`, `hook off`, `copy`.

## The settings and the limits

### `scripts/settings.py`

The only reader, the only writer and the only place that knows a path.

- `get KEY`: print a value. Exit 1: the value is missing, or the field is not known.
- `set KEY VALUE`: save a value.
- `clear KEY`: remove a value. A field that is not in the file changes no file.
- `check [NAME]`: test the settings files. Exit 1: each problem, by the name of its field. With NAME, such as `profile` or `region.<pack>`, only the problems of that file.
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

- `daily [--senior] [--no-cards]`, `weekly [--senior]`, `agents [--senior]`.
- `due`: which search "a search" means today, in one line whose first word is `weekly` or `daily`. It is the weekly search when the last weekly search is 7 or more days old, or when none ran yet. It runs no search.
- `cards`: make the job cards of the open roles that have none. It reads no source and calls no model. `--no-cards` is for the first search of setup: the cards come after the user accepted the scoring.

A search prints a report in plain lines, then the run list. The report names the sources that were read, the ads, the open jobs, the new job cards and the jobs that you must judge. The whole log is the file `pass.json` in the folder of the search. The printed run list leaves out a search with no measured hours, tokens and cost; the file `runs.md` keeps each row. The last line of a daily or a weekly search says when a new version of the system is there. The agents search ends with exit 3 when no tokens of the week are left. Without scoring rules no search starts.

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
- `show <card id>`, `show --job <number>`: print one job in full: its score or the reason of its drop, the five parts, the reasons, the flags and the text of the ad.
- `jobs [<words>]`: each saved job on one line, with its number for `show --job`.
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
- `jobs SENDER [FILE]`: the read test with the mail connection of the agent. It takes the text of one alert email on standard input or from FILE, prints the jobs of the email as JSON lines, and keeps the email for the next search.

Without the yes of the user, each command but `text`, `permit` and `waiting` refuses. With the mail label of the user (`profile.alerts.label`), each mail under that label is read, whatever its sender is. With no label, only the mails of the saved senders are read.

### `scripts/job_agent_sources.py`

The search agents: one agent in a browser for each job site that no script can read, and for the career site of each employer that setup saved with the reader type `browser`.

- `--only NAME[,NAME] [--days N]`: one live agent for each named source. It uses tokens. The weekly search starts the agents search itself. Exit 2: the call is wrong, or a NAME is the name of no source; one line names it, and no agent starts.

An agent reads at most 10 list pages for each job title, the newest jobs first, and it prints the jobs of a page before it opens the next one. So an agent that a limit stops keeps the jobs that it read. A title with more pages is named in the line of the source.

Each search proves first that the installed Claude Code or OpenCode limits an agent to its own browser (`scripts/agent_proof.py`). It takes some seconds and no token. With no proof, no agent starts, and the line of each source says why. For another program of the model calls there is no such limit and no proof: its arguments are yours.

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
- `switch PACK ADDRESS READER on|off`: `off` switches each reader type of the source off.

### `scripts/robots.py`

The robots.txt check and the client name: the one place that each reader uses. The page reader asks robots.txt for each page; the readers of the feeds, the job APIs and the employer boards do not ask it.

- `URL`: for an agent in a browser. Exit 0: permitted. Exit 1: forbidden. Exit 2: the call is wrong (not one address), and nothing was asked.

A wrong call prints the head and ends with exit 1.

### `scripts/source_works.py`

The check "a source works", and the state of a region.

- `state PACK COUNTRY`: save the state of the pack and print it.

The state follows the scores of a daily or a weekly search: a source that is on works from then on when one of its ads reached the limit of a job card, also when it did not pass its setup test. A source that passed its test and whose scored ads are all below that limit does not count for "ready". It stays on. The search prints the names of both.

### `scripts/run_metrics.py`

The run list, `runs.md` in the folder of the runs.

- `record <run folder>`: add this session to the run, then rebuild the list. A daily and a weekly search add their own session by themselves.
- `render`: rebuild the list only. It reads the file of mistakes of each search again (`faults.jsonl` in the folder of the search): the notes of the row say "mistakes N". It prints up to three tables: the last searches, the last weeks and the sources to look at. The line above each table says what its numbers count.
- `fault RUN "WHAT" [CARDS [agent|user]]`: add one mistake of a search to its file of mistakes, then rebuild the list. RUN is the name of the folder of the search, and CARDS are card numbers with commas. Exit 1: no search has this name, or a value is missing.

A wrong call prints the head and ends with exit 1.

### `scripts/job_guard.py`

The check for instructions in an ad, in each language that has its phrases: English, the languages of `regions/guard-phrases.json`, and the languages of the field `guard_phrases` of each pack of the user.

- `[--in FILE] [--html|--text] [--out FILE] [--json]`: the cleaned text and the findings.

### `scripts/posting_guard.py`

Third-party code (MIT, see `THIRD-PARTY.md`): the check that `scripts/job_guard.py` extends. The same options. Run it with `python3 -B`: this copied file does not switch the compiled files of Python off by itself. Exit 0 when the input could be read. Exit 2 when the file of `--in` cannot be read.

### `scripts/text_script.py`

The script of a text.

- `FILE`: exit 3 with the reason, when the text of the file is mainly in a script that the user switched off. Exit 1: the file cannot be read.

### `scripts/browser.sh`

One browser for each search agent, with its own profile and its own debugging port. With Firefox it starts a copy of it (`scripts/firefox_agent.py`).

- `start PORT`, `stop PORT`, `self-test`.

A wrong call prints the usage and ends with exit 1.

### Modules with no command

| File | What it is |
|---|---|
| `scripts/job_pass.py` | One pass of the search: take the leads in, score each waiting role, rank the open roles |
| `scripts/job_fetch.py` | The page reader: it reads one page of a job site, and it refuses what is not permitted. It reads the text of a PDF too. A read that fails names its cause in one line. Its command: `read URL` prints the text of one page, `status URL` prints the status of one plain request, exit 3 says that the address is forbidden or blocked |
| `scripts/job_flags.py` | The filters of the search that need no model |
| `scripts/job_state.py` | The SQLite state of the search: the tables, the key of a job, the dated copies |
| `scripts/job_spacing.py` | The company limit of the search |
| `scripts/job_levels.py` | The title levels of the profile |
| `scripts/job_language.py` | The language of an ad, from lists of common words |
| `scripts/agent_proof.py` | The proof before the search agents start: the installed Claude Code or OpenCode runs the commands of one browser only. A stand-in of the model on this computer asks for permitted and forbidden commands, so the proof uses no token |
| `scripts/page_decode.py` | Third-party code (MIT): decode a saved web page by the charset that it declares |

## Tools of an application

### `scripts/apply_form.py`

The answers of a form, the answer file of "forms by hand", and the local test form.

- `answer`: the list of each saved answer with its question, as JSON. An answer that was saved with no question has the state "confirm": no form uses it before the user said what it means.
- `answer KEY...`: print the answers as JSON. Exit 3: the profile holds no answer for one field or more, or an answer has no question. The saved answers are printed, and each other field is named.
- `remember KEY VALUE QUESTION`: save an answer that the user gave, with its question, for each later form. A yes or a no alone is refused: the answer is a sentence that holds the subject.
- `by-hand FOLDER [KEY...]`: write the answer file of the application, with the contact values and the answers of the named fields only. One line names each saved answer that was left out. The application command then writes the file in the language of the ad.
- `page`: show the local test form, `scripts/test-form.html`, at a free port. Exit 1 says that a form was submitted.
- `fields`: the fields of the local test form: the names of its answers, its fields for a file, and its boxes.

### `scripts/apply_email.py`

The email of an application. Built, not tested.

- `prepare FOLDER --to ADDRESS --subject "..." --language CODE --company "..." --role "..." [--attach FILE ...]`: the text comes on standard input.
- `show FOLDER`, `send FOLDER`, `sent FOLDER`. `send` prints the email as one JSON line for the mail connection of the agent, one time for the email as it is.

Exit 3: the tool refuses, and its line says why. With `profile.email.send` set to `off`, `send` refuses. The tool sends nothing itself.

### `scripts/latex_build.py`

The one compile script.

- `compile FILE [--pages N]`: compile twice, then check the page limit, the fonts and the text of the PDF. Exit 1: the PDF did not pass, and no PDF stays. A pack with no value `page_limits.cv` sets no page limit for a CV. The file `my/cv.tex` never has a limit of a pack. `python3 scripts/setup_cv.py compile` is the command for that file: when it fails, the last PDF that passed stays.
- `own NAME`: copy the shared file NAME of `latex/` to `my/latex/`, for a change of the look for one user. A copy that is there is kept. Each compile uses a file of `my/latex/` in place of the shared file with the same name, and the second line of `compile` names each own file that it used.
- `template NAME`: print the path of the template that an application starts from: the own file of `my/latex/` when it is there, if not the shared file.
- `escape`: the text of standard input with each special character of LaTeX escaped.
- `named FOLDER --company "..." --role "..."`: copy `cv.pdf` and `cover-letter.pdf` of the folder of an application to the names that an employer gets, `CV_<person>_<employer>_<role>.pdf` and `Cover_Letter_<person>_<employer>_<role>.pdf`, and print the path of each copy. The second name starts with the word for a letter in the language of the letter, for example `Anschreiben` for a German one. The plain files stay. Exit 1: no PDF is in the folder.

### `scripts/parity_check.py`

The parity check: the documents of one application against the fixed look and the fixed rules of `scripts/parity-expectations.json`.

- `check FOLDER`: compile the CV and the letter of the folder of one application and compare them with the expectations: the header, the summary, the order of the sections, the form of a job, no page limit for the CV, the layout of the letter, the names of the PDF files, and three rules of the content (each job stays, each certificate stays, a word that a line of the master shares with the ad stays). Each difference is one line that starts with `differs:`. Exit 0: no difference. Exit 1: one or more.
- `counts FOLDER...`: the structure and the counts of the PDF files of each folder: pages, headings, list lines, list lines below each heading, words. With two folders it also prints each count that differs. It compiles nothing and prints no text of a document.

### `scripts/verify_application.py`

The checks of one application that a script can make.

- `FOLDER`: each line of the output is `passed:`, `FAILED:` or `CHECK:`. Exit 0: no line with FAILED. Exit 1: one or more.
- `FOLDER --draft`: the same checks for the writer, before the documents are finished. This run is no check round.

The check `fit` is for a letter of four paragraphs. It gives a `CHECK:` line when the second paragraph holds fewer than 2 numbers that are no year, and when a paragraph has another count of sentences than the template gives.

More checks fail an application: `forbidden words` and `linking words` (two word lists of the script), `skills` (the two limits of the rule `skills` of the region), `headline` (a short form of the value `headline_avoid` of the region in the line below the name), `move` (a phrase of the value `move_phrases` of the region: an offer to move always fails), `language` (the text of the CV or of the letter is in another language than its date and hyphenation), `style` (the letter loads another style than the CV), `tailored sections` (no summary or no experience of the application), `employments` (the jobs have another order than in the master), `percent` (a percent sign after a number with no backslash) and `wording` (more than half of the list lines of the tailored experience are a line of the master, word for word or with one changed word). The `CHECK:` line `first words` names two sentences of the letter that start with the same word. Three `CHECK:` lines go to the verifier: no own copy of the skills or of the differentiators, a job heading that differs from the master, and a last page of the CV with 3 lines or fewer.

The check `origins` reads the work file `my/applications/<folder>/lines.md`: a table with a list line of the tailored experience and the fact that it comes from. It fails a line with no row, a fact that is no line of `my/sections/` and no row of `my/facts.md` word for word, and a number of a line that its fact does not hold. A line that is a line of the master word for word needs no row. Each run of the script with no `--draft` adds one line to the file `checks.jsonl` of the application: the count of its lines is the count of the check rounds, and the last screen of the trial shows it.

The check `items` fails a list line of the tailored experience with no bold part. The check `main results` fails a tailored experience with fewer lines below the tag `% ALWAYS INCLUDE` than the experience of the personal folder.

The check `tagline` is about the line below the name. A CV and a letter with no line `\cvtagline{...}` show the default line of the profile, and the check passes. The same line in both files is a `CHECK:` for the verifier: each part of it must be a fact of the user. Two different lines fail.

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

Starts the form browser when nothing answers on its port. No argument. Exit 0: the browser answers. Exit 1: a value is missing, or the browser did not answer. When the form browser is the browser that the user uses (`computer.forms` is `own browser`), it starts nothing and ends with exit 0.

### `scripts/fill_login.js`

The login helper, an option: it types a login from a password manager into the open login tab of the form browser.

- `node scripts/fill_login.js "<item title>" [--port N]`
- `node scripts/fill_login.js --create "<item title>" --url "<portal URL>" --email <address> --yes <host> [--port N]`

It prints `ok` (exit 0) or `failed: <code>` (exit 1). Exit 2: the usage is wrong. The first lines of the file explain each code.

### `scripts/firefox_page.js`

A part of the login helper, with no command of its own: it speaks to a Firefox that runs, through its port. The helper takes the one control session of Firefox from the form tool, and gives it back at its end. No value of a login goes through the form tool.

### `scripts/interview_guide.py`

- `render FILE.md`: make the PDF of an interview guide. Exit 1: it was not made, and no PDF stays. The guide has one font, Inter: when it is not installed, one line names the font and how to install it, and no PDF is made.
- `page URL`: the text of one web page, through the page reader. Exit 1: the page was not read.

### `scripts/outreach.py`

The emails to recruiters and the contact log.

- `check KIND FILE`: exit 1: the email is not ready.
- `log --date DATE --firm FIRM --person PERSON --kind KIND [--role ROLE] [--channel CHANNEL] [--state STATE] [--note NOTE]`, `list`.
- `wait`: the days between the first email and a second email after no answer: the value `second_email_days` of the rule `outreach_emails` of the pack.

### `scripts/session_title.py`

The hook that names a session of Claude Code after its job card. `.claude/settings.json` calls it at each prompt. It always ends with exit 0.

### `scripts/form_port.py`

The port way to fill a form, for a session with no browser extension: each command drives the form browser through its debugging port, with the program agent-browser. It works on the port of the form browser only, and it passes no option of an argument to that program.

- `tabs`, `open URL`, `tab ID`, `read`: the tabs, a new tab with an address, another tab, and the page with a mark for each field.
- `fill FIELD TEXT`, `select FIELD VALUE`, `check FIELD`, `value FIELD`, `click FIELD`: one act on one field.
- `upload FIELD FILE...`: give files to a file field. With a browser of Windows, driven from WSL, and with Firefox, the bytes of each file go into the field, because that browser cannot read the path; the command then reads the names and the sizes back. A hidden field has no mark: give the CSS selector of its input. Exit 1: a file is not a file of the personal folder, given by its full path, the field is no file field or takes one file only, or it does not hold the files.
- `test`: setup. It fills one field of the local test form, reads it back and submits nothing. Exit 0: `computer.forms` is saved as `port`.

Exit 1: the browser or the program gave no answer, or a command failed. Exit 2: the call is wrong, or an argument reads as an option.

### `scripts/backup.py`

A backup of the personal folder: one ZIP file with the date and the time in its name, in the folder `computer.backup_folder`. The daily and the weekly search make one a day at their end. Each file is read back before it gets its name. The newest 7 of this personal folder stay, and no file of another name is deleted.

- With no word: make a backup now, and print the full path of the file. With "none", with no saved folder and in a scratch copy, it says "no backup" with the cause and ends with exit 0.
- `list`: each backup of the folder, with its date, its size and its full path.

Exit 1: no file was made. The line names the cause: the folder is not there, it is inside the repo or inside `my/`, a file cannot be read, or the disk is full. There is no command that takes a backup back: see `daily-use.md`, "The backup".

### `scripts/scratch_copy.py`

A scratch copy of the personal folder, for a test on your data. Each copy is in a folder of the temporary folder of the computer that only you can read.

- `make`: copy the personal folder. It prints the full path of the copy, and the line that points the tools at it.
- `list`: each copy that exists, with its date and its full path.
- `remove PATH`: delete one copy. Exit 1, and nothing is deleted: PATH is no full path, no folder of the scratch root, a link, a folder with no mark file of `make`, or the personal folder, a part of it or a folder that holds it.

### `scripts/write_guard.py`

The hook that refuses a write of a session to a file of the system. `.claude/settings.json` calls it before each call of a write tool of Claude Code. Exit 2 with one line: the write is refused. A write to the personal folder, to a file that git ignores and to a folder outside this folder passes. The block is on in a folder that holds a personal folder; the value `AFMAJ_DEVELOPER=1` of the environment switches it off for a developer.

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

The board itself, a changed copy of another repo of the owner (see `THIRD-PARTY.md`). Run it through its launcher, `scripts/board.py`.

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
- `program [NAME [ARGUMENTS [AGENT_ARGUMENTS]]]`: save the program of the model calls and its two lists of arguments (JSON) in the computer file, make one small call, and print the result in one line. `claude` and `opencode` need no arguments. OpenCode takes the model that you have in it, or the one of `computer.models.default` when that has the form `provider/model` and OpenCode knows it. With no name: test the saved program. Exit 1: the call gave no answer. The default program is `claude`. For `opencode`, the line also says that a search agent runs only the commands of its own browser, or why no search agent starts.

### `scripts/firefox_agent.py`

Firefox for the search agents. `scripts/browser.sh` starts it: the user does not.

- `start PORT`: make the copy of the installed Firefox when it is not there, with a policy that blocks each file of this computer. Print the program and the options of its start. The Firefox of the user is only read.
- `proof PORT`: exit 0 when the running browser opens no local file: by each form of an address (also on a share of the network), by its source view, by a redirect and by a link of a page. Exit 1, with one line, in each other case.

### `scripts/agent_shell.py`

The shell of a search agent. Claude Code and OpenCode start it: the user does not.

- `-c COMMAND`: it runs `scripts/browser.sh start PORT`, `scripts/browser.sh stop PORT`, or the browser tool with `--cdp PORT` and one of its permitted commands. PORT comes from the environment (`AFMAJ_AGENT_PORT`). Exit 126, with a line that starts with `refused:`: each other command, a second command, a redirect, an upload and a screenshot.
- `hook`: Claude Code asks it before each command of a search agent. It changes the command into a call of `-c`.

## The update

### `scripts/update.py`

Six steps: stop at a local change, note the commit, one pull, the tests of the personal folder, the check of the settings, and the one command that returns. After the pull it names each changed shared file that the user replaced in `my/latex/`, and each changed command or skill with own steps in `my/steps/`: it reads the names of these files only, and it changes none. Exit 0: this folder has the newest version and each check passed.

- No argument: the update.
- `look`: print one line when a new version is there, and nothing in each other case. It asks the remote of the clone one time a day, for 5 seconds at the most (a look with no answer does not count for the day), and changes no file of the repo. It always ends with exit 0. `look --hook` prints the line as JSON for a hook, so that Claude Code shows it on the screen of the user: `.claude/settings.json` runs this form at the start of a session, and the daily and the weekly search print the same line. A session that a script starts has no look. The switch is `profile.update_look`, and the day of the last look is `setup-state.update_looked`.

Exit 2: the argument is not known, and no update ran.

## Tools for a developer

| Tool | What it does | Exit codes |
|---|---|---|
| `scripts/run_tests.py` | Runs each test file of `scripts/` and of each folder of `optional/`, some at the same time. `--jobs N`: N files at the same time (the start value is the half of the processors). `-v`: one line for each test | 0: each test passed. 1: a test failed. 2: a wrong call |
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
| `optional/restricted-sources/linkedin.py` | The reader for LinkedIn: the library of the script reader first, then the guest search of the site for the titles that the library did not reach | `search PACK DAYS`, `test PACK DAYS` (the small search of setup: the first title, 10 jobs), `page URL`. Exit 3: blocked or refused. Exit 1: each other problem |
| `optional/restricted-sources/arbeitsagentur.py` | The reader for the Bundesagentur für Arbeit | `search PACK DAYS`, `test PACK DAYS` (the small search of setup: the first title, 10 jobs), `page URL`. The same exit codes |
| `optional/restricted-sources/indeed.py` | The script reader for Indeed | `search PACK DAYS`, `test PACK DAYS` (the small search of setup: the first title, 10 jobs), `page URL`. Exit 3: refused. Exit 1: each other problem |
| `optional/restricted-sources/glassdoor.py` | The script reader for Glassdoor | `search PACK DAYS`, `test PACK DAYS` (the small search of setup: the first title, 10 jobs), `page URL`. Exit 3: refused. Exit 1: each other problem |
| `optional/restricted-sources/script_reader.py` | The reader behind the two files above, and the first part of the reader for LinkedIn: one search through a library that is installed, not copied. No command of its own | |
| `optional/restricted-sources/install_script_reader.py` | The install step for that library, into the environment `.venv` of this project | No argument: say if the install is needed, with the command that installs. `run`: install, and say if a search sees the library. Exit 3: no switch, so nothing was installed. Exit 1: the install failed |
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
