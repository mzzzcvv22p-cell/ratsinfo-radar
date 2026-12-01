"""Verschickt den Report (daten/neu.html) per E-Mail an alle Adressen aus
empfaenger.txt. Zugangsdaten kommen aus GitHub-Secrets (Umgebungsvariablen):

  SMTP_BENUTZER   Absender-Postfach, z. B. name@gmail.com
  SMTP_PASSWORT   bei Gmail: ein App-Passwort (nicht das normale Passwort)
  SMTP_SERVER     optional, Standard smtp.gmail.com; sonst z. B. mail.gmx.net, smtp.strato.de
  SMTP_PORT       optional, Standard 465 (SSL)

Aufruf: python -m radar.mail "Betreff"
"""

from __future__ import annotations

import os
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent


def empfaenger() -> list[str]:
    datei = WURZEL / "empfaenger.txt"
    if not datei.exists():
        return []
    zeilen = datei.read_text(encoding="utf-8").splitlines()
    return [z.strip() for z in zeilen if "@" in z and not z.strip().startswith("#")]


def sende(betreff: str) -> None:
    benutzer = os.environ.get("SMTP_BENUTZER", "").strip()
    passwort = os.environ.get("SMTP_PASSWORT", "")
    an = empfaenger()
    if not benutzer or not passwort:
        print("Kein E-Mail-Versand: SMTP_BENUTZER / SMTP_PASSWORT sind nicht als Secret hinterlegt.")
        return
    if not an:
        print("Kein E-Mail-Versand: empfaenger.txt enthält keine Adressen.")
        return

    msg = EmailMessage()
    msg["Subject"] = betreff
    msg["From"] = f"Ratsinfo-Radar <{benutzer}>"
    msg["To"] = benutzer            # Empfänger stehen im BCC und sehen sich nicht gegenseitig
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=benutzer.split("@")[-1])
    msg.set_content("Ihr Mailprogramm zeigt nur Text an. Den Report finden Sie in der HTML-Fassung "
                    "dieser Mail oder auf GitHub in TREFFER.md.")
    msg.add_alternative((WURZEL / "daten" / "neu.html").read_text(encoding="utf-8"), subtype="html")

    server = os.environ.get("SMTP_SERVER") or "smtp.gmail.com"
    port = int(os.environ.get("SMTP_PORT") or 465)
    kontext = ssl.create_default_context()
    if port == 465:
        verbindung = smtplib.SMTP_SSL(server, port, context=kontext, timeout=60)
    else:  # z. B. Port 587 mit STARTTLS (Outlook/Office 365)
        verbindung = smtplib.SMTP(server, port, timeout=60)
    with verbindung as smtp:
        if port != 465:
            smtp.starttls(context=kontext)
        smtp.login(benutzer, passwort)
        smtp.send_message(msg, to_addrs=[benutzer] + an)
    print(f"E-Mail an {len(an)} Empfänger verschickt.")


if __name__ == "__main__":
    sende(sys.argv[1] if len(sys.argv) > 1 else "Ratsinfo-Radar")
