"""Punteggio a regole degli immobili (D13): deterministico, senza LLM.

Per ogni immobile online:
1. **obbligatori**: basta una condizione non rispettata e l'esito è ``scartato``; un dato mancante
   dà ``da_verificare`` (o ``scartato`` con ``se_mancante: scarta``);
2. **punteggio**: somma pesata delle regole, da 0 a 100. Una regola su un dato mancante vale 0 e
   finisce in ``da_verificare``; ``massimo`` dice quanto varrebbe se quei dati fossero favorevoli.

La data di riferimento è l'ultima vista più recente nei dati, non l'ora di esecuzione: stessi dati e
stessi criteri danno sempre lo stesso file.
"""

from __future__ import annotations

import statistics
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from agente_casa.criteri import (
    Booleana,
    Condizione,
    Criteri,
    Enum,
    ParoleChiave,
    Regola,
    Scala,
    Soglia,
)
from agente_casa.doppioni import normalizza_comune
from agente_casa.model import Categoria, Immobile

FINESTRA_ZONA = timedelta(days=90)
MINIMO_ZONA = 8


def _semplice(testo: Any) -> str:
    t = unicodedata.normalize("NFKD", str(testo).lower())
    return "".join(c for c in t if not unicodedata.combining(c)).strip()


# --- prezzi di zona -----------------------------------------------------------------------------


def _prezzo_mq(imm: Immobile) -> int | None:
    if imm.prezzo_mq.valore:
        return imm.prezzo_mq.valore
    if imm.prezzo.valore and imm.mq.valore:
        return round(imm.prezzo.valore / imm.mq.valore)
    return None


@dataclass
class Zone:
    """Mediane del prezzo/m² di mercato per zona e per comune (ultimi 90 giorni, almeno 8)."""

    per_zona: dict[tuple[str, str], float] = field(default_factory=dict)
    per_comune: dict[str, float] = field(default_factory=dict)

    @classmethod
    def da(cls, immobili: list[Immobile], riferimento: datetime) -> Zone:
        zone: dict[tuple[str, str], list[int]] = defaultdict(list)
        comuni: dict[str, list[int]] = defaultdict(list)
        for imm in immobili:
            pmq = _prezzo_mq(imm)
            comune = normalizza_comune(imm.comune.valore)
            if (
                imm.categoria != Categoria.MERCATO
                or pmq is None
                or comune is None
                or imm.ultima_vista < riferimento - FINESTRA_ZONA
            ):
                continue
            comuni[comune].append(pmq)
            if imm.zona.valore:
                zone[(comune, _semplice(imm.zona.valore))].append(pmq)

        def mediane(gruppi):
            return {k: statistics.median(v) for k, v in gruppi.items() if len(v) >= MINIMO_ZONA}

        return cls(per_zona=mediane(zone), per_comune=mediane(comuni))

    def mediana(self, imm: Immobile) -> float | None:
        comune = normalizza_comune(imm.comune.valore)
        if comune is None:
            return None
        if imm.zona.valore:
            m = self.per_zona.get((comune, _semplice(imm.zona.valore)))
            if m is not None:
                return m
        return self.per_comune.get(comune)


# --- valori dei campi ---------------------------------------------------------------------------


def valori(imm: Immobile, zone: Zone, riferimento: datetime) -> dict[str, Any]:
    """Valore di ogni campo usabile nei criteri; ``None`` se manca."""
    asta = imm.asta
    pmq = _prezzo_mq(imm)
    mediana = zone.mediana(imm)
    prezzo, precedente = imm.prezzo.valore, imm.prezzo_precedente.valore
    testo = " ".join(t for t in (imm.titolo.valore, imm.descrizione.valore) if t)
    v: dict[str, Any] = {
        "categoria": imm.categoria.value,
        "tipologia": imm.tipologia.valore,
        "comune": imm.comune.valore,
        "zona": imm.zona.valore,
        "indirizzo": imm.indirizzo.valore,
        "inserzionista": imm.inserzionista.valore.value if imm.inserzionista.valore else None,
        "prezzo": prezzo,
        "prezzo_precedente": precedente,
        "prezzo_mq": pmq,
        "mq": imm.mq.valore,
        "locali": imm.locali.valore,
        "camere": imm.camere.valore,
        "bagni": imm.bagni.valore,
        "piano": imm.piano.valore.numero if imm.piano.valore else None,
        "ascensore": imm.ascensore.valore,
        "box": imm.box.valore,
        "classe_energetica": imm.classe_energetica.valore,
        "spese_condominiali_mese": imm.spese_condominiali_mese.valore,
        "numero_foto": imm.numero_foto.valore,
        "visita_virtuale": imm.visita_virtuale.valore,
        "testo": testo or None,
        "prezzo_mq_rel_zona": round(pmq / mediana, 3) if pmq and mediana else None,
        "ribasso_pct": (
            round((precedente - prezzo) / precedente * 100, 1)
            if prezzo and precedente and precedente > prezzo
            else 0.0
            if prezzo
            else None
        ),
        "giorni_online": (riferimento - imm.prima_vista).days,
        "numero_portali": len({i.portale for i in imm.inserzioni if i.online}),
        "prezzo_base": None,
        "offerta_minima": None,
        "offerta_minima_mq_rel_zona": None,
        "tentativo": None,
        "occupazione": None,
        "giorni_alla_scadenza_offerte": None,
    }
    if asta is not None:
        offerta, mq = asta.offerta_minima.valore, imm.mq.valore
        termine = asta.termine_offerte.valore
        v |= {
            "prezzo_base": asta.prezzo_base.valore,
            "offerta_minima": offerta,
            "offerta_minima_mq_rel_zona": (
                round(offerta / mq / mediana, 3) if offerta and mq and mediana else None
            ),
            "tentativo": asta.tentativo.valore,
            "occupazione": asta.occupazione.valore.value if asta.occupazione.valore else None,
            "giorni_alla_scadenza_offerte": (
                (termine - riferimento.date()).days if termine else None
            ),
        }
    return v


# --- condizioni e regole ------------------------------------------------------------------------


def _uguali(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b or (isinstance(a, bool) and isinstance(b, bool) and a == b)
    if isinstance(a, int | float) and isinstance(b, int | float):
        return a == b
    return _semplice(a) == _semplice(b)


def verifica(c: Condizione, valore: Any) -> bool | None:
    """``True``/``False``; ``None`` se il dato manca."""
    if valore is None:
        return None
    if c.uguale is not None:
        return _uguali(valore, c.uguale)
    if c.min is not None or c.max is not None:
        if isinstance(valore, bool) or not isinstance(valore, int | float):
            return None
        return (c.min is None or valore >= c.min) and (c.max is None or valore <= c.max)
    if c.in_ is not None:
        return any(_uguali(valore, x) for x in c.in_)
    if c.non_in is not None:
        return not any(_uguali(valore, x) for x in c.non_in)
    testo = _semplice(valore)
    if c.contiene is not None:
        return any(_semplice(p) in testo for p in c.contiene)
    assert c.non_contiene is not None
    return not any(_semplice(p) in testo for p in c.non_contiene)


def descrivi(c: Condizione) -> str:
    if c.uguale is not None:
        return f"{c.campo} = {c.uguale}"
    if c.min is not None and c.max is not None:
        return f"{c.campo} tra {c.min:g} e {c.max:g}"
    if c.min is not None:
        return f"{c.campo} ≥ {c.min:g}"
    if c.max is not None:
        return f"{c.campo} ≤ {c.max:g}"
    if c.in_ is not None:
        return f"{c.campo} in {', '.join(map(str, c.in_))}"
    if c.non_in is not None:
        return f"{c.campo} non in {', '.join(map(str, c.non_in))}"
    if c.contiene is not None:
        return f"{c.campo} contiene {' / '.join(c.contiene)}"
    return f"{c.campo} non contiene {' / '.join(c.non_contiene or [])}"


def _numero(v: Any) -> float | None:
    return None if isinstance(v, bool) or not isinstance(v, int | float) else float(v)


def frazione(regola: Regola, v: dict[str, Any]) -> tuple[float | None, str]:
    """Frazione dei punti (0-1) e spiegazione; ``None`` se mancano i dati."""
    if isinstance(regola, Scala):
        x = _numero(v[regola.campo])
        if x is None:
            return None, f"{regola.campo} mancante"
        f = (x - regola.da) / (regola.a - regola.da)
        return min(1.0, max(0.0, f)), f"{regola.campo} {x:g}"
    if isinstance(regola, Soglia):
        x = _numero(v[regola.campo])
        if x is None:
            return None, f"{regola.campo} mancante"
        ok = x >= regola.min if regola.min is not None else x <= (regola.max or 0)
        return float(ok), f"{regola.campo} {x:g}"
    if isinstance(regola, Booleana):
        esiti = [verifica(c, v[c.campo]) for c in regola.condizioni]
        mancanti = [c.campo for c, e in zip(regola.condizioni, esiti, strict=True) if e is None]
        if False in esiti:
            falsa = regola.condizioni[esiti.index(False)]
            return 0.0, f"no: {descrivi(falsa)}"
        if mancanti:
            return None, f"{', '.join(mancanti)} mancante"
        return 1.0, "sì"
    if isinstance(regola, Enum):
        x = v[regola.campo]
        if x is None:
            return None, f"{regola.campo} mancante"
        chiave = next((k for k in regola.valori if _uguali(x, k)), None)
        if chiave is None:
            return 0.0, f"{regola.campo} {x} (non elencato)"
        return regola.valori[chiave], f"{regola.campo} {x}"
    assert isinstance(regola, ParoleChiave)
    testo = v["testo"]
    if testo is None:
        return None, "testo mancante"
    t = _semplice(testo)
    trovate = {p: n for p, n in (regola.bonus | regola.malus).items() if _semplice(p) in t}
    scala = max(sum(regola.bonus.values()), -sum(regola.malus.values()))
    f = 0.5 + sum(trovate.values()) / (2 * scala)
    dettaglio = ", ".join(f"{p} ({n:+g})" for p, n in sorted(trovate.items())) or "nessuna"
    return min(1.0, max(0.0, f)), dettaglio


# --- valutazione --------------------------------------------------------------------------------


@dataclass
class Valutazione:
    id: str
    esito: str
    punteggio: int
    massimo: int
    motivi: list[str]
    da_verificare: list[str]
    scartato_da: list[str]
    segnali: list[str] = field(default_factory=list)


def valuta(imm: Immobile, criteri: Criteri, zone: Zone, riferimento: datetime) -> Valutazione:
    v = valori(imm, zone, riferimento)
    scartato_da: list[str] = []
    da_verificare: list[str] = []
    obbligatori_mancanti = False
    for c in criteri.obbligatori:
        esito = verifica(c, v[c.campo])
        if esito is False:
            scartato_da.append(descrivi(c))
        elif esito is None:
            if c.se_mancante == "scarta":
                scartato_da.append(f"{c.campo} mancante")
            else:
                obbligatori_mancanti = True
                da_verificare.append(f"obbligatorio: {descrivi(c)}")

    totale = sum(r.peso for r in criteri.punteggio)
    punti = mancanti = 0.0
    motivi: list[str] = []
    for regola in criteri.punteggio:
        f, spiegazione = frazione(regola, v)
        quota = 100 * regola.peso / totale
        if f is None:
            mancanti += quota
            da_verificare.append(f"{regola.nome}: {spiegazione}")
            continue
        punti += quota * f
        motivi.append(f"{regola.nome}: {spiegazione} (+{round(quota * f)}/{round(quota)})")

    # L'esito dipende solo dagli obbligatori: un dato mancante del punteggio pesa sul punteggio
    # (e su ``massimo``), non sull'esito.
    esito = "scartato" if scartato_da else "da_verificare" if obbligatori_mancanti else "ok"
    # Segnali (D17): domande per l'agente che scattano solo se tutte le condizioni sono vere.
    segnali = [
        f"{m.nome}: {', '.join(descrivi(c) for c in m.quando)}"
        for m in criteri.morbidi
        if m.quando and all(verifica(c, v[c.campo]) is True for c in m.quando)
    ]
    return Valutazione(
        id=imm.id,
        esito=esito,
        punteggio=round(punti),
        massimo=round(punti + mancanti),
        motivi=motivi,
        da_verificare=da_verificare,
        scartato_da=scartato_da,
        segnali=segnali,
    )


def avvisi_soglie(
    righe: list[dict], criteri: dict[Categoria, tuple[Criteri, str, str]]
) -> list[str]:
    """Avvisi sulle soglie ``indagine`` e ``notifica`` a cui non arriva nessun immobile.

    Conta gli immobili delle ricerche non scartati. ``massimo`` non basta: considera favorevoli i
    dati mancanti, quindi resta alto proprio quando mancano. Il tetto di un immobile è invece il
    punteggio che avrebbe con i soli dati presenti, tutti favorevoli: 100 meno il peso dei mancanti.
    """
    avvisi = []
    for categoria, (crit, _, percorso) in sorted(criteri.items()):
        validi = [
            r
            for r in righe
            if r["categoria"] == categoria.value
            and not r["suggerimento"]
            and r["esito"] != "scartato"
        ]
        if not validi or not crit.punteggio:
            continue
        migliore = max(r["punteggio"] for r in validi)
        tetto = max(100 - (r["massimo"] - r["punteggio"]) for r in validi)
        soglie = (("indagine", crit.soglie.indagine), ("notifica", crit.soglie.notifica))
        fuori = [f"{n} {s}" for n, s in soglie if tetto < s]
        vuote = [f"{n} {s}" for n, s in soglie if migliore < s <= tetto]
        if fuori:
            avvisi.append(
                f"{percorso}: soglie irraggiungibili con i dati presenti: {', '.join(fuori)} "
                f"(al massimo {tetto}, il migliore ha {migliore}; immobili: {len(validi)})"
            )
        if vuote:
            avvisi.append(
                f"{percorso}: nessun immobile arriva a {', '.join(vuote)} "
                f"(il migliore ha {migliore}; immobili: {len(validi)})"
            )
    return avvisi


_ORDINE_ESITO = {"ok": 0, "da_verificare": 1, "scartato": 2}


def calcola(
    immobili: dict[str, Immobile],
    criteri: dict[Categoria, tuple[Criteri, str, str]],
) -> dict:
    """Contenuto di ``data/punteggi.json``.

    ``criteri`` associa a ogni categoria (criteri, impronta, percorso del file); una categoria
    senza criteri non viene valutata.
    """
    tutti = sorted(immobili.values(), key=lambda i: i.id)
    riferimento = max((i.ultima_vista for i in tutti), default=None)
    righe = []
    if riferimento is not None:
        zone = Zone.da(tutti, riferimento)
        for imm in tutti:
            if not any(i.online for i in imm.inserzioni) or imm.categoria not in criteri:
                continue
            crit, _, _ = criteri[imm.categoria]
            val = valuta(imm, crit, zone, riferimento)
            soglie = crit.soglie
            righe.append(
                {
                    "id": imm.id,
                    "categoria": imm.categoria.value,
                    "suggerimento": imm.solo_suggerimenti,
                    "esito": val.esito,
                    "punteggio": val.punteggio,
                    "massimo": val.massimo,
                    "sopra_soglia": [
                        nome
                        for nome, s in (
                            ("riepilogo", soglie.riepilogo),
                            ("indagine", soglie.indagine),
                            ("notifica", soglie.notifica),
                        )
                        if val.esito != "scartato" and val.punteggio >= s
                    ],
                    "comune": imm.comune.valore,
                    "titolo": imm.titolo.valore,
                    "prezzo": imm.prezzo.valore,
                    "mq": imm.mq.valore,
                    "motivi": val.motivi,
                    "da_verificare": val.da_verificare,
                    "scartato_da": val.scartato_da,
                    "segnali": val.segnali,
                }
            )
    # Prima gli immobili delle ricerche salvate, poi i suggerimenti dei portali (D16).
    righe.sort(
        key=lambda r: (r["suggerimento"], _ORDINE_ESITO[r["esito"]], -r["punteggio"], r["id"])
    )
    return {
        "generato_il": riferimento.isoformat() if riferimento else None,
        "criteri": {
            cat.value: {
                "file": percorso,
                "impronta": impronta,
                "profilo": crit.profilo,
                # Per il pallino degli avvisi di Telegram (🟢 da verde, 🟡 da giallo).
                "pallini": dict(zip(("verde", "giallo"), crit.soglie.pallini(), strict=True)),
            }
            for cat, (crit, impronta, percorso) in sorted(criteri.items())
        },
        "conteggi": {
            esito: sum(1 for r in righe if r["esito"] == esito and not r["suggerimento"])
            for esito in _ORDINE_ESITO
        },
        "suggerimenti": {
            esito: sum(1 for r in righe if r["esito"] == esito and r["suggerimento"])
            for esito in _ORDINE_ESITO
        },
        "immobili": righe,
    }
