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
        ("👍 Interessa", "/interessa idealista:1"),
        ("👎 Scarta", "/scarta idealista:1"),
    ]
    assert all(len(c) <= 256 for _, c in m.azioni)  # limite di Telegram


def risposta(update_id, testo, citato):
    """Messaggio dell'utente in risposta a un messaggio del bot."""
    m = messaggio(update_id, testo)
    m["message"]["reply_to_message"] = citato
    return m


AVVISO = {
    "message_id": 90,
    "text": "🏠 Nuovo · 58/100 #avviso\nTrilocale\nidealista:2",
    "entities": [{"type": "code", "offset": 32, "length": 11}],
    "reply_markup": {
        "inline_keyboard": [
            [
                {"text": "👍 Interessa", "copy_text": {"text": "/interessa idealista:2"}},
                {"text": "👎 Scarta", "copy_text": {"text": "/scarta idealista:2"}},
            ],
            [{"text": "Apri su idealista", "url": "https://example.org/2"}],
        ]
    },
}
# Messaggio di un dossier: l'id non è nel testo, solo nei pulsanti.
DOSSIER = {
    "message_id": 91,
    "text": "📄 Dossier · Bilocale #dossier\nIn breve.",
    "reply_markup": {
        "inline_keyboard": [
            [{"text": "👎 Scarta", "copy_text": {"text": "/scarta immobiliare:h-ab12"}}]
        ]
    },
}


def test_risposte_a_un_immobile():
    """Rispondendo al messaggio di un immobile l'id non serve."""
    esito = comandi.interpreta(
        [
            risposta(5, "👎️ troppo buio", AVVISO),
            risposta(6, "👍🏻", DOSSIER),
            risposta(7, "/visitato", AVVISO),
            risposta(8, "/nota bella vista sul lago", DOSSIER),
            risposta(9, "Chiedere delle spese", AVVISO),
            risposta(10, "/scarta idealista:1 doppione", AVVISO),  # l'id scritto vince
            risposta(11, "👎", {"message_id": 92, "text": "Comandi"}),  # nessun immobile
            messaggio(12, "👍"),  # non è una risposta
            risposta(13, "/aiuto", AVVISO),
        ],
        CHAT,
        IDS,
    )
    righe = [c.riga() for c in esito.comandi]
    assert [(r["immobile"], r["tipo"], r.get("stato"), r.get("nota")) for r in righe] == [
        ("idealista:2", "stato", "scartato", "troppo buio"),
        ("idealista:1", "stato", "interessante", None),
        ("idealista:2", "stato", "visitato", None),
        ("idealista:1", "nota", None, "bella vista sul lago"),
        ("idealista:2", "nota", None, "Chiedere delle spese"),
        ("idealista:1", "stato", "scartato", "doppione"),
    ]
    assert esito.risposte[-3:-1] == ["Scrivi /aiuto per l'elenco dei comandi."] * 2
    assert esito.risposte[-1] == comandi.AIUTO


def test_risposta_aggiorna_il_messaggio_dell_immobile():
    esito = comandi.interpreta(
        [risposta(5, "/interessa", AVVISO), risposta(6, "👎", AVVISO), risposta(7, "ok", AVVISO)],
        CHAT,
        IDS,
    )
    modifiche = esito.da_modificare(set())
    assert [(m.message_id, m.stato) for m in modifiche] == [(90, "scartato")]
    m = modifiche[0]
    assert m.testo == AVVISO["text"] and m.entita == AVVISO["entities"]
    assert m.tastiera == [AVVISO["reply_markup"]["inline_keyboard"][1]]
    # Un id scritto diverso da quello del messaggio: il messaggio non si tocca.
    esito = comandi.interpreta([risposta(5, "/scarta 1", AVVISO)], CHAT, IDS)
    assert esito.comandi[0].immobile == "idealista:1" and esito.modifiche == []


def test_id_citato_dai_pulsanti_vecchi():
    ids = IDS
    vecchio = {"inline_keyboard": [[{"text": "👎", "callback_data": "stato:scartato:idealista:2"}]]}
    inline = {
        "inline_keyboard": [[{"text": "👎", "switch_inline_query_current_chat": "/scarta 1"}]]
    }
    assert comandi.id_citato({"reply_markup": vecchio}, ids) == "idealista:2"
    assert comandi.id_citato({"reply_markup": inline}, ids) == "idealista:1"
    url = "https://t.me/b?text=%2Fscarta%20idealista%3A2"
    link = {"inline_keyboard": [[{"text": "👎", "url": url}]]}
    assert comandi.id_citato({"reply_markup": link}, ids) == "idealista:2"
    assert comandi._solo_link(link) == []
    assert comandi.id_citato({"text": "✅ idealista:2 → scartato"}, ids) == "idealista:2"
    assert comandi.id_citato({"text": "niente"}, ids) is None
    assert comandi.id_citato(None, ids) is None


def test_comando_inserito_da_un_pulsante():
    """I pulsanti di prima mettevano ``@nomebot /scarta <id>`` nella casella: è un comando."""
    esito = comandi.interpreta(
        [
            messaggio(5, "@AgenteCasaBot /scarta idealista:1 troppo buio"),
            messaggio(6, "@AgenteCasaBot  /interessa 2"),
            messaggio(7, "@AgenteCasaBot ciao"),
        ],
        CHAT,
        IDS,
    )
    righe = [c.riga() for c in esito.comandi]
    assert [(r["immobile"], r["stato"], r.get("nota"), r["origine"]) for r in righe] == [
        ("idealista:1", "scartato", "troppo buio", "comando"),
        ("idealista:2", "interessante", None, "comando"),
    ]
    assert esito.risposte[:2] == ["✅ idealista:1 → scartato", "✅ idealista:2 → interessante"]
    assert "Scrivi /aiuto" in esito.risposte[2]


class PostFinto:
    def __init__(self, aggiornamenti, fallisce=()):
        self.chiamate = []
        self.aggiornamenti = aggiornamenti
        self.fallisce = set(fallisce)  # metodi a cui Telegram risponde con un errore

    def __call__(self, url, *, json, timeout):
        metodo = url.rsplit("/", 1)[1]
        self.chiamate.append((metodo, json))
        risultato = {}
        if metodo == "getUpdates":
            dopo = json.get("offset", 0)
            risultato = [a for a in self.aggiornamenti if a["update_id"] >= dopo]
        errore = metodo in self.fallisce

        class R:
            status_code = 400 if errore else 200

            def json(self_):
                if errore:
                    return {"ok": False, "description": "Bad Request: query is too old"}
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
    # Nessuna conferma esplicita: la conferma è la getUpdates del giro successivo.
    assert metodi == ["getUpdates", "answerCallbackQuery", "sendMessage"]
    assert "offset" not in post.chiamate[0][1]
    assert post.chiamate[-1][1]["disable_notification"] is True

    # Giro successivo: chiede solo gli aggiornamenti dopo il 6.
    post.chiamate.clear()
    assert main(["comandi", "--dati", str(cartella), "--env", str(env)]) == 0
    assert post.chiamate[0][1]["offset"] == 7
    assert len(comandi.leggi_comandi(cartella)) == 2
    assert "Comandi registrati: 0" in capsys.readouterr().out


def test_continuita_degli_update_id():
    avviso, info = comandi.controlla_continuita([messaggio(549, "/aiuto")], 542)
    assert avviso.startswith("::warning::Telegram: 6 aggiornamenti (da 543 a 548)")
    assert info is None
    assert comandi.controlla_continuita([messaggio(543, "/aiuto")], 542) == (None, None)
    assert comandi.controlla_continuita([messaggio(549, "/aiuto")], None) == (None, None)
    assert comandi.controlla_continuita([], 542) == (None, None)
    avviso, info = comandi.controlla_continuita([messaggio(10, "/aiuto")], 542)
    assert avviso is None and "10" in info
    esito = comandi.interpreta([messaggio(549, "/scarta 1")], CHAT, IDS, ultimo=542)
    assert len(esito.avvisi) == 1 and len(esito.comandi) == 1


def test_cli_comandi_buco_avvisa_e_registra(dati, monkeypatch, capsys):
    cartella, env = dati
    comandi.salva_ultimo_update(cartella, 542)
    monkeypatch.setattr("requests.post", PostFinto([messaggio(549, "/scarta 1")]))
    assert main(["comandi", "--dati", str(cartella), "--env", str(env)]) == 0
    err = capsys.readouterr().err
    assert "::warning::Telegram: 6 aggiornamenti (da 543 a 548)" in err
    assert [c["update_id"] for c in comandi.leggi_comandi(cartella)] == [549]
    assert comandi.ultimo_update(cartella) == 549

    # Anche in --prova.
    comandi.salva_ultimo_update(cartella, 542)
    assert main(["comandi", "--dati", str(cartella), "--env", str(env), "--prova"]) == 0
    assert "::warning::Telegram: 6 aggiornamenti" in capsys.readouterr().err


def test_cli_comandi_update_id_ripartito_non_e_un_buco(dati, monkeypatch, capsys):
    cartella, env = dati
    comandi.salva_ultimo_update(cartella, 542)
    # Telegram ripartito da un update_id più basso (finto: il client non filtra per offset).
    post = PostFinto([messaggio(10, "/scarta 1")])

    def senza_offset(url, *, json, timeout):
        return post(url, json={k: v for k, v in json.items() if k != "offset"}, timeout=timeout)

    monkeypatch.setattr("requests.post", senza_offset)
    assert main(["comandi", "--dati", str(cartella), "--env", str(env)]) == 0
    out, err = capsys.readouterr()
    assert "::warning::" not in err
    assert "non segue l'ultimo salvato" in out
    assert [c["update_id"] for c in comandi.leggi_comandi(cartella)] == [10]


def test_cli_comandi_update_riletti_senza_doppioni(dati, monkeypatch):
    cartella, env = dati
    post = PostFinto([messaggio(5, "/scarta 1"), pulsante(6, "stato:interessante:idealista:2")])
    monkeypatch.setattr("requests.post", post)
    assert main(["comandi", "--dati", str(cartella), "--env", str(env)]) == 0
    # telegram.json rimasto indietro (commit parziale): gli stessi update tornano.
    (cartella / comandi.FILE_STATO).unlink()
    post.chiamate.clear()
    assert main(["comandi", "--dati", str(cartella), "--env", str(env)]) == 0
    assert [c["update_id"] for c in comandi.leggi_comandi(cartella)] == [5, 6]
    assert comandi.ultimo_update(cartella) == 6
    # Nessuna risposta ripetuta per i comandi già registrati.
    assert [m for m, _ in post.chiamate] == ["getUpdates"]


def test_cli_comandi_pulsante_vecchio_non_fallisce(dati, monkeypatch, capsys):
    cartella, env = dati
    post = PostFinto([pulsante(6, "stato:scartato:idealista:2")], fallisce={"answerCallbackQuery"})
    monkeypatch.setattr("requests.post", post)
    assert main(["comandi", "--dati", str(cartella), "--env", str(env)]) == 0
    assert "::warning::" in capsys.readouterr().err
    assert [c["stato"] for c in comandi.leggi_comandi(cartella)] == ["scartato"]
    assert comandi.ultimo_update(cartella) == 6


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


@pytest.mark.parametrize("chat", [f"{CHAT}\n", f"{CHAT}\r\n", f" {CHAT} "])
def test_chat_id_con_a_capo_registra_i_pulsanti(chat):
    # Un segreto di GitHub incollato con l'a-capo: Telegram invia lo stesso, i pulsanti non
    # devono finire tra gli "ignorati da altre chat".
    esito = comandi.interpreta([pulsante(1, "stato:scartato:idealista:1")], chat, IDS)
    assert esito.ignorati == 0 and len(esito.comandi) == 1


def test_cli_comandi_segreto_con_a_capo(dati, monkeypatch, capsys):
    cartella, env = dati
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "1:x\n")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", f"{CHAT}\n")
    post = PostFinto([pulsante(6, "stato:scartato:idealista:2")])
    monkeypatch.setattr("requests.post", post)
    assert main(["comandi", "--dati", str(cartella), "--env", str(env)]) == 0
    assert comandi.leggi_comandi(cartella)[0]["stato"] == "scartato"
    assert telegram.configurazione(env)["TELEGRAM_CHAT_ID"] == CHAT


def test_cli_comandi_altre_chat_avvisa(dati, monkeypatch, capsys):
    cartella, env = dati
    post = PostFinto([pulsante(6, "stato:scartato:idealista:2", chat="99")])
    monkeypatch.setattr("requests.post", post)
    assert main(["comandi", "--dati", str(cartella), "--env", str(env)]) == 0
    assert "::warning::Telegram: 1 messaggi o pulsanti ignorati" in capsys.readouterr().err
    assert comandi.leggi_comandi(cartella) == []


# --- messaggio del pulsante aggiornato dopo la registrazione ------------------------------------

TESTO = "80/100 · Trilocale\nidealista:2"
ENTITA = [{"type": "bold", "offset": 0, "length": 6}, {"type": "code", "offset": 19, "length": 11}]
TASTIERA = {
    "inline_keyboard": [
        [
            {"text": "👍 Interessa", "callback_data": "stato:interessante:idealista:2"},
            {"text": "👎 Scarta", "callback_data": "stato:scartato:idealista:2"},
        ],
        [{"text": "Apri su idealista", "url": "https://www.idealista.it/immobile/2/"}],
    ]
}
ORA = datetime(2026, 12, 4, 11, 45, tzinfo=UTC)  # 12:45 in Italia


def pulsante_su_messaggio(update_id, dati, message_id=77):
    a = pulsante(update_id, dati)
    a["callback_query"]["message"].update(
        message_id=message_id, text=TESTO, entities=ENTITA, reply_markup=TASTIERA
    )
    return a


def test_da_modificare_ultimo_pulsante_per_messaggio():
    esito = comandi.interpreta(
        [
            pulsante_su_messaggio(6, "stato:interessante:idealista:2"),
            pulsante_su_messaggio(7, "stato:scartato:idealista:2"),  # ci ha ripensato
            pulsante_su_messaggio(8, "stato:interessante:idealista:1", message_id=78),
            pulsante(9, "stato:scartato:idealista:1"),  # senza message_id: niente da modificare
            pulsante_su_messaggio(10, "stato:boh:idealista:1", message_id=79),  # non valido
        ],
        CHAT,
        IDS,
    )
    modifiche = esito.da_modificare(set())
    assert [(m.message_id, m.stato) for m in modifiche] == [(77, "scartato"), (78, "interessante")]
    m = modifiche[0]
    assert m.testo_nuovo(ORA) == TESTO + "\n\n👎 Scartato, registrato il 4/12 alle 12:45"
    assert m.entita == ENTITA
    # Spariscono 👍/👎, il link all'annuncio resta.
    assert m.tastiera == [TASTIERA["inline_keyboard"][1]]
    # Comandi già registrati in un giro precedente: nessuna modifica.
    assert [m.message_id for m in esito.da_modificare({6, 7})] == [78]
    assert comandi.etichetta_stato("da_visitare") == "✅ Da visitare"


def test_cli_comandi_modifica_il_messaggio_del_pulsante(dati, monkeypatch):
    cartella, env = dati
    post = PostFinto([pulsante_su_messaggio(6, "stato:scartato:idealista:2")])
    monkeypatch.setattr("requests.post", post)
    assert main(["comandi", "--dati", str(cartella), "--env", str(env)]) == 0
    assert [c["stato"] for c in comandi.leggi_comandi(cartella)] == ["scartato"]
    metodi = [m for m, _ in post.chiamate]
    assert metodi == ["getUpdates", "answerCallbackQuery", "editMessageText"]
    modifica = post.chiamate[-1][1]
    assert (modifica["chat_id"], modifica["message_id"]) == (int(CHAT), 77)
    assert modifica["text"].startswith(TESTO + "\n\n👎 Scartato, registrato il ")
    assert modifica["entities"] == ENTITA
    assert modifica["reply_markup"] == {"inline_keyboard": [TASTIERA["inline_keyboard"][1]]}

    # Gli stessi update riletti (telegram.json rimasto indietro): nessuna seconda modifica.
    (cartella / comandi.FILE_STATO).unlink()
    post.chiamate.clear()
    assert main(["comandi", "--dati", str(cartella), "--env", str(env)]) == 0
    assert [m for m, _ in post.chiamate] == ["getUpdates"]


def test_cli_comandi_modifica_rifiutata_e_un_avviso(dati, monkeypatch, capsys):
    cartella, env = dati
    post = PostFinto(
        [pulsante_su_messaggio(6, "stato:scartato:idealista:2")], fallisce={"editMessageText"}
    )
    monkeypatch.setattr("requests.post", post)
    assert main(["comandi", "--dati", str(cartella), "--env", str(env)]) == 0
    assert "::warning::Telegram editMessageText" in capsys.readouterr().err
    assert [c["stato"] for c in comandi.leggi_comandi(cartella)] == ["scartato"]
    assert comandi.ultimo_update(cartella) == 6


def test_modifica_messaggio_senza_testo_e_gia_uguale():
    chiamate = []

    def post(url, *, json, timeout):
        chiamate.append((url.rsplit("/", 1)[1], json))

        class R:
            status_code = 400

            def json(self_):
                return {
                    "ok": False,
                    "description": "Bad Request: message is not modified: specified new "
                    "message content and reply markup are exactly the same",
                }

        return R()

    client = telegram.ClientTelegram("1:x", post)
    client.modifica_messaggio(42, 77, None, [], [])  # nessun errore: era già così
    assert chiamate == [
        (
            "editMessageReplyMarkup",
            {"chat_id": 42, "message_id": 77, "reply_markup": {"inline_keyboard": []}},
        )
    ]
