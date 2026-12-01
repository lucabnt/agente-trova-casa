"""Comandi da Telegram (D15): pulsanti, /scarta e simili, registro e stato effettivo."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from agente_casa import comandi, telegram
from agente_casa.cli import main

CHAT = "42"
QUANDO = int(datetime(2026, 11, 28, 10, 0, tzinfo=UTC).timestamp())
IDS = {
    "idealista:1": "idealista:1",
    "idealista_1": "idealista:1",
    "immobiliare:h-ab12": "idealista:1",  # inserzione unita allo stesso immobile
    "immobiliare_h-ab12": "idealista:1",
    "idealista:2": "idealista:2",
    "idealista_2": "idealista:2",
}


def messaggio(update_id, testo, chat=CHAT):
    return {
        "update_id": update_id,
        "message": {"chat": {"id": int(chat)}, "date": QUANDO, "text": testo},
    }


def pulsante(update_id, dati, chat=CHAT):
    return {
        "update_id": update_id,
        "callback_query": {
            "id": f"q{update_id}",
            "data": dati,
            "message": {"chat": {"id": int(chat)}, "date": QUANDO},
        },
    }


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [
        ("idealista:1", "idealista:1"),
        ("idealista_1", "idealista:1"),
        ("<idealista:1>", "idealista:1"),
        ("immobiliare:h-ab12", "idealista:1"),
        ("2", "idealista:2"),
        ("h-ab12", "idealista:1"),
        ("idealista:9", None),
        (None, None),
    ],
)
def test_risolvi(testo, atteso):
    assert comandi.risolvi(testo, IDS) == atteso


def test_interpreta_comandi_e_pulsanti():
    esito = comandi.interpreta(
        [
            messaggio(5, "/scarta idealista:1 troppo buio"),
            pulsante(6, "stato:interessante:idealista:2"),
            messaggio(7, "/nota 2 chiedere le spese"),
            messaggio(8, "/aiuto"),
            messaggio(9, "/scarta idealista:999"),
            messaggio(10, "/boh 1"),
            messaggio(11, "/scarta idealista:2", chat="666"),  # altra chat: ignorata
            pulsante(12, "stato:scartato:idealista:2", chat="666"),
        ],
        CHAT,
        IDS,
    )
    righe = [c.riga() for c in esito.comandi]
    assert [
        (r["tipo"], r["immobile"], r.get("stato"), r.get("nota"), r["origine"]) for r in righe
    ] == [
        ("stato", "idealista:1", "scartato", "troppo buio", "comando"),
        ("stato", "idealista:2", "interessante", None, "pulsante"),
        ("nota", "idealista:2", None, "chiedere le spese", "comando"),
    ]
    assert righe[0]["data"] == "2026-11-28T10:00:00+00:00"
    assert esito.callback == [("q6", "idealista:2 → interessante")]
    assert esito.ignorati == 2 and esito.ultimo_update_id == 12
    testo = "\n".join(esito.risposte)
    assert "✅ idealista:1 → scartato" in testo and "Comandi" in testo
    assert "idealista:999 non trovato" in testo and "/boh sconosciuto" in testo
    assert "666" not in json.dumps(righe)


def test_data_dei_pulsanti():
    ora = datetime(2026, 11, 28, 15, 0, tzinfo=UTC)
    # Da solo vale l'ora di lettura, non l'invio del messaggio (le 10:00).
    esito = comandi.interpreta([pulsante(5, "stato:scartato:idealista:1")], CHAT, IDS, ora)
    assert esito.comandi[0].data == ora
    decisioni = {"idealista:1": {"stato": "interessante", "aggiornato_il": "2026-11-28T12:00:00Z"}}
    registro = [c.riga() for c in esito.comandi]
    assert comandi.stati_effettivi(decisioni, registro) == {"idealista:1": "scartato"}
    # Un comando scritto dopo, nella stessa lettura, prevale.
    esito = comandi.interpreta(
        [pulsante(5, "stato:scartato:idealista:1"), messaggio(6, "/interessa 1")], CHAT, IDS, ora
    )
    registro = [c.riga() for c in esito.comandi]
    assert comandi.stati_effettivi({}, registro) == {"idealista:1": "interessante"}
    # E viceversa.
    esito = comandi.interpreta(
        [messaggio(5, "/interessa 1"), pulsante(6, "stato:scartato:idealista:1")], CHAT, IDS, ora
    )
    registro = [c.riga() for c in esito.comandi]
    assert comandi.stati_effettivi({}, registro) == {"idealista:1": "scartato"}


def test_registra_senza_doppioni(tmp_path):
    esito = comandi.interpreta([messaggio(5, "/scarta 1")], CHAT, IDS)
    comandi.registra(tmp_path, esito.comandi)
    comandi.registra(tmp_path, esito.comandi)
    assert len(comandi.leggi_comandi(tmp_path)) == 1


def test_stati_effettivi():
    decisioni = {
        "idealista:1": {"stato": "interessante", "aggiornato_il": "2026-11-27"},
        "idealista:2": {"stato": "contattato", "aggiornato_il": "2026-11-29T08:00:00+00:00"},
        "idealista:3": {"stato": "visitato"},
    }
    registro = [
        {
            "update_id": 1,
            "data": "2026-11-28T10:00:00+00:00",
            "tipo": "stato",
            "immobile": "idealista:1",
            "stato": "scartato",
        },
        # più vecchio della decisione: già riportato o superato da una modifica a mano
        {
            "update_id": 2,
            "data": "2026-11-28T10:00:00+00:00",
            "tipo": "stato",
            "immobile": "idealista:2",
            "stato": "scartato",
        },
        {
            "update_id": 3,
            "data": "2026-11-28T10:00:00+00:00",
            "tipo": "nota",
            "immobile": "idealista:3",
            "nota": "x",
        },
        {
            "update_id": 4,
            "data": "2026-11-28T10:00:00+00:00",
            "tipo": "stato",
            "immobile": "idealista:4",
            "stato": "interessante",
        },
    ]
    assert comandi.stati_effettivi(decisioni, registro) == {
        "idealista:1": "scartato",
        "idealista:2": "contattato",
        "idealista:3": "visitato",
        "idealista:4": "interessante",
    }


def test_leggi_decisioni(tmp_path):
    assert comandi.leggi_decisioni(tmp_path / "manca.yaml") == {}
    f = tmp_path / "decisioni.yaml"
    f.write_text('immobili:\n  "idealista:1": {stato: scartato}\n', encoding="utf-8")
    assert comandi.leggi_decisioni(f) == {"idealista:1": {"stato": "scartato"}}
    f.write_text("immobili: [rotto", encoding="utf-8")
    assert comandi.leggi_decisioni(f) == {}


def test_messaggio_ha_i_pulsanti_di_comando():
    riga = {"id": "idealista:1", "esito": "ok", "punteggio": 90, "motivi": []}
    m = telegram.messaggio(riga, None)
    assert m.azioni == [
        ("👍 Interessa", "stato:interessante:idealista:1"),
        ("👎 Scarta", "stato:scartato:idealista:1"),
    ]
    assert all(len(d.encode()) <= 64 for _, d in m.azioni)  # limite di Telegram


class PostFinto:
    def __init__(self, aggiornamenti):
        self.chiamate = []
        self.aggiornamenti = aggiornamenti

    def __call__(self, url, *, json, timeout):
        metodo = url.rsplit("/", 1)[1]
        self.chiamate.append((metodo, json))
        risultato = {}
        if metodo == "getUpdates":
            dopo = json.get("offset", 0)
            risultato = [a for a in self.aggiornamenti if a["update_id"] >= dopo]

        class R:
            status_code = 200

            def json(self_):
                return {"ok": True, "result": risultato}

        return R()


@pytest.fixture
def dati(tmp_path, monkeypatch):
    for v in telegram.VARIABILI:
        monkeypatch.delenv(v, raising=False)
    cartella = tmp_path / "data"
    (cartella / "immobili").mkdir(parents=True)
    for i in (1, 2):
        imm = {"id": f"idealista:{i}", "inserzioni": [{"id": f"idealista:{i}"}]}
        (cartella / "immobili" / f"idealista_{i}.json").write_text(
            json.dumps(imm), encoding="utf-8"
        )
    env = tmp_path / ".env"
    env.write_text(f"TELEGRAM_BOT_TOKEN=1:x\nTELEGRAM_CHAT_ID={CHAT}\n", encoding="utf-8")
    return cartella, env


def test_cli_comandi_registra_conferma_e_riparte_dall_ultimo(dati, monkeypatch, capsys):
    cartella, env = dati
    post = PostFinto([messaggio(5, "/scarta 1"), pulsante(6, "stato:interessante:idealista:2")])
    monkeypatch.setattr("requests.post", post)
    assert main(["comandi", "--dati", str(cartella), "--env", str(env)]) == 0
    assert len(comandi.leggi_comandi(cartella)) == 2
    assert comandi.ultimo_update(cartella) == 6
    metodi = [m for m, _ in post.chiamate]
    assert metodi == ["getUpdates", "getUpdates", "answerCallbackQuery", "sendMessage"]
    assert post.chiamate[1][1]["offset"] == 7
    assert post.chiamate[-1][1]["disable_notification"] is True

    # Giro successivo: chiede solo gli aggiornamenti dopo il 6.
    post.chiamate.clear()
    assert main(["comandi", "--dati", str(cartella), "--env", str(env)]) == 0
    assert post.chiamate[0][1]["offset"] == 7
    assert len(comandi.leggi_comandi(cartella)) == 2
    assert "Comandi registrati: 0" in capsys.readouterr().out


def test_cli_comandi_prova_non_scrive(dati, monkeypatch):
    cartella, env = dati
    monkeypatch.setattr("requests.post", PostFinto([messaggio(5, "/scarta 1")]))
    assert main(["comandi", "--dati", str(cartella), "--env", str(env), "--prova"]) == 0
    assert comandi.leggi_comandi(cartella) == [] and comandi.ultimo_update(cartella) is None


def test_notifica_salta_gli_scartati(dati, tmp_path, capsys):
    cartella, _ = dati
    riga = {"esito": "ok", "punteggio": 90, "sopra_soglia": ["notifica"], "prezzo": 1, "motivi": []}
    punteggi = {"immobili": [{"id": "idealista:1", **riga}, {"id": "idealista:2", **riga}]}
    (cartella / "punteggi.json").write_text(json.dumps(punteggi), encoding="utf-8")
    (cartella / telegram.FILE_REGISTRO).touch()
    comandi.registra(cartella, comandi.interpreta([messaggio(5, "/scarta 1")], CHAT, IDS).comandi)
    argomenti = ["notifica", "--dati", str(cartella), "--config", str(tmp_path), "--prova"]
    assert main([*argomenti, "--decisioni", str(tmp_path / "decisioni.yaml")]) == 0
    uscita = capsys.readouterr().out
    assert "idealista:2" in uscita and "idealista:1" not in uscita.split("Notifiche")[0]


def test_sync_legge_i_comandi_prima_delle_notifiche():
    import yaml

    radice = Path(__file__).parent.parent
    sync = yaml.safe_load((radice / ".github/workflows/sync.yml").read_text(encoding="utf-8"))
    nomi = [p.get("name", "") for p in sync["jobs"]["sync"]["steps"]]
    assert nomi.index("Comandi da Telegram (facoltativi)") < nomi.index(
        "Notifiche Telegram (facoltative)"
    )
