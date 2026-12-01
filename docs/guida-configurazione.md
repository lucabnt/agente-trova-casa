# Guida alla configurazione

Questa guida porta da zero a un agente che segue la tua ricerca della casa: avvisi dei portali in
un Gmail dedicato, un workflow orario su GitHub che ne ricava dati e punteggi, e un agente (Claude
Code o un altro) che li legge e scrive dossier e bozze. Tempo: circa un'ora, quasi tutta per
Google Cloud.

Le decisioni dietro queste scelte sono nel [registro delle decisioni](09-decisioni.md).

## 0. Cosa ti serve

| Cosa | Perché | Costo |
|------|--------|-------|
| Un account GitHub | la tua copia privata del repository e il workflow orario (GitHub Actions) | gratis: 2.000 minuti al mese sui repository privati, ne servono circa 720-1.000 |
| Un account Gmail **dedicato** | riceve solo gli avvisi dei portali; non usare la tua casella personale | gratis |
| Un progetto Google Cloud | il permesso per leggere quel Gmail | gratis, senza carta di credito |
| [git](https://git-scm.com/) e [uv](https://docs.astral.sh/uv/getting-started/installation/) | per preparare la copia e le credenziali sul tuo PC; uv installa da solo Python 3.12 | gratis |
| Un agente | Claude Code (per le routine pianificate serve un piano a pagamento) o un altro agente che legge un repository | a seconda dell'agente |
| Telegram, facoltativo | notifiche e comandi dal telefono | gratis |

Portali supportati oggi: **Immobiliare.it**, **Idealista** e **Casa.it** (solo nuovi annunci). Gli avvisi degli altri portali
arrivano nell'etichetta `casa/sistema` e non vengono letti.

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
   un'etichetta `avvisi` dentro `casa`). Puoi creare anche `casa/elaborata` e `casa/errore`:
   sono previste, ma il workflow per ora non le applica.
3. Crea i due filtri descritti in [config/gmail_filters.yaml](../config/gmail_filters.yaml)
   (Impostazioni → Filtri e indirizzi bloccati → Crea un nuovo filtro):
   - **avvisi:** nel campo **Contiene le parole** (non in "Da")
     `from:(noreply@notifiche.immobiliare.it OR nonrispondere@idealista.it OR noreply@casa.it) -subject:"codice di verifica"`,
     poi "Salta la Posta in arrivo", "Applica l'etichetta: casa/avvisi", "Non inviare mai a Spam";
   - **altre email dei portali:** nel campo **Contiene le parole** (non in "Da")
     `from:(immobiliare.it OR idealista.it OR idealista.com OR casa.it OR subito.it OR wikicasa.it) -from:(noreply@notifiche.immobiliare.it OR nonrispondere@idealista.it OR noreply@casa.it)`,
     poi "Salta la Posta in arrivo", "Applica l'etichetta: casa/sistema", "Non inviare mai a Spam".

   I codici di accesso di Casa.it (accesso senza password) arrivano dallo stesso mittente degli
   avvisi: così restano in Posta in arrivo. Valgono 10 minuti e non vanno elaborati.
4. Se ricevi già gli avvisi sulla casella personale, usa l'**inoltro automatico** di Gmail verso
   l'account dedicato: conserva il mittente originale. L'inoltro a mano di una singola email no, e
   quell'email non verrebbe riconosciuta.

## 3. Avvisi sui portali

Registrati su Immobiliare.it, Idealista e Casa.it con l'indirizzo dedicato e salva le tue ricerche con un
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
   Si apre il browser: accedi con l'**account dedicato** e accetta. Le credenziali finiscono in
   `.env`, ignorato da git; il comando non le stampa.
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
4. Da qui il workflow gira da solo ogni ora (al minuto 5) sulle email degli ultimi 7 giorni, e
   ricalcola i punteggi a ogni commit sui criteri. Rielaborare le stesse email non cambia nulla.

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
   - "Esegui le istruzioni di `routine/giornaliera.md`", alle 07:00, 13:00 e 19:00;
   - "Esegui le istruzioni di `routine/settimanale.md`", la domenica.

   Controlla nell'app quante esecuzioni al giorno permette il tuo piano.
3. **Dove scrive:** se la routine può fare push su `main`, i dossier arrivano subito e
   `notify.yml` ti manda il riassunto su Telegram. Se lavora su un branch, apre una pull request
   (lo prevede `AGENTS.md`): il riassunto arriva quando la unisci. Puoi verificarlo dopo la prima
   esecuzione, guardando i commit o le pull request della copia.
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
4. Facoltativo: per l'icona del bot scrivi `/setuserpic` a **@BotFather**, scegli il bot e manda
   [`docs/img/logo-telegram.png`](img/logo-telegram.png) come foto.

Ricevi gli immobili sopra la soglia `notifica` di `criteri.yaml` (una volta per immobile e prezzo;
al primo giro un solo riepilogo) e il riassunto dei dossier e dei report dell'agente. Arrivano
solo gli immobili delle tue ricerche: i suggerimenti che i portali aggiungono fuori dai filtri
("Raccomandazione", "Consiglio") non si notificano, e l'agente li elenca a parte nei report. Ogni notifica
ha i pulsanti 👍 Interessa e 👎 Scarta; al bot puoi scrivere `/scarta <id> [motivo]`,
`/interessa <id>`, `/davisitare <id>`, `/contattato <id>`, `/visitato <id>`, `/nota <id> <testo>` e
`/aiuto`. I comandi si leggono a ogni giro orario; l'agente li riporta in `decisioni.yaml`. Il bot
accetta comandi solo dalla tua chat.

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
| `sync` risulta "saltato" | il repository è pubblico: deve essere privato |
| `sync` finisce subito con "Segreti Gmail non configurati" | mancano i tre segreti (passo 6.1) |
| "etichetta 'casa/avvisi' non trovata" | il nome dell'etichetta in Gmail è diverso |
| Nessun annuncio, ma le email arrivano | gli avvisi finiscono in `casa/sistema`: il mittente non è uno di quelli supportati, o l'email è stata inoltrata a mano |
| `ci` fallisce con "il repository è pubblico ma contiene dati di una ricerca" | hai committato dati nel repository pubblico invece che nella copia privata: toglili, e se erano dati veri valuta di riscrivere la cronologia |
| `punteggio` dice "criteri non validi" | il messaggio indica la riga e i campi ammessi; `uv run agente-casa punteggio --controlla` |
| Le notifiche non arrivano | mancano i segreti Telegram, o non c'è nessun immobile sopra la soglia `notifica`; prova con `uv run agente-casa notifica --prova` |

## 11. Limiti attuali

- Portali: solo Immobiliare.it, Idealista e Casa.it. Di Casa.it si leggono solo gli avvisi di
  nuovi annunci: gli altri tipi (per esempio i ribassi) diventano eventi `errore`, finché non c'è
  un esempio da cui scrivere il parser.
- Gli annunci di Immobiliare.it non hanno il link: le email contengono solo un link di
  tracciamento personale, che non si conserva.
- Classe energetica, spese condominiali e spesso il piano mancano nelle email: restano
  `da_verificare` e pesano sul punteggio `massimo`.
- Aste: offerta minima e termine per le offerte mancano quasi sempre nelle email.
- Nessuna distanza dal lavoro: le email non hanno le coordinate.
- Le etichette `casa/elaborata` e `casa/errore` non vengono ancora applicate: il workflow
  riconosce da solo le email già elaborate.
- I comandi da Telegram hanno un ritardo fino a un'ora.
