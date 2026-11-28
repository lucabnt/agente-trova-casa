"""Modelli dei dati (doc 09, D4 e D11).

Convenzioni:
- ID canonico ``<portale>:<id_annuncio>``; per gli annunci senza ID nell'email si usa una chiave
  provvisoria ``<portale>:h-<hash>`` (vedi :func:`agente_casa.normalizza.chiave_provvisoria`);
- ogni campo è un :class:`Campo` con valore, provenienza, stato e testo originale;
- prezzi in euro come interi, date e orari in ISO 8601 con fuso orario.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class Portale(StrEnum):
    IMMOBILIARE = "immobiliare"
    IDEALISTA = "idealista"
    CASAIT = "casait"
    SUBITO = "subito"
    WIKICASA = "wikicasa"


class Provenienza(StrEnum):
    EMAIL = "email"
    PAGINA = "pagina"
    AGENTE = "agente"


class Stato(StrEnum):
    OK = "ok"
    DA_VERIFICARE = "da_verificare"


class Evento(StrEnum):
    NUOVO = "nuovo"
    RIBASSO = "ribasso"
    VARIAZIONE_PREZZO = "variazione_prezzo"
    NON_ONLINE = "non_online"
    RIATTIVATO = "riattivato"
    NUOVE_FOTO = "nuove_foto"
    NUOVA_INSERZIONE = "nuova_inserzione"
    """Un immobile già noto compare su un altro portale o con un'altra agenzia."""
    NUOVO_TENTATIVO = "nuovo_tentativo"
    """Un'asta già nota torna con la base ribassata (D11)."""
    ERRORE = "errore"
    """Email non gestita dal parser (D7 punto 4)."""


class Unione(StrEnum):
    """Regola con cui un'inserzione è stata attribuita all'immobile (doppioni)."""

    PRIMA = "prima"
    """Prima inserzione: ha creato l'immobile."""
    ASTA = "asta"
    """Stessi tribunale, procedura e lotto (D11)."""
    PREZZO_ASTA = "prezzo_asta"
    """Asta (almeno una delle due) nello stesso comune e indirizzo, con lo stesso prezzo non tondo
    entro lo 0,02%; m², locali, piano e portale non contano (D18)."""
    TOLLERANZE = "tolleranze"
    """Stesso comune e categoria, m² ±3, prezzo ±3%, piano e indirizzo compatibili."""


class Fonte(StrEnum):
    RICERCA = "ricerca"
    """L'annuncio rispetta i filtri di una ricerca salvata."""
    SUGGERIMENTO = "suggerimento"
    """Annuncio consigliato dal portale, fuori dai filtri della ricerca."""
    PREFERITO = "preferito"
    """Annuncio salvato tra i preferiti sul portale."""


class Categoria(StrEnum):
    MERCATO = "mercato"
    ASTA = "asta"


class Inserzionista(StrEnum):
    AGENZIA = "agenzia"
    PRIVATO = "privato"


class Occupazione(StrEnum):
    LIBERO = "libero"
    OCCUPATO = "occupato"


_ID_PATTERN = r"^(immobiliare|idealista|casait|subito|wikicasa):[A-Za-z0-9_-]+$"


class Campo[T](BaseModel):
    """Un dato con la sua provenienza.

    Un campo senza valore ha ``stato = da_verificare``: il dato manca nella fonte e va
    cercato altrove (pagina dell'annuncio, agenzia). ``grezzo`` conserva il testo da cui è stato
    letto il valore.
    """

    model_config = ConfigDict(extra="forbid")

    valore: T | None = None
    provenienza: Provenienza | None = None
    stato: Stato = Stato.DA_VERIFICARE
    grezzo: str | None = None


class Piano(BaseModel):
    """Piano dell'immobile: ``numero`` per confronti, ``etichetta`` per il valore originale.

    terra e rialzato = 0, seminterrato e interrato = -1.
    """

    model_config = ConfigDict(extra="forbid")

    numero: int
    etichetta: str


class DatiAsta(BaseModel):
    """Dati specifici delle aste (D11).

    Quasi tutti arrivano dall'avviso di vendita o dalla perizia, non dall'email.
    """

    model_config = ConfigDict(extra="forbid")

    prezzo_base: Campo[int] = Field(default_factory=Campo)
    offerta_minima: Campo[int] = Field(default_factory=Campo)
    data_asta: Campo[date] = Field(default_factory=Campo)
    termine_offerte: Campo[date] = Field(default_factory=Campo)
    tribunale: Campo[str] = Field(default_factory=Campo)
    procedura: Campo[str] = Field(default_factory=Campo)
    lotto: Campo[str] = Field(default_factory=Campo)
    occupazione: Campo[Occupazione] = Field(default_factory=Campo)
    tentativo: Campo[int] = Field(default_factory=Campo)
    link_avviso: Campo[str] = Field(default_factory=Campo)
    link_perizia: Campo[str] = Field(default_factory=Campo)


class DatiImmobile(BaseModel):
    """Campi descrittivi comuni ad annunci e immobili."""

    model_config = ConfigDict(extra="forbid")

    categoria: Categoria = Categoria.MERCATO
    titolo: Campo[str] = Field(default_factory=Campo)
    tipologia: Campo[str] = Field(default_factory=Campo)
    indirizzo: Campo[str] = Field(default_factory=Campo)
    comune: Campo[str] = Field(default_factory=Campo)
    zona: Campo[str] = Field(default_factory=Campo)
    prezzo: Campo[int] = Field(default_factory=Campo)
    prezzo_precedente: Campo[int] = Field(default_factory=Campo)
    variazione_prezzo_pct: Campo[float] = Field(default_factory=Campo)
    prezzo_mq: Campo[int] = Field(default_factory=Campo)
    mq: Campo[int] = Field(default_factory=Campo)
    locali: Campo[int] = Field(default_factory=Campo)
    camere: Campo[int] = Field(default_factory=Campo)
    bagni: Campo[int] = Field(default_factory=Campo)
    piano: Campo[Piano] = Field(default_factory=Campo)
    ascensore: Campo[bool] = Field(default_factory=Campo)
    box: Campo[bool] = Field(default_factory=Campo)
    descrizione: Campo[str] = Field(default_factory=Campo)
    numero_foto: Campo[int] = Field(default_factory=Campo)
    visita_virtuale: Campo[bool] = Field(default_factory=Campo)
    inserzionista: Campo[Inserzionista] = Field(default_factory=Campo)
    agenzia: Campo[str] = Field(default_factory=Campo)
    classe_energetica: Campo[str] = Field(default_factory=Campo)
    spese_condominiali_mese: Campo[int] = Field(default_factory=Campo)
    asta: DatiAsta | None = None


class AnnuncioGrezzo(DatiImmobile):
    """Un annuncio così come arriva da una singola email di avviso."""

    id: str = Field(pattern=_ID_PATTERN, description="ID canonico <portale>:<id>")
    portale: Portale
    id_provvisorio: bool = Field(
        description="True se l'email non contiene l'ID del portale e l'ID è un hash provvisorio"
    )
    url: str | None = Field(
        default=None, description="link canonico, senza parametri di tracciamento"
    )
    evento: Evento
    fonte: Fonte
    segnali_asta: list[str] = Field(default_factory=list)
    tipo_email: str
    ricerca: str | None = Field(default=None, description="nome della ricerca salvata sul portale")
    ricevuto_il: AwareDatetime


class Inserzione(BaseModel):
    """Un link su un portale che pubblica l'immobile."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=_ID_PATTERN)
    portale: Portale
    url: str | None = None
    agenzia: str | None = None
    prezzo: int | None = None
    prima_vista: AwareDatetime
    ultima_vista: AwareDatetime
    online: bool = True
    id_provvisorio: bool = False
    unita_per: Unione = Unione.PRIMA
    fonti: list[Fonte] = Field(default_factory=list)
    ricerche: list[str] = Field(default_factory=list)


class PuntoPrezzo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: AwareDatetime
    prezzo: int
    portale: Portale
    inserzione: str = Field(pattern=_ID_PATTERN)


class Immobile(DatiImmobile):
    """Un immobile fisico, risultato dell'unione delle inserzioni (data/immobili/<id>.json)."""

    id: str = Field(pattern=_ID_PATTERN, description="ID canonico della prima inserzione")
    inserzioni: list[Inserzione] = Field(default_factory=list)
    storico_prezzi: list[PuntoPrezzo] = Field(default_factory=list)
    prima_vista: AwareDatetime
    ultima_vista: AwareDatetime

    @property
    def solo_suggerimenti(self) -> bool:
        """True se il portale ha proposto l'immobile solo come suggerimento, fuori dai filtri delle
        ricerche salvate ("Raccomandazione", "Consiglio"), e mai come novità di una ricerca o come
        preferito (D16). Basta un'inserzione dalla ricerca perché l'immobile ne faccia parte."""
        fonti = {f for i in self.inserzioni for f in i.fonti}
        return bool(fonti) and fonti <= {Fonte.SUGGERIMENTO}


class EventoRegistrato(BaseModel):
    """Una riga di ``data/eventi/AAAA-MM/AAAA-MM-GG.jsonl``."""

    model_config = ConfigDict(extra="forbid")

    data: AwareDatetime
    tipo: Evento
    immobile: str | None = Field(default=None, pattern=_ID_PATTERN)
    inserzione: str | None = Field(default=None, pattern=_ID_PATTERN)
    portale: Portale | None = None
    prezzo: int | None = None
    prezzo_precedente: int | None = None
    email: str = Field(description="impronta dell'email (hash del Message-ID), non l'email")
    dettaglio: str | None = None


MODELLI_ESPORTATI: dict[str, type[BaseModel]] = {
    "annuncio_grezzo": AnnuncioGrezzo,
    "immobile": Immobile,
    "evento": EventoRegistrato,
}
