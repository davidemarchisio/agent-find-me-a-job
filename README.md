**English** | [Deutsch](README-de.md) | [Italiano](README-it.md)

# agent-find-me-a-job

This system looks for jobs and applies for them. It runs on your own computer, inside Claude Code or OpenCode.

You tell it who you are and what work you want. Then it does these tasks:

- It searches job sites and shows you the jobs that fit you.
- It writes a CV and a cover letter for each job. It uses only facts that you gave it.
- It fills in the application form and sends it.
- It keeps a list of your applications.
- It helps you prepare for an interview.

## Install

Open Claude Code or OpenCode, in any folder. Copy this text and paste it:

```
Install this GitHub repo for me:
davidemarchisio/agent-find-me-a-job

1. Clone it into my home folder.
2. Read its INSTALL-FOR-AGENTS.md.
3. Follow that file to the end
   and set up the system with me.
```

The agent installs the system and asks you questions. Have your CV at hand. If you have no CV, the agent interviews you and writes one.

You can stop at any time. The system saves your answers. To continue, open the new folder `agent-find-me-a-job` in your agent and type `/setup`.

## What you need

- Claude Code with a Claude plan, or OpenCode. An API key for Claude does not work.
- Windows with WSL 2, Linux or macOS. Windows without WSL does not work.
- A CV in a language with Latin letters, such as English, German or Italian.

## How to use it

Start your agent in the folder `agent-find-me-a-job`. Then write what you want:

- "Search for jobs" starts a search. Each good job gets a card with a number.
- `/apply 12` applies for the job with the number 12.
- "Update the tracker" looks for replies to your applications, if you connect your mailbox.
- "Prepare my interview" makes a guide for the interview.

[The daily use](docs/daily-use.md) explains each of these.

## Read this before you start

**It sends applications without asking you.** The command `/apply` fills in the form, accepts the privacy policy and sends the application. It can also create an account on a job site. If you want to send each application yourself, run this command:

```
python3 scripts/settings.py set profile.apply.submit off
```

This command stops the forms only. [The details](docs/details.md) show how to stop emails, new accounts and privacy boxes.

**Your CV leaves your computer.** The company that runs the AI model receives your CV, your profile and the job ads. Employers receive your applications. [Your data](docs/limits-cost-privacy.md) lists everything else.

**Some job sites do not want this.** The terms of LinkedIn, Indeed, Glassdoor, XING and the Bundesagentur für Arbeit forbid automated reading. The system reads them anyway, because most jobs are there. Some other sites forbid it too. You decide, and you can switch each site off. [Sources and regions](docs/sources-and-regions.md) tells you how.

**Share the link, never the folder.** Your folder contains your CV and your personal data. If a friend wants the system, send the link to this page.

## What works today

The system is new. The automatic tests pass, but nobody has tested the full path from installation to a sent application. No application has gone to a real employer yet. Check the first ones carefully.

- We built and tested it on Windows with WSL 2. On Linux, we tested the parts that need no desktop browser. We did not test it on a Mac.
- Germany, Italy and the UK have a list of job sites. For other countries, the agent looks for job sites during setup.
- We do not know the cost yet. Each search and each application uses part of your Claude plan. More job sites use more of it.

[The details](docs/details.md) give the test result for each part, each country and each job site.

## If something goes wrong

Type `/setup check`. It tests the system and changes nothing. [When a step fails](docs/when-a-step-fails.md) explains each error message.

To report a problem, send the result of `/setup check` and describe what happened. The result contains no personal data. Do not send the folder or its log files.

## More information

These pages are in English.

- [Install and first setup](docs/install.md) explains the nine steps of setup.
- [Reference](docs/reference.md) lists each command.
- [The states](docs/states.md) lists what is tested and what is missing.
- [For the developer](docs/developer.md) explains the code.
- [Practice run](docs/practice-run.md) and [its answers](docs/practice-run-answers.md) show how we test setup.
- [Install and setup, for an agent](INSTALL-FOR-AGENTS.md) is the file that your agent reads.
- [Changes](CHANGELOG.md) lists what is new in each version.

If you live in Germany, the system can also examine a problem at work, such as a dismissal. This is not legal advice and does not replace a lawyer.

## Licence

You can use, change and share this repo for free, but not for commercial purposes. You cannot sell it. The licence is the PolyForm Noncommercial License 1.0.0. The file [LICENSE](LICENSE) has the full text, and only that text counts.

The owner gives you two extra permissions. They restrict nothing.

1. **Your own job search is non-commercial use.** This is also true when the new job pays you.
2. **Your documents are yours.** This includes each CV and letter that you make here. You owe no credit for it, and it is not under the licence of this repo.

For commercial use, ask the owner for a licence first. Some files come from other people: see `THIRD-PARTY.md`. If you want to send a change, read `CONTRIBUTING.md` first.
