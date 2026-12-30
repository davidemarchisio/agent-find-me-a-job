# The daily use

This file is for the user, after setup. You work in a session of Claude Code in the folder of the repo. You ask in your own words, or you type a command. Each tool also runs as one plain command from the root of the repo.

A part with the state "built, not tested" was never run with a real account. The file `states.md` has the state of each part.

## The search

Ask for a search in your words: "search for jobs", "run the weekly search". The skill `job-search` runs it. Only the tools of the system read a job source.

| You want | The command behind it |
|---|---|
| A search, with no name | `python3 scripts/job_run.py due` says which one, then that search runs |
| The new jobs of the last days | `python3 scripts/job_run.py daily` |
| The search of the week | `python3 scripts/job_run.py weekly` |
| Only the sources that agents read in a browser | `python3 scripts/job_run.py agents` |

- A search with no name is the weekly search when the last weekly search is 7 or more days old, or when none ran yet. If not, it is the daily search. So the weekly search, the agents search and the check of your open roles run each week when you only say "search for jobs". Name a search to get that one.
- The daily search reads the sources over the last 3 days, the weekly search over 8 days, and both read the jobs that you added by hand. A search gives only new roles.
- Your first search looks back 30 days, so it finds the ads that were open before setup. Before that search, `python3 scripts/settings.py set profile.search.first_days 60` changes the number. The alert emails and the agents search keep their days.
- An older ad stays when it names a closing date that has not passed. The report says how many ads of a site were left out: "9 ads are older than 3 days". When the list of a site shows the dates itself, your first search opens up to 10 older ads of that site to read their closing dates. Each later search counts such an ad and does not open it.
- The weekly search reads the sources over a longer time. It runs the expiry sweep: it closes each role whose deadline has passed or whose pages are all gone. It starts the agents search by itself, when one of your sources is on for an agent in a browser. The job sites of your pack for an agent are on by default, so with the Germany pack the agents search runs each week: nine sites, and the 3 sources of the leakage sample.
- With `--senior`, a search keeps only the titles from the lowest level of your target titles up. Each job that you added by hand is kept.
- Only one search writes the job cards at a time: a second one waits. A daily or a weekly search that stopped before its end continues when you start the same command again on the same day. An agents search that stopped starts new.
- A source that fails is recorded, and the search goes on. A source that is off is not read.
- A search needs the scoring rules of setup. Without them no search starts: `/setup targets` makes them.

After a search you are told, in this order: which search ran and why, what failed, the warnings, one block for each new job card, the cards that come back from the horizon "later" (a company spacing limit held them back, and their day "send after" has passed: `python3 scripts/job_cards.py send-after` moves them), the jobs that you must judge by hand, the sources to test again, the count of the sources that are off, the leakage sample of an agents search, the closed roles of a weekly search, and the tokens. The block of a card names the job title and the employer, the link of the ad, the page of the employer, the language of the ad, the contact person, a comment when one applies (the pay, a closing date, a date before which no application goes to this employer), the relocation, and the number, the horizon and the fit of the card. You do not open a card or a file to see them.

Each search has its own folder below `my/search/runs/`. The file `pass.json` in it is the log of that search. The file `my/search/runs/runs.md` is the run list: one row of cost and quality numbers for each search.

When you or your assistant find a mistake of a search later (a wrong score, a wrong employer on a card, one job in two cards), the assistant corrects the card and adds one line to the file `faults.jsonl` in the folder of that search. The run list then says "mistakes N" in the row of that search.

### A job that you add by hand

Give the job in one of three ways: the employer and the title, the link of the employer, or the text of the ad. The next search scores it and makes its job card.

- For a link, the page reader reads the page, and your assistant takes the employer and the title from it. You are not asked for them. This holds for each link, also for a job board whose status is "unclear" or that you switched off: you chose the job.
- When the page reader cannot read the page (the site refused it, its robots.txt does not permit it, or the page needs a login), the link is saved all the same, and your assistant asks you for the employer and the title or for the text of the ad.
- A job with no link that can be read and no text of the ad gets no score.
- The same job is saved one time.

The commands behind it:

```
python3 scripts/setup_limited.py link URL
python3 scripts/setup_limited.py lead --company "<employer>" --title "<title>" [--url URL] [--location "<place>"] [--text-file FILE]
```

The saved jobs are the lines of `my/search/inbox.jsonl`.

### Job alert emails

When you said yes to "May I read your job mail?", the alert reader takes the jobs from the alert emails that the sites send to you. It opens no link of an email: the search reads the ad page of each job with the page reader. State: built, not tested.

- When you keep the alert emails under one mail label and setup saved its name, the reader reads each mail under that label, whatever its sender is. A new sender needs no step. With no label, it reads only the mails of the senders that setup saved.
- The mails of six sites are read by a parser of their own. Each other mail goes to one model call.
- With the script login, a search reads the alert emails by itself.
- With the mail connection of the session, the agent reads the emails before each search and gives them to the tool.
- `python3 scripts/job_alerts.py waiting` lists the roles of alert emails whose ad was not read: the page reader did not read the page, or the page gave no ad.

### After the scoring rules changed

```
python3 scripts/job_rescore.py --dry
python3 scripts/job_rescore.py
```

The first command prints the number of roles and of model calls, and it changes nothing. The second scores each saved role again that has a saved ad and no application. No source is read, and no token value stops the run. Exit 3: an error stopped the scoring, or the model gave no score for some roles.

### When a sweep closed open roles by a fault

```
python3 scripts/job_sweep.py dry
python3 scripts/job_sweep.py undo
```

`dry` prints each role that the next expiry sweep would close, with the reason. It reads the pages as the sweep does, and it changes no role and no card. `undo` gives the roles and the cards of the newest sweep their state from before.

### Other tools of the search

| Command | What it shows |
|---|---|
| `python3 scripts/job_cards.py needs-check` | The roles that you must judge by hand. In a session, type "show the jobs to judge" |
| `python3 scripts/job_outcomes.py` | By source and fit: how many job cards led to an application, and how many got a reply |
| `python3 scripts/job_same.py dupes` | The job cards that are twins. With `--apply` it keeps one card of each group (a card that is done, if not a card in work, if not the oldest) and closes each other card of the group that is still `todo` |
| `python3 scripts/job_leakage.py` | The leakage sample of this week: 3 sources that the agents search reads in full. It starts no agent. `python3 scripts/settings.py set profile.search.leakage_sample 0` turns the sample off |
| `python3 scripts/job_aliases.py review` | A proposal of a model for the title list. `accept` applies it after you read it. With no title list yet, `build` writes the list at once |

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

Type `/apply <number of a job card>`, or `/apply <the file of an ad>`. The command makes one application from the ad to the sent application: it makes the CV and the letter, fills the form of the employer in the form browser or sends the email, submits, and writes the tracker and the job card. It does not wait for you between its steps. State: the steps on a form of an employer are built, and no test of this version ran them on a real form.

What happens, in this order:

1. **The job.** The command reads the job card, the saved row of the job, and the live ad with the page reader (`python3 scripts/job_fetch.py read <address>`). A page that the reader refuses is opened with no other tool: then the saved ad is used.
2. **The checks before any work.** Each one can end the work:
   - the limit of applications of the week, only when you set one (`python3 scripts/limits.py application`, exit 3: your limit is reached; with no limit it always ends with exit 0);
   - never twice (`python3 scripts/job_applied.py check`, exit 3: the application was sent before);
   - the company limit, from the table "Application limits" in `my/search/open-processes.md`;
   - a closed role;
   - the pay floor of your profile.
3. **The channel.** The command reads in the live ad how the employer takes applications: a form, an email address for the documents, or another way.
4. **The documents.** The skill `application-tailor` makes the folder `my/applications/<folder>/` with the ad, the CV and the letter. It compares the ad with your facts and goes on with no stop: a gap stays out of the documents. For a senior role, the skill `positioning` gives the line of the documents first. The letter is written with the skill `writing-process:cover-letter`, when the plugin is installed. Each sentence is one of your facts.
5. **The check.** The verifier checks both documents against your facts and the region file. A document that fails is not finished.
6. **The answers of the form.** They are in your profile: setup asks for them one time. For a field with no saved answer, the command uses a file of yours that shows it, or it leaves the field empty when the form does not require it. For a required field that no file answers, the job card is blocked with that one question, and your answer is saved for the later forms. No answer is guessed.
7. **The form.** The agent opens the apply page in the form browser, fills each field, and uploads the files. A login goes through the login helper when your computer file names a password manager; if not, you sign in. A puzzle that tests for a person is your step: the card is blocked with it.
   - "Forms by hand" is the fallback, when no form browser answers: the file `my/applications/<folder>/form-answers.md` holds the answers and the files to upload, and you fill the form.
   - With the word `test` (`/apply <number> test`), the agent fills the local test form of the system only. That page is on your computer, and nothing is submitted.
8. **The submission.** The command checks the pay floor and "never twice" one more time, and that each required field holds its answer. It ticks a required box of the data and privacy policy. Then it presses the button that submits, one time.
9. **The state.** The row of the tracker gets the date of today, the card moves to `applied`, and the receipt email gets its label when a mail connection is there. A card that the command cannot finish is blocked with the one step that you do next. After you did a step yourself and sent the application, say so.

You switch four parts off with values of your profile: `profile.apply.submit` (the agent stops before the last button), `profile.apply.consent` (the agent ticks no consent box), `profile.apply.accounts` (the agent asks before each new account) and `profile.email.send`. Setup asks for each of them one time, when it does something in your setup: with "forms by hand" it asks only about the email. To change one: `python3 scripts/settings.py set profile.apply.submit off`.

What the command never does: solve a puzzle that tests for a person, tick a box that the form does not require, tick a declaration that is no data and privacy policy and no terms of a portal, type or read a password, change to another channel than the channel of the ad.

### An application by email

The application command does this part by itself when the ad says that the documents go to an email address. `/apply-email <folder of the application>` runs it alone. State: built, not tested.

- The default: the agent sends the email with the mail connection of the session, with no question for each email. One email is given to the mail connection one time.
- With `profile.email.send` set to `off`, or with no mail connection that can send, the email is prepared and not sent. The file `my/applications/<folder>/email.txt` holds it, and you send it from your own mailbox. Then type `/apply-email sent <folder>`.
- After the email went out, the tool refuses each new email for this folder.

### A form that was filled and not submitted

`/apply-submit <numbers of job cards>` submits the forms that the application command filled and left open, because you switched its submission or its consent off. Only you start it. It shows one warning with each declaration, word for word, and it waits for the words `yes, submit`. State: built, and not tested on a form of an employer.

### More than one application at a time

```
python3 scripts/batch.py start <card> <card> ...
python3 scripts/batch.py sent <card> <card> ...
python3 scripts/batch.py loop
```

`start` opens one session of Claude Code for each job card, side by side in tmux. Each session runs `/apply` for its card: it fills the form, submits it and moves the card. A session runs in the automatic permission mode, because no user sits at its screen; `python3 scripts/settings.py set computer.batch.permissions ask` changes that. `sent` closes the sessions of the named cards, and it tells a session whose card waits for you that you submitted its form. `loop` starts 5 cards of the horizon "now" in each cycle, 5 cycles, with a wait of 480 seconds. The applications of one week have no limit by default. When you set a limit, it stops each start: exit 3. A user who works in Herdr sets `computer.batch.program` to `herdr`: `scripts/batch_herdr.py` has the same commands (built, not tested by a user). Its loop starts 9 cards of each horizon in a cycle, in the order of the board, and waits 600 seconds.
### Your documents

Certificates and references are your files in `my/documents/`.

| Command | What it does |
|---|---|
| `python3 scripts/documents.py list` | Each entry, and each file that has no entry |
| `python3 scripts/documents.py add FILE --kind KIND --label LABEL` | Say what one file is. KIND is certificate, reference or other |
| `python3 scripts/documents.py approve` | Record that you approved each entry. Only after you read the list |
| `python3 scripts/documents.py pick FILE... [--max-kb NUMBER]` | Print the path of each file to attach. Exit 1: attach none of them |
| `python3 scripts/documents.py small` | Make a small version of each PDF, for a form with a size limit |

### Add a source of your career

A CV is one source of your career. You can have more: a profile on a network, a code account, a blog, articles, talks, a website, an older CV, a reference letter. Setup asks for them one time. To add one at a later time, tell the agent the link or the file, or run `python3 scripts/career_sources.py add KIND WHERE`. The agent reads it (`read N`), lists the facts that your CV does not have (`facts N`, `new`), and you confirm the list in one answer (`confirm`). Only then a fact counts: it is in `my/facts.md` with its origin. A fact that contradicts your CV is a question for you. A page that needs a login is not read: export it to a file or paste its text.

### Change your contact data

The header of the CV and of the letter shows your contact data. The data is in your profile, `my/profile.json`. The header shows your name in capital letters and the line below it. Then it shows these lines in grey, in this order: the email, the LinkedIn address, the phone, the city with the country, the GitHub address, the website, and each other line. The street and the postcode show above the city only when the rule `photo_personal_data` of your region has the value `address` = `full`. No shipped pack has this value: the header shows the city and the country. Each field but the name and the email is optional: an empty field prints nothing.

| Command | What it does |
|---|---|
| `python3 scripts/setup_cv.py line <field> '<value>'` | Save one value and make `my/identity.tex` again, in one command. With no value: remove the field. Example: `python3 scripts/setup_cv.py line linkedin 'linkedin.com/in/<your name>'` |
| `python3 scripts/settings.py set profile.person.<field> '<value>'` | Change or add one value. The fields: `name`, `email`, `phone`, `street`, `postcode`, `city`, `country_name`, `linkedin`, `github`, `website`, `tagline`. `country_name` is the country as the header prints it: with none, the header shows the name that the pack of your country gives. `python3 scripts/setup_cv.py line country_name` with no value takes the country out of the header and out of the answers for a form |
| `python3 scripts/settings.py set profile.person.extra '["<line 1>", "<line 2>"]'` | The other lines of the header, as one list: for example a portfolio or a second phone number |
| `python3 scripts/settings.py clear profile.person.<field>` | Remove one field |
| `python3 scripts/setup_cv.py identity` | Make `my/identity.tex` from the profile again. Run it after each change: the documents read the file, not the profile |

Give an address with or without `https://`. The header shows it without, for example `linkedin.com/in/<your name>`. In the second style (`cvstyle_v2`, the default) it is plain grey text. In the first style (`cvstyle`) it is a blue link, and a click on it opens the full address.

The line below the name (`profile.person.tagline`) is a default. Each application gets its own line, written for its ad from your facts: the line `\cvtagline{...}` in the CV and in the letter of the application. A CV with no such line shows the default.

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

The scheduled tracker update is one run each week, with no session open. It reads the replies in your job mail with four tools that only read, and it writes the stages into the tracker. Linux and WSL only. State: built, not tested. Setup does not offer it before its one run on a real mailbox: you start it by name, with `/setup timer`.

- The proposed time is friday at 18. You answer the proposal: ok, another day and hour, or later.
- The run uses tokens of your plan. Its lines go to the file `tracker-update.log` in the folder `my/logs/`.
- `/setup timer off` removes it. `python3 scripts/tracker_timer.py status` says on or off.

## The mail labels

The three labels are `job`, `action` and `rejection`. `/setup-accounts labels` makes them after your yes. Say "label my job emails": the skill `label-job-emails` puts the labels on the job mails of the last days. It puts labels on and does no other thing with a mail. State: built, not tested.

The mail connection of the session does not show the Spam folder. `python3 scripts/list_spam.py [DAYS]` lists it through the optional script login. Without that login it ends with exit 3 and says that the Spam folder was not read.

## The interview guide

Say that you have an interview. The skill `interview-simulator` reads the application, researches the employer, and writes one interview guide into the folder of the application, as Markdown and as a PDF.

- You paste the profile text of each interviewer yourself. The agent never reads the page of a person on a network for careers. When you give the link of a profile, the guide prints it beside the name of that person.
- `python3 scripts/interview_guide.py render FILE.md` makes the PDF. Exit 1: it was not made. The guide has one font, Inter: when it is not installed, the command names it and how to install it, and it makes no PDF in another font.
- `python3 scripts/interview_guide.py page URL` reads one web page through the page reader. Exit 1: the page was not read, and no other tool is tried for that host.

## Recruiters

The skill `positioning` positions you for a kind of role with no ad, and it writes the emails to recruiters. You send each email yourself.

```
python3 scripts/outreach.py check KIND FILE
python3 scripts/outreach.py log --date DATE --firm FIRM --person PERSON --kind KIND
python3 scripts/outreach.py list
python3 scripts/outreach.py wait
```


The last command prints the days that your region pack gives between the first email and a second email after no answer. The assessment of the skill lists six signals of readiness for a role at your level or higher, and its positioning statement has 3 to 5 sentences.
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

## Your own changes

Each change that is only for you has a place in the personal folder `my/`. The system reads that place first and its own file second. A change there stays after an update, and it never reaches the shared repo: git ignores `my/`. Change no file outside `my/` for yourself: the next update stops at such a change. Ask your assistant for the change: it writes the place and tells you where it is.

| Kind of change | Place | How it works |
|---|---|---|
| The look of the documents: a style or a template | `my/latex/` | `python3 scripts/latex_build.py own cvstyle_v2.sty` copies the shared file there. Change the copy: a colour, a header line, an order of sections. Each compile uses it in place of the shared file, and its second line says which own files it used. `python3 scripts/latex_build.py template cv.tex` prints the template that an application starts from: your own one when it is there |
| Your rules | `my/rules.md` | Each agent reads it last. A rule there is stronger than a rule of the system |
| The words to use and to avoid | `my/words.md` | Two lists below the headings `## Use` and `## Avoid`, one word or phrase in each line that starts with `- `. The CV and the letter are written with the first list. The check of an application fails a document that holds a word of the second list |
| The answers of forms | `my/profile.json`, the field `form_answers` | `python3 scripts/settings.py set profile.form_answers.<name> '<the answer>'` |
| An own step of a command or a skill | `my/steps/<name>.md` | `<name>` is the name of the command or the skill, for example `apply` or `application-tailor`. The agent reads the file after the text of that command or skill, and does each step at the place that the file names |

The example person shows one change of each kind: `examples/person-de/latex/cv.tex`, `examples/person-de/rules.md`, `examples/person-de/words.md`, the field `form_answers` of `examples/person-de/profile.json`, and `examples/person-de/steps/apply.md`.

## The backup

When you named a backup folder in setup, the first daily or weekly search of each day saves your folder `my/` there, as one ZIP file with the date in its name. When it fails, for example because the disk is not connected, the report of the search says so in one line, and the search goes on. `python3 scripts/backup.py` makes a backup now, and `python3 scripts/backup.py list` shows each one. The newest 7 stay, and an older one is deleted. Three groups of files stay out: the browser profiles with your logins, the pages that setup kept with the output of the installers, and the dated copies of the search database. To name another folder: `python3 scripts/setup_computer.py backup "<the folder>"`, or `none` for no backup.

To get your data back, do it by hand, because no command does it. First copy the ZIP file that you want to another folder: a new search deletes the oldest backup. To get one file back, open the ZIP file and copy that file to the same place in `my/`. To get all back, close each session of your agent program, rename the folder `my/` if it is still there, and unpack the whole ZIP file into a new folder `my/`, so that `my/profile.json` is there: `python3 -m zipfile -e "<the ZIP file>" my/`, from the root of the repo. On a new computer, clone the repo first. Then run `python3 scripts/setup_check.py`: it names what is missing. On a new computer, run `/setup computer` too, because the places of the programs are different there, and sign in to the job browser again.

## A new version

You hear about a new version by itself. One time a day, the system asks the remote of your clone for its newest commit. When no answer comes, it asks again at the next session. When a new version is there, you see one line with the name of the version. Claude Code shows it on the screen at the start of a session. With another agent program it is the last line of the daily or the weekly search. When nothing is new, when there is no network, or when the remote wants a login, you see nothing, and nothing waits longer than 5 seconds. The look changes no file of the repo: you decide when you take the version. `python3 scripts/settings.py set profile.update_look off` switches it off, and `on` switches it on again.

To take the version, type `/update`. The tool stops when a tracked file has a local change, runs one pull, and then checks the personal folder and the settings. It writes nothing in `my/`. When the new version changed a shared file that you replaced in `my/latex/`, or the text of a command or a skill that has own steps of yours in `my/steps/`, the tool names that file: your own file is still used, and you compare the two. When a check fails, it shows the one command that returns to the commit before the update, and you decide.
