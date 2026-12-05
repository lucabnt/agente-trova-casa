"""Luoghi di fantasia negli esempi (`sanifica --luoghi`).

Gli esempi sono già di fantasia: qui fanno da email "reali" e si sostituiscono con altri luoghi
di fantasia. I campi strutturati devono restare gli stessi.
"""

import email
import email.policy
from pathlib import Path

import pytest

from agente_casa.cli import annunci_json, main
from agente_casa.luoghi import DESCRIZIONE_SEGNAPOSTO, ErroreLuoghi, Luoghi
from agente_casa.parsers import elabora
from agente_casa.privacy import carica_dati_personali, problemi
from agente_casa.sanifica import Ricerche, sanifica_messaggio

FIXTURES = Path(__file__).parent / "fixtures"
ESEMPI = sorted(FIXTURES.glob("*/*.eml"))

SOSTITUZIONI = {
    "Arlo": "Brenno",
    "Corte Albana": "Villa Serena",
    "Gavessano": "Pratolungo",
    "Valdora": "Montefiore",
    "(VD)": "(MF)",
    "Agenzia Alfa Srl": "Agenzia Omega Srl",
}
# Cambiano per costruzione: testi che contengono i luoghi, ID, link e descrizioni.
CAMPI_CHE_CAMBIANO = {"id", "titolo", "indirizzo", "comune", "zona", "descrizione", "url"}
CAMPI_CHE_CAMBIANO |= {"foto", "agenzia", "tipologia", "asta"}


def _leggi(dati: bytes):
    return email.message_from_bytes(dati, policy=email.policy.default)


def _luoghi() -> Luoghi:
    return Luoghi(SOSTITUZIONI, b"chiave di prova")


@pytest.mark.parametrize("percorso", ESEMPI, ids=lambda p: f"{p.parent.name}/{p.stem}")
def test_campi_strutturati_invariati(percorso):
    luoghi = _luoghi()
    prima = _leggi(percorso.read_bytes())
    dopo = _leggi(sanifica_messaggio(prima, (), Ricerche(), luoghi).as_bytes())
    a, b = elabora(prima, percorso.name), elabora(dopo, percorso.name)
    assert (a.portale, a.tipo.nome, a.errore) == (b.portale, b.tipo.nome, b.errore)
    assert len(a.annunci) == len(b.annunci)
    for x, y in zip(annunci_json(a.annunci), annunci_json(b.annunci), strict=True):
        for campo in x.keys() - CAMPI_CHE_CAMBIANO:
            assert x[campo] == y[campo], campo
        assert x["tipologia"].get("valore") == y["tipologia"].get("valore")
        if x.get("asta"):
            for campo in ("prezzo_base", "offerta_minima", "data_asta", "lotto"):
                assert x["asta"][campo].get("valore") == y["asta"][campo].get("valore"), campo
    testo = dopo.as_bytes().decode("utf-8")
    assert problemi(testo, luoghi.reali()) == []
    assert luoghi.avvisi == []


@pytest.mark.parametrize(
    "percorso",
    [p for p in ESEMPI if p.parent.name in {"idealista", "casait", "wikicasa"}],
    ids=lambda p: f"{p.parent.name}/{p.stem}",
)
def test_id_di_fantasia_coerenti(percorso):
    luoghi = _luoghi()
    prima = _leggi(percorso.read_bytes())
    dopo = _leggi(sanifica_messaggio(prima, (), Ricerche(), luoghi).as_bytes())
    for x, y in zip(elabora(prima, "a").annunci, elabora(dopo, "b").annunci, strict=True):
        portale, numero = x.id.split(":")
        if numero.startswith("h-"):  # ID provvisorio: si ricalcola dal titolo
            continue
        assert y.id == f"{portale}:{luoghi.numero(numero)}"
        assert y.id != x.id and len(y.id) == len(x.id)
    # nessun numero reale resta nell'email, nemmeno fuori dagli URL
    testo = dopo.as_bytes().decode("utf-8")
    assert not any(reale in testo for reale in luoghi.numeri if len(reale) >= 6)


def test_id_provvisorio_di_immobiliare_dal_titolo_nuovo():
    percorso = FIXTURES / "immobiliare" / "20261126-asta.eml"
    prima = _leggi(percorso.read_bytes())
    dopo = _leggi(sanifica_messaggio(prima, (), Ricerche(), _luoghi()).as_bytes())
    a, b = elabora(prima, "a").annunci[0], elabora(dopo, "b").annunci[0]
    assert "Brenno" in b.titolo.valore and "Arlo" not in b.titolo.valore
    assert a.id.startswith("immobiliare:h-") and b.id.startswith("immobiliare:h-")
    assert a.id != b.id


def test_numero_stabile_e_della_stessa_lunghezza():
    uno, due = _luoghi(), _luoghi()
    assert uno.numero("12345678") == due.numero("12345678")
    assert len(uno.numero("12345678")) == 8 and uno.numero("12345678") != "12345678"
    assert not uno.numero("10").startswith("0")
    assert Luoghi(SOSTITUZIONI, b"altra").numero("12345678") != uno.numero("12345678")


def test_testo_maiuscole_entita_e_forma_degli_url():
    luoghi = Luoghi({"Città Alta": "Borgo Nuovo", "Sant'Ilario": "Pieve"}, b"k")
    assert luoghi.testo("CITTÀ ALTA, Citt&agrave; Alta, città alta") == (
        "BORGO NUOVO, Borgo Nuovo, borgo nuovo"
    )
    assert luoghi.testo("Sant’Ilario e Sant&#39;Ilario") == "Pieve e Pieve"
    assert luoghi.testo("/vendita-case/citta-alta/") == "/vendita-case/borgo-nuovo/"
    assert luoghi.testo("Cittadella Alta") == "Cittadella Alta"  # solo parole intere
    assert "citta-alta" in luoghi.reali()


def test_descrizione_conserva_le_parole_dell_asta():
    luoghi = _luoghi()
    html = (
        "<p>Tribunale di Valdora, R.G.E. n. 123/2024, lotto 2, asta del 12/03/2026: villa a "
        "due passi dalla piazza di Arlo, vicino alla scuola Rossi...</p>"
    )
    descrizione = html[3:-4]
    nuovo = luoghi.html(html, [descrizione])
    assert nuovo.startswith(f"<p>{DESCRIZIONE_SEGNAPOSTO}")
    assert "Tribunale di Montefiore" in nuovo and "lotto 2" in nuovo
    assert "asta del 12/03/2026" in nuovo and "/2024" in nuovo
    assert "123/" not in nuovo and "scuola" not in nuovo and "Arlo" not in nuovo
    assert nuovo.rstrip("</p>").endswith("...")


def test_descrizione_non_trovata_avvisa():
    luoghi = _luoghi()
    luoghi.html("<p>altro testo</p>", ["Descrizione che non compare nell'HTML di questa email"])
    assert luoghi.avvisi


def test_carica_file(tmp_path):
    f = tmp_path / "luoghi.yaml"
    f.write_text('luoghi:\n  Arlo: Brenno\n  "(VD)": "(MF)"\n', encoding="utf-8")
    luoghi = Luoghi.carica(f)
    assert luoghi.testo("Bilocale a Arlo (VD)") == "Bilocale a Brenno (MF)"
    # senza `chiave` gli ID dipendono dai luoghi reali, che non sono pubblici
    assert luoghi.numero("12345678") == Luoghi.carica(f).numero("12345678")
    f.write_text("chiave: x\n", encoding="utf-8")
    with pytest.raises(ErroreLuoghi):
        Luoghi.carica(f)


def test_dati_personali_includono_i_luoghi_reali(tmp_path):
    corrispondenze = tmp_path / "fuori" / "luoghi.yaml"
    corrispondenze.parent.mkdir()
    corrispondenze.write_text("luoghi:\n  Borgo Vero: Brenno\n", encoding="utf-8")
    radice = tmp_path / "repo"
    radice.mkdir()
    (radice / ".dati-personali.txt").write_text(
        f"# commento\nRossi\nluoghi: {corrispondenze}\n", encoding="utf-8"
    )
    dati = carica_dati_personali(radice)
    assert dati == ["Rossi", "Borgo Vero", "borgo-vero"]
    assert problemi("Bilocale a Borgo Vero", dati) == ["dato personale dal file locale"]


def test_cli(tmp_path):
    corrispondenze = tmp_path / "luoghi.yaml"
    corrispondenze.write_text("luoghi:\n  Corte Albana: Villa Serena\n", encoding="utf-8")
    sorgente = FIXTURES / "idealista" / "20261127-asta.eml"
    uscita = tmp_path / "esempi"
    argomenti = ["sanifica", str(sorgente), "--uscita", str(uscita)]
    assert main([*argomenti, "--luoghi", str(corrispondenze)]) == 0
    (scritto,) = uscita.glob("idealista/*.eml")
    testo = scritto.read_text(encoding="utf-8")
    assert "Villa Serena" in testo and "Corte Albana" not in testo
    assert main([*argomenti, "--luoghi", str(tmp_path / "manca.yaml")]) == 2
