# The three cases of the skill

Each folder holds one case for a test of the skill `german-labour-law`. The people and the employers are invented: they are values of `examples/invented-values.json`. No case copies the case of a real person.

- `.claude/skills/german-labour-law/cases/<case>/prompt.md`: the request of the user, as the skill gets it.
- `.claude/skills/german-labour-law/cases/<case>/expected.json`: `expected_outcome` says in one sentence what a good answer is. `points` are the points that a grader checks, one by one. `dates` are the dates of the case: `command` holds the arguments of `scripts/law_deadline.py` that count the date, `end` is the date as counted by hand, and `written` is the date in the form of the answer.

`python3 scripts/test_law_deadline.py` runs the command of each date and compares it with `end`. So a case never asks for a date that the script does not give.

To test the skill with a case: give the text of the request to an agent that has the skill and no other context, with the date of the request as the date of today. Then compare the answer with each point.
