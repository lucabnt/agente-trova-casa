"""Scelta degli esempi di test dall'archivio (doc 10 §10.6, punto 5).

Ogni email riceve l'elenco dei casi che rappresenta; poi si sceglie un campione piccolo che copre
tutti i casi, preferendo le email più recenti e quelle che coprono più casi insieme.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from email.message import Message
from pathlib import Path

from agente_casa.model import Categoria, Evento, Fonte, Inserzionista
from agente_casa.parsers import elabora
from agente_casa.parsers.base import Esito, data_ricezione, html_del_messaggio
from agente_casa.parsers.idealista import formato_caratteristiche
from agente_casa.parsers.wikicasa import annunci_in_free_real_estate
from agente_casa.sorgenti import leggi_email

# Casi richiesti, con una descrizione per il report.
CASI: dict[str, str] = {
    # comuni ai due portali (§10.6 punto 5)
    "immobiliare:nuovo": "un annuncio nuovo",
    "immobiliare:piu_annunci": "più annunci nella stessa email",
    "immobiliare:ribasso": "un ribasso",
    "immobiliare:asta": "un'asta",
    "immobiliare:senza_logo_recente": "senza logo dell'agenzia dopo l'arrivo dei loghi "
    "(il portale non indica i privati: approssimazione)",
    "immobiliare:senza_sottotitolo": "un annuncio senza sottotitolo (zona)",
    "immobiliare:logo_agenzia": "un annuncio con il logo dell'agenzia",
    "immobiliare:riduzione_preferito": "riduzione di prezzo di un annuncio salvato",
    "immobiliare:senza_mq": "caratteristiche senza m²",
    "immobiliare:locali_piu": '"5+ locali"',
    "immobiliare:prezzo_decimali": "prezzo d'asta con decimali",
    "casait:nuovo": "un annuncio nuovo (express)",
    "casait:riepilogo": "riepilogo giornaliero con annunci simili",
    "casait:piu_annunci": "più annunci nella stessa email",
    "casait:asta": "un'asta",
    "wikicasa:piu_annunci": "più annunci nella stessa email",
    "wikicasa:solo_comune": "un annuncio senza indirizzo",
    "wikicasa:titolo_troncato": "comune troncato nel testo, intero nella foto",
    "wikicasa:free_real_estate": "annuncio della ricerca nella sezione FREE REAL ESTATE",
    "wikicasa:simili": 'annunci "che soddisfano in parte la tua ricerca" (suggerimenti)',
    "idealista:nuovo": "un annuncio nuovo (express)",
    "idealista:piu_annunci": "più annunci nella stessa email",
    "idealista:ribasso": "un ribasso (express)",
    "idealista:asta": "un'asta",
    "idealista:privato": "un privato",
    # Idealista (§10.6 punto 5)
    "idealista:formato_stanze": 'caratteristiche "<m²> m² <N> stanze [<piano>]"',
    "idealista:formato_loc": 'caratteristiche "<m²> m² <N> loc."',
    "idealista:formato_cam": 'caratteristiche "<N> cam. <m²> M² …"',
    "idealista:formato_locali": 'caratteristiche "<N> locali <m²> m² …"',
    "idealista:riepilogo_novita_consiglio": 'riepilogo con "Novità" e "Consiglio"',
    "idealista:preferito_non_attivo": 'preferito "non più attivo"',
    # altri tipi e varianti viste nell'archivio
    "idealista:preferito_riattivato": "preferito di nuovo attivo",
    "idealista:preferito_variazione_prezzo": "variazione di prezzo di un preferito",
    "idealista:preferito_nuove_foto": "nuove foto di un preferito",
    "idealista:suggerimenti": "solo suggerimenti (nessun annuncio)",
    "idealista:ribasso_privato": "ribasso di un privato",
    "idealista:asta_solo_descrizione": "asta riconosciuta solo dalla descrizione (D11)",
    "idealista:prezzo_mq": "prezzo al m² nella card (da non confondere col prezzo)",
    "idealista:box_compreso": '"Box compreso"',
    "idealista:ascensore": "piano con/senza ascensore",
    "idealista:mq_decimali": "superficie con decimali (135,00 m²)",
    "idealista:box_opzionale": '"Box opz. <prezzo>"',
    "idealista:testo_doppia_codifica": "testo UTF-8 codificato due volte",
}


@dataclass(eq=False)
class Candidata:
    riferimento: str
    indice: int
    data: datetime
    portale: str
    tipo: str
    casi: set[str]
    msg: Message
    annunci: int = 0
    caso: str | None = None
    """Il caso per cui l'email è stata scelta come esempio."""

    @property
    def nome_file(self) -> str:
        caso = (self.caso or self.tipo).split(":", 1)[-1].replace("_", "-")
        return f"{self.data:%Y%m%d}-{caso}"


def casi_email(esito: Esito, msg: Message) -> set[str]:
    if esito.portale is None or esito.tipo is None or esito.errore:
        return set()
    p = esito.portale.value
    casi: set[str] = set()
    annunci = esito.annunci
    tipo = esito.tipo.nome
    if p == "immobiliare":
        if tipo == "riduzione_preferito":
            casi.add("immobiliare:riduzione_preferito")
    elif p == "casait":
        if tipo == "riepilogo":
            casi.add("casait:riepilogo")
    elif tipo in ("preferito_non_attivo", "preferito_riattivato", "preferito_variazione_prezzo",
                  "preferito_nuove_foto", "suggerimenti"):  # fmt: skip
        casi.add(f"idealista:{tipo}")
    if len(annunci) > 1:
        casi.add(f"{p}:piu_annunci")
    fonti = {a.fonte for a in annunci}
    if tipo == "giornaliero" and {Fonte.RICERCA, Fonte.SUGGERIMENTO} <= fonti:
        casi.add("idealista:riepilogo_novita_consiglio")
    for a in annunci:
        if a.evento is Evento.NUOVO and a.categoria is Categoria.MERCATO and len(annunci) == 1:
            casi.add(f"{p}:nuovo")
        if a.evento is Evento.RIBASSO:
            casi.add(f"{p}:ribasso")
            if a.inserzionista.valore is Inserzionista.PRIVATO:
                casi.add("idealista:ribasso_privato")
        if a.categoria is Categoria.ASTA:
            casi.add(f"{p}:asta")
            if not (
                {"prezzo_da", "testo_vendita_all_asta", "titolo_all_asta", "etichetta_asta"}
                & set(a.segnali_asta)
            ):
                casi.add(f"{p}:asta_solo_descrizione")
        if a.inserzionista.valore is Inserzionista.PRIVATO:
            casi.add(f"{p}:privato")
        if p == "immobiliare":
            if a.zona.valore is None:
                casi.add("immobiliare:senza_sottotitolo")
            if a.inserzionista.valore is Inserzionista.AGENZIA:
                casi.add("immobiliare:logo_agenzia")
            if a.mq.valore is None:
                casi.add("immobiliare:senza_mq")
            if a.locali.grezzo and "+" in a.locali.grezzo:
                casi.add("immobiliare:locali_piu")
            if a.prezzo.grezzo and "," in a.prezzo.grezzo:
                casi.add("immobiliare:prezzo_decimali")
        elif p == "wikicasa":
            if a.indirizzo.valore is None:
                casi.add("wikicasa:solo_comune")
        elif p == "idealista":
            formato = formato_caratteristiche(a.mq.grezzo or a.locali.grezzo or "")
            if formato:
                casi.add(f"idealista:formato_{formato.rstrip('.')}")
            if a.prezzo_mq.valore is not None:
                casi.add("idealista:prezzo_mq")
            if a.box.valore:
                casi.add("idealista:box_compreso")
            if a.ascensore.valore is not None:
                casi.add("idealista:ascensore")
            if a.mq.grezzo and ",00 m²" in a.mq.grezzo:
                casi.add("idealista:mq_decimali")
    if p == "wikicasa" and annunci:
        html = html_del_messaggio(msg)
        if "...</strong>" in html:
            casi.add("wikicasa:titolo_troncato")
        if annunci_in_free_real_estate(html):
            casi.add("wikicasa:free_real_estate")
        if Fonte.SUGGERIMENTO in fonti:
            casi.add("wikicasa:simili")
    if p == "idealista" and annunci:
        html = msg.get_body(("html",))
        testo = html.get_content() if html is not None else ""
        if "Box opz." in testo:
            casi.add("idealista:box_opzionale")
        if "â\x82¬" in testo:
            casi.add("idealista:testo_doppia_codifica")
    return casi


def candidate(archivio: Path) -> list[Candidata]:
    risultato = []
    loghi_dal: datetime | None = None
    tutte = []
    for i, (rif, msg) in enumerate(leggi_email(archivio)):
        esito = elabora(msg, rif)
        tutte.append((i, rif, msg, esito))
        if (
            esito.portale
            and esito.portale.value == "immobiliare"
            and any(a.inserzionista.valore for a in esito.annunci)
        ):
            d = data_ricezione(msg)
            loghi_dal = d if loghi_dal is None or d < loghi_dal else loghi_dal
    for i, rif, msg, esito in tutte:
        casi = casi_email(esito, msg)
        data = data_ricezione(msg)
        if (
            esito.portale is not None
            and esito.portale.value == "immobiliare"
            and loghi_dal is not None
            and data > loghi_dal
            and any(a.inserzionista.valore is None for a in esito.annunci)
        ):
            casi.add("immobiliare:senza_logo_recente")
        if esito.portale is None or esito.tipo is None:
            continue
        risultato.append(
            Candidata(
                rif, i, data, esito.portale.value, esito.tipo.nome, casi, msg, len(esito.annunci)
            )
        )
    return risultato


def scegli(candidate: Iterable[Candidata], massimo: int = 40) -> list[Candidata]:
    """Un esempio dedicato per ogni caso: l'email più piccola (meno annunci) e, a parità, la più
    recente. Lo stesso esempio può coprire più casi; ``caso`` è quello per cui è stato scelto."""
    tutte = list(candidate)
    scelte: list[Candidata] = []
    for caso in CASI:
        if len(scelte) >= massimo or any(caso in c.casi for c in scelte if c.caso == caso):
            continue
        adatte = [c for c in tutte if caso in c.casi and c not in scelte]
        if not adatte:
            continue

        def preferenza(c: Candidata, caso: str = caso) -> tuple:
            # i casi generici si mostrano meglio negli avvisi normali che nei preferiti
            fuori_tema = c.tipo.startswith("preferito") and "preferito" not in caso
            return (fuori_tema, c.annunci, -c.data.timestamp())

        migliore = min(adatte, key=preferenza)
        migliore.caso = caso
        scelte.append(migliore)
    return scelte


def casi_scoperti(scelte: Iterable[Candidata]) -> set[str]:
    coperti = set().union(*(c.casi for c in scelte)) if scelte else set()
    return set(CASI) - coperti
