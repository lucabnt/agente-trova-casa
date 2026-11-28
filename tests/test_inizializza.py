"""Struttura del repository unico e comando ``inizializza`` (D12)."""

import shutil
from pathlib import Path

import pytest
import yaml

from agente_casa.cli import main
from agente_casa.inizializza import inizializza

RADICE = Path(__file__).parent.parent
WORKFLOW = RADICE / ".github" / "workflows"


def leggi(percorso: Path) -> str:
    return percorso.read_text(encoding="utf-8")


def test_file_per_l_agente_presenti():
    for relativo in (
        "AGENTS.md",
        "CLAUDE.md",
        "decisioni.example.yaml",
        "routine/README.md",
        "routine/giornaliera.md",
        "routine/settimanale.md",
        "data/.gitkeep",
        "dossier/.gitkeep",
        "bozze/.gitkeep",
        "report/.gitkeep",
    ):
        assert (RADICE / relativo).is_file(), relativo


def test_claude_md_importa_le_istruzioni_dell_agente():
    assert "@AGENTS.md" in leggi(RADICE / "CLAUDE.md")


def test_yaml_validi():
    for p in [*RADICE.glob("config/*.example.yaml"), RADICE / "decisioni.example.yaml"]:
        assert yaml.safe_load(leggi(p)) is not None, p.name
    for p in WORKFLOW.glob("*.yml"):
        assert yaml.safe_load(leggi(p)), p.name


def test_sync_ricalcola_il_punteggio_quando_cambiano_i_criteri():
    flusso = yaml.safe_load(leggi(WORKFLOW / "sync.yml"))
    # PyYAML legge la chiave "on" come True.
    eventi = flusso[True]
    assert eventi["push"]["paths"] == ["config/criteri.yaml", "config/criteri-aste.yaml"]
    passi = [p.get("run", "") for p in flusso["jobs"]["sync"]["steps"]]
    assert any("agente-casa punteggio" in r for r in passi)


def test_sync_solo_nella_copia_privata():
    testo = leggi(WORKFLOW / "sync.yml")
    flusso = yaml.safe_load(testo)
    assert flusso["permissions"] == {"contents": "write"}
    assert flusso["jobs"]["sync"]["if"] == "github.event.repository.private"
    assert "git add data\n" in testo
    for segreto in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN"):
        assert f"secrets.{segreto}" in testo


def test_ci_blocca_i_dati_nel_repository_pubblico():
    flusso = yaml.safe_load(leggi(WORKFLOW / "ci.yml"))
    passi = flusso["jobs"]["test"]["steps"]
    controllo = next(p for p in passi if p.get("name", "").startswith("Nessun dato personale"))
    assert controllo["if"] == "${{ !github.event.repository.private }}"
    for percorso in (
        "data",
        "dossier",
        "bozze",
        "report",
        "config/criteri.yaml",
        "config/preferenze.md",
        "decisioni.yaml",
    ):
        assert percorso in controllo["run"]


def test_gitignore_lascia_committare_i_dati_nella_copia_privata():
    righe = [r.strip() for r in leggi(RADICE / ".gitignore").splitlines()]
    assert ".env" in righe
    for cartella in ("data", "dossier", "bozze", "report"):
        assert not any(r.strip("/") == cartella for r in righe), cartella


@pytest.fixture
def copia(tmp_path):
    shutil.copytree(RADICE / "config", tmp_path / "config")
    for vero in (tmp_path / "config").glob("*.*"):
        if ".example." not in vero.name and vero.name != "gmail_filters.yaml":
            vero.unlink()
    return tmp_path


def test_inizializza_crea_dagli_esempi_e_non_sovrascrive(copia):
    esito = inizializza(copia)
    assert esito.creati == [
        "config/criteri-aste.yaml",
        "config/criteri.yaml",
        "config/preferenze.md",
        "config/ricerche.yaml",
    ]
    assert leggi(copia / "config/criteri.yaml") == leggi(copia / "config/criteri.example.yaml")
    assert not (copia / "decisioni.yaml").exists()

    (copia / "config/criteri.yaml").write_text("mio: 1\n", encoding="utf-8")
    esito = inizializza(copia)
    assert esito.creati == [] and "config/criteri.yaml" in esito.esistenti
    assert leggi(copia / "config/criteri.yaml") == "mio: 1\n"


def test_cli_inizializza(copia, tmp_path, capsys):
    assert main(["inizializza", "--cartella", str(copia)]) == 0
    assert "+ config/criteri.yaml" in capsys.readouterr().out
    assert main(["inizializza", "--cartella", str(tmp_path / "vuota")]) == 2
