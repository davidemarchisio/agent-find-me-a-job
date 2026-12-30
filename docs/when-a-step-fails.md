# When a step fails

This file is for the user. It lists the fixed messages of the tools that stop work, and the one step that you do for each. A message is quoted as the tool prints it. A part in `<...>` is a value of your run.

Three rules hold for each message:

- **A refusal is final for its address.** When a reader says "forbidden", "blocked" or "not read", no other tool, no other client name and no other way is tried for that address in that run. The search goes on with the next page, the next employer board or the next feed, also on the same host. One reader has a second way, by design: for a job title that its library did not reach, also after a refusal, the reader for LinkedIn runs one guest search of the same site.
- **Exit 3 means "save and stop".** A limit is reached, or a tool refuses. All that was saved stays saved.
- **No message holds a value of yours.** A message names the field and the kind of the problem.

When you do not find your message here, run `/setup check`. It tests everything, changes nothing, and names each open point with the command that closes it.

## Setup

| Message | Why | The one step |
|---|---|---|
| "Setup stops here: Claude Code runs with an API key, not with a Claude plan." | The system is built for a plan. With a key, each search and each application is paid at API prices | Log in with your Claude plan (type `/login`), then type `/setup` again |
| "Setup stops here: Windows with no WSL is not supported." | No command of the system runs there | Install the Windows Subsystem for Linux, open the folder in it, then type `/setup` again |
| "macOS: this system is built, not tested." | No test ran on that system | Say "ok" to go on, and expect faults |
| "This version works only with languages written in Latin letters. <Language> is not one of them." | The script of your CV or of the job ads of your country is not Latin | "ok": go on with the limits that the message names. "stop": end setup |
| "the personal folder has no repo of its own: run `python3 scripts/setup_start.py repo` first" | The guard of `my/` is missing | Run `/setup start` |
| A line "FAILED" in the computer step | One install did not work | Run the install line that the step printed, in a terminal of your own. The other parts go on |
| "no supported browser is found. Install one of: ..." | The accounts step found no browser that it can start. It asked no question about a browser, and it stays open | Install one of the named browsers, then type `/setup browser` |
| "Firefox ... is older than version 150" or "... is the Snap package" | This Firefox cannot do the work here. The line names what to install | Update Firefox, or install the package of its maker, then type `/setup browser` |
| "the block of the local files is not proven: ..." | A search agent got no Firefox, because it could open a file of your computer. A policy of your company can be the cause | Install one of the other supported browsers. Then `python3 scripts/setup_browser.py list` shows its program. Save it: `python3 scripts/settings.py set computer.browsers.search_agents PROGRAM` |
| "the copy of Firefox for the search agents cannot be made" | The search agents use a copy of your Firefox, and it needs about 400 MB below the folder of the browser profiles | Make space, or install one of the other supported browsers and save it as in the row above |
| "the job browser is held by another control program, or by one that was stopped in the middle" | Firefox takes one control program at a time | Close the window of the job browser. Then run `scripts/form_browser.sh` |
| "edited since the last record" | You changed a file of `my/` after setup wrote it | Read the difference that setup shows, and say "ok" only when setup may overwrite the file |
| "no shipped pack covers the country of the profile" | No folder of `regions/` names your country | Nothing: setup builds the pack on your computer |
| "saved: candidate N of 20. You can leave now." | No fault: the sources step saved one source | Nothing. You can stop here |

A step of setup that stopped at a limit goes on later: type `/setup` again. Setup says first what was kept.

## Limits

| Message | Why | The one step |
|---|---|---|
| "The limit of applications is reached: <n> of <n> in the week from <day>. This limit stops work: no new application starts before <day>." | The limit of applications of the week that you set. With no value in the profile there is no such limit | Wait for the named day, change the limit (`python3 scripts/settings.py set profile.limits.applications_week NUMBER`), or remove it (`python3 scripts/settings.py clear profile.limits.applications_week`) |
| "The token limit of the agents search is reached: <n>M of <n>M in this week. This limit stops work: save and stop. The agents search goes on from <day>." | The limit of the agents | Wait for the named day, or change the limit: `python3 scripts/settings.py set profile.limits.agents_week_tokens NUMBER` |
| A warning that the tokens of a search are over the daily value | A value that only warns, and only when you set it | Nothing: the search is never stopped for it |
| The session ends with no message | The usage limit of your Claude plan | Start a new session when the plan permits it. Your work is saved after each part |

## The search

| Message | Why | The one step |
|---|---|---|
| "no scoring rules: setup makes them from the CV, and without them no job is scored" | The file of the scoring rules is missing | Run `/setup targets` |
| "an agents search runs now: this one stops" | Only one agents search runs at a time | Wait for the end of the other search |
| A source in the list "failed" | The source gave an error, or it was forbidden or blocked. The search went on without it | Nothing in this search. A source that gives no ad in 3 searches is named for a new test: `/setup sources` |
| "The title list was never built or reviewed with a model: run python3 scripts/job_aliases.py build when there is no list, and python3 scripts/job_aliases.py review when there is one" | A warning: the title list is old or was never reviewed | Run the named command. The first `build` writes the list at once. After a `review`, read the proposal, then run `python3 scripts/job_aliases.py accept` |
| "The sources of the scoring rules could not be checked ..." or "The scoring rules are older than their sources ..." | A warning: your CV or your targets changed after the scoring rules were made | Make the scoring rules again: `/setup targets` |
| "the page reader did not read the page of this link (...). ... The link can still be saved ..." | A job that you gave by a link: the site refused the page reader, its robots.txt does not permit the page, or the page needs a login | Say the employer and the title, or paste the text of the ad. The link is saved with them |
| "no state of the search yet: run a search first" | A tool reads the state of the search, and no search ran | Run a search |
| "no sweep closed a role: nothing to undo" | The undo of the expiry sweep found no sweep | Nothing |
| "The leakage sample is off: you set it to 0." | You turned the sample off | Nothing, or turn it on with the command that the message names |
| "The leakage sample is on and has no source" | No source is on for an agent in a browser, or a status file has a problem | Run `python3 scripts/sources.py check PACK`, then start the sources step again: `/setup sources` |

## One application

| Message | Why | The one step |
|---|---|---|
| "unknown answer: <field> (the profile holds no answer)" and "Guess no answer. ..." | Your profile holds no answer for a field of the form | Nothing, when the form does not require the field: it stays empty. When the form requires it, the job card is blocked with that one question: give the answer, and it is saved for the later forms |
| "unknown answer: <field> (a sensitive answer: only the user gives it)" | A sensitive field that setup never asks for | The same: the card is blocked only when the form requires the field |
| The card is blocked with "Read the filled form and submit it" | You switched the submission off (`profile.apply.submit`) | Read the form in the open tab and submit it, or type `/apply-submit <number>`. Then say that it is sent |
| The card is blocked with "Read the filled form, tick the consent and submit it" | You switched the consent off (`profile.apply.consent`) | The same |
| The card is blocked with the text of a declaration | A required declaration that is no data and privacy policy and no terms of a portal | Read it, tick it yourself if you agree, and submit the form |
| The card is blocked with "Check the form on <host>: the submission was not confirmed" | After the one press of the button, the page did not confirm the submission | Read the open tab. The agent presses no button a second time |
| The card is blocked with "Apply on <host> yourself" | The apply page is on a site of a job source that is off | Apply there yourself, and say that it is sent |
| Exit 3 of `python3 scripts/job_applied.py check` | The application was sent before | Nothing: an application is never sent twice. The card is closed |
| The card is blocked with "The company limits applications. Earliest date: <date>" | A company limit of `my/search/open-processes.md` holds | Wait for that date |
| "not passed: <problem>" of `python3 scripts/latex_build.py compile` | The PDF failed a check: the page limit, a missing character, or the text of the PDF. No PDF stays | The agent cuts text. A margin or a font size is never changed to make a document fit |
| A line "FAILED:" of `python3 scripts/verify_application.py` | The application is not ready | The agent repairs the named point and runs the check again |
| A line "CHECK:" of the same command | A script cannot decide this | The verifier reads the place. For a removed employment it needs your yes |
| "documents: not in the list: <file>", or another line of `python3 scripts/documents.py pick` with exit 1 | A file is not in the document list, its entry is not approved, or the file changed after the approval | Read `python3 scripts/documents.py list`, correct the entry, and say yes: then `python3 scripts/documents.py approve` runs. Until then no file is attached |
| Exit 3 of `python3 scripts/text_script.py` | The ad is mainly in a script that you switched off | No document is made for that ad |
| The card is blocked with "Fill the form with the answer file of the folder and submit it" | No fault: "forms by hand" | Fill the form with `my/applications/<folder>/form-answers.md`, submit it, and say that it is sent |
| The card is blocked with "The page of <host> shows a puzzle: solve it in the form browser" | The agent solves no puzzle that tests for a person | Solve it in the form browser, then start the card again |
| The card is blocked with "Sign in on <host> in the form browser" | The page asks for a login, and the login helper is off | Sign in yourself in the form browser, then start the card again |
| The card is blocked with "Type the login code of <host> into the open page" | The site sent a login code by email | Type the code, then start the card again |

## An application by email

Each refusal of `python3 scripts/apply_email.py` ends with exit 3.

| Message | The one step |
|---|---|
| "the profile holds no sign-off for this language. Ask the user for it and save it: ..." | Give the sign-off for that language. The tool prints the command that saves it |
| "emails are prepared and not sent (the field profile.email.send is off): ..." | You switched sending off. Send the email from your own mailbox, or switch sending on: `python3 scripts/settings.py set profile.email.send on` |
| "this email was given to the mail connection before. ..." | When the email went out: `/apply-email sent <folder>`. After a send call that failed, the agent prepares the email again |
| "an attachment is not in the folder now: run prepare again" | The agent prepares the email again |
| "the tracker holds a row of a sent application for this company and this role: ..." | Nothing: the application was sent before |
| "the email of this application went out: an application is never sent twice" | Nothing |

## The login helper

Setup asks one time for the password manager and its vault. After setup, `/setup helper` asks again. One command turns the helper on or off: `python3 scripts/setup_browser.py helper PROGRAM VAULT` turns it on, with the command-line program of the password manager and the name of the vault, and `python3 scripts/setup_browser.py helper none` turns it off. `python3 scripts/setup_browser.py helper-test` proves on a page of this computer that the helper types a login. You write the access token of the agent into a file that only you can read: no command takes a password or a token.

`node scripts/fill_login.js` prints one line: `ok`, or `failed:` and a code. The first lines of the file explain each code. The codes that need a step of yours:

| Code | The one step |
|---|---|
| `no-manager` | The login helper is off: sign in by hand, or turn it on with `python3 scripts/setup_browser.py helper PROGRAM VAULT` |
| `ask-user` | You switched the new accounts off (`profile.apply.accounts`): a new account needs your yes for this site |
| `captcha`, `code` | Solve the captcha or type the emailed code yourself, then the helper runs again |
| `still-on-login` | The login failed. Sign in by hand |
| `no-browser`, `no-tab` | Start the form browser, and open the login page of the site in it |
| `browser-busy` | Firefox takes one control program at a time: close the window of the form browser, then run `scripts/form_browser.sh` |
| `old-node` | Install Node.js 22 or newer: the helper needs it for Firefox |
| `not-cleared` | Close that tab before any tool reads it |

## The tracker, the mail and the timer

| Message | Why | The one step |
|---|---|---|
| "Error: '<stage>' is not a stage of a reply. Nothing written. The stages: ..." | The stage is not on the list | Use a stage of `python3 scripts/tracker.py stages` |
| A line that starts with "Kept" | The row was further on. Its stage was not changed | Nothing |
| A line that starts with "Unclear" | A reply fits no application | Say which application it is for |
| "The Spam folder was not read: the user did not answer yes to "May I read your job mail?"" | The mail is read only after your yes | `/setup-accounts mail` asks the question |
| "The Spam folder was not read: ..." with another reason | The optional script login is missing, or the mail service gave an error | Nothing: the labels of the Inbox are made without it |
| "stopped: the user did not permit the reading of the job mail" | The timer needs the same yes | `/setup-accounts mail` |
| "stopped: a scheduled call has no mail connection. Update the tracker in a session" | The run of the timer found no mail connection | Say "update the tracker" in a session |
| "timer: the timer is for Linux and WSL only. On macOS: not in this version." | The timer is a unit of systemd for the user | Update the tracker in a session |

## The board

| Message | Why | The one step |
|---|---|---|
| "board: Node.js does not start (...)" | The board needs Node.js | Run `/setup computer` |
| "no actor: run the board through its launcher, or pass --by <name>" | The launcher gives the actor. A call of `scripts/board.js` with no launcher has none | Use `python3 scripts/board.py` |

## The update

| Message | Why | The one step |
|---|---|---|
| "update: stopped. A tracked file has a local change:" | You changed a file of the repo | Move the change to `my/rules.md`, or undo it. Then type `/update` again |
| "update: the pull failed. No file was changed." | Git gave an error | Read the message of git |
| "update: failed: <check>" | A check of the personal folder or of the settings failed after the pull | A line "missing" names a field that the new version needs: `/setup` asks for it. The tool shows the one command that returns to the commit before the update: you decide if it runs |

## The settings

| Message | Why | The one step |
|---|---|---|
| "settings: missing: <field>" | The field has no value | For a field that `/setup check` names: run the step that it names |
| "settings: unknown field: <field>" | The name of the field is wrong | Check the name |
| "settings: a file cannot be read or written (...)" | A file of `my/` has wrong rights, or the disk is full | Check the folder `my/` |

## The checks before a commit (for a developer)

| Message | The one step |
|---|---|
| "file check: <n> file(s) refused. The approved list is scripts/approved-files.txt." | Add the new file to the approved list, or take the file out of the commit |
| "scan: <n> finding(s). A value must be in ... or in ..." | The scan names the file, the line and the kind. Replace the value with an invented value, or change your wording |
| "commit message refused: remove the co-author trailer or the session link, then commit again." | Remove that line from the message |

Never bypass a hook. The file `developer.md` says what each check does.
