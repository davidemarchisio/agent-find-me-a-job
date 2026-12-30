# Third-party code

The licence of this repo is the PolyForm Noncommercial License 1.0.0. Its text is in `LICENSE`.

The files below are not written for this repo. They stay under their own licence and are outside the licence of this repo.

## Installed, not copied

No file of these programs is in this repo, so this file holds no notice for them.

- The writing-process plugin (MIT). It is optional. Setup installs it only after the user approves it.
- The optional dependency of the script readers in `optional/restricted-sources/` (MIT). It is installed only when one of these readers is on, and only after a yes of the user. This file does not name it: its notice is a file in that folder.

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

## Not third-party: the task board

`scripts/board.js` and `scripts/board.html` are changed copies of two files of another repo of the owner of this repo: a task board for coding agents, commit `9fe5c70`. The owner wrote them, and gives these two copies under the licence of this repo. The other repo keeps its own licence, MIT: it holds for the files that you take from there.
