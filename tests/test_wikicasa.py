"""Parser di Wikicasa su messaggi costruiti a mano: link tracciati, dati mancanti, casi non visti."""

import base64
import zlib
from email.message import EmailMessage
from urllib.parse import urlencode

import pytest
from bs4 import BeautifulSoup

from agente_casa.consolida import Consolidatore, StatoDati
from agente_casa.model import Categoria, Fonte
from agente_casa.parsers import elabora
from agente_casa.parsers.wikicasa import (
    _sezioni,
    annuncio_del_link,
    destinazione,
    scomponi_titolo,
)
from agente_casa.privacy import problemi
from agente_casa.sanifica import sanifica_messaggio

NUOVI = "Nuovi Immobili"


def _tracciato(url: str) -> str:
    dati = urlencode({"e": "1", "l": url, "r": "segreto@example.com"}).encode()
    codice = base64.urlsafe_b64encode(zlib.compress(dati)).decode().rstrip("=")
    return f"http://email.notifiche.wikicasa.it/c/{codice}"


def _link(id_: int, campagna: str = NUOVI) -> str:
    parametri = urlencode({"utm_source": "mail alert", "utm_campaign": campagna, "c": "0"})
    return _tracciato(f"https://www.wikicasa.it/{id_}/?{parametri}")


def _card(
    id_: int,
    alt: str = "Appartamento - Via Roma 3, Arlo",
    luogo: str = "Via Roma 3, Arlo",
    prezzo: str = "&euro; 157.000",
    campagna: str = NUOVI,
) -> str:
    url = _link(id_, campagna)
    return (
        f'<tr><td><a href="{url}"><img alt="{alt}" src="https://www.wikicasa.it/rest/a.jpg"></a>'
        f'<p><a class="real-estate-address-email" href="{url}">Appartamento<br>'
        f"<strong>{luogo}</strong></a></p>"
        f'<p><a href="{url}"><span>{prezzo}</span></a></p>'
        "<p><span>58 m<sup>2</sup></span> | <span>2 locali | <span>1 Bagni</span></span></p>"
        f'<a href="{url}">Vedi immobile</a></td></tr>'
    )


def _msg(*cards: str, coda: str = "", intestazione: str = "1 nuovo annuncio per:") -> EmailMessage:
    m = EmailMessage()
    m["From"] = "Wikicasa <noreply@notifiche.wikicasa.it>"
    m["Subject"] = "1 annunci appena caricati"
    m["Date"] = "Tue, 01 Dec 2026 07:00:13 +0100"
    m.set_content(
        f"<html><body><p>{intestazione}</p><p>Centro 250k</p>"
        f"<table>{''.join(cards)}</table>{coda}</body></html>",
        subtype="html",
    )
    return m


def test_piu_annunci_non_si_mescolano():
    esito = elabora(
        _msg(
            _card(1),
            _card(2, "Villa - , Avro", "Avro", "&euro; 250.000"),
            intestazione="2 nuovi annunci per:",
        )
    )
    assert esito.errore is None
    uno, due = esito.annunci
    assert (uno.id, uno.prezzo.valore, uno.indirizzo.valore) == ("wikicasa:1", 157000, "Via Roma 3")
    assert (uno.mq.valore, uno.locali.valore, uno.bagni.valore) == (58, 2, 1)
    assert (due.id, due.prezzo.valore, due.indirizzo.valore) == ("wikicasa:2", 250000, None)
    assert (due.titolo.valore, due.comune.valore) == ("Villa - Avro", "Avro")
    assert {a.ricerca for a in esito.annunci} == {"Centro 250k"}
    assert {a.fonte for a in esito.annunci} == {Fonte.RICERCA}
    assert uno.url == "https://www.wikicasa.it/1/"


def test_i_dati_non_contengono_il_link_tracciato():
    (a,) = elabora(_msg(_card(1))).annunci
    testo = a.model_dump_json()
    assert "email.notifiche" not in testo
    assert "segreto" not in testo


def test_comune_troncato_si_legge_dalla_foto():
    (a,) = elabora(
        _msg(_card(1, "Villa - Via Po 1, Pradolfo D'Arlo", "Via Po 1, Prov ..."))
    ).annunci
    assert a.comune.valore == "Pradolfo D'Arlo"


def test_senza_testo_della_foto_si_usa_quello_visibile():
    (a,) = elabora(_msg(_card(1, alt="foto"))).annunci
    assert (a.tipologia.valore, a.comune.valore) == ("appartamento", "Arlo")
    (b,) = elabora(_msg(_card(1, alt="foto", luogo="Via Po 1, Pradolfo ..."))).annunci
    assert b.indirizzo.valore == "Via Po 1"
    assert b.comune.valore is None
    assert b.comune.stato.value == "da_verificare"


def test_senza_prezzo_e_un_errore():
    esito = elabora(_msg(_card(1, prezzo="su richiesta"), coda="<p>Fino a 200.000 &euro;</p>"))
    assert esito.annunci == []
    assert esito.errore == "card senza prezzo (immobile 1)"


def test_due_prezzi_sono_un_errore():
    esito = elabora(_msg(_card(1, prezzo="&euro; 150.000 <s>&euro; 170.000</s>")))
    assert esito.annunci == []
    assert esito.errore == "card con più prezzi (immobile 1)"


FRASE_SIMILI = (
    "<p>Pochi annunci? Ecco <b>altri {} annunci che soddisfano in parte la tua ricerca</b></p>"
)


def test_sezione_simili_non_ancora_vista():
    esito = elabora(_msg(_card(1), coda=f"<!-- SIMILAR RE !--><table>{_card(2)}</table>"))
    assert esito.annunci == []
    assert esito.errore == "sezione non ancora vista (immobile 2)"
    vuota = elabora(_msg(_card(1), coda="<!-- SIMILAR RE !--><p>Fine</p>"))
    assert [a.id for a in vuota.annunci] == ["wikicasa:1"]


def test_annuncio_nella_sezione_free_real_estate_e_della_ricerca():
    # Dal 2/12/2026 l'annuncio della ricerca può stare dentro questa sezione.
    esito = elabora(
        _msg(coda=f"<!--  FREE REAL ESTATE !--><table>{_card(1)}</table><!-- SIMILAR RE !-->")
    )
    assert esito.errore is None
    (a,) = esito.annunci
    assert (a.id, a.fonte, a.ricerca) == ("wikicasa:1", Fonte.RICERCA, "Centro 250k")


def test_simili_di_wikicasa_sono_suggerimenti():
    simili = (
        f"<!-- SIMILAR RE WIKICASA !-->{FRASE_SIMILI.format(2)}<table>{_card(2)}{_card(3)}</table>"
    )
    esito = elabora(
        _msg(
            coda=f"<!-- FREE REAL ESTATE !--><table>{_card(1)}</table>"
            f"<!-- SIMILAR RE !-->{simili}<!-- SIMILAR RE !--><p>Fine</p>"
        )
    )
    assert esito.errore is None
    assert [(a.id, a.fonte) for a in esito.annunci] == [
        ("wikicasa:1", Fonte.RICERCA),
        ("wikicasa:2", Fonte.SUGGERIMENTO),
        ("wikicasa:3", Fonte.SUGGERIMENTO),
    ]


@pytest.mark.parametrize(
    ("frase", "errore"),
    [
        ("<p>Altri annunci</p>", "sezione dei simili senza la frase 'altri N annunci'"),
        (FRASE_SIMILI.format(3), "sezione dei simili con 1 annunci invece di 3"),
    ],
)
def test_simili_senza_conferma_sono_un_errore(frase, errore):
    coda = f"<!-- SIMILAR RE WIKICASA !-->{frase}<table>{_card(2)}</table>"
    esito = elabora(_msg(_card(1), coda=coda))
    assert esito.annunci == []
    assert esito.errore == errore


def test_simili_gia_tra_i_risultati_restano_della_ricerca():
    # Un ID in due card dello stesso messaggio non si delimita: basta controllare la fonte.
    html = (
        f"<table>{_card(1)}</table><!-- SIMILAR RE WIKICASA !-->{FRASE_SIMILI.format(1)}"
        f"<table>{_card(1)}</table>"
    )
    assert _sezioni(BeautifulSoup(html, "lxml")) == {"1": Fonte.RICERCA}


@pytest.mark.parametrize(
    "msg",
    [
        _msg(_card(1, campagna="Ribassi")),
        _msg(_card(1), _card(2, campagna="Ribassi")),
        _msg(_card(1), intestazione="Un ribasso per:"),
        _msg("<tr><td><p>Conferma la registrazione</p></td></tr>"),
    ],
)
def test_tipi_non_ancora_visti_sono_errori(msg):
    esito = elabora(msg)
    assert esito.annunci == []
    assert "tipo di email non riconosciuto" in esito.errore


def test_etichetta_asta():
    (a,) = elabora(_msg(_card(1, prezzo="Asta da &euro; 77.250"))).annunci
    assert a.categoria is Categoria.ASTA
    assert a.asta.prezzo_base.valore == 77250


def test_stesso_annuncio_in_due_ricerche_un_solo_evento():
    stato = StatoDati()
    uno, due = _msg(_card(1)), _msg(_card(1))
    due.set_payload(due.get_payload().replace("Centro 250k", "Lago 200k"))
    uno["Message-ID"], due["Message-ID"] = "<a@x>", "<b@x>"
    for msg in (uno, due):
        Consolidatore(stato).elabora(elabora(msg), msg)
    assert len(stato.nuovi_eventi) == 1
    assert stato.immobili["wikicasa:1"].inserzioni[0].ricerche == ["Centro 250k", "Lago 200k"]


def test_destinazione():
    assert destinazione(_tracciato("https://www.wikicasa.it/7/?a=b")) == (
        "https://www.wikicasa.it/7/?a=b"
    )
    assert annuncio_del_link("https://www.wikicasa.it/7/") == "https://www.wikicasa.it/7/"
    for url in (
        "http://email.notifiche.wikicasa.it/c/eJxrotto",
        "http://email.notifiche.wikicasa.it/c/a",
        "https://altro.example/c/eJw",
    ):
        assert destinazione(url) is None
    for url in (
        _tracciato("https://www.wikicasa.it/?token=x"),
        _tracciato("https://www.wikicasa.it.example/7/"),
        "https://www.wikicasa.it/7abc/",
    ):
        assert annuncio_del_link(url) is None


@pytest.mark.parametrize(
    ("forma", "tipologia", "indirizzo", "comune"),
    [
        ("Appartamento - Via Roma, 10, Arlo", "appartamento", "Via Roma, 10", "Arlo"),
        ("Attico - Mansarda - Via Po, Avro", "attico - mansarda", "Via Po", "Avro"),
        ("Cosa strana - Via Po, Avro", None, "Via Po", "Avro"),
        ("Appartamento - , Marlena", "appartamento", None, "Marlena"),
        ("Appartamento - Marlena", "appartamento", None, "Marlena"),
    ],
)
def test_titolo(forma, tipologia, indirizzo, comune):
    assert scomponi_titolo(forma) == {
        "tipologia": tipologia,
        "indirizzo": indirizzo,
        "comune": comune,
    }


def test_sanificatore_toglie_i_link_tracciati():
    disattiva = _tracciato("https://www.wikicasa.it/?action=off&token=SEGRETO&emailID=9")
    originale = _msg(
        _card(1), coda=f'<!--[if mso]><a href="{disattiva}">Questa ricerca</a><![endif]-->'
    )
    assert "link di tracciamento di email.notifiche.wikicasa.it" in problemi(
        originale.get_content()
    )
    testo = sanifica_messaggio(originale).as_bytes().decode("utf-8")
    assert problemi(testo) == []
    for vietato in ("/c/eJ", "SEGRETO", "segreto", "Centro 250k"):
        assert vietato not in testo
    assert "https://www.wikicasa.it/1/?utm_campaign=Nuovi+Immobili" in testo
    assert "http://email.notifiche.wikicasa.it/redatto/link-" in testo.replace("https", "http")
