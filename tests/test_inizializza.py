"""Modello del repository dei dati e comando ``inizializza`` (D12)."""

from pathlib import Path

import pytest
import yaml

from agente_casa import __version__
from agente_casa.cli import main
from agente_casa.inizializza import (
    FILE_MOTORE,
    ErroreModello,
    file_del_modello,
    inizializza,
    riferimento_motore,
)

RADICE = Path(__file__).parent.parent
CODICE = "https://github.com/esempio/agente-trova-casa"


def contenuto(dati: bytes) -> str:
    """Contenuto con a capo LF: il confronto non dipende da come git ha estratto i file."""
    return dati.decode("utf-8").replace("\r\n", "\n")


def test_modello_completo():
    file = set(file_del_modello())
    attesi = {
        "CLAUDE.md",
        "README.md",
        ".gitignore",
        "decisioni.yaml",
        ".github/workflows/sync.yml",
        "config/criteri.yaml",
        "config/criteri-aste.yaml",
        "config/ricerche.yaml",
        "routine/README.md",
        "routine/giornaliera.md",
        "routine/settimanale.md",
        "data/.gitkeep",
        "dossier/.gitkeep",
        "bozze/.gitkeep",
        "report/.gitkeep",
    }
    assert attesi <= file
    assert not any("__pycache__" in f for f in file)


@pytest.mark.parametrize("nome", ["criteri", "criteri-aste", "ricerche"])
def test_config_uguale_agli_esempi(nome):
    """Il modello parte dagli esempi documentati in config/: se ne cambia uno, va cambiato l'altro."""
    esempio = (RADICE / "config" / f"{nome}.example.yaml").read_bytes()
    assert contenuto(file_del_modello()[f"config/{nome}.yaml"]) == contenuto(esempio)


def test_yaml_validi():
    for nome, dati in file_del_modello().items():
        if nome.endswith((".yaml", ".yml")):
            assert yaml.safe_load(dati.decode()) is not None, nome


def test_sync_legge_la_versione_e_non_scrive_altro_che_data():
    sync = contenuto(file_del_modello()[".github/workflows/sync.yml"])
    flusso = yaml.safe_load(sync)
    assert flusso["permissions"] == {"contents": "write"}
    assert FILE_MOTORE in sync
    assert "git add data\n" in sync
    for segreto in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN"):
        assert f"secrets.{segreto}" in sync


def test_gitignore_non_esclude_i_dati():
    righe = contenuto(file_del_modello()[".gitignore"]).split()
    assert ".env" in righe
    assert not any(r.strip("/") == "data" for r in righe)


def test_riferimento_motore():
    assert riferimento_motore(CODICE, "v0.1.0") == f"git+{CODICE}@v0.1.0"
    assert riferimento_motore(CODICE + ".git/", "main") == f"git+{CODICE}.git@main"
    with pytest.raises(ErroreModello):
        riferimento_motore("git@github.com:esempio/repo.git", "v0.1.0")
    with pytest.raises(ErroreModello):
        riferimento_motore(CODICE, "v0.1.0; rm -rf /")


def test_inizializza_e_non_sovrascrive(tmp_path):
    esito = inizializza(tmp_path, CODICE)
    assert FILE_MOTORE in esito.creati and not esito.esistenti
    motore = (tmp_path / FILE_MOTORE).read_text(encoding="utf-8")
    assert motore == f"git+{CODICE}@v{__version__}\n"
    assert (tmp_path / ".github" / "workflows" / "sync.yml").exists()

    (tmp_path / "decisioni.yaml").write_text("immobili: {mio: 1}\n", encoding="utf-8")
    (tmp_path / "routine" / "settimanale.md").unlink()
    esito = inizializza(tmp_path, CODICE, "v9.9.9")
    assert esito.creati == ["routine/settimanale.md"]
    assert (tmp_path / "decisioni.yaml").read_text(encoding="utf-8") == "immobili: {mio: 1}\n"
    assert (tmp_path / FILE_MOTORE).read_text(encoding="utf-8") == motore


def test_cli_inizializza(tmp_path, capsys):
    assert main(["inizializza", str(tmp_path / "dati"), "--codice", CODICE]) == 0
    assert "+ CLAUDE.md" in capsys.readouterr().out
    assert main(["inizializza", str(tmp_path / "x"), "--codice", "non-un-url"]) == 2
