"""Interfaccia a riga di comando."""

from __future__ import annotations

import argparse
import json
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
    from agente_casa.luoghi import ErroreLuoghi, Luoghi
    from agente_casa.parsers import elabora
    from agente_casa.privacy import carica_dati_personali
    from agente_casa.sanifica import Ricerche, sanifica_messaggio
    from agente_casa.sorgenti import leggi_email

    uscita = Path(args.uscita)
    dati_personali = carica_dati_personali(Path.cwd()) + list(args.nome)
    ricerche = Ricerche()  # stessi segnaposto per tutto il lotto
    luoghi = None
    if args.luoghi:
        try:
            luoghi = Luoghi.carica(Path(args.luoghi))
        except ErroreLuoghi as e:
            print(f"errore: {e}", file=sys.stderr)
            return 2
        dati_personali += luoghi.reali()  # un luogo reale rimasto blocca l'esempio
    rifiutati = 0
    if not args.scegli:
        for i, (rif, msg) in enumerate(leggi_email(Path(args.sorgente))):
            esito = elabora(msg, rif)
            portale = esito.portale.value if esito.portale else "sconosciuto"
            dati = sanifica_messaggio(msg, args.nome, ricerche, luoghi).as_bytes()
            nome = f"{i:04d}-{esito.tipo.nome if esito.tipo else 'sconosciuto'}.eml"
            rifiutati += not _scrivi_esempio(dati, uscita / portale / nome, dati_personali)
        _avvisi_luoghi(luoghi)
        return 1 if rifiutati else 0

    scelte = scegli(candidate(Path(args.sorgente)), massimo=args.massimo)
    indice = []
    for c in sorted(scelte, key=lambda c: (c.portale, c.nome_file)):
        dati = sanifica_messaggio(c.msg, args.nome, ricerche, luoghi).as_bytes()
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
    _avvisi_luoghi(luoghi)
    return 1 if rifiutati else 0


def _avvisi_luoghi(luoghi) -> None:
    if luoghi is None:
        return
    for avviso in dict.fromkeys(luoghi.avvisi):
        print(f"ATTENZIONE: {avviso}", file=sys.stderr)
    print(
        "Luoghi di fantasia applicati: rigenera gli expected "
        "(`uv run pytest tests/test_golden.py --aggiorna-golden`) e rileggi gli esempi."
    )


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

    from agente_casa import archivio, link_email
    from agente_casa.consolida import Consolidatore
    from agente_casa.parsers import elabora
    from agente_casa.parsers.base import data_ricezione

    if bool(args.sorgente) == bool(args.gmail):
        print("errore: indica un file .mbox/.eml oppure --gmail", file=sys.stderr)
        return 2
    if args.link_email and not link_email.percorso_ammesso(Path(args.link_email), Path(args.dati)):
        print(
            "errore: --link-email contiene link personali: indica un file fuori da --dati e da "
            "ogni repository git",
            file=sys.stderr,
        )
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
    if args.link_email and link_email.attivo(Path(args.config)):
        # Da tutte le email lette, anche già elaborate: la notifica può partire in un giro dopo.
        link_email.scrivi(Path(args.link_email), link_email.raccogli(m for _, m in coppie))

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
    from agente_casa.punteggio import avvisi_soglie, calcola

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
    suggeriti = sum(risultato["suggerimenti"].values())
    if suggeriti:
        print(f"Suggerimenti dei portali, fuori dalle ricerche e in fondo all'elenco: {suggeriti}")
    for riga in [r for r in risultato["immobili"] if not r["suggerimento"]][: args.mostra]:
        print(
            f"{riga['punteggio']:>3} (max {riga['massimo']:>3}) {riga['esito']:<13} {riga['id']} · "
            f"{riga['comune']} · {riga['prezzo']} € · {riga['mq']} m²"
        )
    for avviso in avvisi_soglie(risultato["immobili"], criteri):
        print(f"attenzione: {avviso}")
    return 0


_NON_CONFIGURATO = (
    "Telegram non configurato (TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID): notifiche saltate. "
    "Per attivarle vedi docs/guida-configurazione.md, passo 8."
)


def _telegram_prova(args: argparse.Namespace) -> int:
    from agente_casa import telegram
    from agente_casa.gmail import scrivi_env

    env = Path(args.env)
    conf = telegram.configurazione(env)
    if conf is None:
        print(
            "errore: manca TELEGRAM_BOT_TOKEN. Crea un bot con @BotFather (/newbot) e scrivi il "
            f"token in {env} come TELEGRAM_BOT_TOKEN=...",
            file=sys.stderr,
        )
        return 1
    client = telegram.ClientTelegram(conf["TELEGRAM_BOT_TOKEN"])
    try:
        chat_id = conf["TELEGRAM_CHAT_ID"]
        if not chat_id:
            chat = client.chat_recenti()
            if len(chat) != 1:
                print(
                    f"errore: trovate {len(chat)} chat. Manda un messaggio al tuo bot da Telegram "
                    "(solo tu) e rilancia il comando.",
                    file=sys.stderr,
                )
                return 1
            chat_id = str(chat[0]["id"])
            scrivi_env(env, {"TELEGRAM_CHAT_ID": chat_id})
            print(f"Chat trovata e salvata in {env}: TELEGRAM_CHAT_ID={chat_id}")
        client.invia(
            chat_id,
            f"⚙️ <b>Agente Casa</b>: prova riuscita, le notifiche arrivano qui. {telegram.SISTEMA}",
        )
    except telegram.ErroreTelegram as e:
        print(f"errore: {e}", file=sys.stderr)
        return 1
    print("Messaggio di prova inviato. Copia TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID nei segreti.")
    return 0


def _notifica(args: argparse.Namespace) -> int:
    from datetime import UTC, datetime

    from agente_casa import comandi, link_email, telegram
    from agente_casa.criteri import ErroreCriteri, carica

    dati = Path(args.dati)
    percorso = dati / "punteggi.json"
    if not percorso.exists():
        print(f"Nessun {percorso}: niente da notificare (il punteggio non è attivo).")
        return 0
    punteggi = json.loads(percorso.read_text(encoding="utf-8"))
    silenzio = None
    criteri = Path(args.config) / "criteri.yaml"
    if criteri.exists():
        try:
            silenzio = (carica(criteri)[0].notifiche or {}).get("silenzio_notturno")
        except ErroreCriteri as e:
            print(f"errore: {e}", file=sys.stderr)
            return 1

    invia = None
    if not args.prova:
        conf = telegram.configurazione(Path(args.env))
        if conf is None or not conf["TELEGRAM_CHAT_ID"]:
            print(_NON_CONFIGURATO)
            return 0
        client = telegram.ClientTelegram(conf["TELEGRAM_BOT_TOKEN"])

        def invia(testo, pulsanti, silenzioso, azioni):
            client.invia(conf["TELEGRAM_CHAT_ID"], testo, pulsanti, silenzioso, azioni)

    # Gli immobili che hai scartato (in decisioni.yaml o con 👎 / /scarta) non si notificano più.
    stati = comandi.stati_effettivi(
        comandi.leggi_decisioni(Path(args.decisioni)), comandi.leggi_comandi(dati)
    )
    esclusi = {k for k, v in stati.items() if v == "scartato"}
    link = {}
    if args.link_email and link_email.attivo(Path(args.config)):
        link = link_email.leggi(Path(args.link_email))
    try:
        esito = telegram.notifica(dati, punteggi, datetime.now(UTC), invia, silenzio, esclusi, link)
    except telegram.ErroreTelegram as e:
        print(f"errore: {e}", file=sys.stderr)
        return 1
    if esito.primo_giro:
        print(
            f"Primo giro: {len(esito.registrate_senza_invio)} immobili già sopra soglia "
            "registrati senza inviarli" + (" (prova: nulla scritto)." if args.prova else ".")
        )
    else:
        verbo = "da inviare (prova)" if args.prova else "inviate"
        print(
            f"Notifiche {verbo}: {len(esito.inviate)}; solo registrate: "
            f"{len(esito.registrate_senza_invio)}"
        )
    return 0


def _comandi(args: argparse.Namespace) -> int:
    from datetime import UTC, datetime

    from agente_casa import comandi, telegram

    conf = telegram.configurazione(Path(args.env))
    if conf is None or not conf["TELEGRAM_CHAT_ID"]:
        print(_NON_CONFIGURATO)
        return 0
    dati = Path(args.dati)
    client = telegram.ClientTelegram(conf["TELEGRAM_BOT_TOKEN"])
    try:
        ultimo = comandi.ultimo_update(dati)
        # offset = ultimo + 1 conferma a Telegram gli update del giro precedente: ultimo viene da
        # data/telegram.json, quindi dal commit, e si conferma solo ciò che è nel repository.
        aggiornamenti = client.aggiornamenti(ultimo)
        esito = comandi.interpreta(
            aggiornamenti, conf["TELEGRAM_CHAT_ID"], comandi.indice_id(dati), ultimo=ultimo
        )
    except telegram.ErroreTelegram as e:
        print(f"errore: {e}", file=sys.stderr)
        return 1
    for riga in esito.info:
        print(riga)
    for avviso in esito.avvisi:  # un buco non ferma il giro: si registra quello che c'è
        print(avviso, file=sys.stderr)
    if args.prova:
        for c in esito.comandi:
            print(json.dumps(c.riga(), ensure_ascii=False))
        print(f"Prova: {len(esito.comandi)} comandi, nulla registrato né confermato.")
        return 0
    # Si registra e basta: nessuna conferma esplicita a Telegram. La conferma è la getUpdates del
    # giro successivo, con l'ultimo update_id del commit; se il commit si perde, gli stessi update
    # tornano e si registrano di nuovo (registra non duplica gli update_id).
    gia = {c["update_id"] for c in comandi.leggi_comandi(dati)}
    comandi.registra(dati, esito.comandi)
    if esito.ultimo_update_id is not None:
        comandi.salva_ultimo_update(dati, esito.ultimo_update_id)
    # Le risposte vengono dopo il salvataggio e non sono essenziali: un errore è un avviso.
    risposte, callback = esito.da_rispondere(gia)
    for id_query, testo in callback:
        if not client.rispondi_pulsante(id_query, testo):
            print(
                "::warning::Telegram: conferma di un pulsante rifiutata (troppo vecchia?); "
                "il comando è registrato.",
                file=sys.stderr,
            )
    # Il messaggio del pulsante dice cosa è stato registrato e perde 👍/👎: la chat resta lo
    # specchio di data/comandi.jsonl. I link agli annunci restano.
    ora = datetime.now(UTC)
    for m in esito.da_modificare(gia):
        try:
            client.modifica_messaggio(
                m.chat_id, m.message_id, m.testo_nuovo(ora), m.entita, m.tastiera
            )
        except telegram.ErroreTelegram as e:
            print(f"::warning::{e}; il comando è registrato.", file=sys.stderr)
    if risposte:
        try:
            client.invia(conf["TELEGRAM_CHAT_ID"], "\n".join(risposte), silenzioso=True)
        except telegram.ErroreTelegram as e:
            print(f"::warning::{e}; i comandi sono registrati.", file=sys.stderr)
    print(f"Comandi registrati: {len(esito.comandi)}; ignorati da altre chat: {esito.ignorati}")
    return 0


def _notifica_file(args: argparse.Namespace) -> int:
    from agente_casa import telegram

    conf = telegram.configurazione(Path(args.env))
    if conf is None or not conf["TELEGRAM_CHAT_ID"]:
        print(_NON_CONFIGURATO)
        return 0
    client = telegram.ClientTelegram(conf["TELEGRAM_BOT_TOKEN"])
    try:
        for nome in args.file:
            percorso = Path(nome)
            if not percorso.exists():
                continue
            relativo = percorso.as_posix()
            link = f"{args.link_base.rstrip('/')}/{relativo}" if args.link_base else None
            m = telegram.messaggio_file(
                relativo, percorso.read_text(encoding="utf-8"), link, dati=Path(args.dati)
            )
            client.invia(
                conf["TELEGRAM_CHAT_ID"], m.testo, m.pulsanti, m.silenzioso, azioni=m.azioni
            )
            print(f"inviato: {relativo}")
    except telegram.ErroreTelegram as e:
        print(f"errore: {e}", file=sys.stderr)
        return 1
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
    p.add_argument(
        "--luoghi",
        help="file YAML, fuori dal repository, con i luoghi reali e quelli di fantasia: "
        "sostituisce comuni, vie, agenzie, ID degli annunci e descrizioni",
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
    p.add_argument(
        "--link-email",
        help="file temporaneo, fuori dal repository, per i link delle email da usare nei pulsanti "
        "Telegram; si scrive solo con notifiche.link_email: true in criteri.yaml",
    )
    p.add_argument("--config", default="config", help="cartella con criteri.yaml")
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

    p = sub.add_parser(
        "telegram-prova",
        help="trova la tua chat con il bot, la salva nel .env e manda un messaggio di prova",
    )
    p.add_argument("--env", default=".env", help="file con TELEGRAM_BOT_TOKEN")
    p.set_defaults(func=_telegram_prova)

    p = sub.add_parser(
        "notifica",
        help="manda su Telegram gli immobili nuovi sopra la soglia di notifica (facoltativo)",
    )
    p.add_argument("--dati", default="data", help="cartella dei dati")
    p.add_argument("--config", default="config", help="cartella con criteri.yaml")
    p.add_argument("--env", default=".env", help="file con le credenziali Telegram")
    p.add_argument(
        "--prova", action="store_true", help="mostra i messaggi senza inviarli né registrarli"
    )
    p.add_argument("--decisioni", default="decisioni.yaml", help="file delle tue decisioni")
    p.add_argument("--link-email", help="file scritto da consolida --link-email (facoltativo)")
    p.set_defaults(func=_notifica)

    p = sub.add_parser(
        "comandi",
        help="legge i comandi e i pulsanti da Telegram e li registra in data/comandi.jsonl",
    )
    p.add_argument("--dati", default="data", help="cartella dei dati")
    p.add_argument("--env", default=".env", help="file con le credenziali Telegram")
    p.add_argument("--prova", action="store_true", help="mostra i comandi senza registrarli")
    p.set_defaults(func=_comandi)

    p = sub.add_parser(
        "notifica-file", help="manda su Telegram il riassunto di dossier o report (facoltativo)"
    )
    p.add_argument("file", nargs="+", help="file Markdown in dossier/ o report/")
    p.add_argument("--link-base", help="URL della cartella del repository su GitHub")
    p.add_argument("--env", default=".env", help="file con le credenziali Telegram")
    p.add_argument("--dati", default="data", help="cartella dei dati, per i link agli annunci")
    p.set_defaults(func=_notifica_file)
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
