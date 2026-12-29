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
- Categorie riconoscibili dalla prima riga: icona, etichetta e un hashtag (``#avviso``,
  ``#dossier``, ``#report``, ``#sistema``) che in Telegram filtra la chat con un tocco. Suonano
  solo avvisi e dossier; report e messaggi di servizio arrivano in silenzio.
"""

from __future__ import annotations

import html
import json
import os
import re
import time as orologio
from dataclasses import dataclass, field
from datetime import datetime, time
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from agente_casa.gmail import leggi_env

API = "https://api.telegram.org"
VARIABILI = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
FUSO = ZoneInfo("Europe/Rome")
MASSIMO_PER_GIRO = 10
FILE_REGISTRO = "notifiche.jsonl"
# Secondi di attesa prima di ogni nuovo tentativo (timeout, errori di rete, 429 e 5xx).
ATTESE = (5, 15, 45)
ATTESA_MASSIMA = 60  # tetto al retry_after che Telegram chiede con un 429
DA_RIPROVARE = {429, 500, 502, 503, 504}
_attendi = orologio.sleep

# Hashtag delle categorie: toccandone uno, Telegram mostra solo i messaggi di quella categoria.
AVVISO, DOSSIER, REPORT, SISTEMA = "#avviso", "#dossier", "#report", "#sistema"


class ErroreTelegram(Exception):
    """Errore dell'API di Telegram, con un messaggio da mostrare all'utente."""


class Post(Protocol):
    def __call__(self, url: str, *, json: dict, timeout: float) -> Any: ...


def comando_del_pulsante(pulsante: dict) -> str | None:
    """Il comando di un pulsante 👍/👎, di qualunque tipo: ``copy_text`` (attuali), link
    ``t.me/<bot>?text=`` o ricerca inline (messaggi vecchi). ``None`` per un link a un annuncio."""
    if copia := (pulsante.get("copy_text") or {}).get("text"):
        return copia
    if inline := pulsante.get("switch_inline_query_current_chat"):
        return inline
    parti = urlsplit(pulsante.get("url") or "")
    if parti.netloc == "t.me":
        return (parse_qs(parti.query).get("text") or [None])[0]
    return None


# --- configurazione e client --------------------------------------------------------------------


def configurazione(percorso_env: Path) -> dict[str, str] | None:
    """Token e chat: le variabili d'ambiente prevalgono sul ``.env``. ``None`` se manca il token.

    Gli spazi e gli a-capo ai bordi si tolgono: un segreto di GitHub incollato con l'a-capo finale
    funziona per inviare (Telegram lo accetta) ma non corrisponde alla chat dei pulsanti premuti.
    """
    da_file = leggi_env(percorso_env)
    conf = {k: (os.environ.get(k) or da_file.get(k, "")).strip() for k in VARIABILI}
    return conf if conf["TELEGRAM_BOT_TOKEN"] else None


class ClientTelegram:
    def __init__(self, token: str, post: Post | None = None) -> None:
        if post is None:
            import requests

            post = requests.post
        self._token = token
        self._post = post

    def _chiama(self, metodo: str, dati: dict, attese: tuple[int, ...] = ATTESE) -> Any:
        """Chiama l'API e riprova dopo errori di rete, 429 e 5xx, con attese crescenti.

        Se la rete cade dopo l'invio ma prima della risposta, il nuovo tentativo può mandare un
        messaggio doppio: è raro, e meglio di una notifica persa.
        """
        import requests

        for attesa in (*attese, None):
            try:
                r = self._post(f"{API}/bot{self._token}/{metodo}", json=dati, timeout=30)
            except requests.RequestException as e:
                if attesa is None:
                    # Solo il tipo, e senza l'errore originale: l'URL che cita contiene il token.
                    raise ErroreTelegram(
                        f"Telegram {metodo}: errore di rete ({type(e).__name__})"
                    ) from None
                _attendi(attesa)
                continue
            try:
                corpo = r.json()
            except ValueError:
                corpo = {}
            if r.status_code not in DA_RIPROVARE or attesa is None:
                break
            richiesta = (corpo.get("parameters") or {}).get("retry_after") or 0
            _attendi(min(max(attesa, richiesta), ATTESA_MASSIMA))
        if r.status_code != 200 or not corpo.get("ok"):
            # Il token non compare mai nei messaggi d'errore.
            descrizione = corpo.get("description") or f"HTTP {r.status_code}"
            if r.status_code in (401, 404):
                descrizione += " (token del bot sbagliato o revocato: controlla TELEGRAM_BOT_TOKEN)"
            # Telegram può ripetere il link di un pulsante: quelli delle email sono personali.
            descrizione = re.sub(r"https?://[^\s'\"]+", "<link>", descrizione)
            raise ErroreTelegram(f"Telegram {metodo}: {descrizione}")
        return corpo["result"]

    def invia(
        self,
        chat_id: str,
        testo: str,
        pulsanti: list[tuple[str, str]] | None = None,
        silenzioso: bool = False,
        azioni: list[tuple[str, str]] | None = None,
    ) -> None:
        """``pulsanti``: link, uno per riga; ``azioni``: pulsanti di comando sulla prima riga.

        Un pulsante di comando copia il comando (``copy_text``): lo incolli nella chat e lo
        invii. Un messaggio resta in coda su Telegram fino al giro successivo; la pressione di un
        pulsante classico scade dopo pochi minuti, una ricerca inline (``@nomebot …``) aspetta
        una risposta che il bot, letto una volta all'ora, non dà, e un link
        ``t.me/<bot>?text=`` su Android non scrive il testo nella chat già aperta (D15).
        """
        dati: dict[str, Any] = {
            "chat_id": chat_id,
            "text": testo,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
            "disable_notification": silenzioso,
        }
        righe = []
        if azioni:
            righe.append([{"text": t, "copy_text": {"text": c}} for t, c in azioni])
        righe.extend([{"text": t, "url": u}] for t, u in pulsanti or [])
        if righe:
            dati["reply_markup"] = {"inline_keyboard": righe}
        self._chiama("sendMessage", dati)

    def modifica_messaggio(
        self,
        chat_id: int | str,
        message_id: int,
        testo: str | None,
        entita: list[dict],
        tastiera: list[list[dict]],
    ) -> None:
        """Riscrive un messaggio già inviato (testo con le sue ``entities``) e ne sostituisce i
        pulsanti; senza testo cambia solo i pulsanti. Un messaggio già uguale non è un errore."""
        dati: dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": message_id,
            "reply_markup": {"inline_keyboard": tastiera},
        }
        metodo = "editMessageReplyMarkup"
        if testo:
            metodo = "editMessageText"
            dati.update(text=testo, disable_web_page_preview=True)
            if entita:
                dati["entities"] = entita
        try:
            self._chiama(metodo, dati)
        except ErroreTelegram as e:
            if "message is not modified" not in str(e):
                raise

    def aggiornamenti(self, dopo: int | None) -> list[dict]:
        """Messaggi e pulsanti premuti dopo ``dopo`` (update_id). Chiedere da ``dopo + 1`` dice a
        Telegram che i precedenti sono stati letti."""
        dati: dict[str, Any] = {"timeout": 0, "allowed_updates": ["message", "callback_query"]}
        if dopo is not None:
            dati["offset"] = dopo + 1
        return self._chiama("getUpdates", dati)

    def rispondi_pulsante(self, id_query: str, testo: str) -> bool:
        """Conferma un pulsante premuto. Dopo un po' Telegram la rifiuta: non è un errore.

        Un solo tentativo: la conferma scade in fretta e non è essenziale."""
        dati = {"callback_query_id": id_query, "text": testo}
        try:
            self._chiama("answerCallbackQuery", dati, attese=())
            return True
        except ErroreTelegram:
            return False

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


def scegli(
    punteggi: dict, gia_notificate: set[str], esclusi: set[str] | frozenset[str] = frozenset()
) -> list[dict]:
    """Immobili sopra la soglia di notifica, non scartati (dal punteggio o da te), non ancora
    notificati a quel prezzo e arrivati da una ricerca salvata: i suggerimenti dei portali fuori dai
    filtri non si notificano (D16). Se poi compaiono in una ricerca, la notifica parte allora."""
    return [
        r
        for r in punteggi.get("immobili", [])
        if "notifica" in r.get("sopra_soglia", [])
        and not r.get("suggerimento")
        and r["esito"] != "scartato"
        and r["id"] not in esclusi
        and chiave(r) not in gia_notificate
    ]


def _euro(n: int | None) -> str:
    return f"{n:,} €".replace(",", ".") if n is not None else "prezzo ?"


@dataclass
class Messaggio:
    testo: str
    pulsanti: list[tuple[str, str]]
    azioni: list[tuple[str, str]] = field(default_factory=list)
    silenzioso: bool = False


def pulsanti_annunci(immobile: dict | None) -> list[tuple[str, str]]:
    """Link alle inserzioni online, al massimo tre. Senza ``url`` (Immobiliare.it) niente link."""
    return [
        (f"Apri su {ins['portale']}", ins["url"])
        for ins in (immobile or {}).get("inserzioni", [])
        if ins.get("online") and ins.get("url")
    ][:3]


def pulsanti_email(immobile: dict | None, link_email: dict[str, str]) -> list[tuple[str, str]]:
    """Link personali delle email per le inserzioni online senza ``url`` (facoltativi, D14)."""
    return [
        (f"Apri su {ins['portale']} (link dell'email)", link_email[ins["id"]])
        for ins in (immobile or {}).get("inserzioni", [])
        if ins.get("online") and not ins.get("url") and ins.get("id") in link_email
    ]


# In coda ai messaggi con 👍 / 👎: il modo più rapido, soprattutto dal telefono. Senza ":"
# dopo una parola, perché ``comandi.id_citato`` non lo scambi per un id.
SUGGERIMENTO_RISPOSTA = (
    "<i>↩️ Rispondi a questo messaggio con 👍 o 👎 (e il motivo), /visitato o un testo, "
    "che diventa una nota.</i>"
)


def azioni_stato(id_immobile: str) -> list[tuple[str, str]]:
    """Pulsanti 👍 / 👎: copiano ``/interessa <id>`` o ``/scarta <id>``, da incollare e inviare;
    il comando lo legge ``agente-casa comandi`` al giro successivo (D15)."""
    return [
        ("👍 Interessa", f"/interessa {id_immobile}"),
        ("👎 Scarta", f"/scarta {id_immobile}"),
    ]


def pallino(punteggio: int, pallini: dict | None) -> str:
    """🟢 / 🟡 / ⚪ secondo le soglie ``verde`` e ``giallo`` dei criteri; senza soglie, niente."""
    if not pallini:
        return ""
    if punteggio >= pallini["verde"]:
        return "🟢 "
    return "🟡 " if punteggio >= pallini["giallo"] else "⚪ "


def intestazione_avviso(riga: dict, immobile: dict | None, pallini: dict | None = None) -> str:
    """Prima riga di un avviso, l'unica che si legge nell'anteprima del telefono: tipo
    (🏠 nuovo, 📉 ribasso, 🔁 nuovo prezzo, ⚖️ asta), pallino e punteggio, hashtag."""
    precedente = (immobile or {}).get("prezzo_precedente", {}).get("valore")
    prezzo = riga.get("prezzo")
    ribasso = bool(precedente and prezzo and precedente > prezzo)
    if riga.get("categoria") == "asta":
        tipo = "⚖️ <b>Asta</b>" + (f" · ribasso da {_euro(precedente)}" if ribasso else "")
    elif ribasso:
        tipo = f"📉 <b>Ribasso</b> da {_euro(precedente)}"
    elif precedente and prezzo and precedente != prezzo:
        tipo = f"🔁 <b>Nuovo prezzo</b>, era {_euro(precedente)}"
    else:
        tipo = "🏠 <b>Nuovo</b>"
    punti = f"{pallino(riga['punteggio'], pallini)}<b>{riga['punteggio']}/100</b>"
    return f"{tipo} · {punti} {AVVISO}"


def messaggio(
    riga: dict,
    immobile: dict | None,
    link_email: dict[str, str] | None = None,
    pallini: dict | None = None,
) -> Messaggio:
    """Testo HTML di un immobile: intestazione, dati principali, motivi e link all'annuncio."""
    e = html.escape
    titolo = riga.get("titolo") or riga["id"]
    righe = [intestazione_avviso(riga, immobile, pallini), e(titolo)]
    dati = [e(riga.get("comune") or "?"), _euro(riga.get("prezzo"))]
    if riga.get("mq"):
        dati.append(f"{riga['mq']} m²")
    righe.append(" · ".join(dati))
    # Solo i motivi che hanno dato punti: quelli a zero non dicono perché l'immobile è interessante.
    utili = [m for m in riga.get("motivi", []) if "(+0/" not in m]
    righe.extend(f"• {e(m)}" for m in utili[:3])
    if riga.get("da_verificare"):
        righe.append(f"<i>Da verificare: {len(riga['da_verificare'])} dati</i>")
    if riga["esito"] == "da_verificare":
        righe.append("<i>Un requisito obbligatorio non si può ancora controllare.</i>")
    righe.append(f"<code>{e(riga['id'])}</code>")
    righe.append(SUGGERIMENTO_RISPOSTA)

    pulsanti = (pulsanti_annunci(immobile) + pulsanti_email(immobile, link_email or {}))[:3]
    return Messaggio("\n".join(righe), pulsanti, azioni_stato(riga["id"]))


def riepilogo_primo_giro(n: int) -> str:
    return (
        f"⚙️ <b>Notifiche attive</b> {SISTEMA}\n"
        f"{n} immobili sono già sopra la soglia di notifica: non te li mando uno per uno, "
        "li trovi in <code>data/punteggi.json</code>. Da ora ricevi solo le novità."
    )


def oltre_il_massimo(n: int) -> str:
    return (
        f"⚙️ <b>Altri {n} immobili</b> sopra soglia in questo giro {SISTEMA}\n"
        "Li trovi in <code>data/punteggi.json</code>."
    )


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
    esclusi: set[str] | frozenset[str] = frozenset(),
    link_email: dict[str, str] | None = None,
) -> EsitoNotifiche:
    """Manda le novità sopra soglia e le registra; ``invia=None`` per una prova senza invii.

    ``invia(testo, pulsanti, silenzioso, azioni)`` è la funzione di invio (di solito
    ``ClientTelegram.invia`` con la chat già fissata). Ogni messaggio si registra subito dopo
    l'invio: se Telegram fallisce a metà, il giro successivo riparte da quelli mancanti.
    """
    registro = leggi_registro(dati)
    primo = registro is None
    candidati = scegli(punteggi, registro or set(), esclusi)
    silenzioso = in_silenzio(ora, silenzio_notturno)
    pallini = {cat: c.get("pallini") for cat, c in punteggi.get("criteri", {}).items()}
    esito = EsitoNotifiche(inviate=[], registrate_senza_invio=[], primo_giro=primo)
    prova = invia is None

    if primo:
        if not prova:
            invia(riepilogo_primo_giro(len(candidati)), [], True, [])
            registra(dati, candidati, ora, inviata=False)
            (dati / FILE_REGISTRO).touch()
        esito.registrate_senza_invio = [r["id"] for r in candidati]
        return esito

    da_inviare, resto = candidati[:MASSIMO_PER_GIRO], candidati[MASSIMO_PER_GIRO:]
    for riga in da_inviare:
        immobile = _immobile(dati, riga["id"])
        m = messaggio(riga, immobile, link_email, pallini.get(riga.get("categoria", "")))
        personali = set((link_email or {}).values())
        if prova:
            azioni = " ".join(f"[{t}]" for t, _ in m.azioni)
            link = "".join(
                f"\n  [{t}] {'(link personale, non mostrato)' if u in personali else u}"
                for t, u in m.pulsanti
            )
            print(f"{m.testo}\n  {azioni}{link}\n")
        else:
            try:
                invia(m.testo, m.pulsanti, silenzioso, m.azioni)
            except ErroreTelegram:
                # Un link dell'email rifiutato da Telegram non deve bloccare la notifica.
                senza = [(t, u) for t, u in m.pulsanti if u not in personali]
                if senza == m.pulsanti:
                    raise
                invia(m.testo, senza, silenzioso, m.azioni)
            registra(dati, [riga], ora, inviata=True)
        esito.inviate.append(riga["id"])
    if resto:
        if not prova:
            invia(oltre_il_massimo(len(resto)), [], True, [])
            registra(dati, resto, ora, inviata=False)
        esito.registrate_senza_invio = [r["id"] for r in resto]
    return esito


# --- dossier e report ---------------------------------------------------------------------------


def messaggio_file(
    relativo: str,
    testo: str,
    link: str | None,
    massimo: int = 900,
    dati: Path | None = None,
) -> Messaggio:
    """Messaggio per un dossier o un report appena scritto dall'agente.

    Il titolo è la prima intestazione; il riassunto è l'ultima sezione "In breve" (di qualsiasi
    livello: un report con più giri al giorno ne ha una per giro), altrimenti l'inizio del file.
    Con ``dati``, un dossier ha anche 👍 / 👎 e i link alle inserzioni del suo immobile. Un report
    arriva in silenzio: si legge con calma, non chiede di fare qualcosa subito.
    """
    righe = testo.splitlines()
    titolo = next((r.lstrip("# ").strip() for r in righe if r.startswith("#")), relativo)
    corpo: list[str] = []
    livello = 0
    for r in righe:
        intestazione = re.match(r"(#+)\s+(.*)", r)
        if intestazione:
            n = len(intestazione[1])
            if intestazione[2].strip().lower() == "in breve":
                livello, corpo = n, []
                continue
            if livello and n <= livello:
                livello = 0
            continue
        if livello:
            corpo.append(r)
    if not any(r.strip() for r in corpo):
        corpo = [r for r in righe if not r.startswith("# ")]
    riassunto = "\n".join(corpo).strip()
    if len(riassunto) > massimo:
        riassunto = riassunto[:massimo].rsplit(" ", 1)[0] + " …"
    dossier = relativo.startswith("dossier/")
    if dossier:
        tipo, categoria = "📄 <b>Dossier</b>", DOSSIER
    elif Path(relativo).name.startswith("settimana-"):
        tipo, categoria = "📅 <b>Report settimanale</b>", REPORT
    else:
        tipo, categoria = "📊 <b>Report</b>", REPORT
    titolo_html = _in_linea(re.sub(r"[*_`]", "", titolo))
    testo_html = f"{tipo} · {titolo_html} {categoria}\n{markdown_in_html(riassunto)}"
    pulsanti: list[tuple[str, str]] = []
    azioni: list[tuple[str, str]] = []
    if dati is not None and dossier:
        immobile = _immobile(dati, Path(relativo).stem)
        pulsanti = pulsanti_annunci(immobile)
        if immobile:
            azioni = azioni_stato(immobile["id"])
            testo_html += "\n\n" + SUGGERIMENTO_RISPOSTA
    if link:
        pulsanti.append(("Apri su GitHub", link))
    return Messaggio(testo_html, pulsanti, azioni, silenzioso=not dossier)


_CODICE = re.compile(r"`([^`\n]+)`")
_LINK = re.compile(r"\[([^\]\n]+)\]\((https?://[^)\s]+)\)")
_GRASSETTO = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
_CORSIVO = re.compile(r"(?<![\w*])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![\w*])")
_ELENCO = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def _in_linea(testo: str) -> str:
    """Grassetto, corsivo con ``*``, codice e link di una riga, in HTML di Telegram.

    Il corsivo con ``_`` non si converte: negli ID e nei nomi dei file è un carattere normale.
    """
    pezzi: list[str] = []

    def segnaposto(html_pezzo: str) -> str:
        pezzi.append(html_pezzo)
        return f"\x00{len(pezzi) - 1}\x00"

    testo = _CODICE.sub(
        lambda m: segnaposto(f"<code>{html.escape(m[1], quote=False)}</code>"), testo
    )
    testo = _LINK.sub(
        lambda m: segnaposto(f'<a href="{html.escape(m[2])}">{_in_linea(m[1])}</a>'),
        testo,
    )
    testo = html.escape(testo, quote=False)
    testo = _GRASSETTO.sub(r"<b>\1</b>", testo)
    testo = _CORSIVO.sub(r"<i>\1</i>", testo)
    return re.sub("\x00(\\d+)\x00", lambda m: pezzi[int(m[1])], testo)


def markdown_in_html(testo: str) -> str:
    """Markdown dei file dell'agente in HTML di Telegram, che non legge il Markdown.

    Intestazioni in grassetto, citazioni in ``<blockquote>``, elenchi con il pallino, tabelle con
    le celle separate da ``·``. Le righe spezzate a capo dentro un paragrafo o una voce
    d'elenco si riuniscono, perché nel telefono vanno a capo da sole.
    """
    blocchi: list[str] = []
    paragrafo: list[str] = []
    citazione: list[str] = []

    def chiudi_paragrafo() -> None:
        if paragrafo:
            blocchi.append(_in_linea(" ".join(paragrafo)))
            paragrafo.clear()

    def chiudi_citazione() -> None:
        if citazione:
            blocchi.append(f"<blockquote>{markdown_in_html(chr(10).join(citazione))}</blockquote>")
            citazione.clear()

    for riga in testo.splitlines():
        r = riga.strip()
        if r.startswith(">"):
            chiudi_paragrafo()
            citazione.append(r[1:].removeprefix(" "))
            continue
        chiudi_citazione()
        if not r:
            chiudi_paragrafo()
            if blocchi and blocchi[-1] != "":
                blocchi.append("")
        elif r.startswith("#"):
            chiudi_paragrafo()
            blocchi.append(f"<b>{_in_linea(r.lstrip('#').strip())}</b>")
        elif r.startswith("|"):
            chiudi_paragrafo()
            celle = [c.strip() for c in r.strip("|").split("|")]
            if not all(re.fullmatch(r":?-+:?", c) for c in celle if c):
                blocchi.append(" · ".join(_in_linea(c) for c in celle if c))
        elif _ELENCO.match(riga):
            chiudi_paragrafo()
            paragrafo.append("• " + _ELENCO.sub("", riga, count=1).strip())
        else:
            paragrafo.append(r)
    chiudi_paragrafo()
    chiudi_citazione()
    while blocchi and blocchi[-1] == "":
        blocchi.pop()
    return "\n".join(blocchi)
