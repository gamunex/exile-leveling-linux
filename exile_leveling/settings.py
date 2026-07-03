"""Port von Init_leveltracker() (Settings + Guide-Info + PoB-Daten aus INIs)."""

import json

from . import config, lang


class Settings:
    def __init__(self):
        self.load()

    def load(self):
        ini = config.tracker_ini()
        cfg = config.config_ini()
        s = ini.section("settings")

        def get(key, default):
            v = s.get(key.lower(), "")
            return v if not config.blank(v) else default

        self.character = cfg.get("settings", "active character")
        self.profile = get("profile", "")

        self.timer = int(get("enable timer", 0))
        self.pausetimer = int(get("hideout pause", 0))
        self.fade = int(get("enable fading", 0))
        self.fadetime = int(get("fade-time", 5000))
        self.fade_hover = int(get("show on hover", 1))
        self.recommend = int(get("enable level recommendations", 0))
        self.autotrack = int(get("autotrack", 0))
        self.fSize = int(get("font-size", 11))
        self.trans = min(int(get("transparency", 5)), 5)
        self.xCoord = get("x-coordinate", "")
        self.yCoord = get("y-coordinate", "")

        # aktuelle Run-Zeiten ("current run<profile>")
        run = config.tracker_ini().section("current run" + self.profile)
        self.run_name = run.get("name", "")
        self.run_time = int(run.get("time") or 0)
        self.run_acts = {}
        for i in range(1, 11):
            v = run.get(f"act {i}", "")
            if not config.blank(v):
                self.run_acts[i] = int(v)

        # Guide-Info + PoB (leveling guide<profile>.ini)
        gini = config.guide_ini(self.profile)
        info = gini.section("info")
        self.info = {
            "custom": int(info.get("custom") or 0),
            "leaguestart": int(info.get("leaguestart") or 0),
            "bandit": (info.get("bandit") or "none"),
            "optionals": int(info.get("optionals") or 0),
            "name": info.get("name", ""),
            "character": info.get("character", ""),
        }
        if self.info["bandit"] == "eramir":
            self.info["bandit"] = "none"
        # league-start erzwingt Gem-Hinweise
        self.info["gems"] = 1 if self.info["leaguestart"] else int(
            info.get("gems") if not config.blank(info.get("gems", "")) else 1)
        self.info["gems_all"] = int(info.get("gems_all") or 0)

        self.pob = {}
        for category in ["class", "ascendancies", "bandit", "gems", "trees",
                         "active tree", "vendors"]:
            string = gini.get("pob", category)
            if string:
                if string[0] + string[-1] in ("{}", "[]"):
                    try:
                        self.pob[category] = json.loads(string)
                    except ValueError:
                        pass
                else:
                    self.pob[category] = string
        if self.pob and "active tree" not in self.pob:
            self.pob["active tree"] = 1

        # Geartracker-Listen (nur Anzeige der Gems fürs Einkaufen)
        self.gear = sorted(
            list(gini.section_keys("Tracker - Gear")) +
            list(gini.section_keys("Tracker - Gems")))

    # ---- Schreiben ----
    def save_setting(self, key, value):
        ini = config.tracker_ini()
        ini.set("settings", key, value)

    def save_position(self, x, y):
        self.xCoord, self.yCoord = x, y
        ini = config.tracker_ini()
        ini.set("settings", "x-coordinate", x)
        ini.set("settings", "y-coordinate", y)

    def save_info(self, key, value):
        self.info[key] = value
        gini = config.guide_ini(self.profile)
        gini.set("info", key, value)

    def pob_class(self):
        return self.pob.get("class", "")

    def starter_gems(self):
        return lang.STARTER_GEMS.get(str(self.pob_class()).lower(), [])
