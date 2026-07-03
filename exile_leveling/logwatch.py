"""Port von Init_log() / Log_Parse() / Log_Loop() (leveling-relevanter Teil).

Liest PoEs Client.txt per Polling (kein inotify: unzuverlässig unter
Wine/Proton) und extrahiert exakt dieselben Ereignisse wie das Original:

  Generating level <lvl> area "<areaID>" with seed <seed>   -> Zonenwechsel
  " connected to " + ".login." bzw. "*****"                 -> Login-Screen
  "<Character> (<Class>) is now level <N>"                  -> Level-Up
  "is a level # in the"                                     -> /whois-Antwort
"""

import re
import threading
import time

from . import lang


class LogState:
    """Entspricht vars.log im Original."""

    def __init__(self):
        self.areaID = ""
        self.areaname = ""
        self.areaseed = ""
        self.arealevel = 0
        self.act = 0
        self.level = 0
        self.character_class = ""
        self.date_time = ""


def parse_character_info(line, character="", any_character=False):
    """Port von Log_CharacterInfo(): [level, class, character] oder None."""
    if lang.LOG_LEVEL in line.lower():
        parse = line[line.rfind(":") + 1:]
        level = "".join(c for c in parse if c.isdigit())
        if any_character or f"{character} (" in line or f"{character}(" in line:
            m = re.search(r"\(([^)]*)\)", parse)
            cls = m.group(1).strip().title() if m else ""
            char = parse[:parse.find("(")].strip() if "(" in parse else ""
            if level and cls:
                return [int(level), cls, char]
        return None
    if "is a level " in line.lower():  # log_whois
        parse = line[line.rfind(":") + 1:]
        level = ""
        for c in parse:
            if c.isdigit():
                level += c
            elif level:
                break
        m = re.search(r"level\s+\d+\s+(.+?)\s+in the", parse, re.I)
        cls = ""
        if m:
            cls = re.sub(r"\d+", "", m.group(1))
            cls = re.sub(r"\s+", " ", cls).strip().title()
        if level and cls:
            return [int(level), cls, ""]
    return None


class Events:
    """Ein Batch geparster Log-Zeilen (Rückgabe von parse_lines)."""

    def __init__(self):
        self.areaID = None
        self.areaseed = None
        self.arealevel = None
        self.act = None
        self.level = None
        self.character_class = None
        self.date_time = None
        self.autotrack_character = None  # (name, class, level) in Twilight Strand


def parse_lines(lines, db, character="", autotrack=False, current_area=""):
    """Port von Log_Parse() (leveling-Teil)."""
    ev = Events()
    for line in lines:
        if not line.strip():
            continue
        if "Generating level " in line:
            m = re.search(r'Generating level (\d+) area "([^"]+)" with seed (\d+)', line)
            if m:
                ev.arealevel = int(m.group(1))
                ev.areaID = m.group(2)
                ev.areaseed = m.group(3)
                parts = line.split(" ")
                ev.date_time = " ".join(parts[:2])
                ev.act = db.act_of_area(ev.areaID)
        elif (" connected to " in line and ".login." in line) or "*****" in line:
            ev.areaID = "login"

        if character and character in line:
            info = parse_character_info(line, character)
            if info:
                ev.level, ev.character_class = info[0], info[1]
        elif (autotrack and current_area == "1_1_1"
              and lang.LOG_LEVEL in line.lower()):
            info = parse_character_info(line, any_character=True)
            if info and info[2]:
                ev.autotrack_character = (info[2], info[1], info[0])
                ev.level, ev.character_class = info[0], info[1]
    return ev


class ClientTxtWatcher(threading.Thread):
    """Pollt Client.txt (Größe), liefert neue Zeilen an callback(list[str])."""

    def __init__(self, path, callback, interval=0.5):
        super().__init__(daemon=True)
        self.path = path
        self.callback = callback
        self.interval = interval
        self._stop = threading.Event()
        self._pos = None

    def initial_scan(self, db, character=""):
        """Port von Init_log(): letzten Zonenwechsel + Charakter-Level finden."""
        ev = Events()
        try:
            with open(self.path, "rb") as f:
                f.seek(0, 2)
                size = f.tell()
                self._pos = size
                back = min(size, 3 * 1024 * 1000 * 4)
                f.seek(size - back)
                data = f.read().decode("utf-8", errors="replace")
        except OSError:
            self._pos = 0
            return ev
        lines = data.splitlines()
        # letzter "Generating level"-Eintrag (Original: drittletzter Chunk-Fund,
        # effektiv der jüngste Zustand nach dem Parsen aller folgenden Zeilen)
        idx = 0
        for i, line in enumerate(lines):
            if "Generating level " in line:
                idx = i
        ev = parse_lines(lines[idx:], db, character)
        if character:
            for line in reversed(lines):
                if character in line:
                    info = parse_character_info(line, character)
                    if info:
                        ev.level, ev.character_class = info[0], info[1]
                        break
        return ev

    def run(self):
        buf = b""
        while not self._stop.is_set():
            try:
                with open(self.path, "rb") as f:
                    f.seek(0, 2)
                    size = f.tell()
                    if self._pos is None:
                        self._pos = size
                    if size < self._pos:      # Truncation (Spielneustart)
                        self._pos = 0
                    if size > self._pos:
                        f.seek(self._pos)
                        buf += f.read(size - self._pos)
                        self._pos = size
                        if b"\n" in buf:
                            chunk, _, buf = buf.rpartition(b"\n")
                            lines = chunk.decode("utf-8", errors="replace").splitlines()
                            if lines:
                                self.callback(lines)
            except OSError:
                pass
            time.sleep(self.interval)

    def stop(self):
        self._stop.set()
