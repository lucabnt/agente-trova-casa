"""Nessun esempio di test e nessun file pubblico per l'agente contiene dati personali (D4, D12).

Oltre agli schemi generici, il test cerca i dati elencati nel file locale `.dati-personali.txt`
(non committato), se esiste.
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
