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

if "DISPLAY" not in os.environ:
    os.environ["DISPLAY"] = ":0"

import tkinter as tk
from tkinter import font as tkfont

from export_parser import load_and_parse, AreaDB, parse_export
from guide_state import GuideState
from client_watcher import ClientTxtWatcher, autodetect_client_txt


# ---------------- palette (heartofphos.github.io/exile-leveling) ----------------
BG          = "#161616"   # primary background
BG2         = "#222222"   # secondary / button background
FG_DIM      = "#606060"   # upcoming steps
FG_SUB      = "#808080"   # sub-notes / area level
ACTIVE      = "#f5f5f5"   # current step base text
ZONE        = "#ffcf91"   # area / zone names
VENDOR      = "#8fcf9a"   # vendor search string (kept for copy_text)
GEM_PINK    = "#e879a0"   # skill gem names (not in original, our addition)
KILL_OG     = "#ff8c00"   # darkorange — enemy / boss names
QUEST_GD    = "#ffd700"   # gold — quest names
QTEXT_LI    = "#00ff00"   # lime — quest item text / trial
WP_BLUE     = "#8ab3ff"   # waypoint / portal
HEADER      = "#505050"   # act / progress label
TRANSPARENT_KEY = "#010203"


class Overlay:
    def __init__(self, root, state: GuideState, opacity=0.9, scale=1.0):
        self.root = root
        self.state = state
        s = scale

        root.title("PoE Leveling")
        root.configure(bg=BG)
        root.overrideredirect(True)              # no title bar
        root.attributes("-topmost", True)        # always on top
        try:
            root.attributes("-alpha", opacity)   # window translucency (X11)
        except tk.TclError:
            pass

        root.geometry("+40+40")

        # fonts — all scaled
        self.f_active = tkfont.Font(family="DejaVu Sans", size=int(15*s), weight="bold")
        self.f_step   = tkfont.Font(family="DejaVu Sans", size=int(11*s))
        self.f_sub    = tkfont.Font(family="DejaVu Sans", size=int(9*s), slant="italic")
        self.f_head   = tkfont.Font(family="DejaVu Sans Mono", size=int(8*s))
        self._wrap    = int(360 * s)

        self.frame = tk.Frame(root, bg=BG, padx=int(14*s), pady=int(10*s))
        self.frame.pack(fill="both", expand=True)

        # header (act + progress)
        self.header = tk.Label(self.frame, text="", bg=BG, fg=HEADER,
                               font=self.f_head, anchor="w", justify="left")
        self.header.pack(fill="x", anchor="w")

        # body holds dynamically-rebuilt step labels
        self.body = tk.Frame(self.frame, bg=BG)
        self.body.pack(fill="both", expand=True, pady=(int(4*s), int(2*s)))

        # footer: skip + reset buttons
        self.footer_frame = tk.Frame(self.frame, bg=BG)
        self.footer_frame.pack(fill="x", anchor="w", pady=(int(4*s), 0))

        btn_cfg = dict(bg=BG2, activebackground="#2e2e2e",
                       relief="flat", bd=0, font=self.f_step,
                       padx=int(8*s), pady=int(2*s), cursor="hand2")
        self.btn_prev = tk.Button(self.footer_frame, text="◀", fg=FG_DIM,
                                  activeforeground=ACTIVE,
                                  command=lambda: self.state.prev(), **btn_cfg)
        self.btn_prev.pack(side="left")
        self.btn_next = tk.Button(self.footer_frame, text="▶", fg=FG_DIM,
                                  activeforeground=ACTIVE,
                                  command=lambda: self.state.next(), **btn_cfg)
        self.btn_next.pack(side="left", padx=(int(2*s), 0))
        self.btn_sync = tk.Button(self.footer_frame, text="⟳", fg=FG_DIM,
                                  activeforeground=ACTIVE,
                                  command=lambda: self._sync(), **btn_cfg)
        self.btn_sync.pack(side="left", padx=(int(2*s), 0))
        tk.Label(self.footer_frame, text="  R reload · drag",
                 bg=BG, fg=HEADER, font=self.f_head, anchor="w").pack(side="left")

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
        self._sync_cb   = None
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

    def set_sync_cb(self, cb):
        self._sync_cb = cb

    def _sync(self):
        if self._sync_cb:
            self._sync_cb()

    # ---- rendering ----
    def _render_rich_step(self, step, base_fg, fnt):
        """Render current step with per-part coloring via tk.Text."""
        char_width = max(20, int(36 * (self._wrap / 360)))
        rough_h = max(1, -(-len(step.text) // char_width))
        w = tk.Text(self.body, bg=BG, fg=base_fg, font=fnt,
                    relief="flat", bd=0, highlightthickness=0,
                    wrap="word", width=char_width, height=rough_h,
                    cursor="arrow", exportselection=False,
                    selectbackground=BG, inactiveselectbackground=BG)
        w.tag_config("zone",  foreground=ZONE)
        w.tag_config("kill",  foreground=KILL_OG)
        w.tag_config("quest", foreground=QUEST_GD)
        w.tag_config("qtext", foreground=QTEXT_LI)
        w.tag_config("wp",    foreground=WP_BLUE)
        w.tag_config("gem",   foreground=GEM_PINK)
        for text, tag in step.rich_parts:
            w.insert("end", text, (tag,) if tag else ())
        w.config(state="disabled")
        w.pack(fill="x", anchor="w")

    def render(self):
        for w in self.body.winfo_children():
            w.destroy()

        cur = self.state.current()
        act = cur.act if cur else ""
        n, total = self.state.progress()
        self.header.config(text=f"{act}    {n}/{total}")

        for offset, step in self.state.window(before=0, after=1):
            is_current = offset == 0
            fg = ACTIVE if is_current else FG_DIM
            fnt = self.f_active if is_current else self.f_step

            if is_current:
                self._render_rich_step(step, fg, fnt)
            else:
                tk.Label(self.body, text=step.text, bg=BG, fg=fg,
                         font=fnt, anchor="w", justify="left",
                         wraplength=self._wrap).pack(fill="x", anchor="w")

            if is_current:
                if step.copy_text:
                    tk.Label(self.body, text=f"⧉  {step.copy_text}", bg=BG,
                             fg=VENDOR, font=self.f_sub, anchor="w",
                             justify="left", wraplength=self._wrap).pack(fill="x", anchor="w")
                for sub in step.subs:
                    tk.Label(self.body, text=f"·  {sub}", bg=BG, fg=FG_SUB,
                             font=self.f_sub, anchor="w", justify="left",
                             wraplength=self._wrap).pack(fill="x", anchor="w")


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
    ap.add_argument("--scale", type=float, default=0.75,
                    help="UI scale factor, e.g. 0.5 for half-size (default 0.75)")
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
    overlay = Overlay(root, state, opacity=args.opacity, scale=args.scale)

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
            on_area=lambda a, aid: root.after(0, lambda a=a, aid=aid: state.on_area(a, aid)),
        )
        watcher.start()

    def do_sync():
        """Re-scan Client.txt and jump to current position from scratch."""
        if not watcher:
            return
        name, aid = watcher._scan_last_area()
        if name:
            state.idx = 0          # reset so forward-only search covers whole guide
            state.on_area(name, aid)

    overlay.set_sync_cb(do_sync)

    try:
        root.mainloop()
    finally:
        if watcher:
            watcher.stop()


if __name__ == "__main__":
    main()
