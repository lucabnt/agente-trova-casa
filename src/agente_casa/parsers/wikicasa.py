"""Parser degli avvisi di Wikicasa (doc 10 §10.8).

I link passano dal tracciamento di Mailgun, che contiene in chiaro (zlib + base64) la destinazione
``https://www.wikicasa.it/<id>/`` ma anche l'indirizzo email del destinatario: si decodificano senza
aprirli e non si salvano mai. La card è il più piccolo elemento che contiene tutti i link dello
stesso ID.

Finora c'è un solo tipo di email (nuovi annunci di una ricerca). I commenti del template dividono
l'email in sezioni: gli annunci prima dei commenti e nella sezione ``FREE REAL ESTATE`` sono della
ricerca; quelli in ``SIMILAR RE WIKICASA`` ("Pochi annunci? Ecco altri N annunci che soddisfano in
parte la tua ricerca") sono suggerimenti. Un annuncio in un'altra sezione ``SIMILAR RE``, una
sezione dei simili senza quella frase e una card con più di un prezzo (un ribasso?) sono errori,
non tentativi.
"""

from __future__ import annotations

import base64
import binascii
import re
import zlib
from datetime import datetime
from email.message import Message
from itertools import pairwise
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup, Comment, Tag

from agente_casa import normalizza as n
from agente_casa.model import AnnuncioGrezzo, Evento, Fonte, Portale
from agente_casa.parsers.base import (
    SCONOSCIUTO,
    ErroreParser,
    TipoEmail,
    data_ricezione,
    html_del_messaggio,
)
from agente_casa.parsers.comune import completa_asta, da_email, tipologia_e_resto

HOST_TRACCIAMENTO = "email.notifiche.wikicasa.it"
_RE_TRACCIATO = re.compile(
    rf"^https?://{re.escape(HOST_TRACCIAMENTO)}/c/(?P<dati>[\w-]+)$", re.IGNORECASE | re.ASCII
)
_RE_ANNUNCIO = re.compile(r"^https?://www\.wikicasa\.it/(?P<id>[0-9]+)/?(?:[?#]|$)", re.IGNORECASE)
_RE_INTESTAZIONE = re.compile(r"^\d+\s+nuov[oi]\s+annunc(?:io|i)\s+per:$", re.IGNORECASE)
_RE_SEZIONE_RICERCA = re.compile(r"^\s*FREE REAL ESTATE\b")
_RE_SEZIONE_SIMILI = re.compile(r"^\s*SIMILAR RE WIKICASA\b")
_RE_ALTRA_SEZIONE = re.compile(r"^\s*SIMILAR RE\b")
_RE_FRASE_SIMILI = re.compile(
    r"\baltri\s+(?P<quanti>\d+)\s+annunc(?:io|i)\s+che\s+soddisfan[oa]\s+in\s+parte\b",
    re.IGNORECASE,
)
_RE_ALL_ASTA = re.compile(r"\ball'asta\b", re.IGNORECASE)
_RE_ETICHETTA_ASTA = re.compile(r"^asta\b", re.IGNORECASE)
_CAMPAGNA_NUOVI = "Nuovi Immobili"
_CLASSE_TITOLO = "real-estate-address-email"
_MASSIMO_LINK = 8192


def destinazione(url: str) -> str | None:
    """L'URL a cui porta un link di tracciamento, senza aprirlo; ``None`` se non si legge."""
    m = _RE_TRACCIATO.match(url)
    if m is None:
        return None
    dati = m.group("dati")
    try:
        compresso = base64.urlsafe_b64decode(dati + "=" * (-len(dati) % 4))
        testo = zlib.decompressobj().decompress(compresso, _MASSIMO_LINK).decode("utf-8")
    except (binascii.Error, zlib.error, UnicodeDecodeError):
        return None
    return next(iter(parse_qs(testo).get("l", [])), None)


def annuncio_del_link(url: str) -> str | None:
    """La pagina dell'annuncio a cui porta un link, diretto o tracciato."""
    finale = destinazione(url) or url
    return finale if _RE_ANNUNCIO.match(finale) else None


def _id(url: str) -> str | None:
    m = _RE_ANNUNCIO.match(annuncio_del_link(url) or "")
    return m.group("id") if m else None


def _links(zuppa: Tag) -> list[tuple[str, Tag]]:
    """I link agli annunci, con l'ID, nell'ordine dell'email."""
    trovati = ((_id(a["href"]), a) for a in zuppa.find_all("a", href=True))
    return [(i, a) for i, a in trovati if i]


def _campagne(links: list[tuple[str, Tag]]) -> set[str]:
    """``utm_campaign`` dei link agli annunci (stringa vuota se manca)."""
    query = (urlsplit(annuncio_del_link(a["href"]) or "").query for _, a in links)
    return {next(iter(parse_qs(q).get("utm_campaign", [])), "") for q in query}


def _ricerca(zuppa: Tag) -> str | None:
    """Il nome della ricerca salvata, nel paragrafo dopo "N nuovi annunci per:"."""
    paragrafi = [n.pulisci_testo(p.get_text(" ")) for p in zuppa.find_all("p")]
    for prima, dopo in pairwise(paragrafi):
        if _RE_INTESTAZIONE.match(prima):
            return dopo or None
    return None


def _sezioni(zuppa: Tag) -> dict[str, Fonte]:
    """La fonte di ogni annuncio, dalla sezione del template in cui sta, nell'ordine dell'email.

    Se un annuncio è sia nella ricerca sia tra i simili, vale la ricerca.
    """
    fonti: dict[str, Fonte] = {}
    simili: set[str] = set()
    sezione: Fonte | None = Fonte.RICERCA
    for el in zuppa.descendants:
        if isinstance(el, Comment):
            if _RE_SEZIONE_RICERCA.match(el):
                sezione = Fonte.RICERCA
            elif _RE_SEZIONE_SIMILI.match(el):
                sezione = Fonte.SUGGERIMENTO
            elif _RE_ALTRA_SEZIONE.match(el):
                sezione = None
        elif isinstance(el, Tag) and el.name == "a" and el.has_attr("href"):
            if not (id_ := _id(el["href"])):
                continue
            if sezione is None:
                raise ErroreParser(f"sezione non ancora vista (immobile {id_})")
            if sezione is Fonte.SUGGERIMENTO:
                simili.add(id_)
            if fonti.get(id_) is not Fonte.RICERCA:
                fonti[id_] = sezione
    if simili:
        m = _RE_FRASE_SIMILI.search(n.pulisci_testo(zuppa.get_text(" ")))
        if m is None:
            raise ErroreParser("sezione dei simili senza la frase 'altri N annunci'")
        if int(m.group("quanti")) != len(simili):
            raise ErroreParser(
                f"sezione dei simili con {len(simili)} annunci invece di {m.group('quanti')}"
            )
    return fonti


def annunci_in_free_real_estate(html: str) -> bool:
    """Se l'email ha annunci nella sezione ``FREE REAL ESTATE`` (per la scelta degli esempi)."""
    sezione = False
    for el in BeautifulSoup(html, "lxml").descendants:
        if isinstance(el, Comment):
            if _RE_SEZIONE_RICERCA.match(el):
                sezione = True
            elif _RE_ALTRA_SEZIONE.match(el):
                sezione = False
        elif sezione and isinstance(el, Tag) and el.name == "a" and _id(el.get("href", "")):
            return True
    return False


def _card(id_: str, links: list[tuple[str, Tag]]) -> Tag:
    """Il più piccolo elemento che contiene tutti i link dell'annuncio e nessuno di altri."""
    suoi = [a for i, a in links if i == id_]
    for el in suoi[0].parents:
        dentro = _links(el)
        if any(i != id_ for i, _ in dentro):
            break
        if len(dentro) == len(suoi):
            return el
    raise ErroreParser(f"card non delimitata (immobile {id_})")


def scomponi_titolo(forma: str) -> dict[str, str | None]:
    """``<Tipologia> - [<indirizzo>], <comune>`` → tipologia, indirizzo e comune.

    Un comune troncato ("Pradolfo ...") non è un comune: resta ``None``.
    """
    tipologia, resto = tipologia_e_resto(forma)
    if tipologia is None:
        # Tipologia sconosciuta: non si indovina, ma non deve finire nell'indirizzo.
        resto = resto.partition(" - ")[2]
    indirizzo, _, comune = resto.removeprefix("-").rpartition(",")
    comune = comune.strip()
    return {
        "tipologia": tipologia,
        "indirizzo": indirizzo.strip(" ,") or None,
        "comune": None if comune.endswith(("...", "…")) else comune or None,
    }


def _titolo(id_: str, card: Tag) -> str:
    """``<Tipologia> - <indirizzo>, <comune>``, dal testo alternativo della foto.

    Il testo visibile dice lo stesso, ma tronca i nomi lunghi: si usa solo se manca l'altro.
    """
    for img in card.find_all("img", alt=True):
        alt = n.pulisci_testo(img["alt"])
        if " - " in alt and "," in alt:
            return alt
    for a in card.find_all("a", class_=_CLASSE_TITOLO):
        luogo = n.pulisci_testo(a.strong.get_text(" ")) if a.strong else ""
        tipologia = n.pulisci_testo(a.get_text(" ")).removesuffix(luogo).strip()
        if luogo and tipologia:
            return f"{tipologia} - {luogo}"
    raise ErroreParser(f"card senza titolo (immobile {id_})")


class _Wikicasa:
    portale = Portale.WIKICASA
    mittenti = frozenset({"noreply@notifiche.wikicasa.it"})

    def classifica(self, msg: Message) -> TipoEmail:
        def sconosciuto(dettaglio: str) -> TipoEmail:
            return TipoEmail(self.portale, SCONOSCIUTO, False, dettaglio=dettaglio)

        try:
            zuppa = BeautifulSoup(html_del_messaggio(msg), "lxml")
        except ErroreParser:
            return sconosciuto("nessuna parte HTML")
        links = _links(zuppa)
        if not links:
            return sconosciuto("nessun link a un annuncio")
        campagne = _campagne(links)
        if campagne != {_CAMPAGNA_NUOVI}:
            return sconosciuto(f"utm_campaign={', '.join(sorted(campagne))}")
        ricerca = _ricerca(zuppa)
        if ricerca is None:
            return sconosciuto("manca il nome della ricerca")
        return TipoEmail(self.portale, "nuovi_annunci", True, ricerca, _CAMPAGNA_NUOVI)

    def estrai(self, msg: Message, tipo: TipoEmail) -> list[AnnuncioGrezzo]:
        zuppa = BeautifulSoup(html_del_messaggio(msg), "lxml")
        fonti = _sezioni(zuppa)
        ricevuto = data_ricezione(msg)
        links = _links(zuppa)
        return [
            self._annuncio(id_, _card(id_, links), tipo, fonte, ricevuto)
            for id_, fonte in fonti.items()
        ]

    def _annuncio(
        self, id_: str, card: Tag, tipo: TipoEmail, fonte: Fonte, ricevuto: datetime
    ) -> AnnuncioGrezzo:
        forma = _titolo(id_, card)
        parti = scomponi_titolo(forma)
        titolo = forma.replace(" - ,", " -", 1)
        # Senza separatore, perché "m<sup>2</sup>" resti attaccato.
        righe = [n.pulisci_testo(p.get_text("")) for p in card.find_all("p")]

        prezzo_txt = next((r for r in righe if n.prezzo(r)), None)
        prezzo = n.prezzo(prezzo_txt)
        if prezzo is None:
            raise ErroreParser(f"card senza prezzo (immobile {id_})")
        if sum(r.count("€") for r in righe) > 1:
            raise ErroreParser(f"card con più prezzi (immobile {id_})")
        caratt = next((r for r in righe if n.superficie(r) is not None or n.locali(r)), None)
        locali, locali_txt = n.locali(caratt), caratt
        if locali is None:
            locali, locali_txt = n.locali_da_tipologia(parti["tipologia"]), parti["tipologia"]

        segnali: list[str] = []
        if _RE_ALL_ASTA.search(titolo):
            segnali.append("titolo_all_asta")
        if any(_RE_ETICHETTA_ASTA.match(r) for r in righe):
            segnali.append("etichetta_asta")
        if prezzo.da:
            segnali.append("prezzo_da")

        annuncio = AnnuncioGrezzo(
            id=f"{self.portale.value}:{id_}",
            portale=self.portale,
            id_provvisorio=False,
            url=f"https://www.wikicasa.it/{id_}/",
            evento=Evento.NUOVO,
            fonte=fonte,
            tipo_email=tipo.nome,
            ricerca=tipo.ricerca,
            ricevuto_il=ricevuto,
            titolo=da_email(titolo, forma),
            tipologia=da_email(parti["tipologia"], forma),
            indirizzo=da_email(parti["indirizzo"], forma),
            comune=da_email(parti["comune"], forma),
            prezzo=da_email(prezzo.valore, prezzo_txt),
            mq=da_email(n.superficie(caratt), caratt),
            locali=da_email(locali, locali_txt),
            bagni=da_email(n.bagni(caratt), caratt),
            segnali_asta=segnali,
        )
        completa_asta(annuncio, annuncio.segnali_asta, None)
        return annuncio


PARSER = _Wikicasa()
