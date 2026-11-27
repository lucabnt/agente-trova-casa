"""Normalizzatori comuni per i formati italiani degli annunci (doc 10 §10.6, punto 4).

Funzioni pure: ricevono un testo e restituiscono il valore normalizzato, oppure ``None`` se il testo
non contiene il dato. Non indovinano mai: un formato sconosciuto dà ``None``.
"""

from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from agente_casa.model import Piano

# --- testo ---------------------------------------------------------------------------------------

_INVISIBILI = dict.fromkeys(map(ord, "﻿​‌‍⁠\xad"), None)


_RE_MOJIBAKE = re.compile(r"[ÂÃâ][\x80-\xbf]")


def ripara_mojibake(testo: str) -> str:
    """Ripara il testo UTF-8 decodificato due volte (``75.000â\\x82¬`` → ``75.000€``).

    Succede in alcune email di Idealista del 2026. Se la riparazione non riesce, il testo resta
    com'è.
    """
    if not _RE_MOJIBAKE.search(testo):
        return testo
    try:
        return testo.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return testo


def pulisci_testo(testo: str | None) -> str:
    """Converte le entità HTML, toglie i caratteri invisibili (U+FEFF…) e comprime gli spazi."""
    if not testo:
        return ""
    t = ripara_mojibake(html.unescape(testo)).translate(_INVISIBILI)
    t = t.replace("\xa0", " ").replace(" ", " ")
    return re.sub(r"\s+", " ", t).strip()


# --- numeri --------------------------------------------------------------------------------------


def _numero_it(testo: str) -> Decimal | None:
    """Numero in formato italiano: punto per le migliaia, virgola per i decimali.

    Gestisce anche la virgola usata come separatore delle migliaia (``160,000``) quando è seguita
    da esattamente tre cifre e non c'è un punto.
    """
    t = testo.strip()
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", t):
        return Decimal(t.replace(",", ""))
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?", t):
        return Decimal(t.replace(".", "").replace(",", "."))
    return None


def _intero(valore: Decimal) -> int:
    return int(valore.quantize(Decimal(1), rounding=ROUND_HALF_UP))


# --- prezzo --------------------------------------------------------------------------------------

_NUM = r"\d[\d.,]*\d|\d"
_RE_EURO = re.compile(
    rf"(?P<da>\bda\s+)?(?:€\s*(?P<prima>{_NUM})|(?P<dopo>{_NUM})\s*€)", re.IGNORECASE
)
_RE_AL_MQ = re.compile(r"\s*(?:€\s*)?/\s*m", re.IGNORECASE)
_RE_VARIAZIONE = re.compile(r"(?:↓|↑|\()\s*(?P<segno>[-+]?)\s*(?P<num>\d+(?:[.,]\d+)?)\s*%")


@dataclass(frozen=True)
class Prezzo:
    valore: int
    da: bool = False
    """Il prezzo è preceduto da "Da": nelle email dei portali è il segnale di un'asta."""
    variazione_pct: float | None = None


def prezzo(testo: str | None) -> Prezzo | None:
    """Legge un prezzo in euro. Ignora i prezzi al m² (``1.551 €/m²``)."""
    t = pulisci_testo(testo)
    if not t:
        return None
    for m in _RE_EURO.finditer(t):
        if _RE_AL_MQ.match(t, m.end()):
            continue  # prezzo al m²
        numero = _numero_it(m.group("prima") or m.group("dopo"))
        if numero is None:
            continue
        return Prezzo(
            valore=_intero(numero), da=bool(m.group("da")), variazione_pct=variazione_pct(t)
        )
    return None


def variazione_pct(testo: str | None) -> float | None:
    """``↓13%`` → -13.0, ``(-13,2%)`` → -13.2, ``↓6.0%`` → -6.0, ``↑5%`` → 5.0."""
    t = pulisci_testo(testo)
    m = _RE_VARIAZIONE.search(t)
    if m is None:
        return None
    valore = float(m.group("num").replace(",", "."))
    giu = "↓" in m.group(0) or m.group("segno") == "-"
    return -valore if giu else valore


_RE_PREZZO_MQ = re.compile(rf"(?P<num>{_NUM})\s*€\s*/\s*m(?:²|q|2)", re.IGNORECASE)


def prezzo_mq(testo: str | None) -> int | None:
    """``1.551 €/m²`` → 1551."""
    m = _RE_PREZZO_MQ.search(pulisci_testo(testo))
    if m is None:
        return None
    numero = _numero_it(m.group("num"))
    return _intero(numero) if numero is not None else None


# --- superficie ----------------------------------------------------------------------------------

_RE_MQ = re.compile(
    r"(?<![€/\d.,])(?P<num>\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?)\s*(?:m²|m2|mq)(?!\w)", re.I
)


def superficie(testo: str | None) -> int | None:
    """``40 m²``, ``40 m&sup2;``, ``85 M²``, ``1.200 m²``, ``135,00 m²`` → m² interi."""
    t = pulisci_testo(testo)
    m = _RE_MQ.search(t)
    if m is None:
        return None
    numero = _numero_it(m.group("num"))
    return _intero(numero) if numero is not None else None


# --- locali, camere, bagni -----------------------------------------------------------------------

_RE_LOCALI = re.compile(
    r"(?<![\d.])(?P<num>\d+)(?P<piu>\+)?\s*(?:locali|locale|stanze|stanza|loc\.)", re.I
)
_RE_CAMERE = re.compile(r"(?<![\d.])(?P<num>\d+)(?P<piu>\+)?\s*(?:cam\.|camere|camera)", re.I)
_RE_BAGNI = re.compile(r"(?<![\d.])(?P<num>\d+)(?P<piu>\+)?\s*(?:bagni|bagno)\b", re.I)


def _conta(regex: re.Pattern[str], testo: str | None) -> int | None:
    m = regex.search(pulisci_testo(testo))
    return int(m.group("num")) if m else None


def locali(testo: str | None) -> int | None:
    """``1 locale``, ``3 locali``, ``5+ locali`` (→ 5), ``3 stanze``, ``8 loc.``."""
    return _conta(_RE_LOCALI, testo)


def camere(testo: str | None) -> int | None:
    """``2 cam.``, ``3 cam. da letto`` → camere (da letto), distinte dai locali."""
    return _conta(_RE_CAMERE, testo)


def bagni(testo: str | None) -> int | None:
    """``1 bagno``, ``2 bagni``, ``3+ bagni`` (→ 3)."""
    return _conta(_RE_BAGNI, testo)


TIPOLOGIE_LOCALI = {"monolocale": 1, "bilocale": 2, "trilocale": 3, "quadrilocale": 4}


def locali_da_tipologia(tipologia: str | None) -> int | None:
    """La tipologia nel titolo dice i locali: bilocale = 2, trilocale = 3…"""
    if not tipologia:
        return None
    return TIPOLOGIE_LOCALI.get(tipologia.strip().lower())


# --- piano ---------------------------------------------------------------------------------------

_RE_PIANO_NUM = re.compile(r"(?<!\d)(?P<num>\d{1,2})\s*[º°ª]?\s*piano\b", re.I)
_PIANI_SPECIALI = [
    (re.compile(r"\bpiano\s+terra\b|\bpianterreno\b", re.I), 0, "piano terra"),
    (re.compile(r"\bpiano\s+rialzato\b|\brialzato\b", re.I), 0, "piano rialzato"),
    (re.compile(r"\bseminterrato\b", re.I), -1, "seminterrato"),
    (re.compile(r"\b(?:piano\s+)?interrato\b", re.I), -1, "piano interrato"),
]


def piano(testo: str | None) -> Piano | None:
    """``1º piano`` → 1; terra e rialzato → 0; seminterrato e interrato → -1."""
    t = pulisci_testo(testo)
    for regex, numero, etichetta in _PIANI_SPECIALI:
        if regex.search(t):
            return Piano(numero=numero, etichetta=etichetta)
    m = _RE_PIANO_NUM.search(t)
    if m:
        n = int(m.group("num"))
        return Piano(numero=n, etichetta=f"{n}º piano")
    return None


def ascensore(testo: str | None) -> bool | None:
    t = pulisci_testo(testo).lower()
    if "senza ascensore" in t:
        return False
    if "con ascensore" in t:
        return True
    return None


def box(testo: str | None) -> bool | None:
    """``Box compreso`` → True; l'assenza della dicitura non dice nulla (None)."""
    return True if re.search(r"\bbox compreso\b", pulisci_testo(testo), re.I) else None


# --- foto ----------------------------------------------------------------------------------------

_RE_FOTO = re.compile(r"vedi\s+(?P<num>\d+)\s+foto(?P<visita>\s+e\s+visita\s+\w+)?", re.I)


def foto(testo: str | None) -> tuple[int, bool] | None:
    """``Vedi 28 foto`` → (28, False); ``Vedi 34 foto e visita 3D`` → (34, True)."""
    m = _RE_FOTO.search(pulisci_testo(testo))
    if m is None:
        return None
    return int(m.group("num")), bool(m.group("visita"))


# --- aste ----------------------------------------------------------------------------------------

PAROLE_ASTA = {
    "tribunale": re.compile(r"\btribunale\b", re.I),
    "rge": re.compile(r"\bR\.?\s?G\.?\s?E\.?(?=[\s.:n°º]*\d)", re.I),
    "pre-asta": re.compile(r"\bpre[\s-]?asta\b", re.I),
    "asta": re.compile(r"\baste?\s+(?:giudiziari[ae]|immobiliare|del\s+\d)|\ball'asta\b", re.I),
    "lotto": re.compile(r"\blotto\s+(?:n\.?\s*)?(?:\d+|unico)\b", re.I),
    "esecuzione immobiliare": re.compile(r"\besecuzion[ei]\s+immobiliar[ei]\b", re.I),
}


def segnali_asta_testo(testo: str | None) -> list[str]:
    """Parole della descrizione che indicano un'asta (D11)."""
    t = pulisci_testo(testo)
    return [f"parola:{nome}" for nome, regex in PAROLE_ASTA.items() if regex.search(t)]


_RE_DATA_ASTA = re.compile(
    r"\basta\s+(?:del|il)\s+(?P<g>\d{1,2})[/.-](?P<m>\d{1,2})[/.-](?P<a>\d{2,4})", re.I
)


def data_asta(testo: str | None) -> date | None:
    """``Asta del 12/03/2026`` → 2026-03-12."""
    m = _RE_DATA_ASTA.search(pulisci_testo(testo))
    if m is None:
        return None
    anno = int(m.group("a"))
    anno = anno + 2000 if anno < 100 else anno
    try:
        return date(anno, int(m.group("m")), int(m.group("g")))
    except ValueError:
        return None


_RE_PROCEDURA = re.compile(
    r"\bR\.?\s?G\.?\s?E\.?\s*(?:n\.?|nr\.?|n°|nº)?\s*(?P<num>\d{1,6})\s*/\s*(?P<anno>\d{2,4})", re.I
)


def procedura(testo: str | None) -> str | None:
    """``RGE 33/2026``, ``rge 601/2020-1``, ``R.G.E. n. 44/2025`` → ``RGE 33/2026``."""
    m = _RE_PROCEDURA.search(pulisci_testo(testo))
    if m is None:
        return None
    anno = int(m.group("anno"))
    anno = anno + 2000 if anno < 100 else anno
    return f"RGE {int(m.group('num'))}/{anno}"


_RE_TRIBUNALE = re.compile(r"\btribunale\s+(?:di\s+)?(?P<nome>[A-ZÀ-Ü][\wÀ-ü']+)", re.I)


def tribunale(testo: str | None) -> str | None:
    """``Tribunale di Valdora`` → ``Valdora``."""
    m = _RE_TRIBUNALE.search(pulisci_testo(testo))
    if m is None or m.group("nome").lower() in {"di", "del", "competente"}:
        return None
    return m.group("nome").capitalize()


_RE_LOTTO = re.compile(r"\blotto\s+(?:n\.?\s*)?(?P<lotto>\d+|unico)\b", re.I)


def lotto(testo: str | None) -> str | None:
    m = _RE_LOTTO.search(pulisci_testo(testo))
    return m.group("lotto").lower() if m else None


# --- chiavi --------------------------------------------------------------------------------------


def normalizza_titolo(titolo: str) -> str:
    t = pulisci_testo(titolo).lower()
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def chiave_provvisoria(titolo: str, mq: int | None) -> str:
    """Chiave per gli annunci senza ID nell'email: ``h-<hash(titolo normalizzato, m²)>``.

    Il prezzo è escluso apposta: un ribasso deve dare la stessa chiave (scelta B del piano).
    """
    base = f"{normalizza_titolo(titolo)}|{mq if mq is not None else ''}"
    return "h-" + hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]
