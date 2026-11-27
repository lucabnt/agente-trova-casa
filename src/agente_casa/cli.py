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


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agente-casa")
    sub = parser.add_subparsers(dest="comando")

    p = sub.add_parser("schemi", help="esporta i modelli in JSON Schema")
    p.add_argument("--cartella", default="schemas")
    p.set_defaults(func=_schemi)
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
