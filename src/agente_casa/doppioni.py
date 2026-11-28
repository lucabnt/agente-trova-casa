"""Riconoscimento dello stesso immobile tra inserzioni diverse (RF-07, doc 06, D11, doc 10 §10.5).

Regole, in quest'ordine:
1. stesso ID di inserzione;
2. aste con tribunale, procedura e lotto uguali;
3. prezzo d'asta (D18): almeno uno dei due è un'asta, stesso comune, indirizzo presente su
   entrambi e compatibile, prezzo uguale entro lo 0,02% e non tondo (non multiplo di 1.000 €).
   La base d'asta è un numero preciso (77.250, 81.928,12) che le agenzie copiano uguale, mentre
   m², locali, piano e tipologia cambiano da un'agenzia all'altra: per questo qui non contano, né
   conta il portale. Così si uniscono le ripubblicazioni della stessa asta e gli annunci di
   un'asta pubblicati come vendita normale, senza "all'asta" né "Da";
4. tolleranze: stesso comune e categoria, m² ±3, prezzo ±3%; piano e indirizzo, se presenti su
   entrambi, devono essere compatibili. Sullo stesso portale si unisce solo se le due agenzie
   sono note e diverse: due annunci della stessa agenzia sono di solito unità diverse.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict

from agente_casa import normalizza as n
from agente_casa.model import AnnuncioGrezzo, Categoria, DatiImmobile, Immobile, Unione

TOLLERANZA_MQ = 3
TOLLERANZA_PREZZO = 0.03
TOLLERANZA_PREZZO_ASTA = 0.0002

_RE_SNC = re.compile(r"\bs\.?\s*n\.?\s*c\.?(?=\s|$)|\bsenza\s+numero\b|\bcivico\b|\bn\.(?=\s*\d)")
_RE_INIZIALE = re.compile(r"\b[a-z]\.")
_RE_ROMANO = re.compile(r"^x{0,3}(ix|iv|v?i{0,3})$")
_ODONIMI = frozenset(
    {
        "via",
        "viale",
        "piazza",
        "piazzale",
        "largo",
        "vicolo",
        "corso",
        "strada",
        "localita",
        "loc",
        "contrada",
        "frazione",
        "fraz",
        "borgo",
    }
)
# Abbreviazioni frequenti negli indirizzi italiani, scritte senza punti: ``p.za`` → ``pza``.
_ABBREVIAZIONI = {
    "vle": "viale",
    "pza": "piazza",
    "pzza": "piazza",
    "ple": "piazzale",
    "pzle": "piazzale",
    "lgo": "largo",
    "vlo": "vicolo",
    "vco": "vicolo",
    "cso": "corso",
    "str": "strada",
    "loc": "localita",
    "fraz": "frazione",
    "bgo": "borgo",
    "cda": "contrada",
    "mons": "monsignore",
    "card": "cardinale",
    "dott": "dottor",
    "prof": "professor",
    "avv": "avvocato",
    "ing": "ingegner",
    "cav": "cavaliere",
    "gen": "generale",
    "ten": "tenente",
    "sen": "senatore",
    "on": "onorevole",
    "flli": "fratelli",
    "sta": "santa",
    "sto": "santo",
}
# Parole italiane o sigle che diventano abbreviazioni solo se scritte con il punto.
_SOLO_COL_PUNTO = frozenset({"str", "gen", "ten", "sen", "on", "sta", "sto"})
_RE_PAROLA = re.compile(r"\b[a-z]+(?:\.[a-z]+)*\.?")


def _espandi(m: re.Match[str]) -> str:
    parola = m.group()
    chiave = parola.replace(".", "")
    if chiave not in _ABBREVIAZIONI or (chiave in _SOLO_COL_PUNTO and "." not in parola):
        return parola
    return _ABBREVIAZIONI[chiave] + " "


def _romano(parola: str) -> str:
    """``xxv`` → ``25``; le parole che non sono numeri romani restano come sono."""
    if not parola or not _RE_ROMANO.match(parola):
        return parola
    valori = {"i": 1, "v": 5, "x": 10}
    totale = 0
    for i, c in enumerate(parola):
        v = valori[c]
        totale += -v if i + 1 < len(parola) and valori[parola[i + 1]] > v else v
    return str(totale)


def _senza_accenti(testo: str) -> str:
    scomposto = unicodedata.normalize("NFKD", testo)
    return "".join(c for c in scomposto if not unicodedata.combining(c))


def normalizza_comune(testo: str | None) -> str | None:
    t = _senza_accenti(n.pulisci_testo(testo).lower())
    return re.sub(r"[^\w]+", " ", t).strip() or None


def normalizza_indirizzo(testo: str | None) -> str | None:
    """Forma confrontabile di un indirizzo (doc 10 §10.5).

    Minuscole e senza accenti; abbreviazioni sciolte (``P.za``, ``Mons.``, ``F.lli``); numeri
    romani in arabi; tolti punteggiatura, "snc", iniziali puntate (``G. Marconi``), tipo di strada
    (via, piazza, largo…) e CAP.
    """
    t = _senza_accenti(n.pulisci_testo(testo).lower())
    t = _RE_PAROLA.sub(_espandi, t)
    t = _RE_INIZIALE.sub(" ", _RE_SNC.sub(" ", t))
    parole = [_romano(p) for p in re.sub(r"[^\w]+", " ", t).split()]
    parole = [
        p
        for p in parole
        if p not in _ODONIMI
        and not (p.isdigit() and len(p) == 5)
        and not (len(p) == 1 and p.isalpha())
    ]
    return " ".join(parole) or None


def indirizzi_compatibili(a: str | None, b: str | None) -> bool:
    """Compatibili se uno manca, o se parole e numeri dell'uno sono contenuti nell'altro.

    ``via Roma`` e ``via Roma 10`` sono compatibili; ``via Roma 10`` e ``via Roma 12`` no;
    ``via Pascoli Giovanni 2`` e ``via Giovanni Pascoli 2`` sì.
    """
    pa, pb = (normalizza_indirizzo(a) or "").split(), (normalizza_indirizzo(b) or "").split()
    if not pa or not pb:
        return True

    def contenuti(x: set[str], y: set[str]) -> bool:
        return x <= y or y <= x

    parole_a = {p for p in pa if not p.isdigit()}
    parole_b = {p for p in pb if not p.isdigit()}
    numeri_a = {p for p in pa if p.isdigit()}
    numeri_b = {p for p in pb if p.isdigit()}
    return contenuti(parole_a, parole_b) and contenuti(numeri_a, numeri_b)


def chiave_asta(dati: DatiImmobile) -> tuple[str, str, str] | None:
    if dati.asta is None:
        return None
    valori = (dati.asta.tribunale.valore, dati.asta.procedura.valore, dati.asta.lotto.valore)
    if any(v is None for v in valori):
        return None
    return tuple(str(v).strip().lower() for v in valori)  # type: ignore[return-value]


def _agenzia(testo: str | None) -> str | None:
    return n.pulisci_testo(testo).lower() or None


def _prezzi(immobile: Immobile) -> set[int]:
    return {i.prezzo for i in immobile.inserzioni if i.prezzo} | (
        {immobile.prezzo.valore} if immobile.prezzo.valore else set()
    )


def distanza_asta(annuncio: AnnuncioGrezzo, immobile: Immobile) -> float | None:
    """Scarto di prezzo secondo la regola del prezzo d'asta (3), ``None`` se non si applica."""
    if Categoria.ASTA not in (annuncio.categoria, immobile.categoria):
        return None
    comune = normalizza_comune(annuncio.comune.valore)
    if comune is None or comune != normalizza_comune(immobile.comune.valore):
        return None
    ind_a, ind_i = annuncio.indirizzo.valore, immobile.indirizzo.valore
    if not normalizza_indirizzo(ind_a) or not normalizza_indirizzo(ind_i):
        return None
    if not indirizzi_compatibili(ind_a, ind_i):
        return None
    prezzo = annuncio.prezzo.valore
    if not prezzo or prezzo % 1000 == 0:
        return None
    scarti = [abs(prezzo - p) / max(prezzo, p) for p in _prezzi(immobile)]
    if not scarti or min(scarti) > TOLLERANZA_PREZZO_ASTA:
        return None
    return min(scarti)


def distanza(annuncio: AnnuncioGrezzo, immobile: Immobile) -> float | None:
    """Distanza secondo le tolleranze (regola 4), ``None`` se non sono lo stesso immobile."""
    if annuncio.categoria != immobile.categoria:
        return None
    comune = normalizza_comune(annuncio.comune.valore)
    if comune is None or comune != normalizza_comune(immobile.comune.valore):
        return None
    mq_a, mq_i = annuncio.mq.valore, immobile.mq.valore
    if mq_a is None or mq_i is None or abs(mq_a - mq_i) > TOLLERANZA_MQ:
        return None

    prezzi_a = {p for p in (annuncio.prezzo.valore, annuncio.prezzo_precedente.valore) if p}
    scarti = [abs(a - b) / max(a, b) for a in prezzi_a for b in _prezzi(immobile)]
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
        stesso_comune = sorted(self._comuni.get(normalizza_comune(annuncio.comune.valore), ()))
        for regola, misura in (
            (Unione.PREZZO_ASTA, distanza_asta),
            (Unione.TOLLERANZE, distanza),
        ):
            candidati = []
            for id_imm in stesso_comune:
                d = misura(annuncio, immobili[id_imm])
                if d is not None:
                    candidati.append((d, id_imm))
            if candidati:
                return min(candidati)[1], regola
        return None
