# 3. Account dedicato e sicurezza

> **Per configurare l'account segui la [guida alla configurazione](guida-configurazione.md)**: questo documento è la progettazione iniziale.
>
> **Superato in parte da [doc 9](09-decisioni.md) (27/11/2026).** L'account dedicato è solo in ingresso (D6): il permesso `gmail.send` non serve; Sheets e Drive servono solo se lo Sheet resta come vista (D4). I segreti stanno nei segreti di GitHub Actions del repository privato (D2). Il permesso Gmail è solo `gmail.readonly` (D6): le etichette `casa/elaborata` e `casa/errore` e la tabella dei permessi qui sotto sono del primo disegno. Le etichette `casa/agenzie` e l'uso dell'indirizzo per i contatti escono dall'ambito.

L'obiettivo è un'**identità digitale per i tuoi agenti**, separata dalla tua casella personale. Si usa per la casa e per i progetti futuri.

## 3.1 Perché un account dedicato

- Gli avvisi dei portali non intasano la casella personale.
- All'agente dai accesso a una casella che contiene **solo** dati da agenti: se un token finisce nelle mani sbagliate, il danno resta limitato.
- Un solo progetto Google Cloud e una sola autorizzazione OAuth servono per Gmail, Sheets e Drive per tutti i progetti.
- Se in futuro lo spazio non basta, puoi passare a Google Workspace senza cambiare architettura.

## 3.2 Creazione (la fai tu, a mano)

> La creazione dell'account e la gestione di password e codici di verifica restano a te. L'agente non le fa.

1. Crea `<nome>.agenti@gmail.com`, o un nome neutro che non contenga il tuo nome completo.
2. Attiva subito la **verifica in due passaggi**, preferibilmente con una passkey o un'app di autenticazione. Aggiungi un'email di recupero (la tua personale).
3. Salva le credenziali nel password manager.
4. Facoltativo: nella casella personale crea un filtro che inoltri al dedicato le email dei portali che ricevi già oggi.

## 3.3 Convenzione per i progetti: indirizzi "+" ed etichette

Gmail consegna `utente+qualsiasi@gmail.com` alla stessa casella. Ogni progetto usa quindi un **indirizzo con "+"** e un **gruppo di etichette** proprio.

| Progetto | Indirizzo da registrare sui portali | Etichetta radice |
|----------|-------------------------------------|------------------|
| Casa | `<nome>.agenti+casa@gmail.com` | `casa/` |
| (futuro) Bandi/concorsi | `…+bandi@gmail.com` | `bandi/` |
| (futuro) Offerte usato | `…+usato@gmail.com` | `usato/` |

Etichette del progetto casa:
- `casa/avvisi`: email di avviso dei portali (da elaborare)
- `casa/elaborata`: già lette dalla pipeline
- `casa/errore`: parsing fallito, da controllare
- `casa/agenzie`: risposte delle agenzie (se usi questo indirizzo anche per i contatti)
- `casa/sistema`: conferme di registrazione, reset, altre comunicazioni dei portali

> **Attenzione:** alcuni siti rifiutano il "+" negli indirizzi email. In quel caso registra l'indirizzo base e affidati ai filtri per mittente (§3.4).

## 3.4 Filtri Gmail

Ogni filtro usa una o due condizioni:
- `to:(+casa)`
- `from:(immobiliare.it OR idealista.it OR idealista.com OR casa.it OR subito.it OR wikicasa.it)`

Esempio:
- **Condizione:** `from:(immobiliare.it OR idealista.it OR casa.it OR subito.it OR wikicasa.it) subject:(annunci OR nuovi OR ricerca OR avviso)`
- **Azione:** applica l'etichetta `casa/avvisi`, salta la Posta in arrivo, non segnare mai come spam

> I mittenti e gli oggetti esatti vanno verificati con le prime email reali (fase 0) e poi messi in `config/gmail_filters.yaml`, così i filtri sono documentati e si possono ricreare.

## 3.5 Google Cloud e OAuth

1. Accedi con l'account dedicato a console.cloud.google.com e crea il progetto `agenti-personali`.
2. Attiva **Gmail API**, **Google Sheets API** e **Google Drive API**.
3. Configura la schermata di consenso OAuth come tipo *External*, stato *Testing*, con l'account dedicato tra gli utenti di test.
   - Nota: in stato *Testing* i refresh token scadono dopo 7 giorni. Per un uso personale continuativo conviene pubblicare l'app (resta "non verificata", e per uso proprio va bene) oppure usare Workspace.
4. Crea le credenziali *OAuth client ID* di tipo *Desktop app*. Ottieni il refresh token una sola volta in locale.
5. Concedi solo i permessi minimi:

| Permesso | Perché |
|----------|--------|
| `gmail.modify` | leggere e aggiungere le etichette (non permette di cancellare definitivamente) |
| `gmail.send` | inviare il riepilogo |
| `spreadsheets` | leggere e scrivere il tracker |
| `drive.file` | solo i file creati dall'app |

In alternativa per Sheets si può usare un **service account**, condividendo lo Sheet con il suo indirizzo. È più robusto e non scade, ma per Gmail serve comunque OAuth utente.

## 3.6 Segreti

| Segreto | Dove |
|---------|------|
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REFRESH_TOKEN` | GitHub Actions secrets; `.env` in locale (in `.gitignore`) |
| `ANTHROPIC_API_KEY` | GitHub secrets, con un limite di spesa impostato nella console |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | GitHub secrets |
| `SHEET_ID`, `DIGEST_TO` | variabili, non segrete |

Regole:
- Nessun segreto nel repository. Il repository è **privato**.
- La chiave Anthropic va in un workspace dedicato `agenti-personali` con un limite mensile (es. 10 €).
- Rinnovo dei token: un controllo settimanale verifica che il refresh token sia valido e, se no, lo segnala nel riepilogo.

## 3.7 Credenziali dei portali

- Crea un account su ogni portale con l'indirizzo `+casa` (servono per salvare le ricerche e ricevere gli avvisi).
- Le password vanno nel password manager. **La pipeline non accede mai ai portali con login**: legge solo le email e le pagine pubbliche.
- Se usi l'agente browser per salvare le ricerche (livello 1, vedi doc 4), il login lo fai tu nel browser e l'agente lavora nella sessione già aperta.
