# 7. Rischi e conformità

> **Superato in parte da [doc 9](09-decisioni.md) (27/11/2026).** Rischi nuovi o cambiati: il cron di GitHub può ritardare o saltare un giro (D2); i template delle email cambiano davvero (Idealista a giugno 2026, [doc 10](10-formato-email-avvisi.md)); i link di tracciamento e i token delle email sono dati personali da non committare (D4). Il rischio "Invia richiesta premuto per sbaglio" non c'è più (D6). Le email non lette dal parser non ricevono l'etichetta `casa/errore`: restano in `data/email_errori.txt` e diventano un evento `errore` (D7).

## 7.1 Termini d'uso dei portali

I portali vietano in genere l'estrazione automatica dei dati e proteggono i siti con sistemi anti-bot. L'architettura è pensata per restarne fuori:

| Pratica | Stato |
|---------|-------|
| Leggere le email di avviso ricevute nella propria casella | ✅ sono dati tuoi |
| Aprire una volta la pagina pubblica di un annuncio che hai ricevuto | ✅ volume da persona, con limiti, nessun aggiramento |
| Agente browser nella tua sessione, sotto supervisione, per salvare le ricerche | ⚠️ accettabile a basso volume; si ferma davanti a CAPTCHA e login |
| Scansionare le pagine dei risultati, girare tra le pagine, eseguire spesso | ❌ escluso |
| Aggirare CAPTCHA o anti-bot, ruotare proxy, falsificare lo user-agent | ❌ escluso |
| Ripubblicare o condividere i dati degli annunci | ❌ escluso, uso solo personale |

## 7.2 Registro dei rischi

| Rischio | Prob. | Impatto | Mitigazione |
|---------|-------|---------|-------------|
| Un portale cambia il formato delle email e il parser si rompe | alta | medio | parser di riserva con LLM; etichetta `casa/errore`; avviso nel riepilogo; test sugli esempi salvati |
| Arricchimento bloccato (403/CAPTCHA), soprattutto su Idealista | alta | basso | l'arricchimento è facoltativo; l'annuncio resta con i dati dell'email e il campo `da_verificare` |
| Una ricerca salvata scade o viene disattivata | media | alto | controllo delle fonti con soglia di giorni senza avvisi |
| Il refresh token OAuth scade (app in stato Testing) | media | alto | pubblicare l'app OAuth; controllo settimanale del token; avviso via Telegram |
| Doppioni non riconosciuti (stesso immobile con dati diversi) | media | basso | regole con tolleranze; somiglianza delle immagini in fase 6; unione manuale dallo Sheet (colonna `unisci_con`) |
| Falsi negativi: un buon annuncio scartato da un filtro | media | alto | dato mancante = `da_verificare`, non scarto; riepilogo settimanale degli scartati "al limite" |
| L'LLM inventa dati | bassa | medio | l'LLM valuta solo i criteri morbidi e non scrive mai campi strutturati; motivazione con citazione del testo |
| Costi LLM fuori controllo | bassa | basso | soglia minima prima della valutazione LLM; cache; limite di spesa del workspace |
| Account dedicato compromesso | bassa | medio | 2FA, permessi minimi, nessun dato sensibile nella casella, repository privato |
| Il portale manda gli avvisi in ritardo (a lotti) e l'obiettivo di 1 ora non si raggiunge | media | alto | frequenza dell'avviso al massimo; misura del ritardo per portale; per i portali lenti, notifiche push dell'app sul telefono come canale aggiuntivo |
| Un'esecuzione oraria fallisce o salta | media | medio | la successiva riparte dall'ultimo `historyId` e recupera tutto; avviso su Telegram dopo 3 ore senza esecuzioni riuscite |
| Un'ora di attesa fa perdere un annuncio molto conteso | media | medio | l'intervallo si riduce a 30 o 15 minuti cambiando lo Scheduler, oppure si passa al push di Gmail senza cambiare il codice |
| L'agente investigatore dà un giudizio sbagliato su un annuncio top | media | alto | il punteggio a regole resta visibile accanto al verdetto; un annuncio sopra 85 a regole viene notificato comunque, anche se l'agente lo ridimensiona |
| "Invia richiesta" premuto per sbaglio | bassa | basso | il testo della bozza è visibile nel dossier; si può annullare entro 30 secondi prima dell'invio effettivo |

## 7.3 Privacy

- I dati degli annunci sono pubblici; i numeri di telefono degli inserzionisti **non** vengono salvati nel tracker, basta il link.
- Le bozze per le agenzie contengono solo i dati che decidi tu.
- Le risposte delle agenzie che arrivano all'indirizzo `+casa` restano nella casella dedicata. L'agente le può riassumere, ma non risponde.

## 7.4 Piani di riserva

- **Gli avvisi email smettono di funzionare per un portale:** si usa l'inserimento manuale con `add-url`, oppure il feed RSS se il portale lo offre.
- **L'API Gmail diventa scomoda:** si passa a IMAP con una password per le app (stesso account).
- **Lo Sheet diventa lento:** si passa a SQLite o Supabase tramite l'interfaccia `storage`.
