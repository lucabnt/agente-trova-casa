"""Criteri e punteggio a regole (D13)."""

import json
import shutil
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from agente_casa.cli import main
from agente_casa.criteri import Criteri, ErroreCriteri, carica
from agente_casa.model import Categoria, DatiAsta, Fonte, Piano
from agente_casa.punteggio import Zone, avvisi_soglie, calcola, valori, valuta
from fabbrica import ORA, annuncio, c, immobile_da

RADICE = Path(__file__).parent.parent
CONFIG = RADICE / "config"


def criteri(**sezioni) -> Criteri:
    return Criteri.model_validate({"profilo": "prova", **sezioni})


def imm(id_="idealista:1", **campi):
    return immobile_da(annuncio(id_, **campi))


def test_esempi_validi():
    for nome in ("criteri.example.yaml", "criteri-aste.example.yaml"):
        crit, impronta = carica(CONFIG / nome)
        assert crit.punteggio and len(impronta) == 12


@pytest.mark.parametrize("nome", ["criteri.yaml", "criteri-aste.yaml"])
def test_criteri_dell_utente_validi(nome):
    """Nella copia privata la CI controlla anche i criteri veri dell'utente."""
    percorso = CONFIG / nome
    if not percorso.exists():
        pytest.skip(f"{nome} non presente (repository pubblico)")
    carica(percorso)


@pytest.mark.parametrize(
    ("contenuto", "messaggio"),
    [
        ({"obbligatori": [{"campo": "contratto", "uguale": "vendita"}]}, "campo 'contratto'"),
        (
            {"punteggio": [{"nome": "x", "tipo": "distanza", "peso": 1}]},
            "tipo 'distanza' sconosciuto",
        ),
        ({"obbligatori": [{"campo": "mq"}]}, "serve un operatore"),
        ({"obbligatori": [{"campo": "mq", "min": 1, "uguale": 2}]}, "un solo operatore"),
        (
            {
                "punteggio": [
                    {"nome": "x", "tipo": "scala", "campo": "mq", "da": 1, "a": 1, "peso": 1}
                ]
            },
            "diversi",
        ),
        ({"soglie": {"min_per_llm": 40}}, "chiave non prevista"),
        (
            {
                "punteggio": [
                    {"nome": "x", "tipo": "enum", "campo": "box", "valori": {"a": 2}, "peso": 1}
                ]
            },
            "da 0 a 1",
        ),
    ],
)
def test_errori_chiari(tmp_path, contenuto, messaggio):
    percorso = tmp_path / "criteri.yaml"
    percorso.write_text(yaml.safe_dump({"profilo": "prova", **contenuto}), encoding="utf-8")
    with pytest.raises(ErroreCriteri, match=messaggio):
        carica(percorso)


def test_obbligatori_scartato_da_verificare_ok():
    crit = criteri(
        obbligatori=[
            {"campo": "mq", "min": 50},
            {"campo": "piano", "min": 1},
            {"campo": "testo", "non_contiene": ["nuda proprietà"]},
        ]
    )
    zone = Zone()
    piccolo = valuta(imm(mq=40), crit, zone, ORA)
    assert piccolo.esito == "scartato" and piccolo.scartato_da == ["mq ≥ 50"]

    senza_piano = valuta(imm(mq=60), crit, zone, ORA)
    assert senza_piano.esito == "da_verificare"
    assert "obbligatorio: piano ≥ 1" in senza_piano.da_verificare

    terra = valuta(imm(mq=60, piano=Piano(numero=0, etichetta="piano terra")), crit, zone, ORA)
    assert terra.esito == "scartato"

    nuda = imm(mq=60, piano=Piano(numero=2, etichetta="2º piano"), titolo="Nuda Proprietà, Arlo")
    assert valuta(nuda, crit, zone, ORA).scartato_da == ["testo non contiene nuda proprietà"]

    buono = imm(mq=60, piano=Piano(numero=2, etichetta="2º piano"), titolo="Trilocale")
    assert valuta(buono, crit, zone, ORA).esito == "ok"


def test_se_mancante_scarta():
    crit = criteri(obbligatori=[{"campo": "ascensore", "uguale": True, "se_mancante": "scarta"}])
    assert valuta(imm(), crit, Zone(), ORA).scartato_da == ["ascensore mancante"]


def test_punteggio_pesato_e_massimo():
    crit = criteri(
        punteggio=[
            {"nome": "grande", "tipo": "scala", "campo": "mq", "da": 40, "a": 80, "peso": 50},
            {
                "nome": "box",
                "tipo": "bool",
                "condizioni": [{"campo": "box", "uguale": True}],
                "peso": 30,
            },
            {
                "nome": "classe",
                "tipo": "enum",
                "campo": "classe_energetica",
                "valori": {"A": 1, "G": 0},
                "peso": 20,
            },
        ]
    )
    v = valuta(imm(mq=60, box=True), crit, Zone(), ORA)
    # mq 60 → metà dei 50 punti; box → 30; classe mancante → 0, ma conta nel massimo.
    assert (v.punteggio, v.massimo) == (55, 75)
    assert v.motivi == ["grande: mq 60 (+25/50)", "box: sì (+30/30)"]
    assert v.da_verificare == ["classe: classe_energetica mancante"]
    assert v.esito == "ok"  # i dati mancanti del punteggio non cambiano l'esito


def test_scala_rovesciata_e_soglia():
    crit = criteri(
        punteggio=[
            {
                "nome": "spese",
                "tipo": "scala",
                "campo": "spese_condominiali_mese",
                "da": 250,
                "a": 50,
                "peso": 1,
            },
            {"nome": "foto", "tipo": "soglia", "campo": "numero_foto", "min": 10, "peso": 1},
        ]
    )
    v = valuta(imm(spese_condominiali_mese=100, numero_foto=12), crit, Zone(), ORA)
    assert v.punteggio == round((0.75 + 1) / 2 * 100)


def test_parole_chiave():
    crit = criteri(
        punteggio=[
            {
                "nome": "parole",
                "tipo": "parole_chiave",
                "bonus": {"terrazzo": 4},
                "malus": {"da ristrutturare": -4},
                "peso": 10,
            }
        ]
    )
    neutro = valuta(imm(titolo="Trilocale"), crit, Zone(), ORA)
    assert neutro.punteggio == 50
    bello = valuta(imm(titolo="Trilocale con TERRAZZO"), crit, Zone(), ORA)
    assert bello.punteggio == 100 and "terrazzo (+4)" in bello.motivi[0]
    brutto = valuta(imm(titolo="Casa da ristrutturare"), crit, Zone(), ORA)
    assert brutto.punteggio == 0


def test_enum_con_chiavi_numeriche():
    crit = criteri(
        punteggio=[
            {
                "nome": "t",
                "tipo": "enum",
                "campo": "tentativo",
                "valori": {1: 0.3, 3: 0.9},
                "peso": 1,
            }
        ]
    )
    asta = imm(categoria=Categoria.ASTA, asta=DatiAsta(tentativo=c(3)))
    assert valuta(asta, crit, Zone(), ORA).punteggio == 90


def test_prezzo_mq_rispetto_alla_zona():
    # 8 immobili a 2.000 €/m² nella stessa zona: la mediana c'è.
    tutti = [imm(f"idealista:{i}", mq=100, prezzo=200_000, zona="Centro") for i in range(8)]
    economico = imm("idealista:99", mq=100, prezzo=170_000, zona="centro")
    zone = Zone.da([*tutti, economico], ORA)
    assert valori(economico, zone, ORA)["prezzo_mq_rel_zona"] == 0.85
    # Sotto le 8 osservazioni non c'è mediana: il dato resta mancante.
    poche = Zone.da(tutti[:5], ORA)
    assert valori(economico, poche, ORA)["prezzo_mq_rel_zona"] is None


def test_campi_calcolati():
    precedente = imm(prezzo=180_000, prezzo_precedente=200_000)
    v = valori(precedente, Zone(), ORA + timedelta(days=3))
    assert v["ribasso_pct"] == 10.0 and v["giorni_online"] == 3 and v["numero_portali"] == 1
    asta = imm(
        categoria=Categoria.ASTA,
        asta=DatiAsta(termine_offerte=c(date(2026, 11, 21)), offerta_minima=c(60_000)),
    )
    assert valori(asta, Zone(), ORA)["giorni_alla_scadenza_offerte"] == 20


def test_calcola_ordina_e_salta_le_categorie_senza_criteri():
    crit = criteri(
        obbligatori=[{"campo": "mq", "min": 50}],
        punteggio=[
            {"nome": "grande", "tipo": "scala", "campo": "mq", "da": 50, "a": 100, "peso": 1}
        ],
    )
    immobili = {
        i.id: i
        for i in (
            imm("idealista:1", mq=60),
            imm("idealista:2", mq=90),
            imm("idealista:3", mq=30),
            imm("idealista:4", mq=90, categoria=Categoria.ASTA),
        )
    }
    risultato = calcola(immobili, {Categoria.MERCATO: (crit, "abc", "config/criteri.yaml")})
    assert [r["id"] for r in risultato["immobili"]] == ["idealista:2", "idealista:1", "idealista:3"]
    assert risultato["conteggi"] == {"ok": 2, "da_verificare": 0, "scartato": 1}
    assert risultato["suggerimenti"] == {"ok": 0, "da_verificare": 0, "scartato": 0}
    assert risultato["generato_il"] == ORA.isoformat()
    assert risultato["criteri"] == {
        "mercato": {
            "file": "config/criteri.yaml",
            "impronta": "abc",
            "profilo": "prova",
            "pallini": {"verde": 50, "giallo": 45},
        }
    }


def test_calcola_mette_i_suggerimenti_in_fondo():
    crit = criteri(
        punteggio=[
            {"nome": "grande", "tipo": "scala", "campo": "mq", "da": 50, "a": 100, "peso": 1}
        ],
    )
    suggerito = imm("idealista:1", mq=100)
    suggerito.inserzioni[0].fonti = [Fonte.SUGGERIMENTO]
    dalla_ricerca = imm("idealista:2", mq=60)
    dalla_ricerca.inserzioni[0].fonti = [Fonte.RICERCA]
    immobili = {i.id: i for i in (suggerito, dalla_ricerca)}
    risultato = calcola(immobili, {Categoria.MERCATO: (crit, "abc", "config/criteri.yaml")})
    righe = risultato["immobili"]
    assert [(r["id"], r["suggerimento"]) for r in righe] == [
        ("idealista:2", False),
        ("idealista:1", True),
    ]
    assert righe[1]["punteggio"] > righe[0]["punteggio"]
    assert risultato["conteggi"]["ok"] == 1 and risultato["suggerimenti"]["ok"] == 1


def test_cli_punteggio(tmp_path, capsys):
    dati = tmp_path / "data"
    esempio = next(
        (RADICE / "tests" / "fixtures" / "idealista").glob("*-riepilogo-novita-consiglio.eml")
    )
    assert main(["consolida", str(esempio), "--dati", str(dati)]) == 0
    config = tmp_path / "config"
    config.mkdir()
    shutil.copy(CONFIG / "criteri.example.yaml", config / "criteri.yaml")
    capsys.readouterr()

    assert main(["punteggio", "--dati", str(dati), "--config", str(config)]) == 0
    assert "(aggiornato)" in capsys.readouterr().out
    prima = (dati / "punteggi.json").read_text(encoding="utf-8")
    assert json.loads(prima)["immobili"]
    assert main(["punteggio", "--dati", str(dati), "--config", str(config)]) == 0
    assert "(invariato)" in capsys.readouterr().out
    assert (dati / "punteggi.json").read_text(encoding="utf-8") == prima

    (config / "criteri.yaml").write_text("profilo: x\nsoglie: {min_per_llm: 1}\n", encoding="utf-8")
    assert main(["punteggio", "--dati", str(dati), "--config", str(config)]) == 1
    assert "chiave non prevista" in capsys.readouterr().err


def test_cli_punteggio_senza_criteri(tmp_path, capsys):
    assert main(["punteggio", "--dati", str(tmp_path), "--config", str(tmp_path)]) == 0
    assert "punteggio saltato" in capsys.readouterr().out
    assert not (tmp_path / "punteggi.json").exists()


def test_segnali_scattano_solo_con_condizioni_vere():
    """Un morbido con `quando` è un segnale per l'agente: non cambia punteggio né esito (D17)."""
    crit = criteri(
        punteggio=[
            {"nome": "grande", "tipo": "scala", "campo": "mq", "da": 50, "a": 100, "peso": 1}
        ],
        morbidi=[
            {"nome": "sempre", "domanda": "Luminoso?"},
            {
                "nome": "lavori",
                "domanda": "Quanti lavori servono?",
                "quando": [{"campo": "testo", "contiene": ["da ristrutturare"]}],
            },
            {
                "nome": "grande_e_cheap",
                "domanda": "Perché costa poco?",
                "quando": [{"campo": "mq", "min": 80}, {"campo": "prezzo", "max": 150_000}],
            },
            {
                "nome": "senza_dato",
                "domanda": "?",
                "quando": [{"campo": "classe_energetica", "in": ["G"]}],
            },
        ],
    )
    con = valuta(imm(mq=90, prezzo=120_000, descrizione="Casa da ristrutturare"), crit, Zone(), ORA)
    senza = valuta(imm(mq=90, prezzo=120_000), crit, Zone(), ORA)
    assert con.segnali == [
        "lavori: testo contiene da ristrutturare",
        "grande_e_cheap: mq ≥ 80, prezzo ≤ 150000",
    ]
    assert senza.segnali == ["grande_e_cheap: mq ≥ 80, prezzo ≤ 150000"]
    assert (con.punteggio, con.esito) == (senza.punteggio, senza.esito)
    assert calcola(
        {"idealista:1": imm(mq=90, prezzo=120_000)},
        {Categoria.MERCATO: (crit, "abc", "config/criteri.yaml")},
    )["immobili"][0]["segnali"] == ["grande_e_cheap: mq ≥ 80, prezzo ≤ 150000"]


def test_segnale_senza_condizioni_non_valido():
    with pytest.raises(ValidationError):
        Criteri.model_validate(
            {"profilo": "x", "morbidi": [{"nome": "a", "domanda": "?", "quando": []}]}
        )


def test_avvisi_soglie():
    def riga(punteggio, massimo, **altro):
        base = {"categoria": "mercato", "suggerimento": False, "esito": "ok"}
        return base | {"punteggio": punteggio, "massimo": massimo} | altro

    def avvisi(righe, indagine=70, notifica=85):
        crit = Criteri.model_validate(
            {
                "profilo": "x",
                "punteggio": [
                    {"nome": "prezzo", "tipo": "soglia", "campo": "prezzo", "max": 1, "peso": 1}
                ],
                "soglie": {"indagine": indagine, "notifica": notifica},
            }
        )
        return avvisi_soglie(righe, {Categoria.MERCATO: (crit, "abc", "criteri.yaml")})

    # Il massimo è 85 perché mancano dati per 20 punti: il tetto vero è 80.
    irraggiungibile, vuota = avvisi([riga(65, 85)])
    assert "irraggiungibili" in irraggiungibile and "notifica 85 (al massimo 80" in irraggiungibile
    assert "nessun immobile arriva a indagine 70 (il migliore ha 65" in vuota
    assert avvisi([riga(90, 90)]) == []
    assert avvisi([riga(70, 70)], notifica=70) == []
    # Suggerimenti, scartati e altre categorie non contano.
    assert len(avvisi([riga(10, 10), riga(95, 95, suggerimento=True)])) == 1
    assert len(avvisi([riga(10, 10), riga(95, 95, esito="scartato")])) == 1
    assert avvisi([riga(10, 10, categoria="asta")]) == []
    assert avvisi([]) == []


def test_soglie_dei_pallini():
    assert Criteri.model_validate({"profilo": "p"}).soglie.pallini() == (50, 45)
    soglie = {"notifica": 95}
    assert criteri(soglie=soglie).soglie.pallini() == (100, 100)
    assert criteri(soglie={"verde": 70, "giallo": 60}).soglie.pallini() == (70, 60)
    with pytest.raises(ValueError, match="giallo"):
        criteri(soglie={"verde": 50, "giallo": 60})
