[English](README.md) | [Deutsch](README-de.md) | **Italiano**

# agent-find-me-a-job

Questo sistema cerca lavoro per te e manda le candidature. Funziona sul tuo computer, dentro Claude Code o OpenCode.

Tu gli dici chi sei e che lavoro cerchi. Al resto pensa lui:

- Cerca nei siti di lavoro e ti mostra le offerte adatte a te.
- Scrive un CV e una lettera di presentazione per ogni offerta, usando solo i dati che gli hai dato.
- Compila il modulo di candidatura e lo invia.
- Tiene l'elenco delle tue candidature.
- Ti aiuta a preparare i colloqui.

## Installazione

Apri Claude Code o OpenCode in una cartella qualsiasi. Copia questo testo e incollalo:

```
Installa per me questo repo GitHub:
davidemarchisio/agent-find-me-a-job

1. Clonalo nella mia cartella home.
2. Leggi il suo INSTALL-FOR-AGENTS.md.
3. Segui quel file fino alla fine
   e configura il sistema con me.
```

L'agente installa il sistema e ti fa qualche domanda. Tieni pronto il tuo CV. Se non ce l'hai, l'agente ti intervista e ne scrive uno.

Puoi fermarti quando vuoi: le risposte restano salvate. Per riprendere, apri la nuova cartella `agent-find-me-a-job` nel tuo agente e scrivi `/setup`.

## Che cosa ti serve

- Claude Code con un abbonamento Claude, oppure OpenCode. Con una chiave API di Claude non funziona.
- Windows con WSL 2, Linux o macOS. Su Windows senza WSL non funziona.
- Un CV in una lingua che usa l'alfabeto latino, per esempio italiano, inglese o tedesco.

## Come si usa

Avvia il tuo agente nella cartella `agent-find-me-a-job`. Poi scrivi quello che vuoi:

- «Cerca lavoro» avvia una ricerca. Ogni offerta interessante riceve una scheda con un numero.
- `/apply 12` manda la candidatura per l'offerta numero 12.
- «Aggiorna il tracker» controlla se hai ricevuto risposte, se colleghi la tua casella di posta.
- «Prepara il mio colloquio» crea una guida per il colloquio.

Trovi le spiegazioni in [L'uso quotidiano](docs/daily-use.md).

## Da leggere prima di cominciare

**Il sistema invia le candidature senza chiederti conferma.** Il comando `/apply` compila il modulo, accetta l'informativa sulla privacy e invia la candidatura. Può anche creare un account su un sito di lavoro. Se preferisci inviare tu ogni candidatura, esegui questo comando:

```
python3 scripts/settings.py set profile.apply.submit off
```

Il comando vale solo per i moduli. Nei [dettagli](docs/details.md) trovi come disattivare email, nuovi account e caselle sulla privacy.

**Il tuo CV esce dal tuo computer.** L'azienda che gestisce il modello di IA riceve il CV, il tuo profilo e gli annunci. I datori di lavoro ricevono le candidature. Tutto il resto è in [I tuoi dati](docs/limits-cost-privacy.md).

**Alcuni siti di lavoro non sono d'accordo.** Le condizioni di LinkedIn, Indeed, Glassdoor, XING e della Bundesagentur für Arbeit vietano la lettura automatica. Il sistema li legge lo stesso, perché la maggior parte delle offerte è lì. Anche altri siti la vietano. La scelta è tua, e puoi disattivare ogni sito. [Fonti e regioni](docs/sources-and-regions.md) spiega come fare.

**Condividi il link, mai la cartella.** Nella tua cartella ci sono il CV e i tuoi dati personali. Se un amico vuole il sistema, mandagli il link di questa pagina.

## Che cosa funziona oggi

Il sistema è nuovo. I test automatici passano, ma nessuno ha provato tutto il percorso, dall'installazione alla candidatura inviata. Finora nessuna candidatura è arrivata a un vero datore di lavoro. Controlla bene le prime.

- Lo abbiamo costruito e testato su Windows con WSL 2. Su Linux abbiamo testato le parti che non richiedono un browser desktop. Su Mac non lo abbiamo testato.
- Per Germania, Italia e Regno Unito c'è già un elenco di siti di lavoro. Per gli altri paesi li cerca l'agente durante la configurazione.
- Non sappiamo ancora quanto costa. Ogni ricerca e ogni candidatura consuma una parte del tuo abbonamento Claude. Più siti sono attivi, più il consumo sale.

I [dettagli](docs/details.md) riportano i risultati dei test per ogni parte, paese e sito di lavoro.

## Se qualcosa non va

Scrivi `/setup check`: controlla il sistema e non modifica nulla. I messaggi di errore sono spiegati in [Quando un passo fallisce](docs/when-a-step-fails.md).

Per segnalare un problema, manda il risultato di `/setup check` e descrivi che cosa è successo. Il risultato non contiene dati personali. Non mandare la cartella o i suoi file di log.

## Altre informazioni

Queste pagine sono in inglese.

- [Installazione e configurazione](docs/install.md) spiega i nove passi della configurazione.
- [Riferimento](docs/reference.md) elenca tutti i comandi.
- [Stato dei test](docs/states.md) elenca che cosa è testato e che cosa manca.
- [Per chi sviluppa](docs/developer.md) spiega il codice.
- [Prova pratica](docs/practice-run.md) e [le sue risposte](docs/practice-run-answers.md) mostrano come testiamo la configurazione.
- [Installazione per un agente](INSTALL-FOR-AGENTS.md) è il file che legge il tuo agente.
- [Novità](CHANGELOG.md) elenca le modifiche di ogni versione.

Se vivi in Germania, il sistema può anche esaminare un problema di lavoro, per esempio un licenziamento. Non è una consulenza legale e non sostituisce un avvocato.

## Licenza

Puoi usare, modificare e condividere questo repo gratis, ma non per scopi commerciali. Non puoi venderlo. La licenza è la PolyForm Noncommercial License 1.0.0. Il testo completo è nel file [LICENSE](LICENSE), ed è l'unico che vale.

Il proprietario ti dà due permessi in più. Non limitano nulla.

1. **Cercare lavoro per te non è un uso commerciale.** Vale anche se il nuovo lavoro è retribuito.
2. **I tuoi documenti sono tuoi.** Vale per ogni CV e ogni lettera che crei qui. Non devi citare il repo, e la sua licenza non si applica ai tuoi documenti.

Per un uso commerciale, chiedi prima una licenza al proprietario. Alcuni file sono di altri autori: vedi `THIRD-PARTY.md`. Se vuoi proporre una modifica, leggi prima `CONTRIBUTING.md`.
