"""Ratsinfo-Radar: durchsucht alle Systeme aus systeme.csv nach den Begriffen
aus suchbegriffe.txt und merkt sich, was schon bekannt ist.

Aufruf:  python -m radar.scan            (alle Systeme)
         python -m radar.scan Unna Essen (nur diese Systeme, zum Testen)
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

from . import bericht
from .adapters import ADAPTER, Gesperrt, NichtUnterstuetzt, neue_sitzung

WURZEL = Path(__file__).resolve().parent.parent
DATEN = WURZEL / "daten"
BEKANNT = DATEN / "bekannt.json"
PAUSE = 1.0  # Sekunden zwischen zwei Anfragen an dasselbe System (höflich bleiben)


def lade_systeme() -> list[dict]:
    with open(WURZEL / "systeme.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter=";"))


def lade_begriffe() -> list[str]:
    zeilen = (WURZEL / "suchbegriffe.txt").read_text(encoding="utf-8").splitlines()
    return [z.strip() for z in zeilen if z.strip() and not z.strip().startswith("#")]


def _norm(t: str) -> str:
    t = t.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    t = unicodedata.normalize("NFKD", t)
    return re.sub(r"[^a-z0-9]+", "", t)


def passt(treffer: dict, begriff: str) -> bool:
    """Bei Begriffen aus mehreren Wörtern müssen alle Wörter (außer Füllwörtern)
    im Titel oder Auszug stehen. Einzelwörter vertrauen wir der Suche des Systems."""
    woerter = [w for w in re.split(r"\s+", begriff) if w.lower() not in {"aus", "der", "die", "das", "von", "und"}]
    if len(woerter) <= 1:
        return True
    text = _norm(treffer.get("titel", "") + " " + treffer.get("auszug", ""))
    return all(_norm(w) in text for w in woerter)


def scanne(nur: list[str] | None = None) -> None:
    systeme = lade_systeme()
    if nur:
        systeme = [s for s in systeme if s["name"] in nur]
    begriffe = lade_begriffe()
    bekannt = json.loads(BEKANNT.read_text(encoding="utf-8")) if BEKANNT.exists() else {}
    erster_lauf = not bekannt
    heute = dt.date.today().isoformat()

    neu: list[dict] = []
    status: list[dict] = []

    for system in systeme:
        name, adapter_name = system["name"], system["adapter"]
        adapter = ADAPTER.get(adapter_name)
        if adapter is None:
            status.append({"name": name, "status": "kein Adapter", "info": system.get("hinweis", ""), "treffer": 0})
            print(f"- {name}: übersprungen ({system.get('hinweis') or 'kein Adapter'})")
            continue

        sitzung = neue_sitzung()
        anzahl, fehler = 0, ""
        zustand = "ok"
        for begriff in begriffe:
            try:
                ergebnisse = adapter(sitzung, system["adresse"], begriff)
            except Gesperrt as e:
                zustand, fehler = "gesperrt", str(e)
                break
            except NichtUnterstuetzt as e:
                zustand, fehler = "nicht unterstützt", str(e)
                break
            except Exception as e:  # Netzwerkfehler, Zeitüberschreitung usw.
                zustand, fehler = "Fehler", f"{type(e).__name__}: {e}"[:200]
                break
            for t in ergebnisse:
                if not passt(t, begriff):
                    continue
                schluessel = f"{name}|{t['id']}"
                eintrag = bekannt.get(schluessel)
                if eintrag is None:
                    eintrag = {
                        "system": name,
                        "kreis": system["kreis"],
                        "verband": system["verband"],
                        **t,
                        "begriffe": [begriff],
                        "erstmals_gefunden": heute,
                    }
                    bekannt[schluessel] = eintrag
                    neu.append(eintrag)
                elif begriff not in eintrag["begriffe"]:
                    eintrag["begriffe"].append(begriff)
                anzahl += 1
            time.sleep(PAUSE)
        status.append({"name": name, "status": zustand, "info": fehler, "treffer": anzahl})
        print(f"- {name}: {zustand} ({anzahl} Treffer){' – ' + fehler if fehler else ''}", flush=True)

    DATEN.mkdir(exist_ok=True)
    BEKANNT.write_text(json.dumps(bekannt, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    bericht.schreibe(bekannt, neu, status, erster_lauf, teil_lauf=bool(nur))

    print(f"\n{len(neu)} neue Vorlagen, insgesamt {len(bekannt)} bekannt.")
    ausgabe = os.environ.get("GITHUB_OUTPUT")
    if ausgabe:
        with open(ausgabe, "a") as f:
            f.write(f"neu={len(neu)}\nerster_lauf={'ja' if erster_lauf else 'nein'}\n")


if __name__ == "__main__":
    scanne(sys.argv[1:] or None)
