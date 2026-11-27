# 1. Requisiti

> **Superato in parte da [doc 9](09-decisioni.md) (27/11/2026).** Cambiano: RF-15 (dati in file nel repository, non nello Sheet, D4), RF-17 (stato e note in `decisioni.yaml`), RF-19 e RF-28 (Telegram senza server, pulsanti letti al giro successivo, D5), RF-25 (nessun invio da Gmail: bozza copiabile da Telegram, D6), RF-29 (fuori ambito), RNF-02 (obiettivo 0 € oltre al piano Pro, D10), RNF-09 (avviso top a regole entro circa un'ora, dossier al giro successivo della routine, D2-D3).

## 1.1 Obiettivi

- **O1.** Passare meno di 10 minuti al giorno sulla ricerca della casa, rispetto a oggi.
- **O2.** Non perdere nessun annuncio rilevante (ricall alto) e vedere poco rumore (in media al massimo 5 annunci nel riepilogo).
- **O3.** Avere un solo posto dove si vede lo stato di tutta la ricerca.
- **O4.** Riusare l'infrastruttura (account, autorizzazioni, struttura del progetto) per altri agenti personali.

## 1.2 Attori

| Attore | Ruolo |
|--------|-------|
| Utente | Definisce criteri e ricerche, legge il riepilogo, aggiorna gli stati, contatta le agenzie |
| Job orario | Ogni ora: selezione rapida, indagine sugli annunci promettenti, notifica. A orari specifici: riepiloghi, manutenzione, azioni proattive |
| Bot Telegram | Sempre in ascolto: pulsanti, invio delle richieste approvate da te, domande sui singoli annunci |
| Agente operatore | Claude Code in chat: modifica criteri e ricerche, risponde a domande sui dati, prepara le bozze di contatto |
| Portali | Mandano le email di avviso e ospitano le pagine degli annunci |

## 1.3 Requisiti funzionali

### Raccolta degli annunci
- **RF-01** Leggere le email di avviso nuove all'account dedicato, filtrate per etichetta (`casa/avvisi`).
- **RF-02** Riconoscere da quale portale arriva l'email ed estrarne tutti gli annunci (un'email può contenerne diversi).
- **RF-03** Per ogni annuncio nuovo, aprire la pagina pubblica una sola volta per completare i dati mancanti (piano, spese, classe energetica, descrizione). Massimo N aperture all'ora, nessuna navigazione massiva.
- **RF-04** Accettare anche annunci aggiunti a mano: un link incollato in chat o scritto in una scheda del foglio.
- **RF-05** Etichettare come "elaborata" ogni email letta. Leggere due volte la stessa email non deve creare doppioni.

### Normalizzazione e doppioni
- **RF-06** Riportare ogni annuncio a uno schema comune (vedi [architettura §2.4](02-architettura.md#24-modello-dati)).
- **RF-07** Riconoscere lo stesso immobile su portali diversi o pubblicato da più agenzie e unirlo in un'unica scheda con tutti i link.
- **RF-08** Registrare lo storico dei prezzi e segnalare i ribassi.
- **RF-09** Segnare come "non più online" gli annunci rimossi, con un controllo settimanale a campione.

### Priorità
- **RF-10** Applicare i filtri obbligatori: un annuncio che non li rispetta viene scartato, con il motivo.
- **RF-11** Calcolare un punteggio da 0 a 100 dai criteri pesati, con la spiegazione di ogni componente.
- **RF-12** Valutare con l'LLM i criteri "morbidi" (luminosità, stato reale, tono della descrizione, segnali d'allarme), con una motivazione.
- **RF-13** Leggere i criteri da un file di configurazione versionato. Ogni modifica ricalcola i punteggi degli annunci attivi.
- **RF-14** Permettere di cambiare i criteri anche scrivendo in linguaggio naturale all'agente operatore. L'agente propone la modifica al YAML e la applica solo dopo la tua conferma.

### Tracciamento
- **RF-15** Tenere un tracker (Google Sheet) con stato, punteggio, link, prezzo, storico e note.
- **RF-16** Gestire gli stati `nuovo → da_valutare → interessante → contattato → visita_fissata → visitato → offerta | scartato`, più `non_online`.
- **RF-17** Rispettare le modifiche manuali: la pipeline non sovrascrive mai stato e note scritti da te.

### Riepilogo e notifiche
- **RF-18** Mandare ogni mattina (orario configurabile) un riepilogo all'indirizzo personale, con:
  - i nuovi annunci migliori, ognuno con punteggio, motivo e link;
  - i ribassi di prezzo;
  - le cose da fare (contatti senza risposta da più di 3 giorni, visite in programma);
  - lo stato di salute delle fonti.
- **RF-19** Elaborare le email di avviso **ogni ora** e notificare subito su Telegram gli annunci "top", con un dossier e i pulsanti per agire (vedi [doc 8](08-tempo-reale-e-agente.md)).
- **RF-20** Mandare ogni settimana un riepilogo di mercato: quanti annunci nuovi, prezzo al m² mediano per zona, andamento.

### Ricerche multi-piattaforma
- **RF-21** Descrivere la ricerca una sola volta (zone, prezzo, superficie, locali, tipologia).
- **RF-22** Generare da quella descrizione il link di ricerca per ogni portale supportato.
- **RF-23** Accompagnare il salvataggio dell'avviso su ogni portale: lista di controllo con i link (livello 0) oppure agente browser supervisionato (livello 1).
- **RF-24** Controllare le fonti: se da un portale non arrivano avvisi da più di N giorni, segnalarlo nel riepilogo.

### Assistenza ai contatti
- **RF-25** Preparare una bozza di messaggio all'agenzia, con le domande standard e quelle specifiche dell'annuncio. **L'invio parte solo da un tuo gesto esplicito** (pulsante "Invia richiesta" o invio manuale).

### Agente investigatore
- **RF-26** Per gli annunci promettenti (selezione rapida ≥ 70 o segnali speciali), avviare un'indagine con strumenti:
  - lettura dell'annuncio e analisi delle foto;
  - tempi di percorrenza e servizi vicini;
  - confronto con annunci simili e con lo storico dell'immobile.
- **RF-27** L'indagine produce un dossier con punti di forza, criticità (con la fonte), domande da fare all'agenzia e un verdetto. L'agente può discostarsi dal punteggio a regole, ma deve spiegare perché.
- **RF-28** Dalla notifica si può agire con un tocco (invia richiesta, interessante, scarta, approfondisci) e si può fare una domanda in chat sull'annuncio.
- **RF-29** Le risposte delle agenzie vengono riassunte e lo stato nel tracker si aggiorna.
- **RF-30** Azioni proattive pianificate: promemoria sugli annunci interessanti non contattati, controllo di prezzo e disponibilità degli annunci seguiti, segnalazione delle zone senza annunci da tempo.

## 1.4 Requisiti non funzionali

| ID | Requisito |
|----|-----------|
| RNF-01 | **Conformità:** nessuno scraping massivo, nessun aggiramento di CAPTCHA o anti-bot, solo pagine pubbliche aperte una alla volta e con limiti di frequenza |
| RNF-02 | **Costo:** meno di 10 €/mese tra LLM e infrastruttura |
| RNF-03 | **Affidabilità:** un errore su un'email non blocca le altre; ripetere un'elaborazione dà sempre lo stesso risultato |
| RNF-04 | **Osservabilità:** log di ogni esecuzione con quante email lette, annunci nuovi, scartati ed errori, visibili nel riepilogo |
| RNF-05 | **Sicurezza:** segreti mai nel codice; permessi OAuth minimi; account dedicato con 2FA |
| RNF-06 | **Portabilità:** il nucleo non dipende dalla piattaforma agente; lo stesso codice gira su GitHub Actions, in locale o in un'attività pianificata di Claude |
| RNF-07 | **Estendibilità:** un nuovo portale si aggiunge con un parser e un costruttore di link, senza toccare il resto |
| RNF-08 | **Lingua:** interfaccia, riepiloghi e bozze in italiano |
| RNF-09 | **Tempismo:** controllo ogni ora. Nel 90% dei casi un annuncio top viene notificato **entro 75 minuti dall'arrivo dell'email**. I pulsanti e la chat del bot rispondono in pochi secondi. L'intervallo si può ridurre (30 o 15 minuti, oppure push di Gmail) senza cambiare il codice di elaborazione |
| RNF-10 | **Misurabilità del ritardo:** per ogni annuncio si registrano pubblicazione, email ricevuta e notifica; report settimanale del ritardo per portale |

## 1.5 Fuori ambito (per ora)

- Mandare messaggi alle agenzie o prenotare visite senza un tuo gesto esplicito.
- Valutazioni economiche vincolanti (mutuo, offerta). L'agente dà solo indicatori come il prezzo al m² confrontato con la zona.
- Scansione completa dei portali o creazione di un proprio archivio di annunci.
- Un'app mobile dedicata: bastano Google Sheet, email e Telegram.
