"""Sanificatore: da un'email di avviso reale a un esempio ripulito, committabile (doc 09, D4).

Cosa toglie:
- tutte le intestazioni tranne ``From``, ``Subject``, ``Date`` e quelle MIME
  (spariscono ``To``, ``Delivered-To``, ``Received``, ``List-Unsubscribe`` con il token
  della ricerca…);
- la parte di solo testo e le immagini incorporate: resta la sola parte HTML;
- il nome nel saluto ("Ciao <nome>,") e ogni altra occorrenza dei nomi noti (dal ``To`` e da
  ``nomi_extra``);
- gli indirizzi email, tranne quelli dei mittenti dei portali;
- i parametri degli URL: si tengono solo ``utm_campaign`` e ``utm_link`` di Idealista e
  ``utm_campaign`` e ``utm_content`` di Casa.it, che sono costanti del template e servono per
  classificare l'email e il ruolo dei link (Casa.it ha anche un link di accesso automatico
  all'account); di ``utm_link`` resta solo il ruolo, senza il codice che Idealista aggiunge
  dopo ``|`` nei suggerimenti;
- i segmenti lunghi dei percorsi (token), tranne sugli host delle immagini degli annunci;
- i link di tracciamento di Immobiliare.it, sostituiti da segnaposto numerati: lo stesso link
  originale dà lo stesso segnaposto, così si conserva il raggruppamento per annuncio;
- i link di tracciamento di Wikicasa, che contengono l'indirizzo email: quelli agli annunci
  diventano link diretti con il solo ``utm_campaign``, gli altri segnaposto;
- i pixel di tracciamento;
- i nomi delle ricerche salvate, che di solito dicono zona e budget ("Centro 250k"): diventano
  ``Ricerca A``, ``Ricerca B``…;
- i criteri della ricerca (prezzo massimo…) che Casa.it scrive sotto il nome.

Non toglie la zona (comuni, vie, agenzie, ID degli annunci, descrizioni): per quella serve un file
di corrispondenze con i luoghi di fantasia, vedi ``luoghi.py`` (``sanifica --luoghi``).
"""

from __future__ import annotations

import email
import email.policy
import html as html_mod
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from email.message import EmailMessage, Message
from email.utils import getaddresses, parseaddr
from typing import TYPE_CHECKING
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from agente_casa.parsers.wikicasa import HOST_TRACCIAMENTO as HOST_TRACCIAMENTO_WIKICASA
from agente_casa.parsers.wikicasa import annuncio_del_link

if TYPE_CHECKING:
    from agente_casa.luoghi import Luoghi

NOME_SEGNAPOSTO = "Nome Cognome"
EMAIL_SEGNAPOSTO = "utente@example.invalid"

MITTENTI_CONSENTITI = {
    "noreply@notifiche.immobiliare.it",
    "nonrispondere@idealista.it",
    "noreply@casa.it",
    "noreply@notifiche.wikicasa.it",
}

INTESTAZIONI_TENUTE = ("From", "Subject", "Date")

# Parametri da conservare, per host. Tutti gli altri si tolgono.
PARAMETRI_CONSENTITI: dict[str, set[str]] = {
    "www.idealista.it": {"utm_campaign", "utm_link"},
    "www.casa.it": {"utm_campaign", "utm_content"},
    "www.wikicasa.it": {"utm_campaign"},
}

# Host delle immagini pubbliche degli annunci e dei loghi delle agenzie: il percorso resta.
HOST_PERCORSO_INTEGRO = {
    "img4.idealista.it",
    "st1.idealista.it",
    "st3.idealista.it",
    "pwm.im-cdn.it",
    "pic.im-cdn.it",
    "www.w3.org",
}

HOST_PIXEL = {"s.ekbl.net", "col.idealista.it"}
HOST_TRACCIAMENTO = {"clicks.immobiliare.it", HOST_TRACCIAMENTO_WIKICASA}

_RE_URL = re.compile(r"https?://[^\s\"'<>()]+", re.IGNORECASE)
_RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
RE_SALUTO = re.compile(
    r"(?P<saluto>\b(?:Ciao|Gentile|Salve))(?P<prima>\s+(?:<[^>]+>\s*)*)"
    r"(?P<nome>[^,<>\n!?.]{1,60}?)(?P<dopo>\s*(?:</[^>]+>\s*)*)(?=[,<])"
)
"""Saluto con il nome, anche racchiuso in tag (``Ciao <b>Nome</b>,`` o ``Ciao Nome</div>``)."""
CRITERI_SEGNAPOSTO = "Criteri della ricerca"
RE_CRITERI = re.compile(
    r"(?P<prima>La\s+tua\s+ricerca\s[^<]*</strong>\s*<br\s*/?>\s*)(?P<criteri>[^<]*[^<\s])", re.I
)
"""I criteri della ricerca salvata nelle email di Casa.it (``Case in vendita | max € 250.000``)."""
_RE_TOKEN = re.compile(r"[A-Za-z0-9_~-]{16,}")
_RE_ATTRIBUTO_URL = re.compile(
    r"(?P<attr>\b(?:src|href|background|action))\s*=\s*(?P<q>[\"'])(?P<url>https?://.*?)(?P=q)",
    re.IGNORECASE | re.DOTALL,
)


@dataclass
class _Contesto:
    nomi: list[str] = field(default_factory=list)
    tracciamento: dict[str, str] = field(default_factory=dict)

    def segnaposto(self, url: str) -> str:
        if url not in self.tracciamento:
            host = urlsplit(url).netloc.lower()
            self.tracciamento[url] = f"https://{host}/redatto/link-{len(self.tracciamento) + 1}"
        return self.tracciamento[url]


def _valore_pulito(chiave: str, valore: str) -> str:
    """``utm_link=propertyRecommendedLink|<codice>``: il codice identifica il suggerimento."""
    return valore.split("|", 1)[0] if chiave == "utm_link" else valore


def _pulisci_url(url: str, ctx: _Contesto) -> str:
    finale = ""
    m = re.search(r"[.,;:]+$", url)
    if m:  # punteggiatura attaccata all'URL nel testo
        url, finale = url[: m.start()], m.group(0)
    grezzo = html_mod.unescape(url)
    parti = urlsplit(grezzo)
    host = parti.netloc.lower()
    if parti.path.startswith("/redatto"):  # già ripulito: l'operazione è idempotente
        return url + finale
    if host == HOST_TRACCIAMENTO_WIKICASA and (annuncio := annuncio_del_link(grezzo)):
        return _pulisci_url(annuncio, ctx) + finale
    if host in HOST_TRACCIAMENTO:
        return ctx.segnaposto(grezzo) + finale
    if host in HOST_PIXEL:
        return f"https://{host}/redatto.gif" + finale
    consentiti = PARAMETRI_CONSENTITI.get(host, set())
    query = urlencode(
        [(k, _valore_pulito(k, v)) for k, v in parse_qsl(parti.query) if k in consentiti]
    )
    percorso = parti.path
    if host not in HOST_PERCORSO_INTEGRO:
        percorso = _RE_TOKEN.sub("redatto", percorso)
    pulito = urlunsplit((parti.scheme, parti.netloc, percorso, query, ""))
    return pulito.replace("&", "&amp;") + finale


def _nomi_dal_messaggio(msg: Message) -> list[str]:
    nomi = []
    for intest in ("To", "Delivered-To", "Cc"):
        for nome, indirizzo in getaddresses(msg.get_all(intest, [])):
            if nome:
                nomi.append(nome)
            if indirizzo:
                nomi.append(indirizzo)
    return nomi


def _varianti_nome(nomi: Iterable[str]) -> list[str]:
    """Il nome completo e le parti dopo la prima (il cognome).

    Il nome di battesimo da solo non si sostituisce: compare anche negli indirizzi
    (es. "via Marco Polo") e il sanificatore li rovinerebbe.
    """
    varianti: set[str] = set()
    for n in nomi:
        n = n.strip().strip('"')
        if not n or "@" in n:
            continue
        varianti.add(n)
        parti = [p for p in re.split(r"[\s.]+", n) if p]
        varianti.update(p for p in parti[1:] if len(p) >= 3)
    return sorted(varianti, key=len, reverse=True)


def sanifica_html(html: str, nomi: Iterable[str] = (), ctx: _Contesto | None = None) -> str:
    ctx = ctx or _Contesto()
    # 1. saluto: qualunque nome; il nome trovato si toglie anche dal resto dell'email
    #    (es. il testo di anteprima "<nome>, abbiamo selezionato…")
    nomi = [*nomi, *(m.group("nome").strip() for m in RE_SALUTO.finditer(html))]
    nomi = [n for n in nomi if n != NOME_SEGNAPOSTO]
    html = RE_SALUTO.sub(
        lambda m: f"{m.group('saluto')}{m.group('prima')}{NOME_SEGNAPOSTO}{m.group('dopo')}", html
    )
    # 2. URL: prima i valori interi degli attributi (un URL tra apici singoli può contenere
    #    virgolette doppie, es. il JSON nel pixel di Idealista), poi gli URL nel testo
    html = _RE_ATTRIBUTO_URL.sub(
        lambda m: (
            f"{m.group('attr')}={m.group('q')}{_pulisci_url(m.group('url'), ctx)}{m.group('q')}"
        ),
        html,
    )
    html = _RE_URL.sub(lambda m: _pulisci_url(m.group(0), ctx), html)
    html = RE_CRITERI.sub(lambda m: m.group("prima") + CRITERI_SEGNAPOSTO, html)
    # 3. indirizzi email non dei portali
    html = _RE_EMAIL.sub(
        lambda m: m.group(0) if m.group(0).lower() in MITTENTI_CONSENTITI else EMAIL_SEGNAPOSTO,
        html,
    )
    # 4. nomi noti, ovunque (parole intere, senza distinzione di maiuscole)
    for nome in _varianti_nome(nomi):
        html = re.sub(rf"(?<!\w){re.escape(nome)}(?!\w)", NOME_SEGNAPOSTO, html, flags=re.I)
    return html


def _parte_html(msg: Message) -> str | None:
    for parte in msg.walk():
        if parte.get_content_type() == "text/html":
            dati = parte.get_payload(decode=True)
            return dati.decode(parte.get_content_charset() or "utf-8", "replace")
    return None


def _spezza_righe_lunghe(html: str, massimo: int = 900) -> str:
    """Le righe sopra i 998 caratteri non sono ammesse in un'email 8bit: si va a capo tra i tag."""
    righe = []
    for riga in html.splitlines():
        if len(riga) > massimo:
            riga = re.sub(r">\s*<", ">\n<", riga)
            riga = "\n".join(_spezza_spazi(r, massimo) for r in riga.split("\n"))
        righe.append(riga)
    return "\n".join(righe) + "\n"


def _spezza_spazi(riga: str, massimo: int) -> str:
    if len(riga) <= massimo:
        return riga
    pezzi, corrente = [], ""
    for parola in riga.split(" "):
        if corrente and len(corrente) + 1 + len(parola) > massimo:
            pezzi.append(corrente)
            corrente = parola
        else:
            corrente = f"{corrente} {parola}" if corrente else parola
    pezzi.append(corrente)
    return "\n".join(pezzi)


class EmailNonSanificabile(ValueError):
    pass


RE_RICERCA_SEGNAPOSTO = re.compile(r"^Ricerca [A-Z]{1,2}$")
"""Forma dei nomi di ricerca negli esempi: i nomi veri dicono zona e budget dell'utente."""


def _lettere(n: int) -> str:
    """0 → A, 25 → Z, 26 → AA."""
    return chr(65 + n) if n < 26 else _lettere(n // 26 - 1) + chr(65 + n % 26)


@dataclass
class Ricerche:
    """Segnaposto stabili per i nomi delle ricerche salvate, condivisi da un lotto di email:
    la stessa ricerca diventa sempre la stessa ``Ricerca A``."""

    mappa: dict[str, str] = field(default_factory=dict)

    def segnaposto(self, nome: str) -> str:
        if RE_RICERCA_SEGNAPOSTO.match(nome):
            return nome
        chiave = " ".join(nome.split()).lower()
        if chiave not in self.mappa:
            self.mappa[chiave] = f"Ricerca {_lettere(len(self.mappa))}"
        return self.mappa[chiave]


def nomi_ricerche(msg: Message) -> list[str]:
    """Nomi delle ricerche salvate citati nell'email, letti dai parser (oggetto e annunci)."""
    from agente_casa.parsers import elabora  # import qui: i parser non dipendono dal sanificatore

    esito = elabora(msg, "sanifica")
    nomi = {a.ricerca for a in esito.annunci if a.ricerca}
    if esito.tipo and esito.tipo.ricerca:
        nomi.add(esito.tipo.ricerca)
    return sorted((n for n in nomi if n.strip()), key=len, reverse=True)


def descrizioni_annunci(msg: Message) -> list[str]:
    """Descrizioni degli annunci lette dai parser: le scrivono le agenzie e citano i luoghi."""
    from agente_casa.parsers import elabora

    esito = elabora(msg, "sanifica")
    return [a.descrizione.valore for a in esito.annunci if a.descrizione.valore]


def sostituisci_ricerche(testo: str, nomi: Iterable[str], ricerche: Ricerche) -> str:
    for nome in nomi:
        # Gli spazi possono diventare a capo (oggetti piegati, HTML spezzato).
        modello = r"\s+".join(re.escape(p) for p in nome.split())
        testo = re.sub(modello, ricerche.segnaposto(nome), testo, flags=re.I)
    return testo


def sanifica_messaggio(
    msg: Message,
    nomi_extra: Iterable[str] = (),
    ricerche: Ricerche | None = None,
    luoghi: Luoghi | None = None,
) -> EmailMessage:
    """Restituisce un nuovo messaggio con la sola parte HTML ripulita e le intestazioni minime.

    I nomi delle ricerche salvate (es. "Centro 250k") diventano ``Ricerca A``, ``Ricerca B``…:
    passa lo stesso ``ricerche`` a tutte le email di un lotto per avere segnaposto coerenti.
    Con ``luoghi`` anche comuni, vie, agenzie, ID e descrizioni diventano di fantasia: passa lo
    stesso oggetto a tutto il lotto, così lo stesso annuncio ha sempre lo stesso ID.
    """
    html = _parte_html(msg)
    if html is None:
        raise EmailNonSanificabile("l'email non ha una parte HTML")
    mittente = parseaddr(msg.get("From", ""))[1].lower()
    if mittente not in MITTENTI_CONSENTITI:
        raise EmailNonSanificabile(f"mittente non riconosciuto: dominio {mittente.split('@')[-1]}")
    ricerche = ricerche if ricerche is not None else Ricerche()
    nomi_r = nomi_ricerche(msg)
    nomi = [*_nomi_dal_messaggio(msg), *nomi_extra]
    pulito = sostituisci_ricerche(sanifica_html(html, nomi), nomi_r, ricerche)
    if luoghi is not None:
        pulito = luoghi.html(pulito, descrizioni_annunci(msg))
    pulito = _spezza_righe_lunghe(pulito)

    nuovo = EmailMessage(policy=email.policy.default.clone(utf8=True))
    nuovo["From"] = mittente
    oggetto = " ".join(str(msg.get("Subject", "")).split())
    oggetto = sostituisci_ricerche(sanifica_html(oggetto, nomi), nomi_r, ricerche)
    nuovo["Subject"] = luoghi.testo(oggetto) if luoghi is not None else oggetto
    nuovo["Date"] = msg.get("Date", "")
    nuovo.set_content(pulito, subtype="html", charset="utf-8", cte="8bit")
    return nuovo


def sanifica_bytes(dati: bytes, nomi_extra: Iterable[str] = ()) -> bytes:
    msg = email.message_from_bytes(dati, policy=email.policy.default)
    return sanifica_messaggio(msg, nomi_extra).as_bytes()
