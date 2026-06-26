#!/usr/bin/env python3
"""
PoE Leveling Overlay (Linux/CachyOS-friendly)

A minimal, always-on-top, transparent overlay that:
  - loads an exile-leveling export JSON + areas.json
  - watches PoE's Client.txt and auto-advances to the zone you enter
  - shows the current step prominently, plus the next few steps and any
    vendor search-string / gem reward for the current step

Manual controls (when the window has focus, or via global-ish key bindings while
hovered): Right/Space = next, Left = prev, R = reload guide.

Usage:
  python3 overlay.py --guide my_export.json --areas data/areas.json [--client /path/Client.txt]

If --client is omitted, common Steam/Proton paths are auto-detected.
If --areas is omitted, it looks for ./data/areas.json then ./areas.json.
"""

import argparse
import json
import os
import sys

import tkinter as tk
from tkinter import font as tkfont

from export_parser import load_and_parse, AreaDB, parse_export
from guide_state import GuideState
from client_watcher import ClientTxtWatcher, autodetect_client_txt


# ---------------- palette ----------------
# Subject: a leveling overlay that sits on top of a dark, gritty ARPG.
# It must be legible over the game's busy art without stealing attention.
# Choice: near-black translucent slab, a single warm "active" amber for the
# current step (the one thing your eye should land on), muted slate for the
# upcoming steps so they recede, and a cold cyan for zone names so "where to go"
# is instantly scannable. Vendor strings get a faint green (they're a copyable
# aside, not a navigation cue).
BG          = "#0d0f12"
FG_DIM      = "#6b7280"   # upcoming steps
FG_SUB      = "#9aa0a8"   # sub-notes
ACTIVE      = "#f2b552"   # current step (amber)
ZONE        = "#7fd1e0"   # zone / "go here" cyan
VENDOR      = "#8fcf9a"   # vendor search string
GEM         = "#c9a6e0"   # gem reward
HEADER      = "#52596a"   # act / progress label
TRANSPARENT_KEY = "#010203"  # color used as transparent (X11 wm only)


class Overlay:
    def __init__(self, root, state: GuideState, opacity=0.9):
        self.root = root
        self.state = state

        root.title("PoE Leveling")
        root.configure(bg=BG)
        root.overrideredirect(True)              # no title bar
        root.attributes("-topmost", True)        # always on top
        try:
            root.attributes("-alpha", opacity)   # window translucency (X11)
        except tk.TclError:
            pass

        # position: top-left-ish by default; remembered in config later
        root.geometry("+40+40")

        # fonts
        self.f_active = tkfont.Font(family="DejaVu Sans", size=15, weight="bold")
        self.f_step   = tkfont.Font(family="DejaVu Sans", size=11)
        self.f_sub    = tkfont.Font(family="DejaVu Sans", size=9, slant="italic")
        self.f_head   = tkfont.Font(family="DejaVu Sans Mono", size=8)

        self.frame = tk.Frame(root, bg=BG, padx=14, pady=10)
        self.frame.pack(fill="both", expand=True)

        # header (act + progress)
        self.header = tk.Label(self.frame, text="", bg=BG, fg=HEADER,
                               font=self.f_head, anchor="w", justify="left")
        self.header.pack(fill="x", anchor="w")

        # body holds dynamically-rebuilt step labels
        self.body = tk.Frame(self.frame, bg=BG)
        self.body.pack(fill="both", expand=True, pady=(4, 2))

        # footer hint
        self.footer = tk.Label(self.frame,
                               text="→/Space next · ← prev · R reload · drag to move",
                               bg=BG, fg=HEADER, font=self.f_head, anchor="w")
        self.footer.pack(fill="x", anchor="w", pady=(4, 0))

        # dragging
        root.bind("<Button-1>", self._start_move)
        root.bind("<B1-Motion>", self._do_move)
        # navigation
        root.bind("<Right>", lambda e: self.state.next())
        root.bind("<space>", lambda e: self.state.next())
        root.bind("<Left>",  lambda e: self.state.prev())
        root.bind("<r>",     lambda e: self._reload())
        root.bind("<Escape>", lambda e: self._quit())

        self.state.subscribe(lambda s: self.root.after(0, self.render))
        self._reload_cb = None
        self.render()

    # ---- window move ----
    def _start_move(self, e):
        self._mx, self._my = e.x, e.y

    def _do_move(self, e):
        x = self.root.winfo_x() + (e.x - self._mx)
        y = self.root.winfo_y() + (e.y - self._my)
        self.root.geometry(f"+{x}+{y}")

    def _quit(self):
        self.root.destroy()

    def set_reload(self, cb):
        self._reload_cb = cb

    def _reload(self):
        if self._reload_cb:
            self._reload_cb()

    # ---- rendering ----
    def render(self):
        for w in self.body.winfo_children():
            w.destroy()

        cur = self.state.current()
        act = cur.act if cur else ""
        n, total = self.state.progress()
        self.header.config(text=f"{act}    {n}/{total}")

        for offset, step in self.state.window(before=0, after=5):
            is_current = offset == 0
            fg = ACTIVE if is_current else FG_DIM
            fnt = self.f_active if is_current else self.f_step

            # zone-enter steps get a leading marker + cyan zone tint when current
            text = step.text
            row = tk.Label(self.body, text=text, bg=BG,
                           fg=(ZONE if (is_current and step.enter_area) else fg),
                           font=fnt, anchor="w", justify="left", wraplength=360)
            row.pack(fill="x", anchor="w")

            if is_current:
                # vendor search string
                if step.copy_text:
                    v = tk.Label(self.body, text=f"⧉  {step.copy_text}", bg=BG,
                                 fg=VENDOR, font=self.f_sub, anchor="w",
                                 justify="left", wraplength=360)
                    v.pack(fill="x", anchor="w")
                # sub-notes
                for sub in step.subs:
                    s = tk.Label(self.body, text=f"·  {sub}", bg=BG, fg=FG_SUB,
                                 font=self.f_sub, anchor="w", justify="left",
                                 wraplength=360)
                    s.pack(fill="x", anchor="w")


def build_state(guide_path, areas_path, include_gems):
    steps, areas = load_and_parse(guide_path, areas_path, include_gems=include_gems)
    return GuideState(steps, areas), steps, areas


def find_areas(explicit):
    if explicit:
        return explicit
    for c in ("data/areas.json", "areas.json", "el_areas.json"):
        if os.path.exists(c):
            return c
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide", required=True, help="exile-leveling export JSON")
    ap.add_argument("--areas", help="areas.json (auto-found if omitted)")
    ap.add_argument("--client", help="path to Client.txt (auto-detected if omitted)")
    ap.add_argument("--no-gems", action="store_true", help="hide gem reward steps")
    ap.add_argument("--opacity", type=float, default=0.9)
    args = ap.parse_args()

    areas_path = find_areas(args.areas)
    if not areas_path:
        print("areas.json not found. Pass --areas path/to/areas.json")
        sys.exit(1)

    state, steps, areas = build_state(args.guide, areas_path, not args.no_gems)
    print(f"Loaded {len(steps)} steps from {args.guide}")

    client = args.client or autodetect_client_txt()
    if client:
        print(f"Watching Client.txt: {client}")
    else:
        print("Client.txt not found - running in manual mode "
              "(use arrow keys). Pass --client to enable auto-advance.")

    root = tk.Tk()
    overlay = Overlay(root, state, opacity=args.opacity)

    def do_reload():
        try:
            new_state, _, _ = build_state(args.guide, areas_path, not args.no_gems)
            # preserve position best-effort
            new_state.idx = min(state.idx, len(new_state.steps) - 1)
            overlay.state = new_state
            new_state.subscribe(lambda s: root.after(0, overlay.render))
            overlay.render()
            print("Guide reloaded.")
        except Exception as e:
            print(f"Reload failed: {e}")
    overlay.set_reload(do_reload)

    watcher = None
    if client:
        # area arrivals come from a background thread; marshal onto Tk loop
        watcher = ClientTxtWatcher(
            client,
            on_area=lambda a: root.after(0, lambda: state.on_area(a)),
        )
        watcher.start()

    try:
        root.mainloop()
    finally:
        if watcher:
            watcher.stop()


if __name__ == "__main__":
    main()
