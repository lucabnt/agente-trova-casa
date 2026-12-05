"""Parser degli avvisi di Idealista (doc 10 §10.3).

Strategia:
1. classificazione per ``utm_campaign``;
2. l'HTML si divide in segmenti ai commenti del template che delimitano le card
   (``<!-- inicio inmueble -->``, ``<!-- fin inmueble -->``, ``<!-- titular -->``…);
3. ogni segmento si assegna all'ID del link ``/immobile/<id>/`` che contiene;
4. i campi si leggono dai pezzi di testo della card con i normalizzatori.

Il ruolo del link (``utm_link``) dice se l'annuncio è una novità della ricerca, un ribasso,
un consiglio fuori dai filtri o un preferito.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from email.message import Message

from bs4 import BeautifulSoup

from agente_casa import normalizza as n
from agente_casa.model import AnnuncioGrezzo, Evento, Fonte, Inserzionista, Portale
from agente_casa.parsers.base import (
    SCONOSCIUTO,
    SERVIZIO,
    ErroreParser,
    TipoEmail,
    data_ricezione,
    html_del_messaggio,
    oggetto,
)
from agente_casa.parsers.comune import completa_asta, da_email, tipologia_e_resto

_RE_CAMPAGNA = re.compile(r"utm_campaign=([A-Za-z_]+)")
_RE_RICERCA_OGGETTO = re.compile(r"per la tua ricerca:\s*(?P<ricerca>.+?)!?\s*$", re.IGNORECASE)
_RE_LINK_IMMOBILE = re.compile(
    r"https?://www\.idealista\.it/immobile/(?P<id>\d+)/[^\"'\s>]*", re.IGNORECASE
)
_RE_UTM_LINK = re.compile(r"utm_link=([A-Za-z_]+)")
_RE_COMMENTO = re.compile(r"<!--(.*?)-->", re.DOTALL)
_RE_BOX_OPZIONALE = re.compile(r"Box opz\.\s*[\d.,]+\s*€", re.IGNORECASE)
_RE_LOGO = re.compile(r"ALERT_COMPANY_LOGO/.*/(?P<slug>[\w-]+)\.(?:gif|png|jpe?g)", re.IGNORECASE)
_RE_FRASE_VARIAZIONE = re.compile(
    r"Il prezzo dell.annuncio è cambiato da [\d.,]+\s*€ a [\d.,]+\s*€", re.IGNORECASE
)

# Commenti del template che aprono o chiudono un segmento (prefissi, in minuscolo).
_CONFINI = (
    "inicio inmueble",
    "fin inmueble",
    "inicio recomendación",
    "inmueble favorito",
    "titular",
    "header",
    "url ver todos",
    "recomendaciones",
    "listas del favorito",
    "link 01",
    "end of ad",
    "banner app",
    "footer",
)


@dataclass(frozen=True)
class _Regola:
    prefisso: str
    nome: str
    elabora: bool
    evento: Evento | None = None


# L'ordine conta: vince il primo prefisso che corrisponde.
REGOLE = (
    _Regola("express_newAd_", "express_nuovo", True, Evento.NUOVO),
    _Regola("express_priceDrop_", "express_ribasso", True, Evento.RIBASSO),
    _Regola("daily_oneSearch_", "giornaliero", True),
    _Regola("daily_multiple_", "giornaliero", True),
    _Regola("daily_suggestions_", "suggerimenti", False),
    _Regola("recommender_", "suggerimenti", False),
    _Regola("favorites_deactivation_", "preferito_non_attivo", True, Evento.NON_ONLINE),
    _Regola("favorites_activation_", "preferito_riattivato", True, Evento.RIATTIVATO),
    _Regola(
        "favorites_priceChange_", "preferito_variazione_prezzo", True, Evento.VARIAZIONE_PREZZO
    ),
    _Regola("favorites_addPhoto_", "preferito_nuove_foto", True, Evento.NUOVE_FOTO),
)
REGOLE_PER_NOME = {r.nome: r for r in REGOLE}

# Email di servizio dello stesso mittente, senza annunci: si ignorano (prefissi di utm_campaign).
CAMPAGNE_SERVIZIO = {"phishingLogin": "avviso di nuovo accesso"}


def campagna(html: str) -> str | None:
    """Il valore di ``utm_campaign`` più frequente nei link dell'email."""
    valori = Counter(_RE_CAMPAGNA.findall(html))
    return valori.most_common(1)[0][0] if valori else None


def ruolo_link(utm_link: str) -> str:
    """``propertyNewLink`` → nuovo; ``propertyLowPrice*`` → ribasso; ``*Recommended*`` → consiglio;
    ``inmueble*``, ``contactar``, ``viewGallery`` → preferito."""
    basso = utm_link.lower()
    if "recommended" in basso:
        return "consiglio"
    if basso.startswith("propertylowprice"):
        return "ribasso"
    if basso.startswith("propertynew"):
        return "nuovo"
    if basso.startswith(("inmueble", "contactar", "viewgallery")):
        return "preferito"
    return "altro"


def formato_caratteristiche(testo: str) -> str | None:
    """Quale dei quattro formati della riga delle caratteristiche (doc 10 §10.3)."""
    t = n.pulisci_testo(testo)
    if re.search(r"\d\s*cam\.", t):
        return "cam."
    if re.search(r"\d\s*loc\.", t):
        return "loc."
    if re.search(r"\d\s*stanz[ae]\b", t):
        return "stanze"
    if re.search(r"\d\+?\s*local[ei]\b", t):
        return "locali"
    return None


@dataclass
class _Segmento:
    apertura: str
    html: str
    ids: Counter = field(default_factory=Counter)
    ruoli: Counter = field(default_factory=Counter)


def _segmenti(html: str) -> list[_Segmento]:
    segmenti: list[_Segmento] = []
    inizio, apertura = 0, "inizio"
    for m in _RE_COMMENTO.finditer(html):
        nome = " ".join(m.group(1).split()).lower()
        if nome.startswith(_CONFINI):
            segmenti.append(_Segmento(apertura, html[inizio : m.start()]))
            inizio, apertura = m.end(), nome
    segmenti.append(_Segmento(apertura, html[inizio:]))
    for s in segmenti:
        for link in _RE_LINK_IMMOBILE.finditer(s.html):
            s.ids[link.group("id")] += 1
            utm = _RE_UTM_LINK.search(link.group(0))
            if utm:
                s.ruoli[(link.group("id"), ruolo_link(utm.group(1)))] += 1
    return segmenti


@dataclass
class _Card:
    id: str | None
    ruolo: str
    pezzi: list[str]
    titolo: str | None
    html: str
    ricerca: str | None


def _pezzi(frammento: str) -> tuple[list[str], BeautifulSoup]:
    zuppa = BeautifulSoup(frammento, "lxml")
    for el in zuppa(["style", "script", "title"]):
        el.decompose()
    pezzi = [n.pulisci_testo(s) for s in zuppa.stripped_strings]
    return [p for p in pezzi if p], zuppa


def _titolo_dal_link(zuppa: BeautifulSoup, id_: str | None) -> str | None:
    for a in zuppa.find_all("a", href=True):
        if (id_ is None or f"/immobile/{id_}/" in a["href"]) and a.get("title"):
            return n.pulisci_testo(a["title"])
    return None


def _cards(html: str, tipo: TipoEmail) -> list[_Card]:
    """Le card dell'email, con l'ID e il ruolo; più segmenti dello stesso ID si uniscono."""
    cards: dict[str, _Card] = {}
    ordine: list[str] = []
    senza_id: list[_Card] = []
    ricerca = tipo.ricerca
    for seg in _segmenti(html):
        pezzi, zuppa = _pezzi(seg.html)
        if seg.apertura.startswith("titular") and pezzi:
            ricerca = re.sub(r"^Consigliati per\s+", "", pezzi[0])
            continue
        if not seg.ids:
            if seg.apertura.startswith("inmueble favorito") and pezzi:
                senza_id.append(_Card(None, "preferito", pezzi, pezzi[0], seg.html, ricerca))
            continue
        id_ = seg.ids.most_common(1)[0][0]
        ruoli = Counter({r: c for (i, r), c in seg.ruoli.items() if i == id_})
        ruolo = ruoli.most_common(1)[0][0] if ruoli else "altro"
        if id_ in cards:
            cards[id_].pezzi.extend(pezzi)
            cards[id_].html += seg.html
            continue
        cards[id_] = _Card(id_, ruolo, pezzi, _titolo_dal_link(zuppa, id_), seg.html, ricerca)
        ordine.append(id_)
    return [cards[i] for i in ordine] + senza_id


def _prezzi(pezzi: list[str]) -> tuple[n.Prezzo | None, n.Prezzo | None, str | None, str | None]:
    """Prezzo attuale e precedente dai pezzi della card.

    Formati: ``145.000 €``; ``Da`` + ``99.226 €`` (asta); ``165.000€`` + ``↓6%`` + ``155.000 €``.
    """
    precedente = precedente_txt = None
    attuale = attuale_txt = None
    da = False
    for i, p in enumerate(pezzi):
        if p == "Da":
            da = True
            continue
        if "€" not in p or (n.prezzo_mq(p) is not None and n.prezzo(p) is None):
            continue
        valore = n.prezzo(p)
        if valore is None:
            continue
        seguente = pezzi[i + 1] if i + 1 < len(pezzi) else ""
        if precedente is None and attuale is None and re.match(r"^[↓↑]", seguente):
            precedente = n.Prezzo(valore.valore, variazione_pct=n.variazione_pct(seguente))
            precedente_txt = f"{p} {seguente}"
            continue
        attuale = n.Prezzo(valore.valore, da=da or valore.da)
        attuale_txt = f"Da {p}" if da and not valore.da else p
        break
    return attuale, precedente, attuale_txt, precedente_txt


def _caratteristiche(pezzi: list[str], titolo: str | None) -> str:
    utili = []
    for p in pezzi:
        # "Box opz. 25.000 €": box facoltativo a pagamento, non "Box compreso"
        p = _RE_BOX_OPZIONALE.sub("", p).strip()
        if not p or p == titolo or "€" in p or len(p) > 80:
            continue
        if (
            n.superficie(p) is not None
            or n.locali(p) is not None
            or n.camere(p) is not None
            or n.piano(p) is not None
            or n.box(p)
            or n.ascensore(p) is not None
        ):
            utili.append(p)
    return " ".join(utili)


def _descrizione(pezzi: list[str], titolo: str | None, caratteristiche: str) -> str | None:
    for p in pezzi:
        if p == titolo or p in caratteristiche or len(p) < 30 or "€" in p:
            continue
        if re.match(r"^(Ciao |Ti inviamo |Vedi |Il tuo|Questo annuncio|Il prezzo dell)", p):
            continue
        return p
    return None


def scomponi_titolo(titolo: str) -> dict[str, str | None]:
    """``<Tipologia> in <indirizzo>, <comune>`` oppure ``<Tipologia> a <comune>``."""
    tipologia, resto = tipologia_e_resto(titolo)
    indirizzo = comune = None
    if resto.lower().startswith("a "):
        comune = resto[2:].strip()
    else:
        resto = re.sub(r"^in\s+", "", resto, flags=re.IGNORECASE)
        parti = [p.strip() for p in resto.split(",")]
        if len(parti) > 1:
            comune = parti[-1]
            indirizzo = ", ".join(parti[:-1]) or None
        elif parti[0]:
            indirizzo = parti[0]
    return {"tipologia": tipologia, "indirizzo": indirizzo, "comune": comune}


class _Idealista:
    portale = Portale.IDEALISTA
    mittenti = frozenset({"nonrispondere@idealista.it"})

    def classifica(self, msg: Message) -> TipoEmail:
        try:
            html = html_del_messaggio(msg)
        except ErroreParser:
            return TipoEmail(self.portale, SCONOSCIUTO, False, dettaglio="nessuna parte HTML")
        camp = campagna(html)
        if camp is None:
            return TipoEmail(self.portale, SCONOSCIUTO, False, dettaglio="nessun utm_campaign")
        for prefisso, dettaglio in CAMPAGNE_SERVIZIO.items():
            if camp.startswith(prefisso):
                return TipoEmail(self.portale, SERVIZIO, False, dettaglio=dettaglio)
        for regola in REGOLE:
            if camp.startswith(regola.prefisso):
                m = _RE_RICERCA_OGGETTO.search(oggetto(msg))
                ricerca = m.group("ricerca").strip() if m else None
                return TipoEmail(self.portale, regola.nome, regola.elabora, ricerca, camp)
        return TipoEmail(self.portale, SCONOSCIUTO, False, dettaglio=f"utm_campaign={camp}")

    def estrai(self, msg: Message, tipo: TipoEmail) -> list[AnnuncioGrezzo]:
        html = html_del_messaggio(msg)
        regola = REGOLE_PER_NOME[tipo.nome]
        ricevuto = data_ricezione(msg)
        annunci = []
        for card in _cards(html, tipo):
            if tipo.nome.startswith("preferito"):
                if card.ruolo != "preferito":
                    continue  # "Appartamenti simili consigliati": fuori ambito
                evento, fonte = regola.evento, Fonte.PREFERITO
            elif card.ruolo == "consiglio":
                if tipo.nome != "giornaliero":
                    continue
                evento, fonte = Evento.NUOVO, Fonte.SUGGERIMENTO
            elif card.ruolo == "ribasso":
                evento, fonte = Evento.RIBASSO, Fonte.RICERCA
            elif card.ruolo == "nuovo":
                evento, fonte = Evento.NUOVO, Fonte.RICERCA
            else:
                continue
            annunci.append(self._annuncio(card, tipo, evento, fonte, ricevuto))
        return annunci

    def _annuncio(
        self, card: _Card, tipo: TipoEmail, evento: Evento, fonte: Fonte, ricevuto: datetime
    ) -> AnnuncioGrezzo:
        pezzi = [p for p in card.pezzi if not _RE_FRASE_VARIAZIONE.search(p)]
        titolo = card.titolo
        if not titolo:
            raise ErroreParser(f"card senza titolo (immobile {card.id})")
        attuale, precedente, attuale_txt, precedente_txt = _prezzi(pezzi)
        if attuale is None and card.id is not None:
            raise ErroreParser(f"card senza prezzo (immobile {card.id})")
        caratt = _caratteristiche(pezzi, titolo)
        descrizione = _descrizione(pezzi, titolo, caratt)
        parti = scomponi_titolo(titolo)
        mq = n.superficie(caratt)
        locali = n.locali(caratt)
        locali_txt = caratt if locali is not None else None
        if locali is None:
            locali = n.locali_da_tipologia(parti["tipologia"])
            locali_txt = parti["tipologia"] if locali is not None else None
        foto = next((f for f in map(n.foto, pezzi) if f), None)
        foto_txt = next((p for p in pezzi if n.foto(p)), None)
        prezzo_mq_txt = next((p for p in pezzi if n.prezzo_mq(p) is not None), None)

        logo = _RE_LOGO.search(card.html)
        if "Privato" in pezzi or (
            logo is None and tipo.dettaglio and tipo.dettaglio.endswith("_particular")
        ):
            inserzionista, agenzia = Inserzionista.PRIVATO, None
        elif logo or (tipo.dettaglio and tipo.dettaglio.endswith("_professional")):
            inserzionista, agenzia = Inserzionista.AGENZIA, logo.group("slug") if logo else None
        else:
            inserzionista, agenzia = None, None

        segnali: list[str] = []
        if attuale and attuale.da:
            segnali.append("prezzo_da")
        if any(p.lower() == "vendita all'asta" for p in pezzi):
            segnali.append("testo_vendita_all_asta")

        if card.id is not None:
            id_, url, provvisorio = card.id, f"https://www.idealista.it/immobile/{card.id}/", False
        else:
            id_, url, provvisorio = n.chiave_provvisoria(titolo, mq), None, True

        annuncio = AnnuncioGrezzo(
            id=f"{self.portale.value}:{id_}",
            portale=self.portale,
            id_provvisorio=provvisorio,
            url=url,
            evento=evento,
            fonte=fonte,
            tipo_email=tipo.nome,
            ricerca=card.ricerca,
            ricevuto_il=ricevuto,
            titolo=da_email(titolo, titolo),
            tipologia=da_email(parti["tipologia"], titolo),
            indirizzo=da_email(parti["indirizzo"], titolo),
            comune=da_email(parti["comune"], titolo),
            prezzo=da_email(attuale.valore if attuale else None, attuale_txt),
            prezzo_precedente=da_email(precedente.valore if precedente else None, precedente_txt),
            variazione_prezzo_pct=da_email(
                precedente.variazione_pct if precedente else None, precedente_txt
            ),
            prezzo_mq=da_email(n.prezzo_mq(prezzo_mq_txt), prezzo_mq_txt),
            mq=da_email(mq, caratt),
            locali=da_email(locali, locali_txt),
            camere=da_email(n.camere(caratt), caratt),
            piano=da_email(n.piano(caratt), caratt),
            ascensore=da_email(n.ascensore(caratt), caratt),
            box=da_email(n.box(caratt), caratt),
            descrizione=da_email(descrizione, descrizione),
            numero_foto=da_email(foto[0] if foto else None, foto_txt),
            visita_virtuale=da_email(foto[1] if foto else None, foto_txt),
            inserzionista=da_email(
                inserzionista, "Privato" if inserzionista == "privato" else None
            ),
            agenzia=da_email(agenzia, logo.group(0) if logo else None),
            segnali_asta=segnali,
        )
        completa_asta(annuncio, annuncio.segnali_asta, descrizione)
        return annuncio


PARSER = _Idealista()
