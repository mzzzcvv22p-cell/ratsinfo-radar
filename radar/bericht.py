"""Schreibt die Ergebnisdateien: Übersicht (TREFFER.md), Tabellen (CSV) und den
Text für die Benachrichtigung über neue Treffer (daten/neu.md)."""

from __future__ import annotations

import csv
import os
import datetime as dt
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
DATEN = WURZEL / "daten"

SYMBOL = {"ok": "✅", "gesperrt": "⛔", "nicht unterstützt": "⚠️", "Fehler": "❌", "kein Adapter": "➖"}


def _sortkey(e: dict):
    d = e.get("datum") or ""
    iso = f"{d[6:10]}-{d[3:5]}-{d[0:2]}" if len(d) == 10 and d[2] == "." else d
    return (e.get("erstmals_gefunden", ""), iso)


def _zelle(t: str) -> str:
    return (t or "").replace("|", "/").replace("\n", " ")


def _zeile(e: dict) -> str:
    titel = _zelle(e["titel"])[:180]
    return (f"| {e.get('datum') or '–'} | {_zelle(e['system'])} | [{titel}]({e['url']}) "
            f"| {_zelle(e.get('art', ''))} | {', '.join(e.get('begriffe', []))} |")


def schreibe(bekannt: dict, neu: list[dict], status: list[dict], erster_lauf: bool, teil_lauf: bool) -> None:
    alle = sorted(bekannt.values(), key=_sortkey, reverse=True)
    jetzt = dt.datetime.now().strftime("%d.%m.%Y %H:%M")

    with open(DATEN / "treffer.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["erstmals_gefunden", "system", "kreis", "verband", "nummer", "datum", "art", "titel", "begriffe", "link", "auszug"])
        for e in alle:
            w.writerow([e["erstmals_gefunden"], e["system"], e["kreis"], e["verband"], e["id"], e.get("datum", ""),
                        e.get("art", ""), e["titel"], ", ".join(e["begriffe"]), e["url"], e.get("auszug", "")])

    if teil_lauf:
        return  # Testlauf für einzelne Systeme: Übersicht und Status nicht überschreiben

    with open(DATEN / "status.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["system", "status", "treffer", "info"])
        for s in status:
            w.writerow([s["name"], s["status"], s["treffer"], s["info"]])

    ok = sum(1 for s in status if s["status"] == "ok")
    md = [
        "# Ratsinfo-Radar: Treffer",
        "",
        f"Letzter Lauf: {jetzt} Uhr · {ok} von {len(status)} Systemen erfolgreich durchsucht · "
        f"{len(alle)} Vorlagen bekannt, davon {len(neu)} neu in diesem Lauf.",
        "",
        "Die Tabelle ist nach dem Tag sortiert, an dem das Radar die Vorlage zum ersten Mal gefunden hat. "
        "Alle Daten gibt es auch als Tabelle für Excel: [daten/treffer.csv](daten/treffer.csv).",
        "",
        "| Datum | Kommune | Vorlage | Art / Gremium | Suchbegriff |",
        "|---|---|---|---|---|",
    ]
    letzter_tag = None
    for e in alle:
        if e["erstmals_gefunden"] != letzter_tag:
            letzter_tag = e["erstmals_gefunden"]
            md.append(f"| **gefunden am {dt.date.fromisoformat(letzter_tag).strftime('%d.%m.%Y')}** | | | | |")
        md.append(_zeile(e))
    md += ["", "## Stand der Systeme", "", "| System | Status | Treffer | Hinweis |", "|---|---|---|---|"]
    for s in status:
        md.append(f"| {s['name']} | {SYMBOL.get(s['status'], '')} {s['status']} | {s['treffer']} | {_zelle(s['info'])} |")
    md += ["", "Legende: ✅ durchsucht · ⛔ System blockiert automatische Abrufe · ⚠️ Suchfunktion nicht erkannt · "
           "❌ technischer Fehler (z. B. Seite nicht erreichbar) · ➖ noch kein Adapter / Adresse unbekannt", ""]
    (WURZEL / "TREFFER.md").write_text("\n".join(md), encoding="utf-8")

    # Text für die Benachrichtigung
    repo = os.environ.get("GITHUB_REPOSITORY")
    uebersicht = f"https://github.com/{repo}/blob/main/TREFFER.md" if repo else "TREFFER.md"
    if erster_lauf:
        kopf = (f"Das Radar ist zum ersten Mal gelaufen und hat **{len(neu)} Vorlagen** gefunden, "
                "die zu den Suchbegriffen passen. Ab jetzt melde ich nur noch neue Treffer.")
    else:
        kopf = f"Das Radar hat **{len(neu)} neue Vorlage(n)** gefunden."
    text = [kopf, "", f"Übersicht mit allen Treffern und dem Stand der Systeme: {uebersicht}", "",
            "| Datum | Kommune | Vorlage | Art / Gremium | Suchbegriff |", "|---|---|---|---|---|"]
    laenge, weggelassen = 0, 0
    for e in sorted(neu, key=_sortkey, reverse=True):
        z = _zeile(e)
        laenge += len(z) + 1
        if laenge > 55000:  # GitHub erlaubt max. 65.536 Zeichen pro Eintrag
            weggelassen += 1
            continue
        text.append(z)
    if weggelassen:
        text.append(f"\n… und {weggelassen} weitere, siehe Übersicht.")
    text.append("")
    probleme = [s for s in status if s["status"] not in ("ok", "kein Adapter")]
    if probleme:
        text.append(f"<details><summary>{len(probleme)} Systeme konnten nicht durchsucht werden</summary>\n")
        text += [f"- {s['name']}: {s['status']} {('(' + s['info'] + ')') if s['info'] else ''}" for s in probleme]
        text.append("\n</details>")
    (DATEN / "neu.md").write_text("\n".join(text), encoding="utf-8")
