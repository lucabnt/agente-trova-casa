"""Lettura delle email da file .mbox o .eml."""

from __future__ import annotations

import email
import email.policy
import mailbox
from collections.abc import Iterator
from email.message import EmailMessage
from pathlib import Path


def _da_file_binario(f) -> EmailMessage:
    return email.message_from_binary_file(f, policy=email.policy.default)


def leggi_eml(percorso: Path) -> EmailMessage:
    with open(percorso, "rb") as f:
        return _da_file_binario(f)


def leggi_email(percorso: Path) -> Iterator[tuple[str, EmailMessage]]:
    """Restituisce coppie (riferimento, messaggio). Il riferimento è ``nome.eml`` o ``mbox#N``."""
    percorso = Path(percorso)
    if percorso.suffix.lower() == ".eml":
        yield percorso.name, leggi_eml(percorso)
        return
    box = mailbox.mbox(percorso, factory=_da_file_binario, create=False)
    try:
        for i, msg in enumerate(box):
            yield f"{percorso.name}#{i}", msg
    finally:
        box.close()
