#!/usr/bin/env python3
"""
PoE Leveling Overlay — Linux/CachyOS

Always-on-top overlay that watches Client.txt and auto-advances
to the matching guide step when the player enters a new zone.

Usage:  ./start.sh            (recommended)
        python3 overlay.py --guide my_route.json --areas data/areas.json
"""

import argparse
import json
import os
import sys

if "DISPLAY" not in os.environ:
    os.environ["DISPLAY"] = ":0"

import tkinter as tk
from tkinter import font as tkfont, filedialog

from export_parser import load_and_parse
from guide_state import GuideState
from client_watcher import ClientTxtWatcher, autodetect_client_txt


# ── Config persistence ────────────────────────────────────────────────────────

CONFIG_PATH = os.path.expanduser("~/.config/poe-leveling/config.json")


def load_config():
    try:
        with open(CONFIG_PATH) as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg):
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)


# ── Palette — worn gold on near-black, warm parchment text ───────────────────
# Design intent: PoE's own UI language. Absolute dark ground, a single gold
# accent used structurally (not decoratively), warm off-white text so it reads
# as lamp-lit parchment rather than cold monitor glow.

BG       = "#0e0e0e"   # ground
SURFACE  = "#181614"   # panel / header / footer
BORDER   = "#2a2625"   # separators
ACTIVE   = "#e8dcc8"   # current-step text (warm parchment)
DIM      = "#3a3530"   # next-step text (very muted)
DIM2     = "#6a6058"   # secondary labels, button icons
ACCENT   = "#c8912a"   # worn gold — structural only
ZONE     = "#ffcf91"   # area / zone names
KILL     = "#e06030"   # enemy / boss names
QUEST    = "#d4a820"   # quest names
QTEXT    = "#7ab87a"   # quest item text / trial
WP       = "#7090c8"   # waypoint / portal
GEM_PINK = "#e879a0"   # skill gem names
VENDOR   = "#8fcf9a"   # vendor search strings


# ── Overlay ───────────────────────────────────────────────────────────────────

class Overlay:
    def __init__(self, root: tk.Tk, state: GuideState, cfg: dict):
        self.root   = root
        self.state  = state
        self.cfg    = cfg

        self._settings_win = None
        self._reload_cb    = None
        self._sync_cb      = None
        self._guide_cb     = None

        root.title("PoE Leveling")
        root.configure(bg=BG)
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.geometry(f"+{cfg.get('x', 40)}+{cfg.get('y', 40)}")

        self._build()
        state.subscribe(lambda s: root.after(0, self.render))
        self.render()

    # ── widget construction ──────────────────────────────────────────────────

    def _build(self):
        s   = self.cfg.get("scale", 0.75)
        self._s    = s
        self._wrap = int(280 * s)

        try:
            self.root.attributes("-alpha", self.cfg.get("opacity", 0.9))
        except tk.TclError:
            pass

        # fonts
        self.f_head   = tkfont.Font(family="DejaVu Sans Mono", size=max(6, int(7 * s)),  weight="bold")
        self.f_prog   = tkfont.Font(family="DejaVu Sans Mono", size=max(6, int(7 * s)))
        self.f_active = tkfont.Font(family="DejaVu Sans",      size=max(8, int(13 * s)), weight="bold")
        self.f_next   = tkfont.Font(family="DejaVu Sans",      size=max(7, int(10 * s)))
        self.f_sub    = tkfont.Font(family="DejaVu Sans",      size=max(6, int(9  * s)), slant="italic")
        self.f_btn    = tkfont.Font(family="DejaVu Sans",      size=max(7, int(10 * s)))

        # ── gold top line (2 px signature mark)
        tk.Frame(self.root, bg=ACCENT, height=2).pack(fill="x")

        # ── header bar
        hdr = tk.Frame(self.root, bg=SURFACE,
                       padx=int(10 * s), pady=int(5 * s))
        hdr.pack(fill="x")

        self.lbl_act  = tk.Label(hdr, text="", bg=SURFACE, fg=ACCENT,
                                 font=self.f_head, anchor="w")
        self.lbl_act.pack(side="left")

        self.lbl_prog = tk.Label(hdr, text="", bg=SURFACE, fg=DIM2,
                                 font=self.f_prog, anchor="w")
        self.lbl_prog.pack(side="left", padx=(int(6 * s), 0))

        tk.Button(hdr, text="⚙", bg=SURFACE, fg=DIM2,
                  activebackground=SURFACE, activeforeground=ACTIVE,
                  relief="flat", bd=0, font=self.f_btn, cursor="hand2",
                  command=self._open_settings).pack(side="right")

        # ── 1 px separator
        tk.Frame(self.root, bg=BORDER, height=1).pack(fill="x")

        # ── step body
        self.body = tk.Frame(self.root, bg=BG,
                             padx=int(10 * s), pady=int(10 * s))
        self.body.pack(fill="both", expand=True)

        # ── 1 px separator
        tk.Frame(self.root, bg=BORDER, height=1).pack(fill="x")

        # ── footer
        ftr = tk.Frame(self.root, bg=SURFACE,
                       padx=int(8 * s), pady=int(5 * s))
        ftr.pack(fill="x")

        _btn = dict(bg=SURFACE, activebackground=BORDER,
                    relief="flat", bd=0, font=self.f_btn,
                    padx=int(7 * s), pady=0, cursor="hand2")

        tk.Button(ftr, text="◀", fg=DIM2, activeforeground=ACTIVE,
                  command=lambda: self.state.prev(), **_btn).pack(side="left")
        tk.Button(ftr, text="▶", fg=DIM2, activeforeground=ACTIVE,
                  command=lambda: self.state.next(), **_btn).pack(side="left")
        tk.Button(ftr, text="⟳", fg=DIM2, activeforeground=ACTIVE,
                  command=self._sync, **_btn).pack(side="left")

        # ── gold bottom line (1 px)
        tk.Frame(self.root, bg=ACCENT, height=1).pack(fill="x", side="bottom")

        # ── drag + keys (bind to every container so the whole surface drags)
        for w in (self.root, hdr, self.body, ftr):
            w.bind("<Button-1>",        self._drag_start)
            w.bind("<B1-Motion>",       self._drag_move)
            w.bind("<ButtonRelease-1>", self._drag_end)

        self.root.bind("<Right>",  lambda e: self.state.next())
        self.root.bind("<space>",  lambda e: self.state.next())
        self.root.bind("<Left>",   lambda e: self.state.prev())
        self.root.bind("<r>",      lambda e: self._do_reload())
        self.root.bind("<Escape>", lambda e: self.root.destroy())

    def _rebuild(self):
        for w in self.root.winfo_children():
            w.destroy()
        self._build()
        self.render()

    # ── dragging ─────────────────────────────────────────────────────────────

    def _drag_start(self, e):
        self._mx = e.x_root;  self._my = e.y_root
        self._wx = self.root.winfo_x()
        self._wy = self.root.winfo_y()

    def _drag_move(self, e):
        self.root.geometry(
            f"+{self._wx + e.x_root - self._mx}"
            f"+{self._wy + e.y_root - self._my}"
        )

    def _drag_end(self, e):
        self.cfg["x"] = self.root.winfo_x()
        self.cfg["y"] = self.root.winfo_y()
        save_config(self.cfg)

    # ── callbacks (set from main) ─────────────────────────────────────────────

    def set_reload(self, cb):  self._reload_cb = cb
    def set_sync_cb(self, cb): self._sync_cb   = cb
    def set_guide_cb(self, cb): self._guide_cb  = cb

    def _do_reload(self):
        if self._reload_cb: self._reload_cb()

    def _sync(self):
        if self._sync_cb: self._sync_cb()

    # ── settings window ───────────────────────────────────────────────────────

    def _open_settings(self):
        if self._settings_win and self._settings_win.winfo_exists():
            self._settings_win.lift()
            return

        win = tk.Toplevel(self.root)
        self._settings_win = win
        win.title("Settings")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.attributes("-topmost", True)
        win.geometry(
            f"+{self.root.winfo_x() + self.root.winfo_width() + 8}"
            f"+{self.root.winfo_y()}"
        )

        s = self._s
        f_lbl = tkfont.Font(family="DejaVu Sans Mono", size=max(6, int(7  * s)))
        f_val = tkfont.Font(family="DejaVu Sans Mono", size=max(7, int(9  * s)), weight="bold")
        f_btn = tkfont.Font(family="DejaVu Sans",      size=max(7, int(9  * s)))

        tk.Frame(win, bg=ACCENT, height=2).pack(fill="x")

        body = tk.Frame(win, bg=BG, padx=int(14 * s), pady=int(12 * s))
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)

        # ── scale row ────────────────────────────────────────────────────────
        tk.Label(body, text="SCALE", bg=BG, fg=DIM2, font=f_lbl,
                 anchor="w").grid(row=0, column=0, sticky="w",
                                  pady=(0, int(3 * s)))

        scale_var = tk.DoubleVar(value=self.cfg.get("scale", 0.75))
        s_lbl = tk.Label(body, text=f"{scale_var.get():.2f}",
                         bg=BG, fg=ACTIVE, font=f_val, width=5, anchor="center")

        def adj_scale(d):
            v = round(max(0.4, min(2.0, scale_var.get() + d)), 2)
            scale_var.set(v)
            s_lbl.config(text=f"{v:.2f}")

        _sbtn = dict(bg=SURFACE, activebackground=BORDER,
                     activeforeground=ACTIVE, relief="flat", bd=0,
                     font=f_btn, padx=int(6 * s), cursor="hand2")
        sf = tk.Frame(body, bg=BG)
        sf.grid(row=0, column=1, sticky="w", padx=(int(8 * s), 0))
        tk.Button(sf, text="−", fg=DIM2, command=lambda: adj_scale(-0.05),
                  **_sbtn).pack(side="left")
        s_lbl.pack(side="left", padx=int(2 * s))
        tk.Button(sf, text="+", fg=DIM2, command=lambda: adj_scale(+0.05),
                  **_sbtn).pack(side="left")

        # ── opacity row ───────────────────────────────────────────────────────
        tk.Label(body, text="OPACITY", bg=BG, fg=DIM2, font=f_lbl,
                 anchor="w").grid(row=1, column=0, sticky="w",
                                  pady=(int(8 * s), int(3 * s)))

        op_var = tk.DoubleVar(value=self.cfg.get("opacity", 0.9))
        o_lbl  = tk.Label(body, text=f"{op_var.get():.2f}",
                          bg=BG, fg=ACTIVE, font=f_val, width=5, anchor="center")

        def adj_opacity(d):
            v = round(max(0.2, min(1.0, op_var.get() + d)), 2)
            op_var.set(v)
            o_lbl.config(text=f"{v:.2f}")
            try: self.root.attributes("-alpha", v)
            except Exception: pass

        of = tk.Frame(body, bg=BG)
        of.grid(row=1, column=1, sticky="w", padx=(int(8 * s), 0))
        tk.Button(of, text="−", fg=DIM2, command=lambda: adj_opacity(-0.05),
                  **_sbtn).pack(side="left")
        o_lbl.pack(side="left", padx=int(2 * s))
        tk.Button(of, text="+", fg=DIM2, command=lambda: adj_opacity(+0.05),
                  **_sbtn).pack(side="left")

        # ── guide file ────────────────────────────────────────────────────────
        tk.Frame(body, bg=BORDER, height=1).grid(
            row=2, column=0, columnspan=2, sticky="ew",
            pady=int(10 * s))

        tk.Label(body, text="GUIDE", bg=BG, fg=DIM2, font=f_lbl,
                 anchor="w").grid(row=3, column=0, sticky="w")

        guide_var = tk.StringVar(
            value=os.path.basename(self.cfg.get("guide", "")) or "—")
        tk.Label(body, textvariable=guide_var, bg=BG, fg=ACTIVE,
                 font=f_lbl, anchor="w", width=18).grid(
            row=3, column=1, sticky="w", padx=(int(8 * s), 0))

        def browse():
            path = filedialog.askopenfilename(
                title="Select route JSON",
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
                initialdir=os.path.dirname(
                    self.cfg.get("guide", os.path.expanduser("~"))))
            if path:
                guide_var.set(os.path.basename(path))
                self.cfg["guide"] = path
                if self._guide_cb:
                    self._guide_cb(path)

        tk.Button(body, text="Browse…", fg=DIM2,
                  command=browse, **_sbtn).grid(
            row=4, column=0, columnspan=2, sticky="w",
            pady=(int(4 * s), 0))

        # ── apply / cancel ────────────────────────────────────────────────────
        tk.Frame(body, bg=BORDER, height=1).grid(
            row=5, column=0, columnspan=2, sticky="ew",
            pady=int(10 * s))

        btns = tk.Frame(body, bg=BG)
        btns.grid(row=6, column=0, columnspan=2, sticky="w")

        def apply_all():
            self.cfg["scale"]   = scale_var.get()
            self.cfg["opacity"] = op_var.get()
            save_config(self.cfg)
            win.destroy()
            self._rebuild()

        tk.Button(btns, text="Apply", bg=ACCENT, fg="#0e0e0e",
                  activebackground="#d4a030", activeforeground="#0e0e0e",
                  relief="flat", bd=0, font=f_btn,
                  padx=int(14 * s), pady=int(4 * s),
                  cursor="hand2", command=apply_all).pack(side="left")
        tk.Button(btns, text="Cancel", bg=SURFACE, fg=DIM2,
                  activebackground=BORDER, activeforeground=ACTIVE,
                  relief="flat", bd=0, font=f_btn,
                  padx=int(14 * s), pady=int(4 * s),
                  cursor="hand2", command=win.destroy).pack(
            side="left", padx=(int(4 * s), 0))

        tk.Frame(win, bg=ACCENT, height=1).pack(fill="x", side="bottom")

    # ── rendering ─────────────────────────────────────────────────────────────

    def _make_rich_text(self, parent, step, fg, fnt):
        """tk.Text widget with per-part color tags."""
        s        = self._s
        char_w   = max(18, int(28 * s))
        rough_h  = max(1, -(-len(step.text) // char_w))
        w = tk.Text(parent, bg=BG, fg=fg, font=fnt,
                    relief="flat", bd=0, highlightthickness=0,
                    wrap="word", width=char_w, height=rough_h,
                    cursor="arrow", exportselection=False,
                    selectbackground=BG, inactiveselectbackground=BG)
        w.tag_config("zone",  foreground=ZONE)
        w.tag_config("kill",  foreground=KILL)
        w.tag_config("quest", foreground=QUEST)
        w.tag_config("qtext", foreground=QTEXT)
        w.tag_config("wp",    foreground=WP)
        w.tag_config("gem",   foreground=GEM_PINK)
        for text, tag in step.rich_parts:
            w.insert("end", text, (tag,) if tag else ())
        w.config(state="disabled")
        return w

    def render(self):
        for w in self.body.winfo_children():
            w.destroy()

        cur = self.state.current()
        act = (cur.act or "").upper() if cur else ""
        n, total = self.state.progress()
        self.lbl_act.config(text=act)
        self.lbl_prog.config(text=f"  {n} / {total}")

        s = self._s

        for offset, step in self.state.window(before=0, after=1):
            is_current = (offset == 0)

            if is_current:
                # ── current step: gold left-bar accent + full-color text ──────
                # Design risk: the structural left-bar rather than just "make it bright"
                row = tk.Frame(self.body, bg=BG)
                row.pack(fill="x", anchor="w")

                tk.Frame(row, bg=ACCENT, width=int(3 * s)).pack(
                    side="left", fill="y", padx=(0, int(8 * s)))

                content = tk.Frame(row, bg=BG)
                content.pack(side="left", fill="x", expand=True)

                self._make_rich_text(content, step, ACTIVE, self.f_active).pack(
                    fill="x", anchor="w")

                if step.copy_text:
                    tk.Label(content, text=f"⧉  {step.copy_text}",
                             bg=BG, fg=VENDOR, font=self.f_sub,
                             anchor="w", wraplength=self._wrap).pack(fill="x")

                for sub in step.subs:
                    tk.Label(content, text=f"·  {sub}",
                             bg=BG, fg=DIM2, font=self.f_sub,
                             anchor="w", wraplength=self._wrap).pack(fill="x")

            else:
                # ── next step: thin separator then muted label ────────────────
                tk.Frame(self.body, bg=BORDER, height=1).pack(
                    fill="x", pady=(int(8 * s), int(6 * s)))

                tk.Label(self.body, text=step.text,
                         bg=BG, fg=DIM, font=self.f_next,
                         anchor="w", wraplength=self._wrap).pack(
                    fill="x", anchor="w", padx=(int(11 * s), 0))


# ── helpers ───────────────────────────────────────────────────────────────────

def build_state(guide_path, areas_path, include_gems):
    steps, areas = load_and_parse(guide_path, areas_path,
                                  include_gems=include_gems)
    return GuideState(steps, areas)


def find_areas(explicit):
    if explicit:
        return explicit
    for c in ("data/areas.json", "areas.json", "el_areas.json"):
        if os.path.exists(c):
            return c
    return None


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description="PoE Leveling Overlay")
    ap.add_argument("--guide",    required=True, help="exile-leveling export JSON")
    ap.add_argument("--areas",    help="areas.json (auto-found if omitted)")
    ap.add_argument("--client",   help="Client.txt path (auto-detected if omitted)")
    ap.add_argument("--no-gems",  action="store_true", help="hide gem reward steps")
    ap.add_argument("--opacity",  type=float, help="window opacity 0.2–1.0")
    ap.add_argument("--scale",    type=float, help="UI scale factor (e.g. 0.75)")
    args = ap.parse_args()

    areas_path = find_areas(args.areas)
    if not areas_path:
        print("areas.json not found. Pass --areas path/to/areas.json")
        sys.exit(1)

    # merge: saved config < CLI args
    cfg = load_config()
    cfg["guide"] = args.guide
    if args.opacity is not None: cfg["opacity"] = args.opacity
    if args.scale   is not None: cfg["scale"]   = args.scale
    cfg.setdefault("scale",   0.75)
    cfg.setdefault("opacity", 0.9)

    include_gems = not args.no_gems
    state = build_state(args.guide, areas_path, include_gems)
    print(f"Loaded {len(state.steps)} steps from {args.guide}")

    client = args.client or autodetect_client_txt()
    if client:
        print(f"Watching: {client}")
    else:
        print("Client.txt not found — manual mode (arrow keys).")

    root    = tk.Tk()
    overlay = Overlay(root, state, cfg)

    # ── reload guide ──────────────────────────────────────────────────────────
    def do_reload(path=None):
        guide = path or cfg.get("guide", args.guide)
        try:
            new_state = build_state(guide, areas_path, include_gems)
            new_state.idx = min(state.idx, len(new_state.steps) - 1)
            overlay.state = new_state
            new_state.subscribe(lambda s: root.after(0, overlay.render))
            overlay.render()
            print(f"Guide loaded: {guide}")
        except Exception as e:
            print(f"Load failed: {e}")

    overlay.set_reload(do_reload)

    # ── guide file changed from settings ──────────────────────────────────────
    def do_guide_change(path):
        cfg["guide"] = path
        save_config(cfg)
        do_reload(path)
        if watcher:
            name, aid = watcher._scan_last_area()
            if name:
                overlay.state.idx = 0
                overlay.state.on_area(name, aid)

    overlay.set_guide_cb(do_guide_change)

    # ── client watcher ────────────────────────────────────────────────────────
    watcher = None
    if client:
        watcher = ClientTxtWatcher(
            client,
            on_area=lambda a, aid: root.after(
                0, lambda a=a, aid=aid: state.on_area(a, aid)),
        )
        watcher.start()

    # ── reset/sync to current position ───────────────────────────────────────
    def do_sync():
        if not watcher:
            return
        name, aid = watcher._scan_last_area()
        if name:
            overlay.state.idx = 0
            overlay.state.on_area(name, aid)

    overlay.set_sync_cb(do_sync)

    try:
        root.mainloop()
    finally:
        if watcher:
            watcher.stop()


if __name__ == "__main__":
    main()
