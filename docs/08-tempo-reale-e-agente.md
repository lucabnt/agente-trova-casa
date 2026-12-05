# 8. Tempismo e agente investigatore

> **Superato in parte da [doc 9](09-decisioni.md) (27/11/2026).** Il job orario gira su GitHub Actions e fa solo la selezione rapida a regole (D2). L'agente investigatore è una routine di Claude Code con il piano Pro, 3 volte al giorno più la domenica (D3): il dossier arriva al giro successivo, non insieme alla notifica. Il bot Telegram non ha un server: i pulsanti si leggono al giro successivo (D5). "Invia richiesta" e "Modifica bozza" da Gmail sono sostituiti dalla bozza copiabile da Telegram (D6). L'idempotenza non usa l'etichetta `casa/elaborata`: le email già elaborate si riconoscono dai dati in `data/`, e il permesso Gmail è in sola lettura (D6).

Due esigenze cambiano il disegno iniziale:

1. **Tempismo.** Un annuncio con requisiti top deve arrivarti presto. **Compromesso scelto: un controllo ogni ora.** I riepiloghi restano tre al giorno.
2. **Non solo punteggio statico.** Per gli annunci promettenti l'agente deve **mettersi al lavoro**: approfondire, verificare, confrontare e prepararti l'azione successiva.

Il sistema gira **ogni ora**, con un solo job pianificato che decide da sé cosa fare in base all'orario. In più c'è un bot Telegram sempre in ascolto, così i pulsanti rispondono subito.

## 8.1 Il ritardo, pezzo per pezzo

| Tratto | Ritardo tipico | Cosa lo controlla |
|--------|----------------|-------------------|
| Annuncio pubblicato → email di avviso dal portale | **da minuti a 24 h** | **la frequenza dell'avviso impostata sul portale** |
| Email arrivata → l'agente se ne accorge | 0–60 min (in media 30) | controllo orario |
| Selezione rapida (regole) | < 10 s | codice |
| Indagine dell'agente sugli annunci promettenti | 1–3 min | LLM e strumenti |
| Notifica Telegram | < 5 s | |

**Il collo di bottiglia è il portale, non l'agente.** Se l'avviso è impostato come "giornaliero", nessuna architettura ti avvisa entro un'ora. Per questo:

- **Su ogni portale l'avviso va impostato con la frequenza più alta disponibile** ("immediato" o "appena pubblicato", dove esiste). Le opzioni esatte vanno verificate portale per portale in fase 0, e vanno scritte in `config/ricerche.yaml` → `frequenza_avviso`.
- **Il ritardo si misura** per ogni annuncio: `notificato_il − pubblicato_il`, quando il portale indica la data di pubblicazione, altrimenti si usa l'orario dell'email. Il riepilogo settimanale mostra il ritardo mediano e il 90° percentile **per ogni portale**.
- **Se un portale è lento per sua natura** (manda gli avvisi a lotti), il report lo dice. Per quel portale puoi aggiungere le notifiche push della sua app sul telefono, come canale in più gestito da te.
- Non si scansionano le pagine dei risultati per guadagnare minuti: violerebbe i termini d'uso (vedi [doc 7](07-rischi-e-conformita.md)).

**Obiettivo:** il 90% degli annunci "top" notificato **entro 75 minuti dall'arrivo dell'email** (al massimo 60 minuti di attesa del controllo, più l'elaborazione). Il ritardo totale dalla pubblicazione dipende in più dal portale e viene misurato.

## 8.2 Architettura: un job orario e un bot sempre in ascolto

```mermaid
flowchart LR
  P[Portale] -- avviso alla frequenza massima --> G[(Gmail dedicato)]
  SCH[Cloud Scheduler<br/>ogni ora, al minuto :05] --> J[Cloud Run job<br/>agente-casa run]
  G --> J
  J --> T{Selezione<br/>rapida}
  T -- scartato / basso --> S[(Tracker)]
  T -- promettente --> A[Agente investigatore]
  A --> S
  A -- top --> TG[Telegram<br/>dossier + pulsanti]
  A -- top --> DR[Bozza Gmail<br/>per l'agenzia]
  J -- 07:00 / 13:00 / 19:00<br/>domenica --> D[Riepiloghi, proattività,<br/>report settimanali]
  TG -- tocco o messaggio --> W[Cloud Run service<br/>webhook bot]
  W --> S
  W -- Invia richiesta --> G
```

| Componente | Scelta | Note |
|------------|--------|------|
| Avvio | **Cloud Scheduler, un solo job orario** (`5 * * * *`, fuso Europe/Rome) | puntuale, e nel livello gratuito (3 job gratis per account) |
| Esecuzione | **Cloud Run job** (container Python) | legge le novità di Gmail dall'ultimo `historyId` salvato, elabora e termina; nessun costo quando è fermo |
| Che cosa fa il job | lo decide dall'orario | **ogni ora:** lettura, selezione rapida, indagini, notifiche · **07:00:** riepilogo del mattino · **13:00 e 19:00:** azioni proattive e riepilogo solo se ci sono novità · **domenica 07:00:** report di mercato, controllo delle fonti, report dei ritardi |
| Agente | **Claude Agent SDK** (Python) dentro il job | ciclo agentico con gli strumenti del §8.4 |
| Bot Telegram | **Cloud Run service** con webhook, che si spegne quando non serve | è l'unico pezzo "sempre in ascolto": serve perché "Invia richiesta" e le domande in chat rispondano **subito**, non al controllo successivo |
| Stato condiviso | Tracker (Sheet) + `historyId` e lock | in Firestore (gratis) oppure in una cella dedicata dello Sheet |
| GitHub Actions | solo test e deploy | non serve più per pianificare |

**Perché non GitHub Actions per il controllo orario:**
- le esecuzioni pianificate di GitHub possono ritardare di parecchi minuti e a volte saltare;
- con 24 esecuzioni al giorno più le indagini, i minuti gratuiti dei repository privati diventano stretti.

Se preferisci restare tutto su GitHub, funziona lo stesso: si usa un workflow con `cron: '5 * * * *'` e si controlla il consumo dei minuti.

**Robustezza:**
- **Idempotenza:** lock per `messageId` più l'etichetta `casa/elaborata`. Ogni email viene elaborata una sola volta, anche se due esecuzioni si sovrappongono.
- **Recupero:** se un'esecuzione fallisce o salta, la successiva riparte dall'ultimo `historyId` e recupera tutto. Se nessuna esecuzione va a buon fine per 3 ore di fila, il bot ti avvisa.
- **Notte:** il controllo gira anche di notte. Gli annunci top arrivano lo stesso, ma senza suono (`silenzio_notturno` in `criteri.yaml`).

**Se un giorno un'ora non basta:** si passa alle notifiche push di Gmail (Gmail `users.watch` → Pub/Sub → lo stesso container). Cambia solo l'innesco, il codice di elaborazione resta uguale. Si può anche solo ridurre l'intervallo a 30 o 15 minuti cambiando lo Scheduler.

## 8.3 Due velocità: selezione rapida e indagine

```mermaid
flowchart TB
  N[Annuncio nuovo] --> R[Selezione rapida<br/>filtri + punteggio a regole]
  R -- escluso --> X[tracker: scartato]
  R -- < 40 --> L[tracker: basso, solo riepilogo settimanale]
  R -- 40-69 --> M[tracker + riepilogo del mattino]
  R -- ≥ 70 o segnali speciali --> I[Agente investigatore]
  I --> V{Verdetto}
  V -- top --> TG[Notifica immediata + dossier]
  V -- buono --> M
  V -- ridimensionato --> L
```

La selezione rapida usa ancora le regole (veloci, gratuite, sempre uguali). Serve a **decidere dove l'agente spende tempo**, non a giudicare in modo definitivo.

**Segnali speciali** che mandano all'indagine anche sotto la soglia:
- un ribasso di prezzo oltre il 5%;
- un immobile già scartato che torna con dati diversi;
- dati mancanti che bloccano un filtro obbligatorio (es. piano non indicato);
- una zona prioritaria con pochi annunci.

## 8.4 L'agente investigatore

Non si limita a calcolare un punteggio: **indaga come faresti tu**, ma in 2 minuti.

**Strumenti a disposizione:**

| Strumento | Cosa fa |
|-----------|---------|
| `leggi_annuncio(url)` | una GET alla pagina pubblica: descrizione completa, caratteristiche, data di pubblicazione |
| `analizza_foto(url_foto[])` | luminosità, stato delle finiture, planimetria presente o no, coerenza con la descrizione |
| `tempi_percorrenza(indirizzo, destinazioni)` | bici, mezzi e auto verso i luoghi che contano per te (lavoro, famiglia, stazione) |
| `cerca_simili(id)` | annunci già visti nella stessa zona e fascia: prezzo al m² a confronto, eventuali ripubblicazioni |
| `storico_immobile(id)` | se l'immobile è già passato in passato, a che prezzo e con quale agenzia |
| `servizi_vicini(lat, lon)` | scuole, supermercati, verde, fermate (OpenStreetMap) |
| `leggi_tracker(query)` | le tue scelte passate e le note, per capire cosa ti piace davvero |
| `crea_bozza(id)` | bozza di email all'agenzia nella casella dedicata (**solo bozza**) |
| `notifica(id, dossier)` | messaggio Telegram con i pulsanti |

**Che cosa produce: il dossier**

> 🏠 **Trilocale Navigli, 295.000 €, 78 m², 3° piano con ascensore**: **punteggio 91**
> ✅ prezzo/m² −11% rispetto alla zona · 12' in bici dal lavoro · balcone abitabile a sud-ovest (lo confermano le foto)
> ⚠️ spese condominiali non indicate · APE "in fase di rilascio" · già pubblicato 4 mesi fa a 320k con un'altra agenzia
> ❓ domande da fare: spese annue, data della ristrutturazione del bagno, motivo della vendita
> ⏱ pubblicato 23 min fa · stessa casa anche su Idealista
> [📨 Invia richiesta] [📝 Modifica bozza] [👍 Interessante] [👎 Scarta] [🔎 Approfondisci]

**Istruzioni dell'agente (in sintesi):**
- I fatti si citano con la fonte (annuncio, foto, confronto). Ciò che non è verificato si segna come "da verificare" e non si inventa.
- I criteri di `criteri.yaml` sono **la tua bussola, non una gabbia**. L'agente può alzare o abbassare il giudizio per motivi che le regole non vedono, ma deve spiegarlo ("le regole danno 72, ma le foto mostrano la vista su un cortile buio: abbasso").
- Ha un limite di tempo e di passaggi (es. 12 chiamate a strumenti o 3 minuti). Se lo supera, notifica comunque con quello che ha.
- Non manda **mai** email all'agenzia da solo.

## 8.5 Dalla notifica all'azione in un tocco

Contano i minuti anche **dopo** la notifica, perché gli annunci migliori ricevono molte richieste nelle prime ore.

| Pulsante | Effetto |
|----------|---------|
| 📨 **Invia richiesta** | invia la bozza già pronta all'agenzia dalla casella dedicata. **È il tuo tocco a fare da approvazione**: l'agente non invia mai senza |
| 📝 Modifica bozza | apre la bozza in Gmail |
| 👍 / 👎 | aggiorna lo stato nel tracker; serve anche come segnale per l'apprendimento (§5.6) |
| 🔎 Approfondisci | nuovo giro dell'agente con altre domande (es. "controlla il rumore della strada", "confronta con il bilocale di via X") |

Puoi anche **rispondere in chat al bot** ("chiedi se c'è la cantina", "è vicino a una scuola media?"): il messaggio va all'agente con il contesto di quell'annuncio.

Le risposte delle agenzie che arrivano alla casella dedicata vengono lette dallo stesso job orario. L'agente le riassume, aggiorna lo stato a `contattato` e ti avvisa ("l'agenzia propone una visita sabato alle 10").

## 8.6 Proattività tra un evento e l'altro

L'agente non lavora solo sugli annunci nuovi. Alle 13:00, alle 19:00 e la domenica, il job orario fa anche:

- **Promemoria:** "hai segnato 3 annunci come interessanti senza contattare nessuno: vuoi che invii le richieste?"
- **Riprese:** controlla ogni giorno se gli annunci `interessante` o `contattato` hanno cambiato prezzo o sono stati rimossi.
- **Revisione dei criteri** (settimanale): propone modifiche a partire dalle tue scelte.
- **Lacune di copertura:** "da 10 giorni non esce niente nella zona Porta Romana sotto i 300k: vuoi allargare?"

## 8.7 Costi e limiti

- Agente investigatore solo sugli annunci promettenti (stima: 3–8 al giorno) × circa 10 chiamate con un modello di fascia media: qualche euro al mese, coperto dal limite di spesa del workspace. Da verificare con i prezzi API attuali.
- Massimo N indagini all'ora (es. 10) per evitare raffiche, con code per gli annunci in eccesso.
- La pagina dell'annuncio viene aperta al massimo 1 volta per indagine e messa in cache. Su Idealista, se arriva un 403, l'agente lavora solo sui dati dell'email.
