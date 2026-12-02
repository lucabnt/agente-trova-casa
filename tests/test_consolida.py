"""Consolidamento: immobili, storico prezzi, eventi e ripetibilità."""

from datetime import timedelta
from email.message import EmailMessage
from email.utils import format_datetime

from agente_casa.archivio import riga_indice
from agente_casa.consolida import Consolidatore, StatoDati
from agente_casa.model import Categoria, Evento, Fonte, Portale, Unione
from agente_casa.parsers.base import Esito
from fabbrica import ORA, annuncio

_contatore = iter(range(10_000))


def email(*annunci, ore=0, errore=None, portale=Portale.IDEALISTA):
    """Coppia (esito, messaggio) con un Message-ID nuovo a ogni chiamata."""
    msg = EmailMessage()
    msg["Message-ID"] = f"<prova-{next(_contatore)}@example.invalid>"
    msg["Date"] = format_datetime(ORA + timedelta(hours=ore))
    return Esito("prova", portale, None, list(annunci), errore), msg


def dopo(ore):
    return ORA + timedelta(hours=ore)


def consolida(*email_):
    con = Consolidatore(StatoDati())
    for esito, msg in email_:
        con.elabora(esito, msg)
    return con.stato


def tipi(stato):
    return [(e.tipo, e.immobile) for e in stato.nuovi_eventi]


def test_nuovo_immobile():
    s = consolida(email(annuncio("idealista:1", url="https://www.idealista.it/immobile/1/")))
    imm = s.immobili["idealista:1"]
    assert imm.prezzo.valore == 118_000
    assert imm.inserzioni[0].unita_per == Unione.PRIMA
    assert [p.prezzo for p in imm.storico_prezzi] == [118_000]
    assert tipi(s) == [(Evento.NUOVO, "idealista:1")]


def test_ribasso_e_prezzo_precedente_dallo_storico():
    s = consolida(
        email(annuncio("idealista:1", prezzo=136_000)),
        email(annuncio("idealista:1", prezzo=118_000, ricevuto_il=dopo(5)), ore=5),
    )
    imm = s.immobili["idealista:1"]
    assert imm.prezzo.valore == 118_000
    assert imm.prezzo_precedente.valore == 136_000
    assert imm.variazione_prezzo_pct.valore == -13.2
    assert [p.prezzo for p in imm.storico_prezzi] == [136_000, 118_000]
    assert tipi(s)[-1] == (Evento.RIBASSO, "idealista:1")
    assert s.nuovi_eventi[-1].prezzo_precedente == 136_000


def test_stessa_email_due_volte_non_cambia_nulla():
    esito, msg = email(annuncio("idealista:1"))
    con = Consolidatore(StatoDati())
    assert con.elabora(esito, msg)
    assert not con.elabora(esito, msg)
    assert len(con.stato.nuovi_eventi) == 1
    assert len(con.stato.immobili["idealista:1"].storico_prezzi) == 1


def test_stesso_annuncio_senza_cambi_aggiorna_solo_ultima_vista():
    s = consolida(
        email(annuncio("idealista:1")),
        email(annuncio("idealista:1", ricevuto_il=dopo(24)), ore=24),
    )
    imm = s.immobili["idealista:1"]
    assert imm.ultima_vista == dopo(24)
    assert len(imm.storico_prezzi) == 1
    assert len(s.nuovi_eventi) == 1


def test_caso_reale_due_portali_alla_stessa_ora():
    """Doc 10 §10.5: il ribasso arriva da Immobiliare.it e Idealista, un solo immobile."""
    s = consolida(
        email(
            annuncio(
                "immobiliare:h-0123456789abcdef",
                indirizzo="via Vecchia travata II 3",
                prezzo_precedente=136_000,
                evento=Evento.RIBASSO,
            ),
            portale=Portale.IMMOBILIARE,
        ),
        email(
            annuncio(
                "idealista:1",
                indirizzo="via Vecchia Travata 2, 3",
                prezzo_precedente=136_000,
                evento=Evento.RIBASSO,
            )
        ),
    )
    assert list(s.immobili) == ["immobiliare:h-0123456789abcdef"]
    imm = s.immobili["immobiliare:h-0123456789abcdef"]
    assert [i.unita_per for i in imm.inserzioni] == [Unione.PRIMA, Unione.TOLLERANZE]
    assert [e.tipo for e in s.nuovi_eventi] == [Evento.NUOVO, Evento.NUOVA_INSERZIONE]
    assert imm.prezzo_precedente.valore == 136_000


def test_nuova_inserzione_piu_economica_e_un_ribasso():
    s = consolida(
        email(annuncio("idealista:1", agenzia="Agenzia Lago", prezzo=120_000)),
        email(annuncio("idealista:2", agenzia="Studio Seviano", prezzo=117_000)),
    )
    assert [e.tipo for e in s.nuovi_eventi] == [
        Evento.NUOVO,
        Evento.NUOVA_INSERZIONE,
        Evento.RIBASSO,
    ]


def test_asta_con_base_ribassata_e_un_nuovo_tentativo():
    s = consolida(
        email(annuncio("idealista:1", categoria=Categoria.ASTA, prezzo=100_000)),
        email(
            annuncio("idealista:1", categoria=Categoria.ASTA, prezzo=75_000, ricevuto_il=dopo(900)),
            ore=900,
        ),
    )
    assert s.nuovi_eventi[-1].tipo == Evento.NUOVO_TENTATIVO
    assert s.immobili["idealista:1"].categoria == Categoria.ASTA


def test_non_online_e_riattivato():
    s = consolida(
        email(annuncio("idealista:1")),
        email(annuncio("idealista:1", evento=Evento.NON_ONLINE, ricevuto_il=dopo(1)), ore=1),
        email(annuncio("idealista:1", ricevuto_il=dopo(2)), ore=2),
    )
    assert [e.tipo for e in s.nuovi_eventi] == [Evento.NUOVO, Evento.NON_ONLINE, Evento.RIATTIVATO]
    assert s.immobili["idealista:1"].inserzioni[0].online


def test_email_piu_vecchia_riempie_ma_non_sovrascrive():
    s = consolida(
        email(annuncio("idealista:1", locali=3, ricevuto_il=dopo(10)), ore=10),
        email(annuncio("idealista:1", locali=2, bagni=1, prezzo=130_000), ore=0),
    )
    imm = s.immobili["idealista:1"]
    assert imm.locali.valore == 3
    assert imm.bagni.valore == 1
    assert imm.prezzo.valore == 118_000
    assert imm.prima_vista == ORA
    assert len(s.nuovi_eventi) == 1


def test_errore_registrato_senza_immobile():
    s = consolida(email(errore="nessun annuncio estratto"))
    (evento,) = s.nuovi_eventi
    assert evento.tipo == Evento.ERRORE
    assert evento.immobile is None
    assert evento.portale == Portale.IDEALISTA
    assert evento.dettaglio == "nessun annuncio estratto"


def test_fonti_e_ricerche_dell_inserzione():
    s = consolida(
        email(annuncio("idealista:1", ricerca="Ricerca B")),
        email(annuncio("idealista:1", ricerca="Ricerca A", ricevuto_il=dopo(1)), ore=1),
    )
    assert s.immobili["idealista:1"].inserzioni[0].ricerche == ["Ricerca B", "Ricerca A"]


def test_suggerimento_resta_a_parte_finche_non_arriva_da_una_ricerca():
    """Gli annunci "Raccomandazione" dei riepiloghi sono fuori dai filtri della ricerca (D16)."""
    s = consolida(email(annuncio("idealista:1", fonte=Fonte.SUGGERIMENTO)))
    imm = s.immobili["idealista:1"]
    assert imm.solo_suggerimenti and riga_indice(imm)["suggerimento"] is True

    s = consolida(
        email(annuncio("idealista:1", fonte=Fonte.SUGGERIMENTO)),
        email(annuncio("idealista:1"), ore=1),
    )
    imm = s.immobili["idealista:1"]
    assert imm.inserzioni[0].fonti == [Fonte.SUGGERIMENTO, Fonte.RICERCA]
    assert not imm.solo_suggerimenti and riga_indice(imm)["suggerimento"] is False


def test_annuncio_di_mercato_della_stessa_asta_diventa_asta():
    """Prima arriva l'annuncio senza "all'asta", poi l'asta: l'immobile diventa un'asta (D18)."""
    campi = {"comune": "Avro", "indirizzo": "via Roma 16", "prezzo": 77_250}
    s = consolida(
        email(annuncio("immobiliare:h-1", mq=83, **campi), portale=Portale.IMMOBILIARE),
        email(
            annuncio(
                "immobiliare:h-2", mq=85, categoria=Categoria.ASTA, ricevuto_il=dopo(1), **campi
            ),
            ore=1,
            portale=Portale.IMMOBILIARE,
        ),
    )
    assert list(s.immobili) == ["immobiliare:h-1"]
    imm = s.immobili["immobiliare:h-1"]
    assert imm.categoria == Categoria.ASTA
    assert [i.unita_per for i in imm.inserzioni] == [Unione.PRIMA, Unione.PREZZO_ASTA]


def test_pochi_euro_di_differenza_su_un_asta_non_sono_un_nuovo_tentativo():
    campi = {"comune": "Avro", "indirizzo": "via Roma 16", "categoria": Categoria.ASTA}
    s = consolida(
        email(annuncio("idealista:1", prezzo=77_250, **campi)),
        email(annuncio("idealista:2", prezzo=77_240, ricevuto_il=dopo(1), **campi), ore=1),
        email(annuncio("idealista:2", prezzo=77_250, ricevuto_il=dopo(2), **campi), ore=2),
    )
    assert [e.tipo for e in s.nuovi_eventi] == [Evento.NUOVO, Evento.NUOVA_INSERZIONE]
    assert [p.prezzo for p in s.immobili["idealista:1"].storico_prezzi] == [77_250, 77_240, 77_250]


def test_email_con_errore_si_riprova_e_si_recupera():
    """Un'email non letta non conta come elaborata: col parser corretto si recupera."""
    _, msg = email()
    fallita = Esito("prova", Portale.CASAIT, None, [], "tipo di email non riconosciuto")
    con = Consolidatore(StatoDati())
    assert con.elabora(fallita, msg)
    assert tipi(con.stato) == [(Evento.ERRORE, None)]
    assert con.stato.email_errori and not con.stato.email_elaborate

    # Giro dopo, parser ancora fermo: nessun nuovo evento.
    assert not con.elabora(fallita, msg)
    assert len(con.stato.nuovi_eventi) == 1

    # Parser corretto: gli annunci entrano e l'email passa tra le elaborate.
    letta = Esito("prova", Portale.CASAIT, None, [annuncio("casait:1")], None)
    assert con.elabora(letta, msg)
    assert tipi(con.stato)[-1] == (Evento.NUOVO, "casait:1")
    assert not con.stato.email_errori and con.stato.email_elaborate
    assert con.stato.conteggi["email recuperate"] == 1
    assert not con.elabora(letta, msg)
