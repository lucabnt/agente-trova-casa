# Contribuire

Grazie dell'aiuto. Il progetto vive di email di avviso vere: i contributi più utili sono parser
per i formati nuovi, esempi ripuliti e correzioni.

## Prima di tutto: niente dati personali

Le email di avviso contengono nome, indirizzo email, token delle ricerche e link di tracciamento.
**Non incollarle mai in una issue, in una pull request o in un commit così come sono.**

- Passale dal sanificatore: `uv run agente-casa sanifica <file.mbox|.eml> --uscita <cartella>`.
- Rileggi il risultato: il sanificatore toglie i dati che conosce, non quelli che non si aspetta.
- Il sanificatore da solo **non nasconde la zona**: comuni, vie, agenzie, ID degli annunci e
  descrizioni dicono dove cerchi casa. Per sostituirli con luoghi di fantasia usa `--luoghi` con
  un file di corrispondenze (vedi sotto), poi rigenera gli expected.
- `tests/test_privacy.py` deve restare verde. In locale puoi elencare in `.dati-personali.txt`
  (ignorato da git) nome, cognome e altri dati tuoi, uno per riga: il test li cerca in tutti gli
  esempi. Una riga `luoghi: <percorso>` aggiunge i luoghi reali del file di corrispondenze.

### Luoghi di fantasia

Scrivi il file di corrispondenze **fuori dal repository**, per esempio nella tua cartella utente:
contiene la tua zona e non va mai committato.

```yaml
chiave: una frase qualsiasi   # facoltativa: con la stessa chiave gli ID di fantasia non cambiano
luoghi:                       # testo reale: testo di fantasia
  Comune Vero: Arlo
  Frazione Vera: Gavessano
  Via Vera: Via Giovanni Nava
  Agenzia Vera Srl: Agenzia Alfa Srl
  Tribunale Vero: Valdora     # anche la città del tribunale delle aste
  "(XX)": "(VD)"              # la sigla della provincia
```

```powershell
uv run agente-casa sanifica <file.mbox> --uscita tests/fixtures --scegli --luoghi <file.yaml>
uv run pytest tests/test_golden.py --aggiorna-golden
```

- I testi elencati si sostituiscono a parole intere, anche in MAIUSCOLO, con le entità HTML
  (`Citt&agrave;`) e nella forma degli URL (`agenzia-vera-srl` nel logo di Idealista).
- Gli ID degli annunci di Idealista, Casa.it e Wikicasa e i numeri delle foto diventano numeri di
  fantasia della stessa lunghezza, uguali in tutte le email del lotto. Gli ID provvisori
  `h-<hash>` di Immobiliare.it si ricalcolano dal titolo nuovo quando rigeneri gli expected.
- Le descrizioni degli annunci diventano "Descrizione di esempio dell'annuncio.", seguita solo
  dalle parole dell'asta che i parser leggono (tribunale, procedura con un numero di fantasia,
  lotto, data). Se una descrizione non si trova nell'HTML il comando lo dice: sostituiscila a mano.
- Un luogo reale rimasto blocca l'esempio, come un nome. Elenca anche le frazioni, le zone e le
  vie che compaiono nei titoli: il comando sostituisce solo quello che elenchi.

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
