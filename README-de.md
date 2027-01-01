[English](README.md) | **Deutsch** | [Italiano](README-it.md)

# agent-find-me-a-job

Dieses System sucht Jobs für dich und bewirbt sich darauf. Es läuft auf deinem eigenen Computer, in Claude Code oder OpenCode.

Du sagst ihm, wer du bist und welche Arbeit du suchst. Den Rest übernimmt es:

- Es durchsucht Jobseiten und zeigt dir die Stellen, die zu dir passen.
- Es schreibt für jede Stelle einen Lebenslauf und ein Anschreiben, nur mit Fakten von dir.
- Es füllt das Bewerbungsformular aus und schickt es ab.
- Es führt eine Liste deiner Bewerbungen.
- Es hilft dir, dich auf ein Vorstellungsgespräch vorzubereiten.

## Installation

Öffne Claude Code oder OpenCode, egal in welchem Ordner. Kopiere diesen Text und füge ihn ein:

```
Installiere dieses GitHub-Repo für mich:
davidemarchisio/agent-find-me-a-job

1. Klone es in mein Home-Verzeichnis.
2. Lies darin INSTALL-FOR-AGENTS.md.
3. Folge dieser Datei bis zum Ende
   und richte das System mit mir ein.
```

Der Agent installiert das System und stellt dir Fragen. Halte deinen Lebenslauf bereit. Wenn du keinen hast, befragt dich der Agent und schreibt einen.

Du kannst jederzeit aufhören, deine Antworten bleiben gespeichert. Zum Weitermachen öffnest du den neuen Ordner `agent-find-me-a-job` in deinem Agenten und tippst `/setup`.

## Was du brauchst

- Claude Code mit einem Claude-Abo oder OpenCode. Ein API-Schlüssel für Claude funktioniert nicht.
- Windows mit WSL 2, Linux oder macOS. Windows ohne WSL funktioniert nicht.
- Einen Lebenslauf in einer Sprache mit lateinischen Buchstaben, zum Beispiel Deutsch, Englisch oder Italienisch.

## So benutzt du es

Starte deinen Agenten im Ordner `agent-find-me-a-job`. Dann schreibst du einfach, was du möchtest:

- „Suche Jobs“ startet eine Suche. Jede gute Stelle bekommt eine Karte mit einer Nummer.
- `/apply 12` bewirbt sich auf die Stelle mit der Nummer 12.
- „Aktualisiere den Tracker“ sucht nach Antworten auf deine Bewerbungen, wenn du dein Postfach verbindest.
- „Bereite mein Vorstellungsgespräch vor“ erstellt einen Leitfaden für das Gespräch.

Mehr dazu steht unter [Die tägliche Nutzung](docs/daily-use.md).

## Lies das, bevor du anfängst

**Das System schickt Bewerbungen ab, ohne dich zu fragen.** Der Befehl `/apply` füllt das Formular aus, stimmt der Datenschutzerklärung zu und schickt die Bewerbung ab. Er kann auch ein Konto auf einer Jobseite anlegen. Möchtest du jede Bewerbung selbst abschicken? Dann gib diesen Befehl ein:

```
python3 scripts/settings.py set profile.apply.submit off
```

Das gilt nur für Formulare. Wie du E-Mails, neue Konten und Datenschutz-Häkchen abschaltest, steht in den [Details](docs/details.md).

**Dein Lebenslauf verlässt deinen Computer.** Die Firma, die das KI-Modell betreibt, bekommt deinen Lebenslauf, dein Profil und die Stellenanzeigen. Arbeitgeber bekommen deine Bewerbungen. Alles Weitere steht unter [Deine Daten](docs/limits-cost-privacy.md).

**Manche Jobseiten wollen das nicht.** LinkedIn, Indeed, Glassdoor, XING und die Bundesagentur für Arbeit verbieten in ihren Bedingungen das automatische Lesen. Das System liest sie trotzdem, weil dort die meisten Stellen stehen. Auch einige andere Seiten verbieten es. Du entscheidest und kannst jede Seite abschalten. Wie das geht, steht unter [Quellen und Regionen](docs/sources-and-regions.md).

**Teile den Link, niemals den Ordner.** In deinem Ordner liegen dein Lebenslauf und deine persönlichen Daten. Wenn jemand das System haben möchte, schicke den Link zu dieser Seite.

## Was heute funktioniert

Das System ist neu. Die automatischen Tests laufen durch, aber niemand hat den ganzen Weg von der Installation bis zur abgeschickten Bewerbung getestet. Bisher ging keine Bewerbung an einen echten Arbeitgeber. Prüfe die ersten deshalb genau.

- Gebaut und getestet haben wir es unter Windows mit WSL 2. Unter Linux haben wir die Teile getestet, die keinen Desktop-Browser brauchen. Auf einem Mac haben wir es nicht getestet.
- Für Deutschland, Italien und Großbritannien gibt es eine Liste von Jobseiten. Für andere Länder sucht der Agent die Jobseiten bei der Einrichtung.
- Was es kostet, wissen wir noch nicht. Jede Suche und jede Bewerbung verbraucht einen Teil deines Claude-Abos. Je mehr Jobseiten, desto mehr.

Die Testergebnisse für jeden Teil, jedes Land und jede Jobseite stehen in den [Details](docs/details.md).

## Wenn etwas nicht klappt

Tippe `/setup check`. Das prüft das System und ändert nichts. Was die Fehlermeldungen bedeuten, steht unter [Wenn ein Schritt fehlschlägt](docs/when-a-step-fails.md).

Möchtest du ein Problem melden? Schicke das Ergebnis von `/setup check` und beschreibe, was passiert ist. Das Ergebnis enthält keine persönlichen Daten. Schicke nicht den Ordner oder seine Protokolldateien.

## Weitere Informationen

Diese Seiten sind auf Englisch.

- [Installation und Einrichtung](docs/install.md) erklärt die neun Schritte der Einrichtung.
- [Referenz](docs/reference.md) listet jeden Befehl auf.
- [Stand der Tests](docs/states.md) zeigt, was getestet ist und was fehlt.
- [Für Entwickler](docs/developer.md) erklärt den Code.
- [Übungslauf](docs/practice-run.md) und [die Antworten dazu](docs/practice-run-answers.md) zeigen, wie wir die Einrichtung testen.
- [Installation für Agenten](INSTALL-FOR-AGENTS.md) ist die Datei, die dein Agent liest.
- [Änderungen](CHANGELOG.md) zeigt, was in jeder Version neu ist.

Wenn du in Deutschland lebst, kann das System auch ein Problem bei der Arbeit untersuchen, zum Beispiel eine Kündigung. Das ist keine Rechtsberatung und ersetzt keinen Anwalt.

## Lizenz

Du darfst dieses Repo kostenlos nutzen, ändern und teilen, aber nicht für kommerzielle Zwecke. Verkaufen darfst du es nicht. Die Lizenz ist die PolyForm Noncommercial License 1.0.0. Der vollständige Text steht in der Datei [LICENSE](LICENSE), und nur er gilt.

Der Eigentümer erlaubt dir zusätzlich zwei Dinge. Sie schränken nichts ein.

1. **Deine eigene Jobsuche ist keine kommerzielle Nutzung.** Das gilt auch, wenn der neue Job bezahlt ist.
2. **Deine Dokumente gehören dir.** Das gilt für jeden Lebenslauf und jedes Anschreiben, das du hier erstellst. Du musst das Repo darin nicht nennen, und seine Lizenz gilt nicht für deine Dokumente.

Für eine kommerzielle Nutzung frag den Eigentümer vorher nach einer Lizenz. Einige Dateien stammen von anderen: siehe `THIRD-PARTY.md`. Wenn du eine Änderung schicken möchtest, lies zuerst `CONTRIBUTING.md`.
