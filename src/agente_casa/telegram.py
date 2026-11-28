"""Notifiche Telegram, facoltative (D5, D14).

Si attivano solo se ``TELEGRAM_BOT_TOKEN`` e ``TELEGRAM_CHAT_ID`` sono impostati (segreti del
repository o ``.env``); altrimenti ogni comando si ferma senza errori. I messaggi vanno solo alla
chat configurata, cioè all'utente: mai ad agenzie o ad altre persone (regola 4).

- ``scegli``: gli immobili da notificare, da ``data/punteggi.json``. Un immobile si notifica una
  volta per prezzo: un ribasso o un nuovo tentativo d'asta lo fanno tornare.
- Registro in ``data/notifiche.jsonl`` (solo aggiunte): rielaborare non rimanda nulla. Al primo
  giro, quando il registro non c'è, gli immobili già sopra soglia si registrano senza inviarli e
  arriva un solo messaggio di riepilogo.
- Silenzio notturno da ``notifiche.silenzio_notturno`` di ``criteri.yaml``: i messaggi arrivano
  senza suono.
"""

from __future__ import annotations

import html
import json
import os
from dataclasses import dataclass
from datetime import datetime, time
from pathlib import Path
from typing import Any, Protocol
from zoneinfo import ZoneInfo

from agente_casa.gmail import leggi_env

API = "https://api.telegram.org"
VARIABILI = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
FUSO = ZoneInfo("Europe/Rome")
MASSIMO_PER_GIRO = 10
FILE_REGISTRO = "notifiche.jsonl"


class ErroreTelegram(Exception):
    """Errore dell'API di Telegram, con un messaggio da mostrare all'utente."""


class Post(Protocol):
    def __call__(self, url: str, *, json: dict, timeout: float) -> Any: ...


# --- configurazione e client --------------------------------------------------------------------


def configurazione(percorso_env: Path) -> dict[str, str] | None:
    """Token e chat: le variabili d'ambiente prevalgono sul ``.env``. ``None`` se manca il token."""
    da_file = leggi_env(percorso_env)
    conf = {k: os.environ.get(k) or da_file.get(k, "") for k in VARIABILI}
    return conf if conf["TELEGRAM_BOT_TOKEN"] else None


class ClientTelegram:
    def __init__(self, token: str, post: Post | None = None) -> None:
        if post is None:
            import requests

            post = requests.post
        self._token = token
        self._post = post

    def _chiama(self, metodo: str, dati: dict) -> Any:
        r = self._post(f"{API}/bot{self._token}/{metodo}", json=dati, timeout=30)
        try:
            corpo = r.json()
        except ValueError:
            corpo = {}
        if r.status_code != 200 or not corpo.get("ok"):
            # Il token non compare mai nei messaggi d'errore.
            descrizione = corpo.get("description") or f"HTTP {r.status_code}"
            if r.status_code in (401, 404):
                descrizione += " (token del bot sbagliato o revocato: controlla TELEGRAM_BOT_TOKEN)"
            raise ErroreTelegram(f"Telegram {metodo}: {descrizione}")
        return corpo["result"]

    def invia(
        self,
        chat_id: str,
        testo: str,
        pulsanti: list[tuple[str, str]] | None = None,
        silenzioso: bool = False,
    ) -> None:
        dati: dict[str, Any] = {
            "chat_id": chat_id,
            "text": testo,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
            "disable_notification": silenzioso,
        }
        if pulsanti:
            dati["reply_markup"] = {
                "inline_keyboard": [[{"text": t, "url": u}] for t, u in pulsanti]
            }
        self._chiama("sendMessage", dati)

    def chat_recenti(self) -> list[dict]:
        """Chat che hanno scritto al bot di recente (per trovare il proprio ``chat_id``)."""
        aggiornamenti = self._chiama("getUpdates", {"timeout": 0})
        chat: dict[int, dict] = {}
        for a in aggiornamenti:
            msg = a.get("message") or a.get("edited_message") or {}
            if "chat" in msg:
                chat[msg["chat"]["id"]] = msg["chat"]
        return list(chat.values())


# --- silenzio notturno --------------------------------------------------------------------------


def in_silenzio(ora: datetime, intervallo: list[str] | None) -> bool:
    """``["23:00", "07:00"]``: vero tra le 23 e le 7, ora italiana."""
    if not intervallo or len(intervallo) != 2:
        return False
    inizio, fine = (time.fromisoformat(x) for x in intervallo)
    adesso = ora.astimezone(FUSO).time()
    if inizio <= fine:
        return inizio <= adesso < fine
    return adesso >= inizio or adesso < fine


# --- scelta e testo dei messaggi ----------------------------------------------------------------


def chiave(riga: dict) -> str:
    """Un immobile si notifica una volta per prezzo."""
    return f"{riga['id']}@{riga.get('prezzo')}"


def leggi_registro(cartella: Path) -> set[str] | None:
    """Chiavi già notificate; ``None`` se il registro non esiste ancora (primo giro)."""
    percorso = cartella / FILE_REGISTRO
    if not percorso.exists():
        return None
    return {json.loads(r)["chiave"] for r in percorso.read_text(encoding="utf-8").splitlines() if r}


def registra(cartella: Path, righe: list[dict], ora: datetime, inviata: bool) -> None:
    percorso = cartella / FILE_REGISTRO
    percorso.parent.mkdir(parents=True, exist_ok=True)
    with percorso.open("a", encoding="utf-8", newline="\n") as f:
        for r in righe:
            voce = {
                "chiave": chiave(r),
                "immobile": r["id"],
                "prezzo": r.get("prezzo"),
                "punteggio": r["punteggio"],
                "inviata": inviata,
                "data": ora.isoformat(timespec="seconds"),
            }
            f.write(json.dumps(voce, ensure_ascii=False) + "\n")


def scegli(punteggi: dict, gia_notificate: set[str]) -> list[dict]:
    """Immobili sopra la soglia di notifica, non scartati e non ancora notificati a quel prezzo."""
    return [
        r
        for r in punteggi.get("immobili", [])
        if "notifica" in r.get("sopra_soglia", [])
        and r["esito"] != "scartato"
        and chiave(r) not in gia_notificate
    ]


def _euro(n: int | None) -> str:
    return f"{n:,} €".replace(",", ".") if n is not None else "prezzo ?"


@dataclass
class Messaggio:
    testo: str
    pulsanti: list[tuple[str, str]]


def messaggio(riga: dict, immobile: dict | None) -> Messaggio:
    """Testo HTML di un immobile: punteggio, dati principali, motivi e link all'annuncio."""
    e = html.escape
    titolo = riga.get("titolo") or riga["id"]
    righe = [f"<b>{riga['punteggio']}/100</b> · {e(titolo)}"]
    dati = [e(riga.get("comune") or "?"), _euro(riga.get("prezzo"))]
    if riga.get("mq"):
        dati.append(f"{riga['mq']} m²")
    righe.append(" · ".join(dati))
    precedente = (immobile or {}).get("prezzo_precedente", {}).get("valore")
    if precedente and riga.get("prezzo") and precedente > riga["prezzo"]:
        righe.append(f"📉 ribasso da {_euro(precedente)}")
    if riga.get("categoria") == "asta":
        righe.append("⚖️ asta")
    # Solo i motivi che hanno dato punti: quelli a zero non dicono perché l'immobile è interessante.
    utili = [m for m in riga.get("motivi", []) if "(+0/" not in m]
    righe.extend(f"• {e(m)}" for m in utili[:3])
    if riga.get("da_verificare"):
        righe.append(f"<i>Da verificare: {len(riga['da_verificare'])} dati</i>")
    if riga["esito"] == "da_verificare":
        righe.append("<i>Un requisito obbligatorio non si può ancora controllare.</i>")
    righe.append(f"<code>{e(riga['id'])}</code>")

    pulsanti = []
    for ins in (immobile or {}).get("inserzioni", []):
        if ins.get("online") and ins.get("url"):
            pulsanti.append((f"Apri su {ins['portale']}", ins["url"]))
    return Messaggio("\n".join(righe), pulsanti[:3])


def riepilogo_primo_giro(n: int) -> str:
    return (
        "🏠 <b>Notifiche attive.</b>\n"
        f"{n} immobili sono già sopra la soglia di notifica: non te li mando uno per uno, "
        "li trovi in <code>data/punteggi.json</code>. Da ora ricevi solo le novità."
    )


def oltre_il_massimo(n: int) -> str:
    return f"…e altri {n} immobili sopra soglia in questo giro: li trovi in data/punteggi.json."


# --- giro di notifica ---------------------------------------------------------------------------


@dataclass
class EsitoNotifiche:
    inviate: list[str]
    registrate_senza_invio: list[str]
    primo_giro: bool


def _immobile(dati: Path, id_immobile: str) -> dict | None:
    percorso = dati / "immobili" / (id_immobile.replace(":", "_") + ".json")
    if not percorso.exists():
        return None
    return json.loads(percorso.read_text(encoding="utf-8"))


def notifica(
    dati: Path,
    punteggi: dict,
    ora: datetime,
    invia: Any | None,
    silenzio_notturno: list[str] | None = None,
) -> EsitoNotifiche:
    """Manda le novità sopra soglia e le registra; ``invia=None`` per una prova senza invii.

    ``invia(testo, pulsanti, silenzioso)`` è la funzione di invio (di solito
    ``ClientTelegram.invia`` con la chat già fissata). Ogni messaggio si registra subito dopo
    l'invio: se Telegram fallisce a metà, il giro successivo riparte da quelli mancanti.
    """
    registro = leggi_registro(dati)
    primo = registro is None
    candidati = scegli(punteggi, registro or set())
    silenzioso = in_silenzio(ora, silenzio_notturno)
    esito = EsitoNotifiche(inviate=[], registrate_senza_invio=[], primo_giro=primo)
    prova = invia is None

    if primo:
        if not prova:
            invia(riepilogo_primo_giro(len(candidati)), [], silenzioso)
            registra(dati, candidati, ora, inviata=False)
            (dati / FILE_REGISTRO).touch()
        esito.registrate_senza_invio = [r["id"] for r in candidati]
        return esito

    da_inviare, resto = candidati[:MASSIMO_PER_GIRO], candidati[MASSIMO_PER_GIRO:]
    for riga in da_inviare:
        m = messaggio(riga, _immobile(dati, riga["id"]))
        if prova:
            print(m.testo + "".join(f"\n  [{t}] {u}" for t, u in m.pulsanti) + "\n")
        else:
            invia(m.testo, m.pulsanti, silenzioso)
            registra(dati, [riga], ora, inviata=True)
        esito.inviate.append(riga["id"])
    if resto:
        if not prova:
            invia(oltre_il_massimo(len(resto)), [], silenzioso)
            registra(dati, resto, ora, inviata=False)
        esito.registrate_senza_invio = [r["id"] for r in resto]
    return esito


# --- dossier e report ---------------------------------------------------------------------------


def messaggio_file(relativo: str, testo: str, link: str | None, massimo: int = 900) -> Messaggio:
    """Avviso per un dossier o un report appena scritto dall'agente.

    Il titolo è la prima intestazione; il riassunto è la sezione "In breve" se c'è, altrimenti
    l'inizio del file.
    """
    righe = testo.splitlines()
    titolo = next((r.lstrip("# ").strip() for r in righe if r.startswith("#")), relativo)
    corpo: list[str] = []
    dentro = False
    for r in righe:
        if r.startswith("## "):
            if dentro:
                break
            dentro = r[3:].strip().lower() == "in breve"
            continue
        if dentro:
            corpo.append(r)
    if not any(r.strip() for r in corpo):
        corpo = [r for r in righe if not r.startswith("# ")]
    riassunto = "\n".join(corpo).strip()
    if len(riassunto) > massimo:
        riassunto = riassunto[:massimo].rsplit(" ", 1)[0] + " …"
    icona = "📄" if relativo.startswith("dossier/") else "🗒️"
    testo_html = f"{icona} <b>{html.escape(titolo)}</b>\n{html.escape(riassunto)}"
    return Messaggio(testo_html, [("Apri su GitHub", link)] if link else [])
