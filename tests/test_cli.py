import json
from pathlib import Path

from agente_casa.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_stampa_json(capsys):
    esempio = next((FIXTURES / "immobiliare").glob("*-nuovo.eml"))
    assert main(["parse", str(esempio)]) == 0
    annunci = json.loads(capsys.readouterr().out)
    assert len(annunci) == 1
    assert annunci[0]["portale"] == "immobiliare"
    assert annunci[0]["id"].startswith("immobiliare:h-")


def test_parse_suggerimenti_lista_vuota(capsys):
    esempio = next((FIXTURES / "idealista").glob("*-suggerimenti.eml"))
    assert main(["parse", str(esempio), "--severo"]) == 0
    assert json.loads(capsys.readouterr().out) == []


def test_copertura(tmp_path, capsys):
    uscita = tmp_path / "copertura.md"
    esempio = next((FIXTURES / "idealista").glob("*-riepilogo-novita-consiglio.eml"))
    assert main(["copertura", str(esempio), "--uscita", str(uscita)]) == 0
    testo = uscita.read_text(encoding="utf-8")
    assert "| idealista | 1 | 1 | 1 | 0 | 1 | 0 |" in testo
    assert "## Email non gestite (0)" in testo
