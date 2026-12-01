# 6. Piano di implementazione

> **Superato in parte da [doc 9](09-decisioni.md) (27/11/2026).** Le fasi restano, ma con GitHub Actions al posto di Cloud Run (D2), file nel repository al posto dello Sheet (D4), routine di Claude Code al posto dell'Agent SDK (D3) e nessun invio da Gmail (D6). La fase 1 parte da Immobiliare.it e Idealista, con gli esempi già analizzati nel [doc 10](10-formato-email-avvisi.md) (D9). La stima dei costi è sostituita da D10.

Lo sviluppo è pensato con **Claude Code come sviluppatore**: ogni fase è un insieme di attività da affidargli, con criteri di completamento verificabili. Le stime sono in sessioni di lavoro (circa 1-2 ore l'una).

## Fase 0: Fondamenta (1 sessione, quasi tutto manuale)

| Attività | Chi |
|----------|-----|
| Creare l'account Gmail dedicato con 2FA ([doc 3](03-account-e-sicurezza.md)) | tu |
| Creare le etichette `casa/*` e i filtri provvisori | tu, o l'agente browser con te presente |
| Registrarsi sui 5 portali con `+casa` e salvare una ricerca larga per portale, **con l'avviso alla frequenza più alta disponibile** (annotare quali opzioni offre ogni portale) | tu (lista di controllo del livello 0) |
| Creare il progetto Google Cloud, attivare le API (Gmail, Sheets, Drive, **Cloud Run, Cloud Scheduler**), con un avviso di budget, ottenere il refresh token | tu, con uno script di aiuto |
| Misurare per qualche giorno il ritardo tra pubblicazione e avviso, portale per portale (a mano su 3-4 annunci) | tu |
| Creare il repository privato `agente-casa` con `CLAUDE.md` e questi documenti | Claude Code |
| Creare il workspace Anthropic con un limite di spesa e la chiave API | tu |

**Fatto quando:** nell'etichetta `casa/avvisi` ci sono email di almeno 3 portali, e uno script di prova legge da Gmail e scrive una riga nello Sheet.

> Aspetta 3-5 giorni di avvisi reali prima della fase 1: servono come esempi di test per i parser.

## Fase 1: MVP raccolta + tracker (2-3 sessioni)

- Schemi Pydantic (`model.py`) e interfaccia `storage` per Sheets.
- `ingest/gmail.py`: lettura per etichetta, marcatura come elaborata, ripetibile senza effetti doppi.
- Parser per Immobiliare.it e Idealista, testati sulle email salvate in `tests/fixtures/`.
- Parser di riserva con LLM (`claude-haiku-5-5`) per i portali senza parser dedicato o quando i selettori falliscono.
- Doppioni semplici: per URL, e per (zona, mq ±3, prezzo ±3%, piano).
- **Job orario fin dall'inizio:**
  - container Python come Cloud Run job, avviato da Cloud Scheduler ogni ora al minuto :05;
  - lettura da `history.list` partendo dall'ultimo `historyId` salvato;
  - lock per `messageId`;
  - `scheduler/calendar.py` per decidere cosa fare in base all'ora;
  - workflow GitHub per test e deploy.
- Registro delle esecuzioni e timestamp per misurare il ritardo (pubblicazione, email, elaborazione).
- Avviso se nessuna esecuzione va a buon fine per 3 ore.

**Fatto quando:**
- per 3 giorni di fila gli annunci nuovi compaiono nello Sheet al controllo orario successivo all'email;
- nessun doppione per URL e lo stato manuale resta com'era;
- facendo fallire apposta un'esecuzione, la successiva recupera tutte le email.

## Fase 2: Selezione rapida + riepilogo (2-3 sessioni)

- `criteri.yaml` con validazione dello schema (errori chiari se il file è sbagliato).
- Filtri obbligatori e i 6 tipi di regola, con test unitari per ognuno.
- Criteri morbidi con l'LLM (`claude-sonnet-5-5`): risposta JSON strutturata e cache per (annuncio, hash delle domande).
- Spiegazione del punteggio.
- Riepilogo HTML giornaliero (modello Jinja) inviato all'indirizzo personale.
- Comando `rescore` e workflow che parte a ogni commit su `config/criteri.yaml`.

**Fatto quando:**
- il riepilogo arriva ogni mattina;
- su 20 annunci valutati da te, i primi 5 per punteggio contengono almeno 4 dei tuoi 5 preferiti;
- modificare un peso e fare commit aggiorna i punteggi entro 10 minuti.

## Fase 3: Agente investigatore + notifiche immediate (3 sessioni)

Vedi [doc 8](08-tempo-reale-e-agente.md).

- Bot Telegram (lo crei tu con BotFather) con webhook su un Cloud Run service sempre raggiungibile: dossier, pulsanti (invia richiesta, modifica bozza, interessante, scarta, approfondisci) e chat sul singolo annuncio.
- Agente investigatore con il Claude Agent SDK:
  - strumenti `leggi_annuncio`, `analizza_foto`, `tempi_percorrenza`, `cerca_simili`, `storico_immobile`, `servizi_vicini`, `leggi_tracker`, `crea_bozza`, `notifica`;
  - limiti di passi e di tempo, e indagini massime per ora.
- `enrich/fetch.py`: una GET per annuncio, cache, si ferma su 403/CAPTCHA.
- Storico dei prezzi e segnali speciali (ribasso, immobile già visto che ritorna).
- Prompt dell'agente con le regole: fonti citate, niente dati inventati, deviazioni dal punteggio sempre spiegate, nessun invio senza il tuo tocco.
- Set di valutazione: 20 annunci che hai già giudicato. L'agente deve concordare con te su almeno 16.

**Fatto quando:**
- un annuncio top arriva su Telegram con il dossier **al controllo orario successivo all'email** (entro 75 minuti);
- "Invia richiesta" manda la bozza corretta all'agenzia in pochi secondi;
- il set di valutazione è superato.

## Fase 4: Ricerche multi-piattaforma + proattività (2-3 sessioni)

- Spike: ricavare i parametri dei link e la mappa delle zone per ogni portale nel tuo comune.
- `ricerche.yaml` e i costruttori di link per i 5 portali; `searches build` con la lista di controllo (livello 0) e `--diff`.
- `searches health`, il foglio `fonti` e il **report settimanale dei ritardi per portale**.
- Parser per Casa.it (fatto per nuovi annunci e riepiloghi), Wikicasa (fatto per i nuovi annunci) e Subito.
- Documentare il prompt del livello 1 (agente browser supervisionato) e provarlo una volta con te presente.
- Azioni proattive (RF-30): promemoria, controllo degli annunci seguiti, lacune di copertura.
- Riassunto delle risposte delle agenzie (RF-29).

**Fatto quando:**
- cambiare il budget produce i 5 link corretti;
- una ricerca lasciata "silenziosa" apposta viene segnalata;
- il report dei ritardi arriva la domenica.

## Fase 5: Agente operatore (1-2 sessioni)

- `CLAUDE.md` completo:
  - come leggere lo Sheet;
  - come proporre modifiche ai criteri mostrandone l'impatto;
  - come generare le bozze di contatto;
  - cosa non fare mai: inviare messaggi, cambiare gli stati scelti da te senza chiedere.
- Esporre la CLI come server MCP locale (`search_listings`, `get_listing`, `propose_criteria_change`, `rescore`, `draft_message`).
- Comando `draft <id>`: bozza con le domande standard (spese, APE, motivo della vendita, disponibilità per la visita) e quelle specifiche (dati mancanti dall'annuncio).

**Fatto quando:** in chat "mostrami gli interessanti sotto i 300k con balcone" e "da ora escludi piano terra" funzionano dall'inizio alla fine.

## Fase 6: Miglioramenti (su richiesta)

- Tempi di percorrenza reali (API di routing) al posto della distanza in linea d'aria.
- Analisi delle foto con l'LLM: luminosità, stato delle finiture, planimetria presente.
- Doppioni tramite somiglianza delle immagini.
- Proposte di ritocco dei pesi a partire dalle tue scelte (§5.6).
- Riuso per un altro progetto sullo stesso account: copiare la struttura `ingest/ → parser → punteggio → riepilogo` con un'altra etichetta.

## Riepilogo

| Fase | Sessioni | Valore sbloccato |
|------|----------|------------------|
| 0 | 1 | infrastruttura, avvisi centralizzati alla frequenza massima |
| 1 | 2-3 | tutto nel tracker, controllato ogni ora |
| 2 | 2-3 | riepilogo con priorità |
| 3 | 3 | **agente investigatore e avviso degli annunci top entro un'ora: obiettivo principale raggiunto** |
| 4 | 2-3 | ricerche coerenti su tutti i portali, misura dei ritardi, proattività |
| 5 | 1-2 | gestione in linguaggio naturale |
| 6 | — | rifinitura |

## Costi stimati di esercizio

- GitHub Actions: solo test e deploy, ampiamente nei minuti gratuiti.
- Cloud Scheduler (1 job), Cloud Run job (24 esecuzioni al giorno, quasi tutte brevi) e Cloud Run service del bot (si spegne quando non serve): con questi volumi dovrebbero restare nel livello gratuito. Da verificare, impostando comunque un avviso di budget su Google Cloud.
- LLM:
  - parsing ed estrazione con Haiku su circa 30 annunci al giorno;
  - indagine con Sonnet su 3-8 annunci al giorno, circa 10 passi ciascuna.

  Si stimano pochi euro al mese, da verificare con i prezzi attuali dell'API. In ogni caso c'è il limite di spesa del workspace.
- Google, Telegram: gratis.

## Primo passo concreto

Fai la fase 0. Quando hai qualche giorno di avvisi nella casella dedicata, apri Claude Code sul repository e chiedi: *"Implementa la fase 1 seguendo docs/06-piano-implementazione.md"*.
