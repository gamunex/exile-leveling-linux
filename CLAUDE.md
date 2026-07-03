# Exile Leveling (Linux-Port des Exile-UI Act-Trackers) — Projektkontext

## Was das ist
1:1-Port des **Act-Trackers** (Leveling-Tracker) aus
https://github.com/Lailloken/Exile-UI (AutoHotkey, Windows-only, MIT) nach
Python/Tkinter für Linux (CachyOS, PoE1 via Steam/Proton). Vorgabe des Users:
exakt dieselben Logiken wie im Original, nur die Leveling-Teile, kein AHK.
Das frühere Projekt auf Basis des exile-leveling-Exports wurde komplett ersetzt.

Referenz-Quellcode liegt NICHT im Repo; bei Logikfragen das Original klonen:
`modules/leveling tracker.ahk` (3618 Z.), `modules/client log.ahk`,
`DB_Load("leveltracker")` in `modules/_functions.ahk`.

## Architektur (Python-Modul = AHK-Gegenstück)
- `exile_leveling/guide.py` — `GuideEngine`: Leveltracker_Load (inkl. Gem-
  Reward/Vendor-Injektion "take:"/"buy gem:"), condition1() (league-start/
  bandit, 1-BASIERT wie AHK!), refresh()=Leveltracker_Progress (group1,
  target_area), advance/back/fast_forward (Halten=1s), Experience-Formel,
  Timer (Act-Splits, CSV). AHK-Objekte iterieren alphabetisch → im Port
  `sorted()` an denselben Stellen.
- `exile_leveling/logwatch.py` — Client.txt-Polling (kein inotify wegen
  Proton), Truncation-Reset. Events: `Generating level L area "ID" seed`,
  Login (`connected to`+`.login.`), Level-Up (`is now level`), autotrack.
- `exile_leveling/markup.py` — Leveltracker_PageDraw-Parsing: Tokens,
  Farbregeln (FEC076 Area, FF8111 kill, FFDB1F <quest>, Lime (quest:),
  569777 lab/trial, CC99FF nach arena/in-out2, Aqua Layout-Hints),
  optional:/leaguestart:/twinkrun:-Filter mit Hint-Vererbung.
- `exile_leveling/pob.py` — PoB-Import (Base64+zlib, ElementTree), Trees/
  Masteries/Skillsets, pobb.in.
- `exile_leveling/ui.py` — Tkinter-Overlay + Dialoge + PoB-Tree-Canvas.
  WICHTIG (KWin-Bug): mehrfaches Destroy/Rebuild eines override-redirect-
  Fensters macht es schwarz → Redraws via `request_redraw()` (after_idle-
  Debounce) + withdraw/deiconify-Remap nach jedem Rebuild. Nicht entfernen!
- `exile_leveling/db.py` — areas/gems/Tree-JSONs (aus Exile-UI gebündelt,
  Keys bereits lowercase; `groups` ist Liste, Index = group-1).
- `exile_leveling/config.py` — INI-Format kompatibel zum Original
  (`ini/leveling tracker.ini`, `ini/leveling guide<slot>.ini`).
- Default-Guide + Assets: `exile_leveling/data|img` (MIT aus Exile-UI).

## Getestet (Stand Juli 2026)
- Headless-Engine-Test: Auto-Advance, Fast-Forward, Conditions, XP-Formel,
  PoB-Import mit take:/buy-gem-Injektion (Testskript im Session-Scratchpad,
  nicht im Repo).
- UI live auf X11/KWin verifiziert (Screenshots): Guide-Panel, Controls,
  Auto-Advance über simulierte Client.txt, PoB-Tree-Canvas.

## Bewusste Abweichungen vom Original (Linux)
- Kein SendInput ins Spiel → Suchstrings nur in Zwischenablage.
- Keine globalen Hotkeys (F3/F4) → Maus am Overlay; Menü per Rechtsklick.
- Snipping-Tool für Tree-Bilder → Dateiauswahl (`img/skill-tree/[NN] name.png`).
- Multi-Monitor: Platzierung über xrandr-Primärmonitor (`_primary_monitor`).

## Offene Punkte / mögliche nächste Schritte
- Guide-Editor-GUI (Original hat In-App-Editor; aktuell: JSON-Import).
- Wayland: getestet ist X11; unter Wayland ggf. Fenster-Regel für topmost.
- PoE2-Pfade des Originals wurden bewusst NICHT portiert.

## Umgebung
- CachyOS, Multi-Monitor (primär 2560x1440+1440+537 + Portrait links).
- Dependencies: tk, python-pillow. Start: `./start.sh`.
- Kommunikation auf Deutsch, knapp.
