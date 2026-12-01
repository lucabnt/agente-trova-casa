"""Notifiche Telegram con un finto ``post``: nessuna rete (D14)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

from agente_casa import telegram
from agente_casa.cli import main

RADICE = Path(__file__).parent.parent
TOKEN = "123:segreto"


class Risposta:
    def __init__(self, dati, status_code=200):
        self._dati, self.status_code = dati, status_code

    def json(self):
        return self._dati


class PostFinto:
    def __init__(self, risultati=None, status_code=200, errore=None):
        self.chiamate = []
        self.risultati = risultati or {}
        self.status_code = status_code
        self.errore = errore

    def __call__(self, url, *, json, timeout):
        metodo = url.rsplit("/", 1)[1]
        self.chiamate.append((metodo, json))
        if self.status_code != 200:
            return Risposta({"ok": False, "description": self.errore}, self.status_code)
        return Risposta({"ok": True, "result": self.risultati.get(metodo, {})})

    def testi(self):
        return [d["text"] for m, d in self.chiamate if m == "sendMessage"]


def riga(id_="idealista:1", prezzo=100_000, punteggio=90, **altro):
    return {
        "id": id_,
        "categoria": "mercato",
        "esito": "ok",
        "punteggio": punteggio,
        "massimo": 95,
        "sopra_soglia": ["riepilogo", "indagine", "notifica"],
        "comune": "Arlo",
        "titolo": "Trilocale <con> terrazzo",
        "prezzo": prezzo,
        "mq": 80,
        "motivi": ["prezzo_mq_vs_zona: 0.8 (+30/30)", "box: no (+0/10)"],
        "da_verificare": ["classe: mancante"],
        "scartato_da": [],
        **altro,
    }


ORA = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)


def test_invia_con_pulsanti_e_errori_senza_token():
    post = PostFinto()
    client = telegram.ClientTelegram(TOKEN, post)
    client.invia("42", "ciao", [("Apri", "https://example.org/1")], silenzioso=True)
    metodo, dati = post.chiamate[0]
    assert metodo == "sendMessage" and dati["chat_id"] == "42"
    assert dati["disable_notification"] is True and dati["parse_mode"] == "HTML"
    assert dati["reply_markup"] == {
        "inline_keyboard": [[{"text": "Apri", "url": "https://example.org/1"}]]
    }

    rotto = telegram.ClientTelegram(TOKEN, PostFinto(status_code=401, errore="Unauthorized"))
    with pytest.raises(telegram.ErroreTelegram, match="token del bot") as e:
        rotto.invia("42", "ciao")
    assert TOKEN not in str(e.value)


def test_chat_recenti():
    aggiornamenti = [
        {"message": {"chat": {"id": 7, "first_name": "A"}}},
        {"edited_message": {"chat": {"id": 7, "first_name": "A"}}},
    ]
    client = telegram.ClientTelegram(TOKEN, PostFinto({"getUpdates": aggiornamenti}))
    assert [c["id"] for c in client.chat_recenti()] == [7]


@pytest.mark.parametrize(
    ("ora_utc", "atteso"),
    [(22, True), (5, True), (6, False), (12, False)],  # novembre: Roma = UTC+1
)
def test_silenzio_notturno(ora_utc, atteso):
    ora = datetime(2026, 11, 28, ora_utc, 30, tzinfo=UTC)
    assert telegram.in_silenzio(ora, ["23:00", "07:00"]) is atteso
    assert telegram.in_silenzio(ora, None) is False


def test_scegli():
    punteggi = {
        "immobili": [
            riga("idealista:1"),
            riga("idealista:2", sopra_soglia=["riepilogo"]),
            riga("idealista:3", esito="scartato"),
            riga("idealista:4"),
            riga("idealista:5", suggerimento=True),
        ]
    }
    scelti = telegram.scegli(punteggi, {"idealista:4@100000"})
    assert [r["id"] for r in scelti] == ["idealista:1"]


def test_messaggio():
    immobile = {
        "prezzo_precedente": {"valore": 120_000},
        "inserzioni": [
            {"portale": "idealista", "online": True, "url": "https://www.idealista.it/immobile/1/"},
            {"portale": "immobiliare", "online": True},
        ],
    }
    m = telegram.messaggio(riga(), immobile)
    assert "<b>90/100</b> · Trilocale &lt;con&gt; terrazzo" in m.testo
    assert "100.000 €" in m.testo and "ribasso da 120.000 €" in m.testo
    assert "prezzo_mq_vs_zona" in m.testo and "box: no" not in m.testo
    assert m.pulsanti == [("Apri su idealista", "https://www.idealista.it/immobile/1/")]


def test_primo_giro_registra_senza_inviare_poi_solo_le_novita(tmp_path):
    inviati = []

    def invia(testo, pulsanti, silenzioso, azioni):
        inviati.append(testo)

    punteggi = {"immobili": [riga("idealista:1"), riga("idealista:2")]}
    esito = telegram.notifica(tmp_path, punteggi, ORA, invia)
    assert esito.primo_giro and len(inviati) == 1 and "2 immobili" in inviati[0]

    # Stessi dati: nulla di nuovo.
    inviati.clear()
    assert telegram.notifica(tmp_path, punteggi, ORA, invia).inviate == []
    assert inviati == []

    # Un ribasso e un immobile nuovo: due messaggi, registrati.
    punteggi = {
        "immobili": [riga("idealista:1", prezzo=90_000), riga("idealista:2"), riga("idealista:3")]
    }
    esito = telegram.notifica(tmp_path, punteggi, ORA, invia)
    assert esito.inviate == ["idealista:1", "idealista:3"] and len(inviati) == 2
    assert telegram.leggi_registro(tmp_path) >= {"idealista:1@90000", "idealista:3@100000"}


def test_massimo_per_giro(tmp_path):
    (tmp_path / telegram.FILE_REGISTRO).touch()
    inviati = []
    punteggi = {"immobili": [riga(f"idealista:{i}") for i in range(13)]}
    esito = telegram.notifica(tmp_path, punteggi, ORA, lambda t, p, s, a: inviati.append(t))
    assert len(esito.inviate) == telegram.MASSIMO_PER_GIRO
    assert len(esito.registrate_senza_invio) == 3
    assert "altri 3 immobili" in inviati[-1]
    assert (
        telegram.notifica(tmp_path, punteggi, ORA, lambda t, p, s, a: inviati.append(t)).inviate
        == []
    )


def test_prova_non_scrive_nulla(tmp_path, capsys):
    (tmp_path / telegram.FILE_REGISTRO).touch()
    esito = telegram.notifica(tmp_path, {"immobili": [riga()]}, ORA, None)
    assert esito.inviate == ["idealista:1"]
    assert "90/100" in capsys.readouterr().out
    assert (tmp_path / telegram.FILE_REGISTRO).read_text(encoding="utf-8") == ""


def test_messaggio_file():
    testo = "# Trilocale a Arlo\n\nID: x\n\n## In breve\nLuminoso & economico.\n\n## Dati\nAltro"
    m = telegram.messaggio_file("dossier/idealista_1.md", testo, "https://github.com/x/blob/y")
    assert m.testo == "📄 <b>Trilocale a Arlo</b>\nLuminoso &amp; economico."
    assert m.pulsanti == [("Apri su GitHub", "https://github.com/x/blob/y")]
    report = telegram.messaggio_file(
        "report/2026-11-28.md", "# Riepilogo\n" + "parola " * 400, None
    )
    assert report.testo.startswith("🗒️ <b>Riepilogo</b>") and report.testo.endswith("…")


def test_messaggio_file_di_un_dossier_ha_i_link_agli_annunci(tmp_path):
    url = "https://www.idealista.it/immobile/1/"
    immobile = {
        "inserzioni": [
            {"portale": "idealista", "online": True, "url": url},
            {"portale": "casait", "online": False, "url": "https://www.casa.it/immobili/2/"},
            {"portale": "immobiliare", "online": True, "url": None},
        ]
    }
    (tmp_path / "immobili").mkdir()
    (tmp_path / "immobili" / "idealista_1.json").write_text(json.dumps(immobile), encoding="utf-8")
    github = ("Apri su GitHub", "https://github.com/x")
    m = telegram.messaggio_file("dossier/idealista_1.md", "# T", github[1], dati=tmp_path)
    assert m.pulsanti == [("Apri su idealista", url), github]
    # Scheda assente: resta il link al file.
    m = telegram.messaggio_file("dossier/idealista_9.md", "# T", github[1], dati=tmp_path)
    assert m.pulsanti == [github]


def test_messaggio_file_usa_l_ultimo_in_breve():
    testo = (
        "# Riepilogo del 2026-11-29\n## 07:00\n### In breve\nPrimo giro.\n### Errori\nNessuno.\n"
        "## 13:00\n### In breve\nSecondo **giro**.\n### Aste\nUna."
    )
    m = telegram.messaggio_file("report/2026-11-29.md", testo, None)
    assert m.testo == "🗒️ <b>Riepilogo del 2026-11-29</b>\nSecondo <b>giro</b>."


def test_markdown_in_html():
    testo = (
        "> **Attenzione:** `data/indice.json` è vecchio,\n"
        "> controlla la sincronizzazione.\n"
        "\n"
        "## Immobili da approfondire\n"
        "Nessuno: nessun immobile ha\n"
        "`indagine` in `sopra_soglia`.\n"
        "- `idealista:1` Trilocale · 90.000 € · 48/68 · *sotto soglia*\n"
        "  indagine.\n"
        "- [dossier](https://github.com/x/blob/y/dossier/idealista_1.md) a < b & c\n"
        "\n"
        "| Portale | Email |\n"
        "|---|---:|\n"
        "| idealista | 3 |\n"
    )
    assert telegram.markdown_in_html(testo) == (
        "<blockquote><b>Attenzione:</b> <code>data/indice.json</code> è vecchio, "
        "controlla la sincronizzazione.</blockquote>\n"
        "\n"
        "<b>Immobili da approfondire</b>\n"
        "Nessuno: nessun immobile ha <code>indagine</code> in <code>sopra_soglia</code>.\n"
        "• <code>idealista:1</code> Trilocale · 90.000 € · 48/68 · <i>sotto soglia</i> indagine.\n"
        '• <a href="https://github.com/x/blob/y/dossier/idealista_1.md">dossier</a> '
        "a &lt; b &amp; c\n"
        "\n"
        "Portale · Email\n"
        "idealista · 3"
    )


def test_markdown_in_html_lascia_gli_underscore():
    assert telegram.markdown_in_html("file idealista_1_2.md e 2 * 3 * 4") == (
        "file idealista_1_2.md e 2 * 3 * 4"
    )


def test_cli_senza_configurazione(tmp_path, monkeypatch, capsys):
    for v in telegram.VARIABILI:
        monkeypatch.delenv(v, raising=False)
    (tmp_path / "punteggi.json").write_text(json.dumps({"immobili": [riga()]}), encoding="utf-8")
    env = str(tmp_path / ".env")
    assert main(["notifica", "--dati", str(tmp_path), "--config", str(tmp_path), "--env", env]) == 0
    assert "non configurato" in capsys.readouterr().out
    assert not (tmp_path / telegram.FILE_REGISTRO).exists()
    assert main(["notifica-file", "x.md", "--env", env]) == 0
    assert main(["telegram-prova", "--env", env]) == 1
    assert "@BotFather" in capsys.readouterr().err


def test_cli_prova_trova_la_chat(tmp_path, monkeypatch, capsys):
    for v in telegram.VARIABILI:
        monkeypatch.delenv(v, raising=False)
    env = tmp_path / ".env"
    env.write_text(f"TELEGRAM_BOT_TOKEN={TOKEN}\n", encoding="utf-8")
    post = PostFinto({"getUpdates": [{"message": {"chat": {"id": 42}}}]})
    monkeypatch.setattr("requests.post", post)
    assert main(["telegram-prova", "--env", str(env)]) == 0
    assert "TELEGRAM_CHAT_ID=42" in env.read_text(encoding="utf-8")
    assert post.chiamate[-1][1]["chat_id"] == "42"
    assert TOKEN not in capsys.readouterr().out


def test_workflow_telegram_facoltativo():
    sync = yaml.safe_load((RADICE / ".github/workflows/sync.yml").read_text(encoding="utf-8"))
    passo = next(
        p
        for p in sync["jobs"]["sync"]["steps"]
        if p.get("name", "").startswith("Notifiche Telegram")
    )
    assert passo["continue-on-error"] is True
    assert "agente-casa notifica" in passo["run"]
    notify = yaml.safe_load((RADICE / ".github/workflows/notify.yml").read_text(encoding="utf-8"))
    assert notify["jobs"]["notify"]["if"] == "github.event.repository.private"
    assert notify["permissions"] == {"contents": "read"}
