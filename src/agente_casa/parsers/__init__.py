"""Registro dei parser per portale.

Per aggiungere un portale (Subito…): un modulo con un oggetto che implementa
:class:`~agente_casa.parsers.base.ParserPortale`, aggiunto a ``PARSER`` qui sotto, più gli esempi in
``tests/fixtures/<portale>/``.
"""

from __future__ import annotations

from email.message import Message

from agente_casa.model import Portale
from agente_casa.parsers import casait, idealista, immobiliare, wikicasa
from agente_casa.parsers.base import ErroreParser, Esito, ParserPortale, mittente

PARSER: dict[Portale, ParserPortale] = {
    immobiliare.PARSER.portale: immobiliare.PARSER,
    idealista.PARSER.portale: idealista.PARSER,
    casait.PARSER.portale: casait.PARSER,
    wikicasa.PARSER.portale: wikicasa.PARSER,
}


def parser_per_mittente(indirizzo: str) -> ParserPortale | None:
    indirizzo = indirizzo.lower()
    dominio = indirizzo.rsplit("@", 1)[-1]
    for p in PARSER.values():
        if indirizzo in p.mittenti or any(dominio == m.rsplit("@", 1)[-1] for m in p.mittenti):
            return p
    return None


def elabora(msg: Message, riferimento: str = "") -> Esito:
    """Classifica l'email ed estrae gli annunci.

    Non solleva eccezioni: gli errori finiscono in ``Esito.errore``.
    """
    p = parser_per_mittente(mittente(msg))
    if p is None:
        dominio = mittente(msg).rsplit("@", 1)[-1] or "?"
        return Esito(
            riferimento, None, None, errore=f"portale non supportato (mittente @{dominio})"
        )
    tipo = p.classifica(msg)
    esito = Esito(riferimento, p.portale, tipo)
    if tipo.sconosciuto:
        esito.errore = f"tipo di email non riconosciuto ({tipo.dettaglio})"
        return esito
    if not tipo.elabora:
        return esito
    try:
        esito.annunci = p.estrai(msg, tipo)
    except ErroreParser as e:
        esito.errore = str(e)
        return esito
    if not esito.annunci:
        esito.errore = "nessun annuncio estratto da un'email che dovrebbe contenerne"
    return esito
