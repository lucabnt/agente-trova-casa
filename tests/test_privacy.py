"""Nessun file sotto tests/fixtures/ deve contenere dati personali (doc 09, D4).

Oltre agli schemi generici, il test cerca i dati elencati nel file locale `.dati-personali.txt`
(non committato), se esiste.
"""

from pathlib import Path

import pytest

from agente_casa.privacy import carica_dati_personali, problemi

RADICE = Path(__file__).parent.parent
FIXTURES = RADICE / "tests" / "fixtures"
FILE = sorted(p for p in FIXTURES.rglob("*") if p.is_file()) if FIXTURES.exists() else []
DATI = carica_dati_personali(RADICE)


@pytest.mark.parametrize("percorso", FILE, ids=lambda p: str(p.relative_to(FIXTURES)))
def test_esempio_senza_dati_personali(percorso):
    testo = percorso.read_text(encoding="utf-8")
    assert problemi(testo, DATI) == []
