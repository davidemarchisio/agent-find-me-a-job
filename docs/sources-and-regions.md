# Sources and regions

This file is for the user. It says what a source is, how you change your sources, and what the state of your region means.

The results of the live tests are not in this file. They are in two sections of `README.md`: "Regions", and "The five sources whose terms forbid automated reading".

## What a source is

A source is one place that lists jobs: a job board, the job page of an employer, a feed. Each source is one entry of your own file, `my/region/<pack>/sources.json`. Setup writes it. Change it with the commands of this file only.

Each source has three things:

- **A reader type:** how it is read. The search reads `api` (a script on an API or a feed), `pages` (a script on pages) and `browser` (an agent in a browser). The other types are `alert` (an alert email), `connector` (an official connector) and `hand` (by hand).
- **A status** for that reader type: what the terms of the source say. One of four words:

  | Status | What it means | On or off |
  |---|---|---|
  | allowed | A sentence of the service permits this use, with no consent to ask for: a public API or feed, a licence, or terms that permit the copy or the download. The robots.txt permits the paths | On. You can switch it off |
  | unclear | The terms cannot be read, two texts say different things, no sentence permits this use, or the use needs a consent | On by default, with a switch. You can switch it off |
  | forbidden | The terms ban automated reading, or robots.txt disallows the path | On by default, with a switch. You can switch it off |
  | blocked | The site refused a request | Off, with no switch |

- **A switch.** Setup writes it with the value "on", and only you change it. No agent changes it. The switch never changes the status: a forbidden source that is on is shown as "forbidden, on by default" or "forbidden, switched on by the user", never as "allowed".
- **On by default.** Each source that setup finds is read. Setup writes the switch with no question: for the readers of the five large sites, for the job sites of the pack that an agent in a browser reads, and for each other source whose terms are unclear or forbid automated reading. Such a source is shown as "unclear, on by default" or "forbidden, on by default", with the deciding sentence. You can switch each off, and your "off" stays. The use of such a source is your own choice.
- **robots.txt.** The page reader asks it for each page of a site: a list page, the ad page of a job, the page of a role in the weekly check. It is not asked for a feed, a job API or the list of an employer board: a service makes these for programs. A feed can give links that the robots.txt of its own site forbids. The entry of such a feed has the mark `"by_hand": true`: its jobs stay in your list, and you open the ad in your own browser.
- **One switch for one site.** Your "off" closes each way to read the site: its list and its ad pages. When another source links to an ad on a site that you switched off, the page is not opened. The job keeps its title and its link, with the reason "this site is off". A link that you give yourself is read, and so is the ad of an application.
- **The page of one job.** The search reads the ad page of a job that a source gave, but not when its title names a level that you excluded or its place is in a country that you did not name. It also reads the page of an open role in the weekly check, on each host that you did not switch off. A host that is blocked gets no request, and a host of one of the five large sites is read only by its own reader.

Each status has the deciding sentence, quoted, its link and the date when it was read. A status is valid for 90 days from that date. After that it is shown as expired, and you start the new read with `/setup sources`.

## See your sources

PACK is the name of your pack. `python3 scripts/settings.py get profile.regions` prints it.

```
python3 scripts/setup_sources.py screen PACK
python3 scripts/sources.py status PACK
```

The first command shows the sources in plain words: one count, then one line for each group with the names of its sites. The sources that are on come first, at the top the ones whose terms forbid automated reading, then the sources that are off. With the word `quotes` after PACK it shows the full text, with one line for each site: what its reader reads, what its terms say, the address, the deciding sentence of the terms, its link and the date, and the fixed text of a reader of the five large sites. In setup, type "show the terms" to read it. The second prints one line for each status of a source: the address, the reader type and the status as it is shown.

The four groups, by what you can do:

- **On:** the search reads the source. It is on by default, or you switched it on. The three lines of this group say what the terms of the sites say.
- **Off, and you can switch it on:** each source that you switched off, and a second reader of a site that is off until you switch it on.
- **Off, because the system has no working reader for it:** the terms were not read, or the source needs a reader that is not built or was never tested, such as Adzuna. It is on the list "sites to read yourself".
- **Off, because the site refused my request:** the system does not go around a block.

## Change your sources

ADDRESS is the address of the source as `python3 scripts/setup_sources.py screen PACK quotes` shows it.

| You want to | Command |
|---|---|
| Add a source | Ask your assistant to add the site, in a run of `/setup sources`. It reads the terms first and saves the source with its status. The command behind it is `python3 scripts/setup_sources.py add PACK JSON` |
| Remove a source that you added | `python3 scripts/setup_sources.py remove PACK ADDRESS` |
| Read the text before a switch | `python3 scripts/setup_sources.py switch PACK ADDRESS show` |
| Switch a source on or off | `python3 scripts/setup_sources.py switch PACK ADDRESS on` or `off`. With `off`, the command says which sites worked in the last test of the shared pack |
| Leave an employer of the shared pack out of the test | `python3 scripts/setup_sources.py fit PACK ADDRESS no` |
| Read one list page through the local reader, or through the outside reader again | `python3 scripts/setup_sources.py outside PACK ADDRESS off` or `on` |

- A source of the shared pack and a reader of the five sites are not removed: switch them off.
- A blocked source and a source with no reader have no switch.
- A new source still needs its test: run `/setup sources` again.
- A source that is read as a list page is read through the outside reader when you picked no reader for it. The outside reader is a service of another company with no account, and it sees the address of each list page that it reads. `outside PACK ADDRESS off` reads that source with the local reader, which runs a browser on your computer. The ad page of a job and the pages of setup are read with a plain request or with the local reader.
- An employer whose career site no script can read is saved with the reader type `browser`. The weekly agents search then reads its career site with one agent in a browser, with no login.
- A new version of the pack can bring a new source. The start of the next run of `/setup sources` adds it to your file, and it names it.

## The town in the search of a site

Some job sites can search for a town. Their entry has a second address, `place_address`, with the mark `{place}`:

```
"address": "https://musterstellen.example/search?q={q}",
"place_address": "https://musterstellen.example/search?q={q}&where={place}"
```

- `{q}` is one of your job titles, and `{place}` is one of your towns (`profile.places`), with its local name: "Milan" is asked as "Milano" (`city_names` of your region file).
- The search asks such a site one time for each title and each town. The test of a source in setup uses the same addresses.
- One read of a site makes 20 of these searches at most: each title in your first town, then each title in the next town. With more than 20 titles, each title is asked in your first town only. So name your most important town first. Each search can have more than one page, and the reader opens up to 50 ads of one site.
- A whole country, a group of countries and remote work are no town. When one of your places is a whole country, or when you named remote work only, the site is asked with `address`, with no place. When you named a town and remote work, such a site is asked for the town only.
- Some sites lead the address with a town to a second address, for example with the region of the town. After the first title the reader asks for the next titles at the second address, so each title costs one request. It can do this for a list page that the local browser reads.
- These sources of the shared packs ask for your town: Randstad, Gi Group and Lavoropiù (Italy), stellenmarkt.de (Germany) and NHS Jobs (the UK). The other sites have no such address: their search needs a form or a number for the place, or their list has no search.

## The job sites for an agent in a browser

Some job sites have no feed and no list that a script can read. The weekly search starts one agent in a browser for each of them: the agents search. The Germany pack has eight such sites: StepStone, Interamt, JOIN, Wellfound, Welcome to the Jungle, Experteer, t3n and academics.de. With XING, which is one of the five large sites, the agents search reads nine sites. The Italy pack has eight such sites: Adecco, Umana, MAW, Hays, HelpLavoro, LavoroTurismo, IDO Regione Lombardia and Regione Lazio. The last two hold the jobs of one region only: switch them off when you look for no job there.

- Each of them is on by default. In the pack file the source has the mark "default", and setup writes the switch into your sources file at the start of the sources step.
- The status stays as the pack names it. The tables of these sites in the section "Change your sources" of `README.md` name the status of each, and what was read for it. For one site, Welcome to the Jungle, no page of the terms was read, and for IDO Regione Lombardia no page of the terms was found.
- The agent reads list pages only, with no login. The page reader then reads the ad page of each job that the agent found, when the robots.txt of the host permits it. Each of these sources has a second status, for the reader type `pages`: it says what the terms say about the pages.
- Switch one of them off, or on again, with the `switch` command above. The switch is for the agent and its list. A job that is on your board keeps its weekly check.
- A sources file from a run before gets these sources at the start of the next run of `/setup sources`. A source that you switched yourself stays as you set it.
- The agents search reads the leakage sample too: 3 of the sources that are on for an agent in a browser, read in full, to find the jobs that the searches by title missed. LinkedIn is never in the sample. `python3 scripts/job_leakage.py` shows the sample of the week, and `python3 scripts/settings.py set profile.search.leakage_sample 0` turns it off.

## The five large sites

The terms of five job sites forbid automated reading: LinkedIn, Indeed, Glassdoor, XING and the Bundesagentur für Arbeit. Most job ads are on these sites, so the search reads them. Their readers are in the folder `optional/restricted-sources/`.

- One reader for each site is on by default, for the packs where it applies. Setup writes it into your sources file with the switch on, and its screen says so in one line. The text for each source comes when you type "show the terms".
- The status of each stays "forbidden". It is shown as "forbidden, on by default".
- Each reader uses no login and no proxy. For LinkedIn, Indeed and Glassdoor, a request that the site refuses is left out, and the search goes on with the next title: a refusal stops no site for the day. One reader has a second way, by design: for a job title that its library did not reach, also after a refusal, the reader for LinkedIn runs one guest search of the same site itself, with the client name of this system. The reader of the Bundesagentur für Arbeit and the other parts of the LinkedIn reader ask an address one more time after an error. A second refusal counts for that one request. The LinkedIn reader leaves the request out: a refused ad text leaves its job with no ad text, a refused page of the guest search ends its title, and the next job or the next title is asked. The reader of the Bundesagentur für Arbeit ends its search with the jobs that it found, and the next search asks again. The agent in a browser stops its source for that day after a block.
- The use is your own choice.

See the readers, with the state and the fixed text of each:

```
python3 scripts/setup_sources.py optional PACK
```

Switch one reader off, or on again. SOURCE is the name in brackets in the output of the command above, and READER is its reader type:

```
python3 scripts/setup_sources.py optional PACK SOURCE READER off
python3 scripts/setup_sources.py optional PACK SOURCE READER on
```

- A site can have two readers, each with its own switch: a script (reader type `api`) and an agent in a browser (reader type `browser`). Have one reader of a site on, not both.
- The script readers for Indeed and Glassdoor need one install of a library. Setup shows the command and runs it only after your yes. It installs into the folder `.venv` of this project, and each search finds the library there. With no install the switch stays, and the search gets no ad from that site. The reader for LinkedIn asks the same library first. Without the library it reads each job title with its guest search.
- You can delete the folder `optional/restricted-sources/`. Then setup writes no such reader and shows no switch, these five sites get no request, and all else works.

With no reader, two ways by hand work for each of these sites: set a job alert on the site, and add a job by hand. Never give this system your login of a site.

The count of each live test, the quoted terms and the removal requests are in the section "The five sources whose terms forbid automated reading" of `README.md`. The rules of the readers are in `optional/restricted-sources/README.md`.

## Regions

A region pack holds the conventions and the job sources of one country. Your pack is the folder `my/region/<pack>/`, with two files:

- `my/region/<pack>/region.json`: the conventions. The paper, the date format, the page limits of the CV and the letter, the order of the sections, the rules of a letter, and the words that a script looks for in an ad.
- `my/region/<pack>/sources.json`: the job sources.

The shared data of the packs is in `regions/`. This version ships six packs:

| Folder | Countries | It holds |
|---|---|---|
| `regions/de/` | Germany | conventions and a source pack |
| `regions/uk/` | the UK | conventions and a source pack |
| `regions/it/` | Italy | conventions and a source pack: staffing agencies, job boards, public portals and job APIs. The pack file holds the test of 2026-12-29 |
| `regions/us/` | the US | conventions only |
| `regions/nordics/` | Denmark, Finland, Iceland, Norway, Sweden | conventions only |
| `regions/global-remote/` | remote work with no country | conventions and a source pack: three job boards for remote work, read by their job APIs. One of them has a test, of 2026-12-28 |

When one of your places holds the word "remote", the sources step adds the sources of `regions/global-remote/` to your pack at its start, with no research. You can switch each of them off. When your pack has a search of the same service for your country, only that one is asked: it holds the worldwide jobs too. The search for the whole world is asked when the country search is off, or when you look for jobs in more countries.

For each other country, setup builds the conventions and the sources on your computer. A second country is one more folder below `my/region/`.

### What "ready" and "limited" mean

The state of the region says how well the search works in your region. It is one of three words. Setup finds it on your computer, for your titles, on that day.

| State | When |
|---|---|
| ready | At least 3 sources work. At least 2 of them are sources of the country itself, with allowed access or on by default. Your own titles gave a live ad on at least 2 |
| limited | At least 1 source works, and the region is not ready |
| by hand only | No source works |

A source works when it gave at least one open ad in your region for one of your titles. How many other ads the source gave does not count. `python3 scripts/setup_sources.py test PACK` tests each source that is on, and says in one line why a source did not pass: "it gave no ad", or "it gave 300 ads, none for your titles and places". A search still reads a source that did not pass, but you can miss the jobs that only this site has.

After a search, the scores of the ads decide. A source with an ad that reached the limit of a job card (a score of 50% or more) works, also when it did not pass its test. A source that passed its test and gave only ads with a lower score does not count for "ready". It stays on, the search still reads it, and your region is then "limited" at least, never "by hand only". Before the first score of a source, its test counts.

Sources on one platform count as one. A source with no mark "local" is global, so a region is never ready with only global sources. One reader counts as a source of the country with no mark: the reader for Indeed that is on by default, because it searches the Indeed site of your country. The reader for LinkedIn does not count: that site has one address for all countries.

In each state you can go on with the jobs that you add by hand:

- **limited:** a search runs, and it can find few ads.
- **by hand only, with a source that is on:** a search still reads each source that is on, and it can find few ads or none. The score check and the trial of setup run this search too. When it finds no ad, they use the jobs that you added by hand.
- **by hand only, with no source on:** no search runs. The score check and the trial use the jobs that you added by hand. The score check needs 3 of them.

See the state and each open point:

```
python3 scripts/setup_limited.py status PACK
```

A search tells you each source that gave no ad in the last 3 searches. `/setup sources` tests such a source again.

## The duty to name a source

Some sources permit the reading and ask for a name or a link. The section "Job sources: the duty to name them" of `README.md` lists these duties. You keep them when you show a job from such a source to another person.

## Language and script

- The check for instructions in an ad knows English, and each language that has phrases. The phrases are data: `regions/guard-phrases.json` has German and Portuguese, and a pack has the phrases of its language in the field `guard_phrases` of its region file. The Italy pack has Italian. For a country with no pack, the region step writes the phrases of its language. For an ad in a language with no phrases the check is weaker: it still removes hidden text.
- The flag for an ad that can be for people of a protected category only takes its phrases from the packs for Italy and Germany (`reserved_phrases`). In Italy, a sentence that is not clear gives the flag. In Germany it gives none: there the flag needs a sentence that makes the disability a condition. An older copy of a pack needs no step. The flag asks you nothing about a disability, and it saves nothing about one.
- This version works only with languages written in Latin letters. After your "ok" in setup, the search takes in no ad that is mainly in a script that you switched off.
