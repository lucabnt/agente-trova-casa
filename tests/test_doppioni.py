"""Regole sui doppioni (doc 06, D11, doc 10 §10.5)."""

import pytest

from agente_casa.doppioni import (
    IndiceDoppioni,
    chiave_asta,
    distanza,
    distanza_asta,
    indirizzi_compatibili,
    normalizza_indirizzo,
)
from agente_casa.model import Categoria, DatiAsta, Piano, Unione
from fabbrica import annuncio, c, immobile_da


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [
        ("via Vecchia travata II 3", "vecchia travata 2 3"),
        ("via Vecchia Travata 2, 3", "vecchia travata 2 3"),
        ("Via De Gasperi s.n.c", "de gasperi"),
        ("Via Pablo Neruda, 1 a", "pablo neruda 1"),
        ("Via Sant'Andrea snc", "sant andrea"),
        ("Via XXV Aprile, 11", "25 aprile 11"),
        ("Via G. Marconi, 11", "marconi 11"),
        ("Via Ai Bastià, 112", "ai bastia 112"),
        ("largo piazza vecchia 24", "vecchia 24"),
        ("via A. Gramsci, 99064 piazza Italia", "gramsci italia"),
        ("P.za Garibaldi, 3", "garibaldi 3"),
        ("V.le Italia 12", "italia 12"),
        ("C.so Magenta", "magenta"),
        ("Via Mons. G. Bonaventi, 4", "monsignore bonaventi 4"),
        ("Via F.lli Rosselli", "fratelli rosselli"),
        ("Via On. Matteotti", "onorevole matteotti"),
        ("Via S.ta Maria", "santa maria"),
        ("Via Sta Maria", "sta maria"),
        (None, None),
    ],
)
def test_normalizza_indirizzo(testo, atteso):
    assert normalizza_indirizzo(testo) == atteso


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Via Mons. G. Bonaventi, 4", "Via Monsignore Bonaventi 4"),
        ("P.zza Vittoria 1", "Piazza della Vittoria, 1"),
        ("Via Card. Ferrari", "via Cardinale Ferrari"),
        ("Via F.lli Bandiera 8", "Via Fratelli Bandiera, 8"),
        ("Via Gen. Cantore", "Via Generale Cantore"),
    ],
)
def test_abbreviazioni_compatibili(a, b):
    assert indirizzi_compatibili(a, b)


def test_indirizzi_compatibili():
    assert indirizzi_compatibili("via Roma", "Via Roma, 10")
    assert indirizzi_compatibili(None, "via Roma 10")
    assert not indirizzi_compatibili("via Roma 10", "via Roma 12")
    assert not indirizzi_compatibili("via Roma", "via Milano")
    assert indirizzi_compatibili("Via XXV Aprile", "via 25 Aprile 24")
    assert indirizzi_compatibili("Via Tito Sereni", "Tito Sereni")
    assert indirizzi_compatibili("Via Pascoli Giovanni, 2", "via Giovanni Pascoli 2")
    assert indirizzi_compatibili("Via Ai Bastià, 112", "via Bastia' 112")
    assert indirizzi_compatibili("Piazza Vecchia, 24", "largo piazza vecchia 24")
    assert not indirizzi_compatibili("Via XXV Aprile, 11", "via XXV Aprile 7")
    assert not indirizzi_compatibili("via San Filiberto, 5", "via Diaz 20")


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


def _asta_tipo(id_="immobiliare:h-1", **campi):
    base = {
        "comune": "Avro",
        "indirizzo": "via Roma, 16",
        "prezzo": 77_250,
        "mq": 84,
        "categoria": Categoria.ASTA,
    }
    return annuncio(id_, **{**base, **campi})


def test_prezzo_asta_caso_reale_stessa_asta_da_agenzie_diverse():
    """Stessa asta ripubblicata su Immobiliare.it: m² e locali cambiano, la base no (D18)."""
    imm = immobile_da(_asta_tipo())
    for campi in (
        {"indirizzo": "via Roma 16", "mq": 85},
        {"indirizzo": "via Roma, 16, 25030 Torbiato Italia", "mq": 81, "locali": 4},
        {"mq": 1459, "prezzo": 77_240},
    ):
        assert distanza_asta(_asta_tipo("immobiliare:h-2", **campi), imm) is not None, campi


def test_prezzo_asta_unisce_l_annuncio_di_mercato_della_stessa_asta():
    """Caso reale: "Trilocale via Roma 16", "€ 77.250" senza "all'asta" né "Da"."""
    imm = immobile_da(_asta_tipo())
    mercato = _asta_tipo("immobiliare:h-2", categoria=Categoria.MERCATO, mq=83)
    assert distanza_asta(mercato, imm) is not None
    assert distanza_asta(_asta_tipo(categoria=Categoria.MERCATO), immobile_da(mercato)) is None


@pytest.mark.parametrize(
    ("modifiche", "motivo"),
    [
        ({"prezzo": 77_000}, "prezzo tondo, anche se uguale"),
        ({"indirizzo": "via Roma, 18"}, "civico diverso"),
        ({"indirizzo": None}, "indirizzo mancante"),
        ({"comune": "Valdora"}, "comune diverso"),
    ],
)
def test_prezzo_asta_non_unisce(modifiche, motivo):
    imm = immobile_da(_asta_tipo(prezzo=modifiche.get("prezzo", 77_250)))
    assert distanza_asta(_asta_tipo("immobiliare:h-2", **modifiche), imm) is None, motivo


def test_prezzo_asta_oltre_lo_0_02_per_cento():
    imm = immobile_da(_asta_tipo())
    assert distanza_asta(_asta_tipo("immobiliare:h-2", prezzo=77_266), imm) is None


def test_prezzo_asta_lotti_diversi_dello_stesso_indirizzo():
    """Caso reale: due lotti nello stesso indirizzo a 99.226 e 97.201 € restano separati."""
    imm = immobile_da(_asta_tipo(comune="Ervasco", indirizzo="Via Verdi", prezzo=99_226))
    altro = _asta_tipo("idealista:2", comune="Ervasco", indirizzo="Verdi", prezzo=97_201)
    assert distanza_asta(altro, imm) is None
    stesso = _asta_tipo("idealista:3", comune="Ervasco", indirizzo="Verdi", prezzo=99_227)
    assert distanza_asta(stesso, imm) is not None


def test_indice_prezzo_asta_prima_delle_tolleranze():
    indice = IndiceDoppioni()
    imm = immobile_da(_asta_tipo())
    indice.aggiungi(imm)
    trovato = indice.cerca(_asta_tipo("immobiliare:h-2", mq=85), {imm.id: imm})
    assert trovato == (imm.id, Unione.PREZZO_ASTA)
