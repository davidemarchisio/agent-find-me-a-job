# The daily use

This file is for the user, after setup. You work in a session of Claude Code in the folder of the repo. You ask in your own words, or you type a command. Each tool also runs as one plain command from the root of the repo.

A part with the state "built, not tested" was never run with a real account. The file `states.md` has the state of each part.

## The search

Ask for a search in your words: "search for jobs", "run the weekly search". The skill `job-search` runs it. Only the tools of the system read a job source.

| You want | The command behind it |
|---|---|
| The new jobs of the last days | `python3 scripts/job_run.py daily` |
| The search of the week | `python3 scripts/job_run.py weekly` |
| Only the sources that agents read in a browser | `python3 scripts/job_run.py agents` |

- The daily search reads the sources over the last days, and the jobs that you added by hand. It gives only new roles.
- The weekly search reads the sources over a longer time. It runs the expiry sweep: it closes each role whose deadline has passed or whose pages are all gone. It starts the agents search by itself, when one of your sources is on for an agent in a browser. The job sites of your pack for an agent are on by default, so with the Germany pack the agents search runs each week: nine sites, and the 3 sources of the leakage sample.
- With `--senior`, a search keeps only the titles from the lowest level of your target titles up. Each job that you added by hand is kept.
- Only one search writes the job cards at a time: a second one waits. A daily or a weekly search that stopped before its end continues when you start the same command again on the same day. An agents search that stopped starts new.
- A source that fails is recorded, and the search goes on. A source that is off is not read.
- A search needs the scoring rules of setup. Without them no search starts: `/setup targets` makes them.

After a search you are told, in this order: what failed, the warnings, the new job cards by horizon, the jobs that you must judge by hand, the sources to test again, the count of the sources that are off, the closed roles of a weekly search, and the tokens.

Each search has its own folder below `my/search/runs/`. The file `pass.json` in it is the log of that search. The file `my/search/runs/runs.md` is the run list: one row of cost and quality numbers for each search.

### A job that you add by hand

Give the job in one of three ways: the employer and the title, the link of the employer, or the text of the ad. The next search scores it and makes its job card.

- A link to a site of a job source that is not switched on is refused. It is not opened and not saved. Give the employer's own link or the text of the ad.
- A job with no text of the ad gets no score.
- The same job is saved one time.

The commands behind it:

```
python3 scripts/setup_limited.py link URL
python3 scripts/setup_limited.py lead --company "<employer>" --title "<title>" [--url URL] [--location "<place>"] [--text-file FILE]
```

The saved jobs are the lines of `my/search/inbox.jsonl`.

### Job alert emails

When you said yes to "May I read your job mail?", the alert reader takes the jobs from the alert emails that the sites send to you. It makes no request to a site, and it opens no link of an email. State: built, not tested.

- With the script login, a search reads the alert emails by itself.
- With the mail connection of the session, the agent reads the emails before each search and gives them to the tool.
- `python3 scripts/job_alerts.py waiting` lists the roles of alert emails whose ad was not read, because the source of the link is off.

### After the scoring rules changed

```
python3 scripts/job_rescore.py --dry
python3 scripts/job_rescore.py
```

The first command prints the number of roles and of model calls, and it changes nothing. The second scores each saved role again that has a saved ad and no application. No source is read. Exit 3: the run stopped at the token value, or the model gave no score.

### When a sweep closed open roles by a fault

```
python3 scripts/job_sweep.py dry
python3 scripts/job_sweep.py undo
```

`dry` prints each role that the next expiry sweep would close, with the reason. It reads the pages as the sweep does, and it changes no role and no card. `undo` gives the roles and the cards of the newest sweep their state from before.

### Other tools of the search

| Command | What it shows |
|---|---|
| `python3 scripts/job_cards.py needs-check` | The roles that you must judge by hand |
| `python3 scripts/job_outcomes.py` | By source and fit: how many job cards led to an application, and how many got a reply |
| `python3 scripts/job_same.py dupes` | The job cards that are twins. With `--apply` it keeps one card of each group (a card that is done, if not a card in work, if not the oldest) and closes each other card of the group that is still `todo` |
| `python3 scripts/job_aliases.py review` | A proposal of a model for the title list. `accept` applies it after you read it |
| `python3 scripts/job_leakage.py` | The leakage sample of this week: 3 sources that the agents search reads in full. It starts no agent. `python3 scripts/settings.py set profile.search.leakage_sample 0` turns the sample off |

## The board and its job cards

The board is the file `my/board.json`. It holds one job card for each job that a search found. The title of a card has one fixed shape: the company, the role, the language of the ad and the fit in percent. Never edit the file by hand.

| Command | What it does |
|---|---|
| `python3 scripts/board.py ready` | The cards that are ready, in their order |
| `python3 scripts/board.py list` | Each card. `--status` and `--when` filter the list |
| `python3 scripts/board.py show <number>` | One card with its notes |
| `python3 scripts/board.py note <number> "text"` | Add a note |
| `python3 scripts/board.py move <number> <status>` | Move a card |
| `python3 scripts/board.py done <number>` | Close a card |
| `python3 scripts/board.py serve <port>` | Show the page of the board at that port of this computer |

- The statuses of a card: `todo`, `doing`, `blocked`, `applied`, `interview`, `done`.
- The horizon of a card says when it is worked on: now, next or later. The fit and the company limit set it.
- A blocked card names the one step that you must do.
- `python3 scripts/board.py` with no command prints the list of the commands.

## One application

Type `/apply <number of a job card>`, or `/apply <the file of an ad>`. The command makes the CV and the letter, prepares the answers of the form, and stops before submission. It sends nothing.

What happens, in this order:

1. **The checks before any work.** Each one can end the work:
   - the limit of applications of the week (`python3 scripts/limits.py application`, exit 3: the limit is reached);
   - never twice (`python3 scripts/job_applied.py check`, exit 3: the application was sent before);
   - the company limit, from the table "Application limits" in `my/search/open-processes.md`;
   - a closed role;
   - the pay floor of your profile.
2. **The channel.** The command reads in the ad how the employer takes applications: a form, an email address for the documents, or another way.
3. **The documents.** The skill `application-tailor` makes the folder `my/applications/<folder>/` with the ad, the CV and the letter. It compares the ad with your facts, asks you about each gap, and waits for your yes to its plan. Each sentence comes from your facts.
4. **The check.** The verifier checks both documents against your facts and the region file. A document that fails is not finished.
5. **The answers of the form.** An answer that your profile does not hold stops the form: you are asked at that field. A sensitive answer is never guessed. It is saved only when you say "remember this".
6. **The form.**
   - With no word `test`, the application ends as "forms by hand": the file `my/applications/<folder>/form-answers.md` holds the answers and the files to upload, and you fill the form.
   - With the word `test` (`/apply <number> test`), the agent fills the local test form of the system in the form browser. That page is on your computer only.
7. **The state.** The row of the tracker has the stage "prepared, not sent". The job card is blocked with the one step that you do next.
8. **After you sent the application,** say so. The row of the tracker gets the date of today, and the card moves to `applied`.

What the command never does: press a button that submits, tick a declaration or a consent box, solve a puzzle that tests for a person, make an account with no yes of yours, type or read a password.

### An application by email

Type `/apply-email <folder of the application>` when the ad says that the documents go to an email address. State: built, not tested.

- The default: the email is prepared and not sent. The file `my/applications/<folder>/email.txt` holds it, and you send it from your own mailbox. Then type `/apply-email sent <folder>`.
- The agent sends an email only when you switched sending on (`profile.email.send`) and said yes to this one email. A change of the address, the subject, the text or an attachment removes the yes.
- After the email went out, the tool refuses each new email for this folder.

### Automatic submission

`/apply-submit <numbers of job cards>` is the only part of the system that submits a form. Only you start it. It shows one warning with each declaration, word for word, and it waits for the words `yes, submit`. State: built, and not tested on a form of an employer. In this version the application command fills only the local test form, so only that form can be submitted with it.

### More than one application at a time

```
python3 scripts/batch.py start <card> <card> ...
python3 scripts/batch.py sent <card> <card> ...
python3 scripts/batch.py loop
```

`start` opens one session of Claude Code for each job card, side by side in tmux. Each session runs `/apply` for its card and stops before submission. `sent` tells each session that you submitted its form. The limit of applications of the week stops each start: exit 3. A user who works in Herdr sets `computer.batch.program` to `herdr`: `scripts/batch_herdr.py` has the same commands (built, not tested by a user).

### Your documents

Certificates and references are your files in `my/documents/`.

| Command | What it does |
|---|---|
| `python3 scripts/documents.py list` | Each entry, and each file that has no entry |
| `python3 scripts/documents.py add FILE --kind KIND --label LABEL` | Say what one file is. KIND is certificate, reference or other |
| `python3 scripts/documents.py approve` | Record that you approved each entry. Only after you read the list |
| `python3 scripts/documents.py pick FILE... [--max-kb NUMBER]` | Print the path of each file to attach. Exit 1: attach none of them |
| `python3 scripts/documents.py small` | Make a small version of each PDF, for a form with a size limit |

## The tracker

The tracker is the one record of your applications: one row for each. The default storage is `my/tracker.csv`. Never edit it by hand.

| Command | What it does |
|---|---|
| `python3 scripts/tracker.py list` | Each row |
| `python3 scripts/tracker.py stages` | The stages in their order |
| `python3 scripts/tracker.py add --company "..." --role "..." --method "..."` | One sent application |
| `python3 scripts/tracker.py reply --company "..." --role "..." --stage "..."` | You tell a reply. Add `--closed` when the process ended |
| `python3 scripts/tracker.py no-news` | Each open application with no reply, the oldest first |

The stages: "prepared, not sent", "No reply", "Direct rejection", "First interview", "Second interview", "Final interview", "Offer", "Job declined", "Contract signed".

To bring the tracker up to date, say "update the tracker", or tell about a reply. The skill `tracker-update` has two ways, and both can be used in one run:

- **By your word.** You tell a reply. This way needs no connection.
- **By mail and calendar.** With a mail connection in the session, the agent reads the replies. State: built, not tested. It needs your yes to "May I read your job mail?".

A stage moves forward only. A row with no reply for more than 30 days is closed by the tool, and a real reply after that opens it again.

A Google Sheet can be the second storage of the tracker (built, not tested). The head of `scripts/tracker_sheet.py` lists the steps.

## The timer

`/setup timer` turns the scheduled tracker update on: one run each week, with no session open. It reads the replies in your job mail with four tools that only read, and it writes the stages into the tracker. Linux and WSL only. State: built, not tested.

- It asks for the day and the hour, and for one clear yes.
- The run uses tokens of your plan. Its lines go to the file `tracker-update.log` in the folder `my/logs/`.
- `/setup timer off` removes it. `python3 scripts/tracker_timer.py status` says on or off.

## The mail labels

The three labels are `job`, `action` and `rejection`. `/setup-accounts labels` makes them after your yes. Say "label my job emails": the skill `label-job-emails` puts the labels on the job mails of the last days. It puts labels on and does no other thing with a mail. State: built, not tested.

The mail connection of the session does not show the Spam folder. `python3 scripts/list_spam.py [DAYS]` lists it through the optional script login. Without that login it ends with exit 3 and says that the Spam folder was not read.

## The interview guide

Say that you have an interview. The skill `interview-simulator` reads the application, researches the employer, and writes one interview guide into the folder of the application, as Markdown and as a PDF.

- You paste the profile text of each interviewer yourself. The agent never reads the page of a person on a network for careers.
- `python3 scripts/interview_guide.py render FILE.md` makes the PDF. Exit 1: it was not made.
- `python3 scripts/interview_guide.py page URL` reads one web page through the page reader. Exit 1: the page was not read, and no other tool is tried for that host.

## Recruiters

The skill `positioning` positions you for a kind of role with no ad, and it writes the emails to recruiters. You send each email yourself.

```
python3 scripts/outreach.py check KIND FILE
python3 scripts/outreach.py log --date DATE --firm FIRM --person PERSON --kind KIND
python3 scripts/outreach.py list
```

`check` counts the words of one email against the limit of your region pack. KIND is `first`, `introduction` or `no_answer`. `log` adds one row to the contact log, `my/contact-log.csv`, after you sent the email.

## Labour law, for Germany only

The skill `german-labour-law` analyses a problem of an employment under German law and writes a memorandum that a lawyer can check. It gives no legal advice. Its two tools:

```
python3 scripts/law_deadline.py deadline --event 2031-03-13 --type kschg4 --state Hessen
python3 scripts/law_norm.py "§ 4 KSchG"
```

Do not use the skill for the law of another country.

## Your rules

`my/rules.md` holds your own rules. Each agent reads it last, and a rule there is stronger than a rule of the system. Three kinds of rule have no effect: a request to a host that is not read, a way around a block, and an invented fact. You write the file by hand. `python3 scripts/setup_rules.py show` prints the rules.

## A new version

Type `/update`. The tool stops when a tracked file has a local change, runs one pull, and then checks the personal folder and the settings. It writes nothing in `my/`. When a check fails, it shows the one command that returns to the commit before the update, and you decide.
