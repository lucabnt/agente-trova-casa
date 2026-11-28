"""Costruttori di annunci e immobili di prova, condivisi tra i test."""

from datetime import UTC, datetime

from agente_casa.model import (
    AnnuncioGrezzo,
    Campo,
    Categoria,
    Evento,
    Fonte,
    Immobile,
    Inserzione,
    Portale,
    Provenienza,
    Stato,
)

ORA = datetime(2026, 11, 1, 15, 27, tzinfo=UTC)
_SPECIALI = ("categoria", "asta", "evento", "fonte", "ricevuto_il", "ricerca", "url")


def c(valore):
    return Campo(valore=valore, provenienza=Provenienza.EMAIL, stato=Stato.OK)


def annuncio(id_="idealista:1", **campi) -> AnnuncioGrezzo:
    """Annuncio di prova: 40 m² a Arlo, 118.000 €, salvo diversa indicazione."""
    base = {"comune": "Arlo", "mq": 40, "prezzo": 118_000}
    base.update(campi)
    speciali = {k: base.pop(k) for k in _SPECIALI if k in base}
    return AnnuncioGrezzo(
        id=id_,
        portale=Portale(id_.split(":")[0]),
        id_provvisorio=id_.split(":")[1].startswith("h-"),
        evento=speciali.pop("evento", Evento.NUOVO),
        fonte=speciali.pop("fonte", Fonte.RICERCA),
        tipo_email="prova",
        ricevuto_il=speciali.pop("ricevuto_il", ORA),
        categoria=speciali.pop("categoria", Categoria.MERCATO),
        **speciali,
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
