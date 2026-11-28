# Ricerca casa

Dati e lavoro dell'agente che segue la ricerca della casa. **Questo repository deve restare
privato:** contiene indirizzi, prezzi, criteri e budget.

Il motore è il pacchetto `agente-casa`, in un repository pubblico separato (indirizzo e versione in
`agente-casa.txt`). Qui ci sono solo dati, configurazione e testi.

| Percorso | Chi scrive | Contenuto |
|----------|-----------|-----------|
| `data/` | `sync.yml` | immobili, indice, storico prezzi, eventi |
| `config/` | tu (l'agente propone con una PR) | criteri e ricerche |
| `decisioni.yaml` | tu | stato e note su ogni immobile |
| `dossier/`, `bozze/`, `report/` | l'agente | testi in Markdown |
| `routine/` | tu | prompt delle esecuzioni pianificate |
| `CLAUDE.md` | tu | istruzioni per l'agente |

## Messa in funzione

1. **Repository privato su GitHub** con il contenuto di questa cartella.
2. **Credenziali Gmail.** Sul tuo PC, dalla copia del motore:
   `uv run agente-casa gmail-token --client <file json del client OAuth>`. Il comando scrive
   `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` e `GOOGLE_REFRESH_TOKEN` in `.env`.
3. **Segreti del repository** (Settings → Secrets and variables → Actions): aggiungi le tre
   variabili con i valori del `.env`. Il file `.env` non va mai committato.
4. **Token che non scade.** Con l'app OAuth in stato "Testing" il refresh token scade dopo 7 giorni.
   Pubblica l'app (schermata di consenso OAuth → "Pubblica app"): per un uso personale basta
   accettare l'avviso "app non verificata" al consenso, poi rifai il passo 2.
5. **Prima esecuzione:** Actions → sync → Run workflow, con "Rileggi tutte le email" attivo.
   Dopo, il workflow gira da solo ogni ora e legge le email degli ultimi 7 giorni.
6. **Routine dell'agente:** vedi `routine/README.md`.

## Aggiornare il motore

Cambia la versione in `agente-casa.txt` (per esempio da `@v0.1.0` a `@v0.2.0`) e fai commit. Il
giro successivo usa la nuova versione. Rielaborare le stesse email non cambia i dati.

## Se qualcosa si ferma

- Il workflow fallisce con "refresh token scaduto o revocato": rifai il passo 2 e aggiorna il
  segreto `GOOGLE_REFRESH_TOKEN`.
- GitHub ti avvisa per email quando un workflow fallisce.
- Il report della routine segnala se `data/indice.json` non si aggiorna da più di 6 ore.
