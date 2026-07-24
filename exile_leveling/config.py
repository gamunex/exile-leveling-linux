"""INI handling compatible with the AHK original (IniRead/IniWrite/IniBatchRead).

Files live under ini/ just like in the original:
  ini/leveling tracker.ini   - settings, current run<profile>
  ini/leveling guide<profile>.ini - Info, Guide (act1..act10), Progress, PoB, Tracker - *
"""

import os
import re
from pathlib import Path

INI_DIR = Path("ini")


def _unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        return value[1:-1]
    return value


class Ini:
    """Simple case-insensitive INI file that preserves the original keys."""

    def __init__(self, path):
        self.path = Path(path)
        self.sections = {}   # lower-section -> {lower-key: value}
        self._names = {}     # lower-section -> original section name
        self._keynames = {}  # (lsec, lkey) -> original key name
        self.load()

    def load(self):
        self.sections, self._names, self._keynames = {}, {}, {}
        if not self.path.exists():
            return
        section = ""
        with open(self.path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.rstrip("\r\n")
                if not line.strip() or line.lstrip().startswith(";"):
                    continue
                m = re.match(r"\s*\[(.+)\]\s*$", line)
                if m:
                    section = m.group(1)
                    self._names.setdefault(section.lower(), section)
                    self.sections.setdefault(section.lower(), {})
                    continue
                if "=" in line:
                    key, _, value = line.partition("=")
                    key = key.strip()
                    lsec = section.lower()
                    self.sections.setdefault(lsec, {})
                    self._names.setdefault(lsec, section)
                    self.sections[lsec][key.lower()] = _unquote(value)
                    self._keynames[(lsec, key.lower())] = key

    def get(self, section, key, default=""):
        return self.sections.get(section.lower(), {}).get(key.lower(), default)

    def section(self, section):
        return dict(self.sections.get(section.lower(), {}))

    def section_keys(self, section):
        lsec = section.lower()
        return [self._keynames.get((lsec, k), k) for k in self.sections.get(lsec, {})]

    def set(self, section, key, value, quote=False):
        value = str(value)
        if quote:
            value = f'"{value}"'
        lsec = section.lower()
        self.sections.setdefault(lsec, {})
        self._names.setdefault(lsec, section)
        self.sections[lsec][key.lower()] = _unquote(value)
        self._keynames.setdefault((lsec, key.lower()), key)
        self._raw_write(section, key, value)

    def delete(self, section, key=None):
        lsec = section.lower()
        if lsec not in self.sections:
            return
        if key is None:
            for k in list(self.sections[lsec]):
                self._keynames.pop((lsec, k), None)
            del self.sections[lsec]
            self._names.pop(lsec, None)
        else:
            self.sections[lsec].pop(key.lower(), None)
            self._keynames.pop((lsec, key.lower()), None)
        self.save()

    def _raw_write(self, section, key, value):
        self.save()

    def save(self):
        os.makedirs(self.path.parent, exist_ok=True)
        lines = []
        for lsec, keys in self.sections.items():
            lines.append(f"[{self._names.get(lsec, lsec)}]")
            for lkey, val in keys.items():
                name = self._keynames.get((lsec, lkey), lkey)
                if val != val.strip() or val.startswith('"') or "\n" in val:
                    val = f'"{val}"'
                lines.append(f"{name}={val}")
            lines.append("")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))


def blank(value):
    """AHK Blank(): empty or None."""
    return value is None or str(value) == ""


def setting(ini, section, key, default):
    check = ini.get(section, key)
    return check if not blank(check) else default


def tracker_ini():
    return Ini(INI_DIR / "leveling tracker.ini")


def guide_ini(profile=""):
    return Ini(INI_DIR / f"leveling guide{profile}.ini")


def config_ini():
    return Ini(INI_DIR / "config.ini")
