# 4. Ricerche multi-piattaforma

> **Progettazione iniziale, non ancora realizzata.** Il generatore dei link per i portali non c'è: le ricerche si creano a mano su ogni portale e `config/ricerche.yaml` le elenca soltanto (passo 3 della [guida](guida-configurazione.md)). Le email non lette dal parser non ricevono l'etichetta `casa/errore`: restano in `data/email_errori.txt` (doc 9, D7).

Il problema: oggi la stessa ricerca va ricreata a mano su 5 portali, ognuno con filtri e nomi delle zone diversi. Quando cambi idea (budget, zone), la devi rifare dappertutto.

La soluzione: **una sola definizione della ricerca** (`config/ricerche.yaml`), da cui si generano le ricerche per ogni portale.

## 4.1 Definizione unica

Vedi [config/ricerche.example.yaml](../config/ricerche.example.yaml). Contiene:
- `id`, `contratto` (vendita o affitto), `tipologie`
- `comune` e `zone`, sia come elenco di quartieri sia come poligono o raggio
- `prezzo_max`, `mq_min`, `locali_min`
- eventuali `filtri_portale` dove il portale li supporta (ascensore, piano, ecc.)

**Principio: ricerche larghe sui portali, selezione fine nell'agente.** I filtri dei portali sono rozzi e incoerenti tra loro (un annuncio senza piano indicato viene escluso dal filtro "piano"). Sui portali conviene impostare solo i vincoli certi (contratto, zona, prezzo con un margine del +10%, superficie minima con un margine del -10%). Tutto il resto lo valuta il [motore di priorità](05-motore-priorita.md).

## 4.2 Traduzione per ogni portale

Per ogni portale c'è un modulo `searches/builders/<portale>.py`:

```python
class SearchBuilder(Protocol):
    portale: str
    def build_url(self, ricerca: Ricerca) -> str: ...
    def zone_map(self) -> dict[str, str]:  # zona canonica -> id o slug del portale
        ...
```

- **Zone:** ogni portale ha i propri identificatori dei quartieri. Si mappano una volta sola in `config/zone/<comune>.yaml` (zona canonica → slug o id per portale). Dove un portale non ha quella zona, si usa la zona più ampia oppure la ricerca su mappa con il poligono.
- **Parametri dei link:** vanno ricavati in uno spike iniziale (fase 3), impostando i filtri a mano su ogni portale e leggendo il link che si ottiene. **Non vanno dati per scontati:** i portali li cambiano e il test `searches health` li verifica.

## 4.3 Livelli di automazione per salvare gli avvisi

| Livello | Come | Pro | Contro | Consigliato |
|---------|------|-----|--------|-------------|
| **0, lista di controllo** | `agente-casa searches build` genera una pagina o un'email con un link per portale e la voce "salva ricerca e attiva l'avviso giornaliero". Ci metti circa 5 minuti in tutto | Robusto, nessun rischio per l'account | Ci vogliono alcuni clic | ✅ default |
| **1, agente browser supervisionato** | Claude in Chrome (o il browser integrato), nel tuo browser dove sei già loggato: apre ogni link, clicca "Salva ricerca", imposta la frequenza degli avvisi, conferma. Tu guardi e approvi | Quasi zero clic | Interfacce che cambiano; si ferma davanti ai CAPTCHA (li risolvi tu); va fatto dal tuo PC | ✅ quando le ricerche sono tante o cambiano spesso |
| 2, automazione headless | Script Playwright con login automatico | Totalmente automatico | Viola i termini d'uso, scatena l'anti-bot, rischio di blocco dell'account, bisogna conservare le password | ❌ no |

Operazioni del livello 1 (prompt dell'agente operatore):
1. Leggere `ricerche.yaml` e generare i link.
2. Per ogni portale: aprire il link, verificare che i filtri mostrati corrispondano alla definizione, salvare la ricerca con il nome `casa:<id>`, impostare la frequenza degli avvisi (giornaliera o immediata), poi passare al portale successivo.
3. Aggiornare il foglio `fonti` con portale, id e data di creazione.
4. Fermarsi e chiedere a te davanti a login, CAPTCHA o finestre inattese.

## 4.4 Aggiornare una ricerca

Quando modifichi `ricerche.yaml`:
1. `searches build --diff` mostra quali portali vanno aggiornati.
2. Elimini le vecchie ricerche salvate (a mano, o con il livello 1) e salvi le nuove.
3. Nel foglio `fonti` la riga passa a `da_ricreare` e poi di nuovo a `ok` quando arriva il primo avviso.

## 4.5 Controllo delle fonti

`searches health` (ogni settimana e nel riepilogo):
- Se un portale non manda avvisi da più di `giorni_silenzio` (default 4), lo segnala: "Idealista non manda avvisi da 6 giorni: ricerca scaduta o filtri troppo stretti?"
- Calcola quanti annunci arrivano da ogni portale e quanti sono doppioni. Così scopri quale portale aggiunge davvero annunci nuovi e quali potresti abbandonare.
- Se una email arriva ma il parser estrae 0 annunci, la segna come `casa/errore`: probabilmente il portale ha cambiato il formato dell'email.

## 4.6 Portali supportati (prima versione)

| Portale | Avvisi email | Note |
|---------|--------------|------|
| Immobiliare.it | sì | il portale più ampio; molte agenzie pubblicano qui e su Idealista |
| Idealista | sì | anti-bot aggressivo: arricchimento minimo, fare affidamento soprattutto sull'email |
| Casa.it | sì | |
| Subito.it | sì | molti annunci di privati |
| Wikicasa | sì | |

Da valutare in seguito: siti delle agenzie locali principali (spesso pubblicano prima dei portali), gruppi Facebook (solo inserimento manuale con `add-url`).
