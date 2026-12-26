# The patterns of the emails

Three kinds of email exist. Each has a limit of words. The limits are in the rule `outreach_emails` of the region file `my/region/<pack>/region.json`, and `python3 scripts/outreach.py check` compares an email with them. This file names no limit.

The words in square brackets stand for a text. The greeting and the closing come from the rule `greeting_closing` of the region file.

## The subject line

`[role or kind of role], [the strongest fact in a few words], [place]`

The subject says who writes and why, with no word of praise and no word such as "request" or "question".

## first: the first email to a person

For a recruiter or a person at an employer who does not know the user.

```
Subject: [subject]

[greeting]

[Why this person: 1 sentence. A fact about the work of the person or of the firm, with its source in your notes.]

[Who the user is: 2 or 3 sentences with 2 results of the career. Each result answers what this person looks for.]

[The request: 1 sentence. A short call, with a time frame.]

[closing]
[name]
[phone number or email address of the profile]
```

- Name exactly 2 results. A third one makes the email a CV.
- Each number is a fact of the career.
- One request, and it is small: a short call.

## introduction: an email after an introduction by a common contact

For a person to whom a common contact pointed the user. The user gives the name of the common contact and says that this person agreed to be named.

```
Subject: [subject, with the name of the common contact]

[greeting]

[The link: 1 sentence. Who named this person to the user, and why.]

[Who the user is: 1 or 2 results of the career that matter to this reader.]

[The request: 1 sentence, open: the user is glad to talk when it fits.]

[closing]
[name]
```

- Never name a common contact that the user did not give.
- The request is softer than in the first email: the common contact made the opening.

## no_answer: a second email after no answer

For a person who did not answer the first email. The time to wait is in the rule `follow_up` of the region file.

```
Subject: [the subject of the first email]

[greeting]

[The link to the first email: 1 sentence, with its date.]

[One new point: a new fact of the career, or a new fact about the firm that has a source.]

[The request: the same small request, in 1 sentence.]

[closing]
[name]
```

- Bring one new point. An email that only asks again gets no answer.
- Do not write that the person did not answer, and do not excuse the second email.
- After this email, write no more to this person, unless the person answers.

## A text that fits no one, and a text that fits one reader

A text of the first kind can go to any person from any person. It holds no fact:

> I am a leader with a strong record of results and I look for a new challenge. I would be glad to talk about how my experience fits your clients.

A text of the second kind names what was done, where, and with which result, and it asks for one thing:

> [Since year] I lead [unit] at [employer] with [number] people. There I [result with its number]. Do you have [time] for a call in the next two weeks?

Read the email aloud before you save it. When a sentence sounds like a form letter, write it new with a fact.
