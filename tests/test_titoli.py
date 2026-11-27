"""Scomposizione dei titoli in tipologia, indirizzo e comune (casi visti nell'archivio)."""

import pytest

from agente_casa.parsers import idealista
from agente_casa.parsers.comune import tipologia_e_resto
from agente_casa.parsers.immobiliare import scomponi_titolo


@pytest.mark.parametrize(
    ("titolo", "zona", "tipologia", "indirizzo", "comune"),
    [
        (
            "Monolocale via Vecchia travata II 3, Arlo",
            None,
            "monolocale",
            "via Vecchia travata II 3",
            "Arlo",
        ),
        (
            "Terratetto unifamiliare largo piazza vecchia 24, Clarena, Arlo",
            "Clarena",
            "terratetto unifamiliare",
            "largo piazza vecchia 24",
            "Arlo",
        ),
        (
            "appartamento all'asta via Valdora, Pradolfo d'Arlo",
            "Fontane Zavarine Gresole",
            "appartamento",
            "via Valdora",
            "Pradolfo d'Arlo",
        ),
        (
            "palazzo - stabile all'asta via Roma 1, Avro",
            None,
            "palazzo - stabile",
            "via Roma 1",
            "Avro",
        ),
        ("Trilocale buono stato, Arlo", None, "trilocale", None, "Arlo"),
        (
            "Terratetto unifamiliare 90 m², Parvedo",
            None,
            "terratetto unifamiliare",
            None,
            "Parvedo",
        ),
        ("Cascina Cerezzata, Ravelto", None, "cascina", "Cerezzata", "Ravelto"),
    ],
)
def test_scomponi_titolo_immobiliare(titolo, zona, tipologia, indirizzo, comune):
    assert scomponi_titolo(titolo, zona) == {
        "tipologia": tipologia,
        "indirizzo": indirizzo,
        "comune": comune,
    }


def test_tipologia_parola_intera():
    assert tipologia_e_resto("Casale in via Roma") == ("casale", "in via Roma")
    assert tipologia_e_resto("Casalesco in via Roma") == (None, "Casalesco in via Roma")
    assert tipologia_e_resto("Appartamento su due piani in Via Neruda") == (
        "appartamento su due piani",
        "in Via Neruda",
    )
    assert tipologia_e_resto("Garage in via Roma") == (None, "Garage in via Roma")


@pytest.mark.parametrize(
    ("titolo", "tipologia", "indirizzo", "comune"),
    [
        ("Trilocale in via Roma, 10, Arlo", "trilocale", "via Roma, 10", "Arlo"),
        ("Villa a Monte Velmo", "villa", None, "Monte Velmo"),
        ("Casa o villa a Gavessano", "casa o villa", None, "Gavessano"),
        (
            "Appartamento su due piani in Via Pablo Neruda, 1 a, Parvedo",
            "appartamento su due piani",
            "Via Pablo Neruda, 1 a",
            "Parvedo",
        ),
        (
            "Casale/cascina in Via De Gasperi s.n.c, Marlena",
            "casale/cascina",
            "Via De Gasperi s.n.c",
            "Marlena",
        ),
    ],
)
def test_scomponi_titolo_idealista(titolo, tipologia, indirizzo, comune):
    assert idealista.scomponi_titolo(titolo) == {
        "tipologia": tipologia,
        "indirizzo": indirizzo,
        "comune": comune,
    }
