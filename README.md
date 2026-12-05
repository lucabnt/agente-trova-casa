# Agente Casa

Un agente che segue la ricerca della casa al posto tuo, a partire dalle **email di avviso** dei
portali immobiliari italiani (oggi Immobiliare.it, Idealista, Casa.it e Wikicasa).

- Legge gli avvisi che arrivano a un Gmail dedicato, in **sola lettura**, **senza scansionare i
  portali** e senza login.
- Unisce gli annunci dello stesso immobile su portali e agenzie diversi, tiene lo storico dei prezzi
  e segnala nuovi immobili, ribassi, ritorni online e nuovi tentativi d'asta.
- Applica i **tuoi criteri** (un file YAML) con un punteggio a regole, deterministico e spiegato.
- Dà i dati a un **agente** (Claude Code o un altro) che scrive dossier, bozze per le agenzie e
  report, anche con routine pianificate.
- Facoltativo: notifiche su **Telegram**, con i pulsanti 👍 / 👎 e comandi come `/scarta`.
- Facoltativo: giri a cadenza regolare con **cron-job.org**, perché l'orario pianificato di GitHub
  può ritardare o saltare.

Tutto gira su **GitHub Actions** e in file versionati: nessun server, nessuna chiave API a
pagamento. cron-job.org, se lo usi, avvia soltanto il workflow. L'agente non invia mai messaggi ad
agenzie o ad altri: le bozze le mandi tu.

> **In English.** An agent that follows your house hunt in Italy from the email alerts of
> Italian property portals (Immobiliare.it, Idealista, Casa.it, Wikicasa). A GitHub Actions
> workflow reads the alerts from a dedicated Gmail account (read-only), merges duplicate listings
> across portals, keeps the price history and scores each property with your rules. An AI agent
> such as Claude Code then writes reports and drafts that you send yourself. Everything runs in a
> private copy of this repository: this public one contains no personal data. Documentation is
> in Italian; start from the [setup guide](docs/guida-configurazione.md).

![Schema architetturale](docs/architettura.svg)

## Come si usa

Questo repository è **pubblico e non contiene dati di nessuno**. Per la tua ricerca ne fai una
**copia privata**: lì un workflow orario legge Gmail e scrive i dati in `data/`, e la copia intera
diventa il contesto del tuo agente.

**→ [Guida alla configurazione](docs/guida-configurazione.md)**, passo per passo: copia privata,
Gmail e filtri, avvisi sui portali, Google Cloud, criteri, primo giro, cadenza regolare, agente,
Telegram, problemi frequenti.

In breve:

```powershell
git clone <URL di questo repository> ricerca-casa
cd ricerca-casa
git remote rename origin upstream
git remote add origin https://github.com/<tuo-utente>/ricerca-casa.git   # repository PRIVATO
git push -u origin main
uv sync
uv run agente-casa gmail-token --client <client OAuth .json>   # credenziali in .env
uv run agente-casa inizializza                                  # config/ dagli esempi
```

Poi i segreti Gmail nella copia privata e **Actions → sync → Run workflow**. Se i giri orari
arrivano in ritardo, falli avviare da [cron-job.org](docs/guida-configurazione.md#cadenza-regolare-con-cron-joborg-facoltativo).
Infine dai la copia privata, e solo quella, al tuo agente come contesto (passo 7 della guida).

> I dati della ricerca (indirizzi, prezzi, criteri, budget) non devono mai finire in un repository
> pubblico. Per questo `sync.yml` non gira se il repository è pubblico, e `ci.yml` fallisce se nel
> repository pubblico compaiono dati.

## Cosa c'è nel repository

| Percorso | Contenuto |
|----------|-----------|
| `src/agente_casa/` | parser degli avvisi, doppioni, consolidamento, punteggio, Gmail, Telegram |
| `AGENTS.md`, `CLAUDE.md` | istruzioni per l'agente (e, in `CLAUDE.md`, per chi sviluppa il codice) |
| `routine/` | prompt delle esecuzioni pianificate dell'agente |
| `config/*.example.*` | esempi di criteri, ricerche e preferenze; `agente-casa inizializza` li copia |
| `.github/workflows/` | `sync.yml` (ogni ora, a ogni commit sui criteri e su richiesta, anche da cron-job.org), `notify.yml` (dossier e report su Telegram), `ci.yml` (test) |
| `data/`, `dossier/`, `bozze/`, `report/` | vuoti qui; nella copia privata li scrivono il workflow e l'agente |
| `schemas/` | JSON Schema dei dati e dei criteri, generati dai modelli |
| `tests/` | test, con email di avviso reali ripulite dal sanificatore |
| `docs/` | guida, decisioni e documenti di progettazione |
| `PRIVACY.md` | informativa sulla privacy dell'app OAuth |
| `SECURITY.md`, `CONTRIBUTING.md` | come segnalare una vulnerabilità e come contribuire |

## Limiti attuali

- Portali: solo Immobiliare.it, Idealista, Casa.it (nuovi annunci e riepiloghi) e Wikicasa (nuovi
  annunci); Subito è previsto.
- Per Immobiliare.it le email hanno solo un link di tracciamento personale: gli annunci restano
  senza link (facoltativo nelle notifiche Telegram).
- Classe energetica, spese condominiali e spesso il piano non ci sono nelle email: restano "da
  verificare". Per le aste mancano quasi sempre offerta minima e termine.
- Nessuna distanza dal lavoro: le email non hanno le coordinate.
- Il cron di GitHub non è puntuale: può ritardare di ore o saltare dei giri. Per una
  cadenza regolare serve un avvio esterno ([cron-job.org](docs/guida-configurazione.md#cadenza-regolare-con-cron-joborg-facoltativo)).
- I comandi da Telegram si leggono a ogni giro.
- Nessun arricchimento dalla pagina dell'annuncio, per ora: i dati vengono solo dalle email.

## Documentazione

| Documento | Contenuto |
|-----------|-----------|
| [Guida alla configurazione](docs/guida-configurazione.md) | **da qui si parte** |
| [Novità](CHANGELOG.md) | le versioni e cosa fare nella tua copia privata quando aggiorni |
| [Contribuire](CONTRIBUTING.md) | ambiente di sviluppo, esempi ripuliti, parser e pull request |
| [Sicurezza](SECURITY.md) | segnalazioni private, permessi e cosa fare se un segreto esce |
| [Registro delle decisioni](docs/09-decisioni.md) | le scelte in vigore: prevale sui documenti 1-8 |
| [Motore di priorità](docs/05-motore-priorita.md) | criteri e punteggio; il linguaggio in vigore è nella sezione 5.8 |
| [Struttura delle email di avviso](docs/10-formato-email-avvisi.md) | tipi di email, campi e marcatori di Immobiliare.it, Idealista, Casa.it e Wikicasa |

Documenti di progettazione iniziali, superati in parte dal registro delle decisioni:
[requisiti](docs/01-requisiti.md), [architettura](docs/02-architettura.md),
[account e sicurezza](docs/03-account-e-sicurezza.md),
[ricerche multi-piattaforma](docs/04-ricerche-multipiattaforma.md),
[piano di implementazione](docs/06-piano-implementazione.md),
[rischi e conformità](docs/07-rischi-e-conformita.md),
[tempismo e agente investigatore](docs/08-tempo-reale-e-agente.md).

## Sviluppo

```powershell
uv sync
uv run pytest
uv run ruff check . ; uv run ruff format --check .
```

Le regole di sviluppo sono in [CLAUDE.md](CLAUDE.md): nessun dato personale nei file committati
(gli esempi passano da `agente-casa sanifica` e `tests/test_privacy.py` deve restare verde), campi
strutturati solo dai parser deterministici, nessun invio di messaggi ad altri. Per contribuire
leggi [CONTRIBUTING.md](CONTRIBUTING.md); le vulnerabilità si segnalano in privato
([SECURITY.md](SECURITY.md)).

## Licenza

[MIT](LICENSE).
