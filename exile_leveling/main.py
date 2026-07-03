"""Einstiegspunkt: Client.txt finden, INIs initialisieren, Overlay starten."""

import argparse
import os
import sys
from pathlib import Path

from . import config
from .db import LevelTrackerDB
from .guide import GuideEngine, write_default_guide
from .logwatch import ClientTxtWatcher
from .settings import Settings

CLIENT_CANDIDATES = [
    "~/.local/share/Steam/steamapps/common/Path of Exile/logs/Client.txt",
    "~/.steam/steam/steamapps/common/Path of Exile/logs/Client.txt",
    "~/.steam/root/steamapps/common/Path of Exile/logs/Client.txt",
    "~/Games/path-of-exile/drive_c/Program Files/Grinding Gear Games/Path of Exile/logs/Client.txt",
]


def find_client_txt(explicit=None):
    if explicit:
        p = Path(explicit).expanduser()
        return p if p.exists() else None
    cini = config.config_ini()
    saved = cini.get("settings", "client path")
    if saved and Path(saved).expanduser().exists():
        return Path(saved).expanduser()
    for cand in CLIENT_CANDIDATES:
        p = Path(cand).expanduser()
        if p.exists():
            return p
    # Steam-Libraries aus libraryfolders.vdf durchsuchen
    for vdf in [Path("~/.local/share/Steam/steamapps/libraryfolders.vdf").expanduser(),
                Path("~/.steam/steam/steamapps/libraryfolders.vdf").expanduser()]:
        if not vdf.exists():
            continue
        try:
            import re
            for m in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text()):
                p = Path(m.group(1)) / "steamapps/common/Path of Exile/logs/Client.txt"
                if p.exists():
                    return p
        except OSError:
            pass
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Exile Leveling – Act-Tracker aus Lailloken/Exile-UI als Linux-Port")
    parser.add_argument("--client", help="Pfad zur Client.txt")
    parser.add_argument("--profile", default=None,
                        help="Guide-Slot (leer = Slot 1, sonst 2-9)")
    args = parser.parse_args(argv)

    os.chdir(Path(__file__).resolve().parent.parent)  # ini/, exports/ neben dem Paket

    client = find_client_txt(args.client)
    if client is None:
        from tkinter import Tk, filedialog
        tk_root = Tk()
        tk_root.withdraw()
        chosen = filedialog.askopenfilename(
            title="Client.txt auswählen",
            filetypes=[("Client.txt", "Client.txt"), ("alle Dateien", "*")])
        tk_root.destroy()
        if not chosen:
            print("Keine Client.txt gefunden. Mit --client PFAD starten.", file=sys.stderr)
            return 1
        client = Path(chosen)
    config.config_ini().set("settings", "client path", str(client))

    if args.profile is not None:
        config.tracker_ini().set("settings", "profile", args.profile)

    settings = Settings()
    # Erststart: Default-Guide in die INI schreiben
    if not config.guide_ini(settings.profile).get("guide", "act1"):
        write_default_guide(settings.profile)

    db = LevelTrackerDB()
    engine = GuideEngine(db, settings)
    engine.load()

    from .ui import OverlayUI
    ui = OverlayUI(engine, db, settings, client)

    watcher = ClientTxtWatcher(str(client), ui.enqueue_lines)
    ev = watcher.initial_scan(db, settings.character)
    engine.on_log_events(ev)
    engine.refresh(True)
    watcher.start()

    print(f"Exile Leveling läuft. Client.txt: {client}")
    print(f"Zone: {engine.log.areaID or '-'}  Level: {engine.log.level or '-'}")
    try:
        ui.run()
    finally:
        watcher.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
