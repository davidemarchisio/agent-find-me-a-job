# Third-party code of the optional part

This file is the notice for the one outside library of this folder. It is not a line of `THIRD-PARTY.md` at the root of the repo, because the base install does not use the library.

## JobSpy

| | |
|---|---|
| What it is | A library that searches job sites. The script readers for Indeed and Glassdoor and the reader for LinkedIn call it (`script_reader.py`). No other reader calls it. |
| Package | `python-jobspy`, version 1.5.0 (`script-reader-requirements.txt`) |
| Project | https://github.com/speedyapply/JobSpy |
| Licence | MIT |
| In this repo | No file of it. It is installed, not copied: `install_script_reader.py` installs it, and only when one of these three readers is on, after your yes. |

JobSpy installs libraries of its own, each under its own licence. The package index shows them on the page of the package.

The licence text of JobSpy, from the file `LICENSE` of version 1.5.0:

```
MIT License

Copyright (c) 2023 Cullen Watson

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
