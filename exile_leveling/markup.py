"""Port des Markup-Parsings aus Leveltracker_PageDraw().

Wandelt die Zeilen der aktuellen Guide-Seite in eine Render-Struktur um:
je Zeile ein Dict mit bullet-Typ und Segmenten (Bild oder farbiger Text).
Die Farb-/Filterregeln entsprechen exakt dem Original.
"""

import re

from . import lang

PUNCT_NEXT = ",.:)"


def load_hint_keys(img_dir):
    """vars.leveltracker.hints: Dateinamen der Layout-JPGs (mit Leerzeichen)."""
    hints = {}
    hint_dir = img_dir / "leveling tracker" / "hints"
    if hint_dir.exists():
        for f in hint_dir.glob("*.jpg"):
            hints[f.stem.replace("_", " ")] = f
    return hints


def render_page(engine, db, settings, hints, preview_lines=None):
    """Gibt (lines, buy_present) zurück; befüllt engine.gem_list/item_list."""
    group1 = preview_lines if preview_lines is not None else engine.group1
    preview = preview_lines is not None
    log = engine.log
    info = settings.info

    def line_filtered(index_raw):
        """optional/league/twink-Filter inkl. Vererbung auf folgende Hint-Zeilen."""
        step = group1[index_raw]
        trace = 0
        while index_raw - trace >= 0 and "(hint)_" in group1[index_raw - trace]:
            trace += 1
        parent = group1[index_raw - trace] if index_raw - trace >= 0 else ""
        if not info["optionals"] and (
                lang.FORMAT_OPTIONAL in step or (trace and lang.FORMAT_OPTIONAL in parent)):
            return True
        if not info["leaguestart"] and (
                lang.FORMAT_LEAGUE in step or (trace and lang.FORMAT_LEAGUE in parent)):
            return True
        if info["leaguestart"] and (
                lang.FORMAT_TWINK in step or (trace and lang.FORMAT_TWINK in parent)):
            return True
        return False

    # Bullets nur, wenn mehr als eine sichtbare Nicht-Hint-Zeile
    bullets = 0
    for i, step in enumerate(group1):
        if not preview and line_filtered(i):
            continue
        bullets += 0 if "(hint)_" in step else 1
    bullets = bullets > 1

    engine.gem_list, engine.item_list = [], []
    lines = []
    hardcoded_buy = False
    buy_prompt = False

    for index_raw, step in enumerate(group1):
        line_raw = step
        if not preview and any(r in step for r in lang.RECOMMENDED) \
                and not settings.recommend:
            continue
        if "quest-check" in step:
            continue
        if not preview and line_filtered(index_raw):
            continue

        if re.search(r"\(.*\)" + lang.GEMBUY.replace(" ", "."), step, re.I):
            hardcoded_buy = True

        breaking = lang.QUEST_BREAKING.replace(" ", "_")
        if f"<{breaking}1>" in step and f"<{breaking}2>" in step:
            step = step.replace(f", <{breaking}2>", "")

        lilly_check = step.find("|| " + lang.QUEST_LILLY + lang.GLOBAL_COLON)
        if lilly_check >= 0:
            step = step[:max(lilly_check - 1, 0)]

        line = step
        hint = "(hint)_" in step
        optional = lang.FORMAT_OPTIONAL in step
        for tag in (lang.FORMAT_OPTIONAL + " ", lang.FORMAT_LEAGUE + " ",
                    lang.FORMAT_TWINK + " "):
            step = step.replace(tag, "")
        step = step.replace(": ", " : ").replace(". ", " . ").replace(", ", " , ")
        check = step.find(" ;")
        if check >= 0:
            step = step[:check]

        for key in hints:
            if key in step:
                step = step.replace(key, key.replace(" ", "_"))

        text_parts = []
        for tok in step.split(" "):
            if not tok:
                continue
            if not text_parts and tok == ",":
                continue
            if not tok.startswith("(") and tok.endswith(")"):
                text_parts.append(tok[:-1])
                text_parts.append(")")
            else:
                text_parts.append(tok)

        # Kauf-Listen ("buy gem:"/"buy item:") einsammeln statt anzeigen
        if "buy gem:" in line or "buy item:" in line:
            add = line[line.find(":") + 2:]
            if "(" in add:
                add = add[add.find(")") + 1:]
            add = add.replace("_", " ")
            (engine.item_list if "buy item:" in line else engine.gem_list).append(add)
            if not buy_prompt and len(engine.gem_list) + len(engine.item_list) == 1:
                buy_prompt = True
            continue

        segments = []
        if buy_prompt and not hardcoded_buy:
            what = lang.ITEMBUY if any("buy item" in l for l in group1) else lang.GEMBUY
            lines.append({
                "bullet": "diamond", "hint": False, "raw": "",
                "segments": [{"text": f"{what} {lang.GEMBUY2}",
                              "color": "FF00FF", "hint": False}]})
            buy_prompt = False

        kill = False
        for index, part in enumerate(text_parts):
            nxt = text_parts[index + 1] if index + 1 < len(text_parts) else ""
            spacing_check = bool(nxt) and nxt[0] in PUNCT_NEXT

            if "(lvl:" in part:
                if settings.recommend or preview:
                    part = part.replace("lvl:", "")
                else:
                    continue

            if "(img:" in part:
                img = part[part.find("(img:") + 5:]
                img = img[:img.find(")")].replace(" ", "_")
                segments.append({"img": img, "hint": hint})
                continue

            text = part
            for rem in ("<", ">", "arena:", "(hint)"):
                text = text.replace(rem, "")
            area = text.replace("areaid", "")
            act = db.act_of_area(area)
            area_entry = db.areaIDs.get(area, {})
            use_mapname = "img:waypoint" in line and area_entry.get("mapname")
            area_name = area_entry.get("mapname" if use_mapname else "name", area)

            if "areaid" in text:
                prefix = ""
                if not preview and ((act != log.act and "labyrinth" not in text)
                                    or "hideout" in (log.areaID or "").lower()):
                    prefix = lang.ACTS_DICT.get(act, "") + " | "
                text = prefix + area_name
            text = text.replace("_", " ").replace("(a11)", "(epilogue)")

            if "(quest:" in part:
                m = re.search(r"\(quest:([^)]*)\)", text)
                if m:
                    text = text.replace(m.group(0), m.group(1))

            prev = text_parts[index - 1] if index > 0 else ""
            if re.search(r"img:(arena|in-out2)", prev, re.I) and part != ",":
                color = "CC99FF"
            elif "areaid" in part:
                color = "FEC076"
            elif kill and part not in ("everything,", "it") or "arena:" in part:
                color = "FF8111"
            elif "<" in part:
                color = "FFDB1F"
            elif "(quest:" in part:
                color = "00FF00"
            elif "trial" in part or "_lab" in part:
                color = "569777"
            else:
                color = "FFFFFF"

            if "(color:" in part:
                c = part[part.find("(color:") + 7:]
                c = c[:c.find(")")]
                text = text.replace(f"(color:{c})", "")
                color = c

            hint_img = None
            for key in hints:
                if key in part.replace("_", " "):
                    if text and text[-1].isdigit():
                        text = text[:-1]
                    hint_img = key
            if hint_img:
                color = "00FFFF"

            if f"<{text.replace(' ', '_')}>" in part and text and text[-1].isdigit():
                text = text[:-1]

            last = index == len(text_parts) - 1
            if not (last or spacing_check or "(img:" in nxt):
                text += " "
            segments.append({"text": text, "color": color, "hint": hint,
                             "hint_img": hint_img})
            kill = part == lang.FORMAT_KILL

        if segments:
            bullet = None
            if bullets:
                bullet = "hint" if hint else ("plus" if optional else "diamond")
            lines.append({"bullet": bullet, "hint": hint,
                          "segments": segments, "raw": line_raw})

    return lines
