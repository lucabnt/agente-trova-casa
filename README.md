# Agente Casa: documentazione di progetto

Un agente che segue la ricerca della casa al posto tuo. Raccoglie gli annunci nuovi dai portali italiani (Immobiliare.it, Idealista, Casa.it, Subito, Wikicasa). Li confronta con criteri che puoi cambiare quando vuoi, toglie i doppioni e li ordina per priorità. Tiene traccia dello stato di ogni annuncio e ogni mattina ti manda un riepilogo. Ti aiuta anche a creare le stesse ricerche su tutti i portali.

![Schema architetturale](docs/architettura.svg)

## Usarlo per la tua ricerca

Questo repository è pubblico e non contiene dati di nessuno: codice, istruzioni per l'agente
([AGENTS.md](AGENTS.md)), prompt delle routine ([routine/](routine/)) ed esempi di configurazione.
Per seguire la tua ricerca ne fai una **copia privata**: lì il workflow orario scrive i dati in
`data/`, e la copia intera diventa il contesto del tuo agente (Claude Code, un progetto Claude o un
altro agente).

> Una fork di un repository pubblico non può essere privata: crea la copia con i comandi qui sotto.
> I dati della ricerca (indirizzi, prezzi, criteri, budget) non devono mai finire in un repository
> pubblico. Per questo `sync.yml` non gira se il repository è pubblico, e `ci.yml` fallisce se nel
> repository pubblico compaiono dati.

1. **Copia privata.** Crea su GitHub un repository privato vuoto (per esempio `ricerca-casa`), poi:
   ```powershell
   git clone <URL di questo repository> ricerca-casa
   cd ricerca-casa
   git remote rename origin upstream
   git remote add origin https://github.com/<tuo-utente>/ricerca-casa.git
   git push -u origin main
   ```
2. **Configurazione.** `uv sync` e poi `uv run agente-casa inizializza`: crea `config/criteri.yaml`,
   `config/criteri-aste.yaml`, `config/ricerche.yaml` e `config/preferenze.md` dagli esempi.
   - `criteri*.yaml`: le regole del **punteggio**, applicate dal codice a ogni giro
     ([linguaggio](docs/05-motore-priorita.md#58-linguaggio-in-vigore-d13)). Controlla le modifiche
     con `uv run agente-casa punteggio --controlla`.
   - `preferenze.md`: quello che conta per te ma non si misura, scritto a parole; lo legge l'agente.

   Crea anche `decisioni.yaml` da `decisioni.example.yaml`, poi fai commit.
3. **Gmail.** Account dedicato con le etichette e i filtri di
   [config/gmail_filters.yaml](config/gmail_filters.yaml), progetto Google Cloud con la Gmail API e
   un client OAuth di tipo "App desktop" ([doc 3](docs/03-account-e-sicurezza.md)). Poi
   `uv run agente-casa gmail-token --client <file json del client>`, che scrive le credenziali in
   `.env` (ignorato da git).
4. **Token che non scade.** Con l'app OAuth in stato "Testing" il refresh token scade dopo 7 giorni.
   Pubblica l'app (schermata di consenso OAuth → "Pubblica app"): per un uso personale basta
   accettare l'avviso "app non verificata" al consenso, poi rifai il passo 3.
5. **Segreti della copia privata** (Settings → Secrets and variables → Actions):
   `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` e `GOOGLE_REFRESH_TOKEN`, con i valori del `.env`.
6. **Prima esecuzione:** Actions → sync → Run workflow, con "Rileggi tutte le email" attivo. Dopo,
   il workflow gira da solo ogni ora sulle email degli ultimi 7 giorni.
7. **Agente:** dai la copia privata come contesto al tuo agente e imposta le routine pianificate
   come spiegato in [routine/README.md](routine/README.md).

**Notifiche Telegram (facoltative).** Ricevi gli immobili sopra la soglia `notifica` di
`criteri.yaml` e il riassunto dei dossier e dei report dell'agente.
1. Su Telegram scrivi a @BotFather, comando `/newbot`, e metti il token nel `.env` come
   `TELEGRAM_BOT_TOKEN=...`.
2. Manda un messaggio qualsiasi al tuo bot, poi `uv run agente-casa telegram-prova`: trova la tua
   chat, la salva nel `.env` e ti manda un messaggio di prova.
3. Aggiungi `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID` ai segreti della copia privata.

Al primo giro arriva un solo messaggio di riepilogo; poi solo le novità, una volta per immobile e
prezzo (un ribasso lo fa tornare). Per vedere i messaggi senza inviarli:
`uv run agente-casa notifica --prova`.

Ogni notifica ha i pulsanti 👍 Interessa e 👎 Scarta; al bot puoi anche scrivere `/scarta <id>
[motivo]`, `/interessa <id>`, `/davisitare <id>`, `/contattato <id>`, `/visitato <id>`,
`/nota <id> <testo>` e `/aiuto`. L'id è quello in fondo alla notifica. I comandi si leggono a ogni
giro orario, quindi la conferma arriva entro circa un'ora; un immobile scartato non viene più
notificato da subito, e alla routine successiva l'agente riporta il comando in `decisioni.yaml`.
Il bot accetta comandi solo dalla tua chat.

**Aggiornamenti.** Nella copia privata, `git pull upstream main` porta le novità del codice. Non
ci sono conflitti con i tuoi file, perché il repository pubblico non contiene `data/`, `dossier/`,
`bozze/`, `report/`, `config/*.yaml`, `config/preferenze.md` né `decisioni.yaml`.

**Se qualcosa si ferma.** Se il workflow fallisce con "refresh token scaduto o revocato", rifai il
passo 3 e aggiorna il segreto `GOOGLE_REFRESH_TOKEN`. GitHub ti avvisa per email quando un workflow
fallisce, e la routine giornaliera segnala se `data/indice.json` non si aggiorna da più di 6 ore.

## Indice

| # | Documento | Contenuto |
|---|-----------|-----------|
| 1 | [Requisiti](docs/01-requisiti.md) | Obiettivi, requisiti funzionali e non funzionali, cosa resta fuori |
| 2 | [Architettura](docs/02-architettura.md) | Componenti, flusso dei dati, modello dati, scelta della piattaforma agente |
| 3 | [Account e sicurezza](docs/03-account-e-sicurezza.md) | Account Gmail dedicato riusabile per altri progetti, etichette, filtri, OAuth, segreti |
| 4 | [Ricerche multi-piattaforma](docs/04-ricerche-multipiattaforma.md) | Una definizione di ricerca → link e avvisi su tutti i portali; livelli di automazione |
| 5 | [Motore di priorità](docs/05-motore-priorita.md) | Filtri, punteggi, criteri valutati dall'LLM, modifica dei criteri e nuovo calcolo |
| 6 | [Piano di implementazione](docs/06-piano-implementazione.md) | Fasi, deliverable, criteri di completamento, stime |
| 7 | [Rischi e conformità](docs/07-rischi-e-conformita.md) | Termini d'uso dei portali, anti-bot, privacy, piani di riserva |
| 8 | [Tempismo e agente investigatore](docs/08-tempo-reale-e-agente.md) | Controllo orario, indagine con strumenti, dossier e azione in un tocco |
| 9 | [Registro delle decisioni](docs/09-decisioni.md) | **Le scelte in vigore**: GitHub come server, Claude Code con il piano Pro, dati in file, Telegram senza server, Gmail solo in ingresso, costi |
| 10 | [Struttura delle email di avviso](docs/10-formato-email-avvisi.md) | Tipi di email, campi e marcatori di Immobiliare.it e Idealista, ricavati da 1.906 avvisi reali |

Esempi di configurazione: [config/criteri.example.yaml](config/criteri.example.yaml), [config/criteri-aste.example.yaml](config/criteri-aste.example.yaml), [config/ricerche.example.yaml](config/ricerche.example.yaml).

## Le decisioni principali in breve

> **Aggiornamento del 27/11/2026:** i punti 2, 3 e 4 sono cambiati. Il job gira su **GitHub Actions**, l'LLM è **Claude Code con il piano Pro** tramite routine pianificate, i dati stanno in **file nella tua copia privata del repository**, Telegram funziona senza server e l'account Gmail serve solo a ricevere gli avvisi. I dettagli sono nel [registro delle decisioni](docs/09-decisioni.md); qui sotto c'è la versione iniziale.

1. **Gli avvisi email ufficiali sono la fonte primaria.** L'agente non scansiona i portali: legge le email di avviso che arrivano all'account dedicato e, se serve, apre il singolo annuncio. È stabile, legale e non fa bloccare.
2. **Un account Gmail dedicato agli agenti**, con un indirizzo "+" e un'etichetta per ogni progetto (`agenti+casa@…`, `agenti+bandi@…`). Una sola autorizzazione OAuth serve per Gmail, Sheets e Drive.
3. **Controllo ogni ora.** Un solo job orario (Cloud Scheduler → Cloud Run) legge gli avvisi, indaga e notifica. Lo stesso job fa anche i riepiloghi alle 7, alle 13 e alle 19 e i report della domenica. Il bot Telegram è sempre in ascolto, così i pulsanti rispondono subito. Obiettivo: annuncio top notificato entro 75 minuti dall'arrivo dell'email. Il limite vero è la frequenza degli avvisi dei portali, che va impostata al massimo e misurata.
   **Due velocità.** Una selezione rapida a regole (secondi) decide dove concentrarsi. Un **agente investigatore** (Claude Agent SDK con strumenti) approfondisce gli annunci promettenti: foto, tempi di percorrenza, confronti, storico. Ti manda un dossier con la bozza per l'agenzia pronta da inviare con un tocco. I riepiloghi restano 3 al giorno.
4. **Il tracker è un Google Sheet:** fa da archivio dei dati e da interfaccia, si usa anche da telefono e ci puoi scrivere note e stati.
5. **I criteri sono un file YAML versionato.** Si modificano a mano o in chat con Claude Code ("da ora scarta i piani terra"); ogni modifica ricalcola i punteggi di tutti gli annunci attivi.
6. **Le ricerche sui portali sono semi-automatiche.** Da una sola definizione l'agente genera i link per ogni portale, e il salvataggio dell'avviso lo fai tu con un clic (oppure lo fa un agente browser sotto la tua supervisione). Un controllo periodico ti segnala se un avviso ha smesso di arrivare.
