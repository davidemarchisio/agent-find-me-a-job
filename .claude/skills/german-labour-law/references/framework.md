# The map of German labour law

Read this file in phase 1 and in phase 2. It is a map and not a source. It holds the law of Germany only. Before you use a test or a number of this file in a memo, read the current text with `python3 scripts/law_norm.py`. The law changes (the NachwG in 2022 and in 2025, the MiLoG each year, the SGB III), and this file can be old.

Contents
1. Hierarchy and conflict rules
2. Statute map (what each instrument decides)
3. Issue checklists
   3.1 Ordentliche Kündigung (KSchG)
   3.2 Außerordentliche Kündigung (§ 626 BGB)
   3.3 Formal validity of any Kündigung
   3.4 Sonderkündigungsschutz
   3.5 Massenentlassung
   3.6 Aufhebungsvertrag / Abwicklungsvertrag
   3.7 Befristung
   3.8 AGG: discrimination in hiring or employment
   3.9 Pay, holiday, sick pay
   3.10 Arbeitszeugnis, Wettbewerbsverbot, NachwG
   3.11 Unemployment-insurance consequences (SGB III)
4. Standing BAG / EuGH principles
5. Procedure before the Arbeitsgericht

---

## 1. Hierarchy and conflict rules

Rangprinzip, highest first: EU primary law and directives (via richtlinienkonforme Auslegung)
→ Grundgesetz → Bundesgesetz → Rechtsverordnung → Tarifvertrag → Betriebsvereinbarung →
Arbeitsvertrag → Weisung (§ 106 GewO).

Name each conflict rule that applies, in phase 2:
- **Günstigkeitsprinzip** (§ 4 Abs. 3 TVG): a lower-ranking rule wins if it is more favourable
  to the employee, unless the higher rule is mandatory in both directions.
- **Lex specialis**: e.g. § 626 BGB displaces § 314 BGB for employment contracts.
- **Tarifvorrang / Tarifsperre** (§ 77 Abs. 3 BetrVG, § 87 Abs. 1 Einleitungssatz BetrVG).
- **Ordnungsprinzip / Zeitkollisionsregel** between Betriebsvereinbarungen of the same rank.
- **Unabdingbarkeit**: much of employee protection is one-sided mandatory law (e.g. § 13 BUrlG,
  § 12 EFZG, § 3 MiLoG, § 31 AGG, § 22 TzBfG).

## 2. Statute map

| Instrument | Core norms | Decides |
|---|---|---|
| BGB | § 611a | Definition of Arbeitsvertrag (Weisungsgebundenheit, persönliche Abhängigkeit) |
| | § 612a | Maßregelungsverbot |
| | § 613a | Betriebsübergang; Kündigung wegen Übergang unwirksam (Abs. 4) |
| | § 615 | Annahmeverzugslohn |
| | § 622 | Kündigungsfristen; Probezeit 2 Wochen (Abs. 3) |
| | § 623 | Schriftform für Kündigung und Auflösungsvertrag; elektronische Form ausgeschlossen |
| | § 626 | Außerordentliche Kündigung; Erklärungsfrist 2 Wochen (Abs. 2) |
| | § 130 | Zugang von Willenserklärungen |
| | § 174 | Zurückweisung einer Kündigung ohne Vollmachtsurkunde (unverzüglich) |
| | § 242 | Treu und Glauben (Kündigungen outside KSchG: Willkür, Sittenwidrigkeit with § 138) |
| | §§ 305 ff. | AGB-Kontrolle of standard-form contracts (Ausschlussfristen, Rückzahlungsklauseln) |
| | §§ 187–193 | Fristberechnung |
| | §§ 195, 199 | Verjährung: 3 years from end of the year the claim arose and became known |
| KSchG | § 1 | Soziale Rechtfertigung; Wartezeit 6 months (Abs. 1); Sozialauswahl (Abs. 3) |
| | § 1a | Abfindungsanspruch bei betriebsbedingter Kündigung with Hinweis (0,5 Monatsverdienste je Jahr) |
| | § 2 | Änderungskündigung |
| | §§ 4–7 | Klagefrist 3 Wochen, nachträgliche Zulassung, Präklusion, Wirksamkeitsfiktion |
| | §§ 9, 10 | Auflösungsantrag und Abfindung (court) |
| | § 13 | Application to außerordentliche and sittenwidrige Kündigungen |
| | § 15 | Kündigungsschutz Betriebsrat and Wahlbewerber |
| | §§ 17–22 | Massenentlassungsanzeige |
| | § 23 | Betriebsgröße (Kleinbetriebsklausel), counting part-timers 0,5 / 0,75 |
| BetrVG | § 1 | Betriebsrat possible from 5 permanent eligible employees |
| | § 87 | Mitbestimmung in sozialen Angelegenheiten |
| | § 99 | Einstellung, Versetzung, Eingruppierung (Unternehmen > 20) |
| | § 102 | Anhörung before every Kündigung; without it the Kündigung is unwirksam (Abs. 1 Satz 3) |
| | § 103 | Zustimmung for außerordentliche Kündigung of BR members |
| | §§ 111–113 | Betriebsänderung, Interessenausgleich, Sozialplan, Nachteilsausgleich |
| AGG | §§ 1, 3, 7 | Grounds, forms of Benachteiligung, Verbot |
| | § 6 Abs. 1 Satz 2 | Applicants count as Beschäftigte |
| | §§ 8–10 | Justification (occupational requirement, age) |
| | § 11 | Neutral job advertisements |
| | § 15 | Schadensersatz (Abs. 1), Entschädigung (Abs. 2; cap 3 Monatsgehälter if not hired anyway), 2-month written claim (Abs. 4) |
| | § 22 | Beweislastumkehr once Indizien are shown |
| TzBfG | § 14 | Befristung with Sachgrund (Abs. 1), sachgrundlos max. 2 years / 3 extensions (Abs. 2), Schriftform (Abs. 4) |
| | §§ 16, 17 | Consequence (unbefristet) and 3-week Klagefrist |
| NachwG | § 2 | Written record of essential terms; Textform possible since 2025 with conditions |
| BUrlG | §§ 3, 7 | Mindesturlaub 24 Werktage; Übertragung, Abgeltung (§ 7 Abs. 4) |
| EFZG | §§ 3, 5 | Entgeltfortzahlung 6 weeks after 4-week Wartezeit; AU-Nachweis |
| MiLoG | §§ 1, 3 | Mindestlohn (amount set by MiLoV, check current); not excludable |
| ArbZG | §§ 3, 4, 5 | Max. working time, breaks, rest periods |
| MuSchG | § 17 | Kündigungsverbot pregnancy until 4 months after birth; authority may consent |
| BEEG | § 18 | Kündigungsschutz Elternzeit |
| SGB IX | § 167 | Prävention, BEM (Abs. 2) |
| | § 168, § 173 | Zustimmung Integrationsamt; not during first 6 months |
| | § 169 | Kündigungsfrist min. 4 weeks |
| | § 178 Abs. 2 Satz 3 | Kündigung without Beteiligung der Schwerbehindertenvertretung unwirksam |
| | § 165 | Public employers must invite disabled applicants |
| AÜG | §§ 1, 9, 10 | Überlassung max. 18 months; fiction of employment with the hirer |
| HGB | §§ 74–75d | Nachvertragliches Wettbewerbsverbot (Karenzentschädigung ≥ 50 %) |
| | §§ 84–92c | Handelsvertreter (status, Ausgleichsanspruch § 89b) |
| GewO | §§ 106, 109 | Weisungsrecht; Arbeitszeugnis |
| TVG | §§ 3–5 | Tarifgebundenheit, Wirkung, Allgemeinverbindlichkeit |
| SGB III | §§ 38, 158, 159 | Arbeitsuchendmeldung; Ruhen bei Abfindung; Sperrzeit |
| ArbGG | §§ 2, 11, 12a, 46, 48, 54, 61a, 61b, 64, 66 | Jurisdiction, representation, costs, procedure, deadlines |
| GG | Art. 3, 9 Abs. 3, 12 | Equality, Koalitionsfreiheit, Berufsfreiheit (mittelbare Drittwirkung) |
| EU | RL 2000/78/EG, RL 2006/54/EG, RL 2003/88/EG, RL 98/59/EG, RL 2019/1152 | Equal treatment, working time, collective redundancies, transparent working conditions |

## 3. Issue checklists

Each checklist is the order of examination. Every item is a legal element that needs either
evidence (Phase 3) or a gap entry (Phase 4).

### 3.1 Ordentliche Kündigung (KSchG applies?)
1. KSchG applicable: Wartezeit > 6 months (§ 1 Abs. 1) and Betriebsgröße (§ 23 Abs. 1, count
   per head with 0,5 or 0,75 weighting; employees hired before 2004 have a different threshold).
   If not: only §§ 138, 242 BGB, AGG, § 612a BGB and formal rules.
2. Type of reason, § 1 Abs. 2 Satz 1:
   - **personenbedingt (Krankheit)**: (a) negative Gesundheitsprognose, (b) erhebliche
     Beeinträchtigung betrieblicher Interessen, (c) Interessenabwägung. BEM done (§ 167 Abs. 2 SGB IX)?
   - **verhaltensbedingt**: (a) Pflichtverletzung, (b) prior Abmahnung for comparable conduct
     unless dispensable, (c) negative Prognose, (d) no milder means, (e) Interessenabwägung.
   - **betriebsbedingt**: (a) unternehmerische Entscheidung, (b) Wegfall des Arbeitsplatzes,
     (c) no free comparable position in the Unternehmen (§ 1 Abs. 2 Satz 2), (d) Sozialauswahl
     (§ 1 Abs. 3), (e) Namensliste (§ 1 Abs. 5)?
3. Ultima ratio: Versetzung, Änderungskündigung, Abmahnung considered?
4. Notice period correct (§ 622 BGB, contract, Tarifvertrag)? Run `python3 scripts/law_deadline.py notice`.

### 3.2 Außerordentliche Kündigung (§ 626 BGB)
1. Wichtiger Grund "an sich" (abstract stage).
2. Interessenabwägung in the concrete case (second stage): duration of employment, prior
   conduct, damage, Wiederholungsgefahr, degree of fault.
3. Abmahnung dispensable? (Severe breach where the employee could not expect tolerance.)
4. Erklärungsfrist 2 weeks from Kenntnis of the Kündigungsberechtigter (§ 626 Abs. 2).
5. Verdachtskündigung: Anhörung of the employee before the Kündigung, strong suspicion based on
   objective facts.
6. Umdeutung into an ordentliche Kündigung (§ 140 BGB), BR heard on both?

### 3.3 Formal validity of any Kündigung (check E)
- Schriftform § 623 BGB: original wet-ink signature; no email, fax, scan, WhatsApp.
- Kündigungsberechtigter signed? Vollmachtsurkunde attached? Zurückweisung § 174 BGB done
  unverzüglich (rule of thumb about one week; check case law)?
- Zugang § 130 BGB: date and proof (Bote, Einwurf, Einschreiben type).
- Betriebsrat: exists? Anhörung § 102 BetrVG complete (reasons, social data, notice period)?
  Waiting period respected? Widerspruch → Weiterbeschäftigungsanspruch § 102 Abs. 5.
- Schwerbehindertenvertretung § 178 Abs. 2 Satz 3 SGB IX; Integrationsamt § 168 SGB IX.
- Sonderkündigungsschutz (3.4) and Massenentlassungsanzeige (3.5).
- Clarity: which kind of Kündigung, to which date.

### 3.4 Sonderkündigungsschutz
Pregnancy and maternity (§ 17 MuSchG), Elternzeit (§ 18 BEEG), Schwerbehinderung or
Gleichstellung (§§ 168 ff. SGB IX), Betriebsrat / Wahlbewerber / Wahlvorstand (§ 15 KSchG,
§ 103 BetrVG), Pflegezeit (§ 5 PflegeZG), Familienpflegezeit (§ 2 Abs. 3 FPfZG),
Datenschutzbeauftragter (§ 6 Abs. 4 BDSG for public bodies; § 38 Abs. 2 BDSG for private),
Wehrdienst (ArbPlSchG), Auszubildende after Probezeit (§ 22 BBiG), whistleblowers (§ 36 HinSchG,
Beweislastumkehr). Ask about each when facts are silent and the point could matter.

### 3.5 Massenentlassung (§§ 17 ff. KSchG)
Thresholds by Betrieb size within 30 days; Konsultationsverfahren with BR (§ 17 Abs. 2);
Anzeige to the Agentur für Arbeit before the Kündigungen are declared (EuGH Junk, C-188/03:
"Entlassung" = Kündigungserklärung). The sanction for a defective Anzeige has been in flux in
BAG and EuGH case law since 2023: research the current state before stating a consequence.

### 3.6 Aufhebungsvertrag / Abwicklungsvertrag
- Schriftform § 623 BGB (Aufhebungsvertrag; not the Abwicklungsvertrag after a Kündigung).
- No statutory Widerrufsrecht; challenge only via Anfechtung (§§ 119, 123 BGB) or the
  Gebot fairen Verhandelns (BAG case law, verify citation).
- SGB III: Sperrzeit up to 12 weeks (§ 159 Abs. 1 Satz 2 Nr. 1, Abs. 3) unless wichtiger Grund.
  The Fachliche Weisungen of the Bundesagentur für Arbeit on § 159 hold the test. In the text that
  this map follows, it is a wichtiger Grund if the employer had definitely announced a Kündigung on betriebliche or
  personenbedingte (not verhaltensbedingte) grounds, it would have taken effect no later than the
  agreed end, the notice period would have been kept, and the employee was not unkündbar; AND
  either (1) an Abfindung of up to 0,5 Monatsgehälter per year is paid (then the legality of the
  threatened Kündigung does not matter), or (2) the employee avoided objective disadvantages (then
  it does). Read the current Weisung before you cite it: it changes, and this map gives no number of it. Ruhen bei Abfindung if the
  notice period is shortened (§ 158 SGB III); Arbeitsuchendmeldung (§ 38 SGB III).
- Content: Beendigungsdatum, Freistellung (widerruflich oder unwiderruflich), Urlaub, Abfindung
  (tax: § 34 EStG Fünftelregelung, now applied via the tax return), Zeugnis wording,
  Erledigungsklausel scope, Wettbewerbsverbot, Rückgabe of property.

### 3.7 Befristung (TzBfG)
Sachgrund (§ 14 Abs. 1) or sachgrundlos (§ 14 Abs. 2: max. 2 years, 3 extensions, no
Vorbeschäftigung with the same employer, read in line with BVerfG 2018); Schriftform before work
starts (§ 14 Abs. 4); Klagefrist 3 weeks after agreed end (§ 17). Ketten-Befristung: abuse control.

### 3.8 AGG
1. Protected ground (§ 1): race or ethnic origin, sex, religion or belief, disability, age, sexual identity.
2. Unfavourable treatment (§ 3): direct, indirect, harassment, sexual harassment, instruction.
3. Causation: Indizien under § 22 (e.g. non-neutral job advert § 11 such as "junges Team",
   "Digital Native", "Muttersprache Deutsch"; public employer did not invite a disabled
   applicant § 165 SGB IX; statements in rejection). Then employer must prove no discrimination.
4. Justification (§§ 8, 9, 10).
5. Applicant objectively suitable? (Relevant to comparability in BAG practice; verify the
   current line.) Rechtsmissbrauch (AGG-Hopping, EuGH Kratzer C-423/15)?
6. Fristen: written claim within 2 months (§ 15 Abs. 4 AGG), then Klage within 3 months
   (§ 61b Abs. 1 ArbGG). Run `python3 scripts/law_deadline.py deadline` with `--type agg15` and with `--type arbgg61b`.
7. Remedy: Entschädigung (§ 15 Abs. 2; cap 3 Monatsgehälter if the applicant would not have been
   hired anyway), Schadensersatz (§ 15 Abs. 1, fault presumed), no right to be hired (§ 15 Abs. 6).
8. A discriminatory Kündigung: § 2 Abs. 4 AGG routes it through KSchG, read in line with the AGG;
   Entschädigung can still arise. Verify current BAG line.

### 3.9 Pay, holiday, sick pay
- Lohn: contract, Tarifvertrag, MiLoG; Annahmeverzug § 615 BGB after an invalid Kündigung
  (offset of other earnings and of what the employee failed to earn, § 11 KSchG).
- Ausschlussfristen: contract or Tarifvertrag; AGB-Kontrolle; must not exclude Mindestlohn.
- Urlaub: Mindesturlaub, Verfall only after the employer's Hinweis (EuGH and BAG), Abgeltung at end
  of employment (§ 7 Abs. 4 BUrlG).
- Entgeltfortzahlung: § 3 EFZG, Beweiswert of an AU-Bescheinigung and its rebuttal.
- Equal pay: EntgTranspG, Art. 157 AEUV, BAG case law on negotiation skill not justifying a gap.

### 3.10 Arbeitszeugnis, Wettbewerbsverbot, NachwG
- Zeugnis § 109 GewO: einfach oder qualifiziert, wahr und wohlwollend, Zeugnissprache; burden of proof
  for a grade above or below "befriedigend" (BAG; verify current line).
- Wettbewerbsverbot §§ 74 ff. HGB: written, Karenzentschädigung ≥ 50 % of last contractual pay,
  max. 2 years, berechtigtes geschäftliches Interesse; otherwise void or unverbindlich.
- NachwG: essential terms in writing; failure is an Ordnungswidrigkeit (§ 4 NachwG) and can ease
  the employee's burden of proof, but does not make the contract void.

### 3.11 SGB III consequences
Always check when the case ends an employment: § 38 SGB III Meldung (3 months before the end, or
within 3 days of knowledge), Sperrzeit § 159, Ruhen § 158, and the effect of a Vergleich on
both. A question about the Jobcenter or about the Bürgergeld is outside this skill: say so.

## 4. Standing BAG / EuGH principles

Apply these where relevant. Name the principle in the memo. Cite an Aktenzeichen only after you
verified it in this session (see `.claude/skills/german-labour-law/references/sources.md`).
- Ultima-ratio-Grundsatz: Kündigung only when no milder means is available.
- Verhältnismäßigkeit in disciplinary matters; Abmahnung before verhaltensbedingte Kündigung
  (exception: severe breach).
- Prognoseprinzip: every Kündigung looks forward, not back.
- Two-stage test in § 626 BGB (wichtiger Grund an sich, then Interessenabwägung).
- Krankheitsbedingte Kündigung three-stage test; BEM failure raises the employer's burden.
- Weiterbeschäftigungsanspruch: § 102 Abs. 5 BetrVG and the general one after a first-instance win.
- AGG § 22: Indizien shift the burden to the employer.
- Massenentlassung: Entlassung = Kündigungserklärung (EuGH C-188/03, Junk).
- Urlaub: Verfall requires employer's Mitwirkung and Hinweis (EuGH C-684/16 and follow-up BAG).
- Arbeitszeiterfassung: duty derived from § 3 Abs. 2 Nr. 1 ArbSchG (BAG 2022, after EuGH C-55/18).
- NachwG reform 2022 (RL 2019/1152) and Textform option from 1.1.2025.

## 5. Procedure before the Arbeitsgericht

- Jurisdiction: Arbeitsgericht, § 2 ArbGG. Local venue also at the usual place of work
  (§ 48 Abs. 1a ArbGG).
- First instance: no Anwaltszwang (§ 11 ArbGG); Rechtsantragsstelle can record a Klage; each side
  bears its own lawyer costs (§ 12a Abs. 1 ArbGG); PKH possible (§ 11a ArbGG).
- Güteverhandlung first (§ 54 ArbGG); Kündigungsschutz cases are expedited (§ 61a ArbGG).
- Berufung to the LAG: Beschwerdewert > 600 EUR, admitted, or Bestandsstreit (§ 64 ArbGG);
  1 month to file, 2 months to give reasons (§ 66 Abs. 1 ArbGG). LAG and BAG require a lawyer
  or union representative.
- Typical settlement benchmark ("Regelabfindung"): 0,5 Monatsgehälter per year of service,
  derived from § 1a KSchG. A negotiation figure, not a legal entitlement: say so.
