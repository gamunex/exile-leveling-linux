"""Port of DB_Load("leveltracker") from modules/_functions.ahk (PoE1 path)."""

import json
from pathlib import Path

from . import lang

DATA_DIR = Path(__file__).parent / "data"
IMG_DIR = Path(__file__).parent / "img"


class LevelTrackerDB:
    def __init__(self):
        with open(DATA_DIR / "[leveltracker] areas.json", encoding="utf-8") as f:
            self.areas = json.load(f)  # list (11 acts) of lists of area objects
        with open(DATA_DIR / "[leveltracker] gems.json", encoding="utf-8") as f:
            self.gems = json.load(f)

        self.trees_supported = ["3_28", "3_28_alternate"]
        self.trees = {}

        self.renamed_gems = self.gems.pop("renamed", {}) or {}
        self.quests = self.gems.get("_quests", {})  # quest -> {act, npc}

        # areaIDs: id -> {name, mapname?, craft?}
        self.areaIDs = {}
        for act_areas in self.areas:
            for area in act_areas:
                entry = {"name": area["name"]}
                if area.get("map_name"):
                    entry["mapname"] = area["map_name"]
                if area.get("crafting_recipe"):
                    entry["craft"] = area["crafting_recipe"]
                self.areaIDs[area["id"]] = entry

        # "fallen from grace" is appended to every gem as a vendor quest (Lilly)
        for gem, obj in self.gems.items():
            if gem.startswith("_") or any(w in gem for w in ("flask", "quest", "comment")):
                continue
            if isinstance(obj, dict):
                obj.setdefault("quests", {})[lang.QUEST_FALLEN] = {"vendor": []}

        # arealvls: id -> monster level
        self.arealvls = {}
        for act_areas in self.areas:
            for area in act_areas:
                if area.get("lvl"):
                    self.arealvls[area["id"]] = area["lvl"]

    def act_of_area(self, area_id):
        """LLK_HasVal(areas, areaID,,,,1): act index (1-based) of the zone, else 0."""
        if not area_id:
            return 0
        for i, act_areas in enumerate(self.areas, start=1):
            for area in act_areas:
                if area["id"].lower() == str(area_id).lower():
                    return i
        return 0

    def gem(self, name):
        obj = self.gems.get(name)
        return obj if isinstance(obj, dict) else None

    def load_tree(self, version):
        """Leveltracker_PobSkilltree("init <version>"): load tree JSON (bundled locally)."""
        if version in self.trees:
            return self.trees[version]
        if version not in self.trees_supported:
            return None
        path = DATA_DIR / f"[leveltracker] tree {version}.json"
        if not path.exists():
            return None
        with open(path, encoding="utf-8") as f:
            tree = json.load(f)
        # AHK removes index 0 from orbitradii/skillsperorbit (0-based -> 1-based);
        # in Python we keep 0-based lists and index directly with orbit.
        self.trees[version] = tree
        return tree
