"""Creazione del repository dei dati a partire dal modello (D12).

Il modello è in ``agente_casa/modello/`` e viaggia con il pacchetto. ``inizializza`` lo copia in
una cartella e scrive ``agente-casa.txt`` con il riferimento al motore che ``sync.yml`` installa.
Non sovrascrive mai un file esistente: rilanciarlo aggiunge solo quello che manca.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path

from agente_casa import __version__

FILE_MOTORE = "agente-casa.txt"
_IGNORATI = {"__pycache__"}
_RE_CODICE = re.compile(r"^https://[\w.-]+/[\w.-]+/[\w.-]+?(\.git)?/?$")
_RE_VERSIONE = re.compile(r"^[\w.-]+$")


class ErroreModello(ValueError):
    pass


@dataclass
class Esito:
    creati: list[str] = field(default_factory=list)
    esistenti: list[str] = field(default_factory=list)


def modello() -> Traversable:
    return files("agente_casa") / "modello"


def file_del_modello() -> dict[str, bytes]:
    """Percorso relativo (con ``/``) → contenuto, in ordine."""
    trovati: dict[str, bytes] = {}

    def visita(nodo: Traversable, prefisso: str) -> None:
        for figlio in sorted(nodo.iterdir(), key=lambda f: f.name):
            if figlio.name in _IGNORATI:
                continue
            percorso = f"{prefisso}{figlio.name}"
            if figlio.is_dir():
                visita(figlio, percorso + "/")
            else:
                trovati[percorso] = figlio.read_bytes()

    visita(modello(), "")
    return trovati


def riferimento_motore(codice: str, versione: str) -> str:
    """``git+<url>@<versione>``, la forma che ``sync.yml`` passa a ``uvx --from``."""
    codice = codice.strip().removesuffix("/")
    if not _RE_CODICE.match(codice):
        raise ErroreModello(
            f"indirizzo del codice non valido: {codice!r} (atteso https://github.com/<utente>/<repo>)"
        )
    if not _RE_VERSIONE.match(versione):
        raise ErroreModello(f"versione non valida: {versione!r} (per esempio v{__version__})")
    return f"git+{codice}@{versione}"


def inizializza(cartella: Path, codice: str, versione: str | None = None) -> Esito:
    contenuti = file_del_modello()
    contenuti[FILE_MOTORE] = (
        riferimento_motore(codice, versione or f"v{__version__}") + "\n"
    ).encode()
    esito = Esito()
    for relativo, dati in sorted(contenuti.items()):
        destinazione = cartella / relativo
        if destinazione.exists():
            esito.esistenti.append(relativo)
            continue
        destinazione.parent.mkdir(parents=True, exist_ok=True)
        destinazione.write_bytes(dati)
        esito.creati.append(relativo)
    return esito
