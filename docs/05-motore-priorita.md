# 5. Motore di priorità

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
