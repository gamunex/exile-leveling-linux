# PoE Leveling Overlay — Projektkontext

## Was das ist
Ein leichtgewichtiges, immer-im-Vordergrund Leveling-Overlay für Path of Exile 1,
gebaut für Linux (CachyOS, Steam/Proton). Es liest PoEs `Client.txt` und springt
automatisch zum passenden Schritt, wenn der Spieler die Zone wechselt. Kein OCR,
kein Key-Sending ins Spiel, keine Wine-Injection — es liest nur ein Logfile und
zeichnet ein kleines Fenster. Ziel war: nur die "auto-updatende Leveling-Guide"-
Funktion aus Exile-UI (AHK, Windows-only) als eigenständiges Linux-Tool nachbauen.

Die Route-Daten kommen aus dem Export von https://heartofphos.github.io/exile-leveling/
(MIT-Lizenz). Der User exportiert dort seine angepasste Route als JSON.

## Architektur
- `overlay.py` — Einstiegspunkt + Tkinter-UI (transparentes, always-on-top Fenster).
  Argparse: `--guide` (Pflicht, das Export-JSON), `--areas`, `--client`, `--no-gems`, `--opacity`.
- `guide_state.py` — `GuideState`: hält die geparsten Steps + aktuellen Index.
  `on_area(name)` advanced zum passenden `enter`-Step. Löst mehrdeutige Zonennamen
  (z.B. "The Southern Forest" in Akt 2 UND 6) positionsabhängig auf.
- `export_parser.py` — parst das exile-leveling Export-JSON. `AreaDB` mappt
  areaId<->Name via `data/areas.json`, Quest-Namen via `data/quests.json`.
  `name_to_id` ist Name->[Liste von IDs] (Namen wiederholen sich über Akte).
- `client_watcher.py` — `ClientTxtWatcher` (Thread): POLLT Dateigröße (kein inotify,
  weil Wine/Proton inotify nicht zuverlässig triggert). Fängt Truncation bei
  Spielneustart ab (Datei schrumpft -> Position zurücksetzen). Regex für PoE1
  (`: You have entered X.`), PoE2 (`[SCENE] Set Source [X]`) und Level-up.
- `fetch_data.py` — lädt areas.json + quests.json neu (sind aber schon in `data/` gebündelt).

## Datenformat des Exports (wichtig)
Array von `{"name":"Act N","steps":[...]}`, am Ende evtl. ein `"pob-code:..."` String
(wird ignoriert, weil kein dict). Steps:
- `fragment_step`: `{"type","parts":[...],"subSteps":[...]}`. parts = Strings + getaggte
  Objekte: `enter`(areaId, DER Trigger), `kill`, `arena`, `quest`(questId), `quest_text`,
  `generic`, `trial`, `ascend`, `dir`(dirIndex 0-7 = N..NW, =Grad/45), `waypoint`,
  `waypoint_get`, `waypoint_use`, `portal_set`, `portal_use`, `logout`, `crafting`,
  `copy`(Vendor-Suchstring wie "Spectral Throw").
- `gem_step`: `{"requiredGem":{"id","note","count"},"rewardType"}`.

## Aktueller Stand / offene Punkte
- Logik ist end-to-end getestet (Parser, State-Engine, Watcher inkl. Truncation).
- Die Tkinter-Anzeige selbst wurde noch NICHT live auf echtem Display gerendert.
- Nächster Schritt des Users: eigenen Export als `my_route.json` speichern und starten:
  `python3 overlay.py --guide my_route.json`
- Bekannte Designentscheidung: Auto-Advance triggert nur auf ZONENWECHSEL. Schritte
  innerhalb einer Zone (Hand-ins, Kills) springen nicht automatisch -> Leertaste.
- Mögliche Verbesserungen falls gewünscht: Fensterposition persistieren (Config-Datei),
  Level-Anzeige im Header nutzen (on_level callback existiert schon), Wayland always-on-top
  Window-Rule, Schriftgrößen/Farben konfigurierbar machen.

## Umgebung
- CachyOS (Arch-basiert), PoE1 über Steam/Proton. User: gamunex.
- Tkinter ist einzige Dependency (Arch-Paket `tk`). Kommunikation auf Deutsch, knapp.
