# 9. Registro delle decisioni

Questo documento raccoglie le decisioni prese dopo la prima stesura (doc 1-8). **Dove c'è conflitto, vale quanto scritto qui.** I documenti precedenti restano come contesto; le sezioni superate hanno un rimando a questa pagina.

Ultimo aggiornamento: 1/12/2026.

## Sintesi

| # | Decisione | Sostituisce |
|---|-----------|-------------|
| D1 | Le email di avviso restano la fonte primaria | conferma |
| D2 | GitHub come "server": workflow su GitHub Actions e dati in un repository privato (pubblico da copiare in privato, D12) | Cloud Scheduler + Cloud Run (doc 2 §2.5, doc 8 §8.2) |
| D3 | L'LLM è Claude Code con il piano Pro: agente operatore e routine pianificate. Nessuna chiave API nelle automazioni | Agent SDK nel job orario (doc 2, 6, 8) |
| D4 | I dati stanno in file versionati nel repository, separati per chi li scrive | Google Sheet come archivio (doc 2 §2.4) |
| D5 | Telegram senza server: notifiche dal workflow, comandi letti al giro successivo | bot con webhook su Cloud Run (doc 8 §8.5) |
| D6 | L'account Gmail dedicato è solo in ingresso: niente bozze né invii da Gmail | "Invia richiesta" da Gmail (RF-25, doc 8 §8.5) |
| D7 | Estrazione con parser deterministici per portale, testati su esempi reali; niente LLM nei workflow | parser di riserva con LLM nel job (doc 2 §2.2) |
| D8 | Arricchimento dalla pagina dell'annuncio solo "se riesce"; i dati mancanti restano `da_verificare` | conferma, con un limite in più |
| D9 | Si parte con Immobiliare.it e Idealista | ordine dei parser (doc 6, fase 1 e 4) |
| D10 | Costo obiettivo: 0 € oltre al piano Pro | stima di costo (doc 6) |
| D11 | Le aste si tengono, come categoria separata con criteri propri | criterio `non_contiene: asta` dell'esempio (doc 5) |
| D12 | Un repository pubblico, che ogni utente copia in privato e dà al proprio agente come contesto | repository privato unico di D2 |
| D13 | Punteggio solo a regole, nel workflow; i criteri morbidi diventano domande per l'agente | criteri morbidi valutati dall'LLM nel punteggio (doc 5 §5.1) |
| D14 | Notifiche Telegram facoltative, solo alla chat dell'utente, una per immobile e prezzo; i comandi da Telegram dopo | pulsanti di azione letti da `sync.yml` (D5) |
| D15 | Comandi da Telegram in `data/comandi.jsonl`; l'agente li riporta in `decisioni.yaml` | aggiornamento dello stato da Telegram (D5, D6) |
| D16 | I suggerimenti dei portali fuori dai filtri restano a parte: segnati, in fondo ai punteggi, senza notifiche | suggerimenti trattati come novità della ricerca |
| D17 | Segnali: domande per l'agente che il codice fa scattare con condizioni deterministiche; il giudizio sulle anomalie resta all'agente | precisa D13 |

## D1. Fonte primaria: le email di avviso

Confermato quanto scritto nel README: l'agente non scansiona i portali e non fa login. Legge le email di avviso arrivate all'account dedicato e, al massimo, apre una volta la pagina pubblica di un annuncio.

Le prime email reali (archivio di 1.906 avvisi tra ottobre 2025 e novembre 2026) confermano che l'email contiene già i dati principali: titolo con indirizzo, prezzo, superficie, locali e, per Idealista, piano e ascensore. Dettagli in [doc 10](10-formato-email-avvisi.md).

## D2. GitHub come server

Lo schema è preso da [section-11](https://github.com/CrankAddict/section-11), un progetto per l'allenamento in cui un workflow sincronizza i dati in file JSON puliti e gli agenti leggono il repository come contesto.

```
Portali ─avvisi─▶ Gmail dedicato (casa/avvisi)
                     │
        GitHub Actions, ogni ora (sync.yml)
        legge → estrae → doppioni → comandi Telegram → punteggio a regole → commit di data/
                     │                         └─▶ Telegram: annunci top a regole
                     ▼
            Repository privato (fonte unica dei dati)
                     │
   Routine di Claude Code (Pro): 07:00, 13:00, 19:00 + domenica
   legge data/ → indaga → scrive dossier/ bozze/ report/ → commit
                     │
        notify.yml (al push su dossier/ e report/) ─▶ Telegram
```

**Workflow in uso:**

| Workflow | Trigger | Compito |
|----------|---------|---------|
| `sync.yml` | cron `5 * * * *` (UTC), push su `config/criteri.yaml` o `config/criteri-aste.yaml`, avvio manuale (con "rileggi tutte le email") o da cron-job.org, facoltativo, con lo stesso `workflow_dispatch` | Gmail (email degli ultimi 7 giorni) → estrazione → doppioni → comandi Telegram (D15) → punteggio a regole (D13) → notifiche Telegram (D14) → commit di `data/` solo se cambia qualcosa. Gira solo nella copia privata (D12) |
| `notify.yml` | push su `dossier/**.md` o `report/**.md` | invio su Telegram di titolo e "In breve" dei dossier, con 👍 / 👎 e i pulsanti verso gli annunci, e dei report nuovi, una volta al giorno (D14, D15) |
| `ci.yml` | pull request e push su `main` (esclusi i commit di dati) | ruff, test dei parser sugli esempi, schemi JSON aggiornati; nel repository pubblico il blocco dei dati personali (D12) |

Rispetto al disegno iniziale: il ricalcolo dopo una modifica dei criteri è nel trigger di
`sync.yml`, non in un `rescore.yml` a parte; il controllo settimanale delle fonti (`health.yml`)
non esiste come workflow e lo fa la routine settimanale (`routine/settimanale.md`), con
`agente-casa copertura` per la copertura dei campi. `sync.yml` per ora **non applica etichette** in
Gmail: le email già elaborate si riconoscono dall'impronta del Message-ID in
`data/email_elaborate.txt`. Un'email che il parser non legge (errore e nessun annuncio) va invece in
`data/email_errori.txt` e si riprova a ogni giro, finché è tra le email degli ultimi 7 giorni.

**Perché:** costo zero, tutto versionato, un solo posto da guardare, e gli agenti (Claude Code, Claude Project con connettore GitHub) leggono il repository direttamente.

**Cosa si accetta:**
- il cron di GitHub può ritardare di ore o saltare dei giri (in una copia reale, tra il 28/11 e l'1/12/2026, fino a 14 ore tra due commit di `sync.yml`; la causa non è verificata in Actions, e un giro senza novità non fa commit): il giro successivo recupera tutto, perché rilegge le email degli ultimi 7 giorni e salta quelle già elaborate (`data/email_elaborate.txt`);
- per una cadenza regolare (1/12/2026) cron-job.org può avviare `sync.yml` con `workflow_dispatch` ([guida, passo 6](guida-configurazione.md#cadenza-regolare-con-cron-joborg-facoltativo)). È facoltativo, non tocca i dati e il cron di GitHub resta come riserva. In cambio un token GitHub, limitato ad Actions sulla copia privata, sta su un servizio esterno. I giri non si sovrappongono (`concurrency`) e quello in coda parte dall'ultimo commit del branch;
- ritardo dell'avviso top: fino a circa un'ora dall'email se i giri sono regolari (con il solo cron di GitHub anche molte ore), invece dei 75 minuti con dossier del disegno precedente;
- il repository **deve essere privato**: sui repository privati GitHub Actions ha 2.000 minuti gratis al mese, e ne servono circa 720-1.000 (fino al doppio con cron-job.org e il cron di GitHub insieme).

## D3. LLM: Claude Code con il piano Pro

- **Il piano Pro non può alimentare un job su server.** Le regole di Anthropic chiedono una chiave API della Console per i servizi costruiti con l'Agent SDK e vietano di conservare su server i token di sessione di Claude.ai. Il Pro non include crediti API.
- **Il Pro copre invece:**
  - lo sviluppo del progetto con Claude Code;
  - l'agente operatore (criteri, domande sui dati, bozze);
  - Claude in Chrome per salvare le ricerche sui portali;
  - le **routine pianificate in cloud di Claude Code**, fino a 5 esecuzioni al giorno (limite da ricontrollare nell'app).
- **Uso previsto delle routine:**
  - 07:00, 13:00 e 19:00: indagine sugli annunci promettenti, dossier, bozze, riepilogo;
  - domenica: report di mercato e proposte sui criteri;
  - se trovano errori di parsing, aprono una PR con la correzione e il nuovo esempio di test.
- **Il punteggio a regole resta nel workflow:** deterministico, senza LLM.
- **Facoltativo, più avanti:** una chiave API con un piccolo credito (solo Haiku, 2-4 $/mese stimati) per il dossier immediato o "Approfondisci" in tempo reale. Non serve per partire.

## D4. Dati in file, separati per autore

| Percorso | Chi scrive | Formato |
|----------|-----------|---------|
| `data/immobili/<id>.json` | workflow | un file per immobile: dati, inserzioni sui portali, prezzi, provenienza di ogni campo |
| `data/indice.json` | workflow | elenco compatto degli immobili con almeno un'inserzione online, con `generato_il` e stato delle fonti |
| `data/storico_prezzi.csv` | workflow | solo aggiunte |
| `data/eventi/AAAA-MM/AAAA-MM-GG.jsonl` | workflow | `nuovo`, `nuova_inserzione`, `ribasso`, `variazione_prezzo`, `nuovo_tentativo`, `non_online`, `riattivato`, `nuove_foto`, `errore` (giorno in UTC) |
| `data/email_elaborate.txt` | workflow | impronte delle email già elaborate: rielaborare non cambia nulla |
| `data/email_errori.txt` | workflow | impronte delle email che il parser non ha letto: si riprovano a ogni giro e passano tra le elaborate quando il parser le legge |
| `data/punteggi.json` | workflow | punteggio a regole (D13) |
| `data/notifiche.jsonl`, `data/comandi.jsonl`, `data/telegram.json` | workflow | registro delle notifiche, comandi da Telegram e ultimo `update_id` letto (D14, D15) |
| `dossier/<id>.md`, `bozze/<id>.md`, `report/` | agente | Markdown |
| `decisioni.yaml` | utente (o l'agente su richiesta) | stato e note: il workflow non lo tocca mai (sostituisce RF-17) |
| `config/*.yaml` | utente; l'agente propone modifiche tramite PR | YAML validato con JSON Schema |

**Convenzioni:**
- date in ISO 8601 con fuso orario;
- prezzi in euro, come interi;
- ID canonico `<portale>:<id_annuncio>`;
- ogni campo registra la sua provenienza (`email`, `pagina`, `agente`).

**Non si committano:** l'HTML grezzo delle email, gli archivi `.mbox`/`.eml` non ripuliti, token e link personali. Gli esempi di test passano prima dal sanificatore.

Il Google Sheet diventa facoltativo, al massimo come vista in sola lettura.

## D5. Telegram senza server

Dettagli in vigore in D14 (notifiche facoltative, registro, primo giro, silenzio notturno).

- **Notifiche:** il workflow chiama `sendMessage`.
- **Pulsanti con link** (apri annuncio, apri dossier su GitHub): funzionano senza backend.
- **Pulsanti di azione e comandi** (👍, 👎, `/scarta <id>`, `/contattato <id>`): li legge `sync.yml` al giro successivo, con `getUpdates`. Telegram conserva gli aggiornamenti per 24 ore, quindi il ritardo è di circa un'ora se i giri sono regolari, di più se il cron di GitHub ritarda; oltre le 24 ore i comandi si perdono.
- **Token del bot:** sta solo nei segreti di GitHub. Le routine di Claude non lo conoscono: scrivono file, e `notify.yml` li invia.

## D6. Gmail dedicato solo in ingresso

L'account dedicato riceve gli avvisi e basta: **non si usa per contattare le agenzie**.

- L'agente scrive la bozza in `bozze/<id>.md`.
- Telegram mostra il testo in un blocco che si copia con un tocco, con il pulsante "Apri annuncio" verso il modulo di contatto del portale.
- Il contatto parte dai tuoi canali personali.

**Conseguenze:**
- RF-25 cambia: niente invio da Gmail.
- RF-29 (riassunto delle risposte delle agenzie) esce dall'ambito. Lo stato si aggiorna con un comando Telegram o in `decisioni.yaml`.
- Il permesso OAuth `gmail.send` non serve più. Dalla 0.2.0 `gmail-token` chiede solo `gmail.readonly` (prima `gmail.modify`): il codice fa solo richieste GET e le email già elaborate si riconoscono dai dati in `data/`, quindi le etichette `casa/elaborata` e `casa/errore` non servono. Chi ottenesse il token non può spostare, etichettare né cestinare email. I token vecchi con `gmail.modify` continuano a funzionare, perché il rinnovo non chiede un permesso preciso.

## D7. Estrazione: parser deterministici e test su esempi reali

1. Un parser per portale, basato sui marcatori stabili del template (vedi [doc 10](10-formato-email-avvisi.md)).
2. Normalizzatori comuni per i formati italiani (prezzi, m², locali, piano), con test unitari.
3. Test "golden": ogni esempio ripulito in `tests/fixtures/<portale>/` ha il suo `*.expected.json`. La CI blocca qualsiasi modifica che rompe un portale.
4. Niente LLM nei workflow. Un'email che il parser non gestisce diventa un evento `errore` in `data/eventi/`, con portale e motivo; l'email non conta come elaborata (resta in `data/email_errori.txt`) e si riprova a ogni giro senza un nuovo evento, così la correzione del parser la recupera se arriva entro 7 giorni dall'email, e dopo serve un avvio manuale di `sync.yml` con "rileggi tutte le email"; la routine lo segnala nel riepilogo e può proporre la correzione con una PR e un nuovo esempio di test. In Gmail non si applicano etichette: il permesso è in sola lettura (D6).
5. Sorveglianza: il report settimanale mostra la copertura di ogni campo per portale, per scoprire i cambi di formato che non fanno fallire il parser. Idealista l'ha già fatto, a giugno 2026.

## D8. Arricchimento dalla pagina dell'annuncio

Workflow e routine girano su IP di datacenter, che i portali bloccano più facilmente (Idealista quasi certamente).

- L'arricchimento è un tentativo: una sola richiesta per annuncio, nessun nuovo tentativo su 403/CAPTCHA.
- I campi mancanti (classe energetica, spese, piano su Immobiliare.it) restano `da_verificare` e diventano domande nella bozza per l'agenzia.

## D9. Ordine dei portali

Si parte da **Immobiliare.it** e **Idealista**, per cui c'è già un archivio di esempi. Casa.it si è aggiunto il 1/12/2026, per ora per i nuovi annunci e i riepiloghi giornalieri ([doc 10, §10.7](10-formato-email-avvisi.md#107-casait)). Lo stesso giorno si è aggiunto Wikicasa, per ora per i nuovi annunci ([doc 10, §10.8](10-formato-email-avvisi.md#108-wikicasa)). Subito si aggiunge quando ci saranno i suoi esempi.

## D10. Costi

| Voce | Costo/mese |
|------|-----------|
| GitHub (repository privato, ~1.000 minuti di Actions) | 0 € |
| Gmail, Telegram | 0 € |
| Claude: piano Pro già attivo | 0 € in più |
| Chiave API facoltativa (solo Haiku) | 2-4 $ |

Le stime con l'API, fatte per il disegno su Cloud Run, restano un riferimento:
- circa 64 $/mese con Sonnet ovunque;
- circa 8-9 $/mese con Haiku per il lavoro di massa e Sonnet solo per i giudizi finali.

## D11. Aste: categoria separata

Nell'archivio le aste sono una parte grande degli avvisi:
- su Immobiliare.it, 265 annunci su 518;
- su Idealista, 576 annunci distinti su 2.042.

Non si scartano, ma si trattano a parte, perché contano dati diversi (data, offerta minima, stato di occupazione) e i rischi sono diversi.

**Riconoscimento** (dettagli in [doc 10](10-formato-email-avvisi.md)):
- Immobiliare.it: "all'asta" nel titolo, oppure prezzo "Da €";
- Idealista: "Da <prezzo> €" con il testo "Vendita all'asta" e il blocco `<!-- Subasta -->`;
- descrizione: parole come "tribunale", "RGE", "lotto", "pre-asta".

Ogni immobile ha il campo `categoria: mercato | asta`.

**Dati in più per le aste:**

| Campo | Fonte |
|-------|-------|
| `prezzo_base` | email ("Da …") |
| `offerta_minima` | avviso di vendita (di solito il 75% della base: va letta, non calcolata) |
| `data_asta`, `termine_offerte` | descrizione dell'annuncio (a volte "Asta del gg/mm/aaaa"), avviso di vendita |
| `tribunale`, `procedura` (es. `BS-EI-126-2025`), `lotto` | descrizione, avviso di vendita |
| `occupazione` (libero / occupato / da verificare) | perizia |
| `tentativo` e basi d'asta precedenti | storico degli avvisi |
| `link_avviso`, `link_perizia` | sito della vendita |

**Fonti per i dati delle aste:**
- Le vendite giudiziarie si pubblicano sul **Portale delle Vendite Pubbliche** (pvp.giustizia.it) e sui siti di pubblicità autorizzati.
- Per il Tribunale di Valdora gli avvisi stanno su astegiudiziarie.it, con nomi di file del tipo `Avviso-VD-EI-<numero>-<anno>-DV<aaaammgg>`: tribunale, tipo di procedura (EI = esecuzione immobiliare, LC/LG = liquidazioni), numero e anno, data della vendita.
- In fase 0 si verifica se PVP o astegiudiziarie.it offrono **avvisi via email** su una zona. Se sì, diventano un portale come gli altri. Se no, si usano solo per leggere avviso e perizia dei lotti già arrivati dai portali, una pagina alla volta e senza scansioni (D1).

**Doppioni:** molte agenzie "pre-asta" o di consulenza ripubblicano lo stesso lotto. La chiave forte è `tribunale + procedura + lotto`; senza quella, si usano comune, m² e prezzo base. Un nuovo tentativo con la base ribassata è un **evento** dello stesso immobile, non un annuncio nuovo.

**Criteri:** profilo separato in `config/criteri-aste.yaml` (esempio in [config/criteri-aste.example.yaml](../config/criteri-aste.example.yaml)). Conta soprattutto:
- offerta minima rispetto al prezzo al m² della zona;
- giorni che mancano all'asta (servono per visita, perizia e offerta);
- occupazione;
- segnali nella perizia (difformità, spese condominiali arretrate, vincoli).

**Agente:** la routine legge la perizia (PDF) e scrive nel dossier i rischi trovati, citando la pagina. È un riassunto per orientarsi: **non è una consulenza legale**, e prima di fare un'offerta la perizia va vista con un professionista.

**Notifiche e riepilogo:**
- sezione "⚖️ Aste" separata dagli annunci di mercato;
- promemoria a 14, 7 e 2 giorni dal termine per le offerte, per le aste segnate come interessanti.

**Fuori ambito:** presentare offerte, versare cauzioni, registrarsi ai portali dei gestori delle vendite telematiche.

## D12. Un repository pubblico da copiare in privato

D2 prevedeva un solo repository privato. Resta un solo repository, sul modello di
[section-11](https://github.com/CrankAddict/section-11), ma **pubblico**: chiunque lo copia in un
repository privato e dà quella copia al proprio agente come contesto.

| | Repository pubblico | Copia privata di ogni utente |
|-|---------------------|------------------------------|
| Codice, test, schemi, `docs/` | sì | sì (aggiornati con `git pull upstream main`) |
| `AGENTS.md`, `routine/`, `config/*.example.yaml`, `decisioni.example.yaml` | sì | sì |
| `data/`, `dossier/`, `bozze/`, `report/` | solo `.gitkeep` | scritti da `sync.yml` e dall'agente |
| `config/*.yaml`, `decisioni.yaml` | no | scritti dall'utente |

- **Creazione:** clone e push in un repository privato nuovo (una fork di un repository pubblico
  non può essere privata). `agente-casa inizializza` crea `config/*.yaml` dagli esempi. I passi
  sono nella [guida alla configurazione](guida-configurazione.md).
- **Istruzioni per l'agente:** `AGENTS.md`, letto da Claude Code tramite `CLAUDE.md` e utilizzabile
  da un progetto Claude o da un altro agente. I prompt delle esecuzioni pianificate sono in
  `routine/`.
- **Esecuzioni pianificate:** le routine in cloud di Claude Code girano anche a PC spento e sono
  la scelta principale. I task pianificati dell'app desktop girano solo con il PC acceso e restano
  una riserva. Un progetto Claude su claude.ai serve per consultare i dati, non per le esecuzioni
  pianificate.

**Protezioni contro la pubblicazione dei dati:**
- `sync.yml` gira solo se il repository è privato (`github.event.repository.private`), e senza
  segreti Gmail si ferma con un avviso;
- `ci.yml`, nel repository pubblico, fallisce se trova file in `data/`, `dossier/`, `bozze/`,
  `report/`, oppure `config/*.yaml`, `decisioni.yaml` o `.env`;
- il test sulla privacy controlla anche `AGENTS.md`, `routine/` e gli esempi.

**Perché:** un utente clona un solo repository e ha tutto: codice, istruzioni e dati. Gli
aggiornamenti arrivano con un `git pull` senza conflitti, perché i file personali non esistono nel
repository pubblico.

**Cosa si accetta:** nel contesto dell'agente c'è anche il codice. `AGENTS.md` dice cosa leggere
e vieta di modificare il codice durante le routine.

## D13. Punteggio solo a regole

- **Calcolo:** `agente-casa punteggio` applica `config/criteri.yaml` (mercato) e
  `config/criteri-aste.yaml` (aste) agli immobili online e scrive `data/punteggi.json`. Gira in
  `sync.yml` a ogni giro e a ogni commit sui criteri. È deterministico e non usa nessun LLM (D7).
- **Criteri morbidi:** restano in `criteri.yaml` come domande (`nome`, `domanda`). Risponde
  l'agente, a parole, nel dossier; il punteggio non cambia. Le preferenze non misurabili stanno in
  `config/preferenze.md`, che legge solo l'agente.
- **Validazione:** i criteri hanno un modello (`src/agente_casa/criteri.py`) e uno schema
  (`schemas/criteri.schema.json`). Un campo o un tipo sconosciuto è un errore con l'elenco di quelli
  ammessi, e nella copia privata la CI controlla i criteri veri dell'utente.
- **Dati mancanti:** una regola su un dato mancante vale 0 e compare in `da_verificare`, accanto al
  punteggio `massimo` raggiungibile. L'esito dipende solo dagli obbligatori.
- **Modifiche:** l'utente modifica il file e fa commit, oppure chiede all'agente, che apre una PR
  con l'effetto misurato sui dati (quanti immobili cambiano esito).

**Perché:** D3 e D7 escludono l'LLM dai workflow, e un numero prodotto dall'LLM sarebbe un campo
strutturato scritto da un LLM (regola 3 di `CLAUDE.md`).

**Cosa si accetta:**
- la distanza dal lavoro aspetta la geocodifica degli indirizzi;
- classe energetica e spese condominiali mancano quasi sempre nelle email, quindi le regole su
  questi campi pesano sul `massimo` più che sul punteggio;
- sull'archivio di prova (1.564 immobili online) i dati delle aste (offerta minima, termine)
  mancano in quasi tutti i casi, finché non arriva l'arricchimento dalla pagina (D8).

## D14. Notifiche Telegram facoltative

Precisa D5. Le notifiche si attivano con due segreti della copia privata, `TELEGRAM_BOT_TOKEN` e
`TELEGRAM_CHAT_ID`; senza, i workflow saltano il passo senza errori.

- **Da `sync.yml`:** dopo il punteggio, `agente-casa notifica` manda gli immobili con `notifica` in
  `sopra_soglia` e non scartati. Il messaggio contiene punteggio, dati, ribasso, i motivi che hanno
  dato punti e il pulsante "Apri su <portale>" (Idealista, Casa.it e Wikicasa: per Immobiliare.it le
  email hanno solo il link di tracciamento, che non si conserva).
- **Link dell'email (facoltativo, spento):** con `notifiche.link_email: true` in `criteri.yaml` il
  pulsante per Immobiliare.it usa il link di tracciamento dell'email. `consolida --link-email` lo
  raccoglie da tutte le email lette in un file temporaneo del runner (rifiuta percorsi in `data/` o
  dentro un repository), `notifica` lo usa e `sync.yml` elimina il file. Il codice non apre mai il
  link e non lo scrive in `data/` né nei log. Vale solo per i messaggi di `sync.yml`, non per i
  dossier, e solo per gli annunci nelle email lette dal giro (7 giorni, o tutte con
  "rileggi tutte le email").
- **Una volta per immobile e prezzo:** il registro è `data/notifiche.jsonl`, solo aggiunte. Un
  ribasso o un nuovo tentativo d'asta fanno tornare l'immobile; rielaborare le stesse email no.
- **Primo giro:** senza registro, gli immobili già sopra soglia si registrano senza inviarli e
  arriva un solo messaggio di riepilogo. Al massimo 10 messaggi per giro, poi uno con il numero
  degli altri.
- **Silenzio notturno:** `notifiche.silenzio_notturno` di `criteri.yaml`, ora italiana: i messaggi
  arrivano senza suono.
- **Categorie riconoscibili dalla prima riga:** icona, etichetta e hashtag, che in Telegram
  filtra la chat con un tocco. `#avviso`: 🏠 nuovo, 📉 ribasso, 🔁 nuovo prezzo, ⚖️ asta, con il
  pallino 🟢 / 🟡 / ⚪ davanti al punteggio (`soglie.verde` e `soglie.giallo` dei criteri di ogni
  categoria). `#dossier`: 📄. `#report`: 📊 giornaliero, 📅 settimanale. `#sistema`: ⚙️ per
  primo giro, "altri N immobili" e prova del bot. Le conferme dei comandi cominciano con lo
  stato (✅, 👍, 👎). Suonano solo avvisi e dossier; report, conferme e messaggi di servizio
  arrivano sempre senza suono.
- **Ultima riga:** avvisi e dossier con 👍 / 👎 finiscono con l'invito, in corsivo, a rispondere
  al messaggio con 👍, 👎, un comando o una nota (D15).
- **Da `notify.yml`:** al push di un dossier nuovo o aggiornato, o di un report nuovo, titolo e
  ultima sezione "In breve" (di qualsiasi livello) con il link al file su GitHub e, per i dossier,
  i pulsanti 👍 / 👎 (D15) e quelli verso gli annunci online con un link (senza "In breve", l'inizio del file, tagliato a 900 caratteri).
  Telegram non legge il Markdown: il codice lo converte nel suo HTML (grassetto, corsivo con `*`,
  codice, link, citazioni, elenchi, tabelle come righe) e riunisce le righe spezzate a capo.
  L'agente non conosce il token.
- **Un riepilogo al giorno:** un report si manda solo quando il file nasce. Il primo giro del giorno
  lo crea, con un "In breve" che copre tutto dal riepilogo precedente; i giri successivi aggiungono
  sezioni che non arrivano su Telegram. I dossier arrivano a ogni giro.
- **Regola 4 di `CLAUDE.md`:** l'eccezione vale solo per la chat dell'utente, mai per agenzie o
  terzi.

**Cosa si accetta:**
- un errore di Telegram non blocca il commit dei dati (`continue-on-error`): i messaggi mancanti
  partono al giro successivo. Se invece fallisce il push dopo un invio, il messaggio può arrivare
  due volte;
- i messaggi passano dai server di Telegram: contengono dati degli annunci, non dell'utente. Con
  `link_email: true` contengono anche il link personale di Immobiliare.it, che resta nella chat e
  può scadere: è una scelta dell'utente.

**Comandi da Telegram:** vedi D15.

## D15. Comandi da Telegram

- **Pulsanti:** ogni notifica e ogni messaggio di un dossier hanno 👍 Interessa e 👎 Scarta.
  Dal 4/12/2026 un tocco copia `/interessa <id>` o `/scarta <id>` (`copy_text`) e l'utente lo
  incolla e lo invia. Il modo più rapido è **rispondere al messaggio** dell'immobile: 👍, 👎 con
  il motivo dopo se serve, un comando senza id (`/visitato`, `/scarta troppo buio`) o un testo
  qualsiasi, che diventa una nota. L'id si prende dai pulsanti del messaggio citato (anche da
  quelli vecchi) o dal testo, dove negli avvisi è la riga in `codice` sopra l'invito a
  rispondere; un id scritto nel comando vince.
  Un cambio di stato in risposta aggiorna il messaggio citato come un pulsante classico (sotto).
  Dal 5/12/2026 avvisi e dossier con 👍 / 👎 lo ricordano nell'ultima riga, in corsivo
  ("↩️ Rispondi a questo messaggio con 👍 o 👎…"), che non contiene id.
  **Perché:** serve un messaggio dell'utente. La pressione di un pulsante classico
  (`callback_query`) Telegram la tiene in coda solo per pochi minuti, mentre un messaggio resta
  fino alla lettura: in una copia reale (4/12/2026) i pulsanti sparivano dalla coda dopo 2-3
  minuti e un `/aiuto` c'era ancora dopo 10, e con la lettura una volta all'ora non arrivavano
  mai. La prima soluzione, lo stesso giorno, metteva `@nomebot /scarta <id>` nella casella
  (`switch_inline_query_current_chat`, con la modalità inline del bot): ma il testo che inizia
  con `@nomebot` è una ricerca inline, Telegram aspetta i risultati dal bot e intanto non
  mostra Invia, e il bot, letto una volta all'ora, non risponde mai. Il 5/12/2026 si è provato
  un link `https://t.me/<nomebot>?text=/scarta <id>`, che scrive il testo nella casella senza
  inviarlo: funziona su Telegram Desktop, ma Telegram per Android ignora il testo quando il link
  porta alla chat già aperta, cioè proprio quella del bot. Il pulsante che copia funziona
  ovunque; dal telefono la risposta al messaggio resta più rapida. Si leggono ancora i pulsanti
  dei messaggi vecchi (classici, link con `?text=` e comandi con `@nomebot` davanti): per i pulsanti vale
  l'ora di lettura (o quella del primo messaggio scritto dopo, se è nella stessa lettura), così
  conta sempre l'ultima scelta.
- **Comandi:** `/interessa`, `/scarta [motivo]`, `/davisitare`, `/contattato`, `/visitato`,
  `/nota <testo>`, seguiti dall'id dell'immobile (`idealista:123`, `idealista_123`, o solo il
  numero se non è ambiguo; vale anche l'id di un'inserzione unita), più `/aiuto`.
- **Lettura:** `agente-casa comandi` in `sync.yml`, prima del punteggio e delle notifiche, con
  `getUpdates` dall'ultimo `update_id` letto (`data/telegram.json`). Ritardo: un giro, circa
  un'ora se il cron è puntuale (D2). La conferma arriva come messaggio silenzioso; quella sul pulsante, se Telegram la rifiuta
  perché è passato troppo tempo, si salta.
- **Messaggio del pulsante aggiornato** (4/12/2026, per i pulsanti classici dei messaggi
  vecchi e per i cambi di stato in risposta a un messaggio): quando il giro li registra, il
  messaggio originale riceve in fondo una riga come "👎 Scartato, registrato il 4/12 alle 12:45"
  (ora italiana) e perde 👍 / 👎; i link "Apri su" restano. Se sullo stesso messaggio si sono
  premuti entrambi i pulsanti nello stesso giro, la riga dice l'ultimo, cioè quello che vale. Così
  la chat rispecchia `data/comandi.jsonl`: si modifica solo dopo la registrazione e solo per i
  comandi nuovi; se Telegram rifiuta la modifica è un avviso, il comando resta registrato.
- **Registro:** `data/comandi.jsonl`, solo aggiunte, senza doppioni per `update_id`. Nessuna
  conferma esplicita a Telegram (2/12/2026): la conferma è la `getUpdates` del giro successivo, con
  `offset` = ultimo `update_id` di `data/telegram.json` + 1, cioè quello del commit. Così Telegram
  scarta solo ciò che è arrivato nel repository; se il push di `sync.yml` fallisce, gli stessi
  update tornano e si registrano di nuovo, e le conferme dei comandi già in `comandi.jsonl` non
  si rimandano.
- **Un solo lettore per token:** Telegram consegna ogni aggiornamento a chi chiama `getUpdates` per
  primo, e chi lo conferma lo toglie agli altri. Il token del bot va usato da un solo repository
  (niente `agente-casa comandi` in locale con lo stesso token). Se tra l'ultimo `update_id` salvato
  e il primo ricevuto manca qualcosa (aggiornamenti scaduti, come i pulsanti classici e le
  ricerche inline, oppure letti da un altro programma), `agente-casa comandi` lo segnala con un `::warning::` nel
  riepilogo di Actions (il passo ha `continue-on-error`, quindi non fallisce) e registra quello che
  ha. Un `update_id` più basso dell'ultimo salvato non è un buco: Telegram può ripartire da un
  numero casuale dopo una settimana senza aggiornamenti.
- **Sicurezza:** si accettano solo messaggi dalla chat `TELEGRAM_CHAT_ID`; gli altri si contano e
  si ignorano senza registrarne il contenuto.
- **`decisioni.yaml`:** il codice non lo scrive (regola 5). L'agente, a ogni routine, riporta i
  comandi successivi all'`aggiornato_il` di ogni immobile: il comando è una richiesta esplicita
  dell'utente. Nel frattempo `stati_effettivi` unisce i due file, e uno scarto ferma subito le
  notifiche di quell'immobile.

**Cosa si accetta:** un ritardo di un'ora o più (D2) tra il comando e la conferma (un workflow più frequente
costerebbe troppi minuti di Actions, D2); se l'utente modifica a mano `decisioni.yaml` con una data
senza ora, un comando dello stesso giorno può prevalere.

## D16. Suggerimenti dei portali a parte

Nei riepiloghi giornalieri Idealista aggiunge annunci fuori dai filtri della ricerca salvata,
etichettati "Raccomandazione" o "Consiglio" (link `*Recommended*`), soprattutto quando la ricerca
non ha novità ("Nessuna novità qui oggi, ma ci sono altri annunci che potrebbero interessarti").
Il parser li riconosceva già (`fonte: suggerimento`, [doc 10](10-formato-email-avvisi.md) §10.3),
ma dopo il consolidamento finivano con gli altri: nell'indice, nel punteggio e nelle notifiche.

- **Immobile suggerito:** tutte le sue inserzioni hanno solo `fonti: ["suggerimento"]`
  (`Immobile.solo_suggerimenti`). Basta un'inserzione arrivata da una ricerca, o un preferito,
  perché l'immobile sia della ricerca.
- **Indice e punteggi:** `suggerimento: true` in `data/indice.json` e in `data/punteggi.json`.
  Il punteggio si calcola lo stesso (serve all'agente), ma i suggerimenti stanno in fondo
  all'elenco e hanno conteggi propri (`suggerimenti`, accanto a `conteggi` che conta solo le
  ricerche).
- **Notifiche:** non si mandano su Telegram. Se lo stesso immobile arriva poi da una ricerca, la
  notifica parte allora, perché non era mai stato registrato.
- **Agente:** nessun dossier né bozza per i suggerimenti, salvo richiesta; nei report una sezione
  separata "Suggerimenti dei portali (fuori dalla ricerca)".
- **Eventi:** restano come prima (`nuovo` e gli altri): la distinzione si legge dall'immobile.

**Perché:** sono annunci che l'utente non ha chiesto, con filtri più larghi della ricerca
("Senza altri filtri"); mischiarli con i risultati fa sembrare attiva una ricerca che non ha
novità.

**Cosa si accetta:** un immobile passato da suggerimento a ricerca non genera un evento nuovo; lo
si vede dal flag che cambia e dalla notifica.

## D17. Segnali e ragionamento dell'agente

Il punteggio premia quello che si misura, quindi può dare molti punti proprio agli immobili
sbagliati: un prezzo al m² molto sotto la zona alza `prezzo_mq_vs_zona`, ma spesso vuol dire una
casa da ristrutturare completamente, una nuda proprietà, una quota o un errore di m².

- **Segnali:** un morbido di `criteri.yaml` può avere `quando`, un elenco di condizioni nello
  stesso linguaggio degli obbligatori. Il codice le verifica (tutte vere; un dato mancante non fa
  scattare) e scrive in `segnali` di `data/punteggi.json` il nome e le condizioni. Punteggio ed
  esito non cambiano.
- **Agente:** risponde a ogni segnale nel dossier, con la fonte, e cerca anche le anomalie che
  nessun segnale descrive (`AGENTS.md`, "Ragionare oltre il punteggio"). Se il motivo è tra
  quelli che `config/preferenze.md` esclude, lo scrive come parere in "In breve" e non prepara la
  bozza. Non scarta: lo stato lo cambia solo l'utente.
- **Richieste simili:** `AGENTS.md` dice all'agente dove mettere ogni nuova richiesta
  dell'utente: obbligatorio, regola del punteggio, segnale o preferenza a parole. La modifica
  arriva come pull request con l'effetto misurato.

**Perché:** resta vera la regola 3 di `CLAUDE.md` (nessun campo strutturato scritto da un LLM) e
D13 (punteggio solo a regole), ma il giudizio sui casi da ragionare passa dall'agente invece di
diventare uno scarto automatico che toglierebbe anche i casi buoni.

**Cosa si accetta:** i segnali scattano solo sui dati presenti nelle email (D8): senza
descrizione completa, un "da ristrutturare" può sfuggire alla condizione `testo` e restare
compito dell'agente.

## D18. Stessa asta da agenzie diverse

I portali ricevono la stessa asta da più agenzie, ognuna con i suoi m², locali, piano e titolo
(caso reale: un'asta pubblicata sei volte, con 81, 84, 85, 86 e 1459 m² e una
volta come "Trilocale" a "€ 77.250", senza "all'asta" né "Da"). Senza tribunale e procedura nelle
email, le tolleranze non bastano: i m² sono troppo diversi e sullo stesso portale l'agenzia non è
nota.

- **Regola `prezzo_asta`** (dopo `asta`, prima di `tolleranze`): almeno uno dei due è un'asta,
  stesso comune, indirizzo presente su entrambi e compatibile, prezzo uguale entro lo 0,02% e non
  multiplo di 1.000 €. m², locali, piano, tipologia e portale non contano.
- **Categoria:** se un annuncio di mercato si unisce a un'asta, l'immobile resta un'asta (e lo
  diventa se l'asta arriva dopo).
- **Arrotondamenti:** tra le inserzioni di un'asta, una differenza entro lo 0,02% (77.240 e
  77.250) va nello storico dei prezzi ma non crea `nuovo_tentativo` né `variazione_prezzo`.

**Perché:** la base d'asta è un numero preciso che deriva dalla perizia e che le agenzie copiano
uguale; due lotti diversi dello stesso stabile hanno basi diverse (caso reale: 99.226 e 97.201 € allo
stesso indirizzo).

**Cosa si accetta:** due lotti con la stessa base allo stesso indirizzo verrebbero uniti; il
prezzo tondo esclude i casi più probabili (box e cantine a 10.000 €), il resto lo segnala l'agente
nel dossier. I dati già in `data/` non cambiano da soli: le email già elaborate si saltano, quindi
per unire i doppioni vecchi serve ricostruire `data/` dalle email.

## Domande chiuse

- **Il redirect di tracciamento di Immobiliare.it porta all'URL `/annunci/<id>/`?** Non verificabile
  dal codice. Prova dell'1/12/2026 su link recenti, dal computer dell'utente: a una richiesta HEAD il
  server ha chiuso la connessione, a una GET non ha risposto in 30 secondi. Non si usa; la causa
  (blocco dei client automatici o rete) non è nota e non si aggirano blocchi. Alternativa: il link
  dell'email facoltativo di D14.

## Domande aperte

| Domanda | Come si chiude |
|---------|----------------|
| Le routine di Claude possono fare push sul branch principale o solo su branch dedicati? | prova in fase 3; in alternativa la routine apre una PR e un workflow la unisce. La guida (passo 7) descrive entrambi i casi |
| Limite reale delle routine sul piano Pro | controllo nell'app prima della fase 3 |
| PVP o astegiudiziarie.it offrono avvisi via email su una zona? | fase 0, con l'account dedicato (D11) |
| Frequenza "istantanea" disponibile su ogni portale | fase 0. Immobiliare.it ("ricerca istantanea") e Idealista (avvisi "express") ce l'hanno già |
