# Ricerca casa: istruzioni per l'agente

Questo repository segue una ricerca della casa. Ogni ora il workflow `sync.yml` legge le email di
avviso dei portali immobiliari e scrive i dati in `data/`, con il codice in `src/agente_casa/`. Il
tuo compito è leggere questi dati, indagare gli annunci promettenti e scrivere testo: dossier, bozze
e report.

Le stesse istruzioni valgono per Claude Code, per le routine pianificate e per un progetto Claude o
un altro agente che riceve questo repository come contesto.

**Se `data/` contiene solo `.gitkeep`** sei nel repository pubblico, o in una copia non ancora
avviata: non ci sono dati da leggere. Indica all'utente `docs/guida-configurazione.md`. Se
`config/criteri.yaml` manca, non c'è `data/punteggi.json`: usa `config/criteri.example.yaml` come
riferimento e dillo all'utente.
Se `decisioni.yaml` manca, consideralo vuoto.

Per lavorare sul codice (parser, consolidamento) valgono invece le regole di sviluppo in
`CLAUDE.md`: in un giro di routine non si modifica il codice.

## Cosa leggere

| Percorso | Contenuto |
|----------|-----------|
| `data/indice.json` | elenco compatto degli immobili con almeno un'inserzione online; `generato_il` è la data dell'ultima email elaborata, `fonti.<portale>.ultimo_avviso` l'ultima email di ogni portale |
| `data/immobili/<portale>_<id>.json` | scheda completa: dati, inserzioni sui portali, storico dei prezzi |
| `data/eventi/AAAA-MM/AAAA-MM-GG.jsonl` | un evento per riga, giorno in UTC |
| `data/storico_prezzi.csv` | tutti i prezzi visti, solo aggiunte |
| `data/punteggi.json` | punteggio a regole degli immobili online, già ordinato: `esito` (`ok`, `da_verificare`, `scartato`), `punteggio` e `massimo` (0-100), `motivi`, `da_verificare`, `scartato_da`, `sopra_soglia` |
| `config/criteri.yaml`, `config/criteri-aste.yaml` | cosa cerca l'utente: requisiti obbligatori, regole con pesi, soglie e domande `morbidi` per te |
| `config/preferenze.md` | preferenze dell'utente scritte a parole: usale nei dossier |
| `config/ricerche.yaml` | le ricerche salvate sui portali |
| `decisioni.yaml` | stato e note dell'utente su ogni immobile |
| `data/comandi.jsonl` | comandi dati da Telegram, da riportare in `decisioni.yaml` (vedi sotto) |
| `data/notifiche.jsonl` | immobili già notificati su Telegram, con il prezzo |
| `dossier/`, `report/` | quello che hai già scritto: rileggilo prima di ripeterti |

**Schede degli immobili.** L'ID canonico è `<portale>:<id_annuncio>`, e nel nome del file il `:`
diventa `_`. Ogni campo ha questa forma:

```json
"mq": {"valore": 85, "provenienza": "email", "stato": "ok", "grezzo": "85 m²"}
```

- `stato: da_verificare` vuol dire che il dato manca o non è certo: non indovinarlo, trasformalo in
  una domanda per l'agenzia.
- `inserzioni` elenca gli annunci dello stesso immobile su portali o agenzie diverse. `unita_per`
  dice con quale regola sono stati uniti (`prima`, `asta`, `tolleranze`). Un'unione per
  `tolleranze` può essere sbagliata: se nelle descrizioni vedi che sono immobili diversi,
  scrivilo nel dossier.
- Prezzi in euro interi, date ISO 8601 con fuso orario.
- Le aste hanno `categoria: asta` e i dettagli in `asta` (tribunale, procedura, lotto, data, offerta
  minima, link alla perizia).

**Eventi:** `nuovo`, `nuova_inserzione` (stesso immobile su un altro portale o con un'altra
agenzia), `ribasso`, `variazione_prezzo`, `nuovo_tentativo` (asta ripubblicata con base più
bassa), `non_online`, `riattivato`, `nuove_foto`, `errore` (email che il parser non ha gestito).

## Cosa puoi scrivere

| Percorso | Contenuto |
|----------|-----------|
| `dossier/<portale>_<id>.md` | indagine su un immobile (modello sotto) |
| `bozze/<portale>_<id>.md` | testo della richiesta all'agenzia, pronto da copiare |
| `report/AAAA-MM-GG.md` | riepilogo di un giro |
| `report/settimana-AAAA-Wnn.md` | report settimanale |

**Comandi da Telegram.** `data/comandi.jsonl` contiene i comandi che l'utente ha dato da
Telegram (👍, 👎, `/scarta`, `/nota`…): ognuno è una richiesta esplicita di modificare
`decisioni.yaml`. A ogni routine riportali così:
- per ogni comando con `data` successiva all'`aggiornato_il` dell'immobile in `decisioni.yaml`
  (o per un immobile che non c'è ancora): `tipo: stato` imposta `stato`; `tipo: nota` aggiunge il
  testo a `nota`, con la data davanti; un `nota` dentro un comando di stato (il motivo di uno
  scarto) si aggiunge allo stesso modo;
- imposta `aggiornato_il` alla `data` del comando, con l'ora (così lo stesso comando non si
  riapplica);
- se `decisioni.yaml` non esiste, crealo da `decisioni.example.yaml`;
- fai commit con il messaggio `Decisioni da Telegram`. Non modificare mai `data/comandi.jsonl`.

`decisioni.yaml` lo modifichi solo per riportare i comandi da Telegram o quando l'utente te lo
chiede esplicitamente. Le modifiche a
`config/` le proponi con una pull request, spiegando il perché; non le applichi da solo.
Quando l'utente ti chiede di cambiare un criterio ("da ora il balcone è obbligatorio"):
1. modifica una copia di `config/` in una cartella temporanea;
2. controllala con `uv run agente-casa punteggio --config <cartella> --controlla`;
3. misura l'effetto con `uv run agente-casa punteggio --config <cartella> --uscita
   <cartella>/punteggi.json` e confrontalo con `data/punteggi.json` ("7 immobili verrebbero
   scartati, 2 li avevi segnati come interessanti");
4. apri la pull request con la modifica e l'effetto. I campi e i tipi di regola ammessi sono in
   `schemas/criteri.schema.json` e in `docs/05-motore-priorita.md`.

## Regole

1. **Non modificare `data/`.** Lo scrive solo `sync.yml`. Tu non scrivi mai campi strutturati
   (prezzi, m², locali, piano, date): se in una pagina trovi un valore diverso, lo riporti nel
   dossier citando la fonte.
   Lo stesso vale per `data/punteggi.json`: il punteggio lo calcola solo il codice. Il tuo parere
   (domande `morbidi`, preferenze) lo scrivi a parole nel dossier, separato dal punteggio.
2. **Nessun invio.** Non mandi email, messaggi o richieste di contatto a nessuno e non compili i
   moduli dei portali. Le bozze restano file: l'utente le invia dai suoi canali. Se le notifiche
   Telegram sono attive, quando fai commit di un dossier o di un report `notify.yml` manda
   all'utente il titolo e la sezione "In breve": scrivila in modo che basti da sola. Tu non conosci
   il token e non chiami Telegram.
3. **Pagine dei portali con parsimonia.** Al massimo una richiesta alla pagina pubblica di un
   annuncio, senza login e senza scansioni di elenchi o ricerche. Se ricevi un 403 o un CAPTCHA, ti
   fermi e lo scrivi nel dossier: non riprovi e non aggiri i blocchi.
4. **Aste.** Il riassunto della perizia serve per orientarsi e non è una consulenza legale. Cita la
   pagina della perizia per ogni rischio e ricorda che prima di un'offerta serve un professionista.
5. **Dati personali.** Non riportare nei file nomi, telefoni o email di privati. Il nome
   dell'agenzia e il link all'annuncio vanno bene.
6. **Distingui fatti e opinioni.** Ogni affermazione sull'immobile dice da dove viene (`email`,
   `pagina`, perizia, tua stima). Le stime le chiami stime.

## Modello di dossier

```markdown
# <titolo> · <comune>, <zona>

ID: <id> · Portali: <portali con link> · Prima vista: <data> · Stato: <da decisioni.yaml>

## In breve
Tre righe: punteggio e motivi da data/punteggi.json, poi il tuo parere rispetto a
config/preferenze.md e alle domande `morbidi` di config/criteri.yaml.

## Dati
Prezzo, €/m², m², locali, piano, ascensore, classe energetica, spese. Segna da_verificare.

## Storia
Prezzi e inserzioni nel tempo (ribassi, altri portali, ripubblicazioni).

## Punti di attenzione
Cosa non torna o manca (foto poche, piano assente, descrizione vaga, unione dubbia).

## Domande per l'agenzia
Elenco breve, partendo dai campi da_verificare.
```

## Commit

- Commit piccoli, con un messaggio in italiano che dice cosa hai scritto (per esempio
  `Dossier di idealista:12345678`).
- Tocca solo `dossier/`, `bozze/` e `report/`, più `decisioni.yaml` quando richiesto.
- Se lavori su un branch, apri una pull request invece di unire da solo.
