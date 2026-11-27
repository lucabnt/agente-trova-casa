"""Report di copertura dei campi per portale (doc 09, D7 punto 5)."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from email.message import Message

from agente_casa.model import Categoria, DatiAsta, DatiImmobile
from agente_casa.parsers.base import Esito, data_ricezione

CAMPI = [
    nome for nome, info in DatiImmobile.model_fields.items() if nome not in ("categoria", "asta")
]
CAMPI_ASTA = list(DatiAsta.model_fields)
CAMPI_CHIAVE = ("prezzo", "comune", "mq")
"""Senza questi campi l'annuncio è da rivedere (D7 punto 4)."""


@dataclass
class _Portale:
    email: int = 0
    classificate: int = 0
    elaborabili: int = 0
    ignorate: int = 0
    con_annunci: int = 0
    con_errore: int = 0
    annunci: int = 0
    aste: int = 0
    tipi: Counter = field(default_factory=Counter)
    annunci_per_tipo: Counter = field(default_factory=Counter)
    campi: Counter = field(default_factory=Counter)
    campi_asta: Counter = field(default_factory=Counter)
    eventi: Counter = field(default_factory=Counter)
    fonti: Counter = field(default_factory=Counter)


@dataclass
class Problema:
    riferimento: str
    data: str
    portale: str
    tipo: str
    motivo: str


@dataclass
class Report:
    portali: dict[str, _Portale] = field(default_factory=lambda: defaultdict(_Portale))
    non_gestite: list[Problema] = field(default_factory=list)
    senza_campi_chiave: list[Problema] = field(default_factory=list)
    ignorate: list[Problema] = field(default_factory=list)
    totale: int = 0

    def aggiungi(self, esito: Esito, msg: Message) -> None:
        self.totale += 1
        nome = esito.portale.value if esito.portale else "non supportato"
        p = self.portali[nome]
        p.email += 1
        data = _data(msg)
        tipo = esito.tipo.nome if esito.tipo else "-"
        if esito.tipo and not esito.tipo.sconosciuto:
            p.classificate += 1
            p.tipi[tipo] += 1
            if esito.tipo.elabora:
                p.elaborabili += 1
            else:
                p.ignorate += 1
                self.ignorate.append(
                    Problema(esito.riferimento, data, nome, tipo, "suggerimenti: nessun annuncio")
                )
        if esito.errore:
            p.con_errore += 1
            self.non_gestite.append(Problema(esito.riferimento, data, nome, tipo, esito.errore))
        if esito.annunci:
            p.con_annunci += 1
        for a in esito.annunci:
            p.annunci += 1
            p.annunci_per_tipo[tipo] += 1
            p.eventi[a.evento.value] += 1
            p.fonti[a.fonte.value] += 1
            for c in CAMPI:
                if getattr(a, c).valore is not None:
                    p.campi[c] += 1
            if a.categoria is Categoria.ASTA and a.asta is not None:
                p.aste += 1
                for c in CAMPI_ASTA:
                    if getattr(a.asta, c).valore is not None:
                        p.campi_asta[c] += 1
            mancanti = [c for c in CAMPI_CHIAVE if getattr(a, c).valore is None]
            if mancanti:
                self.senza_campi_chiave.append(
                    Problema(
                        esito.riferimento,
                        data,
                        nome,
                        tipo,
                        f"{a.id}: mancano {', '.join(mancanti)}",
                    )
                )


def _data(msg: Message) -> str:
    try:
        return data_ricezione(msg).date().isoformat()
    except (TypeError, ValueError):
        return "?"


def _pct(n: int, tot: int) -> str:
    return f"{n / tot:.1%}" if tot else "-"


def in_markdown(r: Report, max_righe: int = 60) -> str:
    righe = [f"# Copertura dell'estrazione\n\nEmail lette: **{r.totale}**\n"]
    righe.append("## Email per portale\n")
    righe.append(
        "| Portale | Email | Classificate | Da elaborare | Ignorate (suggerimenti) "
        "| Con annunci | Con errore | Annunci |"
    )
    righe.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for nome, p in sorted(r.portali.items()):
        righe.append(
            f"| {nome} | {p.email} | {p.classificate} | {p.elaborabili} | {p.ignorate} "
            f"| {p.con_annunci} | {p.con_errore} | {p.annunci} |"
        )
    for nome, p in sorted(r.portali.items()):
        if not p.email:
            continue
        righe.append(f"\n## {nome}\n")
        righe.append("| Tipo di email | Email | Annunci |\n|---|---:|---:|")
        for tipo, n in p.tipi.most_common():
            righe.append(f"| {tipo} | {n} | {p.annunci_per_tipo[tipo]} |")
        if not p.annunci:
            continue
        righe.append(
            f"\nEventi: {_conteggi(p.eventi)} · Fonti: {_conteggi(p.fonti)} · Aste: {p.aste}\n"
        )
        righe.append(f"| Campo | Annunci con il campo | Copertura (su {p.annunci}) |")
        righe.append("|---|---:|---:|")
        for c in CAMPI:
            righe.append(f"| {c} | {p.campi[c]} | {_pct(p.campi[c], p.annunci)} |")
        if p.aste:
            righe.append(f"\n| Campo d'asta | Aste con il campo | Copertura (su {p.aste}) |")
            righe.append("|---|---:|---:|")
            for c in CAMPI_ASTA:
                righe.append(f"| {c} | {p.campi_asta[c]} | {_pct(p.campi_asta[c], p.aste)} |")
    righe.append(f"\n## Email non gestite ({len(r.non_gestite)})\n")
    righe += _tabella(r.non_gestite, max_righe) or ["Nessuna."]
    righe.append(
        f"\n## Annunci senza campi chiave ({len(r.senza_campi_chiave)})\n\n"
        f"Campi chiave: {', '.join(CAMPI_CHIAVE)}. Riepilogo per tipo e motivo:\n"
    )
    righe += _riepilogo(r.senza_campi_chiave) or ["Nessuno."]
    righe.append(f"\n## Email ignorate per scelta ({len(r.ignorate)})\n")
    righe += _riepilogo(r.ignorate) or ["Nessuna."]
    return "\n".join(righe) + "\n"


def _conteggi(c: Counter) -> str:
    return ", ".join(f"{k} {v}" for k, v in c.most_common())


def _tabella(problemi: Iterable[Problema], max_righe: int) -> list[str]:
    problemi = list(problemi)
    if not problemi:
        return []
    righe = ["| Email | Data | Portale | Tipo | Motivo |", "|---|---|---|---|---|"]
    for p in problemi[:max_righe]:
        righe.append(f"| {p.riferimento} | {p.data} | {p.portale} | {p.tipo} | {p.motivo} |")
    if len(problemi) > max_righe:
        righe.append(f"\n… e altre {len(problemi) - max_righe}.")
    return righe


def _riepilogo(problemi: Iterable[Problema]) -> list[str]:
    import re

    conta: Counter = Counter()
    esempio: dict = {}
    for p in problemi:
        motivo = re.sub(r"^[a-z]+:[\w-]+: ", "", p.motivo)
        chiave = (p.portale, p.tipo, motivo)
        conta[chiave] += 1
        esempio.setdefault(chiave, p.riferimento)
    if not conta:
        return []
    righe = ["| Portale | Tipo | Motivo | Quante | Esempio |", "|---|---|---|---:|---|"]
    for (portale, tipo, motivo), n in conta.most_common():
        righe.append(
            f"| {portale} | {tipo} | {motivo} | {n} | {esempio[(portale, tipo, motivo)]} |"
        )
    return righe
