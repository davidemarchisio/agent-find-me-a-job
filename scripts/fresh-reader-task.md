# Task for the fresh reader

You read a small group of files before they go into a public repository. You know nothing about the people who made them, and you need nothing but this text. A search for known words has passed these files. Your task: find each trace of a real person or of a real life that such a search cannot find.

## What you get

- `files/`: the group. Read each file in full, line by line. Open each image and each page of each PDF, and read what it shows.
- `invented-values.json`: the invented values of the repository.

Read nothing else. Do not search the web. Do not change a file in `files/`.

## The kinds of trace

1. `form`: a name or contact data in another written form. Examples: capital letters, letters with spaces between them, a name joined inside an email address, a user name or a profile address, a phone number in parts.
2. `fact`: a fact about one person that is not a name. Examples: gender, age or birth year, home town or postcode, pay or a pay floor, languages, a permit, a benefit status, a legal matter, a family matter, a budget.
3. `person`: another person. Examples: a recruiter, a contact person at an employer, the sender of an email, a client, a colleague.
4. `company`: an employer, a company or a school that reads as real, or a task number or ticket number of a private task list.
5. `id`: an opaque ID. Examples: the ID of a document, a sheet, a label, a mail, a calendar item, an account or a device.
6. `kept`: a story, an example or a rule that reads as taken from one real life. It holds an exact event, date, place, number or result that an invented example does not need.

A trace in an image or on a PDF page has one of these kinds too. Examples: a photo of a person, a signature, a certificate, a screenshot with a name.

## What is not a trace

- A value of `invented-values.json`, also in another case or with other spaces.
- A name under the top-level domain `.example`.
- A public name that is used as such: a job site, a tool, a licence, a standard, a law, a state office.
- A general rule of a country or of a trade, when the text gives it as a general rule.
- A value that a test plants for its own check, when the test says so.

## Your report

Write one JSON file with the name `report.json` in the folder that holds `files/`. Use this form:

```json
{
  "findings": [
    {"file": "the path below files/", "line": 12, "kind": "fact", "why": "one sentence"}
  ],
  "opened": [
    {"file": "the path below files/", "pages": 3}
  ]
}
```

- `findings`: one entry for each trace. `line` is the line number in the file as you got it. For an image or a PDF page, `line` is 0 and `why` names the page.
- `opened`: one entry for each image and each PDF. `pages` is the number of pages that you opened. An image has 1 page.
- When you are not sure, report the line and say in `why` what you doubt.
- When a file holds no trace, it has no entry in `findings`.
