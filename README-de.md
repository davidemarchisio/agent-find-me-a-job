[English](README.md) | **Deutsch** | [Italiano](README-it.md)

# agent-find-me-a-job

Ein System für die Jobsuche und für Bewerbungen, für eine Person und auf dem Computer dieser Person. Ein Agentenprogramm führt es aus. Es findet Stellenanzeigen, bewertet sie anhand deines Profils, schreibt aus deinen Fakten einen Lebenslauf und ein Anschreiben für eine bestimmte Anzeige, füllt das Formular des Arbeitgebers in einem eigenen Browser aus und schickt die Bewerbung ab. Du kannst das Abschicken ausschalten: Dann hält das System vor dem letzten Klick an. Beginne mit dem Abschnitt „Installation“.

Diese Datei ist die Einstiegsseite. Sie sagt dir vor deinem ersten Schritt, was funktioniert, was getestet wurde und was es kostet. Die vollständige Dokumentation liegt im Ordner `docs/`. Sie ist auf Englisch, ebenso wie die anderen Dateien, auf die diese Seite verweist. Wenn diese Übersetzung von der englischen Fassung abweicht, gilt die englische.

## Installation

Öffne Claude Code oder OpenCode in einem beliebigen Ordner. Kopiere diesen Text und füge ihn dort ein:

```
Installiere dieses GitHub-Repo für mich:
davidemarchisio/agent-find-me-a-job

1. Klone es in mein Home-Verzeichnis.
2. Lies darin INSTALL-FOR-AGENTS.md.
3. Folge dieser Datei bis zum Ende
   und richte das System mit mir ein.
```

- Der Agent fragt dich, wenn er dich braucht, zum Beispiel für deinen Lebenslauf oder eine Anmeldung.
- Das System liegt danach im Ordner `agent-find-me-a-job` in deinem Home-Verzeichnis. Starte deinen Agenten nach der Einrichtung dort.
- Du möchtest einen anderen Ort? Ändere Schritt 1, bevor du den Text abschickst.

## Dokumentation

Für Nutzer:

- [Installation und erste Einrichtung](docs/install.md): was du brauchst, und die neun Schritte der Einrichtung.
- [Die tägliche Nutzung](docs/daily-use.md): die Suche, die Jobkarten, eine Bewerbung von der Anzeige bis zum abgeschickten Formular, der Tracker, der Timer, die Mail-Labels, der Interviewleitfaden.
- [Quellen und Regionen](docs/sources-and-regions.md): eine Quelle hinzufügen, entfernen und umschalten, die fünf großen Seiten und die drei Zustände einer Region.
- [Limits, Kosten und deine Daten](docs/limits-cost-privacy.md): die Limits, was das System kostet, der Ordner `my/`, und was deinen Computer verlässt.
- [Wenn ein Schritt fehlschlägt](docs/when-a-step-fails.md): jede feste Meldung, die die Arbeit anhält, mit dem einen Schritt, den du tun musst.

Für Nutzer und Entwickler:

- [Referenz](docs/reference.md): jeder Befehl, jeder Skill und jedes Werkzeug, mit Unterbefehlen und Exit-Codes.
- [Die Zustände](docs/states.md): was getestet ist, was gebaut und nicht getestet ist, und was fehlt.

Für Entwickler:

- [Für Entwickler](docs/developer.md): wie die Teile zusammenhängen, ein Regionspaket, ein neuer Reader, die Tests, die Hooks und die Datenschutzprüfung, das Release.
- [Der Übungslauf der Einrichtung](docs/practice-run.md): ein vollständiger Lauf der Einrichtung für eine erfundene Person, als Schritt jedes Releases, mit [dem zugehörigen Antwortskript](docs/practice-run-answers.md).

Für ein Agentenprogramm:

- [Installation und Einrichtung, für einen Agenten](INSTALL-FOR-AGENTS.md): eine Datei, die du einem LLM mit Shell gibst oder in seinen Chat einfügst, zusammen mit dem Link des Repos. Sie sagt, was zuerst zu prüfen ist, wie man das Repo holt, wie die Einrichtung mit und ohne Slash-Befehle läuft, woran man erkennt, dass sie vollständig ist, und wo der Agent dich fragen muss.

`GLOSSARY.md` enthält die Begriffe des Systems. `AGENTS.md` enthält die Regeln für jeden Agenten. `CHANGELOG.md` hat einen Eintrag für jede Version.

## Bevor du anfängst

- **Die Skripte brauchen ein Agentenprogramm für ihre Modellaufrufe.** Der Standard ist Claude Code: Die Einrichtung prüft gleich zu Beginn die Art der Anmeldung, und das System arbeitet mit einem Claude-Abo, nicht mit einem API-Schlüssel. Wer kein Claude-Programm hat, trägt ein anderes Programm in die Computerdatei ein (Abschnitt „Agentenprogramme“). Mit OpenCode wurde ein echter Aufruf getestet. Für jedes andere Programm ist dieser Weg gebaut, nicht getestet.
- **Dein Text geht an den Modellanbieter.** Bei jedem Modellaufruf geht der Text deines Lebenslaufs, deines Profils und jeder Anzeige an den Modellanbieter. Der Teil „What leaves your computer“ von `docs/limits-cost-privacy.md` nennt alles andere, was den Computer verlässt.
- **Die Sitzungsprotokolle von Claude Code enthalten den Text deines Lebenslaufs** und der Anzeigen. Sie liegen außerhalb von `my/`, im Home-Verzeichnis. Eine Sicherung oder Kopie des Home-Verzeichnisses enthält sie ebenfalls.
- **Eine Sicherung entsteht nur, wenn du einen Sicherungsordner nennst.** Die Einrichtung fragt danach. Dann speichert die erste Suche jedes Tages deinen Ordner `my/` dort als eine unverschlüsselte ZIP-Datei, und `python3 scripts/backup.py` erstellt sofort eine. Ein Ordner eines Cloud-Dienstes schickt deinen Lebenslauf und deine Bewerbungen an diesen Dienst. Mit „none“ gibt es keine zweite Kopie deiner Daten.
- **Teile den Link, niemals den Ordner.** Dein Ordner enthält `my/` mit deinen persönlichen Daten. Wer das System haben möchte, bekommt den Link des Repos.
- **Verschicke niemals den Ordner oder ein Laufprotokoll.** Um einen Fehler zu melden, schicke die Ausgabe von `/setup check` und deine eigene Beschreibung. Diese Ausgabe enthält nur Feldnamen und keinen deiner Werte. Die Einrichtung ändert nur deinen Ordner `my/`: Einen Fehler des Systems notiert sie in der Datei `my/setup-faults.md` und macht weiter. Lies diese Datei, bevor du sie verschickst.
- **Der Bewerbungsbefehl schickt eine Bewerbung ab, ohne dich zu fragen.** Er füllt das Formular des Arbeitgebers aus, setzt das Häkchen in einem Pflichtfeld zur Datenschutzerklärung und schickt das Formular nach seinen Prüfungen ab: die Gehaltsuntergrenze, niemals doppelt, jedes Pflichtfeld. Die E-Mail einer Bewerbung verschickt er über die Mail-Verbindung der Sitzung. Der Login-Helfer legt ein neues Konto auf einem Portal an, das eines verlangt. Jeder dieser vier Teile ist standardmäßig eingeschaltet. Du schaltest jeden einzeln mit einem Wert deines Profils aus: `profile.apply.submit`, `profile.apply.consent`, `profile.apply.accounts` und `profile.email.send`, zum Beispiel `python3 scripts/settings.py set profile.apply.submit off`. Die Einrichtung fragt jeden Wert einmal ab.

## Was in dieser Version funktioniert

Jede Zeile hat einen von vier Zuständen:

- **getestet**: Ein automatischer Test dieses Repos führt den Teil mit erfundenen Daten aus, und die Zeile nennt den Test. `python3 -B scripts/run_tests.py` führt alle Tests aus.
- **gebaut, nicht getestet**: Der Code ist da. Kein Lauf hat ihn mit einem echten Konto oder einem echten Dienst benutzt, oder kein Test hat ihn auf diesem System ausgeführt.
- **gebaut, nicht live getestet**: Die Tests laufen mit erfundenen Daten in der Form der Antworten des echten Dienstes. Keine Anfrage ging an den echten Dienst.
- **nicht in dieser Version**: Erwarte es nicht.

Lies zuerst das: Die drei vollständigen Läufe dieser Version fehlen. In einem solchen Lauf handelt ein Agent ohne Vorwissen als erfundene Person, vom frischen Klon bis zu einer Bewerbung, die vor dem Abschicken angehalten wird. Ein vollständiger Lauf braucht den Claude-Login des Eigentümers des Builds und die Browser-Erweiterung, deshalb konnten die Agenten des Builds ihn nicht machen: Die Läufe fanden nie statt, sie sind nicht fehlgeschlagen. Die Agenten des Builds machten drei schwächere Läufe, ohne Claude-Login der Testperson und ohne Browser-Erweiterung: Jeder schwächere Lauf scheiterte an mindestens einem Punkt, und keiner füllte das Testformular aus. Die Fehler, die diese Läufe fanden, wurden danach behoben, und `CHANGELOG.md` nennt die Korrekturen. „Getestet“ meint also nur die automatischen Tests, und die erste Zeile hat den Zustand „gebaut, nicht getestet“.

| Teil | System | Zustand | Nachweis |
|---|---|---|---|
| Der ganze Weg, vom frischen Klon bis zu einer Bewerbung, die vor dem Abschicken angehalten wird | Windows mit WSL 2 | gebaut, nicht getestet | Die drei vollständigen Läufe fehlen: Sie brauchen den Login des Eigentümers des Builds und die Browser-Erweiterung. Jeder der drei schwächeren Läufe scheiterte an mindestens einem Punkt |
| Alle automatischen Tests | Windows mit WSL 2 | getestet | `scripts/run_tests.py`, `scripts/test_system.py` |
| Alle automatischen Tests, für jeden Teil, der keinen Desktop-Browser braucht | Linux in einem Container | getestet | `scripts/container_tests.py`, `scripts/test_container_tests.py` |
| Ein frischer Klon in einem leeren Home-Verzeichnis, ohne Ordner `my/`: die Einrichtungsbefehle, die keinen Agenten brauchen, für die Beispielperson, danach `/setup check` und alle automatischen Tests | Windows mit WSL 2 | getestet | `scripts/clean_computer.py`, `scripts/test_clean_computer.py` |
| Derselbe frische Klon, für jeden Teil, der keinen Desktop-Browser braucht | Linux in einem Container | getestet | `scripts/clean_computer.py` mit der Option für den Container, `scripts/test_clean_computer.py` |
| Alle Teile | macOS | gebaut, nicht getestet | Der Code hat die Zweige für macOS. `scripts/test_system.py` führt sie mit einem simulierten System aus |
| Alle Teile | Windows ohne WSL | nicht in dieser Version | Jeder Befehl des Computer-Schritts der Einrichtung hält dort mit einer festen Meldung an |
| Einrichtung: der Startschritt, der Computer-Schritt, der Stand nach einer Unterbrechung, `/setup check` | Windows mit WSL 2 | getestet | `scripts/test_setup_start.py`, `scripts/test_setup_computer.py`, `scripts/test_setup_state.py`, `scripts/test_setup_check.py` |
| Die Sicherung des Ordners `my/` in den Ordner, den du genannt hast | alle | getestet | `scripts/test_backup.py`, mit Ordnern von Linux. Ein Lauf von Hand auf einem Windows-Laufwerk am 2026-12-29 hat die Dateien erstellt, zurückgelesen und gelöscht. Kein Test hat einen Ordner eines Cloud-Dienstes benutzt |
| Einrichtung: das Interview für Nutzer ohne Lebenslaufdatei | alle | getestet | `scripts/test_setup_interview.py` |
| Einrichtung: die Konventionen einer Region, mit den Links der gelesenen Seiten | alle | getestet | `scripts/test_setup_region.py` |
| Einrichtung: der Status jeder Quelle, die Prüfung der robots.txt, die Regel „eine Quelle funktioniert“ | alle | getestet | `scripts/test_setup_sources.py`, `scripts/test_sources.py`, `scripts/test_robots.py`, `scripts/test_source_works.py` |
| Einrichtung in einer Region mit zu wenigen Quellen: die Suche von Hand | alle | getestet | `scripts/test_setup_limited.py` |
| Einrichtung: der Lebenslauf-Schritt, die Ziele, die Regeldatei des Nutzers, die Prüfung der Bewertung mit der Herkunft jedes Grundes, der Probelauf | alle | getestet | `scripts/test_setup_cv.py`, `scripts/test_setup_targets.py`, `scripts/test_setup_rules.py`, `scripts/test_setup_scores.py`, `scripts/test_setup_trial.py` |
| Einrichtung: das Mailkonto und der Job-Browser | alle | gebaut, nicht getestet | Der Teil für Job-Mails lief einmal mit einem echten Postfach, am 2026-12-28. Kein Lauf hatte die Browser-Erweiterung |
| Ein Lebenslauf in einer nicht lateinischen Schrift: die feste Meldung, die Suche ist aus | alle | getestet | `scripts/test_short_check.py` |
| Die Suche, der Lebenslauf und das Anschreiben für Text in einer nicht lateinischen Schrift | alle | nicht in dieser Version | Nur lateinische Buchstaben |
| Suche: die Feed-Reader, die API-Reader, die ATS-Reader, der Reader für Arbeitgeberseiten, der Seiten-Reader | alle | gebaut, nicht live getestet | `scripts/test_job_sources.py`, `scripts/test_fetch_ats.py`, `scripts/test_job_employer.py`, `scripts/test_job_fetch.py`. Kein Test dieses Repos stellt eine Live-Anfrage. Während des Builds hat die Einrichtung am 2026-12-26 Quellen aus drei Ländern live getestet, und die Übungsläufe haben am 2026-12-29 Quellen aus Österreich, Deutschland und Italien live getestet: Der Abschnitt „Regionen“ nennt die Zahlen |
| Suche: der Reader für Adzuna | alle | gebaut, nicht live getestet | `scripts/test_job_sources.py`. Der Reader ist aus, bis es einen Test mit einem echten Schlüssel gibt |
| Suche: die Agenten in einem Browser | alle | gebaut, nicht live getestet | `scripts/test_job_agent_sources.py`. Das Deutschland-Paket und das Italien-Paket haben je acht Jobseiten für einen Agenten, standardmäßig eingeschaltet: Der Abschnitt „Deine Quellen ändern“ nennt sie. Während des Builds hat kein Agent eine davon gelesen |
| Suche: die Lückenstichprobe, 3 Quellen pro Woche, die ein Agent vollständig liest | alle | gebaut, nicht live getestet | `scripts/test_job_leakage.py`, `scripts/test_job_agent_sources.py`. Sie ist standardmäßig eingeschaltet, und während des Builds hat kein Agent eine Stichprobe gelesen |
| Suche: der Reader für Job-Alert-E-Mails | alle | gebaut, nicht getestet | `scripts/test_job_alerts.py`, mit erfundenen Mails. Ein Lauf mit einem echten Postfach am 2026-12-28 hat 23 von 24 Jobs richtig gelesen. Der Fehler ist behoben, und kein zweiter Lauf hat die Korrektur geprüft |
| Suche: die Filter, die Bewertungen, derselbe Job in mehreren Quellen, die tägliche und die wöchentliche Suche, der Abgleich der Bewerbungen mit den Jobkarten | alle | getestet | Der Skill `.claude/skills/job-search/SKILL.md` sagt, wie ein Agent eine Suche ausführt. `scripts/test_job_flags.py`, `scripts/test_job_scorer.py`, `scripts/test_job_same.py`, `scripts/test_job_pass.py`, `scripts/test_job_run.py`, `scripts/test_job_sweep.py`, `scripts/test_job_applied.py` |
| Suche: die gespeicherten Stellen nach einer Änderung der Bewertungsregeln neu bewerten (`python3 scripts/job_rescore.py`, mit `--dry` nur die Zahlen) | alle | gebaut, nicht live getestet | `scripts/test_job_rescore.py`. Kein Lauf hat ein Modell aufgerufen |
| Die Prüfung auf Anweisungen in einer Anzeige | alle | getestet | `scripts/test_job_guard.py`, `scripts/test_posting_guard.py` |
| Die Limits für Tokens und für Bewerbungen | alle | getestet | `scripts/test_limits.py` |
| Lebenslauf und Anschreiben: das Kompilieren mit seinen Prüfungen, die Prüfungen einer Bewerbung | alle | getestet | `scripts/test_latex_build.py`, `scripts/test_verify_application.py`, `scripts/test_parity_check.py` |
| Lebenslauf und Anschreiben: die Kopfzeilen, die du ergänzen kannst (eine LinkedIn-Adresse, eine GitHub-Adresse, eine Website, weitere Zeilen), und die Zeile unter dem Namen, die jede Bewerbung für sich hat | alle | getestet | `scripts/test_latex_build.py`, `scripts/test_setup_cv.py`, `scripts/test_verify_application.py`. Während des Builds hat kein Agent eine solche Zeile für eine echte Anzeige geschrieben |
| Bewerbung per Formular: das lokale Testformular | Windows mit WSL 2 | getestet | `scripts/test_apply_form.py` |
| Ein Formular ohne Browser-Erweiterung, für ein anderes Agentenprogramm: der Port-Weg (`scripts/form_port.py`) | Windows mit WSL 2 | getestet | Am 2026-12-30 hat ein Lauf von Hand in den drei unterstützten Browsern von Windows, ohne Fenster, das lokale Testformular ausgefüllt, Dateien hochgeladen und jeden Wert zurückgelesen. `scripts/test_form_port.py` testet jeden Befehl mit einem Ersatz |
| Der Browser-Teil der Einrichtung und eine Bewerbung mit dem Wort `test`, durch ein anderes Agentenprogramm (OpenCode) | Windows mit WSL 2 | getestet | Am 2026-12-30 ein Lauf für eine erfundene Person, in einem Browser ohne Fenster: der Lebenslauf, das Anschreiben, ihre Prüfung und das ausgefüllte Testformular mit beiden Dateien. Nichts wurde abgeschickt. Die automatischen Tests der Teile starten keinen Agenten: `scripts/test_setup_browser.py`, `scripts/test_form_port.py` |
| Der Port-Weg in Firefox, Version 150 oder neuer, mit dem Login-Helfer | Windows mit WSL 2, Linux | getestet | Am 2026-12-30 hat ein Lauf von Hand ohne Fenster das lokale Testformular ausgefüllt, Dateien hochgeladen und jeden Wert zurückgelesen, im Firefox von Windows und in einem von Linux. Ein Lauf im Firefox von Windows hatte ein sichtbares Fenster. Der Login-Helfer hat einen Login aus einem simulierten Passwortmanager auf lokalen Seiten eingetippt. `scripts/test_form_port.py`, `scripts/test_fill_login.py` |
| Der Port-Weg in Firefox | macOS | gebaut, nicht getestet | Es war kein Mac vorhanden |
| Der Port-Weg in einem anderen Browser | Linux | gebaut, nicht getestet | `scripts/test_form_port.py` testet jeden Befehl mit einem Ersatz. Ein Lauf von Hand hat das lokale Testformular in einem Browser ohne Fenster ausgefüllt |
| Bewerbung über das Formular eines Arbeitgebers: Der Agent füllt das Formular aus und schickt es ab | alle | gebaut, nicht getestet | Nichts ging an einen echten Arbeitgeber. `scripts/test_apply_form.py` testet die Antworten, das lokale Testformular und den Text des Befehls |
| Bewerbung per E-Mail, die der Agent verschickt | alle | gebaut, nicht getestet | `scripts/test_apply_email.py`. Kein Lauf hatte ein echtes Mailkonto |
| Der Login-Helfer mit einem Passwortmanager | Windows mit WSL 2 | gebaut, nicht live getestet | `scripts/test_fill_login.py` benutzt lokale Login-Seiten und einen simulierten Passwortmanager |
| Der Tracker mit seiner CSV-Datei | alle | getestet | `scripts/test_tracker.py` |
| Google Sheet als zweiter Speicher des Trackers | alle | gebaut, nicht getestet | `scripts/test_tracker_sheet.py` benutzt ein simuliertes Sheet. Der Kopf von `scripts/tracker_sheet.py` sagt, wie man es einschaltet |
| Die geplante Aktualisierung des Trackers, die Mail-Labels, die Spam-Liste | alle | gebaut, nicht getestet | `scripts/test_tracker_timer.py`, `scripts/test_mail_labels.py`. Kein Lauf hatte ein echtes Mailkonto, und kein Timer lief |
| Das Board mit seinen Jobkarten | alle | getestet | `scripts/test_board.py`, `scripts/test_job_cards.py` |
| Mehrere Bewerbungen auf einmal mit tmux | alle | getestet | `scripts/test_batch.py` |
| Der Interviewleitfaden | alle | getestet | `scripts/test_interview_guide.py` |
| Die E-Mails an Recruiter und das Kontaktprotokoll | alle | getestet | `scripts/test_outreach.py` |
| Der Arbeitsrecht-Skill, für Deutschland | alle | getestet | `scripts/test_law_deadline.py`, `scripts/test_law_norm.py` |
| Ein Arbeitsrecht-Skill für ein anderes Land | alle | nicht in dieser Version | |
| `/update`, und die Zeile, die dich auf eine neue Version hinweist: eine Anfrage pro Tag an das Remote deines Klons, und eine neue in der nächsten Sitzung, wenn keine Antwort kam | alle | getestet | `scripts/test_update.py`, mit einem Remote auf demselben Computer |
| Die Prüfungen vor einem Commit: der Scan, die Dateiliste, die festen Werte | alle | getestet | `scripts/test_scan.py`, `scripts/test_hooks.py`, `scripts/test_fixed_values.py` |
| Die Dokumentation: Sie nennt jedes Werkzeug, jeden Befehl und jeden Skill, und jede genannte Datei ist vorhanden | alle | getestet | `scripts/test_docs.py` |
| Die Reader der fünf Quellen (der optionale Ordner) | alle | getestet | Die Tests des Ordners `optional/restricted-sources/`, mit erfundenen Daten: eine Testdatei für die Bedingungen und eine für jeden Reader. Eine Live-Suche für jeden Reader am 2026-12-26: Der Abschnitt „Die fünf Quellen, deren Bedingungen automatisches Lesen verbieten“ nennt die Zahlen |
| Cowork: der Tracker-Skill für Claude Desktop | alle | gebaut, nicht getestet | `scripts/test_setup_cowork.py` |
| OpenCode als Agentenprogramm, für jeden anderen Teil | alle | gebaut, nicht getestet | Nur der Browser-Teil der Einrichtung, eine Testbewerbung, die Modellaufrufe und eine kleine Suche liefen: Jeder dieser Teile hat eine eigene Zeile |
| Die Modellaufrufe der Skripte mit Claude Code | alle | getestet | `scripts/test_model_call.py` |
| Die Modellaufrufe der Skripte mit OpenCode, ohne Werkzeug | Windows mit WSL 2 | getestet | `scripts/test_model_call.py`, und ein echter Aufruf am 2026-12-30, dessen Tokens im Protokoll stehen |
| Die Suchagenten in Firefox, über eine Kopie, die keine Datei dieses Computers öffnet | Windows mit WSL 2 | getestet | Am 2026-12-30 Läufe von Hand ohne Fenster, mit einem Ersatz für das Modell: Die Sperre hielt bei jedem Start, und zwei gleichzeitige Agenten beendeten nur ihre eigenen Browser. Ein Lauf las eine Jobseite, deren Bedingungen es erlauben, und 2 Jobs kamen in der Suche an. `scripts/test_firefox_agent.py` |
| Die Suchagenten in Firefox | Linux, macOS | gebaut, nicht getestet | Unter Linux liefen der Start, die Sperre lokaler Dateien und das Beenden von Hand. Es war kein Mac vorhanden |
| Die Suchagenten mit OpenCode | Windows mit WSL 2 | getestet | `scripts/test_job_agent_sources.py`, `scripts/test_agent_shell.py`. Eine kleine Live-Suche am 2026-12-30, für eine erfundene Person: eine Seite, deren Bedingungen es erlauben, ein Jobtitel, 2 Jobs kamen in der Suche an, 0,3 Millionen Tokens. Keine andere Seite lief |
| Die Modellaufrufe der Skripte mit jedem anderen Programm | alle | gebaut, nicht getestet | `scripts/test_model_call.py`, mit einem Ersatzprogramm: ein Bewertungsaufruf, ein Aufruf für die Titelliste und ein Suchagent |

### Regionen

Keine Region dieser Version gilt als „bereit“ (im System: "ready") für alle Berufe oder für deine Jobtitel. Tests des Builds ergaben den Zustand „bereit“ für fünf Regionen, jeweils für die Jobtitel einer erfundenen Person an einem Tag, und nicht mehr als das. Im ersten Übungslauf vom 2026-12-29 war der Zustand für Österreich und für Deutschland „bereit“, und die erste Suche behielt dann keine Anzeige: „bereit“ ist kein Versprechen für einen Job. Nach diesem Lauf wurde der Test einer Quelle strenger: Er benutzt deine Orte und die Karrierestufen, die du ausgeschlossen hast. Im vierten Übungslauf dieses Tages war der Zustand für Italien „bereit“, und 2 von 45 Anzeigen passten. Der Zustand einer Region wird auf deinem Computer ermittelt, für deine Jobtitel, an diesem Tag: „bereit“ braucht 3 funktionierende Quellen, und 2 davon müssen Quellen des Landes selbst sein. Sonst ist der Zustand „eingeschränkt“ oder „nur von Hand“. Der Reader für Indeed zählt als Quelle des Landes, weil er die Indeed-Seite deines Landes durchsucht. Der Reader für LinkedIn zählt nicht: LinkedIn hat eine Adresse für alle Länder. In jedem Zustand kannst du mit den Jobs weiterarbeiten, die du von Hand hinzufügst.

- **Deutschland** hat ein Quellenpaket, `regions/de/sources.json`. Es ist nicht „bereit“ für alle Berufe. Im Test vom 2026-12-26, mit den Jobtiteln einer Lagerleitung, funktionierten 4 Quellen, und jede davon lieferte der Suche Jobkarten: die Reader für die Bundesagentur für Arbeit, Glassdoor, Indeed und LinkedIn. Keine Quelle der Paketdatei selbst lieferte 5 Anzeigen für diese Jobtitel. Die acht Jobseiten des Pakets, die ein Agent in einem Browser liest, waren nicht Teil dieses Tests. Eine tägliche Suche ergab 22 Jobkarten. Für diese Jobtitel an diesem Tag war der Zustand auf dem Testcomputer „bereit“; das ist kein Versprechen für deine Jobtitel. Die Paketdatei enthält den Zustand ihres letzten Tests. Im dritten Übungslauf vom 2026-12-29, mit denselben Jobtiteln, Leipzig als Ort und ausgeschalteten Readern der fünf großen Seiten, bestand keine von 16 getesteten Quellen: Ohne diese Reader hatte das Paket für diesen Nutzer keine funktionierende Quelle. Die Einrichtung testet jede Quelle auf deinem Computer neu.
- **Das Vereinigte Königreich** hat ein Quellenpaket, `regions/uk/sources.json`. Es ist nicht „bereit“ für alle Berufe: Es entstand mit den Jobtiteln einer Pflegefachkraft, und die zwei funktionierenden Quellen der Paketdatei sind für Gesundheitsberufe. Im Test vom 2026-12-26 funktionierten 4 Quellen: NHS Jobs, die Jobseiten des Pflegearbeitgebers Priory und die Reader für Indeed und LinkedIn. Eine tägliche Suche ergab 36 Jobkarten: 34 von Indeed, 1 von NHS Jobs und 1 von LinkedIn. Priory lieferte keine: In den 3 Tagen der Suche gab es dort keine Anzeige für diese Jobtitel. Für diese Jobtitel an diesem Tag war der Zustand auf dem Testcomputer „bereit“; das ist kein Versprechen für deine Jobtitel. Die Einrichtung testet jede Quelle auf deinem Computer neu.
- **Italien** hat ein Quellenpaket, `regions/it/sources.json`, mit 21 Quellen. Es ist nicht „bereit“ für alle Berufe oder für deine Jobtitel. Sein Test vom 2026-12-29 wurde für eine erfundene Person gemacht: der Jobtitel „Contabile“ (Buchhaltung) für die italienischen Seiten, der Jobtitel „Product Manager“ für die drei Job-APIs, und ganz Italien als Ort. 9 von 10 Quellen funktionierten: die Personaldienstleister Randstad, Gi Group, Manpower, Synergie, Orienta und Lavoropiù sowie die Job-APIs freehire.me, Himalayas und Jobicy. Eine fiel durch, weil ihre Anzeigen keinen Ort als Datenfeld angeben: inPA, das Portal des öffentlichen Dienstes. Die Suche liest sie trotzdem. Der Zustand der Paketdatei ist also nur für diesen Test „bereit“; mit einer einzelnen Stadt als Ort können weniger Quellen funktionieren. Nicht getestet: die acht Jobseiten, die ein Agent in einem Browser liest, TrovoLavoro (die Bedingungen verbieten automatisches Lesen) und Adzuna (braucht einen Schlüssel von dir). SIISL, die Plattform des Arbeitsministeriums, verlangt eine Anmeldung: Du liest sie von Hand. Zwei Übungsläufe vom 2026-12-29 machten eine erste Suche mit diesem Paket, für eine Lagerleitung in Mailand. Der erste las 64 Anzeigen und behielt 2, der zweite behielt 2 von 45. Kein behaltener Job kam von einer italienischen Seite des Pakets: Sie kamen von freehire.me und von einer Seite, die die Einrichtung gefunden hat. Eine Ursache war, dass die erste Suche nur Anzeigen der letzten 3 Tage nahm. Die erste Suche blickt jetzt 30 Tage zurück, und kein Übungslauf hat das geprüft. Von den 18 Regeln für eine Bewerbung haben 14 Links von mindestens zwei Hosts; die anderen 4 sind vorsichtige Standardwerte. Die Einrichtung testet jede Quelle auf deinem Computer neu.
- **Remote-Arbeit** hat ein Quellenpaket, `regions/global-remote/sources.json`, und es ist nicht „bereit“: drei Jobbörsen für Remote-Arbeit (Remote OK, Jobicy, Himalayas), jede mit dem zitierten Satz ihrer Bedingungen, gelesen am 2026-12-28. Eine hat einen Test: Remote OK am 2026-12-28, mit den Jobtiteln eines Nutzers, 1 Anzeige und dem Ergebnis „nicht bestanden“. In den Übungsläufen vom 2026-12-29 bestand keine der drei ihren Test oder lieferte einen Job. Wenn einer deiner Orte das Wort „remote“ enthält, fügt die Einrichtung diese Quellen ohne Recherche zu deinem Paket hinzu und testet jede auf deinem Computer.
- **USA, die nordischen Länder:** nur Konventionen, ohne Quellenpaket. Die Einrichtung sucht die Quellen. Für sie wurde kein Test gemacht.
- **Jedes andere Land:** Die Einrichtung erstellt die Konventionen und die Quellen auf deinem Computer. Live getestet nur für Brasilien und Österreich. Brasilien: Im Test vom 2026-12-26, mit den Jobtiteln einer Buchhaltungskraft, funktionierten 4 Quellen (eine Personalvermittlung, eine Jobbörse und die Reader für Indeed und LinkedIn). Eine tägliche Suche ergab 29 Jobkarten: 19 von Indeed, 8 von der Personalvermittlung und 2 von der Jobbörse. LinkedIn lieferte keine. Für diese Jobtitel an diesem Tag war der Zustand auf dem Testcomputer „bereit“; das ist kein Versprechen für deine Jobtitel. Österreich: Im ersten Übungslauf vom 2026-12-29, mit den Jobtiteln einer Lagerleitung und ausgeschalteten fünf großen Jobseiten, bestanden 4 von 7 Quellen den Test dieses Tages, und die erste Suche fand 4 Anzeigen und behielt keine. Im zweiten Lauf dieses Tages, mit dem strengeren Test, bestanden 2 von 10 Quellen, und die erste Suche nahm 24 Anzeigen auf und ergab 4 Jobkarten. Im dritten Lauf bestanden 2 von 8 Quellen, und die erste Suche las 10 Anzeigen und ergab 3 Jobkarten. Kein anderes Land wurde live getestet.

## Was es kostet

Diese Version nennt keine Kostenzahl. Eine Zahl in dieser Datei muss aus den drei Läufen dieser Version kommen, nicht aus der Nutzung durch eine einzelne Person, und die drei vollständigen Läufe fanden nicht statt. Die drei schwächeren Läufe ergaben keine Zahl für Nutzer: Ihre Agenten waren nicht nur das Produkt allein.

Was ohne Zahl bekannt ist:

- Jeder Schritt verbraucht Tokens deines Claude-Abos. Der Anbieter veröffentlicht keine Tokenzahl für ein Abo.
- Die Kosten wachsen mit der Zahl der Quellen und der Anzeigen, nicht mit dem Abo.
- Das Limit der Agentensuche hält die Arbeit vor einem teuren Schritt an: `python3 scripts/limits.py status` zeigt es und die Werte, die nur warnen. Sein Startwert steht in `docs/limits-cost-privacy.md`: 60 Millionen Tokens pro Woche für die Agenten in einem Browser; darin sind die Agenten und die Lückenstichprobe enthalten. Die Bewerbungen einer Woche haben kein Limit, außer du setzt eines.
- Die Einrichtung speichert nach jedem Teil. Durch ein Nutzungslimit des Abos geht nichts verloren.

## Jobquellen: die Pflicht, sie zu nennen

Manche Quellen erlauben das Lesen und verlangen dafür einen Namen oder einen Link. Das System erfüllt diese Pflichten in seiner Ausgabe, und du erfüllst sie, wenn du einer anderen Person einen Job aus einer solchen Quelle zeigst.

- **arbeitnow:** ein Link zurück auf https://www.arbeitnow.com/.
- **Adzuna:** „Adzuna“ als Name der Quelle.
- **Remotive:** „Remotive“ als Name der Quelle, mit dem Link https://remotive.com/. Kein Paket dieser Version enthält diese Quelle. Die Pflicht gilt, wenn die Einrichtung sie hinzufügt.
- **Himalayas:** ein Link auf Himalayas. Zwei Pakete enthalten diese Quelle: das Paket für Remote-Arbeit (`regions/global-remote/sources.json`) und das Paket für Italien (`regions/it/sources.json`).
- **freehire.me:** freehire.me ist nur für deine eigene Suche. Zeige die Anzeigen keiner anderen Person. Die Pakete für Deutschland und Italien enthalten diese Quelle: Ohne ein Abo des Dienstes ist die Schnittstelle für die private und nicht kommerzielle Nutzung.
- **inPA:** „inPA“ als Name der Quelle, mit einem Link auf die Ausschreibung. Die rechtlichen Hinweise des Ministeriums, das das Portal betreibt, nennen die Lizenz CC-BY 3.0, die die Angabe der Quelle verlangt. Das Italien-Paket enthält diese Quelle.
- **EURES:** Wenn du sie einschaltest, wird EURES / ELA als Quelle genannt.

## Deine Quellen ändern

Die Quellen deines Pakets stehen in deiner eigenen Datei, `my/region/<pack>/sources.json`. Ändere sie nur mit diesen drei Befehlen, vom Stammordner des Repos aus. PACK ist der Name deines Pakets, und ADDRESS ist die Adresse der Quelle, so wie `python3 scripts/setup_sources.py screen PACK quotes` sie zeigt.

- **Eine Quelle hinzufügen:** `python3 scripts/setup_sources.py add PACK JSON`, in einem Lauf von `/setup sources`. Der einfache Weg: Bitte deinen Assistenten, die Seite hinzuzufügen. Er liest zuerst die Bedingungen der Seite und speichert die Quelle mit ihrem Status.
- **Eine Quelle entfernen, die du hinzugefügt hast:** `python3 scripts/setup_sources.py remove PACK ADDRESS`. Eine Quelle des gemeinsamen Pakets und ein Reader der fünf Seiten werden nicht entfernt: Schalte sie aus.
- **Eine Quelle ein- oder ausschalten:** `python3 scripts/setup_sources.py switch PACK ADDRESS on` oder `off`. Für einen Reader der fünf Seiten: `python3 scripts/setup_sources.py optional PACK SOURCE READER on` oder `off`. Eine blockierte Quelle und eine Quelle ohne Reader haben keinen Schalter.

Jede Quelle, die die Einrichtung findet, ist standardmäßig eingeschaltet, ebenso jede Quelle des Pakets. Der Status einer Quelle bleibt so, wie ihre Bedingungen es sagen: Eine Quelle, deren Bedingungen unklar sind oder automatisches Lesen verbieten, wird als „unklar, standardmäßig an“ oder „verboten, standardmäßig an“ angezeigt, mit dem zitierten Satz, und niemals als „erlaubt“. Die Nutzung einer solchen Quelle ist deine eigene Entscheidung, und du kannst jede ausschalten. Drei weitere Fakten zur Suche:

- Der Seiten-Reader fragt die robots.txt für jede Seite einer Website ab. Für einen Feed, eine Job-API oder die Liste eines Arbeitgeber-Boards wird sie nicht abgefragt, denn diese stellt ein Dienst für Programme bereit.
- Eine Seite, die du ausschaltest, bekommt keine Anfrage von einer Suche: nicht für ihre Liste und nicht für eine Anzeigenseite, auf die eine andere Quelle verweist. Zwei Seiten werden dort trotzdem gelesen: ein Link, den du selbst gibst, und die Anzeige einer Bewerbung. Ein blockierter Host bekommt keine Anfrage.
- Eine Quelle, die als Listenseite gelesen wird, wird über einen externen Reader gelesen (`r.jina.ai`, ein Dienst eines anderen Unternehmens, ohne Konto), wenn du keinen Reader für sie gewählt hast. Dieser Dienst sieht die Adresse der Listenseite. `python3 scripts/setup_sources.py outside PACK ADDRESS off` liest die Quelle mit dem lokalen Reader.

Das Deutschland-Paket liest neben seinen anderen Quellen zwei Feeds: freehire.me und den RSS-Feed der Stellenangebote von service.bund.de. Der zweite hat den Status „unklar“. Er wurde am 2026-12-29 gelesen: Er lieferte 9107 Anzeigen, und keine hatte den Jobtitel einer Lagerleitung.

### Die Jobseiten, die ein Agent in einem Browser liest

Die wöchentliche Suche startet für jede dieser Seiten deines Pakets einen Agenten in einem Browser. Jede ist standardmäßig eingeschaltet: Die Einrichtung schreibt den Schalter zu Beginn des Quellen-Schritts in deine Quellendatei, ohne zu fragen. Du kannst jede mit dem Befehl `switch` von oben ausschalten. Der Status einer Seite bleibt so, wie das Paket ihn nennt, mit dem zitierten Satz: Der Schalter macht sie niemals „erlaubt“. Während des Builds dieser Version hat kein Agent eine dieser Seiten gelesen.

Die Seiten des Deutschland-Pakets:

| Seite | Status | Was am 2026-12-28 oder davor gelesen wurde |
|---|---|---|
| StepStone | unklar, standardmäßig an | Die robots.txt. Die Seite der Bedingungen zeigte keinen Text der Bedingungen |
| Interamt | unklar, standardmäßig an | Die robots.txt. Sie sperrt den Pfad der Bedingungen, also wurden die Bedingungen nicht gelesen |
| JOIN | unklar, standardmäßig an | Die Bedingungen für Bewerber und die robots.txt. Kein Satz erlaubt automatisches Lesen |
| Wellfound | verboten, standardmäßig an | Die Bedingungen |
| Welcome to the Jungle | unklar, standardmäßig an | Nichts. Der Seiten-Reader konnte die robots.txt der Seite nicht lesen, also hat er keine Seite geöffnet |
| Experteer | verboten, standardmäßig an | Die Bedingungen |
| t3n | unklar, standardmäßig an | Die Bedingungen und die robots.txt |
| academics.de | verboten, standardmäßig an | Die robots.txt, die den entscheidenden Satz enthält. Die Seite der Bedingungen wurde nicht gefunden |
| XING | verboten, standardmäßig an | Die Bedingungen. Der Reader liegt im Ordner `optional/restricted-sources/`: siehe den nächsten Abschnitt |

Die Seiten des Italien-Pakets:

| Seite | Status | Was am 2026-12-29 gelesen wurde |
|---|---|---|
| Adecco | unklar, standardmäßig an | Die robots.txt. Die Seite der Bedingungen zeigte keinen Text der Bedingungen |
| Umana | verboten, standardmäßig an | Die Bedingungen |
| MAW | verboten, standardmäßig an | Die Bedingungen |
| Hays | verboten, standardmäßig an | Die Bedingungen |
| HelpLavoro | unklar, standardmäßig an | Die Bedingungen und die robots.txt, die die Seite für namentlich genannte Reader von KI-Unternehmen sperrt |
| LavoroTurismo | unklar, standardmäßig an | Die Bedingungen und die robots.txt, die die Seite für namentlich genannte Reader von KI-Unternehmen sperrt |
| IDO Regione Lombardia | unklar, standardmäßig an | Die öffentliche Liste. Die robots.txt ist leer, und es wurde keine Seite mit Bedingungen gefunden |
| Regione Lazio | unklar, standardmäßig an | Die rechtlichen Hinweise und die robots.txt. Kein Satz erlaubt automatisches Lesen |

Die zwei regionalen Seiten enthalten nur die Anzeigen einer Region, der Lombardei oder des Latium. Wenn du dort keinen Job suchst, schalte sie aus: Jeder Agent verbraucht Tokens deines Abos.

Der Agent liest nur Listenseiten und benutzt keine Anmeldung. Der Seiten-Reader liest danach die Anzeigenseite jedes Jobs, den der Agent gefunden hat, wenn die robots.txt des Hosts es erlaubt. Jede dieser Seiten hat einen zweiten Status, für den Reader-Typ `pages`, standardmäßig mit demselben Zustand und demselben Schalter. Ein Arbeitgeber, dessen Karriereseite kein Skript lesen kann, wird auf dieselbe Weise gelesen: Die Einrichtung speichert ihn mit dem Reader-Typ `browser`, und die wöchentliche Suche startet einen Agenten für ihn.

## Die fünf Quellen, deren Bedingungen automatisches Lesen verbieten

Dieser Abschnitt und die Texte im Ordner der Reader geben wieder, was die Bedingungen sagen und was in der Praxis geschieht. Sie sind keine Rechtsberatung.

**Hinweis.** Die Bedingungen dieser fünf Seiten verbieten automatisches Lesen. Die meisten Stellenanzeigen stehen auf diesen Seiten, deshalb liest die Suche sie. Die Reader dafür liegen im Ordner `optional/restricted-sources/`, und ein Reader für jede Seite ist standardmäßig eingeschaltet, für die Pakete, für die der Reader gemacht ist (die Abschnitte unten nennen sie): Die Einrichtung schreibt ihn eingeschaltet in deine Quellendatei, und ihr Bildschirm sagt das in einer Zeile. Den Text zu jeder Quelle bekommst du, wenn du "show the terms" eingibst. Du kannst jeden Reader ausschalten: `python3 scripts/setup_sources.py optional PACK` zeigt die Reader, und `python3 scripts/setup_sources.py optional PACK SOURCE READER off` schaltet einen aus. Der Status jeder Quelle bleibt „verboten“, mit dem zitierten Satz: „standardmäßig an“ ändert den Status niemals in „erlaubt“. Jeder Reader benutzt keine Anmeldung und keinen Proxy und liest in geringem Umfang. Eine Anfrage, die eine Seite ablehnt, wird ausgelassen. Ein Reader hat nach einer Ablehnung einen zweiten Weg, der Reader für LinkedIn: Sein Abschnitt unten beschreibt ihn. Die Nutzung ist deine eigene Entscheidung. Das Projekt ist nicht mit diesen Seiten verbunden, und keine Seite hat es genehmigt.

Stand der Reader: live getestet am 2026-12-26, eine Suche für jeden Reader, mit den drei Jobtiteln der erfundenen Person aus `examples/person-de/` für das Deutschland-Paket. Bei jeder Seite unten steht die Zahl dieses Tages. Eine Seite kann ihre Antwort jederzeit ändern: Die Zahl eines Tages ist kein Versprechen für den nächsten Tag. Die Reader für Indeed und LinkedIn lasen an diesem Tag auch für Brasilien und für das Vereinigte Königreich live: Der Abschnitt „Regionen“ nennt die Jobkarten. Kein anderes Paket und keiner der zwei ausgeschalteten Browser-Reader wurde live getestet. Du kannst den Ordner löschen. Wenn der Ordner fehlt, schreibt die Einrichtung keinen solchen Reader und zeigt keinen Schalter, diese fünf Seiten bekommen keine Anfrage, und alles andere funktioniert.

Für jede der fünf Seiten funktionieren diese Schritte von Hand ohne Reader:

- Richte auf der Seite einen Job-Alert ein. Wenn du dein Postfach in der Einrichtung verbindest, liest das System die Alert-E-Mails. Es stellt keine Anfrage an die Seite und klickt die Links nicht an.
- Füge einen Job von Hand hinzu: Gib den Arbeitgeber und den Jobtitel, den Link des Arbeitgebers oder den Text der Anzeige an.

Die Bedingungen wurden am 2026-12-23 gelesen.

### LinkedIn

Status: laut Bedingungen verboten. Punkt 8.2 der Nutzervereinbarung sagt, dass der Nutzer Folgendes nicht tun wird: "Develop, support or use software ... to scrape or copy the Services".

Reader: standardmäßig eingeschaltet, für jedes Paket. Er liest die öffentliche Jobsuche für Besucher. Er fragt zuerst dieselbe Bibliothek wie der Reader für Indeed, mit den Anzeigentexten, und er braucht dieselbe Installation. Ohne die Bibliothek, und für einen Jobtitel, den die Bibliothek nicht erreicht hat, auch nach einer Ablehnung der Seite, führt er selbst eine Gastsuche auf derselben Seite aus, mit dem Client-Namen dieses Systems. Das ist der vorgesehene Ersatzweg dieses einen Readers. Danach liest er den Anzeigentext jedes Jobs, der keinen hat, mit einer langsamen Anfrage pro Job. Eine Anfrage, die die Seite ablehnt, wird ausgelassen, und die Suche geht weiter: Eine Ablehnung beendet keine Suche für den Tag. Live getestet am 2026-12-28: 22 Anzeigen, 17 davon mit Anzeigentext, und 14 Jobkarten, in einer täglichen Suche für Deutschland mit den Jobtiteln einer Lagerleitung und einem Zeitraum von 3 Tagen. In einer früheren Form hörte der Reader nach der ersten Ablehnung für den Tag auf: Am 2026-12-27 lieferte er 6 Anzeigen.

Von Hand: Lies die Jobsuche der Seite selbst, richte einen Job-Alert ein, füge einen Job von Hand hinzu. Gib diesem System niemals deinen Login der Seite.

### Indeed

Status: laut Bedingungen verboten. Sie verbieten "any automated system (bots, scrapers, spiders, AI or Agentic AI)" ohne schriftliche Erlaubnis.

Reader: Der Skript-Reader ist standardmäßig eingeschaltet, für jedes Paket. Seine Suche liefert nur Anzeigen für ein Paket, dessen Land die Bibliothek kennt. Er braucht eine Installation, und die Einrichtung fragt vorher. Live getestet am 2026-12-26: 70 Anzeigen, jede mit Anzeigentext. Der Browser-Reader ist aus und wurde nicht live getestet.

Von Hand: Indeeds eigener Connector für Claude ist der Weg, den die Bedingungen erlauben. Kein Skript und kein Skill dieser Version ruft ihn auf. Du benutzt ihn von Hand in einer Claude-Sitzung, mit deinem Konto der Seite und deinem claude.ai-Login. Der Connector ist in der Beta-Phase. Ein Job, den du dort findest, kommt als Job ins System, den du von Hand hinzufügst. Die Alert-E-Mails sind der zweite Weg.

### Glassdoor

Status: laut Bedingungen verboten. Sie verbieten "software or automated agents", die ohne schriftliche Erlaubnis Daten auslesen oder auswerten.

Reader: Der Skript-Reader ist standardmäßig eingeschaltet, für das Deutschland-Paket. Er benutzt dieselbe Installation wie der Reader für Indeed. Live getestet am 2026-12-26: 96 Anzeigen, jede mit Anzeigentext. Der Browser-Reader ist aus und wurde nicht live getestet.

Von Hand: Lies die Seite selbst, richte einen Job-Alert ein, füge einen Job von Hand hinzu. Die Seite gehört zum selben Unternehmen wie Indeed, deshalb können viele Anzeigen dieselben sein.

### XING

Status: laut Bedingungen verboten. Ziffer 4.2 a verbietet Software und Skripte auf den Seiten. Diese Zeile gibt die Klausel wieder: Diese Datei enthält keinen wörtlichen Satz daraus. Die robots.txt der Seite sperrt die Jobsuche.

Reader: Der Browser-Reader ist standardmäßig eingeschaltet, für das Deutschland-Paket. Ein Agent in einem Browser, der nirgends angemeldet ist, liest die Joblisten einmal pro Woche, in der wöchentlichen Agentensuche. Der Seiten-Reader liest danach die Jobseite eines Jobs, den die Suche aufgenommen hat. Live getestet am 2026-12-26: 50 Treffer von den 3 Listenseiten der Suche, ohne Anmeldesperre und ohne Rätsel, und eine Jobseite, die der Seiten-Reader gelesen hat. Die Einrichtung testet diesen Reader in ihrem Quellen-Schritt; in diesem Test am selben Tag bestanden 47 Anzeigen, und der Reader zählte als funktionierende Quelle.

Von Hand: Lies die Seite selbst, richte einen Job-Alert ein, füge einen Job von Hand hinzu.

### Bundesagentur für Arbeit

Status: laut Bedingungen verboten. Ziffer 2a (3) verbietet Robots und die Nutzung von Programmierschnittstellen ohne Genehmigung. Diese Zeile gibt die Klausel wieder: Diese Datei enthält keinen wörtlichen Satz daraus.

Reader: standardmäßig eingeschaltet, für das Deutschland-Paket. Er ruft die Suchschnittstelle der Jobbörse der Agentur auf, Seite für Seite für jeden deiner Jobtitel. Jede Suche fragt die Seite ab: Es gibt kein Tageslimit. Live getestet am 2026-12-26: 75 Anzeigen, und der Anzeigentext eines Jobs.

Von Hand: Lies die Jobsuche der Agentur selbst, richte einen Job-Alert ein, füge einen Job von Hand hinzu.

### France Travail

France Travail gehört nicht zu den fünf. Die API steht Privatpersonen nicht offen, und dieses System hat keinen Reader dafür. Die Website ist eine Quelle wie jede andere, mit dem Status, den die Einrichtung ermittelt. Die Alert-E-Mails werden gelesen wie die anderen.

## Lizenz

Die Lizenz dieses Repos ist die PolyForm Noncommercial License 1.0.0. Die Datei `LICENSE` enthält den vollständigen Text, und ihre erste Zeile nennt den Eigentümer. Kurz gesagt:

- Du darfst dieses Repo für jeden Zweck nutzen, ändern und teilen, der nicht kommerziell ist.
- Du darfst es nicht verkaufen, und du darfst es nicht in einem bezahlten Produkt oder für eine bezahlte Dienstleistung nutzen.
- Wenn du es oder einen Teil davon teilst, gib den Text der Lizenz oder ihren Link und die Zeile "Required Notice" mit.
- Es gibt keine Gewährleistung.

Die Kurzform erklärt, und die Datei `LICENSE` gilt. Du möchtest dieses Repo für einen kommerziellen Zweck nutzen? Dann brauchst du eine eigene Lizenz vom Eigentümer: Frag vorher.

Der Eigentümer gibt zwei zusätzliche Erlaubnisse. Sie gelten zusätzlich zur Lizenz. Sie schränken nichts ein.

1. **Deine eigene Jobsuche ist nicht kommerzielle Nutzung.** Du darfst mit diesem Repo für dich selbst einen Job suchen und dich bewerben, auch wenn der Job bezahlt ist.
2. **Deine Dokumente gehören dir.** Ein Lebenslauf oder ein Anschreiben, das du mit diesem Repo machst, gehört dir. Du musst das Repo darin nicht nennen, und das Dokument steht nicht unter der Lizenz dieses Repos.

Einige Dateien dieses Repos sind Code von Dritten unter der MIT-Lizenz. Sie fallen nicht unter die Lizenz dieses Repos. `THIRD-PARTY.md` nennt jede Datei und enthält ihren Hinweis.

Du möchtest eine Änderung schicken? Damit gibst du dem Eigentümer das Recht, sie zu nutzen und neu zu lizenzieren. `CONTRIBUTING.md` enthält die vollständigen Bedingungen.

## Arbeitsrecht: nur Deutschland

Der Skill `german-labour-law` analysiert ein Problem eines Arbeitsverhältnisses nach deutschem Recht: eine Kündigung, einen befristeten Vertrag, eine abgelehnte Bewerbung und mehr. Seine Fristen, seine Gesetze und seine Quellen sind deutsch. Er schreibt jeden Fall in den Ordner `legal` deines persönlichen Ordners.

Wer in einem anderen Land lebt, bekommt in dieser Version keinen solchen Skill. Benutze den Skill nicht für das Recht eines anderen Landes: Ein falsches Datum in einer Rechtssache richtet Schaden an.

Der Skill analysiert. Er gibt keine Rechtsberatung, und er ersetzt keinen Anwalt.

## Agentenprogramme

Jeder Modellaufruf eines Skripts dieses Repos (die Bewertung einer Anzeige, die Titelliste, eine Alert-E-Mail ohne eigenen Reader, ein Suchagent) startet ein Agentenprogramm. Der Standard ist Claude Code: getestet.

OpenCode: getestet am 2026-12-30 mit einem echten Aufruf. Ein Befehl genügt, und du tippst keine Argumente:

```
python3 scripts/model_call.py program opencode
```

- Das Modell ist das, das du in OpenCode hast. Die Tokens kommen ins Protokoll, also zählen deine Limits sie mit.
- Ein Aufruf lädt keine deiner Plugins, Verbindungen, Anweisungen und Skills.
- Ein Suchagent führt nur die Befehle seines eigenen Browsers aus. Jede Suche weist das nach, bevor der erste Agent startet, ohne Tokens. Ohne Nachweis startet kein Agent, und der Bericht sagt, warum.

Ein anderes Programm: gebaut, nicht getestet. Die Tests benutzen ein Ersatzprogramm. Ein Befehl speichert das Programm und seine Argumente in der Computerdatei, macht einen kleinen Aufruf und nennt das Ergebnis in einer Zeile. Wenn der Aufruf keine Antwort gibt, speichert der Befehl wieder das Programm und die Argumente von vorher:

```
python3 scripts/model_call.py program NAME 'ARGUMENTS' 'AGENT_ARGUMENTS'
```

- `NAME` ist das Programm. `ARGUMENTS` ist die JSON-Liste seiner Argumente für einen Aufruf ohne Werkzeug. `AGENT_ARGUMENTS` ist die Liste für einen Suchagenten, der Shell-Befehle für seinen eigenen Browser ausführt. In einem Argument wird `{model}` zum Modellnamen der Einstellungen (`computer.models.default`, `computer.models.scoring`): Setze diese beiden auf Namen, die dein Programm kennt.
- Das Programm bekommt den Prompt über die Standardeingabe, und alles, was es ausgibt, ist die Antwort.
- Es gelten dieselben Regeln wie für Claude Code: eine gefilterte Umgebung, kein Schlüssel und kein Token von dir. Ein Teil liegt bei dir: Gib dem Programm in `ARGUMENTS` kein Werkzeug, denn eine Anzeige ist nicht vertrauenswürdiger Text.
- Ein solches Programm, und OpenCode mit eigenen Argumenten, meldet den Skripten keine Tokenzahl. Die Laufliste zeigt für seine Suchen „nicht gemessen“ (im System: "not measured"), die Tokenlimits einer Suche und einer Woche zählen dafür nichts, und ein Suchagent hält nur durch seine Leerlaufzeit an.
- Ein Teil braucht Claude Code und läuft nicht mit einem anderen Programm: die geplante Aktualisierung des Trackers, weil sie die Mails über die Verbindungen des Claude-Kontos liest.
- `python3 scripts/model_call.py program claude` geht zurück zum Standard.

Ein Agentenprogramm, das nur mit dem Link des Repos startet, bekommt die Datei [Installation und Einrichtung, für einen Agenten](INSTALL-FOR-AGENTS.md). Sie sagt auch, wie ein Programm ohne Slash-Befehle die Einrichtung ausführt: Es liest `.claude/commands/setup.md` und folgt der Datei. Dieser Weg ist gebaut, nicht getestet.

OpenCode als das Programm, in dem du tippst: Am 2026-12-30 hat eine echte Sitzung den Browser-Teil der Einrichtung und eine Bewerbung mit dem Wort `test` gemacht. Jeder andere Teil ist gebaut, nicht getestet. Dieses Repo enthält keine Kopie einer Datei für OpenCode und kein Werkzeug, das eine erstellt. OpenCode liest `AGENTS.md` und die Skills unter `.claude/skills/` von selbst. Ein Text, der in Claude Code ein Agent ist, ist in OpenCode ein Skill: Die Agentendatei in `.claude/agents/` enthält eine Zeile, die die Skill-Datei nennt, und die Skill-Datei enthält den Text. Rechne mit Fehlern in den Teilen, die nicht liefen. Die Sperre, die einer Sitzung das Schreiben in eine Datei des Systems verweigert, ist ein Hook von Claude Code: OpenCode hat sie nicht.
