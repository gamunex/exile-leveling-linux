"""Tkinter-Overlay: Port der Anzeige-Schicht (Leveltracker_PageDraw/_Progress-GUI,
Controls, Fade, Hints, Timer-Leiste, Dialoge, PoB-Tree-Schematic).

AHK/GDI+ ist Windows-only — das Rendering läuft hier über Tkinter, die
Darstellung (Farben, Icons, Aufbau) folgt dem Original so nah wie möglich.
"""

import math
import queue
import re
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

from PIL import Image, ImageTk

from . import config, guide as guide_mod, lang, markup, pob
from .db import IMG_DIR
from .logwatch import parse_lines

BG = "#000000"
FONT_CANDIDATES = ["Fontin SmallCaps", "Fontin-SmallCaps", "DejaVu Sans"]

_HEX_RE = re.compile(r"^[0-9a-fA-F]{3}([0-9a-fA-F]{3})?$")


def tk_color(color):
    """Hex-Werte (fff/ffffff) bekommen '#', Namensfarben (aqua) bleiben roh.
    Original (AHK/GDI) akzeptiert beides; Tk unterscheidet."""
    if color and _HEX_RE.match(color):
        return "#" + color
    return color or "#FFFFFF"


def pick_font(root, size):
    import tkinter.font as tkfont
    families = set(tkfont.families(root))
    for cand in FONT_CANDIDATES:
        if cand in families:
            return (cand, size)
    return ("TkDefaultFont", size)


class OverlayUI:
    def __init__(self, engine, db, settings, client_path):
        self.engine = engine
        self.db = db
        self.settings = settings
        self.client_path = client_path
        self.log_queue = queue.Queue()
        self.hints = markup.load_hint_keys(IMG_DIR)
        self._images = {}
        self._photo_refs = []
        self.hint_window = None
        self.tree_window = None
        self.visible = True          # vars.leveltracker.toggle
        self.faded = False
        self.last_activity = time.monotonic()
        self._hold_job = None
        self._msg_window = None

        self.root = tk.Tk()
        self.root.withdraw()
        self.win = tk.Toplevel(self.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=BG)
        alpha = (100 + settings.trans * 30) / 255.0
        try:
            self.win.attributes("-alpha", alpha)
        except tk.TclError:
            pass

        self.font = pick_font(self.root, settings.fSize)
        self.font_hint = (self.font[0], max(settings.fSize - 2, 6))

        self.content = tk.Frame(self.win, bg=BG)
        self.content.pack(fill="both", expand=True, padx=6, pady=2)
        self.controls = tk.Frame(self.win, bg=BG)
        self.controls.pack(fill="x")

        engine.on_redraw = self.request_redraw
        engine.on_message = self.show_message
        engine.on_hide = lambda: self.set_visible(False)
        self._redraw_job = None

        self.menu = self._build_menu()
        self.win.bind("<Button-3>", self._popup_menu)

        self.redraw()
        self._place_window()
        self.root.after(250, self._poll_log)
        self.root.after(1000, self._tick)
        self.root.after(250, self._fade_loop)

    # ------------------------------------------------------------------
    def run(self):
        self.root.mainloop()

    def _img(self, name, height):
        key = (name, height)
        if key in self._images:
            return self._images[key]
        candidates = [IMG_DIR / "leveling tracker" / f"{name}.png",
                      IMG_DIR / f"{name}.png"]
        for path in candidates:
            if path.exists():
                im = Image.open(path).convert("RGBA")
                w = max(1, round(im.width * height / im.height))
                im = im.resize((w, height), Image.LANCZOS)
                photo = ImageTk.PhotoImage(im, master=self.root)
                self._images[key] = photo
                return photo
        self._images[key] = None
        return None

    # ------------------------------------------------------------------
    def request_redraw(self):
        """Redraws entkoppeln: mehrere Events -> genau ein Neuaufbau.

        Nötig, weil wiederholtes Destroy/Rebuild eines override-redirect-
        Fensters unter KWin dazu führt, dass der Compositor den Inhalt
        nicht mehr aktualisiert (Fenster bleibt schwarz)."""
        if self._redraw_job is None:
            self._redraw_job = self.root.after_idle(self._do_redraw)

    def _do_redraw(self):
        self._redraw_job = None
        self.redraw()

    def redraw(self):
        for w in self.content.winfo_children():
            w.destroy()
        for w in self.controls.winfo_children():
            w.destroy()
        self._photo_refs = []
        eng, s = self.engine, self.settings
        fh = s.fSize + 5

        lines = markup.render_page(eng, self.db, s, self.hints)
        if eng.gem_list or eng.item_list:
            eng.build_strings()

        for line in lines:
            row = tk.Frame(self.content, bg=BG)
            row.pack(anchor="w")
            if line["bullet"] in ("diamond", "plus"):
                photo = self._img("bullet_" + line["bullet"], fh - 2)
                if photo:
                    tk.Label(row, image=photo, bg=BG, bd=0).pack(side="left")
            elif line["bullet"] == "hint":
                tk.Frame(row, bg=BG, width=(fh - 2) // 2).pack(side="left")
            for seg in line["segments"]:
                if "img" in seg:
                    h = (s.fSize + 3 if seg.get("hint") else fh) - 2
                    photo = self._img(seg["img"], h)
                    if photo:
                        lbl = tk.Label(row, image=photo, bg=BG, bd=0)
                        lbl.pack(side="left", padx=1)
                    continue
                font = self.font_hint if seg["hint"] else self.font
                lbl = tk.Label(row, text=seg["text"], fg=tk_color(seg["color"]),
                               bg=BG, bd=0, font=font)
                lbl.pack(side="left")
                if seg.get("hint_img"):
                    lbl.configure(cursor="hand2")
                    lbl.bind("<Button-1>",
                             lambda e, k=seg["hint_img"]: self.toggle_hint(k))

        self._build_controls()
        self.last_activity = time.monotonic()
        if self.faded:
            self._apply_fade(False)
        self.win.update_idletasks()
        self._place_window(keep=True)
        # Remap erzwingt einen vollständigen Repaint (KWin-Workaround, s.o.)
        if self.visible and not self.faded and self.win.winfo_ismapped():
            self.win.withdraw()
            self.win.deiconify()
            self.win.attributes("-topmost", True)

    def _build_controls(self):
        eng, s = self.engine, self.settings
        if s.timer:
            row0 = tk.Frame(self.controls, bg=BG, highlightthickness=1,
                            highlightbackground="#404040")
            row0.pack(fill="x")
            total, act, split = eng.timer.display()
            done = eng.timer.current_act == 11
            col = "#00FF00" if done else ("#808080" if eng.timer.pause else "#FFFFFF")
            self.timer_total = tk.Label(row0, text=total, fg=col, bg=BG, font=self.font)
            self.timer_total.pack(side="left", expand=True)
            btn = tk.Label(row0, text=act, fg="#FFFFFF", bg=BG, font=self.font,
                           cursor="hand2")
            btn.pack(side="left", expand=True)
            btn.bind("<Button-1>", lambda e: self._timer_pause())
            btn.bind("<ButtonPress-3>", lambda e: self._start_hold(self._timer_reset))
            btn.bind("<ButtonRelease-3>", lambda e: self._cancel_hold())
            self.timer_act = tk.Label(row0, text=split, fg=col, bg=BG, font=self.font)
            self.timer_act.pack(side="left", expand=True)

        row = tk.Frame(self.controls, bg=BG, highlightthickness=1,
                       highlightbackground="#404040")
        row.pack(fill="x")

        left = tk.Label(row, text=self._gear_text(), fg="#00FF00", bg=BG,
                        font=self.font_hint, width=10)
        left.pack(side="left", expand=True, fill="x")
        left.bind("<Button-1>", lambda e: self.show_gear())
        left.bind("<ButtonPress-1>", self._drag_start)
        left.bind("<B1-Motion>", self._drag_move)
        left.bind("<ButtonRelease-1>", self._drag_end)

        for text, cmd, hold in (("<", eng.back, eng.back_hold),
                                ("?", self._show_help, None),
                                (">", eng.advance, eng.fast_forward)):
            b = tk.Label(row, text=text, fg="#FFFFFF", bg=BG, font=self.font,
                         width=3, cursor="hand2", highlightthickness=1,
                         highlightbackground="#404040")
            b.pack(side="left")
            b.bind("<ButtonPress-1>",
                   lambda e, c=cmd, h=hold: self._button_press(c, h))
            b.bind("<ButtonRelease-1>", lambda e: self._cancel_hold())

        exp_text, exp_color = self._exp_display()
        self.exp_label = tk.Label(row, text=exp_text, fg=exp_color, bg=BG,
                                  font=self.font, width=12)
        self.exp_label.pack(side="left", expand=True, fill="x")
        self.exp_label.bind("<ButtonPress-1>", self._drag_start)
        self.exp_label.bind("<B1-Motion>", self._drag_move)
        self.exp_label.bind("<ButtonRelease-1>", self._drag_end)

    def _gear_text(self):
        s = self.settings
        level = self.engine.log.level
        if s.gear and level:
            ready = sum(1 for g in s.gear
                        if g[1:3].isdigit() and int(g[1:3]) <= level)
            if ready:
                return lang.GEARREADY
        return ""

    def _exp_display(self):
        eng = self.engine
        if not eng.log.level:
            return "", "#FFFFFF"
        exp_info = eng.experience(None, 1)
        if "100%" in exp_info:
            color = "#00FF00"
        else:
            target_lvl = self.db.arealvls.get(eng.target_area)
            if "+" in exp_info and isinstance(target_lvl, int) and \
                    target_lvl > (eng.log.arealevel or 0):
                color = "#FF00FF"
            else:
                color = "#FF0000"
        text = exp_info if exp_info == "100%" else exp_info.replace("100%", "")
        return text.strip(), color

    # ------------------------------------------------------------------
    # Buttons mit Halten-Erkennung (1 s wie im Original)
    def _button_press(self, cmd, hold_cmd):
        self._cancel_hold()
        if hold_cmd:
            self._hold_job = self.root.after(1000, lambda: self._do_hold(hold_cmd))
            self._hold_click = cmd
        else:
            if cmd:
                cmd()

    def _do_hold(self, hold_cmd):
        self._hold_job = None
        self._hold_click = None
        hold_cmd()

    def _cancel_hold(self):
        if self._hold_job:
            self.root.after_cancel(self._hold_job)
            self._hold_job = None
            if getattr(self, "_hold_click", None):
                self._hold_click()
                self._hold_click = None

    def _start_hold(self, hold_cmd):
        self._hold_job = self.root.after(1000, lambda: self._do_hold(hold_cmd))
        self._hold_click = None

    def _timer_pause(self):
        msg = self.engine.timer.toggle_pause()
        if msg:
            self.show_message(msg, "lime")
        self.redraw()

    def _timer_reset(self):
        err = self.engine.timer.can_reset()
        if err:
            self.show_message(err, "red")
            return
        self.engine.timer.reset()
        self.engine.back_hold()

    # ------------------------------------------------------------------
    def _drag_start(self, event):
        self._drag = (event.x_root, event.y_root,
                      self.win.winfo_x(), self.win.winfo_y())

    def _drag_move(self, event):
        if not getattr(self, "_drag", None):
            return
        x0, y0, wx, wy = self._drag
        self.win.geometry(f"+{wx + event.x_root - x0}+{wy + event.y_root - y0}")

    def _drag_end(self, event):
        if getattr(self, "_drag", None):
            x0, y0, _, _ = self._drag
            if abs(event.x_root - x0) > 3 or abs(event.y_root - y0) > 3:
                self.settings.save_position(self.win.winfo_x(), self.win.winfo_y())
            self._drag = None

    def _primary_monitor(self):
        """Geometrie des Primärmonitors (xrandr), sonst Tk-Gesamtfläche."""
        import subprocess
        try:
            out = subprocess.run(["xrandr"], capture_output=True, text=True,
                                 timeout=3).stdout
            monitors = re.findall(
                r" connected (primary )?(\d+)x(\d+)\+(\d+)\+(\d+)", out)
            if monitors:
                monitors.sort(key=lambda m: m[0] != "primary ")
                _, w, h, x, y = monitors[0]
                return int(x), int(y), int(w), int(h)
        except (OSError, subprocess.SubprocessError):
            pass
        return 0, 0, self.win.winfo_screenwidth(), self.win.winfo_screenheight()

    def _place_window(self, keep=False):
        s = self.settings
        self.win.update_idletasks()
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        if keep and not config.blank(s.xCoord):
            return
        if not config.blank(s.xCoord):
            x, y = int(s.xCoord), int(s.yCoord)
        else:
            mx, my, mw, mh = self._primary_monitor()
            x, y = mx + mw // 2 - w // 2, my + mh - h - 40
        self.win.geometry(f"+{x}+{y}")

    def set_visible(self, visible):
        self.visible = visible
        if visible:
            self.win.deiconify()
            self.win.attributes("-topmost", True)
        else:
            self.win.withdraw()

    # ------------------------------------------------------------------
    # Fade (Leveltracker_Fade)
    def _fade_loop(self):
        self.root.after(250, self._fade_loop)
        s, eng = self.settings, self.engine
        if not s.fade or not self.visible:
            return
        inside = self._pointer_inside()
        town = "_town" in (eng.log.areaID or "")
        overlays = self.hint_window is not None
        if not self.faded and \
                time.monotonic() >= self.last_activity + s.fadetime / 1000.0 and \
                not (s.fade_hover and inside) and not overlays and not town:
            self._apply_fade(True)
        elif self.faded and ((s.fade_hover and inside) or overlays or town):
            self._apply_fade(False)

    def _apply_fade(self, fade):
        self.faded = fade
        if fade:
            self.win.withdraw()
        else:
            self.win.deiconify()
            self.win.attributes("-topmost", True)
            self.last_activity = time.monotonic()

    def _pointer_inside(self):
        try:
            px, py = self.root.winfo_pointerxy()
        except tk.TclError:
            return False
        x, y = self.win.winfo_x(), self.win.winfo_y()
        w, h = self.win.winfo_width(), self.win.winfo_height()
        return x <= px <= x + w and y <= py <= y + h

    # ------------------------------------------------------------------
    # Log-Anbindung
    def enqueue_lines(self, lines):
        self.log_queue.put(lines)

    def _poll_log(self):
        self.root.after(250, self._poll_log)
        batch = []
        try:
            while True:
                batch.extend(self.log_queue.get_nowait())
        except queue.Empty:
            pass
        if not batch:
            return
        eng, s = self.engine, self.settings
        ev = parse_lines(batch, self.db, s.character,
                         autotrack=bool(s.autotrack), current_area=eng.log.areaID)
        if ev.autotrack_character and not s.character:
            name, cls, level = ev.autotrack_character
            config.config_ini().set("settings", "active character", name)
            config.guide_ini(s.profile).set("info", "character", name, quote=True)
            s.character = name
            self.show_message(f"auto-tracking:\n{name} ({level})", "lime")
        eng.on_log_events(ev)

    def _tick(self):
        self.root.after(1000, self._tick)
        act_changed = self.engine.timer.tick(self.db, overlay_exists=True)
        if act_changed and self.engine.timer.current_act == 11:
            self.engine.refresh(True)
        if self.settings.timer and hasattr(self, "timer_total"):
            try:
                total, act, split = self.engine.timer.display()
                self.timer_total.configure(text=total)
                self.timer_act.configure(text=split)
            except tk.TclError:
                pass

    # ------------------------------------------------------------------
    # Layout-Hints (Leveltracker_Hints)
    def toggle_hint(self, key=None):
        if self.hint_window is not None:
            self.hint_window.destroy()
            self.hint_window = None
            return
        eng = self.engine
        pic = None
        if key is None:
            for k in self.hints:
                if guide_mod.has_val_partial(eng.group1, k):
                    pic = self.hints[k]
                    break
        else:
            pic = self.hints.get(key)
        craft = None
        if guide_mod.has_val_partial(eng.group1, "(img:craft)"):
            craft = self.db.areaIDs.get(eng.log.areaID, {}).get("craft")
        if not pic and not craft:
            return
        top = tk.Toplevel(self.win)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.configure(bg=BG)
        width = max(self.win.winfo_width(), 200)
        if pic:
            im = Image.open(pic)
            h = max(1, round(im.height * width / im.width))
            im = im.resize((width, h), Image.LANCZOS)
            photo = ImageTk.PhotoImage(im, master=self.root)
            lbl = tk.Label(top, image=photo, bg=BG, bd=1)
            lbl.image = photo
            lbl.pack()
        if craft:
            tk.Label(top, text=craft, fg="#FFFFFF", bg=BG,
                     font=self.font).pack()
        top.update_idletasks()
        x = self.win.winfo_x()
        y = self.win.winfo_y() - top.winfo_reqheight() - 2
        if y < 0:
            y = self.win.winfo_y() + self.win.winfo_height() + 2
        top.geometry(f"+{x}+{y}")
        top.bind("<Button-1>", lambda e: self.toggle_hint())
        self.hint_window = top

    # ------------------------------------------------------------------
    def show_message(self, msg, color="yellow"):
        if self._msg_window is not None:
            try:
                self._msg_window.destroy()
            except tk.TclError:
                pass
        top = tk.Toplevel(self.win)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.configure(bg=BG)
        tk.Label(top, text=msg, fg=color, bg=BG, font=self.font,
                 justify="center").pack(padx=6, pady=2)
        top.update_idletasks()
        x = self.win.winfo_x() + self.win.winfo_width() // 2 - top.winfo_reqwidth() // 2
        y = self.win.winfo_y() - top.winfo_reqheight() - 2
        top.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self._msg_window = top
        self.root.after(2000, top.destroy)

    def _show_help(self):
        self.show_message(
            "click < / > : Seite zurück/vor\n"
            "> gedrückt halten: Schnellvorlauf zur aktuellen Zone\n"
            "< gedrückt halten: Guide-Reset\n"
            "Rechtsklick: Menü", "white")

    # ------------------------------------------------------------------
    # Menü + Dialoge
    def _build_menu(self):
        m = tk.Menu(self.win, tearoff=0)
        m.add_command(label="PoB / Guide aus Zwischenablage importieren",
                      command=self.import_clipboard)
        m.add_command(label="Gem-Kaufliste kopieren", command=self.copy_gem_string)
        m.add_command(label="Gem-Bezugsquellen …", command=self.show_gem_sources)
        m.add_separator()
        m.add_command(label="PoB-Skilltree anzeigen", command=self.show_pob_tree)
        m.add_command(label="Skilltree-Bilder …", command=self.show_tree_images)
        m.add_command(label="Zonen-Layout (Hint)", command=self.toggle_hint)
        m.add_separator()
        m.add_command(label="Einstellungen …", command=self.show_settings)
        m.add_command(label="Guide auf Standard zurücksetzen",
                      command=self.reset_default_guide)
        m.add_separator()
        m.add_command(label="Beenden", command=self.root.destroy)
        return m

    def _popup_menu(self, event):
        self.menu.tk_popup(event.x_root, event.y_root)

    def import_clipboard(self):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            self.show_message("Zwischenablage leer", "red")
            return
        try:
            result = pob.import_from_clipboard_text(text, self.settings.profile, self.db)
        except Exception as exc:
            self.show_message(f"Import fehlgeschlagen:\n{exc}", "red")
            return
        if result is None:
            self.show_message("Kein gültiger PoB-Code / Guide", "red")
            return
        self.settings.load()
        self.engine.progress = 0
        config.guide_ini(self.settings.profile).set("progress", "pages", 0)
        self.engine.load()
        self.engine.refresh(True)
        self.show_message("Import erfolgreich", "lime")

    def copy_gem_string(self):
        eng = self.engine
        if not eng.search_strings:
            eng.build_strings()
        if not eng.search_strings:
            self.show_message("keine Kaufliste auf dieser Seite", "red")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(eng.search_strings[0])
        self.show_message("Suchstring kopiert:\nim Kauffenster Strg+F, Strg+V", "lime")

    def reset_default_guide(self):
        if messagebox.askyesno("Exile Leveling", "Standard-Guide laden und Fortschritt zurücksetzen?"):
            guide_mod.write_default_guide(self.settings.profile)
            self.settings.load()
            self.engine.progress = 0
            self.engine.load()
            self.engine.refresh(True)

    def show_gear(self):
        s = self.settings
        if not s.gear:
            return
        top = tk.Toplevel(self.win)
        top.title("gear tracker")
        top.attributes("-topmost", True)
        top.configure(bg=BG)
        level = self.engine.log.level
        tk.Label(top, text=f"{s.character or 'unknown'} ({level})",
                 fg="#FFFFFF", bg=BG, font=self.font).pack(anchor="w")
        for item in s.gear:
            ready = item[1:3].isdigit() and int(item[1:3]) <= level
            lbl = tk.Label(top, text=item[:35], bg=BG, font=self.font,
                           fg="#00FF00" if ready else "#FFFFFF", cursor="hand2")
            lbl.pack(anchor="w")
            lbl.bind("<Button-1>", lambda e, t=item: self._copy_gear(t))

    def _copy_gear(self, item):
        regex = item.split(" ", 1)[1] if " " in item else item
        if ": " in regex:
            regex = regex.split(": ", 1)[1]
        self.root.clipboard_clear()
        self.root.clipboard_append(f'"{regex[:248]}"')
        self.show_message("kopiert (Strg+F im Stash)", "lime")

    # ---- Gem-Bezugsquellen (Leveltracker_GemPickups) ----
    def show_gem_sources(self):
        s = self.settings
        gems = [g for g in self.engine.gems_initial if "quicksilver" not in g]
        if not gems:
            self.show_message("kein PoB importiert", "red")
            return
        cls = str(s.pob_class()).lower()
        top = tk.Toplevel(self.win)
        top.title("gem-pickups")
        top.attributes("-topmost", True)
        top.configure(bg=BG)
        vendors = s.pob.get("vendors") or {}
        vars_by_gem = {}
        colors = ["#CC0000", "#00CC00", "#0080FF"]
        for gem in gems:
            gem_obj = self.db.gems.get(gem) or {}
            acts = set()
            for quest, o_quest in (gem_obj.get("quests") or {}).items():
                vend, ques = o_quest.get("vendor"), o_quest.get("quest")
                ok = (isinstance(vend, list) and (not vend or cls in [c.lower() for c in vend])) or \
                     (isinstance(ques, list) and (not ques or cls in [c.lower() for c in ques]))
                if ok and quest in self.db.quests:
                    acts.add(self.db.quests[quest]["act"])
            options = ["skip"] + [f"act {a}" for a in sorted(acts | {6})]
            default = vendors.get(gem)
            current = f"act {default}" if default else (
                f"act {min(acts)}" if acts else "skip")
            row = tk.Frame(top, bg=BG)
            row.pack(anchor="w", fill="x")
            var = tk.StringVar(value=current)
            vars_by_gem[gem] = var
            tk.OptionMenu(row, var, *options).pack(side="left")
            attr = gem_obj.get("attribute")
            fg = colors[attr - 1] if attr else "#FFFFFF"
            name = gem_obj.get("name") or gem
            if name != "barrage support":
                name = name.replace(" support", "")
            tk.Label(row, text=name, fg=fg, bg=BG, font=self.font).pack(side="left")

        def save():
            new_vendors = {}
            for gem, var in vars_by_gem.items():
                val = var.get()
                new_vendors[gem] = int(val.replace("act ", "")) if "act" in val else 0
            s.pob["vendors"] = new_vendors
            import json as _json
            config.guide_ini(s.profile).set("PoB", "vendors",
                                            _json.dumps(new_vendors), quote=True)
            config.guide_ini(s.profile).set("Progress", "pages", 0)
            self.engine.progress = 0
            self.engine.load()
            self.engine.refresh(True)
            top.destroy()

        tk.Button(top, text="speichern", command=save).pack(pady=4)

    # ---- Settings-Dialog ----
    def show_settings(self):
        s = self.settings
        top = tk.Toplevel(self.win)
        top.title("leveling tracker – Einstellungen")
        top.attributes("-topmost", True)
        entries = {}

        def add_check(label, key, section, value):
            var = tk.IntVar(value=int(value))
            tk.Checkbutton(top, text=label, variable=var).pack(anchor="w")
            entries[(section, key)] = var

        def add_entry(label, key, section, value):
            row = tk.Frame(top)
            row.pack(anchor="w", fill="x")
            tk.Label(row, text=label).pack(side="left")
            var = tk.StringVar(value=str(value))
            tk.Entry(row, textvariable=var, width=14).pack(side="left")
            entries[(section, key)] = var

        add_entry("Charakter", "active character", "config", s.character)
        add_check("League-Start (Gem-Hinweise, Quicksilver …)", "leaguestart", "info",
                  s.info["leaguestart"])
        add_check("optionale Schritte anzeigen", "optionals", "info", s.info["optionals"])
        add_check("Gem-Hinweise (take/buy)", "gems", "info", s.info["gems"])
        add_check("alle Quest-Zeilen behalten (gems_all)", "gems_all", "info",
                  s.info["gems_all"])
        row = tk.Frame(top)
        row.pack(anchor="w")
        tk.Label(row, text="Bandit").pack(side="left")
        bandit_var = tk.StringVar(value=s.info["bandit"])
        for b in lang.BANDITS:
            tk.Radiobutton(row, text=b, value=b, variable=bandit_var).pack(side="left")
        add_check("Timer aktivieren", "enable timer", "settings", s.timer)
        add_check("Timer im Hideout pausieren", "hideout pause", "settings", s.pausetimer)
        add_check("Ausblenden (Fade)", "enable fading", "settings", s.fade)
        add_entry("Fade-Zeit (ms)", "fade-time", "settings", s.fadetime)
        add_check("bei Hover einblenden", "show on hover", "settings", s.fade_hover)
        add_check("Level-Empfehlungen anzeigen", "enable level recommendations",
                  "settings", s.recommend)
        add_check("Charakter automatisch erkennen (Twilight Strand)", "autotrack",
                  "settings", s.autotrack)
        add_entry("Schriftgröße", "font-size", "settings", s.fSize)
        add_entry("Transparenz (0-5)", "transparency", "settings", s.trans)

        def save():
            tini = config.tracker_ini()
            gini = config.guide_ini(s.profile)
            cini = config.config_ini()
            for (section, key), var in entries.items():
                val = var.get()
                if section == "settings":
                    tini.set("settings", key, val)
                elif section == "info":
                    gini.set("info", key, val)
                elif section == "config":
                    cini.set("settings", key, val)
            gini.set("info", "bandit", bandit_var.get())
            s.load()
            self.font = pick_font(self.root, s.fSize)
            self.font_hint = (self.font[0], max(s.fSize - 2, 6))
            try:
                self.win.attributes("-alpha", (100 + s.trans * 30) / 255.0)
            except tk.TclError:
                pass
            self.engine.load()
            self.engine.refresh(True)
            top.destroy()

        tk.Button(top, text="speichern", command=save).pack(pady=4)

    # ---- Skilltree-Bilder (Leveltracker_Skilltree, ohne Windows-Snipping) ----
    def show_tree_images(self):
        import glob
        import os
        import shutil
        profile = self.settings.profile
        folder = f"img/skill-tree{profile}"
        os.makedirs(folder, exist_ok=True)
        files = sorted(glob.glob(os.path.join(folder, "[[]*")))
        top = tk.Toplevel(self.win)
        top.title("skilltree")
        top.attributes("-topmost", True)
        top.configure(bg=BG)
        state = {"idx": 0}
        img_label = tk.Label(top, bg=BG)
        img_label.pack()
        caption = tk.Label(top, fg="#FFFFFF", bg=BG, font=self.font)
        caption.pack()

        def show(idx):
            if not files:
                caption.configure(
                    text="keine Bilder – über 'hinzufügen' Screenshots ablegen\n"
                         f"(Ordner: {folder}, Benennung: [01] Beschreibung.png)")
                return
            state["idx"] = idx % len(files)
            path = files[state["idx"]]
            im = Image.open(path)
            sh = self.root.winfo_screenheight()
            scale = min(1.0, (sh * 0.6) / im.height)
            im = im.resize((round(im.width * scale), round(im.height * scale)),
                           Image.LANCZOS)
            photo = ImageTk.PhotoImage(im, master=self.root)
            img_label.configure(image=photo)
            img_label.image = photo
            name = os.path.basename(path)
            caption.configure(text=name[name.find("]") + 1:].rsplit(".", 1)[0].strip()
                              or name)

        nav = tk.Frame(top, bg=BG)
        nav.pack()
        tk.Button(nav, text="<", command=lambda: show(state["idx"] - 1)).pack(side="left")
        tk.Button(nav, text=">", command=lambda: show(state["idx"] + 1)).pack(side="left")

        def add_image():
            path = filedialog.askopenfilename(
                filetypes=[("Bilder", "*.png *.jpg *.jpeg *.bmp")])
            if not path:
                return
            idx = len(files) + 1
            dest = os.path.join(folder, f"[{idx:02d}].png")
            shutil.copy(path, dest)
            files.append(dest)
            show(len(files) - 1)

        tk.Button(nav, text="hinzufügen …", command=add_image).pack(side="left")
        show(0)

    # ---- PoB-Tree-Schematic (Leveltracker_PobSkilltree) ----
    def show_pob_tree(self):
        if self.tree_window is not None:
            try:
                self.tree_window.destroy()
            except tk.TclError:
                pass
            self.tree_window = None
            return
        s = self.settings
        trees = s.pob.get("trees") or []
        if not trees:
            self.show_message("kein PoB-Tree importiert", "red")
            return
        top = tk.Toplevel(self.win)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        try:
            top.attributes("-alpha", 0.85)
        except tk.TclError:
            pass
        top.configure(bg=BG)
        self.tree_window = top
        state = {"active": int(s.pob.get("active tree") or 1)}

        header = tk.Frame(top, bg=BG)
        header.pack(fill="x")
        title = tk.Label(header, fg="#FFFFFF", bg=BG, font=self.font)
        title.pack(side="left", expand=True)
        tk.Button(header, text="<", command=lambda: switch(-1)).pack(side="left")
        tk.Button(header, text=">", command=lambda: switch(1)).pack(side="left")
        tk.Button(header, text="x", command=self.show_pob_tree).pack(side="left")
        canvas = tk.Canvas(top, bg=BG, highlightthickness=0)
        canvas.pack()

        def switch(delta):
            new = state["active"] + delta
            if 1 <= new <= len(trees):
                state["active"] = new
                s.pob["active tree"] = new
                config.guide_ini(s.profile).set("PoB", "active tree", new, quote=True)
                draw()
            else:
                self.show_message(lang.ENDREACHED)

        def node_xy(tree_db, node, scale, offset):
            obj = tree_db["nodes"].get(str(node))
            if not isinstance(obj, dict):
                return None
            group_idx = obj.get("group")
            orbit, orbit_index = obj.get("orbit"), obj.get("orbitindex")
            if group_idx is None or orbit is None or orbit_index is None:
                return None
            try:
                group = tree_db["groups"][int(group_idx) - 1]
            except (IndexError, ValueError):
                return None
            spo = tree_db["constants"]["skillsperorbit"]
            angle = (360 / float(spo[int(orbit)])) * int(orbit_index)
            radius = float(tree_db["constants"]["orbitradii"][int(orbit)])
            x = radius * math.cos(math.radians(angle - 90)) + float(group["x"])
            y = radius * math.sin(math.radians(angle - 90)) + float(group["y"])
            return ((x - offset[0]) * scale, (y - offset[1]) * scale)

        def draw():
            canvas.delete("all")
            active = state["active"]
            tree_info = trees[active - 1]
            tree_db = self.db.load_tree(tree_info["version"])
            if not tree_db:
                self.show_message("tree-Version nicht unterstützt", "red")
                return
            allocated = [str(n) for n in tree_info["nodes"]]
            prev_nodes = [str(n) for n in trees[active - 2]["nodes"]] \
                if active >= 2 else []
            masteries = tree_info.get("masteries") or {}
            masteries_prev = trees[active - 2].get("masteries") or {} \
                if active >= 2 else {}
            nodes_db = tree_db["nodes"]

            def relevant(node):
                obj = nodes_db.get(node)
                if not isinstance(obj, dict):
                    return False
                if obj.get("ismastery") or obj.get("ascendancyname"):
                    return False
                if isinstance(obj.get("expansionjewel"), dict) and \
                        obj["expansionjewel"].get("parent"):
                    return False
                return True

            overlap = set(allocated) | set(prev_nodes)
            coords = {}
            scale = self.root.winfo_screenheight() / 10000.0
            xs, ys = [], []
            for node in overlap:
                if not relevant(node):
                    continue
                xy = node_xy(tree_db, node, 1.0, (0, 0))
                if xy:
                    coords[node] = xy
                    xs.append(xy[0])
                    ys.append(xy[1])
            if not xs:
                return
            margin = 250
            offset = (min(xs) - margin, min(ys) - margin)
            width = (max(xs) - min(xs) + 2 * margin) * scale
            height = (max(ys) - min(ys) + 2 * margin) * scale
            canvas.configure(width=width, height=height)

            radii = {"classstart": 200, "mastery": 100, "keystone": 100,
                     "notable": 60, "normal": 40}

            def pos(node):
                if node in coords:
                    x, y = coords[node]
                    return ((x - offset[0]) * scale, (y - offset[1]) * scale)
                return node_xy(tree_db, node, scale, offset)

            def node_type(obj):
                if obj.get("isnotable") or obj.get("isjewelsocket"):
                    return "notable"
                if obj.get("ismastery"):
                    return "mastery"
                if not config.blank(obj.get("classstartindex", "")):
                    return "classstart"
                if obj.get("iskeystone"):
                    return "keystone"
                return "normal"

            # Verbindungen
            drawn = set()
            for outer, node_set in ((1, prev_nodes), (2, allocated)):
                for node in node_set:
                    obj = nodes_db.get(node)
                    if not isinstance(obj, dict) or not relevant(node):
                        continue
                    if outer == 1 and node in allocated:
                        continue
                    p1 = pos(node)
                    if not p1:
                        continue
                    for connection in list(obj.get("out") or []) + \
                            list(obj.get("in") or []):
                        connection = str(connection)
                        cobj = nodes_db.get(connection)
                        target_set = allocated if outer == 2 else prev_nodes
                        if connection not in target_set or \
                                not isinstance(cobj, dict) or not relevant(connection) or \
                                not config.blank(cobj.get("classstartindex", "")):
                            continue
                        key = tuple(sorted((node, connection))) + (outer,)
                        if key in drawn:
                            continue
                        drawn.add(key)
                        p2 = pos(connection)
                        if not p2:
                            continue
                        new_conn = connection not in prev_nodes or node not in prev_nodes
                        color = "#FF0000" if outer == 1 else (
                            "#00CC00" if new_conn else "#FFFFFF")
                        canvas.create_line(p1[0], p1[1], p2[0], p2[1],
                                           fill=color, width=max(1, int(10 * scale)))

            # Nodes
            for outer, node_set in ((1, prev_nodes), (2, allocated)):
                for node in node_set:
                    obj = nodes_db.get(node)
                    if not isinstance(obj, dict):
                        continue
                    if obj.get("ascendancyname"):
                        continue
                    if isinstance(obj.get("expansionjewel"), dict) and \
                            obj["expansionjewel"].get("parent"):
                        continue
                    if outer == 1 and node in allocated:
                        continue
                    p = pos(node)
                    if not p:
                        continue
                    ntype = node_type(obj)
                    new_node = node not in prev_nodes or \
                        masteries.get(node) != masteries_prev.get(node)
                    if outer == 1:
                        color = "#FF0000"
                    elif ntype == "classstart":
                        color = "#FFFFFF"
                    else:
                        color = "#00CC00" if new_node else "#FFFFFF"
                    r = max(2, radii[ntype] * scale)
                    canvas.create_oval(p[0] - r, p[1] - r, p[0] + r, p[1] + r,
                                       fill=color, outline="")
                    if ntype == "classstart":
                        for attr_color, deg in (("#0000FF", 0), ("#00CC00", 120),
                                                ("#FF0000", 240)):
                            gx = pos(node)
                            ar = 130 * scale
                            ax = gx[0] + ar * math.cos(math.radians(deg - 90))
                            ay = gx[1] + ar * math.sin(math.radians(deg - 90))
                            nr = max(2, radii["normal"] * scale)
                            canvas.create_oval(ax - nr, ay - nr, ax + nr, ay + nr,
                                               fill=attr_color, outline="")
                    if ntype == "mastery" and node in masteries:
                        effects = obj.get("masteryeffects") or []
                        for i, eff in enumerate(effects, start=1):
                            eff_id = eff.get("effect") if isinstance(eff, dict) else eff
                            if str(eff_id) == str(masteries.get(node)):
                                canvas.create_text(p[0], p[1], text=str(i),
                                                   fill="#FFFFFF",
                                                   font=(self.font[0],
                                                         max(6, int(r * 1.2))))

            title.configure(
                text=f" tree {active}/{len(trees)}: {trees[active - 1]['title']} ")

        draw()
        top.update_idletasks()
        sw = self.root.winfo_screenwidth()
        top.geometry(f"+{sw // 2 - top.winfo_reqwidth() // 2}+60")
        # Fenster verschiebbar
        top.bind("<ButtonPress-1>", self._drag_start_tree)
        top.bind("<B1-Motion>", self._drag_move_tree)

    def _drag_start_tree(self, event):
        self._tree_drag = (event.x_root, event.y_root,
                           self.tree_window.winfo_x(), self.tree_window.winfo_y())

    def _drag_move_tree(self, event):
        if getattr(self, "_tree_drag", None) and self.tree_window:
            x0, y0, wx, wy = self._tree_drag
            self.tree_window.geometry(
                f"+{wx + event.x_root - x0}+{wy + event.y_root - y0}")
