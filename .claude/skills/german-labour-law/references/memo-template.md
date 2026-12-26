# The formats of the work and of the memo

Write the memo in one language. German legal terms of art (Kündigungsschutzklage, Sozialauswahl,
Abmahnung) stay in German inside an English memo, in italics on first use, because they have
no exact English equivalent and the reader is a German Rechtsanwalt. That is not mixing; whole
sentences in two languages is.

## A. The first reply (before any analysis)

```
FRISTEN (read first)
- <deadline>, <norm>, ends <date> (<n> days left). Source: output of scripts/law_deadline.py. | none found yet, because <missing date>.

1. Case type and framework
<one paragraph: what kind of case, which instruments apply and why>

2. Received
- D1 <name> — <one line>
- U1 stated by the user on <date> — <one line>

3. Typically needed for this case type
| Document / information | Why (norm) | Priority |
|---|---|---|
| ... | § ... | CRITICAL / MATERIAL / SUPPLEMENTARY |

4. Question
Do you want to send more material before the full analysis, or do I go on with what is there
and name each gap when it comes?
```

## B. Finding format (Phase 3)

```
FINDING <n>
Legal norm: § <X> Abs. <Y> Satz <Z> <Statute>
Legal test: <test, from the output of scripts/law_norm.py>
Evidence: "<verbatim quote>" (<D#, section or page>)
Reading: <interpretation in legal context>
Strength: strong | moderate | weak | disputed | absent
```

Missing element: `Element <X>: NO EVIDENCE PRESENT in materials provided.`
Inconsistency: `INCONSISTENCY <n>: D1 says "<...>", D3 says "<...>". Affects: <element>.`

## C. Gap table (Phase 4)

| # | Gap | Norm it feeds | Class | Resolved by own reasoning? | Question to user |
|---|---|---|---|---|---|
| G1 | ... | § ... | CRITICAL | no: <why> | <one question> |

## D. Integrity checks (Phase 5) — report each

```
CHECK A — Source traceability: <pass / n conclusions struck: list>
CHECK B — Contextual integrity of quotes: <pass / quotes revised: list>
CHECK C — Inference creep: <inferences marked "[inference — not proven, alternative readings exist]": list>
CHECK D — Adverse arguments: <for each position: strongest counter-argument, rebutted yes or no>
CHECK E — Procedural and formal requirements: <Schriftform, Zugang, Fristen, BR, SBV, Sonderkündigungsschutz, sector rules>
CHECK F — Citation verification: <n statutes read with scripts/law_norm.py; n cases verified; n unverified and how labelled>
```

## E. The memorandum (Phase 6)

```
RECHTLICHES GUTACHTEN / LEGAL ANALYSIS MEMORANDUM
Date: <YYYY-MM-DD>
Re: <case description as given>
Prepared by: an AI analysis tool (it does not replace a qualified lawyer)
Prepared for: review by a qualified Rechtsanwalt

0. KURZERGEBNIS (SUMMARY)
   — 3 to 5 lines: main conclusion per issue with confidence level, and the nearest deadline.

1. SACHVERHALT (FACTS ESTABLISHED)
   1. <fact> [D#, location | U#]
   Facts assumed for the analysis: "[assumed for the purposes of this analysis — not confirmed]"

2. RECHTLICHE GRUNDLAGEN (LEGAL FRAMEWORK)
   — each provision: § X Abs. Y Satz Z Statute — what it establishes. [scripts/law_norm.py, <date>]
   — conflicts between norms and how they resolve (lex specialis, Günstigkeitsprinzip, Rang).

3. ANALYSE (ANALYSIS BY LEGAL ISSUE)
   3.<n> <Issue>
     a. Legal test (verbatim from the statute)
     b. Evidence meeting or failing the test (quotes and sources; Finding numbers)
     c. BAG doctrine or case-law principle applied (with verification status)
     d. Counter-arguments considered (strongest version) and rebuttal
     e. Conclusion — VERIFIED | PROBABLE | ARGUABLE | INSUFFICIENT EVIDENCE

4. FORMELLE ERFORDERNISSE (PROCEDURAL / FORMAL CHECKLIST)
   | Requirement | Norm | Status (✓ met / ✗ not met / ? unknown) | Evidence |

5. EMPFEHLUNG (RECOMMENDATION)
   — recommended action, by when (date), and through which channel
   — risks and alternative outcomes, named
   — cost note where relevant (§ 12a ArbGG: own lawyer costs in first instance)
   — evidence or documents that would upgrade each confidence level

6. OFFENE PUNKTE (OPEN QUESTIONS)

7. QUELLEN- UND NACHWEISREGISTER (SOURCE REGISTER)
   [S1] § 4 Satz 1 KSchG — https://www.gesetze-im-internet.de/kschg/__4.html, abgerufen <date> — used for: Klagefrist
   [C1] BAG, Urteil v. ..., Az. ... — [verifiziert: URL] — used for: ...
   [D1] <document> — used for: ...

This memorandum is an analytical tool. It does not constitute legal advice and does not create a
lawyer-client relationship. It should be reviewed by a qualified Rechtsanwalt before any reliance
or submission.
```

German memo: use "Kurzergebnis", "Sachverhalt", ... as headings, and the German closing line:
"Dieses Gutachten ist ein Analysewerkzeug. Es stellt keine Rechtsberatung dar und begründet kein
Mandatsverhältnis. Es sollte vor jeder Verwendung oder Einreichung von einer Rechtsanwältin oder
einem Rechtsanwalt geprüft werden."

## F. Confidence levels

In a German memo use the German labels: GESICHERT, WAHRSCHEINLICH, VERTRETBAR,
UNZUREICHENDE BELEGLAGE (in that order of strength). English labels in a German memo count as
mixing languages.


- VERIFIED — directly supported by statute text fetched this session and by evidence.
- PROBABLE — well supported, but one counter-argument is not fully rebutted.
- ARGUABLE — legally coherent, but depends on judicial discretion or a disputed fact.
- INSUFFICIENT EVIDENCE — cannot be resolved on current materials.

A conclusion that rests on an unverified case citation cannot be VERIFIED.
