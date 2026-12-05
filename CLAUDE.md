# Agente Casa: istruzioni per Claude Code

Agente che segue la ricerca della casa leggendo le email di avviso dei portali immobiliari.
Un solo repository (D12): codice, istruzioni per l'agente e, nella copia privata di ogni utente, i
dati della sua ricerca. La documentazione di progetto è in `docs/`.

Ci sono due ruoli, con regole diverse:

- **Agente della ricerca** (routine pianificate, domande sui dati, dossier, bozze): segui
  `AGENTS.md`, importato qui sotto. In questo ruolo non modifichi il codice.
- **Sviluppo del codice** (parser, consolidamento, workflow): segui le regole di progetto qui sotto.

@AGENTS.md

## Regole del progetto (sviluppo)

1. **Il doc 09 prevale.** Le decisioni in vigore sono in `docs/09-decisioni.md`: dove contraddicono
   i doc 01-08, vale il doc 09. La struttura delle email è in `docs/10-formato-email-avvisi.md`.
2. **Nessun dato personale nel repository pubblico.** Mai committare archivi `.mbox`/`.eml` non
   ripuliti, nomi, indirizzi email, token delle ricerche, link di tracciamento, `utm_*`. Gli esempi
   di test passano dal sanificatore (`agente-casa sanifica`) e `tests/test_privacy.py` deve restare
   verde. `data/`, `dossier/`, `bozze/`, `report/`, `config/*.yaml` (non gli esempi),
   `config/preferenze.md` e `decisioni.yaml` si committano solo nella copia privata: nel
   repository pubblico li blocca `ci.yml`. Per provare il codice su dati veri usa `--dati` verso una cartella fuori dal repository.
3. **L'LLM non scrive mai campi strutturati.** Prezzi, m², locali, piano, date e tutti i campi dei
   modelli li producono solo i parser deterministici. Un LLM (o l'agente) può scrivere testo libero
   (dossier, bozze, note) e proporre correzioni ai parser tramite PR con un nuovo esempio di test.
4. **Nessun invio di messaggi ad altri.** Il codice non invia email, messaggi o richieste di
   contatto ad agenzie o ad altre persone. Le bozze si scrivono su file; l'invio lo fa l'utente
   dai suoi canali (D6). L'unica eccezione sono le notifiche Telegram facoltative, e solo verso la
   chat dell'utente configurata in `TELEGRAM_CHAT_ID` (D14).
5. **`decisioni.yaml` non va mai toccato dal codice.** È dell'utente: si legge, non si scrive. I
   comandi da Telegram vanno in `data/comandi.jsonl` e li riporta l'agente (D15).

## Convenzioni dei dati (D4)

- ID canonico `<portale>:<id_annuncio>` (provvisorio per Immobiliare.it: `immobiliare:h-<hash>`).
- Ogni campo registra la provenienza (`email`, `pagina`, `agente`); i dati mancanti sono `da_verificare`.
- Prezzi in euro come interi; date in ISO 8601 con fuso orario.
- Le aste sono `categoria: asta`, con i dati in `asta` (D11).

## Struttura

- `src/agente_casa/model.py`: modelli Pydantic (`AnnuncioGrezzo`, `Immobile`); `schemas/` è generato
  con `uv run agente-casa schemi` e un test controlla che sia aggiornato.
- `src/agente_casa/normalizza.py`: normalizzatori dei formati italiani.
- `src/agente_casa/parsers/`: un modulo per portale, registrato in `parsers/__init__.py`.
  Per aggiungere un portale: nuovo modulo + `tests/fixtures/<portale>/` con i golden test.
- `src/agente_casa/cli.py`: tutti i comandi `agente-casa`; `sorgenti.py` legge `.mbox`/`.eml`,
  `gmail.py` legge da Gmail.
- `src/agente_casa/sanifica.py`, `privacy.py`, `campioni.py`: da mbox/eml a esempi ripuliti, controllo
  dei dati personali e scelta di un campione che copre tutti i casi. `luoghi.py`: luoghi, ID e
  descrizioni di fantasia (`sanifica --luoghi`, file di corrispondenze fuori dal repository).
- `src/agente_casa/copertura.py`: report di copertura dei campi per portale (D7 punto 5).
- `src/agente_casa/doppioni.py`, `consolida.py`, `archivio.py`: da annunci a immobili in `data/`
  (regole sui doppioni, storico prezzi, eventi, indice). Rielaborare le stesse email non cambia nulla;
  le email che il parser non ha letto si riprovano (`data/email_errori.txt`).
- `tests/fixtures/<portale>/*.eml` + `*.expected.json`: golden test.
- `src/agente_casa/telegram.py`: notifiche facoltative (D14), con registro in
  `data/notifiche.jsonl`; `notify.yml` manda i riassunti di dossier e report.
- `src/agente_casa/link_email.py`: link personali delle email per i pulsanti Telegram, facoltativi
  (D14), solo in un file temporaneo fuori dal repository.
- `src/agente_casa/comandi.py`: comandi e pulsanti da Telegram in `data/comandi.jsonl` e stato
  effettivo (`decisioni.yaml` più i comandi non ancora riportati), D15.
- `src/agente_casa/criteri.py`, `punteggio.py`: linguaggio dei criteri (validato, schema in
  `schemas/criteri.schema.json`) e punteggio a regole in `data/punteggi.json` (D13).
- `AGENTS.md`, `routine/`, `decisioni.example.yaml`, `config/*.example.yaml`: per l'agente e per
  la copia privata. `agente-casa inizializza` (`inizializza.py`) crea `config/*.yaml` dagli esempi.
- `.github/workflows/sync.yml`: giro orario (e a ogni commit sui criteri), solo se il repository è
  privato: consolida, comandi, punteggio, notifiche, commit di `data/`. `notify.yml`: riassunti di
  dossier e report su Telegram. `ci.yml`: ruff e test, e nel repository pubblico il blocco dei
  dati personali.

## Comandi

```powershell
uv sync
uv run pytest
uv run ruff check . ; uv run ruff format --check .
uv run agente-casa schemi                                      # rigenera schemas/
uv run agente-casa sanifica <file.mbox> --uscita tests/fixtures  # esempi ripuliti
uv run agente-casa sanifica <file.mbox> --scegli --luoghi <fuori/luoghi.yaml>  # zona di fantasia
uv run agente-casa parse <file.mbox|.eml>
uv run agente-casa copertura <file.mbox>
uv run agente-casa consolida <file.mbox> --dati <cartella> --unioni 20   # oppure --gmail
uv run agente-casa gmail-token --client <client_oauth.json>   # consenso una tantum, scrive .env
uv run agente-casa gmail-prova --massimo 50                    # sola lettura da casa/avvisi
uv run agente-casa inizializza                                 # config/ dagli esempi
uv run agente-casa punteggio --dati <cartella> --mostra 20      # oppure --controlla
uv run agente-casa telegram-prova                              # trova la chat, scrive .env
uv run agente-casa notifica --dati <cartella> --prova          # messaggi senza inviarli
uv run agente-casa comandi --dati <cartella> --prova           # comandi da Telegram, senza registrarli
uv run agente-casa notifica-file dossier/<file>.md             # riassunto su Telegram (lo usa notify.yml)
```

Gmail (`src/agente_casa/gmail.py`): permesso `gmail.readonly`, solo richieste GET, nessun invio e
nessuna modifica alle etichette. Le credenziali stanno in `.env` (ignorato da
git) e, per `sync.yml`, nei segreti della copia privata; etichette e filtri sono documentati in
`config/gmail_filters.yaml`.
