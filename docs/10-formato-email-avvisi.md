# 10. Struttura delle email di avviso

Analisi di un archivio reale di **1.906 email** ricevute tra il 28/10/2025 e il 27/11/2026:
- **489 da Immobiliare.it**;
- **1.417 da Idealista**.

Le ricerche salvate erano due, in due zone diverse; negli esempi i loro nomi sono sostituiti da `Ricerca A` e `Ricerca B`.

> L'archivio contiene dati personali: nome, indirizzo email, token delle ricerche, identificativi del destinatario e link di tracciamento personali. **Non va committato.** Gli esempi per i test si ricavano con il sanificatore ([doc 9, D4](09-decisioni.md#d4-dati-in-file-separati-per-autore)). Gli esempi qui sotto sono ricostruiti, con indirizzi di fantasia. Negli esempi di test comuni, vie, agenzie, ID degli annunci e descrizioni sono di fantasia: il sanificatore li sostituisce con `--luoghi` e un file di corrispondenze tenuto fuori dal repository ([CONTRIBUTING](../CONTRIBUTING.md#luoghi-di-fantasia)).

## 10.1 Confronto rapido

| Aspetto | Immobiliare.it | Idealista |
|---------|----------------|-----------|
| Mittente | `noreply@notifiche.immobiliare.it` | `nonrispondere@idealista.it` |
| MIME | `multipart/alternative` (testo + HTML) | `multipart/mixed` con solo HTML (a volte `multipart/related` con immagini incorporate) |
| Generatore del template | Braze (immagini `cdn.braze.eu`) | MJML (classi `mj-column-*`) |
| Marcatori per il parser | **classi CSS** `realEstateBlock__*` | **commenti HTML in spagnolo** e link `/immobile/<id>/` |
| ID dell'annuncio nell'email | ❌ (solo link di tracciamento cifrati) | ✅ `idealista.it/immobile/<id>/` |
| Tipo di inserzionista | ❌ (dal 11/2026 solo il logo dell'agenzia, senza nome) | ✅ in `utm_campaign` (`professional` / `particular`) e nel testo "Privato" |
| Annunci per email | quasi sempre 1 (465 su 489), al massimo 4 | 1 negli avvisi immediati, 3-19 nei riepiloghi |
| Stabilità nel periodo | stabile; un elemento aggiunto a novembre 2026 | **cambio di formato delle caratteristiche a giugno 2026** |

### Campi disponibili

| Campo | Immobiliare.it | Idealista |
|-------|----------------|-----------|
| ID annuncio / link canonico | ❌ (solo link di tracciamento) | ✅ |
| Tipologia | ✅ nel titolo | ✅ nel titolo e nell'oggetto |
| Indirizzo e comune | ✅ nel titolo | ✅ nel titolo (a volte solo il comune) |
| Zona o frazione | ✅ sottotitolo (non sempre) | ❌ |
| Prezzo | ✅ | ✅ |
| Prezzo precedente / ribasso | ✅ con percentuale | ✅ con percentuale |
| Asta | ✅ "all'asta" nel titolo + "Da €" | ✅ "Da" + "Vendita all'asta" |
| Superficie (m²) | ✅ (quasi sempre) | ✅ |
| Locali | ✅ | ✅ (vedi le varianti del §10.3) |
| Bagni | ✅ (spesso) | ❌ |
| Piano | ❌ | ✅ (quasi sempre) |
| Ascensore | ❌ | ✅ solo nel formato da giugno 2026 |
| Box | ❌ | ✅ "Box compreso" (formato da giugno 2026) |
| Descrizione | ❌ | ✅ primi ~90 caratteri, troncati con "…" |
| Numero di foto, visita 3D | ❌ | ✅ "Vedi N foto [e visita 3D]" |
| Agenzia | logo senza nome (da 11/2026) | slug dell'agenzia nell'URL del logo |
| Data di pubblicazione | ❌ | ❌ |
| Classe energetica, spese condominiali | ❌ | ❌ |

## 10.2 Immobiliare.it

### Tipi di email

| Oggetto (schema) | N. | Cosa contiene | Elaborazione |
|------------------|----|---------------|--------------|
| `" 1 nuovo annuncio per la tua ricerca istantanea ⚡️ : <ricerca> "` | 464 | 1 annuncio nuovo o ribassato | ✅ principale |
| `" N nuovi annunci per la tua ricerca istantanea ⚡️ : <ricerca> "` | 24 | 2-4 annunci | ✅ |
| `"C'è una riduzione di prezzo per N annuncio salvato"` | 1 | ribasso su un annuncio salvato tra i preferiti | ✅ come ribasso |

Note sull'oggetto:
- spazi all'inizio e alla fine;
- emoji ⚡️;
- il nome della ricerca è quello dato sul portale.

L'oggetto non dice se l'annuncio è nuovo o ribassato: lo dice la presenza di `realEstateBlock__loweredPrice`.

### Intestazioni utili

- `List-Unsubscribe`: `https://www.immobiliare.it/attivaRicerca.php?token=<token>&action=off&…`. Il token **identifica la ricerca salvata**: utile per collegare l'email a `ricerche.yaml`, ma **è un segreto**, perché disattiva la ricerca. Si salva solo un suo hash.
- `Date`: in UTC.

### Struttura di un annuncio

Ogni annuncio è una `<table class="realEstateBlock">`. Dentro:

| Classe | Contenuto | Esempio | Note |
|--------|-----------|---------|------|
| `realEstateBlock__title` › `a` | `<Tipologia> <indirizzo>, <comune>` | `Bilocale via Roma 10, Arlo` | il testo è racchiuso tra caratteri U+FEFF da togliere; l'attributo `title` ha lo stesso testo. Per le aste: `appartamento all'asta via …` (tipologia minuscola) |
| `realEstateBlock__subtitle` | zona o frazione | `Cremeggio` | manca in 68 email su 489 |
| `realEstateBlock__price` | prezzo | `€ 118.000` · `Da € 54.450` · `Da € 60.750,50` | **"Da €" compare solo nelle aste**: 265 casi su 265 |
| `realEstateBlock__loweredPrice` | prezzo precedente e variazione | `&euro; 136.000 &nbsp;(-13,2%)` | presente in 45 email: è il segnale di **ribasso** |
| `realEstateBlock__features` | caratteristiche separate da `\|` | `40 m&sup2; \| 1 locale \| 1 bagno` | varianti: `5+ locali`, `2 bagni`. Possono mancare m² (5 casi), locali o bagni |
| `realEstateBlock__image` | foto | `https://pwm.im-cdn.it/image/<id_foto>/xxs-c.jpg` | è l'ID della **foto**, non dell'annuncio |
| `realEstateBlock__agencyLogo` | logo dell'agenzia | `https://pic.im-cdn.it/imagenoresize/<id>.jpg` | **nuovo da novembre 2026**, senza nome dell'agenzia |
| `realEstateBlock__button` › `a` | "VEDI DETTAGLI" | | stesso link del titolo |

Distribuzione delle tipologie nel titolo: appartamento 237, bilocale 70, trilocale 56, terratetto 38, rustico 31, villa 20, quadrilocale 19, monolocale 16, casa 14, palazzo 8, cascina/casale 7, attico 1, baita 1.

### Link e ID dell'annuncio

**Tutti i link** sono redirect di tracciamento:

```
https://clicks.immobiliare.it/f/a/<22 caratteri>~~/AAAHahA~/<payload>
```

Il payload è cifrato e non si decodifica. **L'email non contiene l'ID dell'annuncio.** Lo stesso link si ripete su immagine, titolo e pulsante dello stesso annuncio.

Conseguenze:
- per l'ID canonico (`https://www.immobiliare.it/annunci/<id>/`) servirebbe l'intestazione `Location` del redirect, ma non si usa. La prova dell'1/12/2026 non ha avuto risposta ([doc 9, domande chiuse](09-decisioni.md#domande-chiuse)). Il redirect registra un clic sul portale ed è probabile che scada dopo qualche settimana;
- per questo l'ID è provvisorio, `immobiliare:h-<hash(titolo normalizzato, m²)>`, da unire in seguito con i doppioni;
- **i link di tracciamento non vanno salvati né committati**: sono personali. Unico uso, facoltativo: il pulsante Telegram, con un file temporaneo fuori dal repository ([doc 9, D14](09-decisioni.md#d14-notifiche-telegram-facoltative)).

### Altri blocchi (da ignorare o usare come contesto)

- **"La tua ricerca":** nome, data di salvataggio, categoria, contratto, "Area disegnata", "Fino a €180.000". Serve per collegare l'email alla ricerca.
- **Mappa statica:** `maps.im-cdn.it/static?…path=…` disegna il **poligono della ricerca**, non la posizione dell'annuncio.
- **Altro:** banner su mutui e valutazioni, link alle app e ai social, pixel `s.ekbl.net`.

### Parte di solo testo

La parte `text/plain` contiene gli stessi dati, con entità HTML non convertite (`&euro;`, `&sup2;`) e gli stessi link di tracciamento. **Si usa la parte HTML.**

## 10.3 Idealista

### Tipi di email

`utm_campaign` (in tutti i link) è il modo più affidabile per classificare l'email; l'oggetto cambia con la tipologia.

| Oggetto (schema) | N. | `utm_campaign` | Contenuto | Elaborazione |
|------------------|----|----------------|-----------|--------------|
| `Nuovo <tipologia> per la tua ricerca: <ricerca>!` | ~790 | `express_newAd_sale_<inserzionista>` | 1 annuncio nuovo | ✅ principale |
| `Diminuzione di prezzo per la tua ricerca: <ricerca>!` | 165 | `express_priceDrop_sale_<inserzionista>` | 1 annuncio con prezzo vecchio e nuovo | ✅ ribasso |
| `Nuovi annunci di oggi` | 114 | `daily_oneSearch_*`, `daily_multiple_*` | novità della ricerca + consigli | ✅ solo le "Novità"; i "Consigli" con `fonte=suggerimento` |
| `Riepilogo giornaliero dei nuovi annunci` | 219 | `daily_multiple_withSugg`, `daily_suggestions_multiple` | blocchi per ricerca, soprattutto consigli | ⚠️ come sopra |
| `Annunci consigliati per te` / `N annunci consigliati per te` / `Suggerimenti 🏘 basati sui tuoi ultimi contatti e preferiti` | 88 | `daily_suggestions_*`, `recommender_sale` | suggerimenti fuori dai filtri | ❌ (al massimo come segnale debole) |
| `Uno dei tuoi preferiti non è più attivo` | 14 | `favorites_deactivation_*` | annuncio rimosso | ✅ stato `non_online` |
| `Uno dei tuoi preferiti è nuovamente attivo` | 5 | `favorites_activation_*` | annuncio tornato online | ✅ |
| `Variazione prezzi fra i tuoi preferiti` | 6 | `favorites_priceChange_*` | variazione di prezzo | ✅ |
| `Il tuo preferito ha N nuova foto / nuove foto e planimetrie` | 18 | `favorites_addPhoto_*` | nuove foto o planimetria | ⚠️ solo come evento |
| `Nuovo accesso` | 1 | `phishingLoginNewDevice` | avviso di sicurezza, nessun annuncio | ❌ tipo `servizio`, ignorata senza errore |

Valori di `<inserzionista>`: `professional` (agenzia) e `particular` (privato).

Varianti di `<tipologia>` nell'oggetto: monolocale, bilocale, trilocale, quadrilocale, appartamento, appartamento su due piani, attico, villa, villetta bifamiliare, villetta a schiera, casa indipendente, casa di paese, casale/cascina, casa rurale, proprietà rustica.

Anomalie viste:
- oggetti spezzati su due righe (`Ricerca \n A`);
- un oggetto senza tipologia (`per la tua ricerca: …`).

### Link e ID dell'annuncio

Link diretto e stabile:

```
https://www.idealista.it/immobile/<id>/?utm_medium=email&utm_campaign=<campagna>&…&utm_link=<ruolo>&utm_recipient_id=<id personale>
```

- **ID canonico:** `idealista:<id>`. Nell'archivio ci sono 2.042 ID distinti.
- **`utm_link` indica il ruolo del link nell'annuncio:**
  - `propertyNewLink`, `propertyNewPhoto`, `propertyNewContact`, `propertyNewVisita` (visita virtuale);
  - `propertyLowPrice*` (ribasso);
  - `propertyRecommended*` e `Property_Recommended_*` (consigliato);
  - `inmueble`, `inmuebleFoto(s)`, `contactar` (preferiti).
- **Da togliere sempre:** `utm_recipient_id` e gli altri parametri `utm_*`. Si salva `https://www.idealista.it/immobile/<id>/`.
- **Altri link:**
  - `/aree/vendita-case/con-prezzo_<max>/?shape=…` contiene i filtri della ricerca;
  - `idealista.onelink.me` porta all'app;
  - `col.idealista.it/toto` è il pixel di tracciamento.

### Marcatori del template

Non ci sono classi con un significato. Il template però contiene **commenti HTML in spagnolo**, presenti in tutte le 1.417 email del periodo:

| Commento | Dove |
|----------|------|
| `<!-- inicio inmueble -->` … `<!-- fin inmueble -->` | annuncio negli avvisi immediati |
| `<!-- dirección + link -->` | titolo con link |
| `<!-- precio con logo-->` | prezzo + inserzionista |
| `<!-- comentario -->` | descrizione |
| `<!-- Botón ver fotos -->` | "Vedi N foto" |
| `<!-- link contactar -->` | pulsante Contatta |
| `<!-- modulo inmueble -->`, `<!-- titular -->`, `<!-- precio -->`, `<!-- características -->`, `<!-- descripción -->`, `<!-- ribbon(s) -->` | annuncio nei riepiloghi |
| `<!-- Subasta -->` | blocco asta |
| `<!-- preheader - description mail -->` | testo di anteprima |

**Strategia consigliata:**
1. Raggruppare per ID del link `/immobile/<id>/`.
2. Ritagliare l'annuncio tra i commenti.
3. Leggere i campi dal testo con espressioni regolari.

Gli stili in linea (es. `font-size: 20px` sul prezzo) funzionano oggi, ma sono più fragili.

### Struttura di un annuncio

| Campo | Esempio | Note |
|-------|---------|------|
| Titolo (attributo `title` del link) | `Trilocale in via Roma, 10, Arlo` · `Villa a Monte Velmo` | `<Tipologia> in <indirizzo>, <comune>` oppure `<Tipologia> a <comune>` |
| Prezzo | `145.000 €` · `Da 180.000 €` | "Da" + testo "Vendita all'asta" = asta |
| Prezzo precedente | `136.000€ ↓13%` (riga prima del prezzo nuovo) | negli avvisi di ribasso e nei riepiloghi |
| Inserzionista | `Privato`, oppure logo `img4.idealista.it/blur/ALERT_COMPANY_LOGO/0/id.pro.it.offices/…/<slug-agenzia>.gif` | dallo slug si riconosce la stessa agenzia tra annunci diversi |
| Caratteristiche | vedi la tabella sotto | **formato cambiato a giugno 2026** |
| Descrizione | primi ~90 caratteri + `...` | utile per parole chiave e segnali (asta, nuda proprietà, "da ristrutturare") |
| Foto | `Vedi 28 foto` · `Vedi 34 foto e visita 3D` | immagine `img4.idealista.it/blur/500_375_mq/…/<id_foto>.jpg` |
| Etichetta (riepiloghi) | `Novità` · `Consiglio` · `Raccomandazione` · `Ha inserito un Virtual Tour` | `Novità` = dalla ricerca salvata; le altre = fuori dai filtri |

**Formati della riga delle caratteristiche:**

| Periodo | Formato | Esempio |
|---------|---------|---------|
| ottobre 2025 → luglio 2026 | `<m²> m² <N> stanze [<piano>]` | `68 m² 3 stanze 1º piano` |
| sporadico | `<m²> m² <N> loc. [<piano>]` | `160 m² 8 loc.` |
| giugno → luglio 2026 | `[Box compreso] <N> cam. <m²> M² [<piano> con/senza ascensore]` | `2 cam. 85 M² 2º piano senza ascensore` |
| giugno 2026 → oggi | `[Box compreso] <N> locali <m²> m² [<piano> con/senza ascensore]` | `3 locali 91 m² piano terra senza ascensore` |

Valori del piano: `Nº piano`, `piano terra`, `piano rialzato`, `seminterrato`, `piano interrato`.

> ⚠️ `cam.` sta quasi certamente per **camere** (da letto), non per locali: va salvato in un campo `camere`, senza confonderlo con `locali`. È da confermare su un annuncio aperto sul sito. Le superfici sopra i 999 m² usano il punto come separatore delle migliaia (`1.200 m²`).

### Altri blocchi

- **Saluto:** "Ciao <nome e cognome>" (dato personale).
- **Riepiloghi:** blocchi per ricerca, con titolo `Consigliati per <ricerca>` o `<ricerca>`, seguito dai filtri (`Fino a 200.000€`, `Senza altri filtri`).
- **Mappa statica:** `maps.googleapis.com/maps/api/staticmap?path=…enc:…` è il **poligono della ricerca**, non la posizione dell'annuncio.
- **Testo di anteprima:** in cima all'email riassume titolo, prezzo e inizio della descrizione.

## 10.4 Aste

Le aste sono una parte grande dell'archivio (vedi [doc 9, D11](09-decisioni.md#d11-aste-categoria-separata)):
- su Immobiliare.it, 265 annunci su 518;
- su Idealista, 576 annunci distinti su 2.042.

| Segnale | Immobiliare.it | Idealista |
|---------|----------------|-----------|
| Prezzo | `Da € 54.450` (sempre e solo nelle aste) | `Da 76.500 €` |
| Testo | tipologia minuscola + "all'asta" nel titolo | "Vendita all'asta" + link "Escludi le aste dalla tua ricerca" |
| Marcatore | — | commento `<!-- Subasta -->` |
| Prezzo al m² | — | nel formato da giugno 2026 a volte compare `1.551 €/m²` nella riga delle caratteristiche |

**Cosa si trova nella descrizione (solo Idealista, ~90 caratteri, quindi spesso tagliata):** sulle card d'asta sono comparsi "RGE" (69 volte), "tribunale" (54), "perizia" (48), "lotto" (43), "libero" (18), "Asta del gg/mm/aaaa" e "offerta minima" (poche volte).

Le agenzie di "pre-asta" e consulenza scrivono spesso diciture come `⚖️ VENDITA TRAMITE TRIBUNALE – PRE-ASTA – …`. Lo stesso lotto compare quindi più volte, con inserzionisti diversi.

Data dell'asta, offerta minima, numero della procedura e occupazione **di solito non sono nell'email**: vanno letti dall'avviso di vendita e dalla perizia (D11).

## 10.5 Stesso immobile sui due portali

Caso reale nell'archivio:
- un monolocale di 40 m² a Arlo è arrivato come **ribasso da 136.000 a 118.000 €** su entrambi i portali, **alla stessa ora** (15:27 UTC dello stesso giorno);
- l'indirizzo era scritto in modo diverso: `via Vecchia travata II 3` su Immobiliare.it e `via Vecchia Travata 2, 3` su Idealista.

Cosa ne segue per i doppioni:
- la regola (comune, m² ±3, prezzo ±3%, piano se c'è) riconosce il caso;
- l'indirizzo serve solo come conferma, dopo una normalizzazione: minuscole, numeri romani convertiti in arabi, virgole e "snc" tolti;
- gli avvisi istantanei dei due portali possono arrivare insieme: probabilmente l'agenzia aggiorna entrambi dallo stesso gestionale.

## 10.6 Indicazioni per i parser

1. **Classificazione prima dell'estrazione:**
   - Immobiliare.it: per mittente e oggetto;
   - Idealista, Casa.it e Wikicasa: per `utm_campaign`.

   I tipi esclusi (le email di soli suggerimenti) si registrano come elaborati senza creare annunci. Le card "Consiglio" e "Raccomandazione" dentro un riepilogo giornaliero diventano annunci con `fonte: suggerimento` e restano a parte dagli immobili delle ricerche ([D16](09-decisioni.md#d16-suggerimenti-dei-portali-a-parte)).
2. **Immobiliare.it:** selettori sulle classi `realEstateBlock__*`, stabili per 13 mesi. Elementi nuovi come `agencyLogo` sono stati aggiunti senza rompere quelli esistenti.
3. **Idealista:** raggruppamento per ID del link più ritaglio tra i commenti. Il parser delle caratteristiche deve gestire **tutti e quattro i formati** del §10.3, con un esempio di test per ognuno.
4. **Normalizzatori comuni**, da testare con i casi reali visti qui:

| Campo | Input da gestire |
|-------|------------------|
| prezzo | `€ 118.000`, `145.000 €`, `Da € 54.450`, `Da 180.000 €`, `€ 60.750,50`, `136.000€ ↓13%`, `&euro; 136.000 &nbsp;(-13,2%)`; da non confondere con `1.551 €/m²` |
| superficie | `40 m²`, `40 m&sup2;`, `85 M²`, `1.200 m²` |
| locali / camere | `1 locale`, `3 locali`, `5+ locali`, `3 stanze`, `8 loc.`, `2 cam.` (→ `camere`), più la tipologia nel titolo (bilocale = 2…) |
| piano | `1º piano`, `piano terra`, `piano rialzato`, `seminterrato`, `piano interrato` |
| testo | togliere U+FEFF, `&nbsp;`, spazi multipli; convertire le entità HTML |

5. **Esempi di test da preparare** (ripuliti), per ogni portale:
   - un annuncio nuovo;
   - più annunci nella stessa email;
   - un ribasso;
   - un'asta;
   - un privato.

   Inoltre:
   - Idealista: un esempio per ogni formato delle caratteristiche, un riepilogo con "Novità" e "Consiglio", un preferito "non più attivo";
   - Immobiliare.it: un annuncio senza sottotitolo e uno con il logo dell'agenzia.
6. **Sorveglianza:** se la copertura di un campo per portale cala molto da una settimana all'altra (es. "m² presenti nel 40% degli annunci, prima erano il 95%"), il formato è cambiato. Va segnalato nel report settimanale.

## 10.7 Casa.it

Ricavato da **un avviso immediato**, **un riepilogo giornaliero** e un'email con il codice di accesso
(1/12/2026): da rivedere quando ne arrivano altre.

| Aspetto | Casa.it |
|---------|---------|
| Mittente | `noreply@casa.it` |
| MIME | solo `text/html` |
| Template | MJML, senza classi o commenti utili |
| Oggetto | `Un nuovo annuncio: <prezzo> € \| <m²> mq \| <indirizzo>, <comune>` (senza il nome della ricerca); riepilogo: `Riepilogo e suggerimenti per la tua ricerca <nome>` |
| Tipo di email | `utm_campaign` nei link agli annunci: `express_newAd_noSugg_sale_saveSearch` (tipo `express_nuovo`), `daily_expressRecap_withSugg_sale_saveSearch` (tipo `riepilogo`) |
| Sezione dell'annuncio | `utm_content` nei link: `emailAlertAds` = annunci della ricerca, `relatedAds` = "Annunci simili" |
| ID dell'annuncio | ✅ `https://www.casa.it/immobili/<id>/`, su foto, titolo e pulsante |
| Nome della ricerca | blocco `La tua ricerca <nome>` in fondo all'email, in `<strong>` |

La card è il più piccolo elemento che contiene tutti i link dello stesso ID. Le righe, in ordine:

| Riga | Esempio | Note |
|------|---------|------|
| titolo (link) | `Attico/Mansarda in vendita in Via Roma, ` | `<Tipologia> in vendita in <indirizzo>`, con una virgola finale da togliere; il comune non c'è |
| luogo | `Centro, Arlo (VD)` | `<zona>, <comune> (<provincia>)` |
| prezzo | `€ 157.000` | nelle aste `ASTA da € 77.250`: l'etichetta `ASTA` è il segnale `etichetta_asta`, il prezzo è la base |
| caratteristiche | `52 m² 2 locali 1 bagno` | in tre `<span>`; a volte anche `1 posto auto`, che non si legge |
| pulsante | `Vedi 37 foto e dettagli` | non dice nulla sulla visita virtuale |

Mancano: piano, ascensore, descrizione, agenzia o privato, classe energetica, spese.

**Riepilogo giornaliero:** gli annunci del giorno prima, di solito già arrivati con gli avvisi
immediati (non creano altri eventi), e la sezione "Annunci simili". Nell'esempio la sezione dice
"Annunci della tua ricerca che potresti esserti perso": i prezzi e i comuni rispettano i filtri della
ricerca, quindi sono `fonte: ricerca`. Sono annunci non del giorno, ma la prima volta che si vedono
danno un evento `nuovo`. Senza quella frase la sezione vale `suggerimento` (D16). Un `utm_content`
diverso è un errore.

**Tipi non ancora visti** (ribassi, avvisi immediati con suggerimenti, preferiti): il parser li segnala come
`tipo di email non riconosciuto`, senza provare a leggerli. Lo stesso vale per le email di servizio
dello stesso mittente, tranne i codici di accesso.

**Codici di accesso:** Casa.it permette l'accesso senza password. Lo stesso mittente manda
`Ecco il tuo codice di verifica <4 cifre>`, valido 10 minuti, con il codice nell'oggetto e nel corpo
e nessun link ad annunci. Il parser li riconosce dall'oggetto (tipo `servizio`) e li ignora: nessun
annuncio, nessun errore, e non contano come ultimo avviso della fonte. L'oggetto non va mai salvato,
e queste email non diventano esempi di test. I filtri Gmail le lasciano in Posta in arrivo.

**Dati personali:** il link "Gestisci la frequenza delle notifiche" è un **accesso automatico
all'account** e quello "Disattiva questa ricerca" contiene un token con l'indirizzo email. Il link
"Guarda tutti gli annunci" contiene il poligono della ricerca, e sotto il nome della ricerca
ci sono i suoi criteri (`Case in vendita | max € …`). Il sanificatore toglie i criteri e tutti i
parametri tranne `utm_campaign` e `utm_content`; l'email originale non va mai condivisa.

## 10.8 Wikicasa

Ricavato da **sei avvisi** di due ricerche (1-4/12/2026): due da 10 annunci alle 7:00 e quattro da
1-2 annunci durante il giorno, tre dei quali con gli annunci nel blocco `FREE REAL ESTATE` (vedi
sotto).

| Aspetto | Wikicasa |
|---------|----------|
| Mittente | `noreply@notifiche.wikicasa.it` (inviate con Mailgun) |
| MIME | `multipart/related` con solo `text/html` |
| Template | tabelle, con copie dei pulsanti nei commenti per Outlook; commenti di sezione `FREE REAL ESTATE` e `SIMILAR RE` |
| Oggetto | `10 annunci appena caricati ⚡️`, `Annuncio appena caricato ⚡️` (senza il nome della ricerca) |
| Cadenza | un'email per ricerca alle 7:00 il primo giorno, poi email da 1-2 annunci durante il giorno; lo stesso annuncio può essere in entrambe le ricerche |
| Tipo di email | `utm_campaign=Nuovi Immobili` nella destinazione dei link e `N nuovi annunci per:` in cima (tipo `nuovi_annunci`) |
| ID dell'annuncio | ✅ nella destinazione del link, `https://www.wikicasa.it/<id>/` |
| Nome della ricerca | nel paragrafo dopo `N nuovi annunci per:` |

**Link:** sono tutti `http://email.notifiche.wikicasa.it/c/<codice>`. Il codice è base64 di un testo
compresso con zlib, e contiene in chiaro la destinazione (`l`) e **l'indirizzo email del destinatario**
(`r`). Il parser lo decodifica senza aprirlo e nei dati salva solo `https://www.wikicasa.it/<id>/`.

La card è il più piccolo elemento che contiene tutti i link dello stesso ID:

| Riga | Esempio | Note |
|------|---------|------|
| testo alternativo della foto | `Appartamento - Via Roma 3, Arlo` | `<Tipologia> - <indirizzo>, <comune>`; senza indirizzo `Appartamento - , Arlo` |
| titolo (link) | `Appartamento` / `Via Roma 3, Arlo` | stessi dati, ma i nomi lunghi sono troncati con `...`: si usa solo se manca la foto, e un comune troncato resta `da_verificare` |
| prezzo | `€ 157.000` | |
| caratteristiche | `58 m² \| 2 locali \| 1 Bagni` | |

Mancano: zona, piano, ascensore, descrizione, agenzia o privato, numero di foto, classe energetica,
spese.

**Sezioni del template.** I commenti HTML dividono l'email; contano solo quelli dopo i quali ci sono
card:

| Commento | Contenuto | Fonte |
|----------|-----------|-------|
| prima dei commenti | gli annunci della ricerca (primi due avvisi) | `ricerca` |
| `FREE REAL ESTATE !` | dal 2/12/2026 gli annunci della ricerca stanno qui; prima era vuota | `ricerca` |
| `SIMILAR RE WIKICASA !` | dopo "Pochi annunci? Ecco altri N annunci che soddisfano in parte la tua ricerca": annunci fuori da qualche filtro, anche già visti in altre email | `suggerimento` (D16) |
| `SIMILAR RE !` | apre e chiude il blocco dei simili; vuoto negli esempi | errore |

La frase "altri N annunci" deve esserci e N deve essere il numero di annunci dei simili, altrimenti
l'email è un errore. Se un annuncio è sia tra i risultati sia tra i simili vale la ricerca. Negli
avvisi del nuovo blocco l'annuncio della ricerca a volte non ha locali e bagni.

**Non ancora visti:** ribassi e aste (si riconoscono comunque `all'asta`, `Asta` e `da €`). Un
annuncio in una sezione `SIMILAR RE` diversa da quella dei simili di Wikicasa, una card con due
prezzi o un'altra `utm_campaign` sono errori, senza provare a leggerli.

**Dati personali:** oltre all'indirizzo email nei link, i due link "Disattiva Mail Alert" contengono un
token. Il sanificatore trasforma i link agli annunci in link diretti con il solo `utm_campaign` e
sostituisce gli altri con segnaposto.
