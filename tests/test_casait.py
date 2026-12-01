"""Parser di Casa.it su messaggi costruiti a mano: più annunci, tipi sconosciuti, dati mancanti."""

from email.message import EmailMessage

import pytest

from agente_casa.consolida import Consolidatore, StatoDati
from agente_casa.model import Categoria, Fonte
from agente_casa.parsers import elabora
from agente_casa.parsers.casait import scomponi_titolo
from agente_casa.privacy import problemi
from agente_casa.sanifica import sanifica_messaggio

NUOVI = "express_newAd_noSugg_sale_saveSearch"
RIEPILOGO = "daily_expressRecap_withSugg_sale_saveSearch"
DELLA_RICERCA = "<p>Annunci della tua ricerca che potresti esserti perso</p>"


def _card(
    id_: int,
    titolo: str = "Bilocale in vendita in Via Roma, ",
    luogo: str = "Centro, Arlo (VD)",
    prezzo: str = "157.000",
    campagna: str = NUOVI,
    sezione: str | None = None,
    caratteristiche: str = "<span>52 m²</span> <span>1 bagno</span>",
) -> str:
    url = (
        f"https://www.casa.it/immobili/{id_}/?utm_source&#x3D;alerts-casa"
        f"&amp;utm_campaign&#x3D;{campagna}&amp;aid&#x3D;SEGRETO"
    )
    if sezione:
        url += f"&amp;utm_content&#x3D;{sezione}"
    return (
        f'<table><tr><td><a href="{url}"><img src="https://images-1.casa.it/a.jpg"></a></td>'
        f'<td><div><a href="{url}">{titolo}</a></div><div>{luogo}</div>'
        f"<div><span>&euro;</span> <span> {prezzo}</span></div><div>{caratteristiche}</div>"
        f'<a href="{url}"> Vedi 37 foto e dettagli </a></td></tr></table>'
    )


def _msg(*cards: str, coda: str = "") -> EmailMessage:
    m = EmailMessage()
    m["From"] = "Casa.it <noreply@casa.it>"
    m["Subject"] = "Un nuovo annuncio: 157.000 € | 52 mq | Via Roma, Arlo"
    m["Date"] = "Tue, 01 Dec 2026 08:25:20 +0000"
    ricerca = "<div><strong>La tua ricerca Centro 250k</strong><br>max € 250.000</div>"
    m.set_content(f"<html><body>{''.join(cards)}{ricerca}{coda}</body></html>", subtype="html")
    return m


def test_piu_annunci_non_si_mescolano():
    esito = elabora(
        _msg(
            _card(1),
            _card(2, "Villa in vendita in Via Po, 3, ", "Arlo (VD)", "250.000"),
        )
    )
    assert esito.errore is None
    uno, due = esito.annunci
    assert (uno.id, uno.prezzo.valore, uno.locali.valore) == ("casait:1", 157000, 2)
    assert (due.id, due.prezzo.valore, due.indirizzo.valore) == ("casait:2", 250000, "Via Po, 3")
    assert (uno.zona.valore, uno.comune.valore) == ("Centro", "Arlo")
    assert (due.zona.valore, due.comune.valore) == (None, "Arlo")
    assert due.locali.valore is None
    assert uno.ricerca == "Centro 250k"
    assert uno.url == "https://www.casa.it/immobili/1/"


@pytest.mark.parametrize(
    "campagna",
    ["express_priceDrop_sale_saveSearch", "express_newAd_withSugg_sale_saveSearch"],
)
def test_tipi_non_ancora_visti_sono_errori(campagna):
    esito = elabora(_msg(_card(1, campagna=campagna)))
    assert esito.annunci == []
    assert campagna in esito.errore


def _riepilogo(*sezioni: tuple[int, str | None], coda: str = DELLA_RICERCA) -> EmailMessage:
    return _msg(*(_card(i, campagna=RIEPILOGO, sezione=s) for i, s in sezioni), coda=coda)


@pytest.mark.parametrize(
    ("coda", "fonte"),
    [(DELLA_RICERCA, Fonte.RICERCA), ("<p>Annunci simili</p>", Fonte.SUGGERIMENTO)],
)
def test_riepilogo_annunci_simili(coda, fonte):
    esito = elabora(_riepilogo((1, "emailAlertAds"), (2, "relatedAds"), coda=coda))
    assert esito.errore is None
    assert esito.tipo.nome == "riepilogo"
    assert [(a.id, a.fonte) for a in esito.annunci] == [
        ("casait:1", Fonte.RICERCA),
        ("casait:2", fonte),
    ]


@pytest.mark.parametrize("ordine", [1, -1])
def test_riepilogo_stesso_annuncio_in_due_sezioni(ordine):
    sezioni = [(1, "emailAlertAds"), (1, "relatedAds")][::ordine]
    (a,) = elabora(_riepilogo(*sezioni, coda="")).annunci
    assert (a.id, a.fonte) == ("casait:1", Fonte.RICERCA)


@pytest.mark.parametrize("sezione", [None, "altraSezione"])
def test_riepilogo_sezione_sconosciuta_e_un_errore(sezione):
    esito = elabora(_riepilogo((1, sezione)))
    assert esito.annunci == []
    assert "sezione non riconosciuta" in esito.errore


def test_riepilogo_gia_visto_non_crea_altri_eventi():
    stato = StatoDati()
    nuovo, riepilogo = _msg(_card(1)), _riepilogo((1, "emailAlertAds"))
    nuovo["Message-ID"], riepilogo["Message-ID"] = "<a@x>", "<b@x>"
    for msg in (nuovo, riepilogo):
        Consolidatore(stato).elabora(elabora(msg), msg)
    assert len(stato.nuovi_eventi) == 1
    assert set(stato.immobili) == {"casait:1"}


def test_etichetta_asta():
    card = _card(1).replace("<span>&euro;</span>", "<span>ASTA</span> <span>da &euro;</span>")
    (a,) = elabora(_msg(card)).annunci
    assert a.categoria is Categoria.ASTA
    assert a.asta.prezzo_base.valore == 157000
    assert a.segnali_asta == ["etichetta_asta", "prezzo_da"]
    (b,) = elabora(_msg(_card(2).replace("<span>&euro;", "<span>ASTA</span> <span>&euro;"))).annunci
    assert b.categoria is Categoria.ASTA
    assert b.asta.prezzo_base.valore is None


def test_email_di_servizio_e_un_errore():
    esito = elabora(_msg("<p>Conferma la registrazione</p>"))
    assert esito.annunci == []
    assert "tipo di email non riconosciuto" in esito.errore


def _codice() -> EmailMessage:
    m = _msg("<p>questo è il codice a 4 cifre per accedere al tuo profilo: 0000</p>")
    m.replace_header("Subject", "Ecco il tuo codice di verifica 0000")
    return m


def test_codice_di_accesso_ignorato_senza_riportarlo():
    esito = elabora(_codice())
    assert esito.ignorata
    assert esito.tipo.nome == "servizio"
    assert "0000" not in repr(esito)


def test_codice_di_accesso_non_lascia_tracce_nei_dati():
    stato = StatoDati()
    Consolidatore(stato).elabora(elabora(_codice()), _codice())
    assert stato.immobili == {}
    assert stato.nuovi_eventi == []
    assert stato.ultimo_avviso == {}
    Consolidatore(stato).elabora(elabora(_msg(_card(1))), _msg(_card(1)))
    assert set(stato.ultimo_avviso) == {"casait"}


def test_senza_prezzo_non_usa_quello_della_ricerca():
    esito = elabora(_msg(_card(1).replace("157.000", "su richiesta")))
    assert esito.annunci == []
    assert esito.errore == "card senza prezzo (immobile 1)"


def test_asta_dal_prezzo_da():
    card = _card(1).replace("<span>&euro;", "<span>Da</span> <span>&euro;")
    (a,) = elabora(_msg(card)).annunci
    assert a.categoria is Categoria.ASTA
    assert a.asta.prezzo_base.valore == 157000


@pytest.mark.parametrize(
    ("titolo", "tipologia", "indirizzo"),
    [
        ("Attico/Mansarda in vendita in Via Roma", "attico/mansarda", "Via Roma"),
        ("Rustico/Casale in vendita in Via Po 5", "rustico/casale", "Via Po 5"),
        ("Trilocale in vendita in Via Roma, 10", "trilocale", "Via Roma, 10"),
        ("Villa in vendita", "villa", None),
    ],
)
def test_titolo(titolo, tipologia, indirizzo):
    assert scomponi_titolo(titolo) == {"tipologia": tipologia, "indirizzo": indirizzo}


def test_sanificatore_toglie_accesso_automatico_e_token():
    coda = (
        '<a href="https://www.casa.it/my/session/callback?action&#x3D;autologin&amp;t&#x3D;SEGRETO">'
        'Gestisci</a><a href="https://www.casa.it/my/alert/disattiva?token&#x3D;SEGRETO&amp;sid&#x3D;9">'
        "Disattiva</a>"
        '<a href="https://www.casa.it/srp?priceMax&#x3D;250000&amp;geopolygon&#x3D;{&quot;polygon'
        '&quot;:[[45.1,9.9]]}">Guarda tutti gli annunci</a>'
    )
    testo = sanifica_messaggio(_msg(_card(1), coda=coda)).as_bytes().decode("utf-8")
    assert problemi(testo) == []
    for vietato in ("SEGRETO", "autologin", "45.1", "priceMax", "Centro 250k", "250.000"):
        assert vietato not in testo
    assert f"https://www.casa.it/immobili/1/?utm_campaign={NUOVI}" in testo


def test_controllo_privacy_vede_i_criteri_della_ricerca():
    assert problemi("<strong>La tua ricerca Ricerca A</strong><br> max € 250.000 <br>") == [
        "criteri della ricerca"
    ]
