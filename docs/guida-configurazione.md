# Guida alla configurazione

Questa guida porta da zero a un agente che segue la tua ricerca della casa: avvisi dei portali in
un Gmail dedicato, un workflow orario su GitHub che ne ricava dati e punteggi, e un agente (Claude
Code o un altro) che li legge e scrive dossier e bozze. Tempo: circa un'ora, quasi tutta per
Google Cloud.

Le decisioni dietro queste scelte sono nel [registro delle decisioni](09-decisioni.md).

## 0. Cosa ti serve

| Cosa | Perché | Costo |
|------|--------|-------|
| Un account GitHub | la tua copia privata del repository e il workflow orario (GitHub Actions) | gratis: 2.000 minuti al mese sui repository privati, ne servono circa 720-1.000 (il doppio se aggiungi cron-job.org e tieni anche il cron di GitHub) |
| Un account Gmail **dedicato** | riceve solo gli avvisi dei portali; non usare la tua casella personale | gratis |
| Un progetto Google Cloud | il permesso per leggere quel Gmail | gratis, senza carta di credito |
| [git](https://git-scm.com/) e [uv](https://docs.astral.sh/uv/getting-started/installation/) | per preparare la copia e le credenziali sul tuo PC; uv installa da solo Python 3.12 | gratis |
| Un agente | Claude Code (per le routine pianificate serve un piano a pagamento) o un altro agente che legge un repository | a seconda dell'agente |
| Telegram, facoltativo | notifiche e comandi dal telefono | gratis |
| Un account [cron-job.org](https://cron-job.org/), facoltativo | avvia il workflow a cadenza regolare (passo 6) | gratis |

Portali supportati oggi: **Immobiliare.it**, **Idealista**, **Casa.it** (nuovi annunci e riepiloghi) e
**Wikicasa** (nuovi annunci). Gli avvisi degli altri portali arrivano nell'etichetta `casa/sistema` e non vengono letti.

## 1. La tua copia privata

Il repository pubblico non contiene dati di nessuno. La tua ricerca va in una copia **privata**:
lì il workflow scrive i dati, e quella copia diventa il contesto del tuo agente. Una fork di un
repository pubblico non può essere privata, quindi:

1. Su GitHub crea un repository **privato** vuoto, per esempio `ricerca-casa` (senza README né
   licenza).
2. Sul tuo PC:
   ```powershell
   git clone https://github.com/<autore>/agente-trova-casa.git ricerca-casa
   cd ricerca-casa
   git remote rename origin upstream
   git remote add origin https://github.com/<tuo-utente>/ricerca-casa.git
   git push -u origin main
   uv sync
   ```
3. Controlla su GitHub che il repository sia davvero privato (Settings → General → Danger Zone →
   "Change visibility" deve proporre "Make public"). `sync.yml` non gira sui repository pubblici.

## 2. Gmail dedicato

1. Crea un nuovo account Gmail, solo per gli avvisi.
2. Crea le etichette `casa/avvisi` e `casa/sistema` (Impostazioni → Etichette; `casa/avvisi` è
   un'etichetta `avvisi` dentro `casa`). Il workflow legge soltanto: non applica etichette e
   non sposta email.
3. Crea i due filtri descritti in [config/gmail_filters.yaml](../config/gmail_filters.yaml)
   (Impostazioni → Filtri e indirizzi bloccati → Crea un nuovo filtro):
   - **avvisi:** nel campo **Contiene le parole** (non in "Da")
     `from:(noreply@notifiche.immobiliare.it OR nonrispondere@idealista.it OR noreply@casa.it OR noreply@notifiche.wikicasa.it) -subject:"codice di verifica"`,
     poi "Salta la Posta in arrivo", "Applica l'etichetta: casa/avvisi", "Non inviare mai a Spam";
   - **altre email dei portali:** nel campo **Contiene le parole** (non in "Da")
     `from:(immobiliare.it OR idealista.it OR idealista.com OR casa.it OR subito.it OR wikicasa.it) -from:(noreply@notifiche.immobiliare.it OR nonrispondere@idealista.it OR noreply@casa.it OR noreply@notifiche.wikicasa.it)`,
     poi "Salta la Posta in arrivo", "Applica l'etichetta: casa/sistema", "Non inviare mai a Spam".

   I codici di accesso di Casa.it (accesso senza password) arrivano dallo stesso mittente degli
   avvisi: così restano in Posta in arrivo. Valgono 10 minuti e non vanno elaborati.
4. Se ricevi già gli avvisi sulla casella personale, usa l'**inoltro automatico** di Gmail verso
   l'account dedicato: conserva il mittente originale. L'inoltro a mano di una singola email no, e
   quell'email non verrebbe riconosciuta.

## 3. Avvisi sui portali

Registrati su Immobiliare.it, Idealista, Casa.it e Wikicasa con l'indirizzo dedicato e salva le tue ricerche con un
avviso via email alla **frequenza più alta** (su Immobiliare.it la "ricerca istantanea", su
Idealista gli avvisi immediati). Il ritardo dell'agente dipende soprattutto da qui.

- Tieni le ricerche sui portali un po' più larghe dei tuoi criteri (prezzo +10%, m² -10%): la
  selezione fine la fa il punteggio.
- Il nome della ricerca compare negli avvisi e finisce in `data/`: va bene nella copia privata, ma
  non copiare email vere nel repository pubblico senza il sanificatore (`agente-casa sanifica`).

## 4. Google Cloud e credenziali Gmail

1. Apri **https://console.developers.google.com/** e crea un progetto, per esempio
   `agente-casa`. Questa pagina non chiede la carta di credito; la pagina di prova gratuita di
   Google Cloud invece sì e non serve.
2. **API e servizi → Libreria:** cerca "Gmail API" e premi **Abilita**.
3. **Schermata di consenso OAuth** (o "Google Auth Platform"):
   - tipo di utenti **Esterno**;
   - nome dell'app e indirizzo di assistenza a piacere;
   - tra gli **utenti di prova** aggiungi **l'indirizzo Gmail dedicato** (quello da leggere, non
     il tuo personale). Senza, al consenso compare "Errore 403: access_denied".
4. **Client → Crea client:** tipo **App desktop**. Se compare l'opzione "Utilizza questo client
   per un agente basato sull'AI", lasciala **non selezionata**. Scarica il file JSON e mettilo
   nella cartella della copia: è ignorato da git (`client_secret*.json`).
5. **Pubblica l'app** (schermata di consenso → "Pubblica app"). In stato "Testing" il permesso
   scade dopo 7 giorni e il workflow si fermerebbe. Per un uso personale non serve la verifica di
   Google: al consenso vedrai l'avviso "app non verificata", da accettare con "Avanzate".
   Il pulsante si attiva solo quando la pagina **Branding** è completa:
   - home page: il link al repository pubblico del progetto;
   - norme sulla privacy: il link a `PRIVACY.md` nello stesso repository;
   - domini autorizzati: `github.com`;
   - nessun logo: con un logo Google chiede la verifica;
   - controlla gli indirizzi email: uno sbagliato (per esempio `.coom`) blocca la pubblicazione
     senza dirlo.
6. Sul tuo PC:
   ```powershell
   uv run agente-casa gmail-token --client <file json scaricato>
   ```
   Si apre il browser: accedi con l'**account dedicato** e accetta. Il permesso chiesto è solo di
   lettura (`gmail.readonly`): il programma non può inviare, spostare o cancellare email. Le
   credenziali finiscono in `.env`, ignorato da git; il comando non le stampa.
7. Prova la lettura, che fa solo richieste GET:
   ```powershell
   uv run agente-casa gmail-prova --massimo 20
   ```
   Deve elencare email e annunci riconosciuti. Se dice che l'etichetta non esiste, controlla il
   nome `casa/avvisi`.

## 5. I tuoi criteri

```powershell
uv run agente-casa inizializza
```

Crea dagli esempi `config/criteri.yaml`, `config/criteri-aste.yaml`, `config/ricerche.yaml` e
`config/preferenze.md`.

- **`criteri.yaml` e `criteri-aste.yaml`:** requisiti obbligatori, regole del punteggio con i pesi,
  soglie. Li applica il codice a ogni giro. Il linguaggio (campi e tipi di regola) è nella
  [sezione 5.8 del doc 5](05-motore-priorita.md#58-linguaggio-in-vigore-d13). Controlla un file
  con `uv run agente-casa punteggio --controlla`.
- **`preferenze.md`:** quello che conta per te ma non si misura (luce, rumore, verde), scritto a
  parole, e cosa ti fa scartare un immobile ("niente case da ristrutturare completamente"). Lo
  legge solo l'agente.
- **Segnali:** in `criteri.yaml` una domanda di `morbidi` con `quando` scatta solo in certi casi,
  per esempio un prezzo al m² molto sotto la zona. L'agente deve allora capire il perché e dirti
  se l'immobile fa per te. Puoi anche chiederlo all'agente a parole ("un prezzo troppo basso mi
  insospettisce"): propone lui dove scriverlo, con una pull request.
- **`ricerche.yaml`:** le tue ricerche salvate, per l'agente. In `nome` scrivi il nome della
  ricerca esattamente come compare nelle email di avviso ("Centro 250k"): è così che l'agente
  collega gli immobili alla ricerca giusta.
- **`decisioni.yaml`:** copialo da `decisioni.example.yaml`. Qui segni lo stato degli immobili
  (interessante, contattato, scartato…); puoi farlo anche da Telegram.

Fai commit e push di questi file nella copia privata.

## 6. Segreti e prima esecuzione

1. Nella copia privata su GitHub: **Settings → Secrets and variables → Actions → New repository
   secret**. Aggiungi `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` e `GOOGLE_REFRESH_TOKEN` con i
   valori del tuo `.env`.
2. **Actions → sync → Run workflow**, con **"Rileggi tutte le email"** attivo. La prima volta legge
   tutto l'archivio di `casa/avvisi`.
3. A fine esecuzione nel repository compare un commit `sync: …` con `data/`:
   - `data/indice.json`: gli immobili online;
   - `data/punteggi.json`: esito e punteggio di ognuno;
   - `data/immobili/`, `data/eventi/`, `data/storico_prezzi.csv`.
4. Da qui il workflow gira da solo ogni ora (al minuto 5, salvo ritardi di GitHub) sulle email degli
   ultimi 7 giorni, e ricalcola i punteggi a ogni commit sui criteri. Rielaborare le stesse email
   non cambia nulla.

### Tarare le soglie

Un dato mancante vale 0 punti, e le email non hanno mai classe energetica e spese condominiali (per
le aste quasi mai offerta minima, termine e tentativo): una soglia alta può essere irraggiungibile.
Dopo il primo giro, e quando cambi le regole, aggiorna la copia sul tuo PC con `git pull` e lancia:

```powershell
uv run agente-casa punteggio --mostra 30
```

- "attenzione: … soglie irraggiungibili": nemmeno se tutti i dati presenti fossero favorevoli un
  immobile ci arriverebbe. Abbassa la soglia, o togli peso alle regole su dati che mancano sempre.
- "attenzione: … nessun immobile arriva a": la soglia è possibile, ma oggi nessuno la supera. Se
  resta così per giorni, abbassala.
- Non scegliere in base al `max` accanto al punteggio: considera favorevoli i dati mancanti.
- Guarda i punteggi reali e metti `indagine` poco sotto quelli degli immobili che vorresti
  approfondire (l'agente ne indaga al massimo 5 per giro) e `notifica` uguale o più alta.
- `verde` e `giallo` (facoltative) decidono il pallino degli avvisi su Telegram: 🟢 da `verde`, 🟡
  da `giallo`, ⚪ sotto. Senza, valgono `notifica` + 10 e `notifica` + 5.

Al giro successivo l'agente indaga anche gli immobili che ora superano `indagine` e non hanno un
dossier.

### Cadenza regolare con cron-job.org (facoltativo)

Il cron di GitHub Actions non è garantito: può partire con molto ritardo o saltare dei giri. In una
copia reale sono passate fino a 14 ore tra un commit di `sync` e il successivo. I dati
non si perdono, perché il giro successivo rilegge gli ultimi 7 giorni, ma le notifiche arrivano
tardi. Se ti succede, fai avviare `sync.yml` da [cron-job.org](https://cron-job.org/), un servizio
gratuito che chiama un indirizzo a orari fissi.

1. **Token GitHub:** Settings del tuo account → Developer settings → Personal access tokens →
   **Fine-grained tokens** → Generate new token:
   - Repository access: **Only select repositories**, solo la copia privata;
   - Permissions → Repository permissions → **Actions: Read and write**, nient'altro (GitHub aggiunge
     da solo Metadata in lettura);
   - una scadenza, che ti segni in calendario: quando il token scade i giri si fermano.
2. **Su cron-job.org** crea un cronjob:
   - URL: `https://api.github.com/repos/<tuo-utente>/ricerca-casa/actions/workflows/sync.yml/dispatches`;
   - orario: una volta all'ora, a un minuto lontano dal 5 del cron di GitHub, per esempio il **35**,
     per ridurre il caso di due giri insieme e avere i dati pronti prima delle routine delle 07:00,
     13:00 e 19:00. Se sposti uno dei due orari, lascia almeno 10-15 minuti tra giro e routine;
   - metodo: **POST**;
   - header:

     | Nome | Valore |
     |------|--------|
     | `Authorization` | `Bearer <token>` |
     | `Accept` | `application/vnd.github+json` |
     | `X-GitHub-Api-Version` | `2022-11-28` |
     | `Content-Type` | `application/json` |

   - corpo della richiesta: `{"ref": "main"}` ("Rileggi tutte le email" resta spento);
   - attiva l'**email in caso di errore**: dopo più di 25 errori cron-job.org disattiva il cronjob.
3. **Prova:** esegui il cronjob a mano. La risposta deve essere un codice 2xx (200 o 204) e in
   **Actions → sync** deve comparire un giro con l'evento `workflow_dispatch`.

Cosa tenere presente:

- **Token:** lo conosce cron-job.org. Con quei permessi può avviare o annullare i workflow della
  copia privata e leggerne i log, ma non leggere né modificare i file o i segreti. Non scriverlo nel
  repository; se sospetti che sia uscito, revocalo su GitHub e creane un altro.
- **Dati:** a cron-job.org non arrivano email né annunci, solo la chiamata e la risposta di GitHub
  (che conserva per 2 giorni). Nell'URL ci sono il tuo nome utente e il nome della copia.
- **Minuti di Actions:** il cron di GitHub resta attivo come riserva, quindi i giri possono
  raddoppiare (circa 1.440-2.000 minuti al mese, vicino ai 2.000 gratuiti). Controlla il consumo in
  Settings → Billing. Per restare sui 720-1.000, nella copia privata togli da `sync.yml` le due righe
  `schedule:` e `- cron:`: così però non c'è riserva, e a un aggiornamento che tocca quelle righe può
  esserci un conflitto. Un giro ogni 30 minuti consuma da solo quanto i due insieme.

## 7. L'agente

All'agente dai **un solo repository: la tua copia privata**. Contiene tutto quello che gli serve:
le istruzioni ([AGENTS.md](../AGENTS.md)), i tuoi criteri e le preferenze (`config/`), le tue
decisioni (`decisioni.yaml`) e i dati che `sync.yml` aggiorna ogni ora (`data/`). Non dargli il
repository pubblico: lì `data/` è vuota, e `AGENTS.md` dice all'agente di fermarsi e rimandarti a
questa guida.

| Agente | Come riceve il repository | Istruzioni | Dati aggiornati | Può scrivere |
|--------|---------------------------|------------|-----------------|--------------|
| Claude Code (app o terminale) | cartella della copia sul tuo PC | `CLAUDE.md`, che importa `AGENTS.md` | dopo un `git pull` | sì, con commit e push da te |
| Routine in cloud di Claude Code | copia dal repository GitHub a ogni esecuzione | `CLAUDE.md` | sempre | sì, commit o pull request |
| Progetto Claude su claude.ai | file scelti con il connettore GitHub | `AGENTS.md` incollato nelle istruzioni del progetto | quando risincronizzi | no |
| Altri agenti (Codex, Cursor…) | cartella locale o repository GitHub | `AGENTS.md`, che molti leggono da soli | dipende dall'agente | dipende dall'agente |

### Claude Code sul tuo PC

1. Apri la cartella della copia privata (quella del passo 1) in Claude Code.
2. Prima di chiedere qualcosa aggiorna i dati: `git pull`. Il workflow fa un commit ogni ora in cui
   cambia qualcosa.
3. Chiedi, per esempio, "quali sono gli immobili migliori di questa settimana?", "scrivi il dossier
   di idealista:12345678" o "da ora il balcone è obbligatorio" (per i criteri l'agente prepara una
   pull request con l'effetto misurato, non li cambia da solo).
4. Le modifiche dell'agente (dossier, bozze, report) restano sul tuo PC finché non fai `git push`.

### Routine in cloud di Claude Code

Girano anche a PC spento, su una copia fresca del repository a ogni esecuzione. I prompt sono in
[routine/](../routine/README.md).

1. **Accesso al repository privato:** collega il tuo account GitHub a Claude Code sul web e
   installa l'app GitHub di Claude dando accesso alla **copia privata** (basta quella). Senza, la
   routine non vede il repository o non può fare push.
2. **Crea le routine** dall'app web di Claude Code, oppure con `/schedule` in una sessione aperta
   sulla copia privata:
   - "Esegui le istruzioni di `routine/giornaliera.md` e fai push su `main`", alle 07:00, 13:00 e
     19:00;
   - "Esegui le istruzioni di `routine/settimanale.md` e fai push su `main`", la domenica.

   Controlla nell'app quante esecuzioni al giorno permette il tuo piano.
3. **Dove scrive:** di norma Claude Code fa push su un branch `claude/…`, a meno che il prompt non ne
   indichi un altro. Per questo è consigliato chiedere il push su `main`: dossier e report arrivano
   subito e `notify.yml` ti manda il riassunto su Telegram. Non funziona se su GitHub una protezione
   del branch `main` lo impedisce. Se preferisci un branch, togli "e fai push su `main`": la routine
   apre una pull request (lo prevede `AGENTS.md`) e il riassunto arriva quando la unisci. Dopo la
   prima esecuzione controlla i commit e i branch della copia. Le proposte sui criteri restano pull
   request in ogni caso.
4. **Segreti:** la routine non conosce i segreti di Gmail né di Telegram, e non le servono: legge i
   file che `sync.yml` ha già scritto.

### Progetto Claude su claude.ai

Serve per fare domande sui dati e preparare bozze insieme, non per le esecuzioni pianificate: non
gira da solo e non fa commit.

1. Crea un progetto e, nelle conoscenze del progetto, aggiungi da GitHub la copia privata.
2. Scegli solo i file utili, perché lo spazio del progetto è limitato: `AGENTS.md`, `config/`,
   `decisioni.yaml`, `data/indice.json`, `data/punteggi.json`, `dossier/` e `report/`. Le schede
   in `data/immobili/` aggiungile solo per gli immobili che vuoi approfondire: con molti immobili
   superano lo spazio disponibile.
3. Nelle istruzioni del progetto incolla il contenuto di `AGENTS.md`, oppure scrivi "Segui
   `AGENTS.md`".
4. I file non si aggiornano da soli: risincronizzali da GitHub quando vuoi i dati nuovi. Dossier e
   bozze scritti nella chat li copi tu nel repository, se vuoi tenerli.

### Altri agenti

Qualunque agente che legge una cartella o un repository GitHub può usare la copia privata:
`AGENTS.md` è scritto apposta per questo, e molti agenti (per esempio Codex e Cursor) lo leggono
da soli. Se l'agente deve fare commit, dagli accesso in scrittura solo alla copia privata.
Valgono le stesse regole: scrive solo in `dossier/`, `bozze/`, `report/` (e in `decisioni.yaml`
quando glielo chiedi), non tocca `data/` né il codice.

### Verifica

Chiedi all'agente: "Quanti immobili online ci sono, quando è arrivata l'ultima email di ogni
portale e quali sono i tre con il punteggio più alto?". Deve rispondere usando `generato_il` e
`fonti` di `data/indice.json` e i primi immobili di `data/punteggi.json`. Se dice che `data/` è
vuota, gli hai dato il repository pubblico o una copia senza il primo giro (passo 6).

L'agente scrive solo testo (`dossier/`, `bozze/`, `report/`). Non invia messaggi a nessuno: le
bozze per le agenzie le mandi tu.

## 8. Telegram (facoltativo)

1. Su Telegram scrivi a **@BotFather**, comando `/newbot`, e metti il token nel `.env` come
   `TELEGRAM_BOT_TOKEN=...`.
2. Manda un messaggio qualsiasi al tuo bot, poi:
   ```powershell
   uv run agente-casa telegram-prova
   ```
   Trova la tua chat, la salva nel `.env` e ti manda un messaggio di prova.
3. Aggiungi `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID` ai segreti della copia privata.
   Il token del bot va usato da **un solo repository**: chi legge i comandi per primo li toglie
   agli altri. Non usarlo in un'altra copia e non lanciare `agente-casa comandi` in locale con lo
   stesso token (`telegram-prova` invece non toglie nulla).
4. Facoltativo: per l'icona del bot scrivi `/setuserpic` a **@BotFather**, scegli il bot e manda
   [`docs/img/logo-telegram.png`](img/logo-telegram.png) come foto.

Ricevi gli immobili sopra la soglia `notifica` di `criteri.yaml` (una volta per immobile e prezzo;
al primo giro un solo riepilogo) e il riassunto dei dossier dell'agente, a ogni giro della
routine, e del report, una volta al giorno (al primo giro con novità). Arrivano
solo gli immobili delle tue ricerche: i suggerimenti che i portali aggiungono fuori dai filtri
("Raccomandazione", "Consiglio") non si notificano, e l'agente li elenca a parte nei report. Le notifiche e i
messaggi dei dossier hanno i pulsanti 👍 Interessa e 👎 Scarta e, per Idealista, Casa.it e Wikicasa, "Apri su
<portale>" con il link all'annuncio; al bot puoi scrivere `/scarta <id> [motivo]`,
`/interessa <id>`, `/davisitare <id>`, `/contattato <id>`, `/visitato <id>`, `/nota <id> <testo>` e
`/aiuto`. Il modo più rapido è **rispondere al messaggio** dell'immobile (sul telefono, scorrilo
verso sinistra): 👍, 👎 seguito dal motivo se vuoi, `/visitato` o un altro comando senza id, o un
testo qualsiasi, che diventa una nota: l'ultima riga di ogni avviso e di ogni dossier lo ricorda.
Un tocco su 👍 o 👎 copia il comando completo (`/scarta <id>`): incollalo nella chat e invialo. I
comandi si leggono a ogni giro e il bot conferma con un messaggio silenzioso. L'agente li riporta in `decisioni.yaml`. Il bot
accetta comandi solo dalla tua chat.

La prima riga di ogni messaggio dice cos'è, e il suo hashtag mostra con un tocco solo i messaggi
di quel tipo:

| Messaggio | Prima riga | Suono |
|-----------|-----------|-------|
| avviso di un immobile | 🏠 Nuovo, 📉 Ribasso, 🔁 Nuovo prezzo o ⚖️ Asta, il pallino 🟢 / 🟡 / ⚪ e il punteggio, `#avviso` | sì (non di notte) |
| dossier | 📄 Dossier e il titolo, `#dossier` | sì |
| report | 📊 Report, o 📅 Report settimanale, e il titolo, `#report` | no |
| servizio (primo giro, altri immobili oltre i 10 per giro, prova) | ⚙️, `#sistema` | no |
| conferma di un comando | ✅, 👍 o 👎 con l'id | no |

**Link per Immobiliare.it (facoltativo).** Le sue email hanno solo un link di tracciamento personale,
quindi di norma il pulsante "Apri su" manca. Per averlo aggiungi a `config/criteri.yaml`:

```yaml
notifiche:
  link_email: true
```

(se `notifiche:` c'è già, aggiungi solo la seconda riga). Il link passa dai server di Telegram e resta
nella tua chat, ma non finisce in `data/`. Non inoltrare quei messaggi: il link è personale.
C'è solo per gli annunci nelle email degli ultimi 7 giorni, non nei dossier, e può scadere. Gli
immobili già notificati non tornano solo perché attivi l'opzione.

## 9. Aggiornamenti

Prima di aggiornare leggi il [CHANGELOG](../CHANGELOG.md): per ogni versione nuova la sezione
**Da fare nella tua copia** dice se devi cambiare criteri, segreti o workflow. Poi, nella copia
privata:

```powershell
git pull upstream main
uv sync
git push
```

Non ci sono conflitti con i tuoi file, perché il repository pubblico non contiene `data/`,
`dossier/`, `bozze/`, `report/`, `config/*.yaml`, `config/preferenze.md` né `decisioni.yaml`.

## 10. Problemi frequenti

| Sintomo | Causa e soluzione |
|---------|-------------------|
| "Errore 403: access_denied" al consenso Google | l'account dedicato non è tra gli utenti di prova (passo 4.3) |
| Il workflow fallisce con "refresh token scaduto o revocato" | app OAuth ancora in "Testing" (scade dopo 7 giorni) o permesso revocato: pubblica l'app (4.5), rifai `gmail-token` e aggiorna il segreto `GOOGLE_REFRESH_TOKEN` |
| Nel riepilogo di `sync.yml` c'è "Telegram: N aggiornamenti (da X a Y) persi" | di solito sono pulsanti classici o ricerche inline dei messaggi vecchi, che Telegram tiene solo pochi minuti: nulla da fare, un comando scritto non si perde così. Se manca un comando che hai scritto, il token del bot è usato altrove (un'altra copia, una prova locale di `agente-casa comandi`): ridallo. Togli il token dall'altro posto o rigeneralo da @BotFather e aggiorna il segreto `TELEGRAM_BOT_TOKEN` |
| I giri di `sync` partono in ritardo o ne manca qualcuno | il cron di GitHub non è puntuale: usa cron-job.org (passo 6) |
| I report ci sono ma su Telegram non arriva il riassunto, o le stesse novità tornano a ogni giro | la routine scrive su un branch non unito: unisci le pull request aperte e aggiungi "e fai push su `main`" al prompt (passo 7). Se il push viene rifiutato, controlla le protezioni di `main` su GitHub e i permessi dell'app di Claude |
| `punteggio` dice "soglie irraggiungibili" o "nessun immobile arriva a" | le soglie sono troppo alte per i dati delle email: tarale (passo 6) |
| cron-job.org riceve 401, 403 o 404 | 401: token scaduto, revocato o copiato male; 403 o 404: il token non ha Actions in scrittura sulla copia privata, o l'URL è sbagliato |
| cron-job.org riceve 422 | corpo della richiesta sbagliato: dev'essere `{"ref": "main"}`, con un branch che esiste |
| `sync` risulta "saltato" | il repository è pubblico: deve essere privato |
| `sync` finisce subito con "Segreti Gmail non configurati" | mancano i tre segreti (passo 6.1) |
| "etichetta 'casa/avvisi' non trovata" | il nome dell'etichetta in Gmail è diverso |
| Nessun annuncio, ma le email arrivano | gli avvisi finiscono in `casa/sistema`: il mittente non è uno di quelli supportati, o l'email è stata inoltrata a mano |
| `ci` fallisce con "il repository è pubblico ma contiene dati di una ricerca" | hai committato dati nel repository pubblico invece che nella copia privata: toglili, e se erano dati veri valuta di riscrivere la cronologia |
| `punteggio` dice "criteri non validi" | il messaggio indica la riga e i campi ammessi; `uv run agente-casa punteggio --controlla` |
| Le notifiche non arrivano | mancano i segreti Telegram, o non c'è nessun immobile sopra la soglia `notifica`; prova con `uv run agente-casa notifica --prova` |

## 11. Limiti attuali

- Portali: solo Immobiliare.it, Idealista, Casa.it e Wikicasa. Di Casa.it si leggono solo gli avvisi
  di nuovi annunci e i riepiloghi giornalieri, di Wikicasa solo i nuovi annunci: gli altri tipi (per
  esempio i ribassi) diventano eventi `errore`, finché non c'è un esempio da cui scrivere il parser.
- Un'email che il parser non legge si riprova a ogni giro per 7 giorni (`data/email_errori.txt`):
  una correzione del parser arrivata dopo la recupera solo con un avvio manuale di `sync.yml` con
  "rileggi tutte le email".
- Gli annunci di Immobiliare.it non hanno il link: le email contengono solo un link di
  tracciamento personale, che non si conserva (nelle notifiche Telegram è facoltativo,
  passo 8).
- Classe energetica, spese condominiali e spesso il piano mancano nelle email: restano
  `da_verificare` e pesano sul punteggio `massimo`.
- Aste: offerta minima e termine per le offerte mancano quasi sempre nelle email.
- Nessuna distanza dal lavoro: le email non hanno le coordinate.
- Il workflow legge Gmail in sola lettura (`gmail.readonly`) e non applica etichette: riconosce
  da solo le email già elaborate.
- I comandi da Telegram si leggono al giro successivo: circa un'ora al massimo se i giri sono
  regolari, anche molte ore se il cron di GitHub ritarda. Telegram li conserva per 24 ore: oltre
  si perdono. Per questo 👍 / 👎 copiano un comando da inviare invece di registrare il tocco, che
  Telegram tiene solo pochi minuti.
