"""Adapter je Ratsinformationssystem-Produkt.

Jeder Adapter bekommt die Basisadresse eines Systems und einen Suchbegriff und
liefert eine Liste von Treffern (dict) mit den Feldern:
  id      eindeutige Kennung im jeweiligen System (z. B. Vorlagennummer)
  titel   Betreff der Vorlage
  url     Link zur Vorlage
  datum   Datum (falls bekannt, sonst "")
  art     Vorlagenart / Gremium (falls bekannt, sonst "")
  auszug  Textauszug mit Fundstelle (falls bekannt, sonst "")

Wir nutzen jeweils die eingebaute Suche des Systems, so wie sie auch im
Browser angeboten wird. Es wird nichts umgangen: Systeme mit Bot-Schutz
melden wir als "gesperrt".
"""

from __future__ import annotations

import datetime as dt
import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (compatible; Ratsinfo-Radar/1.0; "
    "+https://github.com/) Python-requests"
)
TIMEOUT = 60


class Gesperrt(Exception):
    """Das System blockiert automatische Abrufe (Bot-Schutz, Firewall)."""


class NichtUnterstuetzt(Exception):
    """Für dieses System gibt es (noch) keinen passenden Adapter."""


def neue_sitzung() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    s.headers["Accept-Language"] = "de-DE,de;q=0.9"
    return s


def _pruefe_antwort(r: requests.Response) -> None:
    text = r.text[:3000]
    if r.status_code in (401, 403, 429) or "Verifying Browser" in text \
            or "Zugriff prüfen" in text or "Request Rejected" in text:
        raise Gesperrt(f"HTTP {r.status_code}, Bot-Schutz oder Firewall")
    r.raise_for_status()


def _text(el) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el else ""


def _jahre_zurueck(n: int) -> dt.date:
    heute = dt.date.today()
    return heute.replace(year=heute.year - n)


# --------------------------------------------------------------------------
# SessionNet (Somacos)
# --------------------------------------------------------------------------

def sessionnet(s: requests.Session, adresse: str, begriff: str) -> list[dict]:
    basis = adresse.rstrip("/") + "/"
    seite = None
    for endung in ("asp", "php"):
        r = s.get(basis + f"vo0040.{endung}", timeout=TIMEOUT)
        if r.status_code == 404:
            continue
        _pruefe_antwort(r)
        seite = r
        break
    if seite is None:
        raise NichtUnterstuetzt("Vorlagensuche (vo0040) nicht gefunden")

    soup = BeautifulSoup(seite.text, "html.parser")
    feld = soup.find("input", attrs={"name": "__swords"})
    form = feld.find_parent("form") if feld else None
    if form is None:
        raise NichtUnterstuetzt("Suchformular nicht gefunden")

    daten = {}
    for inp in form.find_all("input"):
        name = inp.get("name")
        if not name or inp.get("type") in ("submit", "button", "reset"):
            continue
        if inp.get("type") in ("radio", "checkbox") and not inp.has_attr("checked"):
            continue
        daten[name] = inp.get("value", "")
    daten["__swords"] = begriff
    if "__axxdat_full" in daten:
        daten["__axxdat_full"] = _jahre_zurueck(5).isoformat()
    ziel = urljoin(seite.url, form.get("action") or seite.url)
    r = s.post(ziel, data=daten, timeout=TIMEOUT)
    _pruefe_antwort(r)

    soup = BeautifulSoup(r.text, "html.parser")
    treffer = []
    for a in soup.select("td.volink a[href*='vo0050'], a[href*='__kvonr=']"):
        m = re.search(r"__kvonr=(\d+)", a["href"])
        if not m:
            continue
        titel = _text(a)
        if not titel:
            continue
        treffer.append({
            "id": m.group(1),
            "titel": titel,
            "url": urljoin(r.url, a["href"]),
            "datum": "",
            "art": "",
            "auszug": "",
        })
    return _eindeutig(treffer)


# --------------------------------------------------------------------------
# SD.NET RIM (Sternberg)
# --------------------------------------------------------------------------

def sdnet(s: requests.Session, adresse: str, begriff: str) -> list[dict]:
    basis = adresse.rstrip("/")
    r = s.get(basis + "/vorlagen", timeout=TIMEOUT)
    _pruefe_antwort(r)
    soup = BeautifulSoup(r.text, "html.parser")
    form = soup.find("form", id="vorlagenForm")
    if form is None:
        raise NichtUnterstuetzt("Vorlagensuche nicht gefunden")
    daten = {}
    for inp in form.find_all(["input", "select"]):
        name = inp.get("name")
        if not name or inp.get("type") in ("submit", "button"):
            continue
        if inp.name == "select":
            daten[name] = "-1"
        elif inp.get("type") in ("checkbox", "radio"):
            if inp.has_attr("checked"):
                daten[name] = inp.get("value", "on")
        else:
            daten[name] = inp.get("value", "")
    daten["terms"] = begriff
    daten["datefrom"] = ""
    daten["dateto"] = ""
    r = s.post(basis + "/vorlagen", data=daten, timeout=TIMEOUT)
    _pruefe_antwort(r)

    soup = BeautifulSoup(r.text, "html.parser")
    treffer = []
    for tr in soup.select("table.table-vorlagen tbody tr"):
        betreff = tr.select_one("td.column-betreff")
        if not betreff:
            continue
        nr_link = betreff.find("a")
        nummer = _text(nr_link)
        span = betreff.find("span")
        titel = _text(span) or _text(betreff)
        art = _text(betreff).replace(nummer, "", 1).replace(titel, "").strip(" -")
        termin = tr.select_one("td.column-termin")
        datum = ""
        if termin:
            m = re.search(r"\d{2}\.\d{2}\.\d{4}", _text(termin))
            datum = m.group(0) if m else ""
            gremium = _text(termin.find("span"))
            if gremium:
                art = f"{art} · {gremium}" if art else gremium
        treffer.append({
            "id": nummer or titel,
            "titel": titel,
            "url": nr_link["href"] if nr_link and nr_link.get("href") else basis + "/vorlagen",
            "datum": datum,
            "art": art,
            "auszug": "",
        })
    return _eindeutig(treffer)


# --------------------------------------------------------------------------
# gremien.info (Plattform hinter *.gremien.info)
# --------------------------------------------------------------------------

def gremieninfo(s: requests.Session, adresse: str, begriff: str) -> list[dict]:
    basis = adresse.rstrip("/")
    r = s.post(
        basis + "/api.php",
        files={  # multipart/form-data wie im Browser
            "id": (None, "submissions"),
            "action": (None, "search"),
            "search": (None, begriff),
            "kriterium": (None, "vl"),
        },
        timeout=TIMEOUT,
    )
    _pruefe_antwort(r)
    try:
        daten = r.json()
    except ValueError:
        raise NichtUnterstuetzt("Antwort ist kein JSON: " + r.text[:120])
    treffer = []
    for x in daten.get("results", []) if isinstance(daten, dict) else []:
        auszug = ""
        for p in x.get("previews") or []:
            auszug = re.sub(r"\[/?b\]", "", p.get("vorschau_text", "")).strip()
            break
        if not auszug and x.get("preview_texts"):
            auszug = x["preview_texts"][0]
        datum = (x.get("erstellungsdatum") or "")[:10]
        if re.match(r"\d{4}-\d{2}-\d{2}", datum):
            j, m, t = datum.split("-")
            datum = f"{t}.{m}.{j}"
        treffer.append({
            "id": x.get("alias") or str(x.get("id")),
            "titel": re.sub(r"\s+", " ", x.get("name") or "").strip(),
            "url": f"{basis}/submission?id={x.get('id')}",
            "datum": datum,
            "art": (x.get("type") or {}).get("name", ""),
            "auszug": re.sub(r"\s+", " ", auszug).strip()[:300],
        })
    return _eindeutig(treffer)


# --------------------------------------------------------------------------
# ALLRIS 4 (CC e-gov), Volltextsuche
# --------------------------------------------------------------------------

def allris(s: requests.Session, adresse: str, begriff: str) -> list[dict]:
    basis = adresse.rstrip("/") + "/"
    beginn = _jahre_zurueck(5).strftime("%Y%m%d")
    ende = (dt.date.today() + dt.timedelta(days=365)).strftime("%Y%m%d")
    r = s.get(
        basis + "vo040",
        params={"ORDER": "score", "SUCHWORT": begriff, "BEGINN": beginn, "ENDE": ende},
        timeout=TIMEOUT,
    )
    if r.status_code == 404:
        raise NichtUnterstuetzt("ALLRIS-4-Suche nicht gefunden (ältere ALLRIS-Version?)")
    _pruefe_antwort(r)
    if "allris" not in r.text.lower():
        raise NichtUnterstuetzt("Antwort sieht nicht nach ALLRIS 4 aus")
    soup = BeautifulSoup(r.text, "html.parser")
    treffer = []
    for a in soup.select("a[href*='vo020?VOLFDNR=']"):
        m = re.search(r"VOLFDNR=(\d+)", a["href"])
        text = _text(a)
        if not m or not text:
            continue
        nr = re.match(r"^(\S+/\S+)\s+(.*)$", text)
        tr = a.find_parent("tr")
        datum = ""
        if tr:
            d = re.search(r"\d{2}\.\d{2}\.\d{4}", _text(tr))
            datum = d.group(0) if d else ""
        treffer.append({
            "id": nr.group(1) if nr else m.group(1),
            "titel": nr.group(2) if nr else text,
            "url": urljoin(r.url, a["href"]).replace("&refresh=false", ""),
            "datum": datum,
            "art": "",
            "auszug": "",
        })
    return _eindeutig(treffer)


def _eindeutig(treffer: list[dict]) -> list[dict]:
    gesehen, aus = set(), []
    for t in treffer:
        if t["id"] in gesehen:
            continue
        gesehen.add(t["id"])
        aus.append(t)
    return aus


ADAPTER = {
    "sessionnet": sessionnet,
    "sdnet": sdnet,
    "gremieninfo": gremieninfo,
    "allris": allris,
}
