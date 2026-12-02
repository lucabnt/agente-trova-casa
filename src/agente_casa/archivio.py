"""Lettura e scrittura della cartella ``data/`` (D4).

- ``immobili/<portale>_<id>.json``: un file per immobile (il ``:`` non è ammesso nei nomi Windows);
- ``indice.json``: immobili con almeno un'inserzione online e stato delle fonti;
- ``storico_prezzi.csv``: solo aggiunte;
- ``eventi/AAAA-MM/AAAA-MM-GG.jsonl``: solo aggiunte, giorno in UTC;
- ``email_elaborate.txt``: impronte delle email già elaborate, per la ripetibilità;
- ``email_errori.txt``: impronte delle email che il parser non ha letto, da riprovare.

La scrittura è deterministica: file JSON ordinati e con a capo LF, ``generato_il`` uguale alla data
dell'ultima email e non all'ora di esecuzione. Rielaborare le stesse email non cambia nessun file.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from agente_casa.consolida import StatoDati
from agente_casa.model import EventoRegistrato, Immobile

COLONNE_STORICO = ["data", "immobile", "inserzione", "portale", "prezzo"]


def nome_file(id_immobile: str) -> str:
    return id_immobile.replace(":", "_") + ".json"


def in_json(dati) -> str:
    return json.dumps(dati, ensure_ascii=False, indent=2) + "\n"


def scrivi_se_diverso(percorso: Path, testo: str) -> bool:
    if percorso.exists() and percorso.read_text(encoding="utf-8") == testo:
        return False
    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_text(testo, encoding="utf-8", newline="\n")
    return True


def carica(cartella: Path) -> StatoDati:
    stato = StatoDati()
    for p in sorted((cartella / "immobili").glob("*.json")):
        imm = Immobile.model_validate_json(p.read_text(encoding="utf-8"))
        stato.immobili[imm.id] = imm
    elaborate = cartella / "email_elaborate.txt"
    if elaborate.exists():
        stato.email_elaborate = set(elaborate.read_text(encoding="utf-8").split())
    errori = cartella / "email_errori.txt"
    if errori.exists():
        stato.email_errori = set(errori.read_text(encoding="utf-8").split())
    indice = cartella / "indice.json"
    if indice.exists():
        fonti = json.loads(indice.read_text(encoding="utf-8")).get("fonti", {})
        stato.ultimo_avviso = {
            p: datetime.fromisoformat(f["ultimo_avviso"]) for p, f in fonti.items()
        }
    return stato


def riga_indice(imm: Immobile) -> dict:
    online = [i for i in imm.inserzioni if i.online]
    return {
        "id": imm.id,
        "categoria": imm.categoria.value,
        "suggerimento": imm.solo_suggerimenti,
        "tipologia": imm.tipologia.valore,
        "comune": imm.comune.valore,
        "zona": imm.zona.valore,
        "indirizzo": imm.indirizzo.valore,
        "prezzo": imm.prezzo.valore,
        "prezzo_precedente": imm.prezzo_precedente.valore,
        "mq": imm.mq.valore,
        "locali": imm.locali.valore,
        "piano": imm.piano.valore.numero if imm.piano.valore else None,
        "portali": sorted({i.portale.value for i in online}),
        "url": next((i.url for i in online if i.url), None),
        "prima_vista": imm.prima_vista.isoformat(),
        "ultima_vista": imm.ultima_vista.isoformat(),
    }


def salva(cartella: Path, stato: StatoDati) -> dict[str, int]:
    """Scrive le novità in ``cartella`` e restituisce quanti file sono cambiati per tipo."""
    cambi: dict[str, int] = defaultdict(int)

    for id_imm in sorted(stato.modificati):
        imm = stato.immobili[id_imm]
        testo = in_json(imm.model_dump(mode="json", exclude_none=True))
        cambi["immobili"] += scrivi_se_diverso(cartella / "immobili" / nome_file(id_imm), testo)

    if stato.nuovi_punti:
        percorso = cartella / "storico_prezzi.csv"
        nuovo = not percorso.exists()
        percorso.parent.mkdir(parents=True, exist_ok=True)
        with percorso.open("a", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            if nuovo:
                w.writerow(COLONNE_STORICO)
            for id_imm, p in stato.nuovi_punti:
                w.writerow([p.data.isoformat(), id_imm, p.inserzione, p.portale.value, p.prezzo])
        cambi["punti di prezzo"] += len(stato.nuovi_punti)

    per_giorno: dict[str, list[EventoRegistrato]] = defaultdict(list)
    for e in stato.nuovi_eventi:
        per_giorno[e.data.astimezone(UTC).date().isoformat()].append(e)
    for giorno, eventi in sorted(per_giorno.items()):
        percorso = cartella / "eventi" / giorno[:7] / f"{giorno}.jsonl"
        percorso.parent.mkdir(parents=True, exist_ok=True)
        with percorso.open("a", encoding="utf-8", newline="\n") as f:
            for e in eventi:
                f.write(e.model_dump_json(exclude_none=True) + "\n")
        cambi["eventi"] += len(eventi)

    elaborate = "".join(f"{k}\n" for k in sorted(stato.email_elaborate))
    scrivi_se_diverso(cartella / "email_elaborate.txt", elaborate)
    errori = cartella / "email_errori.txt"
    if stato.email_errori or errori.exists():
        scrivi_se_diverso(errori, "".join(f"{k}\n" for k in sorted(stato.email_errori)))

    attivi = [imm for imm in stato.immobili.values() if any(i.online for i in imm.inserzioni)]
    attivi.sort(key=lambda imm: (imm.ultima_vista, imm.id), reverse=True)
    generato = max(stato.ultimo_avviso.values(), default=None)
    indice = {
        "generato_il": generato.isoformat() if generato else None,
        "fonti": {
            p: {"ultimo_avviso": d.isoformat()} for p, d in sorted(stato.ultimo_avviso.items())
        },
        "immobili": [riga_indice(imm) for imm in attivi],
    }
    cambi["indice"] += scrivi_se_diverso(cartella / "indice.json", in_json(indice))

    stato.nuovi_punti.clear()
    stato.nuovi_eventi.clear()
    stato.modificati.clear()
    return dict(cambi)
