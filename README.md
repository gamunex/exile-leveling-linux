# Exile Leveling — Act-Tracker für Linux

Linux-Port des **Act-Trackers (Leveling-Tracker)** aus
[Lailloken/Exile-UI](https://github.com/Lailloken/Exile-UI) (MIT-Lizenz).
Das Original ist AutoHotkey und Windows-only — dieses Projekt implementiert
exakt dieselben Logiken in Python/Tkinter, ohne AutoHotkey, ohne OCR, ohne
Eingriff ins Spiel. Es liest nur PoEs `Client.txt` und zeichnet ein Overlay.

Nur PoE 1 wird unterstützt (Steam/Proton).

## Installation

Voraussetzungen: **Python 3**, **Tk** und **Pillow**. Kein AutoHotkey, kein
OCR, keine weiteren Python-Pakete (nur Standardbibliothek + Pillow).

```bash
# Arch / CachyOS
sudo pacman -S tk python-pillow

# Debian / Ubuntu
sudo apt install python3-tk python3-pil

# Fedora
sudo dnf install python3-tkinter python3-pillow
```

Danach klonen und starten:

```bash
git clone https://github.com/gamunex/exile-leveling-linux.git
cd exile-leveling-linux
./start.sh
```

Getestet unter X11/KWin (CachyOS). Always-on-top funktioniert zuverlässig,
wenn PoE im Fenster-/Borderless-Modus läuft (siehe Grenzen unten).

## Start

```bash
./start.sh                # findet Client.txt automatisch (Steam-Standardpfade)
./start.sh --client /pfad/zu/Client.txt
```

## Was es kann (1:1 aus Exile-UI portiert)

- **Auto-Guide**: Der gebündelte Default-Leveling-Guide (Akt 1–10) springt
  automatisch zur nächsten Seite, wenn du die Zielzone betrittst
  (`Generating level … area "…"` in der Client.txt). 2 Sekunden Schonfrist
  nach manuellem Blättern, exakt wie im Original.
- **Bedienung**: `<` / `>` blättern. `>` **halten** = Schnellvorlauf bis zur
  aktuellen Zone. `<` **halten** = Guide-Reset. Rechtsklick = Menü.
  Overlay per Drag auf den äußeren Panels verschieben (Position wird gespeichert).
- **PoB-Import**: PoB-Code oder pobb.in-Link in die Zwischenablage, dann
  Menü → *importieren*. Der Guide zeigt danach Quest-Belohnungen
  (`take: gem`) und Kauf-Gems (`buy gem`) passend zu Klasse und Build,
  Bandit-Wahl wird übernommen.
- **Gem-Bezugsquellen**: Pro Gem festlegen, in welchem Akt er gekauft wird
  (oder skip) — wie das Gem-Pickups-Menü im Original.
- **PoB-Skilltree-Overlay**: zeigt den aktuellen Tree-Schritt; grün = neu
  zu skillen, weiß = bereits geskillt (voriger Tree), Masteries nummeriert.
- **Zonen-Layout-Hints**: türkise Begriffe im Guide sind klickbar und zeigen
  das Layout-Bild (z. B. "opposite corners" bei The Dweller).
- **Act-Timer**: Splits pro Akt, Pause (auch automatisch im Hideout),
  CSV-Export nach `exports/campaign runs.csv`. Klick auf den Aktnamen =
  Pause, Rechtsklick halten = Run-Reset (nur in Twilight Strand/Town).
- **XP-Anzeige**: Exakter Penalty-Rechner (inkl. Safezone `min | area | max`).
- **Level-/Charakter-Tracking**: Level-Ups aus der Client.txt; optional
  Auto-Erkennung neuer Charaktere in Twilight Strand (autotrack).
- **Fade**: Overlay blendet nach x ms aus und bei Hover/Town wieder ein.
- **Custom Guides**: Guide-JSON im Exile-UI-Format in die Zwischenablage →
  importieren. Der Guide-Editor des Originals läuft im Browser nicht mit —
  Format ist identisch, Seiten sind einfache JSON-Arrays
  (`ini/leveling guide.ini`, Sektion `[Guide]`).
- **Skilltree-Bilder**: eigene Screenshots als `img/skill-tree/[01] name.png`
  ablegen (Menü → Skilltree-Bilder), ersetzt das Windows-Snipping-Tool.

## Dateien

- `exile_leveling/` — der Port (`guide.py` = Guide-Engine, `logwatch.py` =
  Client.txt-Parser, `markup.py` = Guide-Markup, `pob.py` = PoB-Import,
  `ui.py` = Tkinter-Overlay)
- `exile_leveling/data|img` — Daten und Grafiken aus Exile-UI (MIT)
- `ini/` — Einstellungen und Fortschritt, gleiche Struktur wie das Original
  (`leveling tracker.ini`, `leveling guide.ini`)

## Grenzen gegenüber dem Original

- Kein Senden von Tasten ins Spiel: Suchstrings (Gem-Einkauf, Gear) werden
  in die Zwischenablage kopiert → im Spiel `Strg+F`, `Strg+V`.
- Keine globalen Hotkeys (F3/F4): Bedienung per Maus am Overlay.
- Always-on-top über dem Spiel funktioniert zuverlässig, wenn PoE im
  Fenster-/Borderless-Modus läuft (unter X11/KWin getestet).

## Lizenz

MIT (siehe `LICENSE`). Dieses Projekt ist ein Port des Act-Trackers aus
[Lailloken/Exile-UI](https://github.com/Lailloken/Exile-UI) (ebenfalls MIT);
gebündelte Daten und Grafiken stammen von dort — Originalhinweis in
`LICENSE-Exile-UI.md`.
