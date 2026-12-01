"""Test "golden": ogni esempio tests/fixtures/<portale>/*.eml ha il suo *.expected.json (D7).

Per generare o aggiornare gli expected: `uv run pytest tests/test_golden.py --aggiorna-golden`,
poi rivedere il diff prima del commit: gli expected sono il riferimento.
"""

import json
from pathlib import Path

import pytest

from agente_casa.cli import annunci_json
from agente_casa.parsers import elabora
from agente_casa.sorgenti import leggi_eml

FIXTURES = Path(__file__).parent / "fixtures"
ESEMPI = sorted(FIXTURES.glob("*/*.eml"))


def risultato(percorso: Path) -> dict:
    esito = elabora(leggi_eml(percorso), percorso.name)
    return {
        "portale": esito.portale.value if esito.portale else None,
        "tipo": esito.tipo.nome if esito.tipo else None,
        "errore": esito.errore,
        "annunci": annunci_json(esito.annunci),
    }


@pytest.mark.parametrize("percorso", ESEMPI, ids=lambda p: f"{p.parent.name}/{p.stem}")
def test_golden(percorso, request):
    atteso_path = percorso.with_suffix(".expected.json")
    ottenuto = risultato(percorso)
    if request.config.getoption("--aggiorna-golden"):
        atteso_path.write_text(
            json.dumps(ottenuto, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    if not atteso_path.exists():
        pytest.skip(f"manca {atteso_path.name}: generalo con --aggiorna-golden e rivedilo")
    atteso = json.loads(atteso_path.read_text(encoding="utf-8"))
    assert ottenuto == atteso


def test_ci_sono_esempi_per_ogni_portale():
    portali = {p.parent.name for p in ESEMPI}
    assert {"immobiliare", "idealista", "casait", "wikicasa"} <= portali
