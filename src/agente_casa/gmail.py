"""Lettura degli avvisi da Gmail (fase 0): autorizzazione locale e lettura per etichetta.

Il modulo fa solo richieste GET: non invia email (regola 4), non cambia etichette e non cancella.
Il permesso chiesto è ``gmail.readonly``: chi ottenesse il token non potrebbe spostare, etichettare
o cestinare email. I token creati prima della 0.2.0 con ``gmail.modify`` funzionano ancora, perché
il rinnovo non chiede un permesso preciso: conviene comunque rifarli (CHANGELOG).
"""

from __future__ import annotations

import base64
import email
import email.policy
import os
import time
from collections.abc import Iterator
from email.message import EmailMessage
from pathlib import Path

PERMESSI = ["https://www.googleapis.com/auth/gmail.readonly"]
API = "https://gmail.googleapis.com/gmail/v1/users/me"
TOKEN_URI = "https://oauth2.googleapis.com/token"
VARIABILI = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN")
ETICHETTA_AVVISI = "casa/avvisi"
# Secondi di attesa prima di ogni nuovo tentativo (timeout, errori di rete, 403, 429 e 5xx).
ATTESE = (5, 15, 45)
# Anche 403: Gmail lo usa per i limiti di frequenza (rateLimitExceeded), non solo per i permessi.
DA_RIPROVARE = {403, 429, 500, 502, 503, 504}
_attendi = time.sleep


class ErroreGmail(Exception):
    """Errore di configurazione o di accesso a Gmail, con un messaggio da mostrare all'utente."""


# --- .env -------------------------------------------------------------------------------------


def leggi_env(percorso: Path) -> dict[str, str]:
    """Legge un file ``.env`` semplice (``CHIAVE=valore``, righe ``#`` ignorate)."""
    valori: dict[str, str] = {}
    if not percorso.exists():
        return valori
    for riga in percorso.read_text(encoding="utf-8").splitlines():
        riga = riga.strip()
        if not riga or riga.startswith("#") or "=" not in riga:
            continue
        chiave, valore = riga.split("=", 1)
        valori[chiave.strip()] = valore.strip().strip('"').strip("'")
    return valori


def scrivi_env(percorso: Path, nuovi: dict[str, str]) -> None:
    """Aggiorna le chiavi indicate nel ``.env`` e lascia com'erano le altre righe."""
    righe = percorso.read_text(encoding="utf-8").splitlines() if percorso.exists() else []
    restanti = dict(nuovi)
    uscita = []
    for riga in righe:
        chiave = riga.split("=", 1)[0].strip() if "=" in riga else None
        if chiave in restanti:
            uscita.append(f"{chiave}={restanti.pop(chiave)}")
        else:
            uscita.append(riga)
    uscita.extend(f"{k}={v}" for k, v in restanti.items())
    percorso.write_text("\n".join(uscita) + "\n", encoding="utf-8", newline="\n")


def configurazione(percorso_env: Path) -> dict[str, str]:
    """Credenziali OAuth: le variabili d'ambiente prevalgono sul file ``.env``."""
    da_file = leggi_env(percorso_env)
    conf = {k: os.environ.get(k) or da_file.get(k, "") for k in VARIABILI}
    mancanti = [k for k, v in conf.items() if not v]
    if mancanti:
        raise ErroreGmail(
            f"mancano {', '.join(mancanti)} (in {percorso_env} o nell'ambiente): "
            "esegui prima `agente-casa gmail-token --client <file json del client OAuth>`"
        )
    return conf


# --- autorizzazione ---------------------------------------------------------------------------


def ottieni_refresh_token(file_client: Path) -> dict[str, str]:
    """Apre il browser per il consenso e restituisce client id, secret e refresh token."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not file_client.exists():
        raise ErroreGmail(f"file del client OAuth non trovato: {file_client}")
    flusso = InstalledAppFlow.from_client_secrets_file(str(file_client), PERMESSI)
    cred = flusso.run_local_server(
        port=0, open_browser=True, access_type="offline", prompt="consent"
    )
    if not cred.refresh_token:
        raise ErroreGmail("Google non ha restituito un refresh token: riprova il consenso")
    return {
        "GOOGLE_CLIENT_ID": cred.client_id,
        "GOOGLE_CLIENT_SECRET": cred.client_secret,
        "GOOGLE_REFRESH_TOKEN": cred.refresh_token,
    }


def sessione(conf: dict[str, str]):
    """Sessione HTTP autenticata; il token di accesso si rinnova da solo."""
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.credentials import Credentials

    cred = Credentials(
        None,
        refresh_token=conf["GOOGLE_REFRESH_TOKEN"],
        token_uri=TOKEN_URI,
        client_id=conf["GOOGLE_CLIENT_ID"],
        client_secret=conf["GOOGLE_CLIENT_SECRET"],
        # Nessun permesso nel rinnovo: vale quello concesso al consenso, così un token vecchio
        # (gmail.modify) non si rompe passando a gmail.readonly.
        scopes=None,
    )
    return AuthorizedSession(cred)


# --- lettura ----------------------------------------------------------------------------------


def _motivo(risposta) -> str:
    """Codice del motivo in una risposta di errore di Google, per esempio ``rateLimitExceeded``."""
    try:
        errore = risposta.json()["error"]
        return errore["errors"][0]["reason"]
    except (ValueError, KeyError, IndexError, TypeError):
        return "non indicato"


class ClientGmail:
    """Accesso in sola lettura all'API di Gmail: usa solo ``GET``."""

    def __init__(self, sessione) -> None:
        self._s = sessione

    def _get(self, percorso: str, **parametri) -> dict:
        import requests

        # Gmail a volte non risponde o dà 403/429/5xx: si riprova con attese crescenti, così un
        # intoppo di rete non fa fallire tutto il giro orario.
        for attesa in (*ATTESE, None):
            try:
                r = self._s.get(f"{API}{percorso}", params=parametri, timeout=30)
            except (requests.Timeout, requests.ConnectionError):
                if attesa is None:
                    raise
            else:
                if r.status_code not in DA_RIPROVARE or attesa is None:
                    break
            _attendi(attesa)
        if r.status_code in (401, 403):
            raise ErroreGmail(
                f"accesso negato da Gmail ({r.status_code}, motivo: {_motivo(r)}): se si ripete, "
                "controlla che la Gmail API sia attiva e rifai `agente-casa gmail-token`"
            )
        r.raise_for_status()
        return r.json()

    def id_etichetta(self, nome: str) -> str:
        etichette = self._get("/labels").get("labels", [])
        for e in etichette:
            if e.get("name") == nome:
                return e["id"]
        simili = sorted(e["name"] for e in etichette if e.get("name", "").startswith("casa"))
        raise ErroreGmail(
            f"etichetta {nome!r} non trovata in Gmail; etichette casa*: {', '.join(simili) or '-'}"
        )

    def id_messaggi(
        self, id_etichetta: str, massimo: int | None = None, query: str | None = None
    ) -> Iterator[str]:
        """ID dei messaggi con l'etichetta, dal più recente.

        ``query`` è un filtro di ricerca di Gmail, per esempio ``newer_than:7d``.
        """
        pagina: str | None = None
        letti = 0
        while True:
            parametri: dict = {"labelIds": id_etichetta, "maxResults": 500}
            if query:
                parametri["q"] = query
            if massimo is not None:
                parametri["maxResults"] = min(500, massimo - letti)
            if pagina:
                parametri["pageToken"] = pagina
            risposta = self._get("/messages", **parametri)
            for m in risposta.get("messages", []):
                yield m["id"]
                letti += 1
                if massimo is not None and letti >= massimo:
                    return
            pagina = risposta.get("nextPageToken")
            if not pagina:
                return

    def messaggio(self, id_messaggio: str) -> EmailMessage:
        grezzo = self._get(f"/messages/{id_messaggio}", format="raw")["raw"]
        dati = base64.urlsafe_b64decode(grezzo + "=" * (-len(grezzo) % 4))
        return email.message_from_bytes(dati, policy=email.policy.default)

    def leggi(
        self,
        etichetta: str = ETICHETTA_AVVISI,
        massimo: int | None = None,
        query: str | None = None,
    ) -> Iterator[tuple[str, EmailMessage]]:
        """Coppie (riferimento, messaggio) come ``sorgenti.leggi_email``.

        Il riferimento è ``gmail:<id del messaggio>``.
        """
        for id_msg in self.id_messaggi(self.id_etichetta(etichetta), massimo, query):
            yield f"gmail:{id_msg}", self.messaggio(id_msg)
