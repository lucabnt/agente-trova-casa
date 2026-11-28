"""Esportazione dei modelli in JSON Schema (cartella schemas/)."""

from __future__ import annotations

import json
from pathlib import Path

from agente_casa.model import MODELLI_ESPORTATI


def _modelli() -> dict:
    from agente_casa.criteri import Criteri

    return {**MODELLI_ESPORTATI, "criteri": Criteri}


def schema_json(nome: str) -> str:
    schema = _modelli()[nome].model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = f"https://agente-casa.local/schemas/{nome}.schema.json"
    return json.dumps(schema, ensure_ascii=False, indent=2) + "\n"


def esporta(cartella: Path) -> list[Path]:
    cartella.mkdir(parents=True, exist_ok=True)
    scritti = []
    for nome in _modelli():
        percorso = cartella / f"{nome}.schema.json"
        percorso.write_text(schema_json(nome), encoding="utf-8", newline="\n")
        scritti.append(percorso)
    return scritti
