# Exile Leveling — Act Tracker for Linux

Linux port of the **Act Tracker (Leveling Tracker)** from
[Lailloken/Exile-UI](https://github.com/Lailloken/Exile-UI) (MIT licensed).
The original is AutoHotkey and Windows-only — this project implements the exact
same logic in Python/Tkinter, without AutoHotkey, without OCR, and without
interfering with the game. It only reads PoE's `Client.txt` and draws an overlay.

Only PoE 1 is supported (Steam/Proton).

## Installation

Requirements: **Python 3**, **Tk**, and **Pillow**. No AutoHotkey, no OCR, no
other Python packages (standard library + Pillow only).

```bash
# Arch / CachyOS
sudo pacman -S tk python-pillow

# Debian / Ubuntu
sudo apt install python3-tk python3-pil

# Fedora
sudo dnf install python3-tkinter python3-pillow
```

Then clone and run:

```bash
git clone https://github.com/gamunex/exile-leveling-linux.git
cd exile-leveling-linux
./start.sh
```

Tested on X11/KWin (CachyOS). Always-on-top works reliably when PoE runs in
windowed/borderless mode (see Limitations below).

## Start

```bash
./start.sh                # finds Client.txt automatically (Steam default paths)
./start.sh --client /path/to/Client.txt
```

## What it does (ported 1:1 from Exile-UI)

- **Auto guide**: The bundled default leveling guide (Act 1–10) jumps to the
  next page automatically when you enter the target zone
  (`Generating level … area "…"` in Client.txt). 2-second grace period after
  paging manually, exactly like the original.
- **Controls**: `<` / `>` page back/forward. **Hold** `>` = fast-forward to the
  current zone. **Hold** `<` = reset guide. Right-click = menu. Drag the outer
  panels to move the overlay (position is saved).
- **PoB import**: Copy a PoB code or pobb.in link to the clipboard, then
  Menu → *import*. The guide then shows quest rewards (`take: gem`) and
  bought gems (`buy gem`) matching your class and build; the bandit choice is
  applied.
- **Gem sources**: Set per gem in which act it is bought (or skip) — like the
  gem-pickups menu in the original.
- **PoB skill-tree overlay**: shows the current tree step; green = newly
  allocated, white = already allocated (previous tree), masteries numbered.
- **Zone layout hints**: turquoise terms in the guide are clickable and show
  the layout image (e.g. "opposite corners" for The Dweller).
- **Act timer**: splits per act, pause (also automatic in the hideout), CSV
  export to `exports/campaign runs.csv`. Click the act name = pause, hold
  right-click = reset run (only in Twilight Strand/Town).
- **XP display**: exact penalty calculator (including safezone
  `min | area | max`).
- **Level/character tracking**: level-ups from Client.txt; optional
  auto-detection of new characters in Twilight Strand (autotrack).
- **Fade**: overlay fades out after x ms and fades back in on hover/in town.
- **Custom guides**: copy a guide JSON in Exile-UI format to the clipboard →
  import. The original's guide editor does not run in the browser — the format
  is identical, pages are simple JSON arrays
  (`ini/leveling guide.ini`, section `[Guide]`).
- **Skill-tree images**: place your own screenshots as
  `img/skill-tree/[01] name.png` (Menu → Skill-tree images), replacing the
  Windows Snipping Tool.

## Files

- `exile_leveling/` — the port (`guide.py` = guide engine, `logwatch.py` =
  Client.txt parser, `markup.py` = guide markup, `pob.py` = PoB import,
  `ui.py` = Tkinter overlay)
- `exile_leveling/data|img` — data and graphics from Exile-UI (MIT)
- `ini/` — settings and progress, same structure as the original
  (`leveling tracker.ini`, `leveling guide.ini`)

## Limitations vs. the original

- No sending keystrokes to the game: search strings (gem shopping, gear) are
  copied to the clipboard → in-game use `Ctrl+F`, `Ctrl+V`.
- No global hotkeys (F3/F4): controlled via mouse on the overlay.
- Always-on-top over the game works reliably when PoE runs in
  windowed/borderless mode (tested on X11/KWin).

## License

MIT (see `LICENSE`). This project is a port of the Act Tracker from
[Lailloken/Exile-UI](https://github.com/Lailloken/Exile-UI) (also MIT); bundled
data and graphics originate from there — original notice in
`LICENSE-Exile-UI.md`.
