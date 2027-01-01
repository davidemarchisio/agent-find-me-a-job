[English](README.md) | [Deutsch](README-de.md) | **Italiano**

# agent-find-me-a-job

Un sistema per cercare lavoro e candidarsi, pensato per una sola persona e per il suo computer. Lo esegue un programma agente. Trova gli annunci di lavoro, li valuta in base al tuo profilo, scrive un CV e una lettera per un singolo annuncio a partire dai tuoi dati reali, compila il modulo del datore di lavoro in un browser dedicato e invia la candidatura. Puoi disattivare l'invio: in quel caso il sistema si ferma prima dell'ultimo pulsante. Comincia dalla sezione «Installazione».

Questo file è la pagina d'ingresso. Ti dice che cosa funziona, che cosa è stato testato e quanto costa, prima del tuo primo passo. La documentazione completa è nella cartella `docs/`. È in inglese, come gli altri file a cui rimanda questa pagina. Se questa traduzione e la versione inglese non coincidono, vale quella inglese.

## Installazione

Apri Claude Code o OpenCode, in una cartella qualsiasi. Copia questo testo e incollalo:

```
Installa per me questo repo GitHub:
davidemarchisio/agent-find-me-a-job

1. Clonalo nella mia cartella home.
2. Leggi il suo INSTALL-FOR-AGENTS.md.
3. Segui quel file fino alla fine
   e configura il sistema con me.
```

- L'agente ti fa una domanda quando ha bisogno di te, per esempio per il tuo CV o per un accesso.
- Il sistema si trova poi nella cartella `agent-find-me-a-job` della tua cartella home. Dopo la configurazione, avvia lì il tuo agente.
- Vuoi un altro posto? Cambia il punto 1 prima di inviare il testo.

## Documentazione

Per chi usa il sistema:

- [Installazione e prima configurazione](docs/install.md): che cosa ti serve, e i nove passi della configurazione.
- [L'uso quotidiano](docs/daily-use.md): la ricerca, le schede dei lavori, una candidatura dall'annuncio al modulo inviato, il tracker, il timer, le etichette della posta, la guida al colloquio.
- [Fonti e regioni](docs/sources-and-regions.md): aggiungere, togliere e attivare o disattivare una fonte, i cinque grandi siti e i tre stati di una regione.
- [Limiti, costi e i tuoi dati](docs/limits-cost-privacy.md): i limiti, quanto costa il sistema, la cartella `my/` e che cosa esce dal tuo computer.
- [Quando un passo fallisce](docs/when-a-step-fails.md): ogni messaggio fisso che ferma il lavoro, con l'unico passo che devi fare tu.

Per chi usa il sistema e per chi lo sviluppa:

- [Riferimento](docs/reference.md): ogni comando, ogni skill e ogni strumento, con i sottocomandi e i codici di uscita.
- [Gli stati](docs/states.md): che cosa è testato, che cosa è costruito e non testato, e che cosa manca.

Per chi sviluppa:

- [Per chi sviluppa](docs/developer.md): come si combinano le parti, un pacchetto regionale, un nuovo lettore, i test, gli hook e il controllo della privacy, il rilascio.
- [La prova pratica della configurazione](docs/practice-run.md): una configurazione completa per una persona inventata, come passo di ogni rilascio, con [il suo copione di risposte](docs/practice-run-answers.md).

Per un programma agente:

- [Installazione e configurazione, per un agente](INSTALL-FOR-AGENTS.md): un file da dare a un LLM con una shell, o da incollare nella sua chat, insieme al link del repo. Dice che cosa controllare per prima cosa, come ottenere il repo, come eseguire la configurazione con e senza comandi slash, come capire che è completa, e dove l'agente deve chiedere a te.

`GLOSSARY.md` contiene i termini del sistema. `AGENTS.md` contiene le regole per ogni agente. `CHANGELOG.md` ha una voce per ogni versione.

## Prima di cominciare

- **Gli script hanno bisogno di un programma agente per le chiamate al modello.** Quello predefinito è Claude Code: la configurazione controlla subito il tipo di accesso, e il sistema funziona con un abbonamento Claude, non con una chiave API. Chi non ha un programma Claude ne indica un altro nel file del computer (la sezione «Programmi agente»). Con OpenCode è stata testata una chiamata reale. Per ogni altro programma questa strada è costruita, non testata.
- **Il tuo testo arriva al fornitore del modello.** A ogni chiamata al modello, il testo del tuo CV, del tuo profilo e di ogni annuncio va al fornitore del modello. La parte «What leaves your computer» di `docs/limits-cost-privacy.md` elenca tutto il resto che esce dal computer.
- **I log delle sessioni di Claude Code contengono il testo del tuo CV** e degli annunci. Sono fuori da `my/`, nella cartella home. Anche un backup o una copia della cartella home li contiene.
- **Un backup viene fatto solo se indichi una cartella di backup.** La configurazione te la chiede. Da quel momento la prima ricerca di ogni giorno vi salva la tua cartella `my/` come un unico file ZIP non cifrato, e `python3 scripts/backup.py` ne crea uno subito. Una cartella di un servizio cloud invia il tuo CV e le tue candidature a quel servizio. Con «none» non esiste una seconda copia dei tuoi dati.
- **Condividi il link, mai la cartella.** La tua cartella contiene `my/` con i tuoi dati personali. A chi vuole il sistema dai il link del repo.
- **Non inviare mai la cartella o il log di un'esecuzione.** Per segnalare un errore, invia l'output di `/setup check` e una descrizione con parole tue. Quell'output contiene solo nomi di campi e nessun tuo valore. La configurazione modifica solo la tua cartella `my/`: annota un errore del sistema nel file `my/setup-faults.md` e va avanti. Leggi quel file prima di inviarlo.
- **Il comando di candidatura invia una candidatura senza chiederti nulla.** Compila il modulo del datore di lavoro, spunta una casella obbligatoria dell'informativa sulla privacy e invia il modulo dopo i suoi controlli: la soglia minima di stipendio, mai due volte, ogni campo obbligatorio. Invia l'email di una candidatura con la connessione di posta della sessione. L'assistente di accesso crea un nuovo account su un portale che lo richiede. Ognuna di queste quattro parti è attiva per impostazione predefinita. Puoi disattivarle una per una con un valore del tuo profilo: `profile.apply.submit`, `profile.apply.consent`, `profile.apply.accounts` e `profile.email.send`, per esempio `python3 scripts/settings.py set profile.apply.submit off`. La configurazione chiede ogni valore una volta sola.

## Che cosa funziona in questa versione

Ogni riga ha uno di quattro stati:

- **testato**: un test automatico di questo repo esegue la parte su dati inventati, e la riga indica il test. `python3 -B scripts/run_tests.py` esegue tutti i test.
- **costruito, non testato**: il codice c'è. Nessuna esecuzione lo ha usato con un account reale o un servizio reale, oppure nessun test lo ha eseguito su quel sistema.
- **costruito, non testato dal vivo**: i test usano dati inventati nella forma delle risposte del servizio reale. Nessuna richiesta è arrivata al servizio reale.
- **non in questa versione**: non aspettartelo.

Leggi prima questo: mancano le tre esecuzioni complete di questa versione. In un'esecuzione di questo tipo un agente senza contesto fa la parte di una persona inventata, da un clone nuovo fino a una candidatura fermata prima dell'invio. Un'esecuzione completa richiede l'accesso Claude del proprietario della build e l'estensione del browser, quindi gli agenti della build non potevano farla: le esecuzioni non sono mai avvenute, non sono fallite. Gli agenti della build hanno fatto tre esecuzioni più deboli, senza l'accesso Claude della persona di prova e senza l'estensione del browser: ogni esecuzione più debole ha fallito almeno un punto, e nessuna ha compilato il modulo di prova. Gli errori trovati sono stati corretti dopo, e `CHANGELOG.md` elenca le correzioni. Quindi «testato» indica solo i test automatici, e la prima riga ha lo stato «costruito, non testato».

| Parte | Sistema | Stato | Prova |
|---|---|---|---|
| Tutto il percorso, da un clone nuovo a una candidatura fermata prima dell'invio | Windows con WSL 2 | costruito, non testato | Mancano le tre esecuzioni complete: richiedono l'accesso del proprietario della build e l'estensione del browser. Ognuna delle tre esecuzioni più deboli ha fallito almeno un punto |
| Tutti i test automatici | Windows con WSL 2 | testato | `scripts/run_tests.py`, `scripts/test_system.py` |
| Tutti i test automatici, per ogni parte che non richiede un browser desktop | Linux in un container | testato | `scripts/container_tests.py`, `scripts/test_container_tests.py` |
| Un clone nuovo in una cartella home vuota, senza cartella `my/`: i comandi di configurazione che non richiedono un agente, per la persona di esempio, poi `/setup check` e tutti i test automatici | Windows con WSL 2 | testato | `scripts/clean_computer.py`, `scripts/test_clean_computer.py` |
| Lo stesso clone nuovo, per ogni parte che non richiede un browser desktop | Linux in un container | testato | `scripts/clean_computer.py` con l'opzione per il container, `scripts/test_clean_computer.py` |
| Tutte le parti | macOS | costruito, non testato | Il codice ha i rami per macOS. `scripts/test_system.py` li esegue con un sistema simulato |
| Tutte le parti | Windows senza WSL | non in questa versione | Ogni comando del passo «computer» della configurazione si ferma lì con un messaggio fisso |
| Configurazione: il passo iniziale, il passo del computer, lo stato dopo un'interruzione, `/setup check` | Windows con WSL 2 | testato | `scripts/test_setup_start.py`, `scripts/test_setup_computer.py`, `scripts/test_setup_state.py`, `scripts/test_setup_check.py` |
| Il backup della cartella `my/` nella cartella che hai indicato | tutti | testato | `scripts/test_backup.py`, su cartelle di Linux. Un'esecuzione a mano su un disco Windows, il 2026-12-29, ha creato, riletto ed eliminato i file. Nessun test ha usato una cartella di un servizio cloud |
| Configurazione: l'intervista per chi non ha un file del CV | tutti | testato | `scripts/test_setup_interview.py` |
| Configurazione: le convenzioni di una regione, con i link delle pagine lette | tutti | testato | `scripts/test_setup_region.py` |
| Configurazione: lo stato di ogni fonte, il controllo di robots.txt, la regola «una fonte funziona» | tutti | testato | `scripts/test_setup_sources.py`, `scripts/test_sources.py`, `scripts/test_robots.py`, `scripts/test_source_works.py` |
| Configurazione in una regione con troppo poche fonti: la ricerca a mano | tutti | testato | `scripts/test_setup_limited.py` |
| Configurazione: il passo del CV, gli obiettivi, il file delle regole personali, il controllo dei punteggi con l'origine di ogni motivo, la prova | tutti | testato | `scripts/test_setup_cv.py`, `scripts/test_setup_targets.py`, `scripts/test_setup_rules.py`, `scripts/test_setup_scores.py`, `scripts/test_setup_trial.py` |
| Configurazione: l'account di posta e il browser per i lavori | tutti | costruito, non testato | La parte delle email di lavoro è stata eseguita una volta su una casella reale, il 2026-12-28. Nessuna esecuzione aveva l'estensione del browser |
| Un CV in un alfabeto diverso da quello latino: il messaggio fisso, la ricerca è disattivata | tutti | testato | `scripts/test_short_check.py` |
| La ricerca, il CV e la lettera per testi in un alfabeto diverso da quello latino | tutti | non in questa versione | Solo lettere latine |
| Ricerca: i lettori di feed, i lettori di API, i lettori di ATS, il lettore delle pagine dei datori di lavoro, il lettore di pagine | tutti | costruito, non testato dal vivo | `scripts/test_job_sources.py`, `scripts/test_fetch_ats.py`, `scripts/test_job_employer.py`, `scripts/test_job_fetch.py`. Nessun test di questo repo fa una richiesta dal vivo. Durante la build, la configurazione ha testato dal vivo fonti di tre paesi il 2026-12-26, e le prove pratiche hanno testato dal vivo fonti di Austria, Germania e Italia il 2026-12-29: i numeri sono nella sezione «Regioni» |
| Ricerca: il lettore di Adzuna | tutti | costruito, non testato dal vivo | `scripts/test_job_sources.py`. Il lettore è disattivato finché non c'è un test con una chiave reale |
| Ricerca: gli agenti in un browser | tutti | costruito, non testato dal vivo | `scripts/test_job_agent_sources.py`. Il pacchetto Germania e il pacchetto Italia hanno otto siti ciascuno per un agente, attivi per impostazione predefinita: li elenca la sezione «Modificare le tue fonti». Nessun agente ne ha letto uno durante la build |
| Ricerca: il campione delle perdite, 3 fonti a settimana che un agente legge per intero | tutti | costruito, non testato dal vivo | `scripts/test_job_leakage.py`, `scripts/test_job_agent_sources.py`. È attivo per impostazione predefinita, e nessun agente ha letto un campione durante la build |
| Ricerca: il lettore delle email di avviso di lavoro | tutti | costruito, non testato | `scripts/test_job_alerts.py`, su email inventate. Un'esecuzione su una casella reale, il 2026-12-28, ha letto correttamente 23 lavori su 24. L'errore è corretto, e nessuna seconda esecuzione ha verificato la correzione |
| Ricerca: i filtri, i punteggi, lo stesso lavoro in più fonti, la ricerca giornaliera e quella settimanale, il confronto tra le candidature e le schede dei lavori | tutti | testato | La skill `.claude/skills/job-search/SKILL.md` dice come un agente esegue una ricerca. `scripts/test_job_flags.py`, `scripts/test_job_scorer.py`, `scripts/test_job_same.py`, `scripts/test_job_pass.py`, `scripts/test_job_run.py`, `scripts/test_job_sweep.py`, `scripts/test_job_applied.py` |
| Ricerca: ricalcolare il punteggio dei lavori salvati dopo una modifica delle regole di punteggio (`python3 scripts/job_rescore.py`, `--dry` per avere solo i conteggi) | tutti | costruito, non testato dal vivo | `scripts/test_job_rescore.py`. Nessuna esecuzione ha chiamato un modello |
| Il controllo delle istruzioni nascoste in un annuncio | tutti | testato | `scripts/test_job_guard.py`, `scripts/test_posting_guard.py` |
| I limiti dei token e delle candidature | tutti | testato | `scripts/test_limits.py` |
| CV e lettera: la compilazione e i suoi controlli, i controlli di una candidatura | tutti | testato | `scripts/test_latex_build.py`, `scripts/test_verify_application.py`, `scripts/test_parity_check.py` |
| CV e lettera: le righe dell'intestazione che puoi aggiungere (un indirizzo LinkedIn, un indirizzo GitHub, un sito web, altre righe), e la riga sotto il nome che ogni candidatura ha per sé | tutti | testato | `scripts/test_latex_build.py`, `scripts/test_setup_cv.py`, `scripts/test_verify_application.py`. Durante la build nessun agente ha scritto una riga simile per un annuncio reale |
| Candidatura tramite modulo: il modulo di prova locale | Windows con WSL 2 | testato | `scripts/test_apply_form.py` |
| Un modulo senza estensione del browser, per un altro programma agente: la via della porta (`scripts/form_port.py`) | Windows con WSL 2 | testato | Il 2026-12-30 un'esecuzione a mano nei tre browser supportati di Windows, senza finestra, ha compilato il modulo di prova locale, caricato file e riletto ogni valore. `scripts/test_form_port.py` testa ogni comando con un sostituto |
| La parte del browser della configurazione, e una candidatura con la parola `test`, con un altro programma agente (OpenCode) | Windows con WSL 2 | testato | Il 2026-12-30, un'esecuzione per una persona inventata, in un browser senza finestra: il CV, la lettera, il loro controllo e il modulo di prova compilato con entrambi i file. Non è stato inviato nulla. I test automatici delle parti non avviano alcun agente: `scripts/test_setup_browser.py`, `scripts/test_form_port.py` |
| La via della porta in Firefox, versione 150 o più recente, con l'assistente di accesso | Windows con WSL 2, Linux | testato | Il 2026-12-30 un'esecuzione a mano senza finestra ha compilato il modulo di prova locale, caricato file e riletto ogni valore nel Firefox di Windows e in uno di Linux. Un'esecuzione nel Firefox di Windows aveva una finestra visibile. L'assistente di accesso ha digitato un accesso di un gestore di password simulato su pagine locali. `scripts/test_form_port.py`, `scripts/test_fill_login.py` |
| La via della porta in Firefox | macOS | costruito, non testato | Non era disponibile alcun Mac |
| La via della porta in un altro browser | Linux | costruito, non testato | `scripts/test_form_port.py` testa ogni comando con un sostituto. Un'esecuzione a mano ha compilato il modulo di prova locale in un browser senza finestra |
| Candidatura tramite il modulo di un datore di lavoro: l'agente compila il modulo e lo invia | tutti | costruito, non testato | Nulla è arrivato a un datore di lavoro reale. `scripts/test_apply_form.py` testa le risposte, il modulo di prova locale e il testo del comando |
| Candidatura via email, inviata dall'agente | tutti | costruito, non testato | `scripts/test_apply_email.py`. Nessuna esecuzione aveva un account di posta reale |
| L'assistente di accesso con un gestore di password | Windows con WSL 2 | costruito, non testato dal vivo | `scripts/test_fill_login.py` usa pagine di accesso locali e un gestore di password simulato |
| Il tracker con il suo file CSV | tutti | testato | `scripts/test_tracker.py` |
| Google Sheet come secondo archivio del tracker | tutti | costruito, non testato | `scripts/test_tracker_sheet.py` usa uno Sheet simulato. L'inizio di `scripts/tracker_sheet.py` dice come attivarlo |
| L'aggiornamento programmato del tracker, le etichette della posta, l'elenco dello spam | tutti | costruito, non testato | `scripts/test_tracker_timer.py`, `scripts/test_mail_labels.py`. Nessuna esecuzione aveva un account di posta reale, e nessun timer è partito |
| La bacheca con le schede dei lavori | tutti | testato | `scripts/test_board.py`, `scripts/test_job_cards.py` |
| Candidature in serie con tmux | tutti | testato | `scripts/test_batch.py` |
| La guida al colloquio | tutti | testato | `scripts/test_interview_guide.py` |
| Le email ai recruiter e il registro dei contatti | tutti | testato | `scripts/test_outreach.py` |
| La skill di diritto del lavoro, per la Germania | tutti | testato | `scripts/test_law_deadline.py`, `scripts/test_law_norm.py` |
| Una skill di diritto del lavoro per un altro paese | tutti | non in questa versione | |
| `/update`, e la riga che ti avvisa di una nuova versione: una richiesta al giorno al remote del tuo clone, e una nuova alla sessione successiva se non è arrivata risposta | tutti | testato | `scripts/test_update.py`, con un remote sullo stesso computer |
| I controlli prima di un commit: la scansione, l'elenco dei file, i valori fissi | tutti | testato | `scripts/test_scan.py`, `scripts/test_hooks.py`, `scripts/test_fixed_values.py` |
| La documentazione: cita ogni strumento, ogni comando e ogni skill, e ogni file citato esiste | tutti | testato | `scripts/test_docs.py` |
| I lettori delle cinque fonti (la cartella opzionale) | tutti | testato | I test della cartella `optional/restricted-sources/`, su dati inventati: un file di test per le condizioni e uno per ogni lettore. Una ricerca dal vivo per ogni lettore il 2026-12-26: i numeri sono nella sezione «Le cinque fonti le cui condizioni vietano la lettura automatica» |
| Cowork: la skill del tracker per Claude Desktop | tutti | costruito, non testato | `scripts/test_setup_cowork.py` |
| OpenCode come programma agente, per ogni altra parte | tutti | costruito, non testato | Le uniche parti eseguite sono la parte del browser della configurazione, una candidatura di prova, le chiamate al modello e una piccola ricerca: ognuna ha una riga propria |
| Le chiamate al modello degli script con Claude Code | tutti | testato | `scripts/test_model_call.py` |
| Le chiamate al modello degli script con OpenCode, senza strumenti | Windows con WSL 2 | testato | `scripts/test_model_call.py`, e una chiamata reale il 2026-12-30, con i suoi token nel registro |
| Gli agenti di ricerca in Firefox, tramite una copia che non apre alcun file di questo computer | Windows con WSL 2 | testato | Il 2026-12-30, esecuzioni a mano senza finestra, con un sostituto del modello: il blocco ha tenuto a ogni avvio, e due agenti contemporanei hanno chiuso solo i propri browser. Un'esecuzione ha letto un sito di lavoro le cui condizioni lo permettono, e 2 lavori sono arrivati nella ricerca. `scripts/test_firefox_agent.py` |
| Gli agenti di ricerca in Firefox | Linux, macOS | costruito, non testato | Su Linux l'avvio, il blocco dei file locali e l'arresto sono stati eseguiti a mano. Non era disponibile alcun Mac |
| Gli agenti di ricerca con OpenCode | Windows con WSL 2 | testato | `scripts/test_job_agent_sources.py`, `scripts/test_agent_shell.py`. Una piccola ricerca dal vivo il 2026-12-30, per una persona inventata: un sito le cui condizioni lo permettono, un titolo di lavoro, 2 lavori arrivati nella ricerca, 0,3 milioni di token. Nessun altro sito è stato letto |
| Le chiamate al modello degli script con ogni altro programma | tutti | costruito, non testato | `scripts/test_model_call.py`, con un programma sostituto: una chiamata di punteggio, una chiamata per l'elenco dei titoli e un agente di ricerca |

### Regioni

Nessuna regione di questa versione è definita «pronta» (nel sistema: "ready") per tutte le professioni o per i tuoi titoli di lavoro. I test della build hanno dato lo stato «pronta» per cinque regioni, ognuna per i titoli di una persona inventata in un solo giorno, e niente di più. Nella prima prova pratica del 2026-12-29 lo stato era «pronta» per l'Austria e per la Germania, e la prima ricerca non ha poi tenuto alcun annuncio: «pronta» non è la promessa di un lavoro. Dopo quella prova il test di una fonte è diventato più severo: usa i tuoi luoghi e i livelli che hai escluso. Nella quarta prova pratica di quel giorno lo stato era «pronta» per l'Italia, e 2 annunci su 45 erano adatti. Lo stato di una regione si determina sul tuo computer, per i tuoi titoli, in quel giorno: «pronta» richiede 3 fonti funzionanti, e 2 di queste devono essere fonti del paese stesso. Altrimenti lo stato è «limitata» o «solo a mano». Il lettore di Indeed conta come fonte del paese, perché cerca nel sito Indeed del tuo paese. Il lettore di LinkedIn non conta: LinkedIn ha un solo indirizzo per tutti i paesi. In ogni stato puoi andare avanti con i lavori che aggiungi a mano.

- **La Germania** ha un pacchetto di fonti, `regions/de/sources.json`. Non è «pronta» per tutte le professioni. Nel test del 2026-12-26, con i titoli di un responsabile di magazzino, 4 fonti hanno funzionato, e ognuna ha dato alla ricerca schede di lavori: i lettori della Bundesagentur für Arbeit, di Glassdoor, di Indeed e di LinkedIn. Nessuna fonte del file del pacchetto ha dato 5 annunci per questi titoli. Gli otto siti del pacchetto che un agente legge in un browser non facevano parte di quel test. Una ricerca giornaliera ha dato 22 schede di lavori. Per questi titoli, in quel giorno, lo stato sul computer di prova era «pronta»; questo non è una promessa per i tuoi titoli. Il file del pacchetto contiene lo stato del suo ultimo test. Nella terza prova pratica del 2026-12-29, con gli stessi titoli, Lipsia come luogo e i lettori dei cinque grandi siti disattivati, nessuna delle 16 fonti testate ha superato il test: senza quei lettori, il pacchetto non aveva alcuna fonte funzionante per questa persona. La configurazione testa di nuovo ogni fonte sul tuo computer.
- **Il Regno Unito** ha un pacchetto di fonti, `regions/uk/sources.json`. Non è «pronto» per tutte le professioni: è stato fatto con i titoli di un infermiere, e le due fonti funzionanti del file del pacchetto riguardano il lavoro sanitario. Nel test del 2026-12-26, 4 fonti hanno funzionato: NHS Jobs, le pagine di lavoro di Priory, un datore di lavoro del settore dell'assistenza, e i lettori di Indeed e LinkedIn. Una ricerca giornaliera ha dato 36 schede di lavori: 34 da Indeed, 1 da NHS Jobs e 1 da LinkedIn. Priory non ne ha data nessuna: nei 3 giorni della ricerca non aveva annunci per questi titoli. Per questi titoli, in quel giorno, lo stato sul computer di prova era «pronta»; questo non è una promessa per i tuoi titoli. La configurazione testa di nuovo ogni fonte sul tuo computer.
- **L'Italia** ha un pacchetto di fonti, `regions/it/sources.json`, con 21 fonti. Non è «pronta» per tutte le professioni o per i tuoi titoli. Il suo test del 2026-12-29 è stato fatto per una persona inventata: il titolo «Contabile» per i siti italiani, il titolo «Product Manager» per le tre API di lavoro, e tutta l'Italia come luogo. 9 fonti su 10 hanno funzionato: le agenzie per il lavoro Randstad, Gi Group, Manpower, Synergie, Orienta e Lavoropiù, e le API di lavoro freehire.me, Himalayas e Jobicy. Una non ha superato il test, perché i suoi annunci non danno il luogo come dato: inPA, il portale del settore pubblico. La ricerca la legge comunque. Lo stato del file del pacchetto è quindi «pronta» solo per quel test; con una sola città come luogo possono funzionare meno fonti. Non testati: gli otto siti che un agente legge in un browser, TrovoLavoro (le sue condizioni vietano la lettura automatica) e Adzuna (richiede una tua chiave). SIISL, la piattaforma del ministero del lavoro, richiede un accesso: la leggi a mano. Due prove pratiche del 2026-12-29 hanno fatto una prima ricerca con questo pacchetto, per un responsabile di magazzino a Milano. La prima ha letto 64 annunci e ne ha tenuti 2, la seconda ne ha tenuti 2 su 45. Nessun lavoro tenuto veniva da un sito italiano del pacchetto: venivano da freehire.me e da un sito trovato dalla configurazione. Una causa era che la prima ricerca prendeva solo gli annunci degli ultimi 3 giorni. Ora la prima ricerca guarda indietro di 30 giorni, e nessuna prova pratica lo ha verificato. Delle 18 regole di una candidatura, 14 hanno link di almeno due host; le altre 4 sono valori predefiniti prudenti. La configurazione testa di nuovo ogni fonte sul tuo computer.
- **Il lavoro da remoto** ha un pacchetto di fonti, `regions/global-remote/sources.json`, e non è «pronto»: tre bacheche per il lavoro da remoto (Remote OK, Jobicy, Himalayas), ognuna con la frase citata delle sue condizioni, lette il 2026-12-28. Una ha un test: Remote OK il 2026-12-28, con i titoli di una persona, 1 annuncio e il risultato «non superato». Nelle prove pratiche del 2026-12-29 nessuna delle tre ha superato il suo test o dato un lavoro. Quando uno dei tuoi luoghi contiene la parola «remote», la configurazione aggiunge queste fonti al tuo pacchetto senza ricerche, e le testa una per una sul tuo computer.
- **Stati Uniti, paesi nordici:** solo le convenzioni, senza pacchetto di fonti. La configurazione cerca le fonti. Per questi paesi non è stato fatto alcun test.
- **Ogni altro paese:** la configurazione costruisce le convenzioni e le fonti sul tuo computer. Testato dal vivo solo per Brasile e Austria. Brasile: nel test del 2026-12-26, con i titoli di un contabile, 4 fonti hanno funzionato (una società di selezione, una bacheca di lavoro e i lettori di Indeed e LinkedIn). Una ricerca giornaliera ha dato 29 schede di lavori: 19 da Indeed, 8 dalla società di selezione e 2 dalla bacheca. LinkedIn non ne ha data nessuna. Per questi titoli, in quel giorno, lo stato sul computer di prova era «pronta»; questo non è una promessa per i tuoi titoli. Austria: nella prima prova pratica del 2026-12-29, con i titoli di un responsabile di magazzino e con i cinque grandi siti disattivati, 4 fonti su 7 hanno superato il test di quel giorno, e la prima ricerca ha trovato 4 annunci e non ne ha tenuto nessuno. Nella seconda prova di quel giorno, con il test più severo, 2 fonti su 10 lo hanno superato, e la prima ricerca ha raccolto 24 annunci e dato 4 schede di lavori. Nella terza prova, 2 fonti su 8 hanno superato il test, e la prima ricerca ha letto 10 annunci e dato 3 schede di lavori. Nessun altro paese è stato testato dal vivo.

## Quanto costa

Questa versione non indica alcuna cifra di costo. Una cifra in questo file deve venire dalle tre esecuzioni di questa versione, non dall'uso di una sola persona, e le tre esecuzioni complete non sono state fatte. Le tre esecuzioni più deboli non hanno dato una cifra valida per chi usa il sistema: i loro agenti non eseguivano soltanto il prodotto.

Che cosa si sa, senza cifre:

- Ogni passo usa i token del tuo abbonamento Claude. Il fornitore non pubblica il numero di token di un abbonamento.
- Il costo cresce con il numero delle fonti e degli annunci, non con l'abbonamento.
- Il limite della ricerca con gli agenti ferma il lavoro prima di un passo costoso: `python3 scripts/limits.py status` mostra il limite e i valori che danno solo un avviso. Il suo valore iniziale è in `docs/limits-cost-privacy.md`: 60 milioni di token a settimana per gli agenti in un browser, che comprendono gli agenti e il campione delle perdite. Le candidature di una settimana non hanno limite, a meno che tu non ne imposti uno.
- La configurazione salva dopo ogni parte. Se raggiungi un limite d'uso dell'abbonamento, non perdi nulla.

## Fonti di lavoro: l'obbligo di citarle

Alcune fonti permettono la lettura e chiedono in cambio un nome o un link. Il sistema rispetta questi obblighi nel suo output, e tu li rispetti quando mostri a un'altra persona un lavoro preso da una di queste fonti.

- **arbeitnow:** un link a https://www.arbeitnow.com/.
- **Adzuna:** «Adzuna» come nome della fonte.
- **Remotive:** «Remotive» come nome della fonte, con il suo link, https://remotive.com/. Nessun pacchetto di questa versione contiene questa fonte. L'obbligo vale quando la configurazione la aggiunge.
- **Himalayas:** un link a Himalayas. Due pacchetti contengono questa fonte: il pacchetto per il lavoro da remoto (`regions/global-remote/sources.json`) e il pacchetto per l'Italia (`regions/it/sources.json`).
- **freehire.me:** freehire.me serve solo per la tua ricerca. Non mostrare i suoi annunci a nessun altro. I pacchetti per la Germania e l'Italia contengono questa fonte: senza un abbonamento al servizio, la sua interfaccia è per uso personale e non commerciale.
- **inPA:** «inPA» come nome della fonte, con un link al bando. Le note legali del ministero che gestisce il portale indicano la licenza CC-BY 3.0, che chiede di citare la fonte. Il pacchetto Italia contiene questa fonte.
- **EURES:** se la attivi, EURES / ELA viene citata come fonte.

## Modificare le tue fonti

Le fonti del tuo pacchetto sono nel tuo file, `my/region/<pack>/sources.json`. Modificalo solo con questi tre comandi, dalla cartella principale del repo. PACK è il nome del tuo pacchetto, e ADDRESS è l'indirizzo della fonte così come lo mostra `python3 scripts/setup_sources.py screen PACK quotes`.

- **Aggiungere una fonte:** `python3 scripts/setup_sources.py add PACK JSON`, durante un'esecuzione di `/setup sources`. Il modo semplice: chiedi al tuo assistente di aggiungere il sito. Prima legge le condizioni del sito, poi salva la fonte con il suo stato.
- **Togliere una fonte che hai aggiunto:** `python3 scripts/setup_sources.py remove PACK ADDRESS`. Una fonte del pacchetto condiviso e un lettore dei cinque siti non si tolgono: disattivali.
- **Attivare o disattivare una fonte:** `python3 scripts/setup_sources.py switch PACK ADDRESS on` oppure `off`. Per un lettore dei cinque siti: `python3 scripts/setup_sources.py optional PACK SOURCE READER on` oppure `off`. Una fonte bloccata e una fonte senza lettore non hanno interruttore.

Ogni fonte trovata dalla configurazione è attiva per impostazione predefinita, e così ogni fonte del pacchetto. Lo stato di una fonte resta quello che dicono le sue condizioni: una fonte le cui condizioni non sono chiare o vietano la lettura automatica appare come «non chiaro, attivo per impostazione predefinita» o «vietato, attivo per impostazione predefinita», con la frase citata, e mai come «permesso». L'uso di una fonte simile è una tua scelta, e puoi disattivarle una per una. Altri tre fatti sulla ricerca:

- Il lettore di pagine controlla robots.txt per ogni pagina di un sito. Il controllo non si fa per un feed, un'API di lavoro o l'elenco della bacheca di un datore di lavoro, che un servizio mette a disposizione dei programmi.
- Un sito che disattivi non riceve richieste da una ricerca: né per il suo elenco, né per la pagina di un annuncio a cui rimanda un'altra fonte. Due pagine vengono comunque lette: un link che dai tu, e l'annuncio di una candidatura. Un host bloccato non riceve richieste.
- Una fonte letta come pagina di elenco passa da un lettore esterno (`r.jina.ai`, un servizio di un'altra azienda, senza account) se non hai scelto un lettore per quella fonte. Quel servizio vede l'indirizzo della pagina di elenco. `python3 scripts/setup_sources.py outside PACK ADDRESS off` legge la fonte con il lettore locale.

Il pacchetto Germania legge due feed oltre alle altre fonti: freehire.me e il feed RSS delle offerte di lavoro di service.bund.de. Il secondo ha lo stato «non chiaro». È stato letto il 2026-12-29: ha dato 9107 annunci, e nessuno aveva un titolo da responsabile di magazzino.

### I siti di lavoro che un agente legge in un browser

La ricerca settimanale avvia un agente in un browser per ognuno di questi siti del tuo pacchetto. Ognuno è attivo per impostazione predefinita: la configurazione scrive l'interruttore nel tuo file delle fonti all'inizio del passo delle fonti, senza domande. Puoi disattivarli uno per uno con il comando `switch` indicato sopra. Lo stato di un sito resta quello indicato dal pacchetto, con la frase citata: l'interruttore non lo rende mai «permesso». Nessun agente ha letto uno di questi siti durante la build di questa versione.

I siti del pacchetto Germania:

| Sito | Stato | Che cosa è stato letto il 2026-12-28, o prima |
|---|---|---|
| StepStone | non chiaro, attivo per impostazione predefinita | Il robots.txt. La pagina delle condizioni non mostrava il testo delle condizioni |
| Interamt | non chiaro, attivo per impostazione predefinita | Il robots.txt. Chiude il percorso delle condizioni, quindi le condizioni non sono state lette |
| JOIN | non chiaro, attivo per impostazione predefinita | Le condizioni per i candidati e il robots.txt. Nessuna frase permette la lettura automatica |
| Wellfound | vietato, attivo per impostazione predefinita | Le condizioni |
| Welcome to the Jungle | non chiaro, attivo per impostazione predefinita | Nulla. Il lettore di pagine non è riuscito a leggere il robots.txt del sito, quindi non ha aperto alcuna pagina |
| Experteer | vietato, attivo per impostazione predefinita | Le condizioni |
| t3n | non chiaro, attivo per impostazione predefinita | Le condizioni e il robots.txt |
| academics.de | vietato, attivo per impostazione predefinita | Il robots.txt, che contiene la frase decisiva. La pagina delle condizioni non è stata trovata |
| XING | vietato, attivo per impostazione predefinita | Le condizioni. Il suo lettore è nella cartella `optional/restricted-sources/`: vedi la sezione successiva |

I siti del pacchetto Italia:

| Sito | Stato | Che cosa è stato letto il 2026-12-29 |
|---|---|---|
| Adecco | non chiaro, attivo per impostazione predefinita | Il robots.txt. La pagina delle condizioni non mostrava il testo delle condizioni |
| Umana | vietato, attivo per impostazione predefinita | Le condizioni |
| MAW | vietato, attivo per impostazione predefinita | Le condizioni |
| Hays | vietato, attivo per impostazione predefinita | Le condizioni |
| HelpLavoro | non chiaro, attivo per impostazione predefinita | Le condizioni e il robots.txt, che chiude il sito a lettori di aziende di IA indicati per nome |
| LavoroTurismo | non chiaro, attivo per impostazione predefinita | Le condizioni e il robots.txt, che chiude il sito a lettori di aziende di IA indicati per nome |
| IDO Regione Lombardia | non chiaro, attivo per impostazione predefinita | L'elenco pubblico. Il robots.txt è vuoto, e non è stata trovata alcuna pagina delle condizioni |
| Regione Lazio | non chiaro, attivo per impostazione predefinita | Le note legali e il robots.txt. Nessuna frase permette la lettura automatica |

I due siti regionali contengono gli annunci di una sola regione, la Lombardia o il Lazio. Se non cerchi lavoro lì, disattivali: ogni agente usa token del tuo abbonamento.

L'agente legge solo pagine di elenco e non usa alcun accesso. Il lettore di pagine legge poi la pagina dell'annuncio di ogni lavoro trovato dall'agente, se il robots.txt dell'host lo permette. Ognuno di questi siti ha un secondo stato, per il tipo di lettore `pages`, con lo stesso valore e lo stesso interruttore per impostazione predefinita. Un datore di lavoro il cui sito delle carriere non è leggibile da alcuno script viene letto allo stesso modo: la configurazione lo salva con il tipo di lettore `browser`, e la ricerca settimanale avvia un agente dedicato.

## Le cinque fonti le cui condizioni vietano la lettura automatica

Questa sezione e i testi della cartella dei lettori riportano che cosa dicono le condizioni e che cosa succede nella pratica. Non sono una consulenza legale.

**Avviso.** Le condizioni di questi cinque siti vietano la lettura automatica. La maggior parte degli annunci di lavoro è su questi siti, perciò la ricerca li legge. I lettori sono nella cartella `optional/restricted-sources/`, e un lettore per ogni sito è attivo per impostazione predefinita, per i pacchetti per cui è fatto (li indicano le sezioni qui sotto): la configurazione lo scrive già attivo nel tuo file delle fonti, e la sua schermata lo dice in una riga. Il testo per ogni fonte compare quando scrivi "show the terms". Puoi disattivare ogni lettore: `python3 scripts/setup_sources.py optional PACK` mostra i lettori, e `python3 scripts/setup_sources.py optional PACK SOURCE READER off` ne disattiva uno. Lo stato di ogni fonte resta «vietato», con la frase citata: «attivo per impostazione predefinita» non cambia mai lo stato in «permesso». Nessun lettore usa un accesso o un proxy, e tutti leggono a basso volume. Una richiesta che un sito rifiuta viene saltata. Un solo lettore ha una seconda via dopo un rifiuto, quello di LinkedIn: la descrive la sua sezione qui sotto. L'uso è una tua scelta. Il progetto non è collegato a questi siti, e nessun sito lo ha approvato.

Stato dei lettori: testati dal vivo il 2026-12-26, una ricerca per ogni lettore, con i tre titoli della persona inventata di `examples/person-de/` per il pacchetto Germania. Per ogni sito qui sotto c'è il numero di quel giorno. Un sito può cambiare risposta in qualsiasi momento: il numero di un giorno non è una promessa per il giorno dopo. Quel giorno i lettori di Indeed e LinkedIn hanno letto dal vivo anche per il Brasile e per il Regno Unito: le schede dei lavori sono nella sezione «Regioni». Nessun altro pacchetto e nessuno dei due lettori con browser disattivati è stato testato dal vivo. Puoi eliminare la cartella. Quando la cartella non c'è, la configurazione non scrive alcun lettore di questo tipo e non mostra interruttori, questi cinque siti non ricevono richieste, e tutto il resto funziona.

Per ognuno dei cinque siti questi passi a mano funzionano senza lettore:

- Imposta un avviso di lavoro sul sito. Se colleghi la tua casella durante la configurazione, il sistema legge le email di avviso. Non fa richieste al sito e non apre i link.
- Aggiungi un lavoro a mano: indica il datore di lavoro e il titolo, il link del datore di lavoro, oppure il testo dell'annuncio.

Le condizioni sono state lette il 2026-12-23.

### LinkedIn

Stato: vietato dalle sue condizioni. Il punto 8.2 del Contratto di licenza dice che l'utente non farà quanto segue: "Develop, support or use software ... to scrape or copy the Services".

Lettore: attivo per impostazione predefinita, per ogni pacchetto. Legge la ricerca di lavoro pubblica per i visitatori. Interroga prima la stessa libreria del lettore di Indeed, con i testi degli annunci, e richiede la stessa installazione. Senza la libreria, e per un titolo che la libreria non ha raggiunto, anche dopo un rifiuto del sito, esegue da sé una ricerca come ospite sullo stesso sito, con il nome client di questo sistema. È il ripiego previsto per questo solo lettore. Legge poi il testo dell'annuncio di ogni lavoro che non ce l'ha, con una richiesta lenta per ogni lavoro. Una richiesta che il sito rifiuta viene saltata, e la ricerca va avanti: un rifiuto non ferma alcuna ricerca per la giornata. Testato dal vivo il 2026-12-28: 22 annunci, 17 dei quali con il testo, e 14 schede di lavori, in una ricerca giornaliera per la Germania con i titoli di un responsabile di magazzino e una finestra di 3 giorni. In una forma precedente il lettore si fermava per la giornata dopo il primo rifiuto: il 2026-12-27 ha dato 6 annunci.

A mano: leggi tu la ricerca di lavoro del sito, imposta un avviso di lavoro, aggiungi un lavoro a mano. Non dare mai a questo sistema il tuo accesso al sito.

### Indeed

Stato: vietato dalle sue condizioni. Vietano "any automated system (bots, scrapers, spiders, AI or Agentic AI)" senza permesso scritto.

Lettore: il lettore a script è attivo per impostazione predefinita, per ogni pacchetto. La sua ricerca dà annunci solo per un pacchetto il cui paese è noto alla libreria. Richiede un'installazione, e la configurazione te lo chiede prima. Testato dal vivo il 2026-12-26: 70 annunci, ognuno con il suo testo. Il lettore con browser è disattivato e non è stato testato dal vivo.

A mano: il connettore di Indeed per Claude è la via che le condizioni permettono. Nessuno script e nessuna skill di questa versione lo chiama. Lo usi a mano in una sessione di Claude, con il tuo account del sito e il tuo accesso a claude.ai. Il connettore è in beta. Un lavoro che trovi lì entra nel sistema come un lavoro aggiunto a mano. Le email di avviso sono la seconda via.

### Glassdoor

Stato: vietato dalle sue condizioni. Vietano "software or automated agents" che estraggono o raccolgono dati senza permesso scritto.

Lettore: il lettore a script è attivo per impostazione predefinita, per il pacchetto Germania. Usa la stessa installazione del lettore di Indeed. Testato dal vivo il 2026-12-26: 96 annunci, ognuno con il suo testo. Il lettore con browser è disattivato e non è stato testato dal vivo.

A mano: leggi tu il sito, imposta un avviso di lavoro, aggiungi un lavoro a mano. Il sito appartiene alla stessa azienda di Indeed, quindi molti annunci possono essere gli stessi.

### XING

Stato: vietato dalle sue condizioni. La clausola 4.2 a vieta software e script sui suoi siti. Questa riga riferisce la clausola: questo file non ne contiene alcuna frase letterale. Il robots.txt del sito chiude la ricerca di lavoro.

Lettore: il lettore con browser è attivo per impostazione predefinita, per il pacchetto Germania. Un agente in un browser senza alcun accesso legge gli elenchi dei lavori una volta a settimana, nella ricerca settimanale con gli agenti. Il lettore di pagine legge poi la pagina di un lavoro che la ricerca ha raccolto. Testato dal vivo il 2026-12-26: 50 segnalazioni dalle 3 pagine di elenco della ricerca, senza richieste di accesso e senza puzzle, e una pagina di lavoro letta dal lettore di pagine. La configurazione testa questo lettore nel passo delle fonti; in quel test, lo stesso giorno, 47 annunci sono passati, e il lettore è stato contato come fonte funzionante.

A mano: leggi tu il sito, imposta un avviso di lavoro, aggiungi un lavoro a mano.

### Bundesagentur für Arbeit

Stato: vietato dalle sue condizioni. La clausola 2a (3) vieta i robot e l'uso di interfacce di programmazione senza autorizzazione. Questa riga riferisce la clausola: questo file non ne contiene alcuna frase letterale.

Lettore: attivo per impostazione predefinita, per il pacchetto Germania. Chiama l'interfaccia di ricerca della bacheca di lavoro dell'agenzia, pagina dopo pagina per ognuno dei tuoi titoli. Ogni ricerca interroga il sito: non c'è un limite giornaliero. Testato dal vivo il 2026-12-26: 75 annunci, e il testo dell'annuncio di un lavoro.

A mano: leggi tu la ricerca di lavoro dell'agenzia, imposta un avviso di lavoro, aggiungi un lavoro a mano.

### France Travail

France Travail non è una delle cinque. La sua API non è aperta ai privati, e questo sistema non ha un lettore per usarla. Il suo sito web è una fonte come le altre, con lo stato che la configurazione trova. Le sue email di avviso vengono lette come le altre.

## Licenza

La licenza di questo repo è la PolyForm Noncommercial License 1.0.0. Il file `LICENSE` contiene il testo completo, e la sua prima riga indica il proprietario. In breve:

- Puoi usare, modificare e condividere questo repo per ogni scopo non commerciale.
- Non puoi venderlo, e non puoi usarlo in un prodotto a pagamento o per un servizio a pagamento.
- Quando condividi il repo o una sua parte, allega il testo della licenza, o il suo link, e la riga "Required Notice".
- Non c'è alcuna garanzia.

La forma breve spiega, ma vale il file `LICENSE`. Vuoi usare questo repo per uno scopo commerciale? Ti serve una licenza separata del proprietario: chiedila prima.

Il proprietario dà due permessi in più. Si aggiungono alla licenza. Non limitano nulla.

1. **La tua ricerca di lavoro è un uso non commerciale.** Puoi usare questo repo per cercare lavoro e candidarti per te, anche quando il lavoro è retribuito.
2. **I tuoi documenti sono tuoi.** Un CV o una lettera che crei con questo repo appartiene a te. Non devi citare il repo, e il documento non è soggetto alla licenza di questo repo.

Alcuni file di questo repo sono codice di terzi con licenza MIT. Sono fuori dalla licenza di questo repo. `THIRD-PARTY.md` indica ogni file e ne contiene l'avviso.

Vuoi inviare una modifica? Inviandola dai al proprietario il diritto di usarla e di concederla con un'altra licenza. `CONTRIBUTING.md` contiene le condizioni complete.

## Diritto del lavoro: solo Germania

La skill `german-labour-law` analizza un problema di un rapporto di lavoro secondo il diritto tedesco: un licenziamento, un contratto a termine, una candidatura respinta e altro. Le sue scadenze, le sue leggi e le sue fonti sono tedesche. Scrive ogni caso nella cartella `legal` della tua cartella personale.

Chi vive in un altro paese non ha una skill simile in questa versione. Non usare la skill per il diritto di un altro paese: una data sbagliata in una questione legale fa danni.

La skill analizza. Non dà consulenza legale, e non sostituisce un avvocato.

## Programmi agente

Ogni chiamata al modello di uno script di questo repo (il punteggio di un annuncio, l'elenco dei titoli, un'email di avviso senza un lettore dedicato, un agente di ricerca) avvia un programma agente. Quello predefinito è Claude Code: testato.

OpenCode: testato il 2026-12-30 con una chiamata reale. Basta un comando, e non devi scrivere argomenti:

```
python3 scripts/model_call.py program opencode
```

- Il modello è quello che hai in OpenCode. I token finiscono nel registro, quindi i tuoi limiti li contano.
- Una chiamata non carica nessuno dei tuoi plugin, delle tue connessioni, delle tue istruzioni e delle tue skill.
- Un agente di ricerca esegue solo i comandi del proprio browser. Ogni ricerca lo dimostra prima che parta il primo agente, senza usare token. Senza questa prova non parte alcun agente, e il rapporto dice perché.

Un altro programma: costruito, non testato. I test usano un programma sostituto. Un comando salva il programma e i suoi argomenti nel file del computer, fa una piccola chiamata e dice il risultato in una riga. Se la chiamata non dà risposta, il comando salva di nuovo il programma e gli argomenti di prima:

```
python3 scripts/model_call.py program NAME 'ARGUMENTS' 'AGENT_ARGUMENTS'
```

- `NAME` è il programma. `ARGUMENTS` è l'elenco JSON dei suoi argomenti per una chiamata senza strumenti. `AGENT_ARGUMENTS` è l'elenco per un agente di ricerca, che esegue comandi della shell per il proprio browser. In un argomento, `{model}` diventa il nome del modello delle impostazioni (`computer.models.default`, `computer.models.scoring`): imposta questi due valori su nomi che il tuo programma conosce.
- Il programma riceve il prompt sullo standard input, e tutto ciò che stampa è la risposta.
- Valgono le stesse regole di Claude Code: un ambiente filtrato, nessuna tua chiave e nessun tuo token. Una parte spetta a te: non dare strumenti al programma in `ARGUMENTS`, perché un annuncio è un testo non affidabile.
- Un programma di questo tipo, e OpenCode con argomenti tuoi, non comunica agli script il numero dei token. L'elenco delle esecuzioni mostra «non misurato» (nel sistema: "not measured") per le sue ricerche, i limiti di token di una ricerca e di una settimana non contano nulla per quel programma, e un agente di ricerca si ferma solo per il tempo di inattività.
- Una parte richiede Claude Code e non funziona con un altro programma: l'aggiornamento programmato del tracker, perché legge la posta tramite le connessioni dell'account Claude.
- `python3 scripts/model_call.py program claude` torna al programma predefinito.

Un programma agente che parte solo con il link del repo riceve il file [Installazione e configurazione, per un agente](INSTALL-FOR-AGENTS.md). Il file dice anche come un programma senza comandi slash esegue la configurazione: legge `.claude/commands/setup.md` e lo segue. Questa strada è costruita, non testata.

OpenCode come programma in cui scrivi: il 2026-12-30 una sessione reale ha fatto la parte del browser della configurazione e una candidatura con la parola `test`. Ogni altra parte è costruita, non testata. Questo repo non contiene copie di file per OpenCode, né uno strumento che ne crei. OpenCode legge da sé `AGENTS.md` e le skill sotto `.claude/skills/`. Un testo che in Claude Code è un agente, in OpenCode è una skill: il file dell'agente in `.claude/agents/` contiene una riga che indica il file della skill, e il file della skill contiene il testo. Aspettati errori nelle parti che non sono state eseguite. Il blocco che impedisce a una sessione di scrivere in un file del sistema è un hook di Claude Code: OpenCode non lo ha.
