"""
Parser for the exile-leveling *export* JSON (what the Edit-Route / export tab produces).

Export shape:
[
  {"name": "Act 1", "steps": [ <step>, <step>, ... ]},
  ...,
  "pob-code:..."        # last element may be a PoB string; we ignore non-dict entries
]

Step kinds:
  fragment_step : {"type":"fragment_step", "parts":[...], "subSteps":[<fragment_step>...]}
  gem_step      : {"type":"gem_step", "requiredGem":{"id","note","count"}, "rewardType","count"}

A "part" is either a plain string, or a tagged object:
  {"type":"enter",        "areaId": "1_1_town"}        <- arrival trigger
  {"type":"kill",         "value": "Hillock"}
  {"type":"arena",        "value": "The Warden's Quarters"}
  {"type":"area",         "areaId": "1_1_9a"}
  {"type":"quest",        "questId": "a1q1", "rewardOffers":[...]}
  {"type":"quest_text",   "value": "Glyph"}
  {"type":"generic",      "value": "Quicksilver Flask"}
  {"type":"trial"}
  {"type":"ascend",       "version": "normal"}
  {"type":"dir",          "dirIndex": 6}               <- 0=N,1=NE,...,7=NW (deg/45)
  {"type":"waypoint"}                                  <- the word "waypoint"
  {"type":"waypoint_get"}
  {"type":"waypoint_use", "dstAreaId":..,"srcAreaId":..}
  {"type":"portal_set"} / {"type":"portal_use","dstAreaId":..}
  {"type":"logout",       "areaId": "1_1_town"}
  {"type":"crafting",     "crafting_recipes":[...]}
  {"type":"copy",         "text":"\"Spectral Throw\"", "side":"tail"}  <- vendor search string

Only `enter` carries an areaId we match against Client.txt arrival lines.
"""

import json
import os

DIR_NAMES = {0: "N", 1: "NE", 2: "E", 3: "SE", 4: "S", 5: "SW", 6: "W", 7: "NW"}


class AreaDB:
    """areaId -> human name, from exile-leveling json/areas.json.
    Also resolves quest names if quests.json is available alongside."""
    def __init__(self, areas_json_path, quests_json_path=None):
        with open(areas_json_path, encoding="utf-8") as f:
            self.areas = json.load(f)
        self.name_to_id = {}
        for aid, a in self.areas.items():
            nm = a.get("name")
            if nm:
                self.name_to_id.setdefault(nm.lower(), []).append(aid)
        self.quests = {}
        if quests_json_path is None:
            cand = os.path.join(os.path.dirname(areas_json_path), "quests.json")
            if os.path.exists(cand):
                quests_json_path = cand
        if quests_json_path and os.path.exists(quests_json_path):
            with open(quests_json_path, encoding="utf-8") as f:
                self.quests = json.load(f)

    def name(self, aid):
        a = self.areas.get(aid)
        return a["name"] if a else aid

    def ids_for_name(self, area_name):
        """Return ALL areaIds with this display name (names repeat across acts)."""
        return self.name_to_id.get(area_name.lower(), [])

    def id_for_name(self, area_name):
        ids = self.name_to_id.get(area_name.lower(), [])
        return ids[0] if ids else None

    def quest_name(self, qid):
        q = self.quests.get(qid)
        return q["name"] if q else None


class Step:
    __slots__ = ("text", "enter_area", "subs", "act", "kind", "copy_text", "is_gem", "rich_parts")

    def __init__(self, text, enter_area=None, act=None, kind="fragment",
                 copy_text=None, is_gem=False, rich_parts=None):
        self.text = text
        self.enter_area = enter_area
        self.subs = []
        self.act = act
        self.kind = kind
        self.copy_text = copy_text     # vendor search string, if any
        self.is_gem = is_gem
        # list of (text, tag) for per-part coloring; tag in {None,"zone","kill","quest","gem"}
        self.rich_parts = rich_parts if rich_parts is not None else [(text, None)]


def _render_part(part, areas: AreaDB):
    """Return (text, enter_area_or_None, copy_text_or_None, color_tag_or_None)."""
    if isinstance(part, str):
        return part, None, None, None
    t = part.get("type")
    if t == "enter":
        aid = part["areaId"]
        return areas.name(aid), aid, None, "zone"
    if t == "kill":
        return part["value"], None, None, "kill"
    if t == "arena":
        return part["value"], None, None, "kill"
    if t == "area":
        return areas.name(part["areaId"]), None, None, "zone"
    if t == "quest":
        qn = areas.quest_name(part.get("questId", ""))
        return qn if qn else "quest", None, None, "quest"
    if t == "quest_text":
        return part["value"], None, None, "qtext"
    if t == "generic":
        return part["value"], None, None, None
    if t == "trial":
        return "Trial of Ascendancy", None, None, "qtext"
    if t == "ascend":
        v = part.get("version", "")
        return f"Ascend ({v})" if v else "Ascend", None, None, "quest"
    if t == "dir":
        return DIR_NAMES.get(part.get("dirIndex"), "?"), None, None, None
    if t == "waypoint":
        return "waypoint", None, None, "wp"
    if t == "waypoint_get":
        return "waypoint", None, None, "wp"
    if t == "waypoint_use":
        dst = areas.name(part.get("dstAreaId", ""))
        return f"WP → {dst}", None, None, "wp"
    if t == "portal_set":
        return "place portal", None, None, "wp"
    if t == "portal_use":
        dst = areas.name(part.get("dstAreaId", ""))
        return f"take portal → {dst}" if dst else "take portal", None, None, "wp"
    if t == "logout":
        return "logout", None, None, None
    if t == "crafting":
        rec = part.get("crafting_recipes") or []
        return "recipe: " + ", ".join(rec) if rec else "crafting recipe", None, None, None
    if t == "copy":
        return "", None, part.get("text", "").strip(), None
    return part.get("value", ""), None, None, None


def _render_fragment(frag, areas: AreaDB):
    """Render a fragment_step dict into (text, enter_area, copy_text, rich_parts)."""
    enter_area = None
    copy_text = None
    out = []
    rich_parts = []
    for p in frag.get("parts", []):
        txt, ea, cp, tag = _render_part(p, areas)
        if ea:
            enter_area = ea
        if cp:
            copy_text = cp
        if txt:
            out.append(txt)
            rich_parts.append((txt, tag))
    return "".join(out).strip(), enter_area, copy_text, rich_parts


GEM_NOTE_NICE = True  # show the gem note text


def parse_export(export_data, areas: AreaDB, include_gems=True):
    """export_data: the parsed JSON list. Returns flat list[Step]."""
    steps = []
    for act_obj in export_data:
        if not isinstance(act_obj, dict):
            continue  # skips the trailing "pob-code:..." string
        act_name = act_obj.get("name", "")
        for s in act_obj.get("steps", []):
            stype = s.get("type")
            if stype == "fragment_step":
                text, ea, cp, rp = _render_fragment(s, areas)
                if not text and not ea and not cp:
                    continue
                st = Step(text, enter_area=ea, act=act_name, copy_text=cp, rich_parts=rp)
                # sub-steps
                for sub in s.get("subSteps", []):
                    sub_txt, _, _, _ = _render_fragment(sub, areas)
                    if sub_txt:
                        st.subs.append(sub_txt)
                steps.append(st)
            elif stype == "gem_step":
                if not include_gems:
                    continue
                g = s.get("requiredGem", {})
                gem_id = g.get("id", "")
                gem_name = gem_id.split("/")[-1] if gem_id else "Gem"
                gem_name = gem_name.replace("SkillGem", "").replace("SupportGem", "")
                note = g.get("note", "")
                rtype = s.get("rewardType", "")
                txt = f"⟐ Gem: {gem_name}"
                if note:
                    txt += f"  ({note})"
                if rtype:
                    txt += f"  [{rtype}]"
                rp = [("⟐ Gem: ", None), (gem_name, "gem")]
                if note:
                    rp.append((f"  ({note})", None))
                if rtype:
                    rp.append((f"  [{rtype}]", None))
                st = Step(txt, act=act_name, kind="gem", is_gem=True, rich_parts=rp)
                steps.append(st)
    return steps


def load_and_parse(export_path, areas_path, include_gems=True):
    with open(export_path, encoding="utf-8") as f:
        data = json.load(f)
    areas = AreaDB(areas_path)
    return parse_export(data, areas, include_gems=include_gems), areas


if __name__ == "__main__":
    import sys
    exp = sys.argv[1]
    areas_p = sys.argv[2]
    steps, areas = load_and_parse(exp, areas_p)
    print(f"Parsed {len(steps)} steps; "
          f"{sum(1 for s in steps if s.enter_area)} zone-enters, "
          f"{sum(1 for s in steps if s.is_gem)} gems\n")
    cur_act = None
    for i, s in enumerate(steps):
        if s.act != cur_act:
            cur_act = s.act
            print(f"\n=== {cur_act} ===")
        mark = f"[{s.enter_area}]" if s.enter_area else "      "
        print(f"{i:3} {mark} {s.text}")
        if s.copy_text:
            print(f"          ⧉ search: {s.copy_text}")
        for sub in s.subs:
            print(f"          · {sub}")
