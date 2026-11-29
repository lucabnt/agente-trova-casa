# Routine giornaliera (07:00, 13:00, 19:00)

Segui le istruzioni di `AGENTS.md` in questo repository (Claude Code le legge tramite `CLAUDE.md`).

0. Se `data/comandi.jsonl` ha comandi non ancora riportati, riportali in `decisioni.yaml` come
   spiegato in `AGENTS.md` ("Comandi da Telegram") e fai un commit a parte.
1. Leggi `report/` e trova l'ultimo riepilogo: le novità da guardare sono gli eventi in
   `data/eventi/` successivi alla sua ora. Se non c'è nessun riepilogo, guarda le ultime 24 ore.
2. Se `data/indice.json` ha `generato_il` più vecchio di 6 ore, scrivilo in cima al riepilogo:
   la sincronizzazione o gli avvisi dei portali potrebbero essere fermi.
3. Tra gli immobili con eventi `nuovo`, `ribasso`, `nuova_inserzione`, `nuovo_tentativo` e
   `riattivato`, prendi da `data/punteggi.json` quelli con esito `ok` o `da_verificare` e
   `"indagine"` in `sopra_soglia` e `suggerimento: false`, dal punteggio più alto. Salta quelli con `stato: scartato` in
   `decisioni.yaml`. Se `data/punteggi.json` manca, usa i requisiti obbligatori di
   `config/criteri.yaml` e scrivi nel riepilogo che il punteggio non è attivo.
4. Per i 5 più promettenti, al massimo:
   - scrivi o aggiorna `dossier/<portale>_<id>.md` con il modello di `AGENTS.md`, seguendo
     "Ragionare oltre il punteggio": rispondi ai `segnali` e spiega le anomalie (per esempio un
     prezzo molto sotto la zona);
   - se l'immobile è davvero in linea con i criteri e con `config/preferenze.md`, scrivi
     `bozze/<portale>_<id>.md` con la richiesta all'agenzia, partendo dalle domande del dossier.
     Se il tuo parere è "probabilmente non adatto", niente bozza.
5. Scrivi `report/AAAA-MM-GG.md` (se il file esiste già, aggiungi in fondo una sezione
   `## HH:MM` con le sue sottosezioni). Comincia con `In breve`: due o tre righe che bastano da
   sole (quanti immobili da approfondire, l'avviso sulla sincronizzazione se c'è), perché su
   Telegram arriva solo l'ultima. Poi:
   - per ogni immobile: punteggio, i due motivi principali, il prezzo, il link al dossier e il
     tuo parere in una riga (separa "probabilmente non adatti", con il motivo);
   - a parte gli eventi `errore`, con il numero di email non gestite;
   - a parte le aste, con il termine per le offerte;
   - in fondo, sotto "Suggerimenti dei portali (fuori dalla ricerca)", gli immobili nuovi con
     `suggerimento: true` ed esito diverso da `scartato`: una riga ciascuno con punteggio, prezzo e
     link, senza dossier né bozza. Se ci sono solo suggerimenti, scrivi che dalle ricerche non è
     arrivato nulla.
6. Fai commit dei file scritti. Se non c'è nessuna novità, non scrivere niente e non fare commit.
