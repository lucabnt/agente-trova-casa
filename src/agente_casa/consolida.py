"""Da annunci estratti a immobili: unione dei doppioni, storico prezzi ed eventi (D4).

Tutto è deterministico: stesse email nello stesso ordine danno sempre gli stessi dati. Un'email già
elaborata (riconosciuta dall'impronta del Message-ID) viene saltata, quindi rielaborare un archivio
non crea doppioni.

Un'email che il parser non ha saputo leggere (errore e nessun annuncio) non conta come elaborata:
resta in ``email_errori`` e si riprova a ogni giro, così un parser corretto dopo la recupera.
L'evento ``errore`` si registra una volta sola.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from email.message import Message

from agente_casa.doppioni import TOLLERANZA_PREZZO_ASTA, IndiceDoppioni
from agente_casa.model import (
    AnnuncioGrezzo,
    Campo,
    Categoria,
    DatiAsta,
    DatiImmobile,
    Evento,
    EventoRegistrato,
    Immobile,
    Inserzione,
    Provenienza,
    PuntoPrezzo,
    Stato,
    Unione,
)
from agente_casa.parsers.base import SERVIZIO, Esito, data_ricezione

# Campi copiati dall'annuncio; prezzo_precedente e variazione si ricavano dallo storico.
CAMPI_COPIATI = [
    nome
    for nome in DatiImmobile.model_fields
    if nome not in ("categoria", "asta", "prezzo_precedente", "variazione_prezzo_pct")
]


def impronta_email(msg: Message) -> str:
    """Hash del Message-ID (o di mittente, data e oggetto): identifica l'email senza conservarla."""
    mid = str(msg["Message-ID"] or "").strip()
    base = mid or f"{msg['From']}|{msg['Date']}|{msg['Subject']}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]


@dataclass
class StatoDati:
    """Stato dei dati: quello caricato da ``data/`` più le novità di questa esecuzione."""

    immobili: dict[str, Immobile] = field(default_factory=dict)
    email_elaborate: set[str] = field(default_factory=set)
    email_errori: set[str] = field(default_factory=set)
    ultimo_avviso: dict[str, datetime] = field(default_factory=dict)
    nuovi_punti: list[tuple[str, PuntoPrezzo]] = field(default_factory=list)
    nuovi_eventi: list[EventoRegistrato] = field(default_factory=list)
    modificati: set[str] = field(default_factory=set)
    conteggi: Counter = field(default_factory=Counter)


class Consolidatore:
    def __init__(self, stato: StatoDati) -> None:
        self.stato = stato
        self.indice = IndiceDoppioni()
        for imm in stato.immobili.values():
            self.indice.aggiungi(imm)

    # --- email ------------------------------------------------------------------------------

    def elabora(self, esito: Esito, msg: Message) -> bool:
        """Aggiunge gli annunci di un'email. ``False`` se l'email era già stata elaborata."""
        s = self.stato
        chiave = impronta_email(msg)
        if chiave in s.email_elaborate:
            s.conteggi["email già elaborate"] += 1
            return False
        fallita = bool(esito.errore) and not esito.annunci
        if fallita and chiave in s.email_errori:
            # Errore già registrato: si riprova al prossimo giro, senza un nuovo evento.
            s.conteggi["email già elaborate"] += 1
            s.conteggi["email con errore da riprovare"] += 1
            return False
        if fallita:
            s.email_errori.add(chiave)
        else:
            if chiave in s.email_errori:
                s.email_errori.discard(chiave)
                s.conteggi["email recuperate"] += 1
            s.email_elaborate.add(chiave)
        s.conteggi["email"] += 1
        data = data_ricezione(msg)
        # Un'email di servizio non dice che gli avvisi della fonte arrivano ancora.
        servizio = esito.tipo is not None and esito.tipo.nome == SERVIZIO
        if esito.portale is not None and not servizio:
            p = esito.portale.value
            s.ultimo_avviso[p] = max(s.ultimo_avviso.get(p, data), data)
        if esito.errore:
            self._evento(Evento.ERRORE, data, chiave, portale=esito.portale, dettaglio=esito.errore)
        for annuncio in esito.annunci:
            self._annuncio(annuncio, chiave)
        return True

    # --- annuncio ---------------------------------------------------------------------------

    def _annuncio(self, a: AnnuncioGrezzo, email: str) -> None:
        s = self.stato
        trovato = self.indice.cerca(a, s.immobili)
        if trovato is None:
            imm = self._nuovo_immobile(a)
            ins, nuova, regola = imm.inserzioni[0], True, Unione.PRIMA
            self._evento(
                Evento.NUOVO,
                a.ricevuto_il,
                email,
                imm=imm,
                ins=ins,
                prezzo=a.prezzo.valore,
                prezzo_precedente=a.prezzo_precedente.valore,
            )
        else:
            imm = s.immobili[trovato[0]]
            regola = trovato[1]
            if regola is None:
                ins = next(i for i in imm.inserzioni if i.id == a.id)
                nuova = False
            else:
                ins = self._nuova_inserzione(imm, a, regola)
                nuova = True
                self._evento(
                    Evento.NUOVA_INSERZIONE, a.ricevuto_il, email, imm=imm, ins=ins,
                    prezzo=a.prezzo.valore,
                )  # fmt: skip
        s.conteggi[f"inserzioni {regola.value if regola else 'già note'}"] += 1

        piu_recente_ins = nuova or a.ricevuto_il >= ins.ultima_vista
        prezzo_prima = imm.prezzo.valore
        self._prezzo(imm, ins, a, email, nuova, piu_recente_ins, prezzo_prima)
        self._stato_online(imm, ins, a, email, nuova, piu_recente_ins)
        self._aggiorna_inserzione(ins, a)
        self._unisci_campi(imm, a)
        self._prezzo_precedente(imm, ins, a)
        s.modificati.add(imm.id)
        self.indice.aggiungi(imm)

    def _nuovo_immobile(self, a: AnnuncioGrezzo) -> Immobile:
        dati = {nome: getattr(a, nome).model_copy(deep=True) for nome in CAMPI_COPIATI}
        imm = Immobile(
            id=a.id,
            categoria=a.categoria,
            asta=a.asta.model_copy(deep=True) if a.asta else None,
            prima_vista=a.ricevuto_il,
            ultima_vista=a.ricevuto_il,
            **dati,
        )
        self._nuova_inserzione(imm, a, Unione.PRIMA)
        self.stato.immobili[imm.id] = imm
        return imm

    def _nuova_inserzione(self, imm: Immobile, a: AnnuncioGrezzo, regola: Unione) -> Inserzione:
        ins = Inserzione(
            id=a.id,
            portale=a.portale,
            url=a.url,
            agenzia=a.agenzia.valore,
            prima_vista=a.ricevuto_il,
            ultima_vista=a.ricevuto_il,
            id_provvisorio=a.id_provvisorio,
            unita_per=regola,
        )
        imm.inserzioni.append(ins)
        return ins

    def _prezzo(self, imm, ins, a, email, nuova, piu_recente, prezzo_prima) -> None:
        prezzo = a.prezzo.valore
        if prezzo is None:
            return
        if nuova:
            self._punto(imm, ins, a, prezzo)
            # L'email dice "ribasso" su un'inserzione nuova di un immobile già noto (§10.5):
            # è un ribasso solo se l'immobile costava di più.
            if (
                ins.unita_per != Unione.PRIMA
                and prezzo_prima
                and prezzo < prezzo_prima
                and not _arrotondamento(imm, prezzo, prezzo_prima)
            ):
                tipo = Evento.NUOVO_TENTATIVO if imm.categoria == Categoria.ASTA else Evento.RIBASSO
                self._evento(
                    tipo, a.ricevuto_il, email, imm=imm, ins=ins, prezzo=prezzo,
                    prezzo_precedente=prezzo_prima,
                )  # fmt: skip
            ins.prezzo = prezzo
            return
        if prezzo == ins.prezzo or not piu_recente:
            return
        self._punto(imm, ins, a, prezzo)
        if ins.prezzo is not None and not _arrotondamento(imm, prezzo, ins.prezzo):
            if prezzo > ins.prezzo:
                tipo = Evento.VARIAZIONE_PREZZO
            elif imm.categoria == Categoria.ASTA or a.categoria == Categoria.ASTA:
                tipo = Evento.NUOVO_TENTATIVO
            else:
                tipo = Evento.RIBASSO
            self._evento(
                tipo, a.ricevuto_il, email, imm=imm, ins=ins, prezzo=prezzo,
                prezzo_precedente=ins.prezzo,
            )  # fmt: skip
        ins.prezzo = prezzo

    def _stato_online(self, imm, ins, a, email, nuova, piu_recente) -> None:
        if not piu_recente:
            return
        if a.evento == Evento.NON_ONLINE:
            if ins.online:
                ins.online = False
                self._evento(Evento.NON_ONLINE, a.ricevuto_il, email, imm=imm, ins=ins)
        elif not ins.online:
            ins.online = True
            self._evento(Evento.RIATTIVATO, a.ricevuto_il, email, imm=imm, ins=ins)
        elif a.evento == Evento.RIATTIVATO and not nuova:
            self._evento(Evento.RIATTIVATO, a.ricevuto_il, email, imm=imm, ins=ins)
        if a.evento == Evento.NUOVE_FOTO and not nuova:
            self._evento(Evento.NUOVE_FOTO, a.ricevuto_il, email, imm=imm, ins=ins)

    @staticmethod
    def _aggiorna_inserzione(ins: Inserzione, a: AnnuncioGrezzo) -> None:
        ins.prima_vista = min(ins.prima_vista, a.ricevuto_il)
        if a.ricevuto_il >= ins.ultima_vista:
            ins.ultima_vista = a.ricevuto_il
            ins.url = a.url or ins.url
            ins.agenzia = a.agenzia.valore or ins.agenzia
        if a.fonte not in ins.fonti:
            ins.fonti.append(a.fonte)
        if a.ricerca and a.ricerca not in ins.ricerche:
            ins.ricerche.append(a.ricerca)

    @staticmethod
    def _unisci_campi(imm: Immobile, a: AnnuncioGrezzo) -> None:
        """Vince il valore più recente con stato ``ok``; un valore mancante non cancella nulla."""
        piu_recente = a.ricevuto_il >= imm.ultima_vista
        _copia_campi(imm, a, CAMPI_COPIATI, piu_recente)
        if a.categoria == Categoria.ASTA:
            imm.categoria = Categoria.ASTA
        if a.asta is not None:
            if imm.asta is None:
                imm.asta = DatiAsta()
            _copia_campi(imm.asta, a.asta, list(DatiAsta.model_fields), piu_recente)
        imm.prima_vista = min(imm.prima_vista, a.ricevuto_il)
        imm.ultima_vista = max(imm.ultima_vista, a.ricevuto_il)

    def _prezzo_precedente(self, imm: Immobile, ins: Inserzione, a: AnnuncioGrezzo) -> None:
        """Prezzo precedente dallo storico dell'inserzione che ha dato il prezzo attuale."""
        if a.ricevuto_il < imm.ultima_vista or imm.prezzo.valore is None:
            return
        attuale = imm.prezzo.valore
        punti = sorted(
            (p for p in imm.storico_prezzi if p.inserzione == ins.id), key=lambda p: p.data
        )
        precedente = next((p.prezzo for p in reversed(punti) if p.prezzo != attuale), None)
        if precedente is not None:
            imm.prezzo_precedente = _campo(precedente)
            imm.variazione_prezzo_pct = _campo(round((attuale - precedente) / precedente * 100, 1))
        elif a.prezzo_precedente.stato == Stato.OK:
            imm.prezzo_precedente = a.prezzo_precedente.model_copy()
            imm.variazione_prezzo_pct = a.variazione_prezzo_pct.model_copy()

    # --- registrazioni ----------------------------------------------------------------------

    def _punto(self, imm: Immobile, ins: Inserzione, a: AnnuncioGrezzo, prezzo: int) -> None:
        punto = PuntoPrezzo(data=a.ricevuto_il, prezzo=prezzo, portale=a.portale, inserzione=ins.id)
        imm.storico_prezzi.append(punto)
        self.stato.nuovi_punti.append((imm.id, punto))

    def _evento(
        self,
        tipo: Evento,
        data: datetime,
        email: str,
        *,
        imm: Immobile | None = None,
        ins: Inserzione | None = None,
        portale=None,
        prezzo: int | None = None,
        prezzo_precedente: int | None = None,
        dettaglio: str | None = None,
    ) -> None:
        self.stato.nuovi_eventi.append(
            EventoRegistrato(
                data=data,
                tipo=tipo,
                immobile=imm.id if imm else None,
                inserzione=ins.id if ins else None,
                portale=ins.portale if ins else portale,
                prezzo=prezzo,
                prezzo_precedente=prezzo_precedente,
                email=email,
                dettaglio=dettaglio,
            )
        )
        self.stato.conteggi[f"evento {tipo.value}"] += 1


def _arrotondamento(imm: Immobile, prezzo: int, altro: int) -> bool:
    """Per un'asta, pochi euro di differenza (77.240 e 77.250) sono un refuso o un arrotondamento
    dell'agenzia, non un nuovo tentativo: il prezzo va nello storico, ma senza evento (D18)."""
    return imm.categoria == Categoria.ASTA and abs(prezzo - altro) <= altro * TOLLERANZA_PREZZO_ASTA


def _campo(valore) -> Campo:
    return Campo(valore=valore, provenienza=Provenienza.EMAIL, stato=Stato.OK)


def _copia_campi(destinazione, origine, nomi: list[str], piu_recente: bool) -> None:
    for nome in nomi:
        nuovo: Campo = getattr(origine, nome)
        if nuovo.stato != Stato.OK:
            continue
        if piu_recente or getattr(destinazione, nome).stato != Stato.OK:
            setattr(destinazione, nome, nuovo.model_copy(deep=True))
