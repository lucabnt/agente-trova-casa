"""Interfaccia a riga di comando."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _schemi(args: argparse.Namespace) -> int:
    from agente_casa.schemi import esporta

    for p in esporta(Path(args.cartella)):
        print(p)
    return 0


def _scrivi_esempio(dati: bytes, percorso: Path, dati_personali: list[str]) -> bool:
    from agente_casa.privacy import problemi

    trovati = problemi(dati.decode("utf-8"), dati_personali)
    if trovati:
        print(f"RIFIUTATO {percorso.name}: {'; '.join(trovati)}", file=sys.stderr)
        return False
    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_bytes(dati)
    print(percorso)
    return True


def _sanifica(args: argparse.Namespace) -> int:
    import json

    from agente_casa.campioni import CASI, candidate, casi_scoperti, scegli
    from agente_casa.parsers import elabora
    from agente_casa.privacy import carica_dati_personali
    from agente_casa.sanifica import sanifica_messaggio
    from agente_casa.sorgenti import leggi_email

    uscita = Path(args.uscita)
    dati_personali = carica_dati_personali(Path.cwd()) + list(args.nome)
    rifiutati = 0
    if not args.scegli:
        for i, (rif, msg) in enumerate(leggi_email(Path(args.sorgente))):
            esito = elabora(msg, rif)
            portale = esito.portale.value if esito.portale else "sconosciuto"
            dati = sanifica_messaggio(msg, args.nome).as_bytes()
            nome = f"{i:04d}-{esito.tipo.nome if esito.tipo else 'sconosciuto'}.eml"
            rifiutati += not _scrivi_esempio(dati, uscita / portale / nome, dati_personali)
        return 1 if rifiutati else 0

    scelte = scegli(candidate(Path(args.sorgente)), massimo=args.massimo)
    indice = []
    for c in sorted(scelte, key=lambda c: (c.portale, c.nome_file)):
        dati = sanifica_messaggio(c.msg, args.nome).as_bytes()
        percorso = uscita / c.portale / f"{c.nome_file}.eml"
        if _scrivi_esempio(dati, percorso, dati_personali):
            casi = sorted(k for k in c.casi if k in CASI)
            indice.append({"file": f"{c.portale}/{percorso.name}", "tipo": c.tipo, "casi": casi})
        else:
            rifiutati += 1
    scoperti = sorted(casi_scoperti(scelte))
    (uscita / "casi.json").write_text(
        json.dumps(
            {"esempi": indice, "casi_non_presenti_nell_archivio": scoperti},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"{len(indice)} esempi; casi non presenti nell'archivio: {', '.join(scoperti) or '-'}")
    return 1 if rifiutati else 0


def annunci_json(annunci) -> list[dict]:
    """Annunci come dizionari JSON: i campi senza valore restano come ``{"stato": ...}``."""
    return [a.model_dump(mode="json", exclude_none=True) for a in annunci]


def _parse(args: argparse.Namespace) -> int:
    import json

    from agente_casa.parsers import elabora
    from agente_casa.sorgenti import leggi_email

    risultati = []
    errori = 0
    for rif, msg in leggi_email(Path(args.sorgente)):
        esito = elabora(msg, rif)
        if esito.errore:
            errori += 1
            print(f"{rif}: {esito.errore}", file=sys.stderr)
        if args.dettaglio:
            risultati.append(
                {
                    "email": rif,
                    "portale": esito.portale.value if esito.portale else None,
                    "tipo": esito.tipo.nome if esito.tipo else None,
                    "errore": esito.errore,
                    "annunci": annunci_json(esito.annunci),
                }
            )
        else:
            risultati.extend(annunci_json(esito.annunci))
    json.dump(risultati, sys.stdout, ensure_ascii=False, indent=2)
    print()
    return 1 if errori and args.severo else 0


def _copertura(args: argparse.Namespace) -> int:
    from agente_casa.copertura import Report, in_markdown
    from agente_casa.parsers import elabora
    from agente_casa.sorgenti import leggi_email

    report = Report()
    for rif, msg in leggi_email(Path(args.sorgente)):
        report.aggiungi(elabora(msg, rif), msg)
    testo = in_markdown(report, max_righe=args.max_righe)
    if args.uscita:
        Path(args.uscita).write_text(testo, encoding="utf-8")
        print(args.uscita)
    else:
        print(testo)
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agente-casa")
    sub = parser.add_subparsers(dest="comando")

    p = sub.add_parser("schemi", help="esporta i modelli in JSON Schema")
    p.add_argument("--cartella", default="schemas")
    p.set_defaults(func=_schemi)

    p = sub.add_parser("sanifica", help="da .mbox/.eml a esempi ripuliti, senza dati personali")
    p.add_argument("sorgente", help="file .mbox o .eml")
    p.add_argument("--uscita", default="tests/fixtures", help="cartella degli esempi")
    p.add_argument(
        "--scegli",
        action="store_true",
        help="sceglie un campione che copre i casi del doc 10 §10.6 invece di sanificare tutto",
    )
    p.add_argument("--massimo", type=int, default=40, help="numero massimo di esempi scelti")
    p.add_argument(
        "--nome",
        action="append",
        default=[],
        help="nome da togliere ovunque (ripetibile), oltre a quelli trovati nell'email",
    )
    p.set_defaults(func=_sanifica)

    p = sub.add_parser("parse", help="estrae gli annunci da un .mbox o .eml e li stampa in JSON")
    p.add_argument("sorgente", help="file .mbox o .eml")
    p.add_argument(
        "--dettaglio", action="store_true", help="un oggetto per email con tipo ed eventuale errore"
    )
    p.add_argument("--severo", action="store_true", help="esce con codice 1 se ci sono errori")
    p.set_defaults(func=_parse)

    p = sub.add_parser("copertura", help="report di copertura dei campi per portale (Markdown)")
    p.add_argument("sorgente", help="file .mbox o .eml")
    p.add_argument("--uscita", help="file in cui scrivere il report (default: a video)")
    p.add_argument("--max-righe", type=int, default=200, help="righe massime per elenco")
    p.set_defaults(func=_copertura)
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = _parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    return args.func(args)
