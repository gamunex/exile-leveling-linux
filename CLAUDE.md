# Exile Leveling (Linux port of the Exile-UI Act Tracker) — project context

## What this is
1:1 port of the **Act Tracker** (Leveling Tracker) from
https://github.com/Lailloken/Exile-UI (AutoHotkey, Windows-only, MIT) to
Python/Tkinter for Linux (CachyOS, PoE1 via Steam/Proton). User's requirement:
exactly the same logic as the original, only the leveling parts, no AHK.
The earlier project based on the exile-leveling export was replaced entirely.

Reference source code is NOT in the repo; for logic questions clone the
original: `modules/leveling tracker.ahk` (3618 lines), `modules/client log.ahk`,
`DB_Load("leveltracker")` in `modules/_functions.ahk`.

## Architecture (Python module = AHK counterpart)
- `exile_leveling/guide.py` — `GuideEngine`: Leveltracker_Load (incl. gem
  reward/vendor injection "take:"/"buy gem:"), condition1() (league-start/
  bandit, 1-BASED like AHK!), refresh()=Leveltracker_Progress (group1,
  target_area), advance/back/fast_forward (hold=1s), experience formula,
  timer (act splits, CSV). AHK objects iterate alphabetically → in the port
  `sorted()` at the same places.
- `exile_leveling/logwatch.py` — Client.txt polling (no inotify because of
  Proton), truncation reset. Events: `Generating level L area "ID" seed`,
  login (`connected to`+`.login.`), level-up (`is now level`), autotrack.
- `exile_leveling/markup.py` — Leveltracker_PageDraw parsing: tokens,
  color rules (FEC076 area, FF8111 kill, FFDB1F <quest>, Lime (quest:),
  569777 lab/trial, CC99FF after arena/in-out2, Aqua layout hints),
  optional:/leaguestart:/twinkrun: filters with hint inheritance.
- `exile_leveling/pob.py` — PoB import (Base64+zlib, ElementTree), trees/
  masteries/skillsets, pobb.in.
- `exile_leveling/ui.py` — Tkinter overlay + dialogs + PoB tree canvas.
  IMPORTANT (KWin bug): repeatedly destroying/rebuilding an override-redirect
  window turns it black → redraws via `request_redraw()` (after_idle
  debounce) + withdraw/deiconify remap after every rebuild. Do not remove!
- `exile_leveling/db.py` — areas/gems/tree JSONs (bundled from Exile-UI,
  keys already lowercase; `groups` is a list, index = group-1).
- `exile_leveling/config.py` — INI format compatible with the original
  (`ini/leveling tracker.ini`, `ini/leveling guide<slot>.ini`).
- Default guide + assets: `exile_leveling/data|img` (MIT from Exile-UI).

## Tested (as of July 2026)
- Headless engine test: auto-advance, fast-forward, conditions, XP formula,
  PoB import with take:/buy-gem injection (test script in the session
  scratchpad, not in the repo).
- UI verified live on X11/KWin (screenshots): guide panel, controls,
  auto-advance via simulated Client.txt, PoB tree canvas.

## Intentional deviations from the original (Linux)
- No SendInput to the game → search strings go to the clipboard only.
- No global hotkeys (F3/F4) → mouse on the overlay; menu via right-click.
- Snipping tool for tree images → file picker (`img/skill-tree/[NN] name.png`).
- Multi-monitor: placement via xrandr primary monitor (`_primary_monitor`).

## Open items / possible next steps
- Guide editor GUI (the original has an in-app editor; currently: JSON import).
- Wayland: X11 is tested; on Wayland a window rule for topmost may be needed.
- The original's PoE2 paths were deliberately NOT ported.

## Environment
- CachyOS, multi-monitor (primary 2560x1440+1440+537 + portrait on the left).
- Dependencies: tk, python-pillow. Start: `./start.sh`.
- Communication with the user: German, concise.
