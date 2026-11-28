from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from agente_casa.model import (
    AnnuncioGrezzo,
    Campo,
    Evento,
    Fonte,
    Portale,
    Provenienza,
    Stato,
)
from agente_casa.schemi import MODELLI_ESPORTATI, schema_json

SCHEMI = Path(__file__).parent.parent / "schemas"


def _annuncio(**kw):
    base = dict(
        id="idealista:123",
        portale=Portale.IDEALISTA,
        id_provvisorio=False,
        evento=Evento.NUOVO,
        fonte=Fonte.RICERCA,
        tipo_email="express_nuovo",
        ricevuto_il=datetime(2026, 11, 27, 9, 0, tzinfo=UTC),
    )
    base.update(kw)
    return AnnuncioGrezzo(**base)


def test_campo_mancante_e_da_verificare():
    a = _annuncio()
    assert a.piano.valore is None
    assert a.piano.stato is Stato.DA_VERIFICARE


def test_prezzo_intero():
    a = _annuncio(prezzo=Campo[int](valore=118000, provenienza=Provenienza.EMAIL, stato=Stato.OK))
    assert a.prezzo.valore == 118000
    with pytest.raises(ValidationError):
        _annuncio(prezzo=Campo[int](valore=1.5))


@pytest.mark.parametrize("id_", ["idealista", "idealista:", "foo:123", "idealista:12 3"])
def test_id_canonico_non_valido(id_):
    with pytest.raises(ValidationError):
        _annuncio(id=id_)


def test_data_senza_fuso_rifiutata():
    with pytest.raises(ValidationError):
        _annuncio(ricevuto_il=datetime(2026, 11, 27, 9, 0))


def test_json_iso8601():
    assert '"ricevuto_il":"2026-11-27T09:00:00Z"' in _annuncio().model_dump_json()


@pytest.mark.parametrize("nome", [*MODELLI_ESPORTATI, "criteri"])
def test_schemi_aggiornati(nome):
    """Se fallisce: `uv run agente-casa schemi` e committa schemas/."""
    percorso = SCHEMI / f"{nome}.schema.json"
    assert percorso.read_text(encoding="utf-8") == schema_json(nome)
