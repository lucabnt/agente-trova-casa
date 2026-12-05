# Contribuire

Grazie dell'aiuto. Il progetto vive di email di avviso vere: i contributi più utili sono parser
per i formati nuovi, esempi ripuliti e correzioni.

## Prima di tutto: niente dati personali

Le email di avviso contengono nome, indirizzo email, token delle ricerche e link di tracciamento.
**Non incollarle mai in una issue, in una pull request o in un commit così come sono.**

- Passale dal sanificatore: `uv run agente-casa sanifica <file.mbox|.eml> --uscita <cartella>`.
- Rileggi il risultato: il sanificatore toglie i dati che conosce, non quelli che non si aspetta.
- Il sanificatore **non nasconde la zona**: comuni, vie, prezzi e annunci restano. Un esempio dice
  dove cerchi casa: se non vuoi che si sappia, sostituisci comuni e indirizzi a mano prima di
  condividerlo, e rigenera l'expected.
- `tests/test_privacy.py` deve restare verde. In locale puoi elencare in `.dati-personali.txt`
  (ignorato da git) nome, cognome e altri dati tuoi, uno per riga: il test li cerca in tutti gli
  esempi.

Per le vulnerabilità vedi [SECURITY.md](SECURITY.md).

## Ambiente

Serve [uv](https://docs.astral.sh/uv/) e Python 3.12 (uv lo installa da solo).

```powershell
uv sync
uv run pytest
uv run ruff check . ; uv run ruff format --check .
```

Le regole di progetto sono in [CLAUDE.md](CLAUDE.md), sezione "Regole del progetto (sviluppo)",
e le decisioni in vigore nel [registro delle decisioni](docs/09-decisioni.md). In breve:

1. I campi strutturati (prezzi, m², locali, piano, date) li producono solo i parser deterministici.
2. Il codice non manda messaggi ad agenzie o ad altre persone.
3. `decisioni.yaml` è dell'utente: il codice lo legge e non lo scrive.
4. Nessun dato di una ricerca nel repository pubblico: `data/`, `dossier/`, `bozze/`, `report/` e
   `config/*.yaml` (non gli esempi) stanno solo nelle copie private.

## Correggere o aggiungere un parser

1. Ripulisci le email con `agente-casa sanifica` (con `--scegli` sceglie un campione che copre i
   casi già noti) e mettile in `tests/fixtures/<portale>/`.
2. Correggi il parser in `src/agente_casa/parsers/<portale>.py`. Un portale nuovo è un modulo
   nuovo, registrato in `parsers/__init__.py`.
3. Genera gli expected e **rileggili**: sono il riferimento dei test.
   ```powershell
   uv run pytest tests/test_golden.py --aggiorna-golden
   ```
4. Aggiorna la struttura delle email nel [doc 10](docs/10-formato-email-avvisi.md).
5. Se cambi i modelli, rigenera gli schemi con `uv run agente-casa schemi`.

## Pull request

- Una modifica per pull request, con un titolo e una descrizione in italiano che dicono cosa
  cambia e perché.
- Test e ruff verdi.
- Aggiungi una riga al [CHANGELOG](CHANGELOG.md) sotto "Non ancora rilasciato". Se la modifica
  chiede qualcosa alla copia privata degli utenti (criteri, segreti, workflow, formato di
  `data/`), scrivilo in "Da fare nella tua copia".
- La documentazione si scrive in italiano semplice, con frasi brevi.

Contribuendo accetti che il tuo contributo sia distribuito con la [licenza MIT](LICENSE).
