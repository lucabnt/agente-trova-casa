# Agente Casa: documentazione di progetto

Un agente che segue la ricerca della casa al posto tuo. Raccoglie gli annunci nuovi dai portali italiani (Immobiliare.it, Idealista, Casa.it, Subito, Wikicasa). Li confronta con criteri che puoi cambiare quando vuoi, toglie i doppioni e li ordina per priorità. Tiene traccia dello stato di ogni annuncio e ogni mattina ti manda un riepilogo. Ti aiuta anche a creare le stesse ricerche su tutti i portali.

![Schema architetturale](docs/architettura.svg)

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

> **Aggiornamento del 27/11/2026:** i punti 2, 3 e 4 sono cambiati. Il job gira su **GitHub Actions**, l'LLM è **Claude Code con il piano Pro** tramite routine pianificate, i dati stanno in **file nel repository privato**, Telegram funziona senza server e l'account Gmail serve solo a ricevere gli avvisi. I dettagli sono nel [registro delle decisioni](docs/09-decisioni.md); qui sotto c'è la versione iniziale.

1. **Gli avvisi email ufficiali sono la fonte primaria.** L'agente non scansiona i portali: legge le email di avviso che arrivano all'account dedicato e, se serve, apre il singolo annuncio. È stabile, legale e non fa bloccare.
2. **Un account Gmail dedicato agli agenti**, con un indirizzo "+" e un'etichetta per ogni progetto (`agenti+casa@…`, `agenti+bandi@…`). Una sola autorizzazione OAuth serve per Gmail, Sheets e Drive.
3. **Controllo ogni ora.** Un solo job orario (Cloud Scheduler → Cloud Run) legge gli avvisi, indaga e notifica. Lo stesso job fa anche i riepiloghi alle 7, alle 13 e alle 19 e i report della domenica. Il bot Telegram è sempre in ascolto, così i pulsanti rispondono subito. Obiettivo: annuncio top notificato entro 75 minuti dall'arrivo dell'email. Il limite vero è la frequenza degli avvisi dei portali, che va impostata al massimo e misurata.
   **Due velocità.** Una selezione rapida a regole (secondi) decide dove concentrarsi. Un **agente investigatore** (Claude Agent SDK con strumenti) approfondisce gli annunci promettenti: foto, tempi di percorrenza, confronti, storico. Ti manda un dossier con la bozza per l'agenzia pronta da inviare con un tocco. I riepiloghi restano 3 al giorno.
4. **Il tracker è un Google Sheet:** fa da archivio dei dati e da interfaccia, si usa anche da telefono e ci puoi scrivere note e stati.
5. **I criteri sono un file YAML versionato.** Si modificano a mano o in chat con Claude Code ("da ora scarta i piani terra"); ogni modifica ricalcola i punteggi di tutti gli annunci attivi.
6. **Le ricerche sui portali sono semi-automatiche.** Da una sola definizione l'agente genera i link per ogni portale, e il salvataggio dell'avviso lo fai tu con un clic (oppure lo fa un agente browser sotto la tua supervisione). Un controllo periodico ti segnala se un avviso ha smesso di arrivare.
