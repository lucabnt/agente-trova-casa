"""Scrittura di data/: contenuto, ripetibilità e ricarica."""

import csv
import json
from pathlib import Path

from agente_casa.archivio import carica, nome_file, salva
from agente_casa.consolida import Consolidatore, StatoDati
from agente_casa.parsers import elabora
from agente_casa.parsers.base import data_ricezione
from agente_casa.sorgenti import leggi_eml

FIXTURES = Path(__file__).parent / "fixtures"


def esempi():
    coppie = [(p.name, leggi_eml(p)) for p in sorted(FIXTURES.glob("*/*.eml"))]
    return sorted(coppie, key=lambda c: (data_ricezione(c[1]), c[0]))


def consolida_esempi(cartella: Path) -> dict[str, int]:
    con = Consolidatore(carica(cartella))
    for rif, msg in esempi():
        con.elabora(elabora(msg, rif), msg)
    return salva(cartella, con.stato)


def istantanea(cartella: Path) -> dict[str, str]:
    return {
        str(p.relative_to(cartella)): p.read_text(encoding="utf-8")
        for p in sorted(cartella.rglob("*"))
        if p.is_file()
    }


def test_nome_file():
    assert nome_file("idealista:26911807") == "idealista_26911807.json"
    assert nome_file("immobiliare:h-0123") == "immobiliare_h-0123.json"


def test_scrive_tutti_i_file(tmp_path):
    cambi = consolida_esempi(tmp_path)
    assert cambi["immobili"] > 0 and cambi["eventi"] > 0 and cambi["punti di prezzo"] > 0
    indice = json.loads((tmp_path / "indice.json").read_text(encoding="utf-8"))
    assert set(indice["fonti"]) == {"immobiliare", "idealista", "casait", "wikicasa"}
    assert indice["generato_il"] == max(f["ultimo_avviso"] for f in indice["fonti"].values())
    assert indice["immobili"]
    with (tmp_path / "storico_prezzi.csv").open(encoding="utf-8") as f:
        righe = list(csv.DictReader(f))
    assert righe and set(righe[0]) == {"data", "immobile", "inserzione", "portale", "prezzo"}
    eventi = list((tmp_path / "eventi").rglob("*.jsonl"))
    assert eventi and all(p.parent.name == p.stem[:7] for p in eventi)
    for p in (tmp_path / "immobili").glob("*.json"):
        assert ":" not in p.name


def test_rielaborare_non_cambia_nulla(tmp_path):
    consolida_esempi(tmp_path)
    prima = istantanea(tmp_path)
    cambi = consolida_esempi(tmp_path)
    assert cambi == {"indice": 0}
    assert istantanea(tmp_path) == prima


def test_due_cartelle_uguali(tmp_path):
    """Stesse email, stesso risultato: i dati non dipendono dall'ora di esecuzione."""
    consolida_esempi(tmp_path / "a")
    consolida_esempi(tmp_path / "b")
    assert istantanea(tmp_path / "a") == istantanea(tmp_path / "b")


def test_ricarica(tmp_path):
    consolida_esempi(tmp_path)
    stato = carica(tmp_path)
    assert stato.immobili and stato.email_elaborate and stato.ultimo_avviso
    vuoto = StatoDati()
    assert carica(tmp_path / "non-esiste").immobili == vuoto.immobili


def test_email_con_errore_salvate_a_parte(tmp_path):
    stato = StatoDati(email_errori={"abc123"})
    salva(tmp_path, stato)
    assert (tmp_path / "email_errori.txt").read_text(encoding="utf-8") == "abc123\n"
    assert carica(tmp_path).email_errori == {"abc123"}
    # Recuperata: il file resta, vuoto, così il recupero si vede nel commit.
    salva(tmp_path, StatoDati())
    assert (tmp_path / "email_errori.txt").read_text(encoding="utf-8") == ""
