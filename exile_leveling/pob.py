"""Port von Leveltracker_PobImport(): PoB-Export-Code -> Guide-Daten.

Dekodiert den Path-of-Building-Code (Base64 + zlib), extrahiert Klasse,
Aszendenzen, Bandit, Skillsets (Gem-Gruppen) und Skilltrees (inkl.
Masteries) und schreibt sie in die Guide-INI — exakt wie das Original.
"""

import base64
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
import zlib

from . import config, lang

CLASSES = {
    "scion": ["ascendant", "reliquarian"],
    "marauder": ["juggernaut", "berserker", "chieftain"],
    "ranger": ["warden", "deadeye", "pathfinder"],
    "witch": ["occultist", "elementalist", "necromancer"],
    "duelist": ["slayer", "gladiator", "champion"],
    "templar": ["inquisitor", "hierophant", "guardian"],
    "shadow": ["assassin", "trickster", "saboteur"],
}


def decode_pob_code(code):
    code = code.strip()
    data = base64.b64decode(code.replace("-", "+").replace("_", "/") + "===")
    return zlib.decompress(data).decode("utf-8")


def fetch_pobbin(url):
    url = url.strip().rstrip("/")
    if not url.startswith("http"):
        url = "https://" + url
    with urllib.request.urlopen(url + "/raw", timeout=10) as r:
        return r.read().decode("utf-8").strip()


def _remove_pob_tags(string):
    """Leveltracker_PobRemoveTags(): ^x-Farbcodes und &…;-Entities entfernen."""
    string = re.sub(r"\^x[0-9a-fA-F]{6}", "", string)
    string = re.sub(r"\^\d", "", string)
    string = re.sub(r"&[^;]{0,5};", "", string)
    return string


def import_pob(xml_text, profile, db, leaguestart=False):
    """Gibt das PoB-Objekt zurück und schreibt es in die INIs (wie das Original)."""
    root = ET.fromstring(xml_text)
    if root.tag != "PathOfBuilding":
        return None

    build = root.find("Build")
    cls = (build.get("className") or "").lower() if build is not None else ""
    bandit = (build.get("bandit") or "").lower() if build is not None else ""

    gems_db = db.gems
    ascendancies, trees0 = [], []
    tree_el = root.find("Tree")
    for spec in (tree_el.findall("Spec") if tree_el is not None else []):
        asc_id = spec.get("ascendClassId")
        if asc_id and asc_id.isdigit() and int(asc_id) > 0:
            try:
                name = CLASSES[cls][int(asc_id) - 1]
                if name not in ascendancies:
                    ascendancies.append(name)
            except (KeyError, IndexError):
                pass

        version = (spec.get("treeVersion") or "").lower()
        nodes_attr = spec.get("nodes") or ""
        if nodes_attr:
            nodes = nodes_attr.split(",")
        else:
            url_el = spec.find("URL")  # ältere PoB-Versionen: nur URL, überspringen
            nodes = []
            _ = url_el
        if not version or version not in db.trees_supported:
            continue
        tree_db = db.load_tree(version)
        if not tree_db:
            continue

        # Filler-Trees ohne allozierte Nicht-Start-Nodes überspringen
        count = 0
        for node in nodes:
            obj = tree_db["nodes"].get(node)
            if not isinstance(obj, dict):
                continue
            if not (obj.get("ascendancyname") or
                    not config.blank(obj.get("classstartindex", ""))):
                count += 1
        if not count:
            continue

        title = spec.get("title") or "untitled tree"
        title = _remove_pob_tags(title).lower()

        masteries = {}
        m_attr = spec.get("masteryEffects") or ""
        for m in re.finditer(r"\{(\d+),(\d+)\}", m_attr):
            masteries[m.group(1)] = m.group(2)
        trees0.append({"title": title, "nodes": nodes,
                       "masteries": masteries, "version": version})

    if not ascendancies:
        ascendancies = ["none"]

    trees = trees0
    if trees0 and len(trees0[0]["nodes"]) > len(trees0[-1]["nodes"]):
        trees = list(reversed(trees0))

    # ---- Skillsets / Gem-Gruppen ----
    skills_el = root.find("Skills")
    skillsets = (skills_el.findall("SkillSet") if skills_el is not None else [])
    if not skillsets and skills_el is not None:
        skillsets = [skills_el]

    skillsets_final = []
    geartracker_gems = {}
    searchstrings_gems = [[{}, {}], [{}, {}], [{}, {}], [{}, {}]]
    starter = lang.STARTER_GEMS.get(cls, [])
    for skillset in skillsets:
        title = skillset.get("title")
        title = _remove_pob_tags(title).lower() if title else "default"
        groups = []
        for skill in skillset.iter("Skill"):
            group = {"label": "", "gems": []}
            if skill.get("label"):
                group["label"] = _remove_pob_tags(skill.get("label")).lower()
            for gem_el in skill.findall("Gem"):
                name = (gem_el.get("nameSpec") or "").lower()
                if not name:
                    continue
                support = "/supportgem" in (gem_el.get("gemId") or "").lower() or \
                    "support" in (gem_el.get("skillId") or "").lower()
                name = name.replace("vaal ", "").replace("awakened ", "")
                if ":" in name:
                    name = name[:name.find(":")]
                if not support and " of " in name and \
                        gems_db.get(name[:name.find(" of ")]):
                    name = name[:name.find(" of ")]
                group["gems"].append((" |–" if support else "") + name)

                lookup = name + (" support" if support and "support" not in name else "")
                if gems_db.get(lookup) and \
                        not any(w in name for w in ("enlighten", "empower", "enhance")) and \
                        name not in [s.lower() for s in starter]:
                    level = gems_db[lookup].get("level") or 0
                    geartracker_gems[f"({level:02d}) gem: {name}"] = 1
                    attribute = gems_db[lookup].get("attribute") or 4
                    searchstrings_gems[attribute - 1][1 if support else 0][lookup] = 1
            if group["gems"]:
                groups.append(group)
        if groups:
            skillsets_final.append({"title": title, "groups": groups})

    obj = {"class": cls, "ascendancies": ascendancies, "bandit": bandit,
           "gems": skillsets_final, "trees": trees, "active tree": 1, "vendors": ""}

    # ---- INIs schreiben ----
    gini = config.guide_ini(profile)
    gini.set("info", "bandit", bandit or "none")

    gini.delete("Tracker - Gems")
    for key in geartracker_gems:
        gini.set("Tracker - Gems", key, 1)

    # Suchstring-Regexe für Lillys Gem-Shop (search-strings.ini)
    regex, regex_dump = "", []
    for array in searchstrings_gems:
        for o_gems in array:
            for gem in o_gems:
                if len(regex + "|" + gem) > 246:
                    regex_dump.append(f"^({regex})$")
                    regex = ""
                piece = gem.replace(" support", ".*t").replace(" ", ".")
                regex += ("" if not regex else "|") + piece
    if regex:
        regex_dump.append(f"^({regex})$")
    if regex_dump:
        sini = config.Ini(config.INI_DIR / "search-strings.ini")
        slot = profile if profile else "1"
        sini.set("hideout lilly", f"00-PoB gems: slot {slot}",
                 " ;;; ".join(regex_dump), quote=True)

    for key, val in obj.items():
        gini.set("PoB", key, json.dumps(val) if isinstance(val, (dict, list)) else val,
                 quote=True)
    return obj


def import_from_clipboard_text(text, profile, db):
    """Leveltracker_Import(): PoB-Code, pobb.in-Link oder Guide-JSON."""
    text = text.strip()
    if " areaid" in text:
        pages = json.loads(text)
        from .guide import import_guide_json
        import_guide_json(pages, profile)
        return "guide"
    if "pobb.in" in text:
        text = fetch_pobbin(text)
    xml_text = decode_pob_code(text)
    if import_pob(xml_text, profile, db) is None:
        return None
    return "pob"
