"""Comandi da Telegram: pulsanti 👍/👎 e comandi come ``/scarta <id>`` (D5, D15).

Per un immobile basta rispondere al suo messaggio: 👍 o 👎 (con il motivo dopo, se vuoi), un
comando senza id (``/scarta troppo buio``) o un testo qualsiasi, che diventa una nota. I pulsanti
👍/👎 copiano il comando completo (``/scarta <id>``), da incollare e inviare, e i messaggi lo
ricordano in coda. Un messaggio resta in coda su Telegram fino al giro orario; la pressione di un
pulsante classico no, una ricerca inline (``@nomebot …``) aspetta una risposta che il bot non dà,
e un link ``t.me/<bot>?text=`` su Android non scrive il testo nella chat già aperta. Si leggono
ancora i pulsanti dei messaggi mandati prima: classici (``callback_data``), link con ``?text=`` e
comandi con ``@nomebot`` davanti.

Il codice non scrive mai ``decisioni.yaml`` (regola 5). I comandi vanno in
``data/comandi.jsonl`` (solo aggiunte); l'agente, alla routine successiva, li riporta in
``decisioni.yaml``, perché ogni comando è una richiesta esplicita dell'utente. Nel frattempo
``stati_effettivi`` unisce i due file, così uno scarto ferma subito le notifiche.

Si accettano solo messaggi dalla chat dell'utente (``TELEGRAM_CHAT_ID``): gli altri si contano e si
ignorano, senza registrarne il contenuto.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import yaml

from agente_casa.telegram import FUSO, comando_del_pulsante

FILE_COMANDI = "comandi.jsonl"
FILE_STATO = "telegram.json"

STATI = ("nuovo", "interessante", "da_visitare", "contattato", "visitato", "scartato")
# Comando → stato. /interessa e /interessante sono la stessa cosa.
COMANDI_STATO = {
    "interessa": "interessante",
    "interessante": "interessante",
    "davisitare": "da_visitare",
    "da_visitare": "da_visitare",
    "contattato": "contattato",
    "visitato": "visitato",
    "scarta": "scartato",
    "scartato": "scartato",
    "nuovo": "nuovo",
}
AIUTO = (
    "<b>Comandi</b>\n"
    "/interessa &lt;id&gt; · /scarta &lt;id&gt; [motivo]\n"
    "/davisitare &lt;id&gt; · /contattato &lt;id&gt; · /visitato &lt;id&gt;\n"
    "/nota &lt;id&gt; &lt;testo&gt;\n"
    "L'id è quello in fondo alle notifiche (es. idealista:12345678). "
    "Rispondendo al messaggio di un immobile l'id non serve: 👍, 👎 [motivo], /visitato… "
    "o un testo qualsiasi, che diventa una nota. "
    "I comandi si leggono a ogni giro orario e l'agente li riporta in decisioni.yaml."
)
# ``@nomebot`` davanti è quello che inserivano i pulsanti 👍/👎 nella casella di testo.
_RE_COMANDO = re.compile(r"^(?:@\w+\s+)?/(\w+)(?:@\w+)?(?:\s+(\S+))?(?:\s+(.+))?$", re.S)
# Risposta con un'emoji: 👍 o 👎, con l'eventuale tono della pelle o selettore di variante.
EMOJI = {"👍": "interessa", "👎": "scarta"}
_MODIFICATORI = "\ufe0f\U0001f3fb\U0001f3fc\U0001f3fd\U0001f3fe\U0001f3ff"
_RE_ID = re.compile(r"\b[a-z]+:[\w-]+")


@dataclass
class Comando:
    update_id: int
    data: datetime
    tipo: str  # "stato" o "nota"
    immobile: str
    stato: str | None = None
    nota: str | None = None
    origine: str = "comando"  # "comando" o "pulsante"

    def riga(self) -> dict:
        voce = {
            "update_id": self.update_id,
            "data": self.data.isoformat(timespec="seconds"),
            "tipo": self.tipo,
            "immobile": self.immobile,
            "origine": self.origine,
        }
        if self.stato:
            voce["stato"] = self.stato
        if self.nota:
            voce["nota"] = self.nota
        return voce


ETICHETTE_STATO = {"interessante": "👍 Interessante", "scartato": "👎 Scartato"}


def etichetta_stato(stato: str) -> str:
    return ETICHETTE_STATO.get(stato, "✅ " + stato.replace("_", " ").capitalize())


def _solo_link(markup: dict | None) -> list[list[dict]]:
    """Le righe della tastiera senza i pulsanti di comando: i link agli annunci restano."""
    righe = [
        [b for b in riga if "url" in b and not comando_del_pulsante(b)]
        for riga in (markup or {}).get("inline_keyboard", [])
    ]
    return [r for r in righe if r]


def _emoji(testo: str) -> tuple[str, str | None] | None:
    """``("scarta", "troppo buio")`` per ``👎 troppo buio``; ``None`` se non inizia con 👍 o 👎."""
    for emoji, nome in EMOJI.items():
        if testo.startswith(emoji):
            return nome, testo[len(emoji) :].lstrip(_MODIFICATORI).strip() or None
    return None


def id_citato(msg: dict | None, ids: dict[str, str]) -> str | None:
    """Immobile del messaggio a cui l'utente risponde.

    Prima i pulsanti (``/scarta <id>``, anche quelli vecchi), poi il testo, dalla fine:
    negli avvisi l'id è la riga sopra l'invito a rispondere, che non ne contiene.
    """
    if not msg:
        return None
    candidati: list[str] = []
    for riga in (msg.get("reply_markup") or {}).get("inline_keyboard", []):
        for b in riga:
            comando = comando_del_pulsante(b)
            candidati.extend((comando or "").split()[1:2])
            dati = b.get("callback_data") or ""
            if dati.startswith("stato:"):
                candidati.append(dati.split(":", 2)[-1])
    candidati.extend(reversed(_RE_ID.findall(msg.get("text") or msg.get("caption") or "")))
    for c in candidati:
        if immobile := risolvi(c, ids):
            return immobile
    return None


@dataclass
class Modifica:
    """Messaggio di un pulsante premuto, da aggiornare quando il comando è registrato.

    Il testo è quello del messaggio al momento del clic, con le sue ``entities`` (grassetto,
    codice): la riga dello stato si aggiunge in fondo, così le posizioni delle entità non cambiano.
    """

    update_id: int
    chat_id: int | str
    message_id: int
    stato: str
    testo: str | None
    entita: list[dict]
    tastiera: list[list[dict]]

    def riga(self, ora: datetime) -> str:
        locale = ora.astimezone(FUSO)
        return (
            f"{etichetta_stato(self.stato)}, registrato il {locale.day}/{locale.month} "
            f"alle {locale:%H:%M}"
        )

    def testo_nuovo(self, ora: datetime) -> str | None:
        return f"{self.testo}\n\n{self.riga(ora)}" if self.testo else None


@dataclass
class EsitoLettura:
    comandi: list[Comando] = field(default_factory=list)
    risposte: list[str] = field(default_factory=list)
    callback: list[tuple[str, str]] = field(default_factory=list)  # (id della query, testo)
    ignorati: int = 0
    ultimo_update_id: int | None = None
    # Avvisi per GitHub Actions (``::warning::``) e righe informative, da stampare.
    avvisi: list[str] = field(default_factory=list)
    info: list[str] = field(default_factory=list)
    # update_id di ogni risposta e di ogni callback, nello stesso ordine.
    update_risposte: list[int] = field(default_factory=list)
    update_callback: list[int] = field(default_factory=list)
    modifiche: list[Modifica] = field(default_factory=list)

    def da_modificare(self, gia: set[int]) -> list[Modifica]:
        """Messaggi da aggiornare: uno per messaggio, con l'ultimo pulsante premuto (quello che
        vale in ``stati_effettivi``), e solo per i comandi registrati in questo giro."""
        per_messaggio: dict[tuple[str, int], Modifica] = {}
        for m in sorted(self.modifiche, key=lambda m: m.update_id):
            if m.update_id not in gia:
                per_messaggio[(str(m.chat_id), m.message_id)] = m
        return list(per_messaggio.values())

    def _risposta(self, update_id: int, testo: str) -> None:
        self.risposte.append(testo)
        self.update_risposte.append(update_id)

    def _callback(self, update_id: int, id_query: str, testo: str) -> None:
        self.callback.append((id_query, testo))
        self.update_callback.append(update_id)

    def da_rispondere(self, gia: set[int]) -> tuple[list[str], list[tuple[str, str]]]:
        """Risposte e callback, senza quelle dei comandi già in ``comandi.jsonl``.

        Un update riletto (il commit del giro prima si è perso, o ``telegram.json`` è rimasto
        indietro) non deve far arrivare all'utente la stessa conferma due volte.
        """
        risposte = [
            t for u, t in zip(self.update_risposte, self.risposte, strict=True) if u not in gia
        ]
        callback = [
            c for u, c in zip(self.update_callback, self.callback, strict=True) if u not in gia
        ]
        return risposte, callback


AVVISO_BUCO = (
    "::warning::Telegram: {n} aggiornamenti (da {da} a {a}) persi. Di solito sono pulsanti "
    "classici o ricerche inline dei messaggi vecchi, che Telegram tiene solo pochi minuti; "
    "altrimenti li ha letti un altro programma con lo stesso token del bot (un'altra copia del "
    "repository, una prova locale): toglilo da lì o rigeneralo da BotFather. Un comando scritto "
    "che non vedi confermato va ridato."
)

AVVISO_ALTRE_CHAT = (
    "::warning::Telegram: {n} messaggi o pulsanti ignorati perché arrivano da una chat diversa da "
    "TELEGRAM_CHAT_ID. Se sono tuoi, controlla il segreto TELEGRAM_CHAT_ID (agente-casa "
    "telegram-prova mostra l'id della tua chat)."
)


def controlla_continuita(
    aggiornamenti: list[dict], ultimo: int | None
) -> tuple[str | None, str | None]:
    """Buco negli ``update_id`` tra l'ultimo salvato e il primo ricevuto: ``(avviso, info)``.

    Si chiede a Telegram da ``ultimo + 1``: se il primo update è più avanti, quelli in mezzo li ha
    letti (e confermati) qualcun altro con lo stesso token. Dopo una settimana senza aggiornamenti
    Telegram può ripartire da un ``update_id`` casuale, anche più basso: non è un buco.
    """
    if ultimo is None or not aggiornamenti:
        return None, None
    primo = min(a["update_id"] for a in aggiornamenti)
    if primo > ultimo + 1:
        return AVVISO_BUCO.format(n=primo - ultimo - 1, da=ultimo + 1, a=primo - 1), None
    if primo <= ultimo:
        return None, (
            f"Telegram: il primo update_id ({primo}) non segue l'ultimo salvato ({ultimo}); "
            "succede dopo una settimana senza aggiornamenti."
        )
    return None, None


# --- ID degli immobili --------------------------------------------------------------------------


def indice_id(dati: Path) -> dict[str, str]:
    """ID di inserzione (e forma del nome file) → ID dell'immobile."""
    mappa: dict[str, str] = {}
    for p in sorted((dati / "immobili").glob("*.json")):
        imm = json.loads(p.read_text(encoding="utf-8"))
        for chiave in [imm["id"], *(i["id"] for i in imm.get("inserzioni", []))]:
            mappa.setdefault(chiave, imm["id"])
            mappa.setdefault(chiave.replace(":", "_", 1), imm["id"])
    return mappa


def risolvi(testo: str | None, ids: dict[str, str]) -> str | None:
    """``idealista:123``, ``idealista_123`` o solo ``123`` se non è ambiguo."""
    if not testo:
        return None
    t = testo.strip().strip("<>").lower()
    if t in ids:
        return ids[t]
    if t.isdigit() or re.fullmatch(r"h-[0-9a-f]+", t):
        trovati = {v for k, v in ids.items() if k.split(":", 1)[-1] == t}
        if len(trovati) == 1:
            return trovati.pop()
    return None


# --- lettura degli aggiornamenti ----------------------------------------------------------------


def _data(secondi: int | None) -> datetime:
    return datetime.fromtimestamp(secondi or 0, UTC)


def _date_pulsanti(ordinati: list[dict], ora: datetime) -> dict[int, datetime]:
    """Telegram non dice quando si preme un pulsante (``message.date`` è l'invio del messaggio).

    Vale l'ora di lettura, o quella del primo messaggio scritto dopo, se è nella stessa lettura:
    così i comandi restano in ordine e cambiare idea su un messaggio vecchio funziona.
    """
    date_pulsanti: dict[int, datetime] = {}
    limite = ora
    for a in reversed(ordinati):
        if "callback_query" in a:
            date_pulsanti[a["update_id"]] = limite
        elif (a.get("message") or {}).get("date"):
            limite = min(limite, _data(a["message"]["date"]))
    return date_pulsanti


def interpreta(
    aggiornamenti: list[dict],
    chat_id: str,
    ids: dict[str, str],
    ora: datetime | None = None,
    ultimo: int | None = None,
) -> EsitoLettura:
    """Trasforma gli aggiornamenti di ``getUpdates`` in comandi e risposte da mandare.

    ``ultimo`` è l'ultimo ``update_id`` salvato (``ultimo_update``): serve a segnalare in
    ``avvisi`` gli aggiornamenti persi (scaduti o letti da un altro programma).
    """
    esito = EsitoLettura()
    chat_id = str(chat_id).strip()
    avviso, info = controlla_continuita(aggiornamenti, ultimo)
    esito.avvisi.extend([avviso] if avviso else [])
    esito.info.extend([info] if info else [])
    ordinati = sorted(aggiornamenti, key=lambda x: x["update_id"])
    date_pulsanti = _date_pulsanti(ordinati, ora or datetime.now(UTC))
    for a in ordinati:
        esito.ultimo_update_id = a["update_id"]
        if "callback_query" in a:
            q = a["callback_query"]
            msg = q.get("message") or {}
            if str((msg.get("chat") or {}).get("id")) != chat_id:
                esito.ignorati += 1
                continue
            parti = (q.get("data") or "").split(":", 2)
            if len(parti) == 3 and parti[0] == "stato" and parti[1] in STATI:
                immobile = risolvi(parti[2], ids) or parti[2]
                esito.comandi.append(
                    Comando(
                        a["update_id"],
                        date_pulsanti[a["update_id"]],
                        "stato",
                        immobile,
                        stato=parti[1],
                        origine="pulsante",
                    )
                )
                esito._callback(a["update_id"], q["id"], f"{immobile} → {parti[1]}")
                if msg.get("message_id") is not None:
                    esito.modifiche.append(
                        Modifica(
                            a["update_id"],
                            msg["chat"]["id"],
                            msg["message_id"],
                            parti[1],
                            msg.get("text"),
                            msg.get("entities") or [],
                            _solo_link(msg.get("reply_markup")),
                        )
                    )
            else:
                esito._callback(a["update_id"], q["id"], "Pulsante non riconosciuto")
            continue

        msg = a.get("message") or {}
        if not msg:
            continue
        if str((msg.get("chat") or {}).get("id")) != chat_id:
            esito.ignorati += 1
            continue
        testo = (msg.get("text") or "").strip()
        citato = id_citato(msg.get("reply_to_message"), ids)
        emoji = _emoji(testo)
        m = _RE_COMANDO.match(testo)
        if emoji and citato:
            (nome, resto), immobile = emoji, citato
        elif m:
            nome, arg, resto = m.group(1).lower(), m.group(2), (m.group(3) or "").strip() or None
            if nome in ("aiuto", "help", "start"):
                esito._risposta(a["update_id"], AIUTO)
                continue
            if nome not in COMANDI_STATO and nome != "nota":
                esito._risposta(a["update_id"], f"Comando /{nome} sconosciuto. Scrivi /aiuto.")
                continue
            immobile = risolvi(arg, ids)
            if immobile is None and citato:
                # In risposta a un immobile l'id si può omettere: quello che segue è il testo.
                immobile, resto = citato, " ".join(p for p in (arg, resto) if p) or None
            if immobile is None:
                esito._risposta(
                    a["update_id"],
                    f"❓ Immobile {arg or '(manca l’id)'} non trovato: /{nome} ignorato.",
                )
                continue
        elif citato and testo:
            nome, immobile, resto = "nota", citato, testo
        else:
            esito._risposta(a["update_id"], "Scrivi /aiuto per l'elenco dei comandi.")
            continue
        quando = _data(msg.get("date"))
        if nome == "nota":
            if not resto:
                esito._risposta(a["update_id"], "Scrivi il testo dopo l'id: /nota <id> <testo>.")
                continue
            esito.comandi.append(Comando(a["update_id"], quando, "nota", immobile, nota=resto))
            esito._risposta(a["update_id"], f"📝 Nota su {immobile} registrata.")
        else:
            stato = COMANDI_STATO[nome]
            esito.comandi.append(
                Comando(a["update_id"], quando, "stato", immobile, stato=stato, nota=resto)
            )
            esito._risposta(a["update_id"], f"✅ {immobile} → {stato}")
            citazione = msg.get("reply_to_message") or {}
            if citato == immobile and citazione.get("message_id") is not None:
                esito.modifiche.append(
                    Modifica(
                        a["update_id"],
                        msg["chat"]["id"],
                        citazione["message_id"],
                        stato,
                        citazione.get("text"),
                        citazione.get("entities") or [],
                        _solo_link(citazione.get("reply_markup")),
                    )
                )
    if esito.ignorati:
        esito.avvisi.append(AVVISO_ALTRE_CHAT.format(n=esito.ignorati))
    return esito


# --- registro e stato ---------------------------------------------------------------------------


def leggi_comandi(dati: Path) -> list[dict]:
    percorso = dati / FILE_COMANDI
    if not percorso.exists():
        return []
    return [json.loads(r) for r in percorso.read_text(encoding="utf-8").splitlines() if r]


def registra(dati: Path, comandi: list[Comando]) -> None:
    """Aggiunge i comandi nuovi; un ``update_id`` già registrato non si ripete."""
    gia = {c["update_id"] for c in leggi_comandi(dati)}
    nuovi = [c for c in comandi if c.update_id not in gia]
    if not nuovi:
        return
    percorso = dati / FILE_COMANDI
    percorso.parent.mkdir(parents=True, exist_ok=True)
    with percorso.open("a", encoding="utf-8", newline="\n") as f:
        for c in nuovi:
            f.write(json.dumps(c.riga(), ensure_ascii=False) + "\n")


def ultimo_update(dati: Path) -> int | None:
    percorso = dati / FILE_STATO
    if not percorso.exists():
        return None
    return json.loads(percorso.read_text(encoding="utf-8")).get("ultimo_update_id")


def salva_ultimo_update(dati: Path, update_id: int) -> None:
    percorso = dati / FILE_STATO
    percorso.parent.mkdir(parents=True, exist_ok=True)
    testo = json.dumps({"ultimo_update_id": update_id}, indent=2) + "\n"
    percorso.write_text(testo, encoding="utf-8", newline="\n")


def leggi_decisioni(percorso: Path) -> dict[str, dict]:
    """Sola lettura di ``decisioni.yaml``; un file mancante o illeggibile vale vuoto."""
    if not percorso.exists():
        return {}
    try:
        contenuto = yaml.safe_load(percorso.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError:
        return {}
    immobili = contenuto.get("immobili") if isinstance(contenuto, dict) else None
    return {str(k): v for k, v in (immobili or {}).items() if isinstance(v, dict)}


def _momento(valore: Any) -> datetime | None:
    """``aggiornato_il`` come istante: una data sola vale l'inizio del giorno (UTC)."""
    if isinstance(valore, datetime):
        return valore if valore.tzinfo else valore.replace(tzinfo=UTC)
    if isinstance(valore, date):
        return datetime(valore.year, valore.month, valore.day, tzinfo=UTC)
    try:
        return _momento(datetime.fromisoformat(str(valore)))
    except ValueError:
        return None


def stati_effettivi(decisioni: dict[str, dict], comandi: list[dict]) -> dict[str, str]:
    """Stato di ogni immobile: ``decisioni.yaml``, poi i comandi successivi al suo
    ``aggiornato_il`` (quelli che l'agente non ha ancora riportato)."""
    stati = {k: str(v["stato"]) for k, v in decisioni.items() if v.get("stato")}
    for c in sorted(comandi, key=lambda c: (c["data"], c["update_id"])):
        if c.get("tipo") != "stato":
            continue
        aggiornato = _momento(decisioni.get(c["immobile"], {}).get("aggiornato_il"))
        if aggiornato is None or datetime.fromisoformat(c["data"]) > aggiornato:
            stati[c["immobile"]] = c["stato"]
    return stati
