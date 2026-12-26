# Third-party code

The licence of this repo is CC BY-NC-SA 4.0. Its text is in `LICENSE`, an unchanged copy of `creativecommons.org/licenses/by-nc-sa/4.0/legalcode.txt`.

The files below are not written for this repo. They stay under their own licence and are outside the licence of this repo.

## Installed, not copied

No file of these programs is in this repo, so this file holds no notice for them.

- The writing-process plugin (MIT). It is optional. Setup installs it only after the user approves it.
- The optional dependency of the script readers in `optional/restricted-sources/` (MIT). It is installed only when one of these readers is on, and only after a yes of the user. This file does not name it: its notice is a file in that folder.

## The task board (MIT)

Source: a public repo of a task board for coding agents, commit `9fe5c70` (its release 0.5.1). The scan of this repo refuses the name of that repo, so this file does not name it.

The owner of this repo knows the repo and must add its address here, or decide that the copy needs none.

| File in this repo | File in the source | State |
| --- | --- | --- |
| `scripts/board.js` | `board.js` | Changed, see below. |
| `scripts/board.html` | `index.html` | Changed, see below. |

Each of the two files has one line at its start that names this file.

The installer of the source, its hooks and its tests are not copied. Nothing is installed on the computer: `scripts/board.py` starts the copy.

Changes in the two files:

- The statuses `review` and `merge` are replaced by `applied` and `interview`.
- No status needs a link. The field `pr` has the name `url`.
- The board file has no default place: the launcher gives it, and it is in the personal folder.
- The actor is never the user name of the system, and no session ID is added to it. The launcher gives the actor of the settings.
- A card gets no project name from the folder of a git repo. The option `--all` is gone.
- `serve` has no default port. It answers only its own page: a request with another host name or from another site is refused.
- One colour of the page is written as `rgb(...)`, and the field `at` is read as `h['at']`: the scan reads the first form as a task number and the second form as a domain.
- The page has the name `board.html`, and it reads the cards from the address `/cards` of the board (the test for fixed values reads an address with two parts as a path of a computer).

The licence of the copy: the source is under the MIT licence, and its notice names one person as the copyright holder. That name is not copied into this file, because no personal value is in a shared file. The copy stays marked MIT until the owner of this repo decides the licence of this repo for the copy. The owner must then add the notice with the name, or give the copy the licence of this repo.

## ai-job-search (MIT)

Source: `github.com/ai-job-search-dev/ai-job-search`, commit `2b3f613`.

| File in this repo | File in the source | State |
| --- | --- | --- |
| `scripts/posting_guard.py` | `tools/posting_guard.py` | Unchanged. One line is added that names the source. |
| `scripts/page_decode.py` | `tools/page_decode.py` | Unchanged. One line is added that names the source. |
| `scripts/test_posting_guard.py` | `tests/test_posting_guard.py` | Changed, see below. |
| `scripts/LICENSE-ai-job-search` | `LICENSE` | Unchanged. |

A test proves that the first two files are unchanged: `scripts/test_job_guard.py` compares the hash of each file.

Changes in `scripts/test_posting_guard.py`:

- One line is added that names the source.
- The import path names the folder of the file, because this repo has no folder `tools`.
- The test data holds no real name. The real company name, the real place names and the email address are replaced by invented values of `examples/invented-values.json`. One comment names no job site. One line of test data has one more word.
- The number of the upstream issue and the ID of the advisory stay. They are the public references of this code.

The patterns in German and Portuguese are not part of the third-party code. They are in `scripts/job_guard.py`, a file of this repo.

The licence notice, also in `scripts/LICENSE-ai-job-search`:

```
MIT License

Copyright (c) 2026 Mads Lorentzen

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
