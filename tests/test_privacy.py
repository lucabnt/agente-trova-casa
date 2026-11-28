"""Nessun esempio di test e nessun file del modello dei dati contiene dati personali (D4, D12).

Oltre agli schemi generici, il test cerca i dati elencati nel file locale `.dati-personali.txt`
(non committato), se esiste.
"""

from pathlib import Path

import pytest

from agente_casa.privacy import carica_dati_personali, problemi

RADICE = Path(__file__).parent.parent
FIXTURES = RADICE / "tests" / "fixtures"
MODELLO = RADICE / "src" / "agente_casa" / "modello"
FILE = sorted(p for c in (FIXTURES, MODELLO) if c.exists() for p in c.rglob("*") if p.is_file())
DATI = carica_dati_personali(RADICE)


@pytest.mark.parametrize("percorso", FILE, ids=lambda p: str(p.relative_to(RADICE)))
def test_esempio_senza_dati_personali(percorso):
    testo = percorso.read_text(encoding="utf-8")
    assert problemi(testo, DATI) == []
