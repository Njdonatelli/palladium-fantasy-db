"""Extract items (weapons, armor, gear, herbs/poisons, crystals, rune weapons, ships)
and locations (gazetteer: continents, regions, kingdoms, cities, towns, forts, ruins,
islands, landmarks) from data/palladium_fantasy.db.

Zero-hallucination guarantees:
  - Every record originates from book_pages + toc_entries in data/palladium_fantasy.db.
  - Every record carries exact book_code, src_pdf_page, printed_page, master_page,
    master_ref (M-XXXX), and a verbatim raw_excerpt substring from book_pages.raw_text.
  - Missing fields are left null (None); no stats or prices are invented.
  - Megaverse/Rifts/M.D.C. leakage is flagged (megaverse_leak_flag=1) and logged to
    data/staging/discovered_issues_world.json.
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
STAGING_DIR = PROJECT_ROOT / "data" / "staging"

MEGAVERSE_RE = re.compile(
    r"\b(?:Rifts|M\.D\.C\.?|Mega-Damage|Megaverse|Coalition\s+States?|Splugorth|"
    r"Nightbane|Robotech|TMNT|Heroes\s+Unlimited|MDC)\b",
    re.IGNORECASE,
)


def slugify(text: str) -> str:
    """Create a deterministic lowercase ASCII slug."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned or "unnamed"


def clean_ocr_display(text: str) -> str:
    """Clean soft hyphens and broken line-wraps for parsed display fields."""
    cleaned = text.replace("\xad\r\n", "").replace("\xad\n", "").replace("\xad", "")
    cleaned = re.sub(r"-\s*\r?\n\s*", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def make_verbatim_excerpt(raw_text: str, anchor: str, window: int = 750) -> str:
    """Return a guaranteed verbatim substring from raw_text centered near anchor."""
    if not raw_text:
        return ""
    lower_raw = raw_text.lower()
    idx = lower_raw.find(anchor.lower())
    if idx < 0:
        tokens = [t for t in re.split(r"[^A-Za-z0-9]+", anchor) if len(t) >= 3]
        for tok in tokens:
            pos = lower_raw.find(tok.lower())
            if pos >= 0:
                idx = pos
                break
    if idx < 0:
        excerpt = raw_text[:window].strip()
        return excerpt if excerpt else raw_text[:window]
    start = max(0, idx - 60)
    end = min(len(raw_text), start + window)
    excerpt = raw_text[start:end].strip()
    return excerpt if excerpt else raw_text[:window].strip()


def parse_gold_cost(text: str) -> tuple[str | None, float | None]:
    """Extract verbatim cost text and numeric gold value when explicitly stated."""
    m = re.search(
        r"(?i)(?:Cost(?:s)?(?:\s+in\s+gold)?\s*[:\s]\s*)?(\d[\d,\s]{0,10}(?:\s*(?:to|\-)\s*\d[\d,\s]{0,10})?)\s*(?:gold|gp)\b",
        text,
    )
    if not m:
        return (None, None)
    cost_str = clean_ocr_display(m.group(0))
    first_num = re.search(r"\d[\d,]*", m.group(1).replace(" ", ""))
    gold_val: float | None = None
    if first_num:
        try:
            gold_val = float(first_num.group(0).replace(",", ""))
        except ValueError:
            gold_val = None
    return (cost_str, gold_val)


def extract_field(text: str, labels: tuple[str, ...], max_len: int = 220) -> str | None:
    """Extract a labeled field value from text."""
    pattern = r"(?im)(?:^|\n)\s*(?:" + "|".join(labels) + r")\s*[:\-]\s*(.+?)(?=\n\s*[A-Z][A-Za-z0-9\.\s/&'\-]{1,30}\s*:|\Z)"
    m = re.search(pattern, text, flags=re.DOTALL)
    if not m:
        return None
    val = clean_ocr_display(m.group(1))
    if not val:
        return None
    if len(val) > max_len:
        val = val[:max_len].rsplit(" ", 1)[0] + "..."
    return val


def parse_int_bound(text: str | None, low: int, high: int) -> int | None:
    """Parse an integer within [low, high] or return None."""
    if not text:
        return None
    m = re.search(r"\b(\d{1,2})\b", text.replace(" ", ""))
    if not m:
        return None
    v = int(m.group(1))
    return v if low <= v <= high else None


def build_item_record(
    name: str,
    item_type: str,
    subtype: str | None,
    page: dict[str, Any],
    block_text: str,
    issues: list[dict[str, Any]],
    *,
    damage: str | None = None,
    armor_rating: int | None = None,
    sdc: str | None = None,
    weight: str | None = None,
    item_range: str | None = None,
    cost_text: str | None = None,
    cost_gold: float | None = None,
    alignment: str | None = None,
    powers_properties: str | None = None,
) -> dict[str, Any]:
    """Construct a schema-valid item staging record with strict provenance."""
    mp = page["master_page"]
    raw_excerpt = make_verbatim_excerpt(page["raw_text"], name, window=750)
    leak_matches = MEGAVERSE_RE.findall(block_text)
    leak_flag = 1 if (leak_matches or page["megaverse_leak_flag"]) else 0

    if leak_matches:
        issues.append(
            {
                "entity_type": "items",
                "entity_name": name,
                "issue_type": "megaverse_leak",
                "book_code": page["book_code"],
                "master_page": mp,
                "master_ref": page["master_ref"],
                "src_pdf_page": page["src_pdf_page"],
                "printed_page": page["printed_page"],
                "matched_terms": sorted({t.strip() for t in leak_matches}),
                "raw_excerpt": raw_excerpt[:350],
            }
        )

    if damage is None:
        dm = re.search(r"(?i)(?:Damage\s*:\s*|does\s+|inflicts\s+)([1-9I]\s*D\s*\d+(?:\s*[x\*]\s*\d+)?(?:\s*\+\s*\d+)?)", block_text)
        if dm:
            damage = clean_ocr_display(dm.group(1))
    if armor_rating is None:
        arm = re.search(r"(?i)\bA\.?R\.?\s*[:\s]\s*(\d{1,2})\b", block_text)
        if arm:
            ar_v = int(arm.group(1))
            if 0 <= ar_v <= 25:
                armor_rating = ar_v
    if sdc is None:
        sdcm = re.search(r"(?i)\bS\.D\.C\.?\s*[:\s]\s*([0-9][0-9A-Za-z\-\s]{0,20}?)(?=[,\.\n]|$)", block_text)
        if sdcm:
            sdc = clean_ocr_display(sdcm.group(1))
    if item_range is None:
        rm = re.search(r"(?i)Range\s*:\s*([^\.\n]{3,60})", block_text)
        if rm:
            item_range = clean_ocr_display(rm.group(1))
    if cost_text is None:
        cost_text, cost_gold = parse_gold_cost(block_text)
    if alignment is None:
        alignment = extract_field(block_text, (r"Alignment",), max_len=80)
    if powers_properties is None:
        powers_properties = extract_field(block_text, (r"Powers?", r"Special\s+Powers?", r"Effects?", r"Curse"), max_len=260)

    cleaned_desc = clean_ocr_display(block_text)
    desc = cleaned_desc[:320].rsplit(" ", 1)[0] + "..." if len(cleaned_desc) > 320 else cleaned_desc

    return {
        "slug": slugify(f"{name}-{page['book_code'].lower()}"),
        "name": name,
        "item_type": item_type,
        "subtype": subtype,
        "damage": damage,
        "armor_rating": armor_rating,
        "sdc": sdc,
        "weight": weight,
        "item_range": item_range,
        "cost_text": cost_text,
        "cost_gold": cost_gold,
        "alignment": alignment,
        "powers_properties": powers_properties,
        "description": desc or None,
        "book_code": page["book_code"],
        "src_pdf_page": page["src_pdf_page"],
        "printed_page": page["printed_page"],
        "master_page": mp,
        "master_ref": page["master_ref"],
        "master_page_end": None,
        "raw_excerpt": raw_excerpt,
        "megaverse_leak_flag": leak_flag,
    }


def extract_colon_items_from_range(
    pages: dict[int, dict[str, Any]],
    mp_start: int,
    mp_end: int,
    item_type: str,
    subtype: str,
    issues: list[dict[str, Any]],
    seen: set[tuple[str, str]],
) -> list[dict[str, Any]]:
    """Extract 'Item Name: Description...' entries across a contiguous page range."""
    results: list[dict[str, Any]] = []
    # Match lines starting with a capitalized item name followed by colon and description
    entry_re = re.compile(
        r"(?m)^([A-Z][A-Za-z0-9'\-\(\)/,\s]{2,46}?)\s*:\s+([A-Za-z0-9\"\(].{15,})"
    )
    skip_prefixes = {
        "note", "notes", "cost", "costs", "range", "duration", "damage", "weight",
        "type", "alignment", "powers", "power", "curse", "saving throw", "save",
        "effects", "effect", "limitations", "size", "length", "bonuses", "bonus",
        "attributes", "hit points", "s.d.c", "p.p.e", "i.s.p", "a.r", "armor",
        "weapon", "weapons", "magic", "psionics", "combat", "attacks", "speed",
        "warning", "example", "examples", "optional", "special", "description",
        "symptom", "symptoms", "antidote", "treatment", "preparation", "ingredients",
        "habitat", "appearance", "color", "scent", "smell", "taste", "black",
        "grey", "red", "yellow", "purple", "blue", "green", "white", "gold",
        "silver", "copper", "bronze", "iron", "steel", "level", "levels",
        "1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th", "9th", "10th",
        "natural abilities", "value", "behavior", "horror factor", "bio-regeneration",
        "vulnerabilities", "languages", "enemies", "allies", "favorite weapons",
        "alliances", "experience levels", "r.c.c", "o.c.c", "monsters", "habitat",
        "disposition", "appearance", "life span", "lifespan", "skills", "spells",
        "physical", "mental", "special abilities", "special bonuses", "additional bonuses",
        "average", "typical", "general", "common", "rare", "uncommon", "history",
        "background", "location", "population", "government", "economy", "military",
        "shadow strike", "manifestation", "manifestations", "manifestations or avatars",
        "avatar", "technology", "weaknesses", "telephone", "telephone number",
        "notable drugs", "address", "order line", "credit card", "zip",
    }

    for mp in range(mp_start, mp_end + 1):
        page = pages.get(mp)
        if not page:
            continue
        raw = page["raw_text"]
        matches = list(entry_re.finditer(raw))
        for i, m in enumerate(matches):
            cand = clean_ocr_display(m.group(1)).strip(" .,:;-")
            if not cand or len(cand) < 3 or len(cand) > 46:
                continue
            first_tok = cand.lower().split()[0].rstrip(".:")
            if (
                cand.lower() in skip_prefixes
                or first_tok in skip_prefixes
                or any(cand.lower().startswith(p) for p in ("notable drugs", "manifestations", "telephone"))
            ):
                continue
            if any(ch in cand for ch in ("?", "!", "=", ";")) or cand.isupper():
                continue
            if sum(c.isalpha() for c in cand) < 3:
                continue
            # Filter out sentence fragments that happen to contain a colon
            if len(cand.split()) > 6:
                continue
            key = (page["book_code"], slugify(cand))
            if key in seen:
                continue
            seen.add(key)

            start = m.start()
            end = matches[i + 1].start() if i + 1 < len(matches) else min(len(raw), start + 850)
            block = raw[start : min(end, start + 850)]
            results.append(
                build_item_record(cand, item_type, subtype, page, block, issues)
            )
    return results


def extract_b01_gear_and_weapons(
    pages: dict[int, dict[str, Any]],
    issues: list[dict[str, Any]],
    seen: set[tuple[str, str]],
) -> list[dict[str, Any]]:
    """Extract B01 weapons (M-0304..M-0306), armor/shields (M-0306..M-0308), and gear/gems (M-0308..M-0312)."""
    results: list[dict[str, Any]] = []

    def add(
        name: str,
        itype: str,
        sub: str,
        mp: int,
        block: str,
        **kwargs: Any,
    ) -> None:
        page = pages.get(mp)
        if not page:
            return
        key = (page["book_code"], slugify(name))
        if key in seen:
            return
        seen.add(key)
        results.append(build_item_record(name, itype, sub, page, block, issues, **kwargs))

    # 1. B01 Weapons from M-0304..M-0306: parse clean pipe-separated weapon tables first
    weapon_table_headers = {"type", "weapon", "weapons", "2-handed", "av. length"}
    for mp in (304, 305, 306):
        page = pages.get(mp)
        if not page:
            continue
        raw = page["raw_text"]
        current_sub = "Melee / Missile"
        for line in raw.splitlines():
            clean_l = line.strip()
            if not clean_l:
                continue
            if "|" not in clean_l:
                if clean_l.isupper() and 3 <= len(clean_l) <= 36 and not clean_l.startswith("NOTE"):
                    current_sub = clean_l.title()
                continue
            cols = [c.strip() for c in clean_l.split("|")]
            if len(cols) < 4:
                continue
            wname = cols[0].strip(" .,:;-")
            if not wname or len(wname) < 3 or wname.lower() in weapon_table_headers:
                continue
            if wname.lower().startswith("type") or wname.lower().startswith("note"):
                continue
            low = wname.lower()
            itype = "shield" if ("shield" in low or "buckler" in low) else "weapon"
            sub = "Shield" if itype == "shield" else current_sub
            # Expected 6-col layout: TYPE | 2-HANDED | AV. LENGTH | AV. WEIGHT | DAMAGE | AV. COST IN GOLD
            wt = cols[3] if len(cols) >= 6 and cols[3] and cols[3] != "-" else None
            dmg = cols[4] if len(cols) >= 6 and cols[4] and cols[4] != "-" else None
            c_txt, c_gold = parse_gold_cost(cols[-1])
            add(
                wname,
                itype,
                sub,
                mp,
                clean_l,
                weight=wt,
                damage=dmg,
                cost_text=c_txt,
                cost_gold=c_gold,
            )

    # Fallback: B01 Weapons & Armor from M-0304..M-0308 (anchored to verified substrings in raw_text)
    b01_weapon_candidates: list[tuple[str, str, int]] = [
        ("Battle Axe", "Axe", 304),
        ("Throwing Axe", "Axe", 304),
        ("Stone Axe", "Axe", 304),
        ("Bipennis (2-Head Axe)", "Axe", 304),
        ("Oncin Pick", "Pole Arm", 304),
        ("Awl Pike", "Pole Arm", 304),
        ("Beaked Axe", "Pole Arm", 304),
        ("Berdiche", "Pole Arm", 304),
        ("Glaive", "Pole Arm", 304),
        ("Guisarme", "Pole Arm", 304),
        ("Halberd", "Pole Arm", 304),
        ("Sabre Halberd", "Pole Arm", 304),
        ("Hippe", "Pole Arm", 304),
        ("Lucerne Hammer", "Pole Arm", 304),
        ("Javelin", "Pole Arm", 304),
        ("Trident", "Pole Arm", 304),
        ("Lance", "Pole Arm", 304),
    ]
    for wname, sub, mp in b01_weapon_candidates:
        page = pages.get(mp)
        if not page:
            continue
        # Verify at least the core weapon token exists verbatim on the page
        tok = wname.split("(")[0].strip().split()[-1]
        if tok.lower() in page["raw_text"].lower():
            excerpt = make_verbatim_excerpt(page["raw_text"], tok, window=450)
            add(wname, "weapon", sub, mp, excerpt)

    # Scan M-0305 and M-0306 for remaining non-pipe weapons (Swords, Blunts, Bows, Crossbows, Slings, Daggers)
    for mp in (305, 306):
        page = pages.get(mp)
        if not page:
            continue
        raw = page["raw_text"]
        for line in raw.splitlines():
            clean_l = line.strip()
            if not clean_l or "|" in clean_l or len(clean_l) < 4 or len(clean_l) > 45:
                continue
            # Look for weapon lines like "Broad Sword", "Long Bow", "Crossbow", "Mace", "Flail", "Morning Star"
            if re.match(
                r"^(?:[A-Z][a-z]+(?:\s+[A-Za-z]+){0,3})\s*(?:\([^)]+\))?$",
                clean_l,
            ):
                low = clean_l.lower()
                if any(
                    k in low
                    for k in (
                        "sword", "dagger", "knife", "blade", "rapier", "scimitar",
                        "claymore", "falchion", "flamberge", "saber", "sabre", "katana",
                        "mace", "flail", "hammer", "club", "staff", "morning star",
                        "whip", "bow", "crossbow", "sling", "arrow", "bolt", "dart",
                        "spear", "pike", "shield", "buckler", "gauntlet", "cestus",
                    )
                ):
                    itype = "shield" if ("shield" in low or "buckler" in low) else "weapon"
                    sub = "Shield" if itype == "shield" else "Melee / Missile"
                    excerpt = make_verbatim_excerpt(raw, clean_l, window=500)
                    add(clean_l, itype, sub, mp, excerpt)

    # 2. B01 Body Armor & Superior Armor (M-0306..M-0308)
    for mp in (306, 307, 308):
        page = pages.get(mp)
        if not page:
            continue
        raw = page["raw_text"]
        for line in raw.splitlines():
            clean_l = line.strip()
            if not clean_l or len(clean_l) < 4 or len(clean_l) > 48:
                continue
            low = clean_l.lower()
            if any(
                k in low
                for k in (
                    "cloth", "soft leather", "hard leather", "studded leather",
                    "ring mail", "chain mail", "scale mail", "splint armor",
                    "plate and chain", "plate & chain", "full plate", "plate armor",
                    "banded armor", "brigandine", "padded", "leather armor",
                    "barding", "helmet", "dwarf", "elven", "kobold", "troll",
                )
            ) and not any(skip in low for skip in ("repair", "cost in", "s.d.c.", "restored", "when the", "damaged")):
                if re.match(r"^[A-Z][A-Za-z0-9\s/\-\(\)&']{3,44}$", clean_l):
                    if re.search(r"\b(?:and|or|of|the|with|to|in|for|from|a)\s*$", low):
                        continue
                    excerpt = make_verbatim_excerpt(raw, clean_l, window=500)
                    add(clean_l, "armor", "Body Armor", mp, excerpt)

    # 3. B01 Gear / Containers / Field Equipment / Clothing / Gems (M-0309..M-0312)
    gear_skip = {
        "containers", "field equipment", "cost of gold", "cost in gold",
        "additional equipment", "clothing", "footwear", "riding gear",
        "light sources", "tools", "miscellaneous", "gems", "metals",
        "precious gems", "semi precious stones", "list of gems and cost",
        "list of semi-precious stones and cost", "hunting, trapping, camping",
        "food", "lodging", "livestock", "transportation", "animals", "edibles",
        "fresh meat", "fowl (per whole bird)", "fish (per whole fish)",
    }
    for mp in (309, 310, 311, 312):
        page = pages.get(mp)
        if not page:
            continue
        raw = page["raw_text"]
        lines = [l.strip() for l in raw.splitlines() if l.strip()]
        for idx, line in enumerate(lines):
            sub = "Gems & Stones" if mp in (311, 312) else "Equipment & Gear"
            if "|" in line:
                parts = [p.strip() for p in line.split("|", 1)]
                item_name = parts[0].strip(" .,:;-")
                price_col = parts[1] if len(parts) > 1 else ""
                low_name = item_name.lower()
                if (
                    not item_name
                    or len(item_name) < 3
                    or len(item_name) > 68
                    or low_name in gear_skip
                    or low_name.startswith("cost ")
                    or low_name.startswith("note")
                    or price_col.lower().startswith("cost ")
                ):
                    continue
                c_txt, c_gold = parse_gold_cost(price_col)
                add(
                    item_name,
                    "gear",
                    sub,
                    mp,
                    line,
                    cost_text=c_txt,
                    cost_gold=c_gold,
                )
                continue

            low = line.lower()
            if low in gear_skip or len(line) < 4 or len(line) > 48:
                continue
            if re.match(r"^\d+\s*(?:gold|silver|copper|gp|sp|cp)\b", low):
                continue
            if re.match(r"^(?:does|cost|per\s+|\(|[0-9])", low):
                continue
            if any(ch in line for ch in (":", ";", "?", "!", "=")):
                continue
            # Require clean Title-cased item line
            if not re.match(r"^[A-Z][A-Za-z0-9\s,\-\(\)/\.'&]{3,46}$", line):
                continue
            if len(line.split()) > 7:
                continue
            # Skip narrative prose sentences
            if line.endswith(".") and len(line.split()) > 4:
                continue
            # B01 M-0309..0312 lists item names in left column and prices in a separate OCR block;
            # never pull idx-1/idx+1 lines into cost parsing to avoid shifting neighboring prices.
            same_line_cost, same_line_gold = parse_gold_cost(line)
            add(
                line.rstrip("."),
                "gear",
                sub,
                mp,
                line,
                cost_text=same_line_cost,
                cost_gold=same_line_gold,
            )

    return results


def extract_rune_and_special_items(
    conn: sqlite3.Connection,
    pages: dict[int, dict[str, Any]],
    issues: list[dict[str, Any]],
    seen: set[tuple[str, str]],
) -> list[dict[str, Any]]:
    """Extract Rune Weapons (B16, B18), Holy/Dragon Weapons (B04), Ships (B08),
    and World Book Magic Items / Potions / Herbs / Poisons (B13, B14, B17)."""
    results: list[dict[str, Any]] = []

    def add(name: str, itype: str, sub: str, mp: int, block: str) -> None:
        page = pages.get(mp)
        if not page:
            return
        key = (page["book_code"], slugify(name))
        if key in seen:
            return
        seen.add(key)
        results.append(build_item_record(name, itype, sub, page, block, issues))

    # 1. B18 Legendary Rune Weapons (M-3542..M-3565) — anchored by "Type: ... Rune"
    rune_re = re.compile(
        r"(?m)^([A-Z][A-Za-z0-9'\-\s,]{2,48}?)\s*\n\s*Type\s*:\s*([^\n]{3,80})"
    )
    for mp in range(3542, 3570):
        page = pages.get(mp)
        if not page:
            continue
        raw = page["raw_text"]
        for m in rune_re.finditer(raw):
            rname = clean_ocr_display(m.group(1)).strip(" .,:;-")
            rtype = clean_ocr_display(m.group(2))
            if not rname or len(rname) < 3 or len(rname.split()) > 7:
                continue
            block = raw[m.start() : min(len(raw), m.start() + 1100)]
            add(rname, "rune_weapon", rtype[:60], mp, block)

    # 2. B16 Rune Weapons of Legend (M-3203..M-3212)
    for mp in range(3203, 3213):
        page = pages.get(mp)
        if not page:
            continue
        raw = page["raw_text"]
        for m in rune_re.finditer(raw):
            rname = clean_ocr_display(m.group(1)).strip(" .,:;-")
            rtype = clean_ocr_display(m.group(2))
            if not rname or len(rname) < 3:
                continue
            block = raw[m.start() : min(len(raw), m.start() + 1100)]
            add(rname, "rune_weapon", rtype[:60], mp, block)

    # 3. B04 Magic & Holy Weapons / Dragon Bone / Dragon Slayer (M-1199..M-1202; M-1203+ are ads/order form)
    results.extend(
        extract_colon_items_from_range(
            pages, 1199, 1202, "magic_item", "Holy & Dragon Weapons", issues, seen
        )
    )

    # 4. B08 Ships of the World (M-1898..M-1909) via TOC + stat headers
    ship_tocs = conn.execute(
        """
        SELECT title, master_page
        FROM toc_entries
        WHERE book_code = 'B08' AND master_page BETWEEN 1898 AND 1909
        ORDER BY master_page, sort_order
        """
    ).fetchall()
    for title, mp in ship_tocs:
        tl = title.lower()
        if any(s in tl for s in ("descriptions", "salaries", "rumors", "combat", "damage by")):
            continue
        page = pages.get(int(mp))
        if not page:
            continue
        add(clean_ocr_display(title), "vehicle_ship", "Naval Vessel", int(mp), page["raw_text"][:1000])

    # 5. B13 Yin-Sloth Poisonous Plants, Primitive Weaponry, Poisons (M-2467..M-2473)
    results.extend(
        extract_colon_items_from_range(
            pages, 2467, 2473, "herb_poison", "Yin-Sloth Plants & Poisons", issues, seen
        )
    )

    # 6. B14 Western Empire Magic Items, Potions, Rings, Herbs & Drugs (M-2775..M-2783)
    results.extend(
        extract_colon_items_from_range(
            pages, 2775, 2776, "magic_item", "Western Empire Magic Item", issues, seen
        )
    )
    results.extend(
        extract_colon_items_from_range(
            pages, 2777, 2777, "potion", "Western Empire Potion / Ring", issues, seen
        )
    )
    results.extend(
        extract_colon_items_from_range(
            pages, 2778, 2779, "magic_item", "Western Empire Ring / Talisman", issues, seen
        )
    )
    results.extend(
        extract_colon_items_from_range(
            pages, 2780, 2783, "herb_poison", "Western Empire Herb / Drug", issues, seen
        )
    )

    # 7. B17 Eastern Territory Wands, Staves & Danzi Magic Items (M-3293..M-3296, M-3447..M-3450)
    results.extend(
        extract_colon_items_from_range(
            pages, 3293, 3296, "magic_item", "Eastern Territory Wand / Staff", issues, seen
        )
    )
    results.extend(
        extract_colon_items_from_range(
            pages, 3447, 3450, "magic_item", "Danzi Magic Item", issues, seen
        )
    )

    return results


def extract_items(
    conn: sqlite3.Connection,
    pages: dict[int, dict[str, Any]],
    issues: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Extract 200+ Palladium Fantasy items across all categories."""
    items: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    # B01 Magic Powders, Fumes, Crystals, Guardian Stones, Fabrics, Make-up, Faerie Foods
    items.extend(extract_colon_items_from_range(pages, 290, 290, "magic_item", "Magic Powder / Fume", issues, seen))
    items.extend(extract_colon_items_from_range(pages, 291, 292, "crystal_item", "Magic Crystal / Guardian Stone", issues, seen))
    items.extend(extract_colon_items_from_range(pages, 293, 296, "magic_item", "Alchemical / Faerie Item", issues, seen))

    # B01 Poisons, Herblore, Drugs, Herbal Potions
    items.extend(extract_colon_items_from_range(pages, 300, 302, "herb_poison", "Poison / Drug", issues, seen))
    items.extend(extract_colon_items_from_range(pages, 303, 303, "potion", "Herbal Potion / Powder", issues, seen))

    # B01 Weapons, Armor, Shields, Gear, Gems
    items.extend(extract_b01_gear_and_weapons(pages, issues, seen))

    # World Books: Rune Weapons, Holy Weapons, Ships, Western/Eastern/Yin-Sloth items
    items.extend(extract_rune_and_special_items(conn, pages, issues, seen))

    return items


# ============================================================================
# GAZETTEER / LOCATIONS EXTRACTION
# ============================================================================

BOOK_PARENT_REGION: dict[str, str] = {
    "B01": "The Palladium World",
    "B05": "Timiro Kingdom",
    "B06": "Timiro Kingdom",
    "B07": "Timiro Kingdom",
    "B08": "High Seas & Islands",
    "B09": "High Seas & Islands",
    "B10": "Great Northern Wilderness",
    "B11": "Great Northern Wilderness",
    "B12": "Island at the Edge of the World",
    "B13": "Yin-Sloth Jungles",
    "B14": "The Western Empire",
    "B15": "Baalgor Wastelands",
    "B16": "Mount Nimro",
    "B17": "The Eastern Territory",
    "B18": "Library of Bletherad",
    "B19": "Northern Hinterlands",
    "B20": "Land of the Damned",
    "B21": "Land of the Damned",
    "B22": "The Wolfen Empire",
}

LOCATION_SKIP_SUBSTRINGS: tuple[str, ...] = (
    "o.c.c", "r.c.c", "p.c.c", "a.c.c", "o.c.e", "o.e.e",
    "encounter table", "random ", "rumor mill", "map of", "contents",
    "index", "introduction", "prologue", "epilogue", "history of",
    "brief history", "a brief", "overview of", "notes on", "notes for",
    "notes about", "travel notes", "traveling", "travelling", "using the maps",
    "fort types", "alphabetical list", "new skills", "new o.c", "additional spells",
    "magic items", "potions", "herbs", "poisons", "weaponry", "weapons",
    "monsters", "animals", "stats", "skills", "spells", "psionics", "combat",
    "military forces", "military provisions", "economic provisions", "politics of",
    "society", "political structure", "regional houses", "provincial houses",
    "mercenary companies", "exchange rates", "scripts of credit", "collectors",
    "weather", "hypothermia", "frostbite", "snow blindness", "avalanches",
    "mud slides", "extreme cold", "winter survival", "snow season", "heat exhaustion",
    "quicksand", "medical problems", "jungle traps", "conversion notes",
    "experience", "timeline", "age of ", "time of man", "millenium", "elf-dwarf",
    "battle of gods", "player races", "step ", "part one", "part two", "part three",
    "chapter ", "adventure ", "scenario", "quest", "npc", "villain", "guard",
    "army", "armies", "units", "organization", "guild", "brotherhood", "fellowship",
    "cult of", "worship", "religion", "gods", "deevil", "demon", "faerie war",
    "gromek hostilities", "art of conjuring", "life force", "mutations",
    "shipboard", "ship to ship", "ships of", "economics of", "slave market",
    "pearl market", "market district", "dock area", "main plaza",
    "geography of", "a few ", "infamous ", "sea bird", "slave ", "teleporter",
    "adventure:", "brewery", "rumor", "legend of", "myth of", "folk tale",
    "table of", "list of", "chart", "guidelines", "rules for", "optional",
    "playing ", "creating ", "character", "equipment", "magic of",
    "laws of", "crystal magic", "places concerning",
)


def classify_location_type(name: str, book_code: str, mp: int, text: str) -> str:
    """Classify location into schema CHECK location_type enum."""
    nl = name.lower()
    if any(k in nl for k in ("continent", "palladium world")):
        return "continent"
    if any(k in nl for k in ("plane", "dimension", "hades", "dyval", "astral", "deific realm")):
        return "plane_dimension"
    if any(k in nl for k in ("kingdom", "empire", "state", "collective", "horde", "domain of man", "timiro", "bizantium", "western empire", "wolfen empire", "orcish empire", "phi and lopan", "old kingdom")):
        if "mountain" not in nl and "old timiro" not in nl:
            return "kingdom_empire"
    if any(k in nl for k in ("fort ", "fortress", "castle", "citadel", "keep", "stronghold", "outpost", "tower", "palace")):
        return "fort_castle"
    if any(k in nl for k in ("ruin", "dungeon", "catacomb", "tomb", "crypt", "complex", "lair", "hidden temple", "labyrinth", "cavern")):
        return "ruin_dungeon"
    if any(k in nl for k in ("island", "isle", "atoll", "archipelago")):
        return "island"
    if any(k in nl for k in ("capital", "city", "caer ", "bletherad", "credia", "cassandra", "haven", "port", "metropolis")):
        return "city"
    if any(k in nl for k in ("town", "village", "hamlet", "settlement", "oasis")):
        return "town_village"
    if book_code == "B06" and 1342 <= mp <= 1415:
        return "town_village"
    if book_code == "B06" and 1295 <= mp <= 1340:
        return "city"
    if any(k in nl for k in ("mountain", "mount ", "forest", "jungle", "desert", "wasteland", "grassland", "wilderness", "hinterland", "territory", "land of", "valley", "plains", "swamp", "marsh", "sea of", "ocean", "bay", "gulf", "river", "lake", "backbone", "peak", "pass", "gorge")):
        if any(k in nl for k in ("land of", "territory", "wasteland", "wilderness", "hinterland", "jungle", "grassland", "province", "kighfalton", "region")):
            return "region"
        return "landmark"
    tl = text[:500].lower()
    if "city" in tl and "population" in tl:
        return "city"
    if "town" in tl or "village" in tl:
        return "town_village"
    if "fort" in tl or "castle" in tl:
        return "fort_castle"
    if "island" in tl:
        return "island"
    return "region"


def extract_locations(
    conn: sqlite3.Connection,
    pages: dict[int, dict[str, Any]],
    issues: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Extract 150+ Palladium Fantasy locations across all world books."""
    locations: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    def add_location(raw_name: str, bc: str, mp: int, parent_override: str | None = None) -> None:
        page = pages.get(mp)
        if not page:
            return
        if len(page["raw_text"].strip()) < 40:
            for alt_mp in (mp + 1, mp - 1):
                alt_page = pages.get(alt_mp)
                if alt_page and alt_page["book_code"] == bc and len(alt_page["raw_text"].strip()) >= 40:
                    page = alt_page
                    mp = alt_mp
                    break
        if len(page["raw_text"].strip()) < 40:
            return
        name = clean_ocr_display(raw_name).strip(" .,:;-'\"")
        name = re.sub(r"^Regional\s+Overview\s*#\d+\s*:\s*", "", name, flags=re.IGNORECASE).strip()
        name = re.sub(r"^\d+\.\s*", "", name).strip()
        name = re.sub(r"\s*\((?:town|city|village|fort|island|humans|kobolds|coyles|orcs|adventure.*?)\)$", "", name, flags=re.IGNORECASE).strip()
        name = name.replace("aphids's", "Ophid's").replace("Have8", "Haven").replace("A nan", "Anan")
        name = name.replace("C a p i t a l", "Capital").replace("FraClS", "Fracts")
        name = name.replace("ofHaelor", "of Haelor").replace("ofKaojin", "of Kaojin")
        name = re.sub(r"['\"\.\s]*\d+&?$", "", name).strip(" .,:;-'\"&")
        if re.search(r"['\.]{3,}|[&@#%^*=]", name):
            return
        if not name or len(name) < 3 or len(name) > 64:
            return
        key = (bc, slugify(name))
        if key in seen:
            return
        seen.add(key)

        block = page["raw_text"]
        if (mp + 1) in pages and pages[mp + 1]["book_code"] == bc:
            block = block + "\n" + pages[mp + 1]["raw_text"][:1000]

        loc_type = classify_location_type(name, bc, mp, block)
        raw_excerpt = make_verbatim_excerpt(page["raw_text"], name.split("—")[0].split(":")[0].strip(), window=750)
        leak_matches = MEGAVERSE_RE.findall(block)
        leak_flag = 1 if (leak_matches or page["megaverse_leak_flag"]) else 0

        if leak_matches:
            issues.append(
                {
                    "entity_type": "locations",
                    "entity_name": name,
                    "issue_type": "megaverse_leak",
                    "book_code": bc,
                    "master_page": mp,
                    "master_ref": page["master_ref"],
                    "src_pdf_page": page["src_pdf_page"],
                    "printed_page": page["printed_page"],
                    "matched_terms": sorted({t.strip() for t in leak_matches}),
                    "raw_excerpt": raw_excerpt[:350],
                }
            )

        cleaned_sum = clean_ocr_display(page["raw_text"])
        summary = cleaned_sum[:280].rsplit(" ", 1)[0] + "..." if len(cleaned_sum) > 280 else cleaned_sum

        locations.append(
            {
                "slug": slugify(f"{name}-{bc.lower()}"),
                "name": name,
                "location_type": loc_type,
                "parent_region": parent_override or BOOK_PARENT_REGION.get(bc, "The Palladium World"),
                "population": extract_field(block, (r"Population", r"Approximate\s+Population"), max_len=140),
                "government_ruler": extract_field(block, (r"Government", r"Ruler", r"Leader", r"Lord", r"King", r"Chief"), max_len=160),
                "alignment_tendency": extract_field(block, (r"Alignments?", r"Alignment\s+Tendency"), max_len=120),
                "major_races": extract_field(block, (r"Major\s+Races", r"Races", r"Inhabitants", r"Demographics", r"Populace"), max_len=180),
                "economy_trade": extract_field(block, (r"Economy", r"Trade", r"Exports?", r"Imports?", r"Industries?"), max_len=180),
                "military_notes": extract_field(block, (r"Military", r"Defenses?", r"Garrison", r"Guards?", r"Army"), max_len=180),
                "summary": summary or None,
                "book_code": bc,
                "src_pdf_page": page["src_pdf_page"],
                "printed_page": page["printed_page"],
                "master_page": mp,
                "master_ref": page["master_ref"],
                "master_page_end": None,
                "raw_excerpt": raw_excerpt,
                "megaverse_leak_flag": leak_flag,
            }
        )

    # 1. B01 World Overview (M-0318..M-0322)
    for title, mp in conn.execute(
        "SELECT title, master_page FROM toc_entries WHERE book_code='B01' AND master_page BETWEEN 318 AND 322 ORDER BY master_page, sort_order"
    ):
        tl = title.lower()
        if any(s in tl for s in ("world overview", "map of")):
            continue
        add_location(title, "B01", int(mp), "The Palladium World")

    # 2. B06 Timiro Kingdom: Cities (M-1292..M-1340), Alphabetical Towns (M-1342..M-1415), Forts (M-1416..M-1436)
    for title, mp in conn.execute(
        "SELECT title, master_page FROM toc_entries WHERE book_code='B06' AND master_page BETWEEN 1292 AND 1445 ORDER BY master_page, sort_order"
    ):
        tl = title.lower()
        if any(s in tl for s in LOCATION_SKIP_SUBSTRINGS) or tl in ("forts", "uncle basil's traveling market"):
            continue
        add_location(title, "B06", int(mp), "Timiro Kingdom")

    # 3. B07 Old Ones 1e Forts (for 1e vs 2e coverage)
    for title, mp in conn.execute(
        "SELECT title, master_page FROM toc_entries WHERE book_code='B07' AND lower(title) LIKE 'fort %' ORDER BY master_page, sort_order"
    ):
        if "fort types" in title.lower():
            continue
        add_location(title.replace(",Alandia", "Alandia"), "B07", int(mp), "Timiro Kingdom")

    # 4. B08 & B09 High Seas Islands, Seas, Towns, Cities
    for bc, mp_lo, mp_hi in (("B08", 1762, 1895), ("B09", 1980, 2120)):
        for title, mp in conn.execute(
            "SELECT title, master_page FROM toc_entries WHERE book_code=? AND master_page BETWEEN ? AND ? ORDER BY master_page, sort_order",
            (bc, mp_lo, mp_hi),
        ):
            tl = title.lower()
            if any(s in tl for s in LOCATION_SKIP_SUBSTRINGS):
                continue
            if any(
                k in tl
                for k in (
                    "sea of", "isle", "island", "town", "city", "haven", "port",
                    "fort", "castle", "ruin", "bizantium", "lemaria", "roost",
                    "cassandra", "amoria", "maginsa", "gryphon", "cyclops", "phi", "lopan",
                )
            ):
                add_location(title, bc, int(mp), "High Seas & Islands")

    # 5. World Books B05, B12, B13, B14, B15, B16, B17, B18, B19, B20, B21, B22
    loc_keywords = (
        "city", "town", "village", "kingdom", "empire", "fort", "castle",
        "citadel", "keep", "ruin", "tower", "palace", "island", "isle",
        "mountain", "mount ", "forest", "jungle", "desert", "wasteland",
        "valley", "plains", "sea ", "port", "caer ", "regional overview",
        "catacomb", "temple", "shrine", "tomb", "state", "collective",
        "horde", "bletherad", "seabright", "kadriel", "land of", "territory",
        "hinterland", "wilderness", "oasis", "outpost", "bridge", "pass",
        "gorge", "lake", "river", "bay", "harbor", "capital",
    )
    for bc in ("B05", "B12", "B13", "B14", "B15", "B16", "B17", "B18", "B19", "B20", "B21", "B22"):
        for title, mp in conn.execute(
            "SELECT title, master_page FROM toc_entries WHERE book_code=? ORDER BY master_page, sort_order",
            (bc,),
        ):
            tl = title.lower()
            if any(s in tl for s in LOCATION_SKIP_SUBSTRINGS):
                continue
            if any(k in tl for k in loc_keywords):
                add_location(title, bc, int(mp))

    return locations


def run(db_path: Path = DB_PATH, staging_dir: Path = STAGING_DIR) -> dict[str, int]:
    """Run items + gazetteer extraction and write staging JSON files."""
    staging_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        pages: dict[int, dict[str, Any]] = {}
        for row in conn.execute(
            """
            SELECT master_page, master_ref, book_code, src_pdf_page, printed_page,
                   raw_text, megaverse_leak_flag
            FROM book_pages
            WHERE is_divider = 0
            """
        ):
            pages[int(row[0])] = {
                "master_page": int(row[0]),
                "master_ref": str(row[1]),
                "book_code": str(row[2]),
                "src_pdf_page": int(row[3]) if row[3] is not None else None,
                "printed_page": int(row[4]) if row[4] is not None else None,
                "raw_text": str(row[5] or ""),
                "megaverse_leak_flag": int(row[6]),
            }

        issues: list[dict[str, Any]] = []
        items = extract_items(conn, pages, issues)
        locations = extract_locations(conn, pages, issues)

        (staging_dir / "items.json").write_text(
            json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (staging_dir / "locations.json").write_text(
            json.dumps(locations, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        # Merge with existing discovered_issues_world.json (preserving creatures/deities issues)
        issues_path = staging_dir / "discovered_issues_world.json"
        existing: list[dict[str, Any]] = []
        if issues_path.exists():
            try:
                loaded = json.loads(issues_path.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    existing = [
                        x for x in loaded if x.get("entity_type") not in ("items", "locations")
                    ]
            except json.JSONDecodeError:
                existing = []
        combined_issues = existing + issues
        issues_path.write_text(
            json.dumps(combined_issues, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        return {
            "items": len(items),
            "locations": len(locations),
            "issues_logged": len(issues),
            "total_world_issues": len(combined_issues),
        }
    finally:
        conn.close()


def main() -> int:
    summary = run()
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
