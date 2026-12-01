"""Comandi da Telegram: pulsanti 👍/👎 e comandi come ``/scarta <id>`` (D5, D15).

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
    "I comandi si leggono a ogni giro orario e l'agente li riporta in decisioni.yaml."
)
_RE_COMANDO = re.compile(r"^/(\w+)(?:@\w+)?(?:\s+(\S+))?(?:\s+(.+))?$", re.S)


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


@dataclass
class EsitoLettura:
    comandi: list[Comando] = field(default_factory=list)
    risposte: list[str] = field(default_factory=list)
    callback: list[tuple[str, str]] = field(default_factory=list)  # (id della query, testo)
    ignorati: int = 0
    ultimo_update_id: int | None = None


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
    aggiornamenti: list[dict], chat_id: str, ids: dict[str, str], ora: datetime | None = None
) -> EsitoLettura:
    """Trasforma gli aggiornamenti di ``getUpdates`` in comandi e risposte da mandare."""
    esito = EsitoLettura()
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
                esito.callback.append((q["id"], f"{immobile} → {parti[1]}"))
            else:
                esito.callback.append((q["id"], "Pulsante non riconosciuto"))
            continue

        msg = a.get("message") or {}
        if not msg:
            continue
        if str((msg.get("chat") or {}).get("id")) != chat_id:
            esito.ignorati += 1
            continue
        testo = (msg.get("text") or "").strip()
        m = _RE_COMANDO.match(testo)
        if not m:
            esito.risposte.append("Scrivi /aiuto per l'elenco dei comandi.")
            continue
        nome, arg, resto = m.group(1).lower(), m.group(2), (m.group(3) or "").strip() or None
        if nome in ("aiuto", "help", "start"):
            esito.risposte.append(AIUTO)
            continue
        if nome not in COMANDI_STATO and nome != "nota":
            esito.risposte.append(f"Comando /{nome} sconosciuto. " + "Scrivi /aiuto.")
            continue
        immobile = risolvi(arg, ids)
        if immobile is None:
            esito.risposte.append(
                f"❓ Immobile {arg or '(manca l’id)'} non trovato: /{nome} ignorato."
            )
            continue
        quando = _data(msg.get("date"))
        if nome == "nota":
            if not resto:
                esito.risposte.append("Scrivi il testo dopo l'id: /nota <id> <testo>.")
                continue
            esito.comandi.append(Comando(a["update_id"], quando, "nota", immobile, nota=resto))
            esito.risposte.append(f"📝 Nota su {immobile} registrata.")
        else:
            stato = COMANDI_STATO[nome]
            esito.comandi.append(
                Comando(a["update_id"], quando, "stato", immobile, stato=stato, nota=resto)
            )
            esito.risposte.append(f"✅ {immobile} → {stato}")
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
