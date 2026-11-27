"""Parser degli avvisi di Idealista (doc 10 §10.3)."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from email.message import Message

from agente_casa.model import AnnuncioGrezzo, Evento, Fonte, Portale
from agente_casa.parsers.base import (
    SCONOSCIUTO,
    ErroreParser,
    TipoEmail,
    html_del_messaggio,
    oggetto,
)

_RE_CAMPAGNA = re.compile(r"utm_campaign=([A-Za-z_]+)")
_RE_RICERCA_OGGETTO = re.compile(r"per la tua ricerca:\s*(?P<ricerca>.+?)!?\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class _Regola:
    prefisso: str
    nome: str
    elabora: bool
    evento: Evento | None = None
    fonte: Fonte | None = None


# L'ordine conta: vince il primo prefisso che corrisponde.
REGOLE = (
    _Regola("express_newAd_", "express_nuovo", True, Evento.NUOVO, Fonte.RICERCA),
    _Regola("express_priceDrop_", "express_ribasso", True, Evento.RIBASSO, Fonte.RICERCA),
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


def campagna(html: str) -> str | None:
    """Il valore di ``utm_campaign`` più frequente nei link dell'email."""
    valori = Counter(_RE_CAMPAGNA.findall(html))
    return valori.most_common(1)[0][0] if valori else None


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
        for regola in REGOLE:
            if camp.startswith(regola.prefisso):
                m = _RE_RICERCA_OGGETTO.search(oggetto(msg))
                ricerca = m.group("ricerca").strip() if m else None
                return TipoEmail(self.portale, regola.nome, regola.elabora, ricerca, camp)
        return TipoEmail(self.portale, SCONOSCIUTO, False, dettaglio=f"utm_campaign={camp}")

    def estrai(self, msg: Message, tipo: TipoEmail) -> list[AnnuncioGrezzo]:
        raise ErroreParser("parser di Idealista non ancora implementato")


PARSER = _Idealista()
