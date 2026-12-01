"""Link di tracciamento delle email, solo per i pulsanti Telegram (D14). Facoltativo.

Le email di Immobiliare.it hanno solo un link personale, che non deve finire in ``data/``. Con
``notifiche.link_email: true`` in ``criteri.yaml``, ``consolida`` lo mette in un file temporaneo
fuori da ogni repository, ``notifica`` lo usa per il pulsante e ``sync.yml`` elimina il file.
Il link non si apre mai da qui: lo apre solo l'utente dal suo telefono.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from email.message import Message
from pathlib import Path

from agente_casa.parsers import PARSER, elabora
from agente_casa.parsers.base import ErroreParser


def attivo(config: Path) -> bool:
    """Vero solo con ``notifiche.link_email: true``; criteri assenti o non validi: spento."""
    from agente_casa.criteri import ErroreCriteri, carica

    criteri = config / "criteri.yaml"
    if not criteri.exists():
        return False
    try:
        return (carica(criteri)[0].notifiche or {}).get("link_email") is True
    except ErroreCriteri:
        return False


def percorso_ammesso(file: Path, dati: Path) -> bool:
    """Il file non può stare nella cartella dei dati né dentro un repository git."""
    cartelle = file.resolve().parents
    return dati.resolve() not in cartelle and not any((c / ".git").exists() for c in cartelle)


def raccogli(messaggi: Iterable[Message]) -> dict[str, str]:
    """ID dell'annuncio → link dell'email; vince l'ultima email nell'ordine ricevuto."""
    link: dict[str, str] = {}
    for msg in messaggi:
        esito = elabora(msg)
        trova = getattr(PARSER.get(esito.portale), "link_email", None)
        if trova is None or esito.errore or not esito.annunci:
            continue
        try:
            link.update(trova(msg, esito.tipo))
        except ErroreParser:
            continue
    return link


def scrivi(file: Path, link: dict[str, str]) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(link), encoding="utf-8", newline="\n")


def leggi(file: Path) -> dict[str, str]:
    """Vuoto se il file manca o è rovinato: il pulsante è un di più, non blocca le notifiche."""
    try:
        dati = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dati if isinstance(dati, dict) else {}
