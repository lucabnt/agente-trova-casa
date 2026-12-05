"""Sanificatore su un'email costruita a mano, con dati personali di fantasia."""

import email
import email.policy
from email.message import EmailMessage

import pytest

from agente_casa.privacy import problemi
from agente_casa.sanifica import (
    NOME_SEGNAPOSTO,
    Ricerche,
    sanifica_html,
    sanifica_messaggio,
    sostituisci_ricerche,
)

HTML = """<html><body>
<!-- saludo al usuario -->
<p>Ciao Giulia Bianchi,</p>
<div style="display:none">Giulia Bianchi, abbiamo selezionato qualcosa per te</div>
<p>Scritto per giulia.bianchi@example.com.</p>
<a href="https://www.idealista.it/immobile/123/?utm_medium=email&amp;utm_campaign=express_newAd_sale_professional&amp;utm_link=propertyNewLink&amp;utm_recipient_id=abc-123&amp;savedSearchAlertId=999">Bilocale</a>
<a href="https://clicks.immobiliare.it/f/a/AbCdEfGhIjKlMnOpQrStUv~~/AAAHahA~/XyZxYzXyZxYzXyZxYzXyZ~~">titolo</a>
<a href="https://clicks.immobiliare.it/f/a/AbCdEfGhIjKlMnOpQrStUv~~/AAAHahA~/XyZxYzXyZxYzXyZxYzXyZ~~">pulsante</a>
<a href="https://clicks.immobiliare.it/f/a/ZZZZEfGhIjKlMnOpQrStUv~~/AAAHahA~/QQQxYzXyZxYzXyZxYzXyZ~~">altro</a>
<a href="https://www.immobiliare.it/attivaRicerca.php?token=SEGRETO&amp;action=off">disattiva</a>
<img src="https://s.ekbl.net/s.gif?m=1&amp;h=2&amp;t=3&amp;c=4">
<img src="https://img4.idealista.it/blur/ALERT_COMPANY_LOGO/0/id.pro.it.offices/ca/84/13/gescom.gif">
<a href="https://www.idealista.it/utente/AbCdEfGhIjKlMnOpQrStUvWxYz/annulla">annulla</a>
<img src='https://col.idealista.it/toto?s=1&events=[{"name": "open", "data": {"src_recipient_id": "XyZ123segreto", "src_notification_id": "n-42"}}]'>
</body></html>"""


def _messaggio() -> EmailMessage:
    msg = EmailMessage(policy=email.policy.default)
    msg["From"] = "idealista <nonrispondere@idealista.it>"
    msg["To"] = "Giulia Bianchi <giulia.bianchi@example.com>"
    msg["Delivered-To"] = "giulia.bianchi@example.com"
    msg["Subject"] = "Nuovo bilocale per la tua ricerca: Arlo!"
    msg["Date"] = "Fri, 27 Nov 2026 09:00:00 +0000"
    msg["List-Unsubscribe"] = "<https://www.immobiliare.it/attivaRicerca.php?token=SEGRETO>"
    msg.set_content("Ciao Giulia Bianchi, testo semplice")
    msg.add_alternative(HTML, subtype="html")
    return msg


def _pulito() -> str:
    return sanifica_messaggio(_messaggio()).as_bytes().decode("utf-8")


def test_nessun_dato_personale():
    testo = _pulito()
    assert problemi(testo, ["Giulia Bianchi", "Bianchi"]) == []
    for vietato in ("Bianchi", "giulia.bianchi", "abc-123", "SEGRETO", "999", "XyZ123", "n-42"):
        assert vietato not in testo


def test_intestazioni_minime():
    msg = email.message_from_string(_pulito(), policy=email.policy.default)
    assert msg["From"] == "nonrispondere@idealista.it"
    # Il nome della ricerca (dice zona e budget) diventa un segnaposto.
    assert msg["Subject"] == "Nuovo bilocale per la tua ricerca: Ricerca A!"
    assert msg["To"] is None
    assert msg["List-Unsubscribe"] is None
    assert msg.get_content_type() == "text/html"


def test_conserva_cio_che_serve_al_parser():
    testo = _pulito()
    assert f"Ciao {NOME_SEGNAPOSTO}," in testo
    assert (
        "https://www.idealista.it/immobile/123/?utm_campaign=express_newAd_sale_professional"
        "&amp;utm_link=propertyNewLink" in testo
    )
    assert "id.pro.it.offices/ca/84/13/gescom.gif" in testo


def test_utm_link_senza_codice_del_suggerimento():
    sporco = (
        '<a href="https://www.idealista.it/immobile/123/?utm_campaign=favorites_activation_'
        'withSugg_sale&amp;utm_link=propertyRecommendedLink%7C3f2a9c0b1d4e4f5a8b6c7d8e9f0a1b2c">'
        "Trilocale</a>"
    )
    assert problemi(sporco) == ["codice nel parametro utm_link di un URL di www.idealista.it"]
    pulito = sanifica_html(sporco)
    assert 'utm_link=propertyRecommendedLink"' in pulito
    assert problemi(pulito) == []


def test_link_di_tracciamento_numerati():
    testo = _pulito()
    assert testo.count("https://clicks.immobiliare.it/redatto/link-1") == 2
    assert testo.count("https://clicks.immobiliare.it/redatto/link-2") == 1
    assert "AAAHahA" not in testo


@pytest.mark.parametrize(
    ("sporco", "atteso"),
    [
        ("<p>Ciao Giulia Bianchi,</p>", f"<p>Ciao {NOME_SEGNAPOSTO},</p>"),
        (
            '<td>Ciao <b style="color: #333;">Giulia</b>, <br>',
            f'<td>Ciao <b style="color: #333;">{NOME_SEGNAPOSTO}</b>, <br>',
        ),
        ("<div>Ciao Giulia Bianchi</div>", f"<div>Ciao {NOME_SEGNAPOSTO}</div>"),
    ],
)
def test_saluto_con_tag(sporco, atteso):
    assert sanifica_html(sporco) == atteso
    assert problemi(sporco) == ["nome nel saluto"]
    assert problemi(atteso) == []


def test_nome_di_battesimo_negli_indirizzi_resta():
    testo = sanifica_html("Appartamento in piazza Giulia Morenzio, Coccolina", ["Giulia Bianchi"])
    assert testo == "Appartamento in piazza Giulia Morenzio, Coccolina"


def test_problemi_rileva_i_dati_personali():
    sporco = _messaggio().as_string()
    trovati = problemi(sporco, ["Giulia"])
    assert "nome nel saluto" in trovati
    assert "indirizzo email" in trovati
    assert "dato personale dal file locale" in trovati
    assert any("intestazione non ammessa" in t for t in trovati)
    assert "link di tracciamento di clicks.immobiliare.it" in problemi(HTML)


def test_nomi_delle_ricerche_sostituiti_in_oggetto_e_corpo():
    msg = _messaggio()
    msg.replace_header("Subject", "Nuovo bilocale per la tua ricerca: Centro 250k!")
    corpo = HTML.replace("<p>Scritto", "<b>Centro\n 250k</b><p>Scritto")
    msg.get_payload()[1].set_content(corpo, subtype="html")
    ricerche = Ricerche()
    testo = sanifica_messaggio(msg, ricerche=ricerche).as_bytes().decode("utf-8")
    assert "250k" not in testo and "Centro" not in testo
    assert "per la tua ricerca: Ricerca A!" in testo and "<b>Ricerca A</b>" in testo
    # Lo stesso lotto: la stessa ricerca ha lo stesso segnaposto, una nuova il successivo.
    assert ricerche.segnaposto("centro  250K") == "Ricerca A"
    assert ricerche.segnaposto("Lago 300k") == "Ricerca B"
    assert ricerche.segnaposto("Ricerca B") == "Ricerca B"


def test_sostituisci_ricerche_con_a_capo():
    r = Ricerche()
    assert sostituisci_ricerche("x Zona\n  1 y", ["Zona 1"], r) == "x Ricerca A y"
    molte = Ricerche()
    nomi = [molte.segnaposto(f"r{i}") for i in range(28)]
    assert nomi[25:] == ["Ricerca Z", "Ricerca AA", "Ricerca AB"]
