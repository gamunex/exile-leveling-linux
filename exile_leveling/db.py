"""Port von DB_Load("leveltracker") aus modules/_functions.ahk (PoE1-Pfad)."""

import json
from pathlib import Path

from . import lang

DATA_DIR = Path(__file__).parent / "data"
IMG_DIR = Path(__file__).parent / "img"


class LevelTrackerDB:
    def __init__(self):
        with open(DATA_DIR / "[leveltracker] areas.json", encoding="utf-8") as f:
            self.areas = json.load(f)  # Liste (11 Akte) von Listen von Area-Objekten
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

        # "fallen from grace" wird jedem Gem als Vendor-Quest angehängt (Lilly)
        for gem, obj in self.gems.items():
            if gem.startswith("_") or any(w in gem for w in ("flask", "quest", "comment")):
                continue
            if isinstance(obj, dict):
                obj.setdefault("quests", {})[lang.QUEST_FALLEN] = {"vendor": []}

        # arealvls: id -> Monsterlevel
        self.arealvls = {}
        for act_areas in self.areas:
            for area in act_areas:
                if area.get("lvl"):
                    self.arealvls[area["id"]] = area["lvl"]

    def act_of_area(self, area_id):
        """LLK_HasVal(areas, areaID,,,,1): Akt-Index (1-basiert) der Zone, sonst 0."""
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
        """Leveltracker_PobSkilltree("init <version>"): Tree-JSON laden (lokal gebündelt)."""
        if version in self.trees:
            return self.trees[version]
        if version not in self.trees_supported:
            return None
        path = DATA_DIR / f"[leveltracker] tree {version}.json"
        if not path.exists():
            return None
        with open(path, encoding="utf-8") as f:
            tree = json.load(f)
        # AHK entfernt Index 0 aus orbitradii/skillsperorbit (0-basiert -> 1-basiert);
        # in Python behalten wir 0-basierte Listen und indizieren direkt mit orbit.
        self.trees[version] = tree
        return tree
