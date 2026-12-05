"""Nessun esempio di test e nessun file pubblico per l'agente contiene dati personali (D4, D12).

Oltre agli schemi generici, il test cerca i dati elencati nel file locale `.dati-personali.txt`
(non committato), se esiste: nome, cognome e, con una riga `luoghi: <percorso>`, i luoghi
reali del file di corrispondenze di `sanifica --luoghi`.
"""

from pathlib import Path

import pytest

from agente_casa.privacy import carica_dati_personali, problemi

RADICE = Path(__file__).parent.parent
FIXTURES = RADICE / "tests" / "fixtures"
# Esempi di test e file pubblici pensati per l'agente: nessuno deve contenere dati veri.
PUBBLICI = [
    *(p for p in FIXTURES.rglob("*") if p.is_file()),
    *(RADICE / "routine").glob("*.md"),
    *(RADICE / "config").glob("*.example.yaml"),
    RADICE / "AGENTS.md",
    RADICE / "decisioni.example.yaml",
]
FILE = sorted(p for p in PUBBLICI if p.exists())
DATI = carica_dati_personali(RADICE)


@pytest.mark.parametrize("percorso", FILE, ids=lambda p: str(p.relative_to(RADICE)))
def test_esempio_senza_dati_personali(percorso):
    testo = percorso.read_text(encoding="utf-8")
    assert problemi(testo, DATI) == []


ESEMPI_EML = sorted(FIXTURES.rglob("*.eml")) if FIXTURES.exists() else []


@pytest.mark.parametrize("percorso", ESEMPI_EML, ids=lambda p: str(p.relative_to(FIXTURES)))
def test_nomi_delle_ricerche_sono_segnaposto(percorso):
    """I nomi delle ricerche salvate dicono zona e budget: negli esempi solo "Ricerca A", "B"…"""
    import email
    import email.policy

    from agente_casa.parsers import elabora
    from agente_casa.sanifica import RE_RICERCA_SEGNAPOSTO

    msg = email.message_from_bytes(percorso.read_bytes(), policy=email.policy.default)
    esito = elabora(msg, percorso.name)
    nomi = {a.ricerca for a in esito.annunci if a.ricerca}
    if esito.tipo and esito.tipo.ricerca:
        nomi.add(esito.tipo.ricerca)
    assert all(RE_RICERCA_SEGNAPOSTO.match(n) for n in nomi), sorted(nomi)
