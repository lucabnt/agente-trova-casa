"""Linguaggio dei criteri (``config/criteri.yaml``, ``config/criteri-aste.yaml``), D13.

I criteri li scrive l'utente; il codice li valida e li applica in modo deterministico. I campi
che una regola può usare sono quelli di ``CAMPI``: un nome sbagliato è un errore di validazione con
l'elenco dei campi ammessi, non una regola che non scatta mai.

La sezione ``morbidi`` non entra nel punteggio: sono domande per l'agente, che risponde a parole
nel dossier (D3, D7). Un morbido con ``quando`` è un segnale: il codice dice solo se è scattato,
il giudizio resta all'agente (D17).
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

CampoNome = Literal[
    # dati dell'immobile
    "categoria",
    "tipologia",
    "comune",
    "zona",
    "indirizzo",
    "inserzionista",
    "prezzo",
    "prezzo_precedente",
    "prezzo_mq",
    "mq",
    "locali",
    "camere",
    "bagni",
    "piano",
    "ascensore",
    "box",
    "classe_energetica",
    "spese_condominiali_mese",
    "numero_foto",
    "visita_virtuale",
    "testo",
    # calcolati dai dati
    "prezzo_mq_rel_zona",
    "ribasso_pct",
    "giorni_online",
    "numero_portali",
    # aste (D11)
    "prezzo_base",
    "offerta_minima",
    "offerta_minima_mq_rel_zona",
    "tentativo",
    "occupazione",
    "giorni_alla_scadenza_offerte",
]

_BASE = ConfigDict(extra="forbid")


class Condizione(BaseModel):
    """Una sola verifica su un campo: ``uguale``, ``min``, ``max``, ``in``, ``non_in``,
    ``contiene`` o ``non_contiene``."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    campo: CampoNome
    uguale: str | int | float | bool | None = None
    min: float | None = None
    max: float | None = None
    in_: list[str | int | float] | None = Field(default=None, alias="in")
    non_in: list[str | int | float] | None = None
    contiene: list[str] | None = None
    non_contiene: list[str] | None = None
    se_mancante: Literal["da_verificare", "scarta"] = "da_verificare"

    @model_validator(mode="after")
    def _un_solo_operatore(self) -> Condizione:
        usati = [
            nome
            for nome in ("uguale", "min", "max", "in_", "non_in", "contiene", "non_contiene")
            if getattr(self, nome) is not None
        ]
        if not usati:
            raise ValueError(
                "serve un operatore: uguale, min, max, in, non_in, contiene o non_contiene"
            )
        if len(usati) > 1 and set(usati) != {"min", "max"}:
            raise ValueError(f"un solo operatore per condizione, trovati: {', '.join(usati)}")
        return self


class _Regola(BaseModel):
    model_config = _BASE

    nome: str
    peso: float = Field(gt=0)


class Scala(_Regola):
    """Lineare: 0 punti a ``da``, pieni ad ``a`` (vale anche con ``da`` > ``a``)."""

    tipo: Literal["scala"]
    campo: CampoNome
    da: float
    a: float

    @model_validator(mode="after")
    def _estremi_diversi(self) -> Scala:
        if self.da == self.a:
            raise ValueError("da e a devono essere diversi")
        return self


class Soglia(_Regola):
    """Punti pieni se il valore è almeno ``min`` (o al massimo ``max``), altrimenti 0."""

    tipo: Literal["soglia"]
    campo: CampoNome
    min: float | None = None
    max: float | None = None

    @model_validator(mode="after")
    def _un_limite(self) -> Soglia:
        if (self.min is None) == (self.max is None):
            raise ValueError("indica min oppure max")
        return self


class Booleana(_Regola):
    """Punti pieni se tutte le condizioni sono vere."""

    tipo: Literal["bool"]
    condizioni: list[Condizione] = Field(min_length=1)


class Enum(_Regola):
    """Frazione dei punti (da 0 a 1) per ogni valore del campo; un valore non elencato vale 0."""

    tipo: Literal["enum"]
    campo: CampoNome
    valori: dict[str, float]

    @field_validator("valori", mode="before")
    @classmethod
    def _chiavi_testo(cls, v: Any) -> Any:
        return {str(k): val for k, val in v.items()} if isinstance(v, dict) else v

    @field_validator("valori")
    @classmethod
    def _tra_zero_e_uno(cls, v: dict[str, float]) -> dict[str, float]:
        fuori = [k for k, val in v.items() if not 0 <= val <= 1]
        if fuori:
            raise ValueError(f"i valori vanno da 0 a 1: {', '.join(fuori)}")
        return v


class ParoleChiave(_Regola):
    """Bonus e malus per le parole nel titolo e nella descrizione.

    Senza nessuna parola trovata vale metà dei punti; i bonus la alzano e i malus la abbassano,
    fino a 0 o ai punti pieni.
    """

    tipo: Literal["parole_chiave"]
    bonus: dict[str, float] = Field(default_factory=dict)
    malus: dict[str, float] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _segni(self) -> ParoleChiave:
        if not self.bonus and not self.malus:
            raise ValueError("serve almeno una parola in bonus o malus")
        if any(v <= 0 for v in self.bonus.values()):
            raise ValueError("i bonus devono essere positivi")
        if any(v >= 0 for v in self.malus.values()):
            raise ValueError("i malus devono essere negativi")
        return self


Regola = Annotated[Scala | Soglia | Booleana | Enum | ParoleChiave, Field(discriminator="tipo")]


class Soglie(BaseModel):
    """Soglie sul punteggio (0-100): usate dal riepilogo, dall'agente e dalle notifiche."""

    model_config = _BASE

    riepilogo: int = Field(default=30, ge=0, le=100)
    indagine: int = Field(default=40, ge=0, le=100)
    notifica: int = Field(default=40, ge=0, le=100)
    # Pallino davanti al punteggio negli avvisi di Telegram: 🟢 da ``verde``, 🟡 da ``giallo``,
    # ⚪ sotto. Senza valore valgono la soglia di notifica più 10 e più 5.
    verde: int | None = Field(default=None, ge=0, le=100)
    giallo: int | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="after")
    def _pallini_in_ordine(self) -> Soglie:
        verde, giallo = self.pallini()
        if giallo > verde:
            raise ValueError(f"soglie: giallo ({giallo}) supera verde ({verde})")
        return self

    def pallini(self) -> tuple[int, int]:
        """Soglie effettive (verde, giallo) dei pallini."""
        verde = self.verde if self.verde is not None else min(self.notifica + 10, 100)
        giallo = self.giallo if self.giallo is not None else min(self.notifica + 5, verde)
        return verde, giallo


class Morbido(BaseModel):
    """Domanda per l'agente: la risposta va nel dossier, non nel punteggio.

    Senza ``quando`` vale per ogni immobile. Con ``quando`` è un **segnale** (D17): il codice
    verifica le condizioni (tutte vere; un dato mancante non fa scattare il segnale) e scrive il
    nome in ``segnali`` di ``data/punteggi.json``; l'agente deve rispondere alla domanda prima di
    proporre l'immobile. Il punteggio e l'esito non cambiano.
    """

    model_config = _BASE

    nome: str
    domanda: str
    quando: list[Condizione] | None = Field(default=None, min_length=1)


class Criteri(BaseModel):
    model_config = _BASE

    versione_schema: Literal[1] = 1
    profilo: str
    obbligatori: list[Condizione] = Field(default_factory=list)
    punteggio: list[Regola] = Field(default_factory=list)
    soglie: Soglie = Field(default_factory=Soglie)
    morbidi: list[Morbido] = Field(default_factory=list)
    # Sezioni lette dall'agente e dai workflow futuri: il punteggio non le usa.
    indagine: dict[str, Any] | None = None
    notifiche: dict[str, Any] | None = None
    riepilogo: dict[str, Any] | None = None
    promemoria_scadenza_giorni: list[int] | None = None

    @model_validator(mode="after")
    def _nomi_unici(self) -> Criteri:
        nomi = [r.nome for r in self.punteggio]
        doppi = sorted({n for n in nomi if nomi.count(n) > 1})
        if doppi:
            raise ValueError(f"nomi di regola ripetuti: {', '.join(doppi)}")
        return self


class ErroreCriteri(ValueError):
    pass


_TIPI = ("scala", "soglia", "bool", "enum", "parole_chiave")


def _messaggio(e: dict) -> str:
    tipo, valore = e["type"], e.get("input")
    if tipo == "literal_error" and e["loc"][-1] == "campo":
        return f"campo {valore!r} sconosciuto; campi ammessi: {', '.join(CampoNome.__args__)}"
    if tipo == "union_tag_invalid":
        return f"tipo {e['ctx']['tag']!r} sconosciuto; tipi ammessi: {', '.join(_TIPI)}"
    if tipo == "union_tag_not_found":
        return f"manca 'tipo' ({', '.join(_TIPI)})"
    if tipo == "extra_forbidden":
        return "chiave non prevista (controlla il nome o toglila)"
    if tipo == "missing":
        return "chiave obbligatoria mancante"
    return e["msg"].removeprefix("Value error, ")


def _descrivi(errore: ValidationError) -> str:
    righe = []
    for e in errore.errors():
        # Il tipo della regola compare nel percorso (punteggio.2.enum.campo): non serve ripeterlo.
        dove = ".".join(str(p) for p in e["loc"] if p not in _TIPI) or "(radice)"
        righe.append(f"  - {dove}: {_messaggio(e)}")
    return "\n".join(righe)


def carica(percorso: Path) -> tuple[Criteri, str]:
    """Criteri validati e impronta del file (sha256, 12 caratteri)."""
    dati = percorso.read_bytes()
    try:
        contenuto = yaml.safe_load(dati.decode("utf-8"))
    except yaml.YAMLError as e:
        raise ErroreCriteri(f"{percorso}: YAML non valido: {e}") from e
    if not isinstance(contenuto, dict):
        raise ErroreCriteri(f"{percorso}: atteso un elenco di sezioni (obbligatori, punteggio…)")
    try:
        criteri = Criteri.model_validate(contenuto)
    except ValidationError as e:
        raise ErroreCriteri(f"{percorso}: criteri non validi\n{_descrivi(e)}") from e
    impronta = hashlib.sha256(dati.replace(b"\r\n", b"\n")).hexdigest()[:12]
    return criteri, impronta
