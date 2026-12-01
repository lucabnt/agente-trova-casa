"""Funzioni comuni ai parser: costruzione dei campi e riconoscimento della tipologia."""

from __future__ import annotations

import re

from agente_casa import normalizza as n
from agente_casa.model import Campo, Categoria, DatiAsta, DatiImmobile, Provenienza, Stato

# Tipologie viste nei titoli dei portali (doc 10), dalla più lunga alla più corta.
TIPOLOGIE = sorted(
    [
        "appartamento su due piani",
        "appartamento",
        "attico - mansarda",
        "attico/mansarda",
        "attico",
        "mansarda",
        "monolocale",
        "bilocale",
        "trilocale",
        "quadrilocale",
        "villetta bifamiliare",
        "villetta a schiera",
        "villa bifamiliare",
        "villa a schiera",
        "villa unifamiliare",
        "villa",
        "casa o villa",
        "casa indipendente",
        "casa colonica",
        "casa di paese",
        "casa rurale",
        "casa semindipendente",
        "casa",
        "casale/cascina",
        "rustico - casale",
        "rustico/casale",
        "rustico",
        "casale",
        "cascina",
        "proprietà rustica",
        "terratetto unifamiliare",
        "terratetto plurifamiliare",
        "terratetto",
        "palazzo - stabile",
        "palazzo",
        "loft",
        "open space",
        "baita",
        "chalet",
    ],
    key=len,
    reverse=True,
)


def tipologia_e_resto(testo: str) -> tuple[str | None, str]:
    """Separa la tipologia iniziale dal resto.

    ``Bilocale via Roma 10`` → ``("bilocale", "via Roma 10")``.
    """
    t = n.pulisci_testo(testo)
    basso = t.lower()
    for tip in TIPOLOGIE:
        if basso.startswith(tip) and (len(t) == len(tip) or not t[len(tip)].isalnum()):
            return tip, t[len(tip) :].strip()
    return None, t


def da_email[T](valore: T | None, grezzo: str | None = None) -> Campo[T]:
    """Campo letto dall'email; se il valore manca resta ``da_verificare``."""
    if valore is None:
        return Campo()
    return Campo(
        valore=valore,
        provenienza=Provenienza.EMAIL,
        stato=Stato.OK,
        grezzo=n.pulisci_testo(grezzo) if grezzo is not None else None,
    )


def completa_asta(dati: DatiImmobile, segnali: list[str], testo_descrizione: str | None) -> None:
    """Imposta categoria e dati d'asta (D11) a partire dai segnali raccolti dal parser."""
    segnali.extend(s for s in n.segnali_asta_testo(testo_descrizione) if s not in segnali)
    if not segnali:
        return
    dati.categoria = Categoria.ASTA
    asta = DatiAsta()
    if "prezzo_da" in segnali and dati.prezzo.valore is not None:
        asta.prezzo_base = dati.prezzo.model_copy()
    if testo_descrizione:
        asta.data_asta = da_email(n.data_asta(testo_descrizione), _estratto(testo_descrizione))
        asta.procedura = da_email(n.procedura(testo_descrizione), _estratto(testo_descrizione))
        asta.tribunale = da_email(n.tribunale(testo_descrizione), _estratto(testo_descrizione))
        asta.lotto = da_email(n.lotto(testo_descrizione), _estratto(testo_descrizione))
    dati.asta = asta


def _estratto(testo: str) -> str:
    return re.sub(r"\s+", " ", testo).strip()[:120]
