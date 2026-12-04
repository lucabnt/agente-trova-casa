# 5. Motore di priorità

> **Superato in parte da [doc 9, D13](09-decisioni.md) (28/11/2026).** Il punteggio è solo a regole: i criteri morbidi non lo modificano, sono domande a cui l'agente risponde nel dossier. Il linguaggio in vigore, con i campi e i tipi di regola ammessi, è nella [sezione 5.8](#58-linguaggio-in-vigore-d13).

> **Ruolo del motore:** i criteri e il punteggio fanno la **selezione rapida**: decidono in pochi secondi dove l'agente deve concentrarsi. Il giudizio finale sugli annunci promettenti lo dà l'**agente investigatore** ([doc 8](08-tempo-reale-e-agente.md)), che usa i criteri come bussola e può discostarsene spiegando perché.

## 5.1 Le tre fasi della valutazione

```mermaid
flowchart LR
  A[Annuncio normalizzato] --> F{Filtri obbligatori}
  F -- non rispettato --> X[scartato<br/>con motivo]
  F -- rispettato --> R[Punteggio a regole<br/>0-100, deterministico]
  R --> L[Criteri morbidi LLM<br/>da -15 a +15, con motivazione]
  L --> S[Punteggio finale + spiegazione]
  S --> T{Soglie}
  T -- ≥ notifica --> N[notifica immediata]
  T -- ≥ riepilogo --> D[nel riepilogo]
  T -- sotto --> K[solo nel tracker]
```

1. **Filtri obbligatori:** regole booleane. Basta una regola non rispettata e l'annuncio viene scartato, con il motivo in `escluso_da`. Un dato mancante (es. piano non indicato) **non** scarta l'annuncio ma lo segna `da_verificare`.
2. **Punteggio a regole:** somma pesata di criteri misurabili, normalizzata a 100. Le regole sono veloci e gratuite e danno sempre lo stesso risultato.
3. **Criteri morbidi con l'LLM:** solo per gli annunci che superano la soglia minima, così si limitano i costi. L'LLM riceve la descrizione, i dati e, in seguito, anche le foto. Restituisce un JSON con l'aggiustamento per ogni criterio e una motivazione breve.

## 5.2 Linguaggio dei criteri

I criteri stanno in `config/criteri.yaml` (esempio completo in [config/criteri.example.yaml](../config/criteri.example.yaml)).

```yaml
obbligatori:
  - campo: prezzo
    max: 320000
  - campo: piano
    non_in: [seminterrato, terra]
    se_mancante: da_verificare

punteggio:
  - nome: prezzo_mq_vs_zona
    tipo: scala            # più basso = meglio
    campo: prezzo_mq_rel_zona
    da: 1.15               # 15% sopra la mediana → 0
    a: 0.85                # 15% sotto → pieno
    peso: 25
  - nome: distanza_lavoro
    tipo: distanza
    verso: {lat: 45.47, lon: 9.19}
    modo: bici             # in linea d'aria nell'MVP, poi tempi reali
    ottimo_min: 10
    zero_min: 30
    peso: 20

morbidi:
  - nome: luminosita
    domanda: "L'appartamento è descritto o mostrato come luminoso? Esposizione?"
    range: [-5, 5]
  - nome: segnali_allarme
    domanda: "Ci sono segnali d'allarme (nuda proprietà, asta, occupato, abusi, 'da ristrutturare' nascosto)?"
    range: [-15, 0]

soglie:
  min_per_llm: 40
  riepilogo: 60
  indagine: 70        # sopra questa soglia parte l'agente investigatore
  notifica: 85        # verdetto finale dell'agente, non solo punteggio a regole
```

Tipi di regola previsti nell'MVP:
- `scala`: lineare tra due valori
- `soglia`: punti pieni oltre un valore
- `bool`: ha / non ha
- `enum`: punti per ogni valore, es. classe energetica A→10, G→0
- `distanza`: da un punto di riferimento
- `parole_chiave`: bonus o malus se il testo contiene certe parole

## 5.3 Spiegazione del punteggio

Ogni punteggio ha una spiegazione leggibile, che finisce nella colonna `motivi` e nel riepilogo:

> **82** · prezzo/m² -9% rispetto alla zona (+19) · 14' in bici dal lavoro (+15) · balcone (+8) · classe E (+3) · LLM: "luminoso, doppia esposizione" (+4), "spese condominiali non indicate" (−2)

## 5.4 Modificare i criteri

**A mano:** modifichi `criteri.yaml`, fai un commit, e la GitHub Action `rescore` parte da sola.

**In chat, con l'agente operatore (Claude Code):**
1. Scrivi: "da ora il balcone è obbligatorio" oppure "mi interessa meno la distanza dal lavoro, più il verde".
2. L'agente propone la modifica al YAML e ne mostra l'impatto: "con questa modifica 7 annunci attivi verrebbero scartati, tra cui 2 che hai segnato come interessanti".
3. Tu confermi, e l'agente fa il commit e avvia `rescore`.

**Regole sul ricalcolo:**
- Il ricalcolo si fa solo sugli annunci con stato `nuovo`, `da_valutare` o `interessante`.
- **Non cambia mai lo stato** scelto da te: un annuncio `contattato` che con i nuovi criteri verrebbe scartato riceve solo una nota.
- Per non pagare di nuovo l'LLM, la valutazione dei criteri morbidi resta in cache e viene rifatta solo se cambiano le domande dei criteri morbidi.
- Ogni riga registra `criteri_versione` (hash del file), così si può sempre ricostruire perché aveva quel punteggio.

## 5.5 Profili (facoltativo)

Si possono tenere più profili di criteri, per esempio `casa_comprare.yaml` e `casa_affitto_temporaneo.yaml`, collegati a ricerche diverse in `ricerche.yaml` con `profilo: <nome>`.

## 5.6 Imparare dalle tue scelte (fase 6)

Gli stati che assegni sono un segnale: `scartato` contro `interessante`. Periodicamente l'agente confronta i punteggi con le tue scelte e propone di ritoccare i pesi ("hai scartato 9 annunci su 10 con le spese condominiali sopra i 200 €/mese: vuoi aggiungere un filtro?"). **Propone soltanto, non cambia nulla da solo.**

## 5.7 Contesto della zona

`prezzo_mq_rel_zona` si calcola dalla mediana del prezzo al m² degli annunci visti negli ultimi 90 giorni nella stessa zona canonica, quando sono almeno 8. Sotto quella soglia si usa un valore di riferimento in `config/zone/<comune>.yaml` (es. le quotazioni OMI dell'Agenzia delle Entrate, inserite a mano).

## 5.8 Linguaggio in vigore (D13)

Esempi completi: [config/criteri.example.yaml](../config/criteri.example.yaml) e [config/criteri-aste.example.yaml](../config/criteri-aste.example.yaml). Lo schema JSON è in [schemas/criteri.schema.json](../schemas/criteri.schema.json). Per controllare un file: `uv run agente-casa punteggio --controlla`.

**Obbligatori.** Ogni voce ha un `campo` e un solo operatore: `uguale`, `min` e/o `max`, `in`, `non_in`, `contiene`, `non_contiene`. Con `se_mancante: scarta` un dato mancante scarta l'immobile; altrimenti lo segna `da_verificare`.

**Regole del punteggio.** Ognuna ha `nome`, `tipo` e `peso`; il totale è normalizzato a 100.

| `tipo` | Parametri | Punti |
|--------|-----------|-------|
| `scala` | `campo`, `da`, `a` | 0 a `da`, pieni ad `a`, lineare in mezzo (vale anche con `da` > `a`) |
| `soglia` | `campo`, `min` oppure `max` | pieni se rispettata, altrimenti 0 |
| `bool` | `condizioni` (come gli obbligatori) | pieni se tutte vere |
| `enum` | `campo`, `valori` (da 0 a 1) | la frazione del valore; un valore non elencato vale 0 |
| `parole_chiave` | `bonus`, `malus` | metà senza parole trovate; i bonus alzano, i malus abbassano |

Una regola su un dato mancante vale 0 e compare in `da_verificare`; `massimo` dice quanto varrebbe il punteggio se quei dati fossero favorevoli. L'esito (`ok`, `da_verificare`, `scartato`) dipende solo dagli obbligatori.

**Campi.**

| Gruppo | Campi |
|--------|-------|
| Immobile | `categoria`, `tipologia`, `comune`, `zona`, `indirizzo`, `inserzionista`, `prezzo`, `prezzo_precedente`, `prezzo_mq`, `mq`, `locali`, `camere`, `bagni`, `piano` (terra e rialzato = 0, seminterrato = -1), `ascensore`, `box`, `classe_energetica`, `spese_condominiali_mese`, `numero_foto`, `visita_virtuale`, `testo` (titolo e descrizione) |
| Calcolati | `prezzo_mq_rel_zona` (1,0 = mediana della zona negli ultimi 90 giorni, con almeno 8 immobili; altrimenti del comune), `ribasso_pct`, `giorni_online`, `numero_portali` |
| Aste | `prezzo_base`, `offerta_minima`, `offerta_minima_mq_rel_zona`, `tentativo`, `occupazione` (`libero`, `occupato`), `giorni_alla_scadenza_offerte` |

**Non ancora disponibili:** `distanza` (servono le coordinate, che le email non hanno), `contratto` (le ricerche sono di vendita), `esterno` (per balcone e terrazzo usa `parole_chiave`).

**Altre sezioni.** `profilo` (obbligatorio) è il nome del profilo, `versione_schema` vale 1. `soglie` (`riepilogo`, `indagine`, `notifica`; predefinite 30, 40, 40) finisce in `sopra_soglia` di `data/punteggi.json`; `verde` e `giallo` (predefinite `notifica` + 10 e + 5) decidono il pallino 🟢 / 🟡 / ⚪ degli avvisi su Telegram e finiscono in `criteri.<categoria>.pallini` di `data/punteggi.json`; `agente-casa punteggio` avvisa se nessun immobile delle ricerche arriva a `indagine` o `notifica`, distinguendo le soglie irraggiungibili con i dati presenti. `notifica` decide cosa arriva su Telegram (D14). Di `notifiche` il codice legge `silenzio_notturno` e `link_email` (D14). `morbidi` (`nome`, `domanda`) sono domande per l'agente. Con `quando` (un elenco di condizioni come gli obbligatori, tutte vere) un morbido è un **segnale** (D17): se scatta, il suo nome e le condizioni finiscono in `segnali` di `data/punteggi.json` e l'agente deve rispondere nel dossier. Un dato mancante non fa scattare il segnale; punteggio ed esito non cambiano. `riepilogo`, `indagine` e `promemoria_scadenza_giorni` li leggono l'agente e i workflow futuri. Un campo non previsto in qualsiasi sezione è un errore.

**Uscita.** `data/punteggi.json`, con gli immobili online ordinati per esito e punteggio; si ricalcola a ogni giro di `sync.yml` e a ogni commit su `config/criteri.yaml` o `config/criteri-aste.yaml`. La data di riferimento è l'ultima email elaborata, quindi stessi dati e stessi criteri danno lo stesso file.
