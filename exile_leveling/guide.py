"""Port der Guide-Engine aus modules/leveling tracker.ahk (PoE1-Pfad):

  Leveltracker_Load()          -> GuideEngine.load()
  Leveltracker("condition", i) -> GuideEngine.condition1(i)   (1-basiert wie AHK)
  Leveltracker_Progress()      -> GuideEngine.refresh()
  Leveltracker("+"/"-")        -> advance()/back(), fast_forward(), back_hold()
  Leveltracker_Experience()    -> experience()
  Leveltracker_Timer()         -> Timer.tick()
  Log_Loop (leveling-Teil)     -> on_log_events()
"""

import copy
import csv
import json
import os
import re
import time
from pathlib import Path

from . import config, lang
from .logwatch import LogState

HIDE_AREAS = re.compile(r"labyrinth_|g3_10$|sanctum_", re.I)


def page_lines(page):
    """AHK: (val.condition ? val.lines : val)"""
    if isinstance(page, dict):
        return page.get("lines", [])
    return page


def has_val_partial(array, needle):
    """LLK_HasVal(array, needle, 1): Index (1-basiert) des ersten Elements,
    das needle enthält (case-insensitiv), sonst 0."""
    needle = needle.lower()
    for i, val in enumerate(array, start=1):
        if isinstance(val, str) and needle in val.lower():
            return i
    return 0


def string_remove(text, parts):
    for part in parts:
        text = re.sub(re.escape(part), "", text, flags=re.I)
    return text


LILLY_REGEX = "(" + "|".join(
    q.replace(" ", ".") for q in (lang.QUEST_MERCY, lang.QUEST_FIXTURE, lang.QUEST_FALLEN)) + ")"


class Timer:
    """Port von Leveltracker_Timer(): Act-Splits, Pause, CSV-Export."""

    def __init__(self, settings, log):
        self.settings = settings
        self.log = log
        self.name = settings.run_name
        self.current_split = settings.run_time
        self.current_split0 = self.current_split
        self.current_act = 1
        self.total_time = 0
        self.pause = -1  # -1 manuell pausiert / frisch, 0 läuft, 1 auto-pausiert
        for i in range(1, 11):
            self.current_act = i
            if i not in settings.run_acts:
                break
            self.total_time += settings.run_acts[i]

    def _run_section(self):
        return "current run" + self.settings.profile

    def toggle_pause(self):
        """Linksklick auf Timer (Leveltracker_Timer("pause"))."""
        if self.current_act == 11:
            return "run is over"
        if self.settings.pausetimer and "hideout" in self.log.areaID.lower():
            return "auto-paused in hideout"
        msg = None
        if "," not in self.name and re.match(r"(?i)^(1_1_1|1_1_town)$", self.log.areaID or ""):
            self.name = time.strftime("%x, %X")
            config.tracker_ini().set(self._run_section(), "name", self.name, quote=True)
            msg = "new run started"
        self.pause = -1 if not self.pause else 0
        return msg or ("timer paused" if self.pause else "timer resumed")

    def can_reset(self):
        if not re.match(r"(?i)^(1_1_1|1_1_town)$", self.log.areaID or ""):
            return "reset only possible in twilight strand/town"
        if self.pause == 0:
            return "pause the timer first"
        return None

    def reset(self):
        ini = config.tracker_ini()
        ini.set(self._run_section(), "name", "")
        ini.set(self._run_section(), "time", 0)
        for i in range(1, 11):
            ini.set(self._run_section(), f"act {i}", "")
        self.name, self.current_split, self.current_split0 = "", 0, 0
        self.current_act, self.total_time, self.pause = 1, 0, -1

    def tick(self, db, overlay_exists=True):
        """1x pro Sekunde. Rückgabe True, wenn ein Act-Wechsel stattfand."""
        if not self.settings.timer:
            return False
        area = self.log.areaID or ""
        if (overlay_exists and self.pause == 1 and self.current_act != 11
                and (db.act_of_area(area) or "labyrinth" in area.lower())):
            self.pause = 0  # Hideout verlassen -> weiterlaufen (wenn nicht manuell pausiert)
        if not (overlay_exists and self.pause == 0):
            return False

        act_changed = False
        self.current_split += 0 if self.current_act == 11 else 1
        self.pause = 1 if (self.settings.pausetimer and "hideout" in area.lower()) \
            or self.current_act == 11 else 0
        if self.log.act and self.current_act + 1 == self.log.act:
            ini = config.tracker_ini()
            ini.set(self._run_section(), f"act {self.current_act}", self.current_split)
            if "," in self.name:
                self._write_csv()
            self.total_time += self.current_split
            self.current_act += 1
            if self.current_act != 11:
                self.current_split = 0
            ini.set(self._run_section(), "time", self.current_split)
            act_changed = True
        elif (self.current_split and self.current_split % 60 == 0
              and self.current_split != self.current_split0):
            self.current_split0 = self.current_split
            config.tracker_ini().set(self._run_section(), "time", self.current_split)
        return act_changed

    def _write_csv(self):
        os.makedirs("exports", exist_ok=True)
        path = Path("exports/campaign runs.csv")
        new = not path.exists()
        rows = path.read_text(encoding="utf-8") if not new else ""
        with open(path, "a", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            if new:
                f.write('"date, time",act 1,act 2,act 3,act 4,act 5,act 6,act 7,act 8,act 9,act 10')
            split = format_seconds(self.current_split) + ".00"
            if self.name in rows:
                f.write(f',"{split}"')
            else:
                f.write(f'\n"{self.name}","{split}"')

    def display(self):
        total = self.total_time + (0 if self.current_act == 11 else self.current_split)
        act = 10 if self.current_act == 11 else self.current_act
        return (format_seconds(total), lang.ACTS_DICT.get(act, ""),
                format_seconds(self.current_split))


def write_default_guide(profile=""):
    """Default-Guide (gebündelt) in die Guide-INI schreiben (Editor "load default")."""
    from .db import DATA_DIR
    with open(DATA_DIR / "[leveltracker] default guide.json", encoding="utf-8") as f:
        default = json.load(f)
    ini = config.guide_ini(profile)
    ini.delete("guide")
    for i, act_pages in enumerate(default, start=1):
        ini.set("guide", f"act{i}", json.dumps(act_pages), quote=True)
    ini.set("info", "custom", 0)
    ini.set("progress", "pages", 0)


def import_guide_json(pages_by_act, profile=""):
    """Leveltracker_Import(): Guide-JSON (10 Akte) in die INI schreiben."""
    ini = config.guide_ini(profile)
    ini.delete("guide")
    for i in range(1, 11):
        act_pages = pages_by_act[i - 1] if i - 1 < len(pages_by_act) else []
        ini.set("guide", f"act{i}", json.dumps(act_pages), quote=True)
    ini.set("info", "custom", 1)
    ini.set("progress", "pages", 0)


def format_seconds(secs, hours_always=True):
    secs = int(secs)
    h, m, s = secs // 3600, (secs % 3600) // 60, secs % 60
    return f"{h}:{m:02d}:{s:02d}"


class GuideEngine:
    def __init__(self, db, settings):
        self.db = db
        self.settings = settings
        self.log = LogState()
        self.timer = Timer(settings, self.log)
        self.progress = 0          # Anzahl abgeschlossener Seiten (wie guide.progress)
        self.import_ = []          # alle Seiten, aktweise flach (guide.import)
        self.group1 = []           # Zeilen der aktuellen Seite (guide.group1)
        self.target_area = ""      # guide.target_area
        self.gems = []             # guide.gems (verbleibende Belohnungs-/Kauf-Gems)
        self.gems_initial = []     # guide.gems_initial
        self.gem_list = []         # guide.gemList (aktuelle Kaufliste der Seite)
        self.item_list = []        # guide.itemList
        self.search_strings = []   # vars.leveltracker.string (Vendor-Regexe)
        self.last_manual = 0.0     # vars.leveltracker.last_manual (Sekunden)
        self.fast = False
        self.overlay_visible = True
        self.on_redraw = lambda: None      # UI-Hook
        self.on_message = lambda msg, color="yellow": None
        self.on_hide = lambda: None

    # ------------------------------------------------------------------
    # Leveltracker("condition", index) — index 1-basiert wie im Original
    def condition1(self, index1):
        if index1 < 1 or index1 > len(self.import_):
            return True  # out of range -> AHK: leere condition -> 1
        page = self.import_[index1 - 1]
        condition = page.get("condition") if isinstance(page, dict) else None
        if not condition:
            return True
        ctype, cval = condition[0], condition[1]
        if ctype == "league-start":
            return (cval == "yes") == bool(self.settings.info["leaguestart"])
        if ctype == "bandit":
            vals = cval if isinstance(cval, list) else [cval]
            return self.settings.info["bandit"] in vals
        return False

    # ------------------------------------------------------------------
    # Leveltracker_Load()
    def load(self, profile=None):
        current_profile = self.settings.profile
        profile_eff = profile if profile is not None else current_profile
        gems_db = self.db.gems
        cls = str(self.settings.pob_class()).lower()
        ini = config.guide_ini(profile_eff)
        leaguestart = self.settings.info["leaguestart"]

        if profile is None:
            check = ini.get("progress", "pages")
            self.progress = int(check) if not config.blank(check) else 0

        self.import_ = []
        for i in range(1, 11):
            raw = ini.get("guide", f"act{i}")
            if raw:
                try:
                    self.import_.extend(json.loads(raw))
                except ValueError:
                    pass
        self.import_ = copy.deepcopy(self.import_)

        # ---- Gem-Listen aus PoB (alphabetische Iteration wie AHK-Objekte) ----
        gems_all = {}
        self.gems = ["quicksilver flask"] if leaguestart else []
        starter = self.settings.starter_gems()
        for skillset in self.settings.pob.get("gems", []) or []:
            for group in skillset.get("groups", []):
                for v_gem in group.get("gems", []):
                    if any(w in v_gem.lower() for w in ("empower", "enhance", "enlighten")):
                        continue
                    if v_gem.replace(" |–", "").lower() in [s.lower() for s in starter]:
                        continue
                    gem_name = string_remove(v_gem, [" |–", "vaal ", "awakened "])
                    if "|" in v_gem and "support" not in v_gem:
                        gem_name += " support"
                    gems_all[gem_name] = 1

        reward_gems, vendor_gems = {}, {}
        for key in sorted(gems_all):
            exclusive_reward = 0
            gem_obj = gems_db.get(key) or {}
            for k_quest, o_quest in sorted((gem_obj.get("quests") or {}).items()):
                if (self.db.quests.get(k_quest, {}).get("npc")
                        and cls in [c.lower() for c in o_quest.get("quest", [])]
                        and o_quest.get("vendor")
                        and cls not in [c.lower() for c in o_quest["vendor"]]):
                    exclusive_reward += 1
            (reward_gems if exclusive_reward else vendor_gems)[key] = 1
        self.gems += sorted(reward_gems) + sorted(vendor_gems)
        self.gems_initial = list(self.gems)

        vendors = self.settings.pob.get("vendors") or {}
        remove, array_offset = [], 0
        skipped_quests = {}  # act -> npc -> [quest_underscored]
        lilly_re = re.compile("lilly.*" + LILLY_REGEX.replace(" ", "."), re.I)
        gems_setting = self.settings.info["gems"]
        gems_all_setting = self.settings.info["gems_all"]

        act = None  # persistiert wie im AHK-Funktionsscope
        for i_page, a_page in enumerate(self.import_):
            if not self.condition1(i_page + 1):
                continue
            if not has_val_partial(page_lines(a_page), ": <"):
                continue

            new_group, quests_page = [], {}
            reward_available, vendor_available = {}, {}
            quest_check = 0
            for line in page_lines(a_page):
                if "<" not in line:
                    new_group.append(line)
                    continue
                if (leaguestart and lang.FORMAT_TWINK in line) or \
                        (not leaguestart and lang.FORMAT_LEAGUE in line):
                    continue
                quests_line = []
                for m in re.finditer(r"<([^>]*)>", line):
                    quest = m.group(1).replace("_", " ")
                    quests_line.append(quest)
                    quests_page[quest] = 1
                if "quest-check" in line:
                    quest_check = 1
                    continue
                new_group.append(line)
                if gems_setting and not lilly_re.search(line):
                    for quest in quests_line:
                        for index, gem in enumerate(self.gems):
                            if not gem:
                                continue
                            o_quest = (gems_db.get(gem) or {}).get("quests", {}).get(quest)
                            if not o_quest or "quest" not in o_quest:
                                continue
                            qlist = o_quest.get("quest") or []
                            if qlist and cls not in [c.lower() for c in qlist]:
                                continue
                            gem_check = vendors.get(gem)
                            if not config.blank(gem_check) and \
                                    gem_check != self.db.quests.get(quest, {}).get("act"):
                                continue
                            gem_obj = gems_db.get(gem) or {}
                            gem_name = gem_obj.get("name") or gem
                            attr = gem_obj.get("attribute")
                            color = f"(color:{lang.STAT_COLORS[attr - 1]})" if attr else ""
                            new_group.append(
                                "(hint)__ " + lang.GEMREWARD + " " + color +
                                gem_name.replace(" support", "").replace(" ", "_"))
                            self.gems[index] = ""
                            reward_available[quest] = 1
                            if gem == "quicksilver flask":
                                continue      # weitere Belohnung derselben Quest erlaubt
                            break             # AHK "Continue 2": nächste Quest
                        else:
                            continue
                        continue

            # ---- Vendor-Gems ("buy gem: X" einfügen) ----
            if quests_page and gems_setting:
                stop_page = False
                for index, gem in enumerate(self.gems):
                    if not gem or stop_page:
                        continue
                    for k_quest, o_quest in sorted(
                            ((gems_db.get(gem) or {}).get("quests") or {}).items()):
                        if k_quest not in quests_page:
                            continue
                        vendor = o_quest.get("vendor")
                        if not (isinstance(vendor, list) and
                                (not vendor or cls in [c.lower() for c in vendor])):
                            continue
                        gem_check = vendors.get(gem)
                        if not config.blank(gem_check) and \
                                gem_check != self.db.quests.get(k_quest, {}).get("act"):
                            continue
                        vendor_available[k_quest] = 1
                        next_page = self.import_[i_page + 1] if i_page + 1 < len(self.import_) else None
                        cond_a = a_page.get("condition") if isinstance(a_page, dict) else None
                        cond_b = next_page.get("condition") if isinstance(next_page, dict) else None
                        if (quest_check and next_page is not None
                                and json.dumps(cond_a) == json.dumps(cond_b)
                                and has_val_partial(page_lines(next_page), "quest-check")):
                            stop_page = True  # AHK "Break 2"
                            break
                        self.gems[index] = ""
                        quest_idx = [i for i, l in enumerate(new_group) if ": <" in l.lower()]
                        last_quest_line = (max(quest_idx) + 1) if quest_idx else 0
                        while last_quest_line < len(new_group) and \
                                re.search(r"\(hint\)|\(img:quest\)", new_group[last_quest_line], re.I):
                            last_quest_line += 1
                        new_group.insert(last_quest_line, "buy gem: " + gem)
                        break  # AHK "Continue 2": nächster Gem
            self.gems = [g for g in self.gems if g]

            # ---- Übrig gebliebene Quests: entfernen oder als (img:skip) markieren ----
            for index in range(len(new_group) - 1, -1, -1):
                line = new_group[index]
                quest_count = line.count("<")
                no_reward_count = 0
                npc_check = re.search(re.escape(lang.GLOBAL_COLON) + ".{0,1}<", line, re.I)
                if npc_check:
                    npc = line[:npc_check.start()]
                    if lang.QUEST_LILLY in npc and \
                            lang.QUEST_BREAKING.replace(" ", "_") in line:
                        npc = lang.QUEST_TARKLEIGH
                else:
                    npc = ""

                for quest, o_quest in sorted(self.db.quests.items()):
                    if quest.replace(" ", "_") not in line:
                        continue
                    act = o_quest.get("act")
                    if quest not in reward_available:
                        if not (lang.QUEST_LILLY + lang.GLOBAL_COLON in line and
                                (leaguestart and lang.QUEST_FALLEN.replace(" ", "_") in line
                                 or vendor_available)):
                            no_reward_count += 1
                        if not (lang.QUEST_LILLY + lang.GLOBAL_COLON in line and
                                re.search(LILLY_REGEX.replace(" ", "."), quest, re.I)):
                            skipped_quests.setdefault(act, {}).setdefault(npc, [])
                            skipped_quests[act][npc].append(quest.replace(" ", "_"))

                lilly_check = line.find(" || " + lang.QUEST_LILLY + lang.GLOBAL_COLON)
                if lilly_check >= 0:
                    new_group[index] = line = line[:lilly_check]

                if quest_count and no_reward_count == quest_count:
                    if not gems_all_setting or (lilly_check >= 0 and gems_all_setting):
                        new_group.pop(index)
                elif (lang.QUEST_LILLY + lang.GLOBAL_COLON + " <" not in line and npc
                      and skipped_quests.get(act, {}).get(npc)):
                    new_line = ""
                    for quest in skipped_quests[act][npc]:
                        if quest in line:
                            line = line.replace("<" + quest + ">", "(img:skip)")
                        else:
                            new_line += ("" if not new_line else ", ") + "(img:skip)"
                    new_group[index] = line.replace(": ", ": " + new_line + ", ") \
                        if new_line else line
                    skipped_quests[act].pop(npc, None)

            if quest_check and not (reward_available or vendor_available):
                remove.append(i_page)

            if isinstance(a_page, dict) and a_page.get("condition"):
                self.import_[i_page]["lines"] = list(new_group)
            else:
                self.import_[i_page] = list(new_group)

        for page_idx in remove:
            self.import_.pop(page_idx - array_offset)
            array_offset += 1

    # ------------------------------------------------------------------
    # Leveltracker_Progress()
    def refresh(self, force_show=False):
        if not self.log.act:
            self.log.act = self.db.act_of_area(self.log.areaID)
        while not self.condition1(self.progress + 1):
            self.progress += 1
        if self.progress >= len(self.import_):
            self.progress = max(len(self.import_) - 1, 0)
        page = self.import_[self.progress] if self.import_ else []
        self.group1 = list(page_lines(page))
        for i, val in enumerate(self.group1):
            check = val.find(" ;")
            if check >= 0:
                self.group1[i] = val[:check]

        leaguestart = self.settings.info["leaguestart"]
        self.target_area = ""
        for val in self.group1:
            if (leaguestart and lang.FORMAT_TWINK in val) or \
                    (not leaguestart and lang.FORMAT_LEAGUE in val):
                continue
            if "areaid" in val and "(hint)_" not in val:
                for tok in val.split(" "):
                    if "areaid" in tok:
                        self.target_area = tok.replace("areaid", "")
        if not self.fast:
            self.on_redraw()

    def _write_progress(self):
        config.guide_ini(self.settings.profile).set("progress", "pages", self.progress)

    # ------------------------------------------------------------------
    # Leveltracker("+") — ein Schritt vor
    def advance(self):
        progress_check = self.progress + 1
        while not self.condition1(progress_check + 1):
            progress_check += 1
        at_end = progress_check == len(self.import_)
        if not at_end and self.group1 and self.import_:
            last_page = page_lines(self.import_[-1])
            if last_page and self.group1[-1] == last_page[-1]:
                at_end = True
        if at_end:
            self.on_message(lang.ENDREACHED)
            return False
        self.progress += 1
        while not self.condition1(self.progress + 1) and \
                self.progress + 1 != len(self.import_):
            self.progress += 1
        self.refresh(True)
        self._write_progress()
        self.last_manual = time.monotonic()
        return True

    # Leveltracker("+") gehalten — Fast-Forward zur aktuellen Zone
    def fast_forward(self):
        area = self.log.areaID
        area_check = area in self.db.areaIDs
        leaguestart = self.settings.info["leaguestart"]
        if area_check:
            area_check = False
            target_area = None  # persistiert über Seiten (wie im Original)
            for index, val in enumerate(self.import_, start=1):
                if index <= self.progress or not self.condition1(index):
                    continue
                for line in page_lines(val):
                    if (leaguestart and lang.FORMAT_TWINK in line) or \
                            (not leaguestart and lang.FORMAT_LEAGUE in line):
                        continue
                    for tok in line.split(" "):
                        if "areaid" in tok:
                            target_area = tok.replace("areaid", "")
                if target_area == area:
                    area_check = True
                    break
        if not area_check:
            self.on_message(lang.FASTFORWARDERROR, "red")
            return False
        self.fast = True
        for _ in range(1000):
            self.progress += 1
            while not self.condition1(self.progress + 1) and \
                    self.progress + 1 != len(self.import_):
                self.progress += 1
            self.refresh(True)
            if has_val_partial(self.group1, "an_end_to_hunger") or \
                    has_val_partial(self.group1, lang.MS_LEVELING_TRACKER) or \
                    self.target_area == area:
                break
        self._write_progress()
        self.fast = False
        # Original: Schonfrist absichtlich aufheben
        self.last_manual = time.monotonic() - 30.0
        self.refresh(True)
        return True

    # Leveltracker("-") — ein Schritt zurück
    def back(self):
        if not self.progress:
            self.on_message(lang.ENDREACHED)
            return False
        while not self.condition1(self.progress) and self.progress:
            self.progress -= 1
        self.progress = max(self.progress - 1, 0)
        self._write_progress()
        if not self.progress and not self.condition1(1):
            self.on_message(lang.ENDREACHED)
        else:
            self.refresh(True)
        self.last_manual = time.monotonic()
        return True

    # Leveltracker("-") gehalten — Progress-Reset (Leveltracker_ProgressReset)
    def back_hold(self):
        config.guide_ini(self.settings.profile).set("progress", "pages", 0)
        if not self.settings.info["custom"]:
            write_default_guide(self.settings.profile)
        self.progress = 0
        self.load()
        self.refresh(True)

    # ------------------------------------------------------------------
    # Log_Loop (leveling-relevanter Teil)
    def on_log_events(self, ev):
        level0 = self.log.level
        redraw = False
        for field in ("areaID", "areaseed", "arealevel", "act", "level",
                      "character_class", "date_time"):
            val = getattr(ev, field)
            if val is not None and val != "":
                setattr(self.log, field, val)
        if ev.areaID:
            self.log.areaname = ""  # Desync-Schutz wie im Original

        if (ev.level is not None and level0 != ev.level) or \
                (ev.areaID and ev.areaID != self.target_area):
            if not HIDE_AREAS.search(self.log.areaID or "") and \
                    not has_val_partial(self.group1, lang.MS_LEVELING_TRACKER):
                redraw = True

        if ev.areaID and re.search(r"labyrinth_|sanctum_|g3_10$", ev.areaID, re.I):
            self.on_hide()

        if redraw:
            self.refresh()

        # Auto-Advance beim Betreten der Zielzone (2s Schonfrist nach manuellem Blättern)
        if (time.monotonic() >= self.last_manual + 2.0 and self.log.areaID and
                self.log.areaID == self.target_area and not self.fast):
            self.target_area = ""
            self.advance()

    # ------------------------------------------------------------------
    # Leveltracker_Experience()
    def experience(self, arealevel=None, safe=0, feature=""):
        if not self.log.level:
            return ""
        level = self.log.level
        arealevel = arealevel if arealevel else self.log.arealevel
        penalty_map = {95: 1.069518717, 96: 1.129943503, 97: 1.2300123,
                       98: 1.393728223, 99: 1.666666667}
        if level > 94:
            exp_penalty = (1 / (1 + 0.1 * (level - 94))) * \
                (1 / penalty_map.get(level, 1))
        else:
            exp_penalty = 1

        hideout = False
        if arealevel > 70:
            arealevel = (-0.03) * arealevel ** 2 + 5.17 * arealevel - 144.9
        if feature != "horizon" and ("_town" in (self.log.areaID or "") or
                                     (self.log.areaID or "").lower().startswith("hideout")):
            arealevel, hideout = level, True

        safezone = int(3 + level / 16)
        safezone_min, safezone_max = level - safezone, level + safezone
        if safezone_min <= arealevel <= safezone_max:
            safezone_diff = 0
        else:
            safezone_diff = arealevel - (level + safezone * (1 if arealevel > level else -1))
        effective_difference = max(abs(level - arealevel) - safezone, 0) ** 2.5
        exp_multi = ((level + 5) / (level + 5 + effective_difference)) ** 1.5
        exp_multi = max(exp_multi * exp_penalty, 0.01)
        text = (str(round(exp_multi * 100)) if (safe or exp_multi == 1)
                else f"{exp_multi * 100:0.1f}") + "%"
        if hideout:
            text = "100%"
        if safe:
            if safezone_diff:
                sign = "+" if safezone_diff > 0 else ""
                text += f" ({sign}{round(safezone_diff)})"
            else:
                text += f" {max(safezone_min, 1)} | {round(arealevel)} | {safezone_max}"
        return text

    # ------------------------------------------------------------------
    # Leveltracker_Strings(): Vendor-Suchstring-Regexe für Kauf-Listen
    def build_strings(self):
        strings, string = [], ""
        for val in self.item_list:
            piece = val.replace(" ", r"\s")
            if len(string + "|" + piece) > 246:
                strings.append(string)
                string = piece
            else:
                string += ("" if not string else "|") + piece
        if string:
            strings.append(string)
        self.search_strings = [f"^({s})$" for s in strings]

        strings_all = [[{}, {}], [{}, {}], [{}, {}], [{}, {}]]
        for val in self.gem_list:
            attr = (self.db.gems.get(val) or {}).get("attribute") or 4
            gtype = 2 if " support" in val else 1
            strings_all[attr - 1][gtype - 1][val] = 1
        regex = ""
        for v_attr in strings_all:
            for v_type in v_attr:
                for gem in v_type:
                    gem_regex = gem.replace(" support", ".*t").replace(" ", ".")
                    if len(regex + "|" + gem_regex) > 246:
                        self.search_strings.append(f"^({regex})$")
                        regex = ""
                    regex += ("" if not regex else "|") + gem_regex
        if regex:
            self.search_strings.append(f"^({regex})$")
