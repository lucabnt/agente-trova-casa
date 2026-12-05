"""Controllo dei dati personali nei file da committare (esempi di test, output)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from agente_casa.luoghi import Luoghi
from agente_casa.sanifica import (
    CRITERI_SEGNAPOSTO,
    EMAIL_SEGNAPOSTO,
    HOST_TRACCIAMENTO,
    MITTENTI_CONSENTITI,
    NOME_SEGNAPOSTO,
    PARAMETRI_CONSENTITI,
    RE_CRITERI,
    RE_SALUTO,
)

# File locale, non committato, con un dato personale per riga (nome, cognome, indirizzi…).
# Una riga ``luoghi: <percorso>`` aggiunge i luoghi reali del file di corrispondenze di
# ``sanifica --luoghi`` (tenuto fuori dal repository): nessun esempio deve contenerli.
FILE_DATI_PERSONALI = ".dati-personali.txt"
_RE_RIGA_LUOGHI = re.compile(r"^luoghi:\s*(?P<percorso>.+)$", re.I)

INTESTAZIONI_AMMESSE = {"from", "subject", "date", "mime-version", "content-type",
                        "content-transfer-encoding"}  # fmt: skip

_RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_RE_URL = re.compile(r"https?://[^\s\"'<>()]+", re.I)


def carica_dati_personali(radice: Path) -> list[str]:
    percorso = radice / FILE_DATI_PERSONALI
    if not percorso.exists():
        return []
    dati: list[str] = []
    for riga in percorso.read_text(encoding="utf-8").splitlines():
        riga = riga.strip()
        if not riga or riga.startswith("#"):
            continue
        if m := _RE_RIGA_LUOGHI.match(riga):
            file_luoghi = Path(m.group("percorso").strip().strip("\"'")).expanduser()
            dati.extend(Luoghi.carica(radice / file_luoghi).reali())
        else:
            dati.append(riga)
    return dati


def problemi(testo: str, dati_personali: Iterable[str] = ()) -> list[str]:
    """Elenco dei dati personali trovati nel testo (vuoto se è pulito)."""
    trovati: list[str] = []
    testo = testo.replace("\r\n", "\n")
    intestazioni = testo.partition("\n\n")[0]
    if re.match(r"^[\w-]+: ", intestazioni):
        for riga in intestazioni.splitlines():
            nome = riga.split(":", 1)[0].strip().lower()
            if riga[:1] not in " \t" and nome not in INTESTAZIONI_AMMESSE:
                trovati.append(f"intestazione non ammessa: {nome}")
    for indirizzo in _RE_EMAIL.findall(testo):
        if indirizzo.lower() not in MITTENTI_CONSENTITI | {EMAIL_SEGNAPOSTO}:
            trovati.append("indirizzo email")
    for m in RE_SALUTO.finditer(testo):
        if m.group("nome").strip() != NOME_SEGNAPOSTO:
            trovati.append("nome nel saluto")
    for m in RE_CRITERI.finditer(testo):
        if m.group("criteri") != CRITERI_SEGNAPOSTO:
            trovati.append("criteri della ricerca")
    for url in _RE_URL.findall(testo):
        parti = urlsplit(url.replace("&amp;", "&"))
        host = parti.netloc.lower()
        if host in HOST_TRACCIAMENTO and not parti.path.startswith("/redatto/"):
            trovati.append(f"link di tracciamento di {host}")
        consentiti = PARAMETRI_CONSENTITI.get(host, set())
        for chiave, valore in parse_qsl(parti.query, keep_blank_values=True):
            if chiave not in consentiti:
                trovati.append(f"parametro {chiave} in un URL di {host}")
            elif "|" in valore or re.search(r"[0-9a-f]{24,}", valore, re.I):
                trovati.append(f"codice nel parametro {chiave} di un URL di {host}")
    if re.search(r"recipient|notification_id|token=|savedSearchAlertId", testo, re.I):
        trovati.append(
            "identificativo personale (recipient / notification_id / token / savedSearchAlertId)"
        )
    for dato in dati_personali:
        if re.search(rf"(?<!\w){re.escape(dato)}(?!\w)", testo, re.I):
            trovati.append("dato personale dal file locale")
    return sorted(set(trovati))
