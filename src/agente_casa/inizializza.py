"""Preparazione della tua copia privata del repository (D12).

Il repository pubblico contiene solo gli esempi (``config/*.example.yaml``). ``inizializza`` crea
accanto a ciascuno il file vero (``config/criteri.yaml``…), che poi modifichi e committi nella tua
copia privata. Non sovrascrive mai un file esistente: rilanciarlo aggiunge solo quello che manca.

``decisioni.yaml`` non lo crea: è tuo e il codice non lo tocca mai (lo crei tu, o l'agente quando
glielo chiedi, partendo da ``decisioni.example.yaml``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

SUFFISSO_ESEMPIO = ".example.yaml"


@dataclass
class Esito:
    creati: list[str] = field(default_factory=list)
    esistenti: list[str] = field(default_factory=list)


def esempi(cartella: Path) -> list[Path]:
    return sorted((cartella / "config").glob(f"*{SUFFISSO_ESEMPIO}"))


def destinazione(esempio: Path) -> Path:
    return esempio.with_name(esempio.name.removesuffix(SUFFISSO_ESEMPIO) + ".yaml")


def inizializza(cartella: Path) -> Esito:
    trovati = esempi(cartella)
    if not trovati:
        raise FileNotFoundError(f"nessun config/*{SUFFISSO_ESEMPIO} in {cartella}")
    esito = Esito()
    for esempio in trovati:
        vero = destinazione(esempio)
        relativo = vero.relative_to(cartella).as_posix()
        if vero.exists():
            esito.esistenti.append(relativo)
            continue
        vero.write_bytes(esempio.read_bytes())
        esito.creati.append(relativo)
    return esito
