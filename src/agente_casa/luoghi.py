"""Luoghi di fantasia negli esempi: ``agente-casa sanifica --luoghi <file>``.

Il sanificatore toglie nome, email, token e link personali, ma non la zona: comuni, vie, agenzie,
ID degli annunci e descrizioni dicono dove cerca casa l'utente. Con un file di corrispondenze,
tenuto fuori dal repository, questo modulo li sostituisce in modo coerente:

- ogni testo reale elencato (comune, frazione, via, agenzia, tribunale, sigla della provincia…)
  diventa quello di fantasia, a parole intere, conservando MAIUSCOLE e minuscole; vale anche per
  la forma negli URL (``Agenzia Vera Srl`` → ``agenzia-vera-srl`` nel percorso del logo);
- i numeri lunghi (6 cifre o più) nei percorsi degli URL dei portali, cioè gli ID degli annunci
  (Idealista, Casa.it, Wikicasa) e delle foto, diventano numeri di fantasia della stessa
  lunghezza, uguali in tutte le email del lotto, e lo stesso numero cambia anche nel testo;
- le descrizioni degli annunci (le scrive l'agenzia e spesso citano luoghi) diventano un testo
  di esempio, che conserva solo le parole dell'asta (tribunale, procedura, lotto, data) perché i
  parser le leggono; il numero della procedura diventa di fantasia.

Gli expected si rigenerano dagli esempi nuovi: gli ID provvisori ``h-<hash>`` di Immobiliare.it
si ricalcolano dal titolo di fantasia.

Formato del file (YAML)::

    chiave: una frase qualsiasi        # facoltativa: rende stabili gli ID di fantasia
    luoghi:
      Comune Vero: Arlo
      Via Vera: Via Giovanni Nava
      Agenzia Vera Srl: Agenzia Alfa Srl
      "(XX)": "(VD)"
"""

from __future__ import annotations

import hashlib
import hmac
import html as html_mod
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from html.entities import codepoint2name
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from agente_casa import normalizza as n

DESCRIZIONE_SEGNAPOSTO = "Descrizione di esempio dell'annuncio."

# Host dei portali (e delle loro immagini) in cui i numeri del percorso sono ID di annunci o foto.
HOST_PORTALI = (
    "idealista.it",
    "casa.it",
    "wikicasa.it",
    "immobiliare.it",
    "im-cdn.it",
    "wk-cdn.it",
)

_RE_URL = re.compile(r"https?://[^\s\"'<>()]+", re.IGNORECASE)
_RE_NUMERO = re.compile(r"(?<!\d)\d{6,}(?!\d)")
_RE_NODO_TESTO = re.compile(r">(?P<testo>[^<>]+)<")
_APOSTROFI = "'’"

# Frasi dell'asta che i parser leggono nella descrizione (D11): restano nel testo di esempio.
_FRASI_ASTA = [
    re.compile(r"\btribunale\s+(?:di\s+)?[A-ZÀ-Ü][\wÀ-ü']+", re.I),
    # la procedura, anche nella forma "RGE: 11/2025" che vale solo come segnale
    re.compile(r"\bR\.?\s?G\.?\s?E\.?[\s.:nr°º]*(?P<num>\d{1,6})(?:\s*/\s*\d{2,4})?", re.I),
    re.compile(r"\blotto\s+(?:n\.?\s*)?(?:\d+|unico)\b", re.I),
    re.compile(r"\basta\s+(?:del|il)\s+\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}", re.I),
    *n.PAROLE_ASTA.values(),
]


class ErroreLuoghi(ValueError):
    pass


def slug(testo: str) -> str:
    """``Città Alta`` → ``citta-alta``: la forma dei nomi negli URL."""
    t = unicodedata.normalize("NFKD", testo)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def _carattere(c: str) -> str:
    """Un carattere com'è o come entità HTML (``à``, ``&agrave;``, ``&#224;``)."""
    if c in _APOSTROFI:
        varianti = {"'", "’", "&#39;", "&#x27;", "&apos;", "&rsquo;", "&#8217;"}
    else:
        varianti = {c, html_mod.escape(c), f"&#{ord(c)};", f"&#x{ord(c):x};"}
        if ord(c) in codepoint2name:
            varianti.add(f"&{codepoint2name[ord(c)]};")
    return "(?:" + "|".join(re.escape(v) for v in sorted(varianti, key=len, reverse=True)) + ")"


def _modello(testo: str) -> str:
    """Regex del testo nell'HTML: spazi qualsiasi (anche a capo o ``&nbsp;``) ed entità."""
    pezzi = []
    for parte in re.split(r"(\s+)", testo.strip()):
        if not parte:
            continue
        if parte.isspace():
            pezzi.append(r"(?:\s|&nbsp;|&#160;)+")
        else:
            pezzi.extend(_carattere(c) for c in parte)
    return "".join(pezzi)


def _con_maiuscole(trovato: str, nuovo: str) -> str:
    t = html_mod.unescape(trovato)
    if t.isupper():
        return nuovo.upper()
    if t.islower():
        return nuovo.lower()
    return nuovo


@dataclass
class Luoghi:
    """Corrispondenze tra testi reali e di fantasia, condivise da un lotto di email."""

    sostituzioni: dict[str, str]
    chiave: bytes
    descrizione: str = DESCRIZIONE_SEGNAPOSTO
    numeri: dict[str, str] = field(default_factory=dict)
    avvisi: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        tutte = {k.strip(): v.strip() for k, v in self.sostituzioni.items() if k and k.strip()}
        for reale, finto in list(tutte.items()):
            s_reale, s_finto = slug(reale), slug(finto)
            if s_reale and s_reale != reale.lower() and s_reale not in {k.lower() for k in tutte}:
                tutte[s_reale] = s_finto
        self._forme = sorted(tutte.items(), key=lambda kv: len(kv[0]), reverse=True)
        self._mappa = {" ".join(k.split()).lower().replace("’", "'"): v for k, v in self._forme}
        if self._forme:
            alternative = "|".join(f"(?:{_modello(k)})" for k, _ in self._forme)
            self._regex: re.Pattern[str] | None = re.compile(
                rf"(?<!\w)(?:{alternative})(?!\w)", re.I
            )
        else:
            self._regex = None

    @classmethod
    def carica(cls, percorso: Path) -> Luoghi:
        try:
            dati = yaml.safe_load(percorso.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as e:
            raise ErroreLuoghi(f"{percorso}: {e}") from e
        luoghi = dati.get("luoghi") if isinstance(dati, dict) else None
        if not isinstance(luoghi, dict) or not luoghi:
            raise ErroreLuoghi(f"{percorso}: manca l'elenco `luoghi` (testo reale: di fantasia)")
        sostituzioni = {str(k): str(v) for k, v in luoghi.items() if v is not None}
        chiave = dati.get("chiave")
        if chiave is None:  # i testi reali non sono pubblici: bastano come chiave
            chiave = "\n".join(sorted(sostituzioni))
        return cls(sostituzioni, str(chiave).encode("utf-8"))

    def reali(self) -> list[str]:
        """I testi reali, anche nella forma degli URL: non devono restare negli esempi."""
        return [k for k, _ in self._forme]

    def numero(self, reale: str) -> str:
        """Numero di fantasia stabile, della stessa lunghezza, mai uguale a quello reale."""
        if reale not in self.numeri:
            cifre = len(reale)
            impronta = int(hmac.new(self.chiave, reale.encode(), hashlib.sha256).hexdigest(), 16)
            base, ampiezza = 10 ** (cifre - 1), 9 * 10 ** (cifre - 1)
            finto = str(base + impronta % ampiezza)
            if finto == reale:
                finto = str(base + (impronta + 1) % ampiezza)
            self.numeri[reale] = finto
        return self.numeri[reale]

    def testo(self, testo: str) -> str:
        """Sostituisce i testi reali (oggetto dell'email, HTML)."""
        if self._regex is None:
            return testo

        def nuovo(m: re.Match[str]) -> str:
            chiave = " ".join(html_mod.unescape(m.group(0)).split()).lower()
            chiave = chiave.replace("’", "'")
            finto = self._mappa.get(chiave)
            if finto is None:  # varianti con apostrofi diversi
                finto = next(
                    v for k, v in self._forme if re.fullmatch(_modello(k), m.group(0), re.I)
                )
            return _con_maiuscole(m.group(0), finto)

        return self._regex.sub(nuovo, testo)

    def _url(self, m: re.Match[str]) -> str:
        url = m.group(0)
        host = urlsplit(html_mod.unescape(url)).netloc.lower()
        if not (host in HOST_PORTALI or host.endswith(tuple(f".{h}" for h in HOST_PORTALI))):
            return url
        inizio = url.find("/", url.find("://") + 3)
        if inizio < 0:
            return url
        fine = len(url)
        for separatore in ("?", "#"):
            if (i := url.find(separatore, inizio)) >= 0:
                fine = min(fine, i)
        percorso = _RE_NUMERO.sub(lambda x: self.numero(x.group(0)), url[inizio:fine])
        return url[:inizio] + percorso + url[fine:]

    def _descrizione(self, originale: str) -> str:
        frasi: list[str] = []
        for regex in _FRASI_ASTA:
            for m in regex.finditer(originale):
                frase = m.group(0)
                if "num" in regex.groupindex:  # numero della procedura
                    a, b = m.span("num")
                    s = m.start()
                    frase = frase[: a - s] + self.numero(m.group("num")) + frase[b - s :]
                if not any(frase.lower() in f.lower() for f in frasi):
                    frasi.append(frase)
        testo = " ".join([self.descrizione, *(f"{f}." for f in frasi)])
        if originale.rstrip().endswith(("...", "…")):
            testo += " ..."
        return testo

    def html(self, html: str, descrizioni: Iterable[str] = ()) -> str:
        """Descrizioni, ID e testi reali di un'email già ripulita dal sanificatore."""
        descrizioni = {n.pulisci_testo(d) for d in descrizioni if d and len(d.strip()) >= 30}
        trovate: set[str] = set()

        def nodo(m: re.Match[str]) -> str:
            t = n.pulisci_testo(m.group("testo"))
            for d in descrizioni:
                if d in t:
                    trovate.add(d)
                    return ">" + html_mod.escape(self._descrizione(t), quote=False) + "<"
            return m.group(0)

        html = _RE_NODO_TESTO.sub(nodo, html)
        for d in sorted(descrizioni - trovate):
            self.avvisi.append(
                f"descrizione non trovata nell'HTML, da sostituire a mano: {d[:40]}…"
            )
        html = _RE_URL.sub(self._url, html)
        for reale in sorted(self.numeri, key=len, reverse=True):
            if len(reale) < 6:  # numeri delle procedure: già cambiati nelle descrizioni
                continue
            html = re.sub(rf"(?<!\d){reale}(?!\d)", self.numeri[reale], html)
        return self.testo(html)
