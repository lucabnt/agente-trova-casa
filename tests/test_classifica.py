"""Classificatore del tipo di email, su messaggi costruiti a mano."""

import email
import email.policy
from email.message import EmailMessage

import pytest

from agente_casa.model import Portale
from agente_casa.parsers import elabora, parser_per_mittente

IMM = "noreply@notifiche.immobiliare.it"
IDE = "nonrispondere@idealista.it"
CASA = "noreply@casa.it"


def _msg(mittente: str, oggetto: str, html: str = "<html></html>") -> EmailMessage:
    m = EmailMessage()
    m["From"] = mittente
    m["Subject"] = oggetto
    m["Date"] = "Fri, 27 Nov 2026 09:00:00 +0000"
    m.set_content(html, subtype="html")
    return m


def _idealista(campagna: str, oggetto: str = "Nuovo bilocale per la tua ricerca: Ricerca B!"):
    link = f"https://www.idealista.it/immobile/1/?utm_campaign={campagna}&amp;utm_link=x"
    return _msg(IDE, oggetto, f'<a href="{link}">a</a><a href="{link}">b</a>')


def test_mittenti():
    assert parser_per_mittente(IMM).portale is Portale.IMMOBILIARE
    assert parser_per_mittente(IDE).portale is Portale.IDEALISTA
    assert parser_per_mittente(CASA).portale is Portale.CASAIT
    assert parser_per_mittente("avvisi@wikicasa.it") is None


@pytest.mark.parametrize(
    ("oggetto", "tipo", "ricerca"),
    [
        (
            " 1 nuovo annuncio per la tua ricerca istantanea ⚡️ : Ricerca A ",
            "istantanea",
            "Ricerca A",
        ),
        (" 3 nuovi annunci per la tua ricerca istantanea ⚡️ : Arlo ", "istantanea", "Arlo"),
        ("C'è una riduzione di prezzo per 1 annuncio salvato", "riduzione_preferito", None),
    ],
)
def test_immobiliare(oggetto, tipo, ricerca):
    t = parser_per_mittente(IMM).classifica(_msg(IMM, oggetto))
    assert (t.nome, t.elabora, t.ricerca) == (tipo, True, ricerca)


def test_immobiliare_sconosciuto():
    t = parser_per_mittente(IMM).classifica(_msg(IMM, "Scopri quanto vale la tua casa"))
    assert t.sconosciuto


@pytest.mark.parametrize(
    ("campagna", "tipo", "elabora"),
    [
        ("express_newAd_sale_professional", "express_nuovo", True),
        ("express_newAd_sale_particular", "express_nuovo", True),
        ("express_priceDrop_sale_professional", "express_ribasso", True),
        ("express_priceDrop_sale_particular", "express_ribasso", True),
        ("daily_oneSearch_withSugg_sale", "giornaliero", True),
        ("daily_oneSearch_full_sale", "giornaliero", True),
        ("daily_multiple_withSugg", "giornaliero", True),
        ("daily_multiple_noSugg", "giornaliero", True),
        ("daily_suggestions_multiple", "suggerimenti", False),
        ("daily_suggestions_oneSearch", "suggerimenti", False),
        ("recommender_sale", "suggerimenti", False),
        ("favorites_deactivation_withSugg_sale", "preferito_non_attivo", True),
        ("favorites_activation_withSugg_sale", "preferito_riattivato", True),
        ("favorites_priceChange_withSugg_sale", "preferito_variazione_prezzo", True),
        ("favorites_addPhoto_withSugg_sale", "preferito_nuove_foto", True),
    ],
)
def test_idealista(campagna, tipo, elabora):
    t = parser_per_mittente(IDE).classifica(_idealista(campagna))
    assert (t.nome, t.elabora, t.dettaglio) == (tipo, elabora, campagna)


def test_idealista_ricerca_dall_oggetto_su_due_righe():
    link = "https://www.idealista.it/immobile/1/?utm_campaign=express_newAd_sale_professional"
    grezzo = (
        f"From: {IDE}\nSubject: Nuovo trilocale per la tua ricerca: Ricerca\n A!\n"
        "Date: Fri, 27 Nov 2026 09:00:00 +0000\nContent-Type: text/html; charset=utf-8\n\n"
        f'<a href="{link}">a</a>\n'
    )
    msg = email.message_from_string(grezzo, policy=email.policy.default)
    t = parser_per_mittente(IDE).classifica(msg)
    assert t.ricerca == "Ricerca A"


def test_suggerimenti_danno_zero_annunci_senza_errore():
    esito = elabora(_idealista("recommender_sale"))
    assert esito.ignorata
    assert esito.annunci == []
    assert esito.errore is None


def test_avviso_di_nuovo_accesso_idealista_e_ignorato():
    # Stesso mittente degli avvisi, nessun annuncio: non è un errore da riprovare.
    link = "https://www.idealista.it/it/?utm_campaign=phishingLoginNewDevice&amp;utm_medium=email"
    esito = elabora(_msg(IDE, "Nuovo accesso", f'<p>Nuovo dispositivo</p><a href="{link}">a</a>'))
    assert esito.ignorata
    assert (esito.tipo.nome, esito.errore, esito.annunci) == ("servizio", None, [])


def test_tipo_sconosciuto_e_un_errore():
    esito = elabora(_idealista("nuovaCampagna_x"))
    assert esito.errore and "nuovaCampagna_x" in esito.errore


def test_portale_non_supportato():
    esito = elabora(_msg("avvisi@wikicasa.it", "Nuovi annunci"))
    assert esito.portale is None
    assert esito.errore == "portale non supportato (mittente @wikicasa.it)"
