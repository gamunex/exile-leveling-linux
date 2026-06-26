"""
Client.txt watcher.

Design notes (important for Steam/Proton on Linux):
- We POLL the file size on a timer instead of using inotify. PoE runs under Wine/Proton,
  and Wine's file I/O does not reliably trigger Linux inotify events. Polling is boring
  but works. (Confirmed by other Linux PoE log tools.)
- The game can TRUNCATE Client.txt to 0 bytes on client restart. If the file shrinks
  below our tracked position, we reset to the new end.
- We only read the bytes appended since last poll, decode leniently (latin-1 fallback),
  and scan for area-entry lines.

Area-entry line formats we handle:
  PoE1:  "... : You have entered <Area Name>."
  PoE2:  "... [SCENE] Set Source [<Area Name>]"
Level-up (optional, for display):
  "... : <Character> (<Class>) is now level <N>"
  "... : <Character> has been slain."  (death - optional)
"""

import os
import re
import time
import threading

# PoE1 classic line
RE_ENTER_POE1 = re.compile(r"\] : You have entered (.+?)\.\s*$")
# PoE2 scene line
RE_ENTER_POE2 = re.compile(r"\[SCENE\] Set Source \[(.+?)\]")
# level up
RE_LEVEL = re.compile(r"\] : (.+?) \((.+?)\) is now level (\d+)")


class ClientTxtWatcher(threading.Thread):
    def __init__(self, path, on_area=None, on_level=None, poll_interval=0.3):
        super().__init__(daemon=True)
        self.path = path
        self.on_area = on_area          # callback(area_name:str)
        self.on_level = on_level        # callback(char:str, cls:str, level:int)
        self.poll_interval = poll_interval
        self._pos = 0
        self._stop = threading.Event()
        self._started_at_end = False

    def stop(self):
        self._stop.set()

    def _seek_to_end(self):
        try:
            self._pos = os.path.getsize(self.path)
        except OSError:
            self._pos = 0

    def run(self):
        # On first sight, jump to the end so we don't replay the whole history.
        # (We only care about *new* zone changes after launch.)
        while not self._stop.is_set():
            if os.path.exists(self.path):
                self._seek_to_end()
                self._started_at_end = True
                break
            time.sleep(self.poll_interval)

        while not self._stop.is_set():
            try:
                size = os.path.getsize(self.path)
                if size < self._pos:
                    # truncated (game restart) -> reset
                    self._pos = 0
                if size > self._pos:
                    with open(self.path, "rb") as f:
                        f.seek(self._pos)
                        chunk = f.read(size - self._pos)
                        self._pos = f.tell()
                    self._handle(chunk)
            except OSError:
                pass
            time.sleep(self.poll_interval)

    def _handle(self, chunk_bytes):
        try:
            text = chunk_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text = chunk_bytes.decode("latin-1", errors="replace")
        for line in text.splitlines():
            m = RE_ENTER_POE1.search(line) or RE_ENTER_POE2.search(line)
            if m and self.on_area:
                self.on_area(m.group(1).strip())
                continue
            ml = RE_LEVEL.search(line)
            if ml and self.on_level:
                try:
                    self.on_level(ml.group(1), ml.group(2), int(ml.group(3)))
                except ValueError:
                    pass


# ---- helper to locate Client.txt on a typical CachyOS/Steam/Proton install ----

COMMON_PATHS = [
    # Steam Proton (PoE1 appid 238960)
    "~/.steam/steam/steamapps/common/Path of Exile/logs/Client.txt",
    "~/.local/share/Steam/steamapps/common/Path of Exile/logs/Client.txt",
    # standalone via Wine
    "~/.wine/drive_c/Program Files (x86)/Grinding Gear Games/Path of Exile/logs/Client.txt",
    # PoE2 (appid 2694490)
    "~/.steam/steam/steamapps/common/Path of Exile 2/logs/Client.txt",
    "~/.local/share/Steam/steamapps/common/Path of Exile 2/logs/Client.txt",
]


def autodetect_client_txt():
    for p in COMMON_PATHS:
        ep = os.path.expanduser(p)
        if os.path.exists(ep):
            return ep
    return None


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else autodetect_client_txt()
    if not path:
        print("Client.txt not found. Pass the path as an argument.")
        sys.exit(1)
    print(f"Watching {path} (Ctrl-C to stop)")
    w = ClientTxtWatcher(
        path,
        on_area=lambda a: print(f"  AREA: {a}"),
        on_level=lambda c, cl, lv: print(f"  LEVEL: {c} ({cl}) -> {lv}"),
    )
    w.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        w.stop()
