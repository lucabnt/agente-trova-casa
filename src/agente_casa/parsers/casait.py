"""Parser degli avvisi di Casa.it (doc 10 §10.7).

Il template è MJML, senza classi o commenti con un significato. L'annuncio si riconosce dal link
``/immobili/<id>/``, ripetuto su foto, titolo e pulsante: la card è il più piccolo elemento che
contiene tutti i link dello stesso ID. Il tipo di email è in ``utm_campaign``, la sezione
dell'annuncio in ``utm_content``.

Finora ci sono due tipi di email (nuovi annunci senza suggerimenti e riepilogo giornaliero): gli
altri sono errori, non tentativi, perché non se ne conosce la struttura (per esempio dov'è il prezzo
vecchio in un ribasso).
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime
from email.message import Message
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup, Tag

from agente_casa import normalizza as n
from agente_casa.model import AnnuncioGrezzo, Evento, Fonte, Portale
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

_RE_LINK = re.compile(r"^https?://www\.casa\.it/immobili/(?P<id>\d+)/", re.IGNORECASE)
_RE_RICERCA = re.compile(r"^La tua ricerca\s+(?P<ricerca>.+)$", re.IGNORECASE)
_RE_LUOGO = re.compile(r"^(?:(?P<zona>.+),\s*)?(?P<comune>[^,]+?)\s*\([A-Z]{2}\)$")
_RE_IN_VENDITA = re.compile(r"^(?:in\s+vendita|all'asta)\b\s*", re.IGNORECASE)
_RE_ALL_ASTA = re.compile(r"\ball'asta\b", re.IGNORECASE)
# Accesso senza password: il codice è nell'oggetto, che quindi non va mai riportato altrove.
_RE_CODICE_ACCESSO = re.compile(r"\bcodice di verifica\b", re.IGNORECASE)
_TIPI = (
    ("express_newAd_noSugg_", "express_nuovo"),
    ("daily_expressRecap_", "riepilogo"),
)
_SEZIONE_RICERCA = "emailAlertAds"
_SEZIONE_SIMILI = "relatedAds"
_RE_SIMILI_DELLA_RICERCA = re.compile(r"\bAnnunci della tua ricerca\b", re.IGNORECASE)
_RE_ETICHETTA_ASTA = re.compile(r"^ASTA\b")


def _utm(a: Tag, nome: str) -> str | None:
    return next(iter(parse_qs(urlsplit(a["href"]).query).get(nome, [])), None)


def _links(zuppa: Tag) -> list[tuple[str, Tag]]:
    """I link agli annunci, con l'ID, nell'ordine dell'email."""
    trovati = ((_RE_LINK.match(a["href"]), a) for a in zuppa.find_all("a", href=True))
    return [(m.group("id"), a) for m, a in trovati if m]


def _chiavi(zuppa: Tag) -> list[tuple[tuple[str, str | None], Tag]]:
    """Come ``_links``, con la sezione accanto all'ID: un annuncio può stare in due sezioni."""
    return [((i, _utm(a, "utm_content")), a) for i, a in _links(zuppa)]


def campagna(zuppa: Tag) -> str | None:
    """``utm_campaign`` dei link agli annunci (quelli alle app ne hanno un'altra)."""
    valori = Counter(v for _, a in _links(zuppa) if (v := _utm(a, "utm_campaign")))
    return valori.most_common(1)[0][0] if valori else None


def _ricerca(zuppa: Tag) -> str | None:
    """Il nome della ricerca salvata, dal blocco "La tua ricerca <nome>" in fondo all'email."""
    for el in zuppa.find_all("strong"):
        m = _RE_RICERCA.match(n.pulisci_testo(el.get_text(" ")))
        if m:
            return m.group("ricerca")
    return None


def _fonte(id_: str, sezione: str | None, tipo: TipoEmail, zuppa: Tag) -> Fonte:
    """La fonte dalla sezione dell'annuncio.

    Gli "Annunci simili" del riepilogo rispettano i filtri se l'email dice che sono "della tua
    ricerca"; senza quella frase sono consigli fuori dai filtri (D16).
    """
    if sezione == _SEZIONE_RICERCA or (sezione is None and tipo.nome == "express_nuovo"):
        return Fonte.RICERCA
    if sezione == _SEZIONE_SIMILI:
        testo = n.pulisci_testo(zuppa.get_text(" "))
        return Fonte.RICERCA if _RE_SIMILI_DELLA_RICERCA.search(testo) else Fonte.SUGGERIMENTO
    raise ErroreParser(f"sezione non riconosciuta: utm_content={sezione} (immobile {id_})")


def _card(chiave: tuple[str, str | None], links: list[tuple[tuple[str, str | None], Tag]]) -> Tag:
    """Il più piccolo elemento che contiene tutti i link dell'annuncio e nessuno di altri."""
    suoi = [a for c, a in links if c == chiave]
    for el in suoi[0].parents:
        dentro = _chiavi(el)
        if any(c != chiave for c, _ in dentro):
            break
        if len(dentro) == len(suoi):
            return el
    raise ErroreParser(f"card non delimitata (immobile {chiave[0]})")


def scomponi_titolo(titolo: str) -> dict[str, str | None]:
    """``<Tipologia> in vendita in <indirizzo>`` → tipologia e indirizzo.

    Il comune non è nel titolo: sta nella riga sotto, ``<zona>, <comune> (<provincia>)``.
    """
    tipologia, resto = tipologia_e_resto(titolo)
    resto = _RE_IN_VENDITA.sub("", resto)
    indirizzo = None
    if resto.lower().startswith("in "):
        indirizzo = resto[3:].strip(" ,") or None
    return {"tipologia": tipologia, "indirizzo": indirizzo}


class _Casait:
    portale = Portale.CASAIT
    mittenti = frozenset({"noreply@casa.it"})

    def classifica(self, msg: Message) -> TipoEmail:
        if _RE_CODICE_ACCESSO.search(oggetto(msg)):
            return TipoEmail(self.portale, SERVIZIO, False, dettaglio="codice di accesso")
        try:
            zuppa = BeautifulSoup(html_del_messaggio(msg), "lxml")
        except ErroreParser:
            return TipoEmail(self.portale, SCONOSCIUTO, False, dettaglio="nessuna parte HTML")
        camp = campagna(zuppa)
        if camp is None:
            return TipoEmail(
                self.portale, SCONOSCIUTO, False, dettaglio="nessun annuncio con utm_campaign"
            )
        for prefisso, nome in _TIPI:
            if camp.startswith(prefisso):
                return TipoEmail(self.portale, nome, True, _ricerca(zuppa), camp)
        return TipoEmail(self.portale, SCONOSCIUTO, False, dettaglio=f"utm_campaign={camp}")

    def estrai(self, msg: Message, tipo: TipoEmail) -> list[AnnuncioGrezzo]:
        zuppa = BeautifulSoup(html_del_messaggio(msg), "lxml")
        ricevuto = data_ricezione(msg)
        links = _chiavi(zuppa)
        annunci: dict[str, AnnuncioGrezzo] = {}
        for chiave in dict.fromkeys(c for c, _ in links):
            id_, sezione = chiave
            fonte = _fonte(id_, sezione, tipo, zuppa)
            # Se un annuncio è in due sezioni vale quella della ricerca.
            if id_ not in annunci or (
                fonte is Fonte.RICERCA and annunci[id_].fonte is Fonte.SUGGERIMENTO
            ):
                annunci[id_] = self._annuncio(id_, _card(chiave, links), tipo, fonte, ricevuto)
        return list(annunci.values())

    def _annuncio(
        self, id_: str, card: Tag, tipo: TipoEmail, fonte: Fonte, ricevuto: datetime
    ) -> AnnuncioGrezzo:
        testi_link = [n.pulisci_testo(a.get_text(" ")) for _, a in _links(card)]
        pulsante = next((t for t in testi_link if n.foto(t)), None)
        titolo = next(
            (t.strip(" ,") for t in testi_link if t and not t.lower().startswith("vedi")), None
        )
        if not titolo:
            raise ErroreParser(f"card senza titolo (immobile {id_})")
        # Le righe della card sono i <div> più interni.
        righe = [
            n.pulisci_testo(d.get_text(" ")) for d in card.find_all("div") if d.find("div") is None
        ]
        righe = [r for r in righe if r and r.strip(" ,") != titolo]

        prezzo_txt = next((r for r in righe if n.prezzo(r)), None)
        prezzo = n.prezzo(prezzo_txt)
        if prezzo is None:
            raise ErroreParser(f"card senza prezzo (immobile {id_})")
        caratt = next((r for r in righe if n.superficie(r) is not None or n.locali(r)), None)
        luogo = next((m for m in map(_RE_LUOGO.match, righe) if m), None)
        zona = luogo.group("zona") if luogo else None
        comune = luogo.group("comune") if luogo else None
        luogo_txt = luogo.group(0) if luogo else None
        parti = scomponi_titolo(titolo)
        locali, locali_txt = n.locali(caratt), caratt
        if locali is None:
            locali = n.locali_da_tipologia(parti["tipologia"])
            locali_txt = parti["tipologia"]
        foto = n.foto(pulsante)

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
            url=f"https://www.casa.it/immobili/{id_}/",
            evento=Evento.NUOVO,
            fonte=fonte,
            tipo_email=tipo.nome,
            ricerca=tipo.ricerca,
            ricevuto_il=ricevuto,
            titolo=da_email(titolo, titolo),
            tipologia=da_email(parti["tipologia"], titolo),
            indirizzo=da_email(parti["indirizzo"], titolo),
            comune=da_email(comune, luogo_txt),
            zona=da_email(zona, luogo_txt),
            prezzo=da_email(prezzo.valore, prezzo_txt),
            mq=da_email(n.superficie(caratt), caratt),
            locali=da_email(locali, locali_txt),
            bagni=da_email(n.bagni(caratt), caratt),
            piano=da_email(n.piano(caratt), caratt),
            numero_foto=da_email(foto[0] if foto else None, pulsante),
            segnali_asta=segnali,
        )
        completa_asta(annuncio, annuncio.segnali_asta, None)
        return annuncio


PARSER = _Casait()
