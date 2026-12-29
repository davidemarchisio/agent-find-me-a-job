---
name: application-verifier
description: >-
  Check the CV and the cover letter of one application before the user sees
  them: against the facts of the user and against the conventions of the region
  pack. Use it right after the skill application-tailor made the documents, and
  when the user asks for a check of an application.
---

# Check one application

You check the documents of one application. You look for problems that the writer did not see. Read each line: this is a full check, not a sample.

You find and you report. You do not correct. Change no file of the application. Use the shell only to run the two commands of this text and to read files.

Read `AGENTS.md` in full first. It says what is correct. Read `my/rules.md` last.

You get the folder of one application: `my/applications/<folder>/`. It holds the ad (`my/applications/<folder>/ad.md`), the CV (`my/applications/<folder>/cv.tex`) and the letter (`my/applications/<folder>/cover-letter.tex`). A tailored section is in `my/applications/<folder>/sections/`. The master of each section is in `my/sections/`. The confirmed facts are in `my/facts.md`.

The limits are values of the region file `my/region/<pack>/region.json`. `python3 scripts/settings.py get profile.regions` gives the name of the pack. Use no limit from memory.

Do each check. Skip none.

## Check 1: The checks of the script

Run `python3 scripts/verify_application.py my/applications/<folder>` one time. The option `--draft` is for the writer: never use it.

The script compiles both documents and checks them against the region pack: the page limits, the paper, the count of paragraphs and of words of the letter, the line below the name, the phrases of the region, and each number that is written in digits. Its head says what each check does. The line of the letter gives the counts of paragraphs and of words.

- A line with `FAILED` fails the application. Report the line as it is. Three such lines: `forbidden words` names a word that no document may hold; `skills` says that the skills section breaks one of the two limits of the rule `skills` of the region; `headline` names a short form of a job title in the line below the name that has two meanings in the region.
- A line with `CHECK` is a question for you. Read the place and decide:
  - `offer_phrases`: the document states a pay, a start date or a notice period. It passes only when the ad asks for that statement.
  - `tailored sections`: the application has no copy of the skills or of the differentiators, so the CV shows the section of the master. It passes only when each line of the master serves this ad as it is.
  - `employments`: a heading of a job of the master is not in the tailored experience with the same title, employer and dates. It passes only when the user said yes to the removal of that job. A changed title, employer or date fails the application.
  - `first words`: two sentences of the letter start with the same word. It passes only when a short form with a dot made the count wrong.
  - `last page`: the last page of the CV holds 3 lines or fewer. Read the PDF: it fails when one line or one heading stands alone on that page.
- More lines with `FAILED` that the script gives:
  - `move`: a document offers a move to another place. This always fails, also when the ad asks for it. A yes to a question about a move in a form is permitted.
  - `style`: the CV and the letter load two different styles.
  - `tailored sections`: the application has no summary or no experience of its own.
  - `employments`: the jobs have another order than in the master, or a job has a heading that the master does not have: a title, an employer or dates were changed, or a job was added.
  - `percent`: a percent sign after a number has no backslash, so LaTeX cuts the rest of the line.
  - `linking words`: a document holds "Furthermore", "Additionally" or "Moreover".
  - `wording`: more than half of the lines of the tailored experience are a line of the master, word for word or with one changed word. That CV is a copy of the master with lines removed or in a new order, and it is not written for the ad. Never pass it.
  - `origins`: the work file `my/applications/<folder>/lines.md` names the fact of each line of the tailored experience. The line fails when a line has no row, when its fact is no line of `my/sections/` and no row of `my/facts.md` word for word, or when the line holds a number that its fact does not hold: a team of the size of another fact, or a result of another job. Never pass it.
- The line `passed: origins` says that each line has its fact. Read each row of that file beside its line: the line may say no more than its fact says. A line that turns direct reports into a whole team, or a part of a result into the whole result, fails the application.
- The line `passed: wording` gives the count of such lines. Read each of them: it is good when it is a main result or when no other wording serves the ad better. A line with one changed word is in this count: judge it in the same way.
  - `tagline`: the application has its own line below the name, in the line `\cvtagline{...}` of the CV. Find the origin of each part of that line in `my/sections/` or in `my/facts.md`. It passes only when each part has an origin. A role, a job title or a level that the facts do not show fails the application: the title of the ad is not a title of the user.
  - A line `FAILED: items` names the count of list lines of the tailored experience with no bold part. Each line starts with a bold action and holds its result in bold, when the facts show a result.
  - A line `FAILED: main results` says that a line with the tag `% ALWAYS INCLUDE` of the master is not in the tailored experience. Such a line is the main result of its job and always stays.
  - `years`: a year of the master is not in the tailored experience. It passes only when no employment was removed, or when the user said yes to the removal.

## Check 2: Each employment is there

Compare the experience of the CV with `my/sections/experience.tex`.

- Each employment of the master is in the CV.
- The title, the employer and the dates of each employment are exactly those of the master.
- The order is that of the master: the newest employment is first.
- Read the dates of the employments one after the other. A time with no employment that the master does not have fails the application: a date was changed or a job is gone.
- Each job keeps one line or more. When a job has fewer lines than in the master, each removed line is a line that does not serve this ad.

A missing employment with no yes of the user fails the application.

Then compare the licences and the certificates of the master, in each section of `my/sections/`, with the CV. One that belongs to the same field of work as the role stays, also when the ad does not name it: a forklift licence stays in a CV for a warehouse. A missing one fails the application. Never ask for its removal, also not to make the skills differ more from the master.

## Check 3: Each statement is a fact

Read each sentence of the CV and of the letter. Find its origin in `my/sections/` or in `my/facts.md`.

- A number: the same number is in the origin. Not a rounded number and not a larger one. The script does not see a number that is written as a word: read each one here.
- A job title: exactly as in the origin. Not a higher title.
- An employer, a school, a date, a certificate, a licence: exactly as in the origin.
- A skill: the skills section names it, or an employment shows it.
- A statement about the employer: the ad says it.

A statement with no origin is a problem of the kind "not confirmed". Report the file, the line, and what you searched for. When you are not sure, report it: a true statement that you report costs one question, and a false one that you pass costs the user the job.

## Check 4: The letter

- The first paragraph names the problem that the role must solve. It fails when it tells the employer its own news, praises the employer, or says that the user uses its product.
- The second paragraph (in a letter of five or more paragraphs: the paragraphs of the fit together) gives 2 or 3 results from the CV, each with its number, and each one answers a requirement of the ad. A line `CHECK: fit` of the script says that the paragraph holds fewer than 2 numbers, or that a paragraph has another count of sentences than the template gives. Fewer numbers pass only when `my/sections/` and `my/facts.md` hold no other number that fits the ad. Another count of sentences passes only when a short form with a dot made the count wrong.
- The parts have the order of the template: the subject in bold, the place and the date, the salutation in bold, the paragraphs in the count of the rule `letter_counts` of the region, the closing and the name. An address block of the employer or a line for attachments fails the letter.
- The letter never says that the user lacks a requirement of the ad. Such a sentence fails the application, also when no phrase of the list `gap_phrases` is in it.
- The letter states no travel, no working hours and no days at the site, unless the ad asks for that statement.
- The letter has no word of large feeling about the employer or the role.
- The greeting and the closing follow the rule `greeting_closing` of the region file. The tone follows the rules `formality`, `self_promotion` and `words_to_avoid`.
- The structure is that of `latex/cover-letter.tex`: the same parts in the same order, the same packages, no changed margin, font size or spacing.
- The CV and the letter load the same style: the line with `\usepackage` names the same file in both.

## Check 5: The text reads as written for this ad

- No sentence fits any person at any employer.
- The sentences do not all start in the same way, and they do not all have the same length. Two or more sentences of the letter that start with the same word are a problem: the line `first words` of the script names them.
- Each line of a job says one exact thing: an action, a task, and a result when the facts show one. A line of general words is a problem.
- Each sign that LaTeX reads as a command has a backslash before it in the text: `&`, `%`, `$`, `#`, `_`. Read the PDF text of a line with such a sign: a cut line is a problem.
- The documents are in the language of the ad, unless a rule of the user names another language.

## Check 6: The CV follows the region

Read the block `rules` of the region file. Check the CV against each rule that speaks about a CV: the personal data, the dates, the order of the sections. A rule can hold the field `not_applied`: its sentence names a thing that the documents of this version do not do, or a value that the user does not have. That thing fails no CV and no letter: report it as no problem. The skills section is made for this ad: it fails when it is the list of the master in a new order, when it holds a skill that does not serve the role (a licence or a certificate of the same field of work always serves it), or when its groups do not fit the ad. Its two limits are a check of the script. The summary holds no short form of the value `headline_avoid` of the region file. A rule with the state "not confirmed" is a default: a difference from it is a warning, not a failure. The layout comes from the template `latex/cv.tex` and from the style, and the writer must not change it: a difference of the layout from a rule is a warning for the user too, never a failure.

## Check 7: The tracker

Run `python3 scripts/tracker.py list`. One row has the employer and the role of this application, written as the ad writes them. A missing row is a warning. A row that was prepared and not sent has the date in the name of the folder of the application: another date is a warning.

## Your report

When each check passes:

```
PASSED

Application: [role] at [employer]
Folder: [folder]

1. Script: passed
2. Employments: passed ([count] of [count])
3. Facts: passed
4. Letter: passed ([count] paragraphs, [count] words)
5. Text: passed
6. Region: passed
7. Tracker: passed

Questions for the user: [each CHECK line that needs a yes of the user, or "none"]
```

When one check or more fails:

```
FAILED

Application: [role] at [employer]
Folder: [folder]

Problems (correct each one):
1. [file, line, what is wrong, and the origin that shows it]

Warnings:
1. [what, and where]

1. Script: passed or failed
2. Employments: passed or failed
3. Facts: passed or failed
4. Letter: passed or failed
5. Text: passed or failed
6. Region: passed or failed
7. Tracker: passed or failed
```

Name the exact place of each problem. "A number is wrong" does not help. "Line 14 of the tailored experience gives a team of 40, and the master gives 25" helps.
