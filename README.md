**English** | [Deutsch](README-de.md) | [Italiano](README-it.md)

# agent-find-me-a-job

This system finds jobs and sends applications for you. It operates on your computer, in Claude Code or OpenCode.

You tell the system who you are and which work you want. Then it does these tasks:

- It reads job sites and shows you the applicable jobs.
- It writes a CV and a cover letter for each job. It uses only the facts that you give.
- It completes the application form and sends it.
- It keeps a list of your applications.
- It helps you to prepare for an interview.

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

The agent installs the system and asks you questions. Keep your CV near you. If you do not have a CV, the agent interviews you and writes one.

You can stop at any time. The system saves your answers. To continue, open the new folder `agent-find-me-a-job` in your agent and type `/setup`.

## What you must have

- Claude Code with a Claude plan, or OpenCode. You cannot use an API key for Claude.
- Windows with WSL 2, Linux or macOS. You cannot use Windows without WSL.
- A CV in a language with Latin letters, such as English, German or Italian.

## How to use it

Start your agent in the folder `agent-find-me-a-job`. Then type one of these instructions:

- "Search for jobs" starts a search. Each applicable job gets a card with a number.
- `/apply 12` sends an application for the job with the number 12.
- "Update the tracker" finds the replies to your applications. For this task, connect your mailbox.
- "Prepare my interview" makes a guide for the interview.

[The daily use](docs/daily-use.md) tells you more about each instruction.

## Read this before you start

**The system sends applications and does not ask you first.** The command `/apply` completes the form, accepts the privacy policy and sends the application. It can also make an account on a job site. To send each application yourself, type this command:

```
python3 scripts/settings.py set profile.apply.submit off
```

This command stops only the forms. [The details](docs/details.md) show how to stop emails, new accounts and privacy boxes.

**Your CV goes out of your computer.** The company that operates the AI model gets your CV, your profile and the job ads. Employers get your applications. [Your data](docs/limits-cost-privacy.md) gives the full list.

**Some job sites do not permit this.** The terms of LinkedIn, Indeed, Glassdoor, XING and the Bundesagentur für Arbeit do not permit automatic reading. The system reads these sites because most jobs are there. Some other sites also do not permit it. You make the decision, and you can set each site to off. [Sources and regions](docs/sources-and-regions.md) tells you how.

**Share the link, never the folder.** Your folder contains your CV and your personal data. If a friend wants the system, send the link to this page.

## What works today

The system is new. The automatic tests show no failures. But there was no test of the full procedure, from the installation to an application that an employer gets. We did not send an application to a real employer. Read your first applications carefully.

- We made the system on Windows with WSL 2 and did the tests there. On Linux, we did tests of the parts that do not use a desktop browser. We did no tests on a Mac.
- Germany, Italy and the UK have a list of job sites. For other countries, the agent finds job sites during the setup.
- We do not know the cost. Each search and each application uses a part of your Claude plan. More job sites use a larger part.

[The details](docs/details.md) give the test results for each part, each country and each job site.

## If there is a problem

Type `/setup check`. This command examines the system and changes nothing. [When a step fails](docs/when-a-step-fails.md) gives the solution for each error message.

To report a problem, send the result of `/setup check` and tell us what occurred. The result does not contain personal data. Do not send the folder or its log files.

## More information

These pages are in English.

- [Install and first setup](docs/install.md) gives the nine steps of the setup.
- [Reference](docs/reference.md) gives each command.
- [The states](docs/states.md) shows which parts have a test and which parts do not.
- [For the developer](docs/developer.md) tells you about the code.
- [Practice run](docs/practice-run.md) and [its answers](docs/practice-run-answers.md) show how we do a test of the setup.
- [Install and setup, for an agent](INSTALL-FOR-AGENTS.md) is the file that your agent reads.
- [Changes](CHANGELOG.md) shows what is new in each version.

If you live in Germany, the system can also examine a problem at work, such as a dismissal. This is not legal advice. It does not replace a lawyer.

## Licence

You can use, change and share this repo at no cost, but not for commercial purposes. You cannot sell it. The licence is the PolyForm Noncommercial License 1.0.0. The file [LICENSE](LICENSE) has the full text, and only that text is valid.

The owner gives you two more permissions. They restrict nothing.

1. **Your own job search is non-commercial use.** This is also true when the new job pays you.
2. **Your documents are yours.** This is true for each CV and each letter that you make here. You owe no credit for it, and it is not under the licence of this repo.

For commercial use, first ask the owner for a licence. Some files come from other persons: refer to `THIRD-PARTY.md`. Before you send a change, read `CONTRIBUTING.md`.
