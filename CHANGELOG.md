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

### Da fare nella tua copia

- Se usi Casa.it, aggiungi `noreply@casa.it` ai due filtri Gmail come in
  [config/gmail_filters.yaml](config/gmail_filters.yaml): nel primo tra i mittenti, nel secondo tra
  gli esclusi. Il primo filtro esclude anche l'oggetto "codice di verifica", così i codici di
  accesso restano in Posta in arrivo. Fallo dopo l'aggiornamento: un'email letta senza il
  parser resta un errore e non viene rielaborata.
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
- Facoltativo: per il pulsante "Apri su" degli annunci di Immobiliare.it aggiungi `link_email: true`
  sotto `notifiche:` in `config/criteri.yaml`, dopo aver letto cosa comporta
  ([guida, passo 8](docs/guida-configurazione.md#8-telegram-facoltativo)).

### Cosa c'è

- **Soglie**: `agente-casa punteggio` avvisa se nessun immobile delle ricerche arriva a `indagine` o
  `notifica`. Le soglie di mercato dell'esempio scendono a 30, 40 e 50: con i dati delle email quella
  di notifica (85) non era raggiungibile.
- **Routine**: guardano anche i report e i dossier sui branch non uniti, così non ripetono le stesse
  novità, e indagano gli immobili sopra `indagine` che non hanno ancora un dossier.
- **Telegram**: anche i messaggi dei dossier hanno i pulsanti verso gli annunci, e nei report gli
  immobili citati in "In breve" hanno il link. Per Immobiliare.it, se lo attivi
  (`notifiche.link_email`), le notifiche hanno il link personale dell'email, che non si salva nei
  dati.
- **Telegram**: anche i messaggi dei dossier hanno 👍 / 👎. Il riepilogo arriva una volta al giorno,
  al primo giro della routine con novità; i dossier continuano ad arrivare a ogni giro.
- **Comandi**: un pulsante vale dal momento in cui si legge, non dall'invio del messaggio: cambiare
  idea su un messaggio vecchio ora funziona.
- **Ritardi di `sync`**: stime corrette nella documentazione.
- **Correzioni**: `schemas/` sempre con fine riga LF; un `\n` di troppo in `ci.yml`.
- **Casa.it**: parser degli avvisi di nuovi annunci e dei riepiloghi giornalieri (aste comprese), con ID
  e link all'annuncio. I codici di
  accesso senza password si ignorano; gli altri tipi di email del portale sono eventi `errore`
  finché non ci sono esempi.
- **Wikicasa**: parser degli avvisi di nuovi annunci, con ID e link all'annuncio. Le sezioni di annunci
  simili e gli altri tipi di email sono eventi `errore` finché non ci sono esempi.
- **Privacy**: il sanificatore toglie i link di tracciamento di Wikicasa, che contengono l'indirizzo
  email del destinatario.
- **Privacy**: il sanificatore toglie anche i criteri della ricerca (prezzo massimo…) dalle email di
  Casa.it, e il controllo li segnala.
- **Cadenza regolare**: la guida spiega come avviare `sync.yml` da cron-job.org, con i permessi
  minimi del token e il consumo di minuti.
- **Giri in coda**: un giro di `sync.yml` che aspetta la fine di un altro parte dall'ultimo commit,
  così non ripete le notifiche e non va in conflitto su `data/`.
- **Logo** in `docs/img/`: `logo.svg` e `logo-telegram.png` (640×640) da usare come icona del bot
  Telegram con `/setuserpic` di @BotFather ([guida](docs/guida-configurazione.md#8-telegram-facoltativo)).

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

[Non ancora rilasciato]: https://github.com/lucabnt/agente-trova-casa/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/lucabnt/agente-trova-casa/releases/tag/v0.1.0
