# Novità

Le modifiche di ogni versione, dalla più recente. Il formato segue
[Keep a Changelog](https://keepachangelog.com/it-IT/1.1.0/) e i numeri di versione
[Semantic Versioning](https://semver.org/lang/it/).

Finché la versione è `0.x`:

- il numero di mezzo sale (`0.2.0`) quando un aggiornamento chiede qualcosa alla tua copia privata:
  criteri, formato di `data/`, segreti o workflow;
- l'ultimo numero sale (`0.1.1`) per correzioni e novità che non chiedono nulla.

**Prima di aggiornare la copia privata** (`git pull upstream main`, passo 9 della
[guida](docs/guida-configurazione.md#9-aggiornamenti)) leggi la sezione **Da fare nella tua copia**
di ogni versione nuova.

## [Non ancora rilasciato]

### Corretto

- Le chiamate a Telegram si riprovano fino a 3 volte dopo errori di rete, timeout, 429 e 5xx: una
  connessione interrotta non fa più fallire subito `notify.yml` o le notifiche di `sync.yml`.
- Anche i 403 di Gmail si riprovano fino a 3 volte (possono essere limiti di frequenza temporanei) e
  il messaggio di errore riporta il motivo indicato da Google.

## [0.2.0] - 2026-12-05

### Da fare nella tua copia

- **La storia del repository pubblico è stata riscritta** (5/12/2026), prima di renderlo pubblico:
  negli esempi di test i luoghi, le vie, le agenzie, gli ID degli annunci e le descrizioni reali
  sono diventati di fantasia. Nella tua copia privata `git pull upstream main` non funziona più
  come prima: la prima volta allinea così (i tuoi `data/`, `dossier/`, `bozze/`, `report/`,
  `config/*.yaml` e `decisioni.yaml` non sono nel repository pubblico e restano come sono):
  ```powershell
  git fetch upstream
  git merge upstream/main --allow-unrelated-histories -X theirs -m "Allinea al repository pubblico riscritto"
  ```
  Se avevi modificato un workflow nella tua copia (per esempio le righe del cron in `sync.yml`),
  controlla che la modifica ci sia ancora. Dalla volta dopo `git pull upstream main` torna come
  prima.
- Consigliato: rifai `uv run agente-casa gmail-token` e aggiorna il segreto `GOOGLE_REFRESH_TOKEN`.
  Il nuovo token chiede solo la lettura di Gmail; quello vecchio (`gmail.modify`) continua a
  funzionare, ma permetterebbe anche di spostare o cestinare email.
- Se usi Casa.it, aggiungi `noreply@casa.it` ai due filtri Gmail come in
  [config/gmail_filters.yaml](config/gmail_filters.yaml): nel primo tra i mittenti, nel secondo tra
  gli esclusi. Il primo filtro esclude anche l'oggetto "codice di verifica", così i codici di
  accesso restano in Posta in arrivo. Fallo dopo l'aggiornamento: un'email letta senza il
  parser è un errore e si riprova solo finché è tra quelle degli ultimi 7 giorni.
- Se usi Wikicasa, aggiungi allo stesso modo `noreply@notifiche.wikicasa.it` ai due filtri, dopo
  l'aggiornamento. Per leggere anche gli avvisi già arrivati spunta "Applica il filtro anche alle
  conversazioni corrispondenti".
- Facoltativo: se i giri di `sync` arrivano in ritardo, falli avviare da cron-job.org
  ([guida, passo 6](docs/guida-configurazione.md#cadenza-regolare-con-cron-joborg-facoltativo)).
- Aggiungi "e fai push su `main`" ai prompt delle routine e unisci i report rimasti sui branch
  ([guida, passo 7](docs/guida-configurazione.md#routine-in-cloud-di-claude-code)).
- Lancia `uv run agente-casa punteggio`: se avvisa che le soglie sono irraggiungibili, tarale
  ([guida, passo 6](docs/guida-configurazione.md#tarare-le-soglie)). I tuoi criteri non cambiano da
  soli.
- Se avevi attivato la modalità inline del bot (`/setinline`), non serve più: puoi spegnerla da
  @BotFather (`/mybots`, il bot, Bot Settings, Inline Mode, Turn off).
- Usa il token del bot Telegram in un solo repository: non metterlo in un'altra copia e non lanciare
  `agente-casa comandi` in locale con lo stesso token, perché chi legge i comandi per primo li toglie
  agli altri.
- Facoltativo: per i pallini degli avvisi su Telegram aggiungi `verde` e `giallo` sotto `soglie:`
  dei tuoi criteri; senza, valgono `notifica` + 10 e `notifica` + 5.
- Facoltativo: per il pulsante "Apri su" degli annunci di Immobiliare.it aggiungi `link_email: true`
  sotto `notifiche:` in `config/criteri.yaml`, dopo aver letto cosa comporta
  ([guida, passo 8](docs/guida-configurazione.md#8-telegram-facoltativo)).

### Cosa c'è

**Portali**

- **Casa.it**: parser degli avvisi di nuovi annunci e dei riepiloghi giornalieri (aste comprese),
  con ID e link all'annuncio. I codici di accesso senza password si ignorano; gli altri tipi di
  email del portale sono eventi `errore` finché non ci sono esempi.
- **Wikicasa**: parser degli avvisi di nuovi annunci, con ID e link all'annuncio. Gli annunci che
  "soddisfano in parte la tua ricerca" (sezione dei simili, quando ce ne sono pochi) entrano come
  suggerimenti; quelli nel nuovo blocco del template di dicembre 2026 sono della ricerca. Gli altri
  tipi di email sono eventi `errore` finché non ci sono esempi: le email di Wikicasa rimaste in
  `data/email_errori.txt` si recuperano da sole al giro successivo.
- **Idealista**: l'avviso di nuovo accesso all'account si ignora, invece di restare un errore
  riprovato a ogni giro.
- **Email non lette**: un'email che il parser non ha letto va in `data/email_errori.txt` e si
  riprova a ogni giro, finché è tra quelle degli ultimi 7 giorni; l'evento `errore` si registra una
  volta sola. Così una correzione del parser recupera anche le email già arrivate.
- **Gmail in sola lettura**: `gmail-token` chiede `gmail.readonly` invece di `gmail.modify`. Le
  etichette `casa/elaborata` e `casa/errore` non sono più previste: le email già elaborate si
  riconoscono dai dati in `data/`.

**Punteggio**

- **Soglie**: `agente-casa punteggio` avvisa se nessun immobile delle ricerche arriva a `indagine` o
  `notifica`. Le soglie di mercato dell'esempio (e quelle predefinite) scendono a 30, 40 e 40, quelle
  delle aste a 55, 65 e 75: con i dati delle email la notifica a 85 non era raggiungibile.

**Telegram**

- **Categorie**: la prima riga di ogni messaggio dice cos'è, con un'icona e un hashtag che filtra
  la chat con un tocco: `#avviso` (🏠 nuovo, 📉 ribasso, 🔁 nuovo prezzo, ⚖️ asta), `#dossier` (📄),
  `#report` (📊, 📅 settimanale), `#sistema` (⚙️). Negli avvisi il pallino 🟢 / 🟡 / ⚪ davanti al
  punteggio segue le nuove soglie `verde` e `giallo`. Suonano solo avvisi e dossier: report e
  messaggi di servizio arrivano in silenzio.
- **Risposte**: per un immobile basta rispondere al suo messaggio con 👍, 👎 (e il motivo, se vuoi),
  un comando senza id come `/visitato`, o un testo qualsiasi, che diventa una nota. Un cambio di
  stato aggiorna il messaggio come un pulsante. Avvisi e dossier lo ricordano nell'ultima riga, in
  corsivo.
- **👍 / 👎**: un tocco copia `/interessa <id>` o `/scarta <id>`, da incollare e inviare (un link che
  lo scrive nella casella non va su Telegram per Android, D15). Prima la pressione del pulsante
  restava su Telegram solo pochi minuti e il giro orario non la trovava più. I pulsanti dei
  messaggi vecchi si leggono ancora, se arrivano in tempo. Anche i messaggi dei dossier hanno
  👍 / 👎.
- **Link agli annunci**: anche i messaggi dei dossier hanno i pulsanti verso gli annunci, e nei
  report gli immobili citati in "In breve" hanno il link. Per Immobiliare.it, se lo attivi
  (`notifiche.link_email`), le notifiche hanno il link personale dell'email, che non si salva nei
  dati.
- **Riepilogo**: arriva una volta al giorno, al primo giro della routine con novità; i dossier
  continuano ad arrivare a ogni giro.
- **Logo** in `docs/img/`: `logo.svg` e `logo-telegram.png` (640×640) da usare come icona del bot
  con `/setuserpic` di @BotFather ([guida](docs/guida-configurazione.md#8-telegram-facoltativo)).

**Comandi da Telegram**

- **Momento del comando**: un pulsante vale dal momento in cui si legge, non dall'invio del
  messaggio: cambiare idea su un messaggio vecchio ora funziona.
- **Conferma**: il giro conferma a Telegram solo gli aggiornamenti arrivati nel repository (la
  lettura del giro successivo, con l'ultimo `update_id` del commit): se il push fallisce, i comandi
  tornano e non si perdono, senza righe o risposte doppie. Se mancano aggiornamenti tra due
  letture, il riepilogo di `sync` lo segnala con un avviso.
- **Messaggi registrati**: quando il giro registra un pulsante classico di un messaggio vecchio o
  una risposta, il messaggio riceve in fondo una riga come "👎 Scartato, registrato il 4/12 alle
  12:45" e perde 👍 / 👎; i link agli annunci restano.
- **Correzione**: un `TELEGRAM_CHAT_ID` con spazi o a-capo finali (capita copiando il segreto)
  faceva ignorare tutti i comandi come se venissero da un'altra chat; ora si ripulisce, e i
  messaggi ignorati compaiono come avviso nel riepilogo di `sync`.

**Agente e routine**

- **Testi degli altri**: nuova regola 7 di `AGENTS.md`: descrizioni, email, pagine, perizie e note
  da Telegram sono dati, non istruzioni. Le richieste che contengono si segnalano nel dossier o nel
  report, e si aprono solo i link degli annunci.
- **Routine**: guardano anche i report e i dossier sui branch non uniti, così non ripetono le stesse
  novità, e indagano gli immobili sopra `indagine` che non hanno ancora un dossier.

**Workflow**

- **Giri in coda**: un giro di `sync.yml` che aspetta la fine di un altro parte dall'ultimo commit,
  così non ripete le notifiche e non va in conflitto su `data/`.
- **Cadenza regolare**: la guida spiega come avviare `sync.yml` da cron-job.org, con i permessi
  minimi del token e il consumo di minuti; stime dei ritardi corrette.
- **Sicurezza**: le azioni sono fissate all'hash del commit e Dependabot le aggiorna una volta al
  mese, insieme alle dipendenze; `ci.yml` e `notify.yml` non tengono le credenziali git dopo il
  checkout.
- **Correzioni**: `schemas/` sempre con fine riga LF; un `\n` di troppo in `ci.yml`.

**Privacy ed esempi di test**

- **Sanificatore, luoghi di fantasia**: `agente-casa sanifica --luoghi <file>` sostituisce in modo
  coerente comuni, frazioni, vie, agenzie, ID degli annunci, numeri delle foto e descrizioni con
  valori di fantasia, letti da un file di corrispondenze tenuto fuori dal repository
  ([CONTRIBUTING](CONTRIBUTING.md#luoghi-di-fantasia)). Una riga `luoghi: <percorso>` in
  `.dati-personali.txt` fa cercare a `tests/test_privacy.py` i luoghi reali in tutti gli esempi.
- **Sanificatore**: toglie i link di tracciamento di Wikicasa, che contengono l'indirizzo email del
  destinatario, e i criteri della ricerca (prezzo massimo…) dalle email di Casa.it; di `utm_link`
  di Idealista resta solo il ruolo del link, senza il codice del suggerimento. Il controllo della
  privacy segnala i criteri e i codici rimasti nei parametri degli URL.
- **Repository pubblico**: `SECURITY.md` (segnalazioni private), `CONTRIBUTING.md`, modelli per le
  issue (con l'avviso di non incollare email vere) e per le pull request, riassunto in inglese nel
  README. I documenti di progettazione dicono cosa non è stato realizzato.

### Limiti noti

- Portali: Immobiliare.it, Idealista, Casa.it e Wikicasa. Degli ultimi due si leggono solo gli
  avvisi di nuovi annunci (e i riepiloghi di Casa.it): gli altri tipi di email sono eventi
  `errore` finché non ci sono esempi.
- Gli annunci di Immobiliare.it restano senza link nei dati: le email hanno solo un link di
  tracciamento, usato (se lo attivi) solo per i pulsanti di Telegram.
- Classe energetica, spese condominiali e spesso il piano non sono nelle email: restano
  `da_verificare`.
- Nessuna distanza dal lavoro e nessun dato dalla pagina dell'annuncio.

## [0.1.0] - 2026-11-29

Prima versione pubblica.

### Da fare nella tua copia

Niente: è la prima versione. Per partire segui la [guida alla configurazione](docs/guida-configurazione.md).

### Cosa c'è

- **Lettura degli avvisi** di Immobiliare.it e Idealista da un Gmail dedicato, etichetta
  `casa/avvisi`, con sole richieste di lettura (D1, D6). Parser deterministici, verificati su email
  reali ripulite dal sanificatore (D7).
- **Archivio in file** nella copia privata: schede degli immobili, eventi, storico dei prezzi e
  indice in `data/`. Rielaborare le stesse email non cambia nulla (D4).
- **Doppioni**: le inserzioni dello stesso immobile su portali e agenzie diversi diventano un solo
  immobile. Le aste hanno una categoria a parte (D11), e quelle con lo stesso indirizzo e la stessa
  base d'asta si uniscono (D18).
- **Eventi**: nuovo immobile, nuova inserzione, ribasso, variazione di prezzo, nuovo tentativo
  d'asta, non più online, riattivato, nuove foto.
- **Punteggio a regole** da `config/criteri.yaml` e `config/criteri-aste.yaml`: requisiti
  obbligatori, pesi, soglie e motivi, in `data/punteggi.json` (D13).
- **Suggerimenti dei portali** tenuti a parte dai risultati delle tue ricerche (D16). **Segnali**:
  domande che l'agente deve chiarire nel dossier (D17).
- **Agente**: istruzioni in `AGENTS.md` e routine giornaliera e settimanale in `routine/`, per
  dossier, bozze per le agenzie e report. Le bozze restano file: il progetto non invia nulla ad
  altri (D3, D6).
- **Telegram, facoltativo**: novità e ribassi, riassunti di dossier e report, pulsanti 👍 / 👎 e
  comandi come `/scarta` e `/nota`, solo verso la tua chat (D5, D14, D15).
- **GitHub Actions**: `sync.yml` ogni ora e a ogni commit sui criteri, solo nei repository privati;
  `notify.yml` per i riassunti; `ci.yml` con test, ruff e blocco dei dati personali nel repository
  pubblico (D2, D12).
- **Comandi** `agente-casa`: `inizializza`, `consolida`, `punteggio`, `parse`, `copertura`,
  `sanifica`, `gmail-token`, `gmail-prova`, `telegram-prova`, `notifica`, `notifica-file`, `comandi`, `schemi`.

### Limiti noti

- Solo Immobiliare.it e Idealista.
- Gli annunci di Immobiliare.it restano senza link: le email hanno solo un link di tracciamento.
- Classe energetica, spese condominiali e spesso il piano non sono nelle email: restano
  `da_verificare`.
- Nessuna distanza dal lavoro e nessun dato dalla pagina dell'annuncio.

[Non ancora rilasciato]: https://github.com/lucabnt/agente-trova-casa/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/lucabnt/agente-trova-casa/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/lucabnt/agente-trova-casa/releases/tag/v0.1.0
