"""Riconoscimento dello stesso immobile tra inserzioni diverse (RF-07, doc 06, D11, doc 10 §10.5).

Regole, in quest'ordine:
1. stesso ID di inserzione;
2. aste con tribunale, procedura e lotto uguali;
3. tolleranze: stesso comune e categoria, m² ±3, prezzo ±3%; piano e indirizzo, se presenti su
   entrambi, devono essere compatibili. Sullo stesso portale si unisce solo se le due agenzie
   sono note e diverse: due annunci della stessa agenzia sono di solito unità diverse.
"""

from __future__ import annotations

import re
from collections import defaultdict

from agente_casa import normalizza as n
from agente_casa.model import AnnuncioGrezzo, DatiImmobile, Immobile, Unione

TOLLERANZA_MQ = 3
TOLLERANZA_PREZZO = 0.03

_ROMANI = {
    r: str(i)
    for i, r in enumerate(
        [
            "i",
            "ii",
            "iii",
            "iv",
            "v",
            "vi",
            "vii",
            "viii",
            "ix",
            "x",
            "xi",
            "xii",
            "xiii",
            "xiv",
            "xv",
            "xvi",
            "xvii",
            "xviii",
            "xix",
            "xx",
        ],
        start=1,
    )
}
_RE_SNC = re.compile(r"\bs\.?\s*n\.?\s*c\.?(?=\s|$)|\bsenza\s+numero\b|\bcivico\b|\bn\.(?=\s*\d)")


def normalizza_comune(testo: str | None) -> str | None:
    t = n.pulisci_testo(testo).lower()
    return re.sub(r"[^\w']+", " ", t).strip() or None


def normalizza_indirizzo(testo: str | None) -> str | None:
    """Minuscole, numeri romani in arabi, virgole e "snc" tolti (doc 10 §10.5)."""
    t = _RE_SNC.sub(" ", n.pulisci_testo(testo).lower())
    parole = re.sub(r"[^\w']+", " ", t).split()
    t = " ".join(_ROMANI.get(p, p) for p in parole)
    return t or None


def indirizzi_compatibili(a: str | None, b: str | None) -> bool:
    """Compatibili se uno manca, o se uno è l'inizio dell'altro (``via roma`` e ``via roma 10``)."""
    pa, pb = (normalizza_indirizzo(a) or "").split(), (normalizza_indirizzo(b) or "").split()
    if not pa or not pb:
        return True
    corto, lungo = sorted((pa, pb), key=len)
    return lungo[: len(corto)] == corto


def chiave_asta(dati: DatiImmobile) -> tuple[str, str, str] | None:
    if dati.asta is None:
        return None
    valori = (dati.asta.tribunale.valore, dati.asta.procedura.valore, dati.asta.lotto.valore)
    if any(v is None for v in valori):
        return None
    return tuple(str(v).strip().lower() for v in valori)  # type: ignore[return-value]


def _agenzia(testo: str | None) -> str | None:
    return n.pulisci_testo(testo).lower() or None


def distanza(annuncio: AnnuncioGrezzo, immobile: Immobile) -> float | None:
    """Distanza secondo le tolleranze (regola 3), ``None`` se non sono lo stesso immobile."""
    if annuncio.categoria != immobile.categoria:
        return None
    comune = normalizza_comune(annuncio.comune.valore)
    if comune is None or comune != normalizza_comune(immobile.comune.valore):
        return None
    mq_a, mq_i = annuncio.mq.valore, immobile.mq.valore
    if mq_a is None or mq_i is None or abs(mq_a - mq_i) > TOLLERANZA_MQ:
        return None

    prezzi_a = {p for p in (annuncio.prezzo.valore, annuncio.prezzo_precedente.valore) if p}
    prezzi_i = {i.prezzo for i in immobile.inserzioni if i.prezzo} | (
        {immobile.prezzo.valore} if immobile.prezzo.valore else set()
    )
    scarti = [abs(a - b) / max(a, b) for a in prezzi_a for b in prezzi_i]
    if not scarti or min(scarti) > TOLLERANZA_PREZZO:
        return None

    piano_a, piano_i = annuncio.piano.valore, immobile.piano.valore
    if piano_a is not None and piano_i is not None and piano_a.numero != piano_i.numero:
        return None
    if not indirizzi_compatibili(annuncio.indirizzo.valore, immobile.indirizzo.valore):
        return None

    agenzia_a = _agenzia(annuncio.agenzia.valore)
    for ins in immobile.inserzioni:
        if ins.portale != annuncio.portale:
            continue
        agenzia_i = _agenzia(ins.agenzia)
        if agenzia_a is None or agenzia_i is None or agenzia_a == agenzia_i:
            return None

    return abs(mq_a - mq_i) / TOLLERANZA_MQ + min(scarti) / TOLLERANZA_PREZZO


class IndiceDoppioni:
    """Indice degli immobili noti per cercare quello a cui appartiene un annuncio."""

    def __init__(self) -> None:
        self._inserzioni: dict[str, str] = {}
        self._aste: dict[tuple[str, str, str], str] = {}
        self._comuni: dict[str | None, set[str]] = defaultdict(set)

    def aggiungi(self, immobile: Immobile) -> None:
        """Da chiamare dopo ogni modifica dell'immobile."""
        for ins in immobile.inserzioni:
            self._inserzioni.setdefault(ins.id, immobile.id)
        chiave = chiave_asta(immobile)
        if chiave is not None:
            self._aste.setdefault(chiave, immobile.id)
        self._comuni[normalizza_comune(immobile.comune.valore)].add(immobile.id)

    def cerca(
        self, annuncio: AnnuncioGrezzo, immobili: dict[str, Immobile]
    ) -> tuple[str, Unione | None] | None:
        """``(id immobile, regola)``; la regola è ``None`` se l'inserzione è già nota."""
        if annuncio.id in self._inserzioni:
            return self._inserzioni[annuncio.id], None
        chiave = chiave_asta(annuncio)
        if chiave is not None and chiave in self._aste:
            return self._aste[chiave], Unione.ASTA
        candidati = []
        for id_imm in sorted(self._comuni.get(normalizza_comune(annuncio.comune.valore), ())):
            d = distanza(annuncio, immobili[id_imm])
            if d is not None:
                candidati.append((d, id_imm))
        if candidati:
            return min(candidati)[1], Unione.TOLLERANZE
        return None
