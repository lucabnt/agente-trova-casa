"""Parser degli avvisi di Immobiliare.it (doc 10 §10.2)."""

from __future__ import annotations

import re
from email.message import Message

from agente_casa.model import AnnuncioGrezzo, Portale
from agente_casa.parsers.base import SCONOSCIUTO, ErroreParser, TipoEmail, oggetto

_RE_ISTANTANEA = re.compile(
    r"^\d+\s+nuov[oi]\s+annunc(?:io|i)\s+per\s+la\s+tua\s+ricerca\s+istantanea\W*?:\s*(?P<ricerca>.+)$",
    re.IGNORECASE,
)
_RE_RIDUZIONE = re.compile(
    r"riduzione\s+di\s+prezzo\s+per\s+\d+\s+annunc(?:io|i)\s+salvat[oi]", re.IGNORECASE
)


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
        raise ErroreParser("parser di Immobiliare.it non ancora implementato")


PARSER = _Immobiliare()
