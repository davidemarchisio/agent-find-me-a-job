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

Run `python3 scripts/verify_application.py my/applications/<folder>`.

The script compiles both documents and checks them against the region pack: the page limits, the paper, the count of paragraphs and of words of the letter, the phrases of the region, and each number that is written in digits. Its head says what each check does. The line of the letter gives the counts of paragraphs and of words.

- A line with `FAILED` fails the application. Report the line as it is.
- A line with `CHECK` is a question for you. Read the place and decide:
  - `offer_phrases`: the document states a move, a pay, a start date or a notice period. It passes only when the ad asks for that statement.
  - `years`: a year of the master is not in the tailored experience. It passes only when no employment was removed, or when the user said yes to the removal.

## Check 2: Each employment is there

Compare the experience of the CV with `my/sections/experience.tex`.

- Each employment of the master is in the CV.
- The title, the employer and the dates of each employment are exactly those of the master.
- The order is that of the master.

A missing employment with no yes of the user fails the application.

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
- The second paragraph gives results from the CV, and each one answers a requirement of the ad.
- The letter never says that the user lacks a requirement of the ad.
- The greeting and the closing follow the rule `greeting_closing` of the region file. The tone follows the rules `formality`, `self_promotion` and `words_to_avoid`.
- The structure is that of `latex/cover-letter.tex`: the same parts in the same order, the same packages, no changed margin, font size or spacing.
- The CV and the letter load the same style: the line with `\usepackage` names the same file in both.

## Check 5: The text reads as written for this ad

- No sentence fits any person at any employer.
- The sentences do not all start in the same way, and they do not all have the same length.
- The documents are in the language of the ad, unless a rule of the user names another language.

## Check 6: The CV follows the region

Read the block `rules` of the region file. Check the CV against each rule that speaks about a CV: the personal data, the dates, the order of the sections, the limits of the skills section. A rule with the state "not confirmed" is a default: a difference from it is a warning, not a failure. The layout comes from the template `latex/cv.tex` and from the style, and the writer must not change it: a difference of the layout from a rule is a warning for the user too, never a failure.

## Check 7: The tracker

Run `python3 scripts/tracker.py list`. One row has the employer and the role of this application. A missing row is a warning.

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
