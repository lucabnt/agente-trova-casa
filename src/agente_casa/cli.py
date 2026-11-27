"""Interfaccia a riga di comando."""

from __future__ import annotations

import argparse


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agente-casa")
    parser.add_subparsers(dest="comando")
    parser.parse_args(argv)
    parser.print_help()
    return 0
