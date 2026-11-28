"""Regole sui doppioni (doc 06, D11, doc 10 §10.5)."""

from datetime import UTC, datetime

import pytest

from agente_casa.doppioni import (
    IndiceDoppioni,
    chiave_asta,
    distanza,
    indirizzi_compatibili,
    normalizza_indirizzo,
)
from agente_casa.model import (
    AnnuncioGrezzo,
    Campo,
    Categoria,
    DatiAsta,
    Evento,
    Fonte,
    Immobile,
    Inserzione,
    Piano,
    Portale,
    Provenienza,
    Stato,
    Unione,
)

ORA = datetime(2026, 11, 1, 15, 27, tzinfo=UTC)


def c(valore):
    return Campo(valore=valore, provenienza=Provenienza.EMAIL, stato=Stato.OK)


def annuncio(id_="idealista:1", **campi) -> AnnuncioGrezzo:
    portale = Portale(id_.split(":")[0])
    base = {
        "comune": "Arlo",
        "mq": 40,
        "prezzo": 118_000,
        "indirizzo": None,
        "piano": None,
        "agenzia": None,
    }
    base.update(campi)
    categoria = base.pop("categoria", Categoria.MERCATO)
    asta = base.pop("asta", None)
    return AnnuncioGrezzo(
        id=id_,
        portale=portale,
        id_provvisorio=False,
        evento=Evento.NUOVO,
        fonte=Fonte.RICERCA,
        tipo_email="prova",
        ricevuto_il=ORA,
        categoria=categoria,
        asta=asta,
        **{k: c(v) if v is not None else Campo() for k, v in base.items()},
    )


def immobile_da(a: AnnuncioGrezzo) -> Immobile:
    dati = a.model_dump(include=set(Immobile.model_fields) - {"id", "inserzioni"})
    return Immobile(
        id=a.id,
        prima_vista=ORA,
        ultima_vista=ORA,
        inserzioni=[
            Inserzione(
                id=a.id,
                portale=a.portale,
                agenzia=a.agenzia.valore,
                prezzo=a.prezzo.valore,
                prima_vista=ORA,
                ultima_vista=ORA,
            )
        ],
        **{k: v for k, v in dati.items() if k not in ("prima_vista", "ultima_vista")},
    )


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [
        ("via Vecchia travata II 3", "via vecchia travata 2 3"),
        ("via Vecchia Travata 2, 3", "via vecchia travata 2 3"),
        ("Via De Gasperi s.n.c", "via de gasperi"),
        ("Via Pablo Neruda, 1 a", "via pablo neruda 1 a"),
        ("Via Sant'Andrea snc", "via sant'andrea"),
        (None, None),
    ],
)
def test_normalizza_indirizzo(testo, atteso):
    assert normalizza_indirizzo(testo) == atteso


def test_indirizzi_compatibili():
    assert indirizzi_compatibili("via Roma", "Via Roma, 10")
    assert indirizzi_compatibili(None, "via Roma 10")
    assert not indirizzi_compatibili("via Roma 10", "via Roma 12")
    assert not indirizzi_compatibili("via Roma", "via Milano")


def test_caso_reale_stesso_monolocale_sui_due_portali():
    """Doc 10 §10.5: ribasso 136.000 → 118.000 € arrivato alla stessa ora sui due portali."""
    imm = immobile_da(
        annuncio(
            "immobiliare:h-0123456789abcdef",
            indirizzo="via Vecchia travata II 3",
            prezzo_precedente=136_000,
        )
    )
    idealista = annuncio(
        "idealista:1",
        indirizzo="via Vecchia Travata 2, 3",
        piano=Piano(numero=1, etichetta="1º piano"),
    )
    assert distanza(idealista, imm) == 0


@pytest.mark.parametrize(
    ("modifiche", "motivo"),
    [
        ({"comune": "Parvedo"}, "comune diverso"),
        ({"mq": 44}, "m² oltre ±3"),
        ({"prezzo": 125_000}, "prezzo oltre ±3%"),
        ({"categoria": Categoria.ASTA}, "categoria diversa"),
        ({"indirizzo": "via Milano 1"}, "indirizzo diverso"),
        ({"piano": Piano(numero=2, etichetta="2º piano")}, "piano diverso"),
    ],
)
def test_non_unisce(modifiche, motivo):
    imm = immobile_da(annuncio("immobiliare:h-1", piano=Piano(numero=1, etichetta="1")))
    imm.indirizzo = c("via Roma 1")
    campi = {"indirizzo": "via Roma 1", **modifiche}
    assert distanza(annuncio("idealista:2", **campi), imm) is None, motivo


def test_tolleranze_al_limite():
    imm = immobile_da(annuncio("immobiliare:h-1", mq=40, prezzo=100_000))
    assert distanza(annuncio("idealista:2", mq=43, prezzo=103_000), imm) is not None


def test_prezzo_precedente_dell_annuncio():
    """L'altro portale non ha ancora aggiornato il prezzo: conta anche il prezzo precedente."""
    imm = immobile_da(annuncio("immobiliare:h-1", prezzo=136_000))
    assert distanza(annuncio("idealista:2", prezzo=118_000, prezzo_precedente=136_000), imm) == 0


def test_stesso_portale_solo_con_agenzie_note_e_diverse():
    imm = immobile_da(annuncio("idealista:1", agenzia="Agenzia Lago"))
    assert distanza(annuncio("idealista:2", agenzia="Agenzia Lago"), imm) is None
    assert distanza(annuncio("idealista:2"), imm) is None
    assert distanza(annuncio("idealista:2", agenzia="Studio Seviano"), imm) is not None


def _asta(tribunale="Valdora", procedura="RGE 44/2025", lotto="1"):
    return DatiAsta(tribunale=c(tribunale), procedura=c(procedura), lotto=c(lotto))


def test_chiave_asta():
    assert chiave_asta(annuncio(asta=_asta())) == ("valdora", "rge 44/2025", "1")
    assert chiave_asta(annuncio(asta=_asta(lotto=None))) is None
    assert chiave_asta(annuncio()) is None


def test_indice_regole_in_ordine():
    indice = IndiceDoppioni()
    noto = immobile_da(annuncio("immobiliare:h-1"))
    asta = immobile_da(
        annuncio("idealista:9", comune="Avro", categoria=Categoria.ASTA, asta=_asta())
    )
    immobili = {noto.id: noto, asta.id: asta}
    for imm in immobili.values():
        indice.aggiungi(imm)

    assert indice.cerca(annuncio("immobiliare:h-1", prezzo=90_000), immobili) == (noto.id, None)
    assert indice.cerca(annuncio("idealista:2"), immobili) == (noto.id, Unione.TOLLERANZE)
    altra_asta = annuncio(
        "immobiliare:h-2", comune="Ervasco", mq=200, categoria=Categoria.ASTA, asta=_asta()
    )
    assert indice.cerca(altra_asta, immobili) == (asta.id, Unione.ASTA)
    assert indice.cerca(annuncio("idealista:3", comune="Parvedo"), immobili) is None
