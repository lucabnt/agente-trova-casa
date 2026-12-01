"""Parser degli avvisi di Immobiliare.it (doc 10 §10.2).

Ogni annuncio è una ``<table class="realEstateBlock">`` con elementi ``realEstateBlock__*``.
L'email non contiene l'ID dell'annuncio (solo link di tracciamento cifrati): l'ID è provvisorio,
``immobiliare:h-<hash(titolo normalizzato, m²)>``.
"""

from __future__ import annotations

import re
from email.message import Message
from urllib.parse import urlsplit

from bs4 import BeautifulSoup, Tag

from agente_casa import normalizza as n
from agente_casa.model import AnnuncioGrezzo, Evento, Fonte, Inserzionista, Portale
from agente_casa.parsers.base import (
    SCONOSCIUTO,
    ErroreParser,
    TipoEmail,
    data_ricezione,
    html_del_messaggio,
    oggetto,
)
from agente_casa.parsers.comune import completa_asta, da_email, tipologia_e_resto

_RE_ISTANTANEA = re.compile(
    r"^\d+\s+nuov[oi]\s+annunc(?:io|i)\s+per\s+la\s+tua\s+ricerca\s+istantanea"
    r"\W*?:\s*(?P<ricerca>.+)$",
    re.IGNORECASE,
)
_RE_RIDUZIONE = re.compile(
    r"riduzione\s+di\s+prezzo\s+per\s+\d+\s+annunc(?:io|i)\s+salvat[oi]", re.IGNORECASE
)
_RE_ALL_ASTA = re.compile(r"\s+all'asta\b", re.IGNORECASE)
# Parti del titolo che descrivono l'immobile invece dell'indirizzo ("Trilocale buono stato, Arlo").
_RE_NON_INDIRIZZO = re.compile(
    r"^(?:-\s*)?(?:buono stato|ottimo stato|da ristrutturare|ristrutturato|nuovo|abitabile"
    r"|\d+\s*m²|piano\s+\w+|\d{5})$",
    re.IGNORECASE,
)


HOST_TRACCIAMENTO = "clicks.immobiliare.it"


def _link_di_tracciamento(blocco: Tag) -> str | None:
    """Link del pulsante (o del titolo) dell'annuncio: personale, da non salvare mai nei dati."""
    for selettore in ("button", "title"):
        for a in blocco.select(f".realEstateBlock__{selettore} a[href]"):
            parti = urlsplit(a["href"])
            if parti.scheme == "https" and parti.hostname == HOST_TRACCIAMENTO:
                return a["href"]
    return None


def _testo(blocco: Tag, classe: str) -> str | None:
    el = blocco.select_one(f".realEstateBlock__{classe}")
    if el is None:
        return None
    return n.pulisci_testo(el.get_text(" ")) or None


def scomponi_titolo(titolo: str, zona: str | None) -> dict[str, str | None]:
    """``<Tipologia> [all'asta] <indirizzo>, [<zona>,] <comune>`` → tipologia, indirizzo, comune."""
    parti = [p.strip() for p in titolo.split(",")]
    comune = parti[-1] if len(parti) > 1 else None
    testa = _RE_ALL_ASTA.sub("", parti[0])
    tipologia, resto = tipologia_e_resto(testa)
    resto = resto.strip(" -")
    indirizzo = resto if resto and not _RE_NON_INDIRIZZO.match(resto) else None
    for mezzo in parti[1:-1]:
        if zona and mezzo.lower() == zona.lower():
            continue
        if indirizzo and re.match(r"^\d", mezzo):  # numero civico dopo la virgola
            indirizzo = f"{indirizzo}, {mezzo}"
    return {"tipologia": tipologia, "indirizzo": indirizzo, "comune": comune}


class _Immobiliare:
    portale = Portale.IMMOBILIARE
    mittenti = frozenset({"noreply@notifiche.immobiliare.it"})

    def classifica(self, msg: Message) -> TipoEmail:
        ogg = oggetto(msg)
        m = _RE_ISTANTANEA.match(ogg)
        if m:
            return TipoEmail(self.portale, "istantanea", True, ricerca=m.group("ricerca").strip())
        if _RE_RIDUZIONE.search(ogg):
            return TipoEmail(self.portale, "riduzione_preferito", True)
        return TipoEmail(self.portale, SCONOSCIUTO, False, dettaglio=f"oggetto: {ogg[:80]}")

    def estrai(self, msg: Message, tipo: TipoEmail) -> list[AnnuncioGrezzo]:
        zuppa = BeautifulSoup(html_del_messaggio(msg), "lxml")
        blocchi = zuppa.select("table.realEstateBlock")
        if not blocchi:
            raise ErroreParser("nessun blocco realEstateBlock nell'email")
        ricevuto = data_ricezione(msg)
        return [self._annuncio(b, tipo, ricevuto) for b in blocchi]

    def link_email(self, msg: Message, tipo: TipoEmail) -> dict[str, str]:
        """ID dell'annuncio → link di tracciamento, solo per i pulsanti Telegram (D14)."""
        zuppa = BeautifulSoup(html_del_messaggio(msg), "lxml")
        ricevuto = data_ricezione(msg)
        link = {}
        for blocco in zuppa.select("table.realEstateBlock"):
            url = _link_di_tracciamento(blocco)
            if url:
                link[self._annuncio(blocco, tipo, ricevuto).id] = url
        return link

    def _annuncio(self, blocco: Tag, tipo: TipoEmail, ricevuto) -> AnnuncioGrezzo:
        titolo = _testo(blocco, "title")
        if not titolo:
            raise ErroreParser("annuncio senza titolo (realEstateBlock__title)")
        zona = _testo(blocco, "subtitle")
        prezzo_txt = _testo(blocco, "price")
        ribasso_txt = _testo(blocco, "loweredPrice")
        caratteristiche = _testo(blocco, "features") or ""
        voci = [v.strip() for v in caratteristiche.split("|")]

        def voce(funzione):
            for v in voci:
                valore = funzione(v)
                if valore is not None:
                    return valore, v
            return None, None

        prezzo = n.prezzo(prezzo_txt)
        precedente = n.prezzo(ribasso_txt)
        mq, mq_txt = voce(n.superficie)
        locali, locali_txt = voce(n.locali)
        bagni, bagni_txt = voce(n.bagni)
        parti = scomponi_titolo(titolo, zona)
        if locali is None:
            locali = n.locali_da_tipologia(parti["tipologia"])
            locali_txt = parti["tipologia"] if locali is not None else None

        segnali: list[str] = []
        if _RE_ALL_ASTA.search(titolo):
            segnali.append("titolo_all_asta")
        if prezzo and prezzo.da:
            segnali.append("prezzo_da")

        evento = Evento.RIBASSO if precedente else Evento.NUOVO
        fonte = Fonte.PREFERITO if tipo.nome == "riduzione_preferito" else Fonte.RICERCA
        annuncio = AnnuncioGrezzo(
            id=f"{self.portale.value}:{n.chiave_provvisoria(titolo, mq)}",
            portale=self.portale,
            id_provvisorio=True,
            evento=evento,
            fonte=fonte,
            tipo_email=tipo.nome,
            ricerca=tipo.ricerca,
            ricevuto_il=ricevuto,
            titolo=da_email(titolo, titolo),
            tipologia=da_email(parti["tipologia"], titolo),
            indirizzo=da_email(parti["indirizzo"], titolo),
            comune=da_email(parti["comune"], titolo),
            zona=da_email(zona, zona),
            prezzo=da_email(prezzo.valore if prezzo else None, prezzo_txt),
            prezzo_precedente=da_email(precedente.valore if precedente else None, ribasso_txt),
            variazione_prezzo_pct=da_email(
                precedente.variazione_pct if precedente else None, ribasso_txt
            ),
            mq=da_email(mq, mq_txt),
            locali=da_email(locali, locali_txt),
            bagni=da_email(bagni, bagni_txt),
            inserzionista=da_email(
                Inserzionista.AGENZIA
                if blocco.select_one(".realEstateBlock__agencyLogo")
                else None,
                "logo dell'agenzia",
            ),
            segnali_asta=segnali,
        )
        completa_asta(annuncio, annuncio.segnali_asta, None)
        return annuncio


PARSER = _Immobiliare()
