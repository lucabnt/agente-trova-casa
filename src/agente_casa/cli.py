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


def _consolida(args: argparse.Namespace) -> int:
    from collections import Counter

    from agente_casa import archivio
    from agente_casa.consolida import Consolidatore
    from agente_casa.parsers import elabora
    from agente_casa.parsers.base import data_ricezione

    if bool(args.sorgente) == bool(args.gmail):
        print("errore: indica un file .mbox/.eml oppure --gmail", file=sys.stderr)
        return 2
    if args.gmail:
        from google.auth.exceptions import RefreshError

        from agente_casa import gmail

        try:
            client = gmail.ClientGmail(gmail.sessione(gmail.configurazione(Path(args.env))))
            coppie = list(client.leggi(args.etichetta, args.massimo or None, args.query or None))
        except gmail.ErroreGmail as e:
            print(f"errore: {e}", file=sys.stderr)
            return 1
        except RefreshError:
            print(
                "errore: refresh token scaduto o revocato; rifai `agente-casa gmail-token`",
                file=sys.stderr,
            )
            return 1
    else:
        from agente_casa.sorgenti import leggi_email

        coppie = list(leggi_email(Path(args.sorgente)))

    # Ordine cronologico: stesse email, stesso risultato.
    coppie.sort(key=lambda c: (data_ricezione(c[1]), c[0]))
    cartella = Path(args.dati)
    con = Consolidatore(archivio.carica(cartella))
    prima = set(con.stato.immobili)
    for rif, msg in coppie:
        con.elabora(elabora(msg, rif), msg)
    conteggi = Counter(con.stato.conteggi)
    cambi = archivio.salva(cartella, con.stato)

    immobili = con.stato.immobili
    print(f"Dati in {cartella}")
    print(f"Email lette: {len(coppie)} (già elaborate: {conteggi['email già elaborate']})")
    print(f"Immobili: {len(immobili)} (nuovi: {len(set(immobili) - prima)})")
    for chiave, n in sorted(conteggi.items()):
        if chiave.startswith(("inserzioni", "evento")):
            print(f"  {chiave}: {n}")
    print("File cambiati: " + ", ".join(f"{k} {v}" for k, v in sorted(cambi.items())))

    if args.unioni:
        unioni = [imm for imm in immobili.values() if len(imm.inserzioni) > 1]
        print(f"\nImmobili con più inserzioni: {len(unioni)}")
        for imm in sorted(unioni, key=lambda i: i.id)[: args.unioni]:
            print(
                f"- {imm.id} · {imm.comune.valore} · {imm.tipologia.valore} · "
                f"{imm.mq.valore} m² · {imm.prezzo.valore} €"
            )
            for ins in imm.inserzioni:
                print(
                    f"    {ins.unita_per.value:<10} {ins.id} · {ins.agenzia or '-'} · "
                    f"{ins.prezzo} € · {ins.prima_vista.date()}"
                )
    return 0


def _gmail_token(args: argparse.Namespace) -> int:
    from agente_casa.gmail import ErroreGmail, ottieni_refresh_token, scrivi_env

    try:
        valori = ottieni_refresh_token(Path(args.client))
    except ErroreGmail as e:
        print(f"errore: {e}", file=sys.stderr)
        return 1
    env = Path(args.env)
    scrivi_env(env, valori)
    # I valori non si stampano: restano solo nel file locale, ignorato da git.
    print(f"credenziali salvate in {env}: {', '.join(valori)}")
    return 0


def _gmail_prova(args: argparse.Namespace) -> int:
    from google.auth.exceptions import RefreshError

    from agente_casa import gmail
    from agente_casa.copertura import Report, in_markdown
    from agente_casa.parsers import elabora

    report = Report()
    try:
        client = gmail.ClientGmail(gmail.sessione(gmail.configurazione(Path(args.env))))
        for rif, msg in client.leggi(args.etichetta, args.massimo):
            report.aggiungi(elabora(msg, rif), msg)
    except gmail.ErroreGmail as e:
        print(f"errore: {e}", file=sys.stderr)
        return 1
    except RefreshError:
        print(
            "errore: refresh token scaduto o revocato; rifai `agente-casa gmail-token`",
            file=sys.stderr,
        )
        return 1
    testo = in_markdown(report, max_righe=args.max_righe)
    if args.uscita:
        Path(args.uscita).write_text(testo, encoding="utf-8")
        print(args.uscita)
    else:
        print(testo)
    return 0


def _inizializza(args: argparse.Namespace) -> int:
    from agente_casa.inizializza import inizializza

    cartella = Path(args.cartella)
    try:
        esito = inizializza(cartella)
    except FileNotFoundError as e:
        print(f"errore: {e}", file=sys.stderr)
        return 2
    for f in esito.creati:
        print(f"  + {f}")
    for f in esito.esistenti:
        print(f"  = {f} (già presente, lasciato com'era)")
    print(
        f"File creati: {len(esito.creati)}. Modificali e fai commit nella tua copia privata; "
        "i passi successivi sono nel README."
    )
    return 0


def _punteggio(args: argparse.Namespace) -> int:
    from agente_casa import archivio
    from agente_casa.criteri import ErroreCriteri, carica
    from agente_casa.model import Categoria
    from agente_casa.punteggio import calcola

    config = Path(args.config)
    criteri = {}
    try:
        for categoria, nome in (
            (Categoria.MERCATO, "criteri.yaml"),
            (Categoria.ASTA, "criteri-aste.yaml"),
        ):
            percorso = config / nome
            if percorso.exists():
                crit, impronta = carica(percorso)
                criteri[categoria] = (crit, impronta, percorso.as_posix())
    except ErroreCriteri as e:
        print(f"errore: {e}", file=sys.stderr)
        return 1
    if not criteri:
        print(f"Nessun criterio in {config} (criteri.yaml, criteri-aste.yaml): punteggio saltato.")
        print("Crea i file con `agente-casa inizializza` e modificali.")
        return 0
    if args.controlla:
        print("Criteri validi: " + ", ".join(f for _, _, f in criteri.values()))
        return 0

    risultato = calcola(archivio.carica(Path(args.dati)).immobili, criteri)
    uscita = Path(args.uscita) if args.uscita else Path(args.dati) / "punteggi.json"
    cambiato = archivio.scrivi_se_diverso(uscita, archivio.in_json(risultato))
    conteggi = ", ".join(f"{k} {v}" for k, v in risultato["conteggi"].items())
    print(f"Punteggi in {uscita} ({'aggiornato' if cambiato else 'invariato'}): {conteggi}")
    for riga in risultato["immobili"][: args.mostra]:
        print(
            f"{riga['punteggio']:>3} (max {riga['massimo']:>3}) {riga['esito']:<13} {riga['id']} · "
            f"{riga['comune']} · {riga['prezzo']} € · {riga['mq']} m²"
        )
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

    p = sub.add_parser(
        "consolida",
        help="unisce gli annunci in immobili e aggiorna data/ (storico prezzi, eventi, indice)",
    )
    p.add_argument("sorgente", nargs="?", help="file .mbox o .eml")
    p.add_argument("--gmail", action="store_true", help="legge da Gmail invece che da un file")
    p.add_argument("--etichetta", default="casa/avvisi", help="etichetta Gmail (con --gmail)")
    p.add_argument(
        "--massimo", type=int, default=500, help="email massime da Gmail (0 = nessun limite)"
    )
    p.add_argument(
        "--query", help="filtro di ricerca Gmail, per esempio newer_than:7d (con --gmail)"
    )
    p.add_argument("--env", default=".env", help="file con le credenziali Gmail")
    p.add_argument("--dati", default="data", help="cartella dei dati")
    p.add_argument(
        "--unioni", type=int, default=0, help="mostra fino a N immobili con più inserzioni"
    )
    p.set_defaults(func=_consolida)

    p = sub.add_parser(
        "gmail-token",
        help="consenso OAuth nel browser; salva client e refresh token nel .env locale",
    )
    p.add_argument("--client", required=True, help="file JSON del client OAuth (Desktop app)")
    p.add_argument("--env", default=".env", help="file in cui salvare le credenziali")
    p.set_defaults(func=_gmail_token)

    p = sub.add_parser(
        "gmail-prova",
        help="legge da Gmail le email con l'etichetta e stampa la copertura (sola lettura)",
    )
    p.add_argument("--etichetta", default="casa/avvisi", help="etichetta Gmail da leggere")
    p.add_argument("--massimo", type=int, default=100, help="email massime da leggere")
    p.add_argument("--env", default=".env", help="file con le credenziali")
    p.add_argument("--uscita", help="file in cui scrivere il report (default: a video)")
    p.add_argument("--max-righe", type=int, default=200, help="righe massime per elenco")
    p.set_defaults(func=_gmail_prova)

    p = sub.add_parser(
        "inizializza",
        help="crea config/*.yaml dagli esempi nella tua copia privata; non sovrascrive nulla",
    )
    p.add_argument("--cartella", default=".", help="radice del repository (default: qui)")
    p.set_defaults(func=_inizializza)

    p = sub.add_parser(
        "punteggio",
        help="applica config/criteri*.yaml agli immobili e scrive data/punteggi.json",
    )
    p.add_argument("--dati", default="data", help="cartella dei dati")
    p.add_argument(
        "--config", default="config", help="cartella con criteri.yaml e criteri-aste.yaml"
    )
    p.add_argument("--uscita", help="file di uscita (default: <dati>/punteggi.json)")
    p.add_argument("--mostra", type=int, default=10, help="mostra i primi N immobili")
    p.add_argument("--controlla", action="store_true", help="valida i criteri senza calcolare")
    p.set_defaults(func=_punteggio)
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
