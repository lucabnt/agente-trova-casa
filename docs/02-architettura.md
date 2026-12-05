# 2. Architettura

> **Superato in parte da [doc 9](09-decisioni.md) (27/11/2026).** L'esecuzione non è più su Cloud Scheduler e Cloud Run: gira su **GitHub Actions** (D2), l'LLM è **Claude Code con il piano Pro** tramite routine pianificate (D3), i dati stanno in **file nel repository** invece che nello Sheet (D4, sostituisce il §2.4), Telegram funziona senza server (D5). I componenti della pipeline (raccolta, parser, normalizzazione, doppioni, punteggio) restano gli stessi, ma senza LLM (D7, D13) e, per ora, senza arricchimento dalla pagina, geocodifica né generatore di ricerche. La struttura del repository (§2.6) e i comandi (§2.7) qui sotto sono quelli del primo disegno: quelli in uso sono in [CLAUDE.md](../CLAUDE.md) ("Struttura" e "Comandi"), i workflow in D2. La raccolta legge con `gmail.readonly` e non applica etichette: le email già elaborate si riconoscono dai dati in `data/` (D6).

![Schema architetturale](architettura.svg)

## 2.1 Vista d'insieme

```mermaid
flowchart LR
  subgraph Portali
    IM[Immobiliare.it]
    ID[Idealista]
    CA[Casa.it]
    SU[Subito]
    WI[Wikicasa]
  end

  subgraph Google["Account dedicato agenti@gmail.com"]
    GM[(Gmail<br/>etichetta casa/avvisi)]
    GS[(Google Sheet<br/>Tracker Casa)]
  end

  subgraph Repo["Repository agente-casa (GitHub privato)"]
    CFG[config/<br/>criteri.yaml<br/>ricerche.yaml]
    subgraph Pipeline
      ING[1. Raccolta] --> PAR[2. Parser per portale]
      PAR --> ENR[3. Arricchimento<br/>pagina singola]
      ENR --> NOR[4. Normalizzazione]
      NOR --> DED[5. Doppioni]
      DED --> SCO[6. Punteggio<br/>regole + LLM]
      SCO --> STO[7. Salvataggio]
      STO --> NOT[8. Riepilogo e notifiche]
    end
    SRC[Generatore di ricerche]
  end

  CRON[Cloud Scheduler ogni ora<br/>→ Cloud Run job] --> ING
  OP[Agente operatore<br/>Claude Code] --> CFG
  OP --> GS
  OP --> SRC

  IM & ID & CA & SU & WI -- avvisi email --> GM
  GM --> ING
  ENR -. GET singolo, con limiti .-> Portali
  CFG --> SCO
  STO <--> GS
  NOT -- email --> ME[Casella personale]
  NOT -- push --> TG[Telegram]
  SRC -- link + lista di controllo --> ME
```

## 2.2 Componenti

| # | Componente | Cosa fa | Tecnologia |
|---|------------|---------|------------|
| 1 | **Raccolta** | Legge da Gmail le email con etichetta `casa/avvisi` e senza `casa/elaborata`, poi le marca come elaborate | Gmail API (`gmail.modify`) |
| 2 | **Parser per portale** | Uno per portale: estrae dall'HTML dell'email l'elenco degli annunci (link, titolo, prezzo, m², zona). Se i selettori falliscono, ripiega sull'LLM | `selectolax`/BeautifulSoup + LLM di riserva |
| 3 | **Arricchimento** | Una sola richiesta GET alla pagina pubblica di ogni annuncio nuovo per i campi mancanti. Cache, limite di frequenza, nessun nuovo tentativo su 403/CAPTCHA | `httpx`, limite configurabile |
| 4 | **Normalizzazione** | Porta i dati allo schema comune; geolocalizza l'indirizzo o la zona | Pydantic, geocoding (Nominatim o Google) |
| 5 | **Doppioni** | Calcola l'impronta dell'immobile e unisce le inserzioni dello stesso immobile | Regole + somiglianza; immagini opzionali |
| 6 | **Punteggio** | Filtri obbligatori, punteggio pesato, criteri morbidi valutati dall'LLM, spiegazione | Python + Claude API |
| 7 | **Salvataggio** | Inserisce o aggiorna le righe nello Sheet, conserva stato e note manuali, scrive lo storico prezzi | Google Sheets API |
| 8 | **Riepilogo e notifiche** | Riepilogo HTML giornaliero e settimanale; notifica immediata sopra soglia | Gmail API (`gmail.send`), Telegram Bot API |
| 9 | **Generatore di ricerche** | Da `ricerche.yaml` genera i link per ogni portale e la lista di controllo; controlla che gli avvisi arrivino | Python; agente browser opzionale |
| 10 | **Agente operatore** | Interfaccia in chat: modifica i criteri, risponde a domande sui dati, prepara le bozze di contatto, avvia un ricalcolo | Claude Code + istruzioni del progetto in `CLAUDE.md` |

## 2.3 Flusso

**Ogni ora (al minuto :05):**
1. Cloud Scheduler avvia il Cloud Run job `agente-casa run`.
2. Il job legge le novità di Gmail dall'ultimo `historyId` (`history.list`) e i parser estraggono una lista di `AnnuncioGrezzo`.
3. Per ogni annuncio nuovo:
   - normalizza, cerca doppioni e fa la selezione rapida a regole;
   - se l'annuncio è promettente, avvia l'**agente investigatore** ([doc 8](08-tempo-reale-e-agente.md)).
4. Aggiorna lo Sheet. Per gli annunci top manda subito su Telegram il dossier e prepara la bozza per l'agenzia.

**Nello stesso job, a orari specifici:**
5. Alle 07:00 il riepilogo del mattino; alle 13:00 e alle 19:00 le azioni proattive (promemoria, controlli sugli annunci seguiti) e un riepilogo solo se ci sono novità.
6. La domenica alle 07:00 il controllo delle fonti, la verifica a campione degli annunci ancora online, il report di mercato e quello sui ritardi.

**Sempre in ascolto:** il bot Telegram (Cloud Run service) riceve i tocchi sui pulsanti e i messaggi, e risponde in pochi secondi.

## 2.4 Modello dati

Fogli del Google Sheet (lo Sheet è l'archivio dei dati):

**`immobili`**: una riga per ogni immobile fisico, già unito.

| Campo | Tipo | Note |
|-------|------|------|
| `id` | string | impronta stabile dell'immobile |
| `stato` | enum | vedi RF-16; **lo scrive l'utente** |
| `punteggio` | 0-100 | ricalcolato |
| `motivi` | text | spiegazione sintetica |
| `escluso_da` | text | filtro obbligatorio non rispettato, se c'è |
| `prezzo` / `prezzo_iniziale` | int | € |
| `mq`, `locali`, `bagni`, `piano`, `ascensore`, `classe_energetica`, `spese_cond` | | |
| `zona`, `indirizzo`, `lat`, `lon` | | |
| `link_principale` | url | |
| `prima_vista`, `ultima_vista` | date | |
| `note` | text | **le scrive l'utente** |
| `criteri_versione` | string | hash di criteri.yaml usato per il calcolo |

**`inserzioni`**: una riga per ogni link su un portale (`id_immobile`, `portale`, `url`, `agenzia`, `prezzo`, `vista_il`, `online`).

**`storico_prezzi`**: `id_immobile`, `data`, `prezzo`, `portale`.

**`esecuzioni`**: registro delle esecuzioni (`ts`, `email_lette`, `nuovi`, `scartati`, `errori`, `durata`).

**`fonti`**: `portale`, `ricerca_id`, `ultimo_avviso`, `stato` (ok / silenziosa / da_ricreare).

> Quando si superano qualche migliaio di righe, o se servono query più complesse, si passa a SQLite o Postgres (es. Supabase) e lo Sheet resta solo come vista. Lo strato `storage/` è un'interfaccia apposta per rendere semplice questo passaggio.

## 2.5 Scelta della piattaforma agente

Il nucleo è indipendente dalla piattaforma. Cambia solo **chi lo esegue** e **come ci parli**.

| Opzione | Pianificazione | Pro | Contro | Ruolo consigliato |
|---------|----------------|-----|--------|-------------------|
| **Cloud Scheduler + Cloud Run + Python + Claude Agent SDK** | ogni ora, puntuale | Livello gratuito, nessun costo da fermo, stesso progetto Google, ospita anche il bot | Configurazione iniziale su Google Cloud | **Esecutore del job orario e del bot** ✅ |
| GitHub Actions + Python | cron in cloud | Gratis, log e segreti già gestiti | Il cron può ritardare o saltare; minuti gratuiti stretti con 24 esecuzioni al giorno | Test e deploy; alternativa per il job orario |
| **Claude Code** (desktop/CLI) con `CLAUDE.md` di progetto | su richiesta | Chat sui dati, modifica dei criteri, bozze, sviluppo | Non è un servizio sempre attivo | **Agente operatore** ✅ |
| Routine pianificate di Claude Code (cloud) | cron in cloud | Tutto "agentico", connettori Gmail e Drive | Meno deterministico, costi variabili, più difficile da testare | Alternativa all'esecutore per un MVP veloce senza codice |
| Attività pianificate dell'app desktop | locale | Configurazione immediata | Serve il PC acceso | Prototipo |
| n8n (cloud o self-hosted) + nodo LLM | cron | Visuale, molti connettori | Logica di doppioni e punteggio scomoda da scrivere in nodi | Alternativa senza codice |
| ChatGPT / altri agenti con attività pianificate | cron | Facile | Poco controllo, dati sparsi, nessuna versione dei criteri | Sconsigliato come nucleo |

**Scelta consigliata (aggiornata):** tre ruoli.
- **Esecuzione:** **Cloud Scheduler ogni ora → Cloud Run job**. Dentro ci sono la pipeline Python e l'**agente investigatore** costruito con il **Claude Agent SDK** (`claude-haiku-5-5` per parsing ed estrazione, `claude-sonnet-5-5` per l'indagine e le bozze). Lo stesso job fa anche riepiloghi e manutenzione, in base all'orario.
- **Bot Telegram:** un **Cloud Run service** che si spegne quando non serve e riceve i pulsanti e la chat.
- **Interfaccia:** Claude Code sul repository come operatore, più la chat del bot per le domande sui singoli annunci.
- **GitHub Actions:** solo test e deploy.

## 2.6 Struttura del repository

```
agente-casa/
├── CLAUDE.md                  # istruzioni per l'agente operatore
├── config/
│   ├── criteri.yaml           # criteri e pesi (versionato)
│   └── ricerche.yaml          # definizione delle ricerche
├── src/agente_casa/
│   ├── ingest/gmail.py
│   ├── parsers/{immobiliare,idealista,casait,subito,wikicasa}.py
│   ├── enrich/fetch.py
│   ├── model.py               # schemi Pydantic
│   ├── dedup.py
│   ├── scoring/{rules.py,llm.py}
│   ├── agent/{investigator.py,tools/,prompts/}   # agente investigatore (Agent SDK)
│   ├── scheduler/{run.py,calendar.py}             # cosa fare in base all'ora
│   ├── bot/telegram_webhook.py                    # pulsanti e chat sugli annunci
│   ├── storage/{base.py,sheets.py}
│   ├── notify/{digest.py,telegram.py,templates/}
│   ├── searches/{builders/,checklist.py,health.py}
│   └── cli.py                 # run, rescore, digest, searches, add-url
├── tests/fixtures/            # email di avviso reali anonimizzate, per portale
├── deploy/cloudrun/            # Dockerfile, job, service del bot, Cloud Scheduler
└── .github/workflows/{tests.yml,deploy.yml}
```

## 2.7 Comandi della CLI

| Comando | Uso |
|---------|-----|
| `agente-casa run [--digest]` | esecuzione della pipeline |
| `agente-casa rescore` | ricalcolo dopo una modifica dei criteri |
| `agente-casa add-url <url>` | inserimento manuale di un annuncio |
| `agente-casa searches build` | genera i link e la lista di controllo |
| `agente-casa searches health` | controllo delle fonti |
| `agente-casa draft <id>` | bozza di messaggio all'agenzia |

Le stesse funzioni si possono esporre come strumenti MCP, così l'agente operatore le chiama direttamente (fase 5).
