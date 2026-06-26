# PoE Leveling Overlay (Linux)

A tiny, always-on-top leveling guide overlay for Path of Exile that auto-advances
as you change zones. It reads PoE's `Client.txt`, so it works fine with the game
running through **Steam/Proton on CachyOS** — no Wine-side injection, no OCR, no
key-sending into the game. It only *reads* a log file and draws a small window.

It uses the route you build/export at
<https://heartofphos.github.io/exile-leveling/> — so your custom route, gem
choices, and notes all come along.

## What it shows

- The **current step** (highlighted), zone names tinted so "where to go" is scannable
- The **next ~5 steps** dimmed below
- For the current step: the **vendor search string** (the `"Spectral Throw"` bits)
  and any **gem reward**, plus sub-notes

## One-time setup

```bash
# 1. get the area/quest data (areas.json maps zone -> id, names repeat across acts)
python3 fetch_data.py        # creates ./data/areas.json and ./data/quests.json

# 2. export your route
#    go to https://heartofphos.github.io/exile-leveling/  -> tweak route ->
#    use the export option, save the JSON as e.g. my_route.json next to these files
```

Tkinter is the only dependency and ships with CachyOS's `python` package. If for
some reason it's missing:

```bash
sudo pacman -S tk
```

## Run

```bash
python3 overlay.py --guide my_route.json
```

That's it. `areas.json` is auto-found in `./data/`, and `Client.txt` is
auto-detected from common Steam/Proton locations:

- `~/.steam/steam/steamapps/common/Path of Exile/logs/Client.txt`
- `~/.local/share/Steam/steamapps/common/Path of Exile/logs/Client.txt`

If yours is elsewhere (different library drive, flatpak Steam, etc.), pass it:

```bash
python3 overlay.py --guide my_route.json --client "/path/to/Path of Exile/logs/Client.txt"
```

Find it quickly:

```bash
find ~ -name Client.txt -path '*Path of Exile*' 2>/dev/null
```

### Options

| flag | meaning |
|------|---------|
| `--guide PATH` | your exile-leveling export JSON (required) |
| `--areas PATH` | override areas.json location |
| `--client PATH` | override Client.txt location |
| `--no-gems` | hide gem-reward steps, show only the route |
| `--opacity 0.0–1.0` | window translucency (default 0.9) |

### Controls

- **drag** the window to reposition
- **→ / Space** next step, **←** previous step (if a zone-change was missed)
- **R** reload the guide file (after re-exporting a tweaked route)
- **Esc** quit

## X11 vs Wayland (important on CachyOS)

The overlay relies on two window-manager features: *always-on-top* and *window
translucency*. Behavior depends on your session:

- **X11 session:** everything works as described, including drawing over the game
  when PoE runs in **Windowed** or **Windowed Fullscreen (borderless)** mode.
  True exclusive Fullscreen will hide any overlay — use borderless.
- **Wayland session:** `-topmost` and per-window alpha are honored by most
  compositors (KDE/Hyprland), but an undecorated always-on-top window may not
  stay above a fullscreen game depending on compositor rules. If it won't stay
  on top, run PoE in **Windowed** mode, or start the overlay under XWayland:
  `GDK_BACKEND=x11 python3 overlay.py ...` won't help (this is tkinter/X11
  already) — instead check your compositor's window rules and add a
  "keep above" rule for the window titled `PoE Leveling`.

Quick check which session you're on:

```bash
echo $XDG_SESSION_TYPE   # x11 or wayland
```

## Notes / limitations

- Auto-advance triggers on the **zone-enter** lines in Client.txt. Steps between
  two zone changes (hand-ins, kills, waypoints in the same zone) don't advance
  automatically — that's by design; tap **Space** to step through them, or just
  read the next-steps list. The current step always reflects the zone you're in.
- Zone names repeat across acts (e.g. *The Southern Forest* exists in Act 2 and
  Act 6). The overlay disambiguates by picking the matching step at or after your
  current position, so normal forward progress resolves correctly.
- This reads a log file and shows a window. It does not interact with the game
  client, so it doesn't fall under the kind of automation GGG's policy targets —
  but as with any third-party tool, use at your own discretion.

## Files

```
overlay.py         entry point + Tkinter UI
guide_state.py     step engine (current index, area->step matching)
export_parser.py   parses the exile-leveling export JSON + areas/quests
client_watcher.py  polls Client.txt (Proton/Wine-safe), emits area/level events
fetch_data.py      downloads areas.json + quests.json
```

Data files (`areas.json`, `quests.json`) and route content are from
[exile-leveling](https://github.com/HeartofPhos/exile-leveling) (MIT).
