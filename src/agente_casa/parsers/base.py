"""Interfaccia comune dei parser per portale."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.message import Message
from email.utils import parseaddr, parsedate_to_datetime
from typing import Protocol

from agente_casa.model import AnnuncioGrezzo, Portale


@dataclass(frozen=True)
class TipoEmail:
    """Esito della classificazione di un'email."""

    portale: Portale
    nome: str
    """Tipo dell'email, es. ``express_nuovo``; ``sconosciuto`` se non riconosciuta."""
    elabora: bool
    """False per i tipi da ignorare (suggerimenti, email di servizio): producono zero annunci, non
    un errore."""
    ricerca: str | None = None
    dettaglio: str | None = None
    """Valore usato per classificare (es. ``utm_campaign``), utile nei report."""

    @property
    def sconosciuto(self) -> bool:
        return self.nome == SCONOSCIUTO


SCONOSCIUTO = "sconosciuto"
SERVIZIO = "servizio"
"""Email del portale che non è un avviso (es. il codice di accesso): si ignora."""


class ParserPortale(Protocol):
    portale: Portale
    mittenti: frozenset[str]

    def classifica(self, msg: Message) -> TipoEmail: ...

    def estrai(self, msg: Message, tipo: TipoEmail) -> list[AnnuncioGrezzo]: ...


@dataclass
class Esito:
    """Risultato dell'elaborazione di un'email."""

    riferimento: str
    portale: Portale | None
    tipo: TipoEmail | None
    annunci: list[AnnuncioGrezzo] = field(default_factory=list)
    errore: str | None = None

    @property
    def ignorata(self) -> bool:
        return self.tipo is not None and not self.tipo.elabora and self.errore is None


class ErroreParser(Exception):
    """L'email è di un tipo noto ma il parser non riesce a leggerla."""


def mittente(msg: Message) -> str:
    return parseaddr(str(msg.get("From", "")))[1].lower()


def oggetto(msg: Message) -> str:
    """Oggetto decodificato, con gli a capo e gli spazi multipli compressi."""
    return " ".join(str(msg.get("Subject", "")).split())


def data_ricezione(msg: Message) -> datetime:
    """Data dell'intestazione ``Date``, con fuso orario (UTC se manca)."""
    d = parsedate_to_datetime(str(msg["Date"]))
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def html_del_messaggio(msg: Message) -> str:
    for parte in msg.walk():
        if parte.get_content_type() == "text/html":
            dati = parte.get_payload(decode=True)
            return dati.decode(parte.get_content_charset() or "utf-8", "replace")
    raise ErroreParser("l'email non ha una parte HTML")
