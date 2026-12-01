# Routine giornaliera (07:00, 13:00, 19:00)

Segui le istruzioni di `AGENTS.md` in questo repository (Claude Code le legge tramite `CLAUDE.md`).

Prima di cominciare aggiorna i riferimenti con
`git fetch origin '+refs/heads/*:refs/remotes/origin/*'` ed elenca i branch non ancora uniti con
`git branch -r --no-merged origin/main`. Report, dossier e bozze di un giro precedente possono essere
solo lì: trovali con `git ls-tree -r --name-only origin/<branch> report dossier bozze` e leggili con
`git show origin/<branch>:<file>`. Leggili e basta: non unire quei branch.

0. Se `data/comandi.jsonl` ha comandi non ancora riportati, riportali in `decisioni.yaml` come
   spiegato in `AGENTS.md` ("Comandi da Telegram") e fai un commit a parte. Non
   riportare di nuovo quelli già riportati nel `decisioni.yaml` di un branch non unito.
1. Leggi `report/`, su `main` e sui branch non uniti, e trova l'ultimo riepilogo giornaliero: le
   novità da guardare sono gli eventi in `data/eventi/` successivi alla sua ora. Se non c'è nessun riepilogo, guarda le ultime 24 ore.
2. Se `data/indice.json` ha `generato_il` più vecchio di 6 ore, scrivilo in cima al riepilogo:
   la sincronizzazione o gli avvisi dei portali potrebbero essere fermi.
3. Tra gli immobili con eventi `nuovo`, `ribasso`, `nuova_inserzione`, `nuovo_tentativo` e
   `riattivato`, prendi da `data/punteggi.json` quelli con esito `ok` o `da_verificare` e
   `"indagine"` in `sopra_soglia` e `suggerimento: false`, dal punteggio più alto.
   Salta quelli con `stato: scartato` in `decisioni.yaml`. Se `data/punteggi.json` manca, usa i requisiti obbligatori di
   `config/criteri.yaml` e scrivi nel riepilogo che il punteggio non è attivo.
   Aggiungi poi gli immobili **senza dossier** (né su `main` né sui branch non uniti) che passano lo
   stesso filtro anche senza eventi recenti: succede dopo un cambio di criteri o soglie, o quando un
   giro ne aveva più di 5.
4. Per i 5 più promettenti, al massimo (prima quelli con eventi, poi quelli senza dossier):
   - scrivi o aggiorna `dossier/<portale>_<id>.md` con il modello di `AGENTS.md`, seguendo
     "Ragionare oltre il punteggio": rispondi ai `segnali` e spiega le anomalie (per esempio un
     prezzo molto sotto la zona);
   - se l'immobile è davvero in linea con i criteri e con `config/preferenze.md`, scrivi
     `bozze/<portale>_<id>.md` con la richiesta all'agenzia, partendo dalle domande del dossier.
     Se il tuo parere è "probabilmente non adatto", niente bozza.
5. Scrivi `report/AAAA-MM-GG.md`. Su Telegram il riepilogo arriva una volta al giorno, quando il
   file nasce:
   - **primo giro del giorno** (il file non esiste): comincia con `## In breve`, due o tre righe che
     bastano da sole e coprono tutto dal riepilogo precedente, compresi i giri successivi di quel
     giorno: quanti immobili nuovi, quali da approfondire, l'avviso sulla sincronizzazione se c'è,
     quanti branch con report non uniti ci sono. Se citi un immobile, metti il link all'annuncio se
     c'è;
   - **giri successivi** (il file esiste): aggiungi in fondo una sezione `## HH:MM` con le sue
     sottosezioni, senza `In breve`. Non arriva su Telegram: rientra nel riepilogo di domani. I
     dossier invece arrivano a ogni giro.

   Nel report, poi:
   - per ogni immobile: punteggio, i due motivi principali, il prezzo, il link all'annuncio
     (se c'è) e al dossier e il tuo parere in una riga (separa "probabilmente non adatti", con il motivo);
   - a parte gli eventi `errore`, con il numero di email non gestite;
   - a parte le aste, con il termine per le offerte;
   - in fondo, sotto "Suggerimenti dei portali (fuori dalla ricerca)", gli immobili nuovi con
     `suggerimento: true` ed esito diverso da `scartato`: una riga ciascuno con punteggio, prezzo e
     link, senza dossier né bozza. Se ci sono solo suggerimenti, scrivi che dalle ricerche non è
     arrivato nulla.
6. Fai commit dei file scritti e il push come indicato in `AGENTS.md` ("Commit"). Se non c'è nessuna
   novità né un immobile da indagare del punto 3, non scrivere niente e non fare commit. Eccezione:
   al primo giro del giorno scrivi comunque il report se l'ultimo ha sezioni `## HH:MM` aggiunte
   dopo il suo `In breve`, perché non sono ancora arrivate su Telegram.
