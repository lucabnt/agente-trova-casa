"""Lettura da Gmail con una sessione finta: nessuna rete, solo richieste GET."""

import base64
from pathlib import Path

import pytest

from agente_casa import gmail
from agente_casa.cli import main

FIXTURES = Path(__file__).parent / "fixtures"
ESEMPI = (
    sorted((FIXTURES / "immobiliare").glob("*.eml"))[:2]
    + sorted((FIXTURES / "idealista").glob("*-suggerimenti.eml"))[:1]
)


class Risposta:
    def __init__(self, dati, status_code=200):
        self._dati = dati
        self.status_code = status_code

    def json(self):
        return self._dati

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class SessioneFinta:
    """Risponde come l'API di Gmail; ha solo ``get``, quindi ogni scrittura fallirebbe."""

    def __init__(self, esempi, pagina=2, status_code=200):
        self.esempi = {f"m{i}": p for i, p in enumerate(esempi)}
        self.pagina = pagina
        self.status_code = status_code
        self.richieste = []

    def get(self, url, params=None, timeout=None):
        params = params or {}
        self.richieste.append((url.removeprefix(gmail.API), dict(params)))
        if self.status_code != 200:
            return Risposta({}, self.status_code)
        percorso = url.removeprefix(gmail.API)
        if percorso == "/labels":
            return Risposta({"labels": [{"id": "L1", "name": "casa/avvisi"}]})
        if percorso == "/messages":
            assert params["labelIds"] == "L1"
            ids = list(self.esempi)
            inizio = int(params.get("pageToken", 0))
            fine = inizio + min(self.pagina, params["maxResults"])
            risposta = {"messages": [{"id": i} for i in ids[inizio:fine]]}
            if fine < len(ids):
                risposta["nextPageToken"] = str(fine)
            return Risposta(risposta)
        id_msg = percorso.removeprefix("/messages/")
        assert params == {"format": "raw"}
        grezzo = base64.urlsafe_b64encode(self.esempi[id_msg].read_bytes()).decode().rstrip("=")
        return Risposta({"id": id_msg, "raw": grezzo})


def test_leggi_pagina_e_decodifica():
    sessione = SessioneFinta(ESEMPI, pagina=2)
    letti = list(gmail.ClientGmail(sessione).leggi())
    assert [rif for rif, _ in letti] == ["gmail:m0", "gmail:m1", "gmail:m2"]
    assert all(msg["From"] for _, msg in letti)
    pagine = [p for u, p in sessione.richieste if u == "/messages"]
    assert len(pagine) == 2 and pagine[1]["pageToken"] == "2"


def test_leggi_rispetta_il_massimo():
    sessione = SessioneFinta(ESEMPI, pagina=500)
    assert len(list(gmail.ClientGmail(sessione).leggi(massimo=2))) == 2
    assert [p["maxResults"] for u, p in sessione.richieste if u == "/messages"] == [2]


def test_leggi_passa_il_filtro_di_ricerca():
    sessione = SessioneFinta(ESEMPI, pagina=500)
    list(gmail.ClientGmail(sessione).leggi(query="newer_than:7d"))
    assert [p.get("q") for u, p in sessione.richieste if u == "/messages"] == ["newer_than:7d"]


def test_cli_consolida_da_gmail(tmp_path, monkeypatch, capsys):
    sessione = SessioneFinta(ESEMPI, pagina=500)
    monkeypatch.setattr(gmail, "configurazione", lambda _: {})
    monkeypatch.setattr(gmail, "sessione", lambda _: sessione)
    dati = tmp_path / "data"
    argomenti = ["consolida", "--gmail", "--query", "newer_than:7d", "--massimo", "0"]
    assert main([*argomenti, "--dati", str(dati)]) == 0
    assert "Email lette: 3" in capsys.readouterr().out
    assert (dati / "indice.json").exists()
    assert [p.get("q") for u, p in sessione.richieste if u == "/messages"] == ["newer_than:7d"]


def test_etichetta_mancante():
    with pytest.raises(gmail.ErroreGmail, match="non trovata"):
        list(gmail.ClientGmail(SessioneFinta(ESEMPI)).leggi("casa/altro"))


@pytest.mark.parametrize(
    ("corpo", "motivo"),
    [
        ({"error": {"errors": [{"reason": "accessNotConfigured"}]}}, "accessNotConfigured"),
        ({}, "non indicato"),
    ],
)
def test_accesso_negato_persistente(monkeypatch, corpo, motivo):
    attese = []
    monkeypatch.setattr(gmail, "_attendi", attese.append)
    sessione = SessioneFinta(ESEMPI)
    monkeypatch.setattr(sessione, "get", lambda *a, **k: Risposta(corpo, 403))
    with pytest.raises(gmail.ErroreGmail, match=f"403, motivo: {motivo}"):
        list(gmail.ClientGmail(sessione).leggi())
    assert attese == list(gmail.ATTESE)


def test_riprova_dopo_403_temporaneo(monkeypatch):
    attese = []
    monkeypatch.setattr(gmail, "_attendi", attese.append)
    sessione = SessioneIntermittente(ESEMPI, [403])
    assert len(list(gmail.ClientGmail(sessione).leggi())) == 3
    assert attese == [gmail.ATTESE[0]]


class SessioneIntermittente(SessioneFinta):
    """Fallisce le prime richieste (timeout, poi 503) e poi risponde normalmente."""

    def __init__(self, esempi, guasti):
        super().__init__(esempi, pagina=500)
        self.guasti = list(guasti)

    def get(self, url, params=None, timeout=None):
        if self.guasti:
            guasto = self.guasti.pop(0)
            if isinstance(guasto, Exception):
                raise guasto
            return Risposta({}, guasto)
        return super().get(url, params, timeout)


def test_riprova_dopo_timeout_e_503(monkeypatch):
    import requests

    attese = []
    monkeypatch.setattr(gmail, "_attendi", attese.append)
    sessione = SessioneIntermittente(ESEMPI, [requests.ReadTimeout("lento"), 503])
    assert len(list(gmail.ClientGmail(sessione).leggi())) == 3
    assert attese == list(gmail.ATTESE[:2])


def test_timeout_persistente_rilancia(monkeypatch):
    import requests

    monkeypatch.setattr(gmail, "_attendi", lambda _: None)
    guasti = [requests.ReadTimeout("lento")] * (len(gmail.ATTESE) + 1)
    with pytest.raises(requests.ReadTimeout):
        list(gmail.ClientGmail(SessioneIntermittente(ESEMPI, guasti)).leggi())


def test_env_aggiorna_e_conserva(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# commento\nALTRO=1\nGOOGLE_CLIENT_ID=vecchio\n", encoding="utf-8")
    gmail.scrivi_env(env, {"GOOGLE_CLIENT_ID": "nuovo", "GOOGLE_REFRESH_TOKEN": "r"})
    assert env.read_text(encoding="utf-8") == (
        "# commento\nALTRO=1\nGOOGLE_CLIENT_ID=nuovo\nGOOGLE_REFRESH_TOKEN=r\n"
    )
    assert gmail.leggi_env(env)["GOOGLE_CLIENT_ID"] == "nuovo"


def test_configurazione_mancante(tmp_path, monkeypatch):
    for k in gmail.VARIABILI:
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(gmail.ErroreGmail, match="gmail-token"):
        gmail.configurazione(tmp_path / ".env")


def test_configurazione_ambiente_prevale(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("".join(f"{k}=file\n" for k in gmail.VARIABILI), encoding="utf-8")
    monkeypatch.setenv("GOOGLE_REFRESH_TOKEN", "ambiente")
    conf = gmail.configurazione(env)
    assert conf["GOOGLE_REFRESH_TOKEN"] == "ambiente"
    assert conf["GOOGLE_CLIENT_ID"] == "file"


def test_cli_gmail_prova(tmp_path, monkeypatch, capsys):
    env = tmp_path / ".env"
    env.write_text("".join(f"{k}=x\n" for k in gmail.VARIABILI), encoding="utf-8")
    sessione = SessioneFinta(ESEMPI)
    monkeypatch.setattr(gmail, "sessione", lambda conf: sessione)
    assert main(["gmail-prova", "--env", str(env)]) == 0
    testo = capsys.readouterr().out
    assert "| immobiliare | 2 | 2 |" in testo
    assert "## Email non gestite (0)" in testo


def test_cli_gmail_token_non_stampa_i_segreti(tmp_path, monkeypatch, capsys):
    valori = {k: f"segreto-{i}" for i, k in enumerate(gmail.VARIABILI)}
    monkeypatch.setattr(gmail, "ottieni_refresh_token", lambda file_client: valori)
    env = tmp_path / ".env"
    assert main(["gmail-token", "--client", "c.json", "--env", str(env)]) == 0
    uscita = capsys.readouterr()
    assert "segreto" not in uscita.out + uscita.err
    assert gmail.leggi_env(env) == valori
