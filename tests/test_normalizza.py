"""Casi del doc 10 §10.6 punto 4, più le varianti trovate nell'archivio."""

from datetime import date

import pytest

from agente_casa import normalizza as n
from agente_casa.model import Piano

# --- prezzo ---


@pytest.mark.parametrize(
    ("testo", "valore", "da", "variazione"),
    [
        ("€ 118.000", 118000, False, None),
        ("145.000 €", 145000, False, None),
        ("Da € 54.450", 54450, True, None),
        ("Da 180.000 €", 180000, True, None),
        ("Da\n 180.000 €", 180000, True, None),
        ("€ 60.750,50", 60751, False, None),
        ("Da € 81.928,12", 81928, True, None),
        ("136.000€ ↓13%", 136000, False, -13.0),
        ("&euro; 136.000 &nbsp;(-13,2%)", 136000, False, -13.2),
        ("169.000€ ↓6.0%", 169000, False, -6.0),
        ("160,000€", 160000, False, None),
        ("1.200.000 €", 1200000, False, None),
        ("Da 99.226 € 752 €/m²", 99226, True, None),
    ],
)
def test_prezzo(testo, valore, da, variazione):
    p = n.prezzo(testo)
    assert p == n.Prezzo(valore=valore, da=da, variazione_pct=variazione)


@pytest.mark.parametrize("testo", ["1.551 €/m²", "752 €/m²", "", None, "Prezzo su richiesta"])
def test_prezzo_assente_o_al_mq(testo):
    assert n.prezzo(testo) is None


def test_prezzo_mq():
    assert n.prezzo_mq("1.551 €/m²") == 1551
    assert n.prezzo_mq("Da 99.226 € 752 €/m²") == 752
    assert n.prezzo_mq("145.000 €") is None


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [("↓13%", -13.0), ("(-13,2%)", -13.2), ("↓6.0%", -6.0), ("↑5%", 5.0), ("nulla", None)],
)
def test_variazione(testo, atteso):
    assert n.variazione_pct(testo) == atteso


# --- superficie ---


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [
        ("40 m²", 40),
        ("40 m&sup2;", 40),
        ("85 M²", 85),
        ("1.200 m²", 1200),
        ("5 locali 132 m² 1º piano", 132),
        ("135,00 m² 4 loc.", 135),
        ("1 loc. 42,00 m²", 42),
        ("42,50 m²", 43),
        ("752 €/m²", None),
        ("3 locali", None),
    ],
)
def test_superficie(testo, atteso):
    assert n.superficie(testo) == atteso


# --- locali e camere ---


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [
        ("1 locale", 1),
        ("3 locali", 3),
        ("5+ locali", 5),
        ("3 stanze", 3),
        ("8 loc.", 8),
        ("2 cam.", None),
        ("40 m² | 1 locale | 1 bagno", 1),
    ],
)
def test_locali(testo, atteso):
    assert n.locali(testo) == atteso


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [("2 cam.", 2), ("3 cam. da letto", 3), ("Box compreso 2 cam. 85 M²", 2), ("3 locali", None)],
)
def test_camere_distinte_dai_locali(testo, atteso):
    assert n.camere(testo) == atteso


@pytest.mark.parametrize(
    ("testo", "atteso"), [("1 bagno", 1), ("2 bagni", 2), ("3+ bagni", 3), ("3 locali", None)]
)
def test_bagni(testo, atteso):
    assert n.bagni(testo) == atteso


@pytest.mark.parametrize(
    ("tipologia", "atteso"),
    [("Monolocale", 1), ("bilocale", 2), ("Trilocale", 3), ("Quadrilocale", 4), ("Villa", None)],
)
def test_locali_da_tipologia(tipologia, atteso):
    assert n.locali_da_tipologia(tipologia) == atteso


# --- piano ---


@pytest.mark.parametrize(
    ("testo", "numero", "etichetta"),
    [
        ("1º piano", 1, "1º piano"),
        ("1° piano", 1, "1º piano"),
        ("2º piano senza ascensore", 2, "2º piano"),
        ("piano terra", 0, "piano terra"),
        ("piano rialzato", 0, "piano rialzato"),
        ("seminterrato", -1, "seminterrato"),
        ("piano interrato", -1, "piano interrato"),
        ("3 locali 91 m² piano terra senza ascensore", 0, "piano terra"),
    ],
)
def test_piano(testo, numero, etichetta):
    assert n.piano(testo) == Piano(numero=numero, etichetta=etichetta)


def test_piano_assente():
    assert n.piano("68 m² 3 stanze") is None


def test_ascensore_e_box():
    assert n.ascensore("1º piano con ascensore") is True
    assert n.ascensore("2º piano senza ascensore") is False
    assert n.ascensore("1º piano") is None
    assert n.box("Box compreso 2 locali") is True
    assert n.box("2 locali") is None


# --- testo ---


def test_pulisci_testo():
    assert n.pulisci_testo("﻿Bilocale  via Roma 10,\nArlo﻿") == "Bilocale via Roma 10, Arlo"
    assert n.pulisci_testo("&euro; 136.000&nbsp;(-13,2%)") == "€ 136.000 (-13,2%)"
    assert n.pulisci_testo("40 m&sup2;") == "40 m²"
    assert n.pulisci_testo(None) == ""


def test_testo_codificato_due_volte():
    doppio = "75.000€ ↓9%".encode().decode("latin-1")
    assert n.pulisci_testo(doppio) == "75.000€ ↓9%"
    assert n.prezzo(doppio) == n.Prezzo(75000, variazione_pct=-9.0)
    assert n.pulisci_testo("Città già più") == "Città già più"


def test_foto():
    assert n.foto("Vedi 28 foto") == (28, False)
    assert n.foto("Vedi 34 foto e visita 3D") == (34, True)
    assert n.foto("Vedi 23 foto e visita 360") == (23, True)
    assert n.foto("Contatta") is None


# --- aste ---


def test_segnali_asta():
    assert n.segnali_asta_testo("rge 33/2026 Appartamento") == ["parola:rge"]
    assert "parola:pre-asta" in n.segnali_asta_testo("VENDITA TRAMITE TRIBUNALE – PRE-ASTA")
    assert "parola:tribunale" in n.segnali_asta_testo("VENDITA TRAMITE TRIBUNALE – PRE-ASTA")
    assert n.segnali_asta_testo("Bilocale luminoso con giardino") == []


def test_dati_asta_dalla_descrizione():
    assert n.data_asta("Asta del 12/03/2026 ore 10") == date(2026, 3, 12)
    assert n.data_asta("asta il 5.6.26") == date(2026, 6, 5)
    assert n.procedura("rge 33/2026") == "RGE 33/2026"
    assert n.procedura("rge 601/2020-1") == "RGE 601/2020"
    assert n.procedura("R.G.E. n. 44/2025") == "RGE 44/2025"
    assert n.tribunale("Tribunale di Valdora, lotto 2") == "Valdora"
    assert n.lotto("Tribunale di Valdora, lotto 2") == "2"
    assert n.lotto("LOTTO UNICO") == "unico"


# --- chiavi ---


def test_chiave_provvisoria_stabile_e_senza_prezzo():
    a = n.chiave_provvisoria("﻿Monolocale via Vecchia travata II 3, Arlo﻿", 40)
    b = n.chiave_provvisoria("Monolocale  via vecchia travata II 3,  Arlo", 40)
    assert a == b
    assert a.startswith("h-")
    assert len(a) == 18
    assert a != n.chiave_provvisoria("Monolocale via Vecchia travata II 3, Arlo", 41)
