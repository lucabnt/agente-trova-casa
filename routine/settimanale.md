# Routine settimanale (domenica)

Segui le istruzioni di `AGENTS.md` in questo repository (Claude Code le legge tramite `CLAUDE.md`).

Scrivi `report/settimana-AAAA-Wnn.md` (settimana ISO appena conclusa). Comincia con
`## In breve`, due o tre righe che bastano da sole (su Telegram arriva solo quella; se citi un
immobile, metti il link all'annuncio se c'è), poi:

1. **Numeri della settimana:** nuovi immobili, ribassi, immobili tornati online o tolti, per
   portale e per ricerca (`inserzioni[].ricerche`). Conta a parte i suggerimenti dei portali
   (`suggerimento: true`): non sono risultati delle ricerche.
2. **Mercato:** prezzo al m² mediano per comune e zona, confrontato con le settimane precedenti
   (`data/storico_prezzi.csv`). Indica quanti immobili ci sono dietro ogni numero.
3. **Immobili da riguardare:** quelli in `decisioni.yaml` con stato `interessante` o
   `da_visitare` che hanno avuto eventi, e quelli non più online.
4. **Aste:** termini per le offerte nelle prossime due settimane.
5. **Salute delle fonti:** portali senza email da più di 4 giorni
   (`data/indice.json`, `fonti.<portale>.ultimo_avviso`), eventi `errore` della settimana, campi
   spesso `da_verificare` per portale.
6. **Punteggio e scelte dell'utente:** confronta `data/punteggi.json` con `decisioni.yaml`. Gli
   immobili `interessante` hanno punteggi alti? Quelli `scartato` hanno punteggi bassi?
   Se nessun immobile delle ricerche arriva a `indagine` o a `notifica` (lo dice anche
   `agente-casa punteggio`, con "attenzione"), scrivilo con il punteggio migliore e proponi soglie
   tarate sui punteggi reali.
7. **Proposte sui criteri:** se dai dati e dalle decisioni dell'utente emerge che un criterio
   scarta troppo o troppo poco, descrivi la modifica. Se nei dossier ricorre lo stesso motivo di
   "probabilmente non adatto" (per esempio prezzi bassi che erano case da ristrutturare), proponi
   un segnale (`morbidi` con `quando`) o una voce di `config/preferenze.md`. Se è chiara, apri una pull request su
   `config/` con la spiegazione; non applicarla da solo. Nella PR riporta l'effetto, misurato così:
   copia `config/` in una cartella temporanea, applica lì la modifica e lancia
   `uv run agente-casa punteggio --config <cartella> --uscita <cartella>/punteggi.json`; poi
   confronta con `data/punteggi.json` quanti immobili cambiano esito e quali tra quelli segnati
   in `decisioni.yaml`.

Fai commit del report e il push come indicato in `AGENTS.md` ("Commit").
