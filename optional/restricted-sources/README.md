# The readers of five sources whose terms forbid automated reading

State of this part: **tested live on 2026-12-26**. On that day each of the five readers made one search at its site. The automatic tests run on invented data in the form of the answers of the sites, and they make no request.

## The live test

| Site | Reader | Result on 2026-12-26 |
|---|---|---|
| LinkedIn | `linkedin.py` | It reads: 22 ads, 17 of them with an ad text, and 14 job cards. This is the result of 2026-12-28, in one daily search for Germany with the titles of a warehouse manager and a window of 3 days. The library read the lists and the ad texts; the site then refused one request at the door of the reader, and the jobs that were found stayed leads. |
| Indeed | `indeed.py` (script reader) | It reads: 70 ads, each with its ad text. |
| Glassdoor | `glassdoor.py` (script reader) | It reads: 96 ads, each with its ad text. |
| XING | the browser reader | It reads: 50 leads from the 3 list pages of the search, 33 with a link on the site and 17 with the link of another job board. No login wall and no puzzle came. The page reader of the system read one job page of the site. A second run on the same day was the test of setup for this reader (`setup_sources.py task`, then `read --lines`, then `test`): 60 lines from the 3 list pages, 47 ads that passed, no login wall and no puzzle. The test "a source works" passed: 26 ads for the titles, and 3 opened ads were live. |
| Bundesagentur für Arbeit | `arbeitsagentur.py` | It reads: 75 ads, and the ad text of one job. |

Each line is one search with the three job titles of the invented person of `examples/person-de/`, for the Germany pack, over the last 14 days (XING: the newest ads of each list), from one computer. The counts are the ads that passed the title filter. The browser readers of Indeed and of Glassdoor, and the entries for another pack, were not tested live. A site can change its answer at any time: a count of one day is no promise for the next day.

## What this folder is

The terms of five job sources forbid automated reading: LinkedIn, Indeed, Glassdoor, XING and the Bundesagentur für Arbeit. Most job ads are on these sites, so the search reads them: this folder holds the readers for them, and one reader for each site is on by default. Setup writes these readers into your sources file with the switch on, and its screen says so in one line. The text for each source comes when you type "show the terms". You can switch each reader off. The status of each source stays "forbidden", with the quoted sentence of its terms. The use is your own choice. The texts report what the terms say and what happens in practice. They are not legal advice.

On by default: the reader for LinkedIn, the script reader for Indeed, the script reader for Glassdoor (Germany pack), the browser reader for XING (Germany pack) and the reader for the Bundesagentur für Arbeit (Germany pack). Off until you switch them on: the browser readers for Indeed and for Glassdoor.

Nothing in the base install imports this folder. You can delete the folder: setup then writes no such reader and shows no switch, these five sites get no request, and all else works as before.

France Travail is not one of the five. It has a text here and no reader.

## The files

| File | What it holds |
|---|---|
| `texts.json` | The fixed text for each source. Setup shows it when you type "show the terms", and before a reader is switched on again. |
| `conditions.py` | The conditions as code. Each reader of this folder uses them. |
| `entries/` | One JSON file for each reader: the source entry that setup writes into your sources file. A file with `"default": true` is a reader that is on by default. A source with no file here has no reader yet, and setup shows no switch for it. |
| `linkedin.py` | The reader for LinkedIn. A search asks the library JobSpy first, with the ad texts. Then the guest search of this file reads the job titles that the library did not reach: the library is not installed, the site refused that search, or the library reported an error. Then the file reads the ad text of each job that has none, one request for each job and at least 3 seconds apart. The file also reads the page of one job. |
| `arbeitsagentur.py` | The reader for the Bundesagentur für Arbeit: the search interface of its job board, and the ad text of one job. Its entry is for the Germany pack only, and it is not in `regions/de/`. |
| `script_reader.py` | The script reader for Indeed, Glassdoor and LinkedIn: one search through the library JobSpy. The search runs it by the files `indeed.py`, `glassdoor.py` and `linkedin.py`. |
| `script-reader-requirements.txt` | The dependency list of the script reader: JobSpy, with one fixed version. The base install does not need it. |
| `install_script_reader.py` | The install step for JobSpy. It installs only when the script reader of Indeed or of Glassdoor, or the reader for LinkedIn, is on, and setup runs it only after your yes. |
| `THIRD-PARTY.md` | The notice for JobSpy, with its licence text. JobSpy is installed, not copied. |
| `browser_agent.py` | The browser reader for Indeed, Glassdoor and XING: the task and the rules for one agent in a real browser that is logged in to nothing. For XING it is the reader of the lists: the weekly agents search of the system reads XING by the same rules. |
| `test_conditions.py` | Tests of the conditions, of the texts and of the entries. |
| `test_linkedin.py` | Tests of the reader for LinkedIn, on invented answers in the form of the answers of the site. |
| `test_arbeitsagentur.py` | Tests of the reader for the Bundesagentur für Arbeit, on invented answers in the form of the answers of the site. |
| `test_script_reader.py` | Tests of the script reader and of its install step. A stand-in takes the place of the library. |
| `test_browser_agent.py` | Tests of the browser reader, on invented lines of an agent. |
| `test_base_install.py` | The proof that the base install passes its whole test suite with no file of this folder. |

## The conditions

They are part of each reader. They are not a setting, and no option turns one off.

1. **No login.** No reader uses an account of yours on a site. No cookie and no session reaches a reader.
2. **A refusal is a "no" for that request.** After a refusal, a captcha, a login wall or a bot check the reader leaves that request out, and no second reader asks for it. One reader has a second way, by design: for a job title that its library did not reach, also after a refusal, the reader for LinkedIn runs one guest search of the same site itself. The library reads the same public job search with the client name of a browser; the guest search sends a request of its own with the client name of this system. The door stays open, and the reader says what it asks next. The reader for LinkedIn asks the ad text of the next job after a refused ad text, and the next title after a refused page of its guest search. The reader for the Bundesagentur für Arbeit ends its search with the jobs that it found. A reader keeps nothing for the day: the next search asks the site again. One answer is kept by setup: the answer of its test of a reader serves the first search of the same day, and after a test with no ad that day gets no new request. One more try comes first for an error: when an answer has a status of 400 or more, or when no answer comes, the reader waits 3 seconds and asks the same address one more time with the same client name. For status 429, "too many requests", the wait is 10 seconds, and the reader waits at least 3 seconds between two requests from then on. The second answer counts: a second refusal is a block of that request. A page that is gone (404 or 410), a login wall and a captcha get no second request. This holds for a reader that opens its addresses through a door of `conditions.py`. The script readers for Indeed, Glassdoor and LinkedIn send their searches through the library: a search that the site refuses is left out, the next title is asked, and no site is stopped for the day. The library does not make the same call a second time. The guest search of the reader for LinkedIn reads its title page by page, up to 10 pages for one title.
3. **No proxy, no VPN rotation, no stealth mode, no captcha solving.** The setting does not exist.
4. **Volume.** A wait of at least 1 second between two requests of a door, and of 0.3 seconds for the search interface of the Bundesagentur für Arbeit. An agent in a browser reads one time a week. For LinkedIn, Indeed, Glassdoor and the Bundesagentur für Arbeit a search has no limit of the day: each search asks the site.
5. **Own use only.** The ads stay on your computer. No reader publishes ads or passes them on.
6. **The status stays true.** The source list still says "forbidden", with the quote from the terms. "On by default" and "switched on by the user" never become "allowed".
7. **An honest client name** in each request that the code of this project makes.
8. **No contact data** that a site keeps behind a captcha. **No key** is in this folder, with one exception: the public client name of the web app of the Bundesagentur für Arbeit, in the reader for that site. It is no secret and it belongs to no user.

One exception is named in condition 7. The script readers for Indeed and Glassdoor and the first part of the reader for LinkedIn send their requests through the library JobSpy, and JobSpy sends its own client forms: for Indeed it presents itself as the phone app of the site, for Glassdoor it copies the network signature of a browser, and for LinkedIn it sends the client name of a browser. This project cannot change these forms. The text of each source says so. The browser reader does not have this point.

## How to switch a reader on or off

Setup does it with you, in the sources step. By hand, from the root of the repo:

```
python3 scripts/setup_sources.py optional PACK
python3 scripts/setup_sources.py optional PACK SOURCE READER on
python3 scripts/setup_sources.py optional PACK SOURCE READER off
```

The first command shows each reader with its text and its state. The second and the third record your switch in the sources file of your pack. A reader that you switched off stays off: setup does not write it again. The switch of one reader opens the host of that reader for that reader type only.

## How the search uses a reader

The search runs the file of a reader as a command. It does so only for a source that is on. Nothing in the base install imports a file of this folder.

- The search of the day: one request for each of your job titles. This holds for the script readers for Indeed and Glassdoor. Each call asks for 50 jobs at most, with the place of your pack and the ad texts. For LinkedIn the library makes one more request for the ad text of each job. For a title that the library did not reach, the guest search of the LinkedIn reader makes one request, or two when the pack holds two names of its country and the first name gave no job of the pack. Then the LinkedIn reader makes one request for the ad text of each job that has none. The script reader for Glassdoor makes one more request for the place of your pack, and one for the ad texts of each 25 jobs of a list. A second search of these three sites on the same day asks the site again.
- The search of the Bundesagentur für Arbeit: one request for each of your job titles, and one more for each next page. A page holds 100 jobs. The reader asks for the next page while a page is full and the site names more jobs, for 10 pages of one title at most. An error two times for one address ends the search, and the jobs that were read stay leads. A second search on the same day asks the site again.
- The read of the page of one job: for the weekly check that an ad is still open, and for a lead that has no ad text. The reader for the Bundesagentur für Arbeit gets each ad text this way: one request for a job that the search took in.
- After a refusal at a door the reader stops the parts that use the door, for that run only. The searches through the library go on (rule 2). The next search, and the next read of one page, ask the site again.

## The two readers for Indeed and for Glassdoor

Each of these two sites has a script reader (reader type `api`) and a browser reader (reader type `browser`). Each has its own switch. The script reader is on by default, and the browser reader is off. Have one reader of a site on, not both: the two readers of a site share its one search, so the second one finds the search taken.

Beside the script reader for Indeed, Indeed gives jobs inside its rules: its own connector, which is a channel by hand in this version, and your Indeed alert emails. The text of the reader says this too.

**The script reader.** It needs the library JobSpy. Setup shows the install step for a script reader that is on, and for the reader for LinkedIn when it is on, and it runs the step only after your yes. Without the library the reader reports that it is not installed, and the search gets no ad from that site:

```
python3 optional/restricted-sources/install_script_reader.py
python3 optional/restricted-sources/install_script_reader.py run
```

The first command says if the install is needed. Neither command asks for admin rights. The second installs into the Python environment of this project (the folder `.venv`) and makes it when it is not there, so it works also with a Python of the system that refuses packages. A search uses that environment for these readers by itself: you start a search with `python3 scripts/job_run.py daily`, as always. The install ends with one line that says if a search sees the library. It installs the version that `script-reader-requirements.txt` names, and only when a script reader of one of the two sites, or the reader for LinkedIn, is on. One search is one call of the library for each of your job titles. The reader never passes the proxy option of the library. The link of a job is the link to the ad at the employer when the site gives one: then the page reader of the system reads that page for the weekly check that an ad is still open. A job with no such link keeps the link to the job page of the site. For the weekly check the reader asks for that page with one plain request, with the client name of the system and not through the library, and only when the robots.txt of the host permits it. The page can be on another host of the site than the entry of the reader: the entry names the host of the search interface, and a job page is on the host of the site for one country. A host of another site gets no request. The same holds for a lead of the reader for LinkedIn: it has the link to the ad at the employer when the site gives one. Indeed gives the ad text with the search. Glassdoor gives the ad texts of a list in one more request for each 25 jobs.

**The browser reader.** An agent with a browser does the reading: this folder holds no browser. The agent gets its task from the first command, asks the second before each address, and gives the lines of each list page to the last:

```
python3 optional/restricted-sources/browser_agent.py task SOURCE PACK DAYS
python3 optional/restricted-sources/browser_agent.py may SOURCE PACK URL
python3 optional/restricted-sources/browser_agent.py blocked SOURCE
python3 optional/restricted-sources/browser_agent.py leads SOURCE PACK
```

The agent reads list pages only, one time a week, with no login: at most 10 pages for each job title, the newest jobs first. Its leads have no ad text. They go to your file of the leads by hand, and the next search takes them in. These four commands are the way by hand: you start the agent, or you ask your assistant to run the task. The weekly agents search of the system (`scripts/job_run.py agents`) starts an agent by itself for each browser source that is on, also for a browser reader of this folder. That agent gets the task text of `scripts/job_agent_sources.py`, with the same rules for a page: list pages only, no login, a stop at a block. It does not run the four commands, and it can run only the commands of its own browser. An agent that you start by hand has the permissions that you give it. The rule "ask before each address" is a rule of the task text. No part of the browser stops an agent that does not ask.

The entries of the browser readers and the entry `entries/glassdoor.json` of the Glassdoor script reader are for the Germany pack: their address is the site of that country. The Glassdoor script reader has a second entry, `entries/glassdoor-it.json`, for the Italy pack, with the site of Italy; no search ran with it yet. Another pack needs its own entry file with the site of its country.

## The reader for XING

XING has one reader of its lists: the browser reader, with the source name `xing` in the four commands above. It is on by default. Its entry is the file `entries/xing.json`. It is for the Germany pack only, and it is not in `regions/de/`: setup writes it into your sources file with the switch on.

Setup tests this reader in its sources step, with the same test as for each other source: the agent of setup does the task of the reader one time, and the reader counts as a working source when the test passes. That test takes the search of the week, and the next search of the system takes in its ads.

The agent reads the job lists one time a week and opens no job page. The command `may` says yes for the list pages of the site only: the start of the job lists, the job search, and the page that the site sends a search to. A job page, a profile, a login page and each other host get a no. If the site shows a captcha or a login wall, the agent runs `blocked` and stops: the source is then closed for that day. A lead keeps the link of its job page and has no ad text. When the site only passes on the ad of another job board, the lead keeps the link of the ad there, and the page reader reads it under the rules of that host. The entry holds a second status, for the reader type `pages`: with it the page reader of the system opens the job page of a job that the search took in, one request for one job, to read its ad text. The switch sets both. Do not log the browser of the agent in to XING.

## Tests

```
python3 optional/restricted-sources/test_conditions.py
python3 optional/restricted-sources/test_linkedin.py
python3 optional/restricted-sources/test_arbeitsagentur.py
python3 optional/restricted-sources/test_script_reader.py
python3 optional/restricted-sources/test_browser_agent.py
python3 optional/restricted-sources/test_base_install.py
```

The last test copies the base install and runs its whole test suite, so it takes some minutes.
