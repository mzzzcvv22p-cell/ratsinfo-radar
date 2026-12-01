# Ratsinfo-Radar

Das Radar durchsucht jeden Morgen automatisch die Ratsinformationssysteme der
Kommunen und Kreise im Verbandsgebiet von Emschergenossenschaft und Lippeverband
(61 Systeme) nach Vorlagen zu bestimmten Themen, zum Beispiel Abwasserwärme,
Aquathermie und Schwammstadt.

## Wo sehe ich die Ergebnisse?

- **[TREFFER.md](TREFFER.md)**: alle gefundenen Vorlagen mit Link, neueste oben,
  und darunter der Stand jedes Systems (durchsucht, gesperrt, Fehler).
- **[daten/treffer.csv](daten/treffer.csv)**: dieselbe Liste als Tabelle für Excel.
- **Benachrichtigung:** Findet das Radar etwas Neues, legt es unter „Issues“ einen
  Eintrag an und weist ihn Ihnen zu. GitHub schickt Ihnen dazu automatisch eine E-Mail.

## Wie ändere ich die Suchbegriffe?

Datei [suchbegriffe.txt](suchbegriffe.txt) öffnen, auf den Stift (✏️ „Edit“) klicken,
eine Zeile pro Begriff eintragen und unten „Commit changes“ drücken. Beim nächsten
Lauf wird mit den neuen Begriffen gesucht.

## Wie starte ich einen Lauf sofort?

Oben auf „Actions“ klicken, links „Ratsinfo-Radar“ wählen, rechts auf
„Run workflow“ und dann auf den grünen Knopf „Run workflow“.

## Wie kommt eine Kommune dazu oder wird korrigiert?

In [systeme.csv](systeme.csv) steht pro Zeile ein System mit Adresse und dem
passenden „Adapter“ (also der Art des Systems):

| Adapter | System | Wie gesucht wird |
|---|---|---|
| `sessionnet` | SessionNet (Somacos) | Suche in den Vorlagen-Titeln |
| `sdnet` | SD.NET RIM (Sternberg) | Suche in Vorlagen inkl. Volltext |
| `gremieninfo` | Plattform *.gremien.info | Volltextsuche inkl. Textauszug |
| `allris` | ALLRIS 4 (CC e-gov) | Volltextsuche |
| `offen` | noch unbekannt | wird übersprungen |

## Technik in Kürze

- Läuft kostenlos über GitHub Actions (`.github/workflows/radar.yml`), täglich um 5:30 Uhr.
- `radar/adapters.py`: ein Adapter je System-Art, nutzt die normale Suchfunktion der Seite.
- `radar/scan.py`: geht alle Systeme und Begriffe durch und merkt sich in
  `daten/bekannt.json`, was schon gemeldet wurde.
- Systeme mit Bot-Schutz werden nicht umgangen, sondern als „gesperrt“ gemeldet.
- Lokal testen: `pip install -r requirements.txt` und `python -m radar.scan Unna Essen`.
