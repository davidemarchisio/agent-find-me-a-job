# Changes

One entry for each version. A version is one release commit, and its name is its date. The newest version is first.

Each entry has the date, the changes, and the line "What you must do". Take a new version with `/update`.

## 2026-12-27

- The first version: the setup, the search for jobs, the CV and the letter for one ad, the application up to your yes, the tracker and the update.
- The section "What works in this version" of `README.md` gives the state of each part.
- The readers of the five large job sites are on by default. You can switch each of them off.
- The job sites that an agent in a browser reads in the weekly search are on by default too. For Germany these are StepStone, Interamt, JOIN, Wellfound, Welcome to the Jungle, Experteer, t3n and academics.de, and XING. The status of each stays as it was read, and you can switch each of them off. The section "Change your sources" of `README.md` has the table.
- The leakage sample is on: each week the agents search reads 3 more sources in full, to find the jobs that the searches by title missed. Its report is in the log of the agents search. `python3 scripts/settings.py set profile.search.leakage_sample 0` turns it off.
- The start values of the token limits fit the agents and the sample: 60 million tokens a week for the agents, and 90 million as the week value that only warns. One agent stops at 5 million tokens, as before.
- The UK has a source pack. The folder `docs/` has the documentation.

The test runs of the build found faults. These were repaired before this version:

- Setup: the CV step is done only after its check, and a question that is open is asked again after a restart. The chat language and the answer to the mail question are saved. The last screen and `/setup check` count the same points. The install list names each package one time.
- Setup: it makes the file `my/rules.md` and asks one time for your rules. A placement during a training counts as a part of the training, not as a job. The examples of the interview are English, and German for Germany and Austria.
- Setup: the install list names Ghostscript, which makes the small version of a document, and curl, which the two browser scripts use. The screen of the weak rules has its own sentence for a rule whose pages do not agree. A run for a pack of more than one country takes your country when the pack covers it.
- Setup: the computer step is done only after the hooks are on, the test PDF compiled and the search browser started. Before, it was done after the look at the programs and the answer for the backup folder.
- Setup: it tests the readers of the five sites, and the reader in a browser. A region whose working sources are these readers can get the state "ready". The message of a region with too few sources names what is missing. The region builder reads no job site for advice.
- Search: an ad from a feed that names no employer gets the name of the source as a stand-in, and two such ads stay two job cards. The saved ad holds the job data of the page, not the whole page. The status names a search that is off. The tokens of setup count for the week.
- Search: the reader for LinkedIn sends the name of the country that the site knows. The reader for Glassdoor reads the ad texts. The page reader reads a list of up to 16 MB.
- Search: the readers for LinkedIn, Indeed and Glassdoor search in one way: one call for each title with the place of your pack, 50 jobs and the ad texts. A request that the site refuses is left out and the search goes on. A refusal stops no site for the day, and these three sites have no limit of one search a day. The reader for LinkedIn then reads the ad text of each job that has none.
- Search: no script reader of the five sites has a limit of one search a day now. The reader for the job board of the Bundesagentur für Arbeit reads each next page of a title. When a site refuses a request, that reader ends for the run only: the next search asks again. A request that gets an error is made one more time after 3 seconds.
- Scores: a reason that says "fits" is shown only with its origin in your scoring rules, in the score check and on a job card.
- Applications: the check of an application fails for a section file that the CV does not load. `python3 scripts/job_applied.py check` compares the names of the tracker with the names of the job cards.
- Tools: a command of the title list that fails, and a wrong name for the agents search, end with one line and an exit code. A wrong call of `scripts/robots.py` ends with exit 2, not with the code of "forbidden". The dry mode of `scripts/job_rescore.py` opens the state of the search read-only. The dated copy of `python3 scripts/job_same.py dupes --apply` goes to the folder `backups`, as each other copy. The accounts step names the login helper only when the password manager and its vault are both saved. The container runs the tests of `optional/` too.

What you must do: run `/setup`.
