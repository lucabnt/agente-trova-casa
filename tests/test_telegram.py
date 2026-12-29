"""Notifiche Telegram con un finto ``post``: nessuna rete (D14)."""

import json
import traceback
from datetime import UTC, datetime
from pathlib import Path

import pytest
import requests
import yaml

from agente_casa import comandi, link_email, telegram
from agente_casa.cli import main
from agente_casa.sorgenti import leggi_eml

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


class PostIntermittente(PostFinto):
    """Fallisce le prime chiamate (eccezione o risposta d'errore) e poi risponde normalmente."""

    def __init__(self, guasti):
        super().__init__()
        self.guasti = list(guasti)
        self.tentativi = 0

    def __call__(self, url, *, json, timeout):
        self.tentativi += 1
        if self.guasti:
            guasto = self.guasti.pop(0)
            if isinstance(guasto, Exception):
                raise guasto
            return guasto
        return super().__call__(url, json=json, timeout=timeout)


def test_riprova_dopo_errori_di_rete_429_e_5xx(monkeypatch):
    attese = []
    monkeypatch.setattr(telegram, "_attendi", attese.append)
    troppe = Risposta({"ok": False, "parameters": {"retry_after": 20}}, 429)
    post = PostIntermittente(
        [requests.ConnectionError("Connection reset by peer"), troppe, Risposta({}, 502)]
    )
    telegram.ClientTelegram(TOKEN, post).invia("42", "ciao")
    assert post.testi() == ["ciao"]
    assert attese == [5, 20, 45]


def test_rete_assente_errore_senza_token(monkeypatch):
    monkeypatch.setattr(telegram, "_attendi", lambda _: None)
    guasto = requests.ConnectionError(f"Max retries exceeded with url: /bot{TOKEN}/sendMessage")
    post = PostIntermittente([guasto] * 10)
    with pytest.raises(telegram.ErroreTelegram, match="errore di rete") as e:
        telegram.ClientTelegram(TOKEN, post).invia("42", "ciao")
    assert post.tentativi == len(telegram.ATTESE) + 1
    assert TOKEN not in "".join(traceback.format_exception(e.value))


def test_errori_definitivi_e_conferme_non_si_riprovano(monkeypatch):
    attese = []
    monkeypatch.setattr(telegram, "_attendi", attese.append)
    post = PostIntermittente([Risposta({"ok": False, "description": "Bad Request"}, 400)])
    with pytest.raises(telegram.ErroreTelegram, match="Bad Request"):
        telegram.ClientTelegram(TOKEN, post).invia("42", "ciao")
    post = PostIntermittente([requests.ReadTimeout("lento")])
    assert telegram.ClientTelegram(TOKEN, post).rispondi_pulsante("q", "ok") is False
    assert attese == []


def test_invia_pulsanti_che_copiano_il_comando():
    """Niente ricerca inline: con il bot letto una volta all'ora resterebbe in attesa e
    Telegram non lascerebbe inviare il messaggio. Niente link t.me/<bot>?text=: su Android non
    scrive il testo nella chat già aperta."""
    post = PostFinto()
    client = telegram.ClientTelegram(TOKEN, post)
    link = [("Apri", "https://example.org/1")]
    client.invia("42", "ciao", link, azioni=[("👎 Scarta", "/scarta idealista:1")])
    assert len(post.chiamate) == 1
    assert post.chiamate[0][1]["reply_markup"] == {
        "inline_keyboard": [
            [{"text": "👎 Scarta", "copy_text": {"text": "/scarta idealista:1"}}],
            [{"text": "Apri", "url": "https://example.org/1"}],
        ]
    }


def test_comando_del_pulsante_anche_dei_messaggi_vecchi():
    url = "https://t.me/casa_bot?text=%2Fscarta%20idealista%3A1"
    assert telegram.comando_del_pulsante({"url": url}) == "/scarta idealista:1"
    assert telegram.comando_del_pulsante({"copy_text": {"text": "/scarta 1"}}) == "/scarta 1"
    assert telegram.comando_del_pulsante({"url": "https://example.org/1?text=x"}) is None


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
    prima, titolo = m.testo.splitlines()[:2]
    assert prima == "📉 <b>Ribasso</b> da 120.000 € · <b>90/100</b> #avviso"
    assert titolo == "Trilocale &lt;con&gt; terrazzo" and "100.000 €" in m.testo
    assert "prezzo_mq_vs_zona" in m.testo and "box: no" not in m.testo
    assert m.pulsanti == [("Apri su idealista", "https://www.idealista.it/immobile/1/")]
    # In coda, dopo l'id, come rispondere; senza un altro id che id_citato potrebbe leggere.
    assert m.testo.splitlines()[-2:] == ["<code>idealista:1</code>", telegram.SUGGERIMENTO_RISPOSTA]
    assert comandi.id_citato({"text": m.testo}, {"idealista:1": "idealista:1"}) == "idealista:1"


PALLINI = {"verde": 50, "giallo": 45}


@pytest.mark.parametrize(
    ("riga_", "immobile", "atteso"),
    [
        (riga(punteggio=52), None, "🏠 <b>Nuovo</b> · 🟢 <b>52/100</b> #avviso"),
        (riga(punteggio=45), {}, "🏠 <b>Nuovo</b> · 🟡 <b>45/100</b> #avviso"),
        (riga(punteggio=41), None, "🏠 <b>Nuovo</b> · ⚪ <b>41/100</b> #avviso"),
        (
            riga(punteggio=41),
            {"prezzo_precedente": {"valore": 95_000}},
            "🔁 <b>Nuovo prezzo</b>, era 95.000 € · ⚪ <b>41/100</b> #avviso",
        ),
        (
            riga(punteggio=80, categoria="asta"),
            {"prezzo_precedente": {"valore": 120_000}},
            "⚖️ <b>Asta</b> · ribasso da 120.000 € · 🟢 <b>80/100</b> #avviso",
        ),
    ],
)
def test_intestazione_avviso(riga_, immobile, atteso):
    assert telegram.intestazione_avviso(riga_, immobile, PALLINI) == atteso


def test_notifica_usa_i_pallini_della_categoria(tmp_path):
    (tmp_path / telegram.FILE_REGISTRO).touch()
    inviati = []
    punteggi = {
        "criteri": {
            "mercato": {"pallini": PALLINI},
            "asta": {"pallini": {"verde": 85, "giallo": 80}},
        },
        "immobili": [
            riga("idealista:1", punteggio=60),
            riga("idealista:2", punteggio=60, categoria="asta"),
        ],
    }
    telegram.notifica(tmp_path, punteggi, ORA, lambda t, p, s, a: inviati.append((t, s)))
    assert ["🟢" in t for t, _ in inviati] == [True, False]
    assert ["⚪" in t for t, _ in inviati] == [False, True]
    assert [s for _, s in inviati] == [False, False]  # gli avvisi suonano


def test_primo_giro_registra_senza_inviare_poi_solo_le_novita(tmp_path):
    inviati = []

    def invia(testo, pulsanti, silenzioso, azioni):
        inviati.append(testo)

    punteggi = {"immobili": [riga("idealista:1"), riga("idealista:2")]}
    esito = telegram.notifica(tmp_path, punteggi, ORA, invia)
    assert esito.primo_giro and len(inviati) == 1 and "2 immobili" in inviati[0]
    assert inviati[0].startswith("⚙️ <b>Notifiche attive</b> #sistema")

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
    assert "Altri 3 immobili" in inviati[-1] and "#sistema" in inviati[-1]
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
    assert m.testo == "📄 <b>Dossier</b> · Trilocale a Arlo #dossier\nLuminoso &amp; economico."
    assert m.pulsanti == [("Apri su GitHub", "https://github.com/x/blob/y")]
    assert not m.silenzioso
    report = telegram.messaggio_file(
        "report/2026-11-28.md", "# Riepilogo\n" + "parola " * 400, None
    )
    assert report.testo.startswith("📊 <b>Report</b> · Riepilogo #report\n")
    assert report.testo.endswith("…") and report.silenzioso
    settimana = telegram.messaggio_file("report/settimana-2026-W49.md", "# Settimana 49", None)
    assert settimana.testo.startswith("📅 <b>Report settimanale</b> · Settimana 49 #report")


def test_messaggio_file_di_un_dossier_ha_i_link_agli_annunci(tmp_path):
    url = "https://www.idealista.it/immobile/1/"
    immobile = {
        "id": "idealista:1",
        "inserzioni": [
            {"portale": "idealista", "online": True, "url": url},
            {"portale": "casait", "online": False, "url": "https://www.casa.it/immobili/2/"},
            {"portale": "immobiliare", "online": True, "url": None},
        ],
    }
    (tmp_path / "immobili").mkdir()
    (tmp_path / "immobili" / "idealista_1.json").write_text(json.dumps(immobile), encoding="utf-8")
    github = ("Apri su GitHub", "https://github.com/x")
    m = telegram.messaggio_file("dossier/idealista_1.md", "# T", github[1], dati=tmp_path)
    assert m.pulsanti == [("Apri su idealista", url), github]
    assert m.azioni == [
        ("👍 Interessa", "/interessa idealista:1"),
        ("👎 Scarta", "/scarta idealista:1"),
    ]
    # Scheda assente: resta il link al file.
    m = telegram.messaggio_file("dossier/idealista_9.md", "# T", github[1], dati=tmp_path)
    assert m.pulsanti == [github] and m.azioni == []
    # Un report non riguarda un solo immobile.
    assert telegram.messaggio_file("report/idealista_1.md", "# T", None, dati=tmp_path).azioni == []


def test_cli_notifica_file_manda_i_pulsanti_del_dossier(tmp_path, monkeypatch):
    for v in telegram.VARIABILI:
        monkeypatch.delenv(v, raising=False)
    monkeypatch.chdir(tmp_path)
    Path(".env").write_text(f"TELEGRAM_BOT_TOKEN={TOKEN}\nTELEGRAM_CHAT_ID=42\n", encoding="utf-8")
    Path("data/immobili").mkdir(parents=True)
    scheda = {"id": "idealista:1", "inserzioni": []}
    Path("data/immobili/idealista_1.json").write_text(json.dumps(scheda), encoding="utf-8")
    Path("dossier").mkdir()
    Path("dossier/idealista_1.md").write_text("# T\n\n## In breve\nOk.", encoding="utf-8")
    post = PostFinto({"sendMessage": {}})
    monkeypatch.setattr("requests.post", post)
    assert main(["notifica-file", "dossier/idealista_1.md"]) == 0
    assert post.chiamate[-1][1]["disable_notification"] is False
    righe = post.chiamate[-1][1]["reply_markup"]["inline_keyboard"]
    assert telegram.SUGGERIMENTO_RISPOSTA in post.chiamate[-1][1]["text"]
    assert [p["copy_text"]["text"] for p in righe[0]] == [
        "/interessa idealista:1",
        "/scarta idealista:1",
    ]


def test_messaggio_file_usa_l_ultimo_in_breve():
    testo = (
        "# Riepilogo del 2026-11-29\n## 07:00\n### In breve\nPrimo giro.\n### Errori\nNessuno.\n"
        "## 13:00\n### In breve\nSecondo **giro**.\n### Aste\nUna."
    )
    m = telegram.messaggio_file("report/2026-11-29.md", testo, None)
    assert m.testo == "📊 <b>Report</b> · Riepilogo del 2026-11-29 #report\nSecondo <b>giro</b>."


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
    assert post.chiamate[-1][0] == "sendMessage"
    assert post.chiamate[-1][1]["chat_id"] == "42"
    assert TOKEN not in capsys.readouterr().out


IMMOBILIARE = RADICE / "tests/fixtures/immobiliare"
LINK = "https://clicks.immobiliare.it/redatto/link-1"


def test_link_email_un_link_per_annuncio():
    file = IMMOBILIARE / "20261126-piu-annunci.eml"
    attesi = json.loads(file.with_suffix(".expected.json").read_text(encoding="utf-8"))["annunci"]
    link = link_email.raccogli([leggi_eml(file)])
    assert set(link) == {a["id"] for a in attesi}
    assert len(set(link.values())) == len(attesi) > 1
    assert all(u.startswith("https://clicks.immobiliare.it/") for u in link.values())
    # Gli altri portali hanno già il link all'annuncio.
    altro = next((RADICE / "tests/fixtures/idealista").glob("*.eml"))
    assert link_email.raccogli([leggi_eml(altro)]) == {}


def config_con(cartella, valore):
    cartella.mkdir(exist_ok=True)
    criteri = (RADICE / "config/criteri.example.yaml").read_text(encoding="utf-8")
    criteri = criteri.replace("link_email: false", f"link_email: {valore}")
    (cartella / "criteri.yaml").write_text(criteri, encoding="utf-8")
    return cartella


@pytest.mark.parametrize("valore", ["true", "false"])
def test_consolida_scrive_i_link_solo_se_attivo_e_mai_nei_dati(tmp_path, valore):
    config = config_con(tmp_path / "config", valore)
    dati, file = tmp_path / "data", tmp_path / "tmp" / "link.json"
    argomenti = ["consolida", str(IMMOBILIARE / "20261124-nuovo.eml"), "--dati", str(dati)]
    argomenti += ["--config", str(config), "--link-email", str(file)]
    assert main(argomenti) == 0
    assert file.exists() is (valore == "true")
    if valore == "true":
        # Email già elaborata: il link si raccoglie di nuovo.
        file.unlink()
        assert main(argomenti) == 0
        assert len(link_email.leggi(file)) == 1
    for f in dati.rglob("*"):
        assert f.is_dir() or "clicks.immobiliare" not in f.read_text(encoding="utf-8")


def test_link_email_mai_nei_dati_o_in_un_repository(tmp_path, capsys):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    dati = tmp_path / "data"
    eml = str(IMMOBILIARE / "20261124-nuovo.eml")
    for vietato in (dati / "link.json", tmp_path / "repo" / "x" / "link.json"):
        assert main(["consolida", eml, "--dati", str(dati), "--link-email", str(vietato)]) == 2
        assert not vietato.exists()
    assert "link personali" in capsys.readouterr().err
    assert not dati.exists()


def dati_immobiliare(cartella):
    (cartella / telegram.FILE_REGISTRO).touch()
    (cartella / "immobili").mkdir()
    ins = {"id": "immobiliare:h-1", "portale": "immobiliare", "online": True, "url": None}
    (cartella / "immobili" / "immobiliare_h-1.json").write_text(
        json.dumps({"inserzioni": [ins]}), encoding="utf-8"
    )
    return {"immobili": [riga("immobiliare:h-1")]}


def test_notifica_con_link_email(tmp_path, capsys):
    punteggi = dati_immobiliare(tmp_path)
    link = {"immobiliare:h-1": LINK}
    telegram.notifica(tmp_path, punteggi, ORA, None, link_email=link)
    prova = capsys.readouterr().out
    assert "link personale" in prova and LINK not in prova
    inviati = []
    telegram.notifica(
        tmp_path, punteggi, ORA, lambda t, p, s, a: inviati.append(p), link_email=link
    )
    assert inviati == [[("Apri su immobiliare (link dell'email)", LINK)]]
    assert LINK not in (tmp_path / telegram.FILE_REGISTRO).read_text(encoding="utf-8")


def test_link_email_rifiutato_non_blocca_la_notifica(tmp_path):
    punteggi = dati_immobiliare(tmp_path)
    inviati = []

    def invia(testo, pulsanti, silenzioso, azioni):
        if pulsanti:
            raise telegram.ErroreTelegram("BUTTON_URL_INVALID")
        inviati.append(testo)

    telegram.notifica(tmp_path, punteggi, ORA, invia, link_email={"immobiliare:h-1": LINK})
    assert len(inviati) == 1


def test_errore_telegram_senza_link():
    post = PostFinto(status_code=400, errore=f"button URL '{LINK}' is invalid")
    with pytest.raises(telegram.ErroreTelegram) as e:
        telegram.ClientTelegram(TOKEN, post).invia("42", "ciao", [("Apri", LINK)])
    assert LINK not in str(e.value) and "<link>" in str(e.value)


def test_notifica_da_riga_di_comando_usa_i_link_solo_se_attivo(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    for valore, atteso in (("false", False), ("true", True)):
        dati = tmp_path / valore
        dati.mkdir()
        punteggi = dati_immobiliare(dati)
        (dati / "punteggi.json").write_text(json.dumps(punteggi), encoding="utf-8")
        file = tmp_path / "link.json"
        link_email.scrivi(file, {"immobiliare:h-1": LINK})
        post = PostFinto()
        monkeypatch.setattr("requests.post", post)
        config = config_con(tmp_path / f"config-{valore}", valore)
        argomenti = ["notifica", "--dati", str(dati), "--config", str(config)]
        argomenti += ["--env", str(tmp_path / ".env"), "--link-email", str(file)]
        argomenti += ["--decisioni", str(tmp_path / "decisioni.yaml")]
        assert main(argomenti) == 0
        assert (LINK in json.dumps(post.chiamate)) is atteso


def test_workflow_elimina_i_link_email():
    sync = yaml.safe_load((RADICE / ".github/workflows/sync.yml").read_text(encoding="utf-8"))
    passi = sync["jobs"]["sync"]["steps"]
    usano = [p for p in passi if "--link-email" in p.get("run", "")]
    assert len(usano) == 2
    assert all('--link-email "$RUNNER_TEMP/link-email.json"' in p["run"] for p in usano)
    pulizia = next(p for p in passi if p.get("name") == "Elimina i link delle email")
    assert pulizia["if"] == "always()" and passi.index(pulizia) > passi.index(usano[-1])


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
