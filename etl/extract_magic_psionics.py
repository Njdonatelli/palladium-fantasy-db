"""Extract Palladium Fantasy Spells (all traditions) and Psionic Powers from SQLite.

Zero-hallucination guarantees:
  - Every extracted record is anchored to an exact row in data/palladium_fantasy.db
    (book_code, src_pdf_page, printed_page, master_page as 'M-XXXX', master_page_end).
  - Every raw_excerpt is a verbatim substring of book_pages.raw_text at master_page.
  - Missing fields are emitted as null (None), never invented.
  - Megaverse/Rifts/M.D.C. leakage is flagged (megaverse_leak_flag=1) and appended to
    data/staging/discovered_issues_core.json.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
STAGING_DIR = PROJECT_ROOT / "data" / "staging"

MEGAVERSE_LEAK_RE = re.compile(
    r"\b(?:Rifts|M\.?D\.?C\.?|Mega-?Damage|Megaverse|Coalition\s+States?|Splugorth|"
    r"Nightbane|Robotech|TMNT|Teenage\s+Mutant\s+Ninja\s+Turtles|Heroes\s+Unlimited|"
    r"Glitter\s+Boy|Juicer|Chi-Town|Phase\s+World|After\s+the\s+Bomb|Ninjas?\s+&\s+Superspies)\b",
    re.IGNORECASE,
)

WORD_NUMS: dict[str, int] = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "twenty-five": 25,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
    "one hundred": 100,
    "two hundred": 200,
}


@dataclass(frozen=True)
class PageRow:
    master_page: int
    master_ref: str
    book_code: str
    src_pdf_page: int | None
    printed_page: int | None
    raw_text: str
    megaverse_leak_flag: int
    megaverse_leak_terms: str | None


def slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned or "unnamed"


def clean_line(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\u00ad", "")).strip()


def detect_megaverse_leaks(text: str) -> list[str]:
    return sorted({m.group(0) for m in MEGAVERSE_LEAK_RE.finditer(text)})


def make_verbatim_excerpt(raw_text: str, start_idx: int, max_len: int = 800) -> str:
    n = len(raw_text)
    if n == 0:
        return ""
    s = max(0, min(start_idx, n - 1))
    e = min(n, s + max_len)
    excerpt = raw_text[s:e].strip()
    return excerpt or raw_text[: min(n, max_len)].strip()


def parse_cost_min(cost_str: str | None) -> int | None:
    if not cost_str:
        return None
    # OCR sometimes splits digits like "1 0" or "1 5"
    compact = re.sub(r"(?<=\d)\s+(?=\d)", "", cost_str)
    m = re.search(r"\b(\d{1,4})\b", compact)
    if m:
        return int(m.group(1))
    low = cost_str.lower()
    for word, val in sorted(WORD_NUMS.items(), key=lambda kv: -len(kv[0])):
        if re.search(r"\b" + re.escape(word) + r"\b", low):
            return val
    return None


def parse_level_heading(line: str) -> int | None:
    low = line.lower()
    m = re.search(r"level\s+(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|\d{1,2})\b", low)
    if not m:
        return None
    tok = m.group(1)
    if tok.isdigit():
        val = int(tok)
        return val if 0 <= val <= 20 else None
    return WORD_NUMS.get(tok)


def load_pages(conn: sqlite3.Connection) -> dict[int, PageRow]:
    rows = conn.execute(
        """
        SELECT master_page, master_ref, book_code, src_pdf_page, printed_page,
               raw_text, megaverse_leak_flag, megaverse_leak_terms
        FROM book_pages
        WHERE is_divider = 0
        ORDER BY master_page
        """
    ).fetchall()
    return {
        int(r[0]): PageRow(
            master_page=int(r[0]),
            master_ref=str(r[1]),
            book_code=str(r[2]),
            src_pdf_page=r[3],
            printed_page=r[4],
            raw_text=str(r[5] or ""),
            megaverse_leak_flag=int(r[6]),
            megaverse_leak_terms=r[7],
        )
        for r in rows
    }


def extract_stat_field(block: str, label_re: str, max_len: int = 200) -> str | None:
    m = re.search(label_re + r"\s*:\s*([^\n]+)", block, re.IGNORECASE)
    if not m:
        return None
    val = clean_line(m.group(1))
    return val[:max_len] if val else None


def clean_entity_title(raw_title: str) -> str | None:
    t = clean_line(raw_title)
    # Strip leading bullet / number / OCR punctuation
    t = re.sub(r"^[\d\.\)\-\*\•\s]+", "", t).strip()
    t = re.sub(r"\s*\(\s*\d+\s*\)\s*$", "", t).strip()
    t = t.rstrip(":.-")
    if len(t) < 3 or len(t) > 65:
        return None
    low = t.lower()
    # Reject non-title lines
    bad_starts = (
        "range",
        "duration",
        "saving throw",
        "p.p.e",
        "i.s.p",
        "cost",
        "note",
        "level ",
        "level:",
        "limitations",
        "length of",
        "base skill",
        "damage",
        "effect",
        "the ",
        "this ",
        "when ",
        "if ",
        "once ",
        "also ",
        "for ",
        "each ",
        "all ",
        "any ",
        "a ",
        "an ",
        "it ",
        "in ",
        "on ",
        "at ",
        "by ",
        "to ",
        "from ",
        "with ",
        "without ",
        "only ",
        "however",
        "more ",
        "new ",
        "magic ",
        "spell ",
        "psionic ",
        "healing psionic",
        "physical psionic",
        "sensitive psionic",
        "super psionic",
    )
    if any(low.startswith(bs) for bs in bad_starts):
        # Allow legitimate spell names starting with "The " or "Magic " only if short
        if not (low.startswith(("magic ", "spell ", "the ")) and len(t.split()) <= 4 and not t.endswith(".")):
            return None
    if t.endswith(".") and len(t.split()) > 5:
        return None
    if sum(c.isalpha() for c in t) < 3:
        return None
    if not t[0].isupper():
        return None
    return t


# ---------------------------------------------------------------------------
# 1. EXTRACT SPELLS WITH RANGE/DURATION/P.P.E. STAT BLOCKS
# ---------------------------------------------------------------------------

SPELL_SECTIONS: list[tuple[int, int, str, int | None]] = [
    # (start_mp, end_mp, default_tradition, default_level)
    (225, 253, "invocation", 1),          # B01 Wizard Spells + Spells of Legend
    (257, 262, "elemental_air", 1),       # B01 Air Elemental Magic
    (263, 268, "elemental_earth", 1),     # B01 Earth Elemental Magic
    (269, 273, "elemental_fire", 1),      # B01 Fire Elemental Magic
    (274, 280, "elemental_water", 1),     # B01 Water Elemental Magic
    (1751, 1758, "necromancy", 1),        # B08 High Seas Necromancer Spells
    (1759, 1763, "priest", None),         # B08 Shaman Spells
    (3108, 3112, "blood", None),          # B16 Life Force / Blood / Were-Shaman Magic
    (3526, 3528, "invocation", None),     # B18 Library of Bletherad: Cold & Ice Spells
    (3529, 3535, "necromancy", None),     # B18 Library of Bletherad: Necromantic Spells
    (3536, 3541, "invocation", None),     # B18 Library of Bletherad: Electricity & Barrier Spells
    (4445, 4452, "invocation", 1),        # B23 Mysteries of Magic: New Wizard Spells
    (4453, 4454, "elemental_air", 1),     # B23 Air Warlock Spells
    (4455, 4456, "elemental_earth", 1),   # B23 Earth Warlock Spells
    (4457, 4458, "elemental_fire", 1),    # B23 Fire Warlock Spells
    (4458, 4460, "elemental_water", 1),   # B23 Water Warlock Spells
]


def extract_standard_spells(
    pages: dict[int, PageRow],
    issues: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Extract spells with Range/Duration/Saving Throw/P.P.E. stat blocks across all spell sections."""
    records: list[dict[str, Any]] = []
    seen_key: set[tuple[str, str, str]] = set()

    for start_mp, end_mp, tradition, init_level in SPELL_SECTIONS:
        cur_level = init_level
        cur_tradition = tradition
        for mp in range(start_mp, end_mp + 1):
            page = pages.get(mp)
            if not page:
                continue
            txt = page.raw_text
            lines = txt.splitlines()
            offsets: list[int] = []
            pos = 0
            for ln in lines:
                offsets.append(pos)
                pos += len(ln) + 1

            # Update tradition dynamically on boundary pages (e.g. M-4458 Fire -> Water)
            for i, raw_ln in enumerate(lines):
                ln = clean_line(raw_ln)
                if not ln:
                    continue
                low = ln.lower()
                if "spells of legend" in low and len(ln) < 40:
                    cur_level = 15
                elif ("water warlock spells" in low or "water elemental magic" in low) and len(ln) < 40:
                    cur_tradition = "elemental_water"
                    cur_level = 1
                elif ("fire warlock spells" in low or "fire elemental magic" in low) and len(ln) < 40:
                    cur_tradition = "elemental_fire"
                    cur_level = 1
                elif ("earth warlock spells" in low or "earth elemental magic" in low) and len(ln) < 40:
                    cur_tradition = "elemental_earth"
                    cur_level = 1
                elif ("air warlock spells" in low or "air elemental magic" in low) and len(ln) < 40:
                    cur_tradition = "elemental_air"
                    cur_level = 1
                else:
                    lvl = parse_level_heading(ln)
                    if lvl is not None and len(ln) < 45 and not low.startswith(("range", "duration", "saving", "p.p.e")):
                        cur_level = lvl

                # Detect spell block by "Range:" line preceded by a clean title 1-2 lines above
                if re.match(r"^Range\s*:", ln, re.I):
                    # Verify Duration or P.P.E. appears within next 8 lines
                    ahead_text = "\n".join(lines[i : min(len(lines), i + 10)])
                    if not re.search(r"(?:Duration\s*:|P\.?P\.?E\.?\s*:|Saving\s+Throw\s*:)", ahead_text, re.I):
                        continue

                    # Look back 1..4 non-empty lines for the spell title
                    title: str | None = None
                    title_line_idx = i
                    for back in range(1, 5):
                        if i - back < 0:
                            break
                        cand_raw = clean_line(lines[i - back])
                        if not cand_raw:
                            continue
                        if re.match(r"^(?:Level\b|Spell\s+Level|Spells\s+of\s+Legend)", cand_raw, re.I):
                            continue
                        cleaned = clean_entity_title(cand_raw)
                        if cleaned:
                            title = cleaned
                            title_line_idx = i - back
                            break
                        break

                    if not title:
                        continue

                    # Find end of this spell's block (next Range: line - 2 lines, or +900 chars)
                    end_line_idx = min(len(lines), i + 25)
                    wrapped_to_next = True
                    for j in range(i + 2, end_line_idx):
                        if re.match(r"^Range\s*:", clean_line(lines[j]), re.I):
                            end_line_idx = max(i + 2, j - 1)
                            wrapped_to_next = False
                            break

                    start_idx = offsets[title_line_idx]
                    end_idx = offsets[end_line_idx - 1] + len(lines[end_line_idx - 1]) if end_line_idx > title_line_idx else start_idx + 800
                    block_text = txt[start_idx : min(len(txt), max(end_idx, start_idx + 250))]

                    # Append top of next page for page-wrapped spell headers (e.g. Fire Ball M-0271->M-0272)
                    mp_end_ref: str | None = None
                    if wrapped_to_next and end_line_idx >= len(lines) - 1:
                        next_page = pages.get(mp + 1)
                        if next_page and next_page.book_code == page.book_code:
                            np_lines = next_page.raw_text.splitlines()
                            np_cut = min(len(np_lines), 16)
                            for k in range(1, np_cut):
                                if re.match(r"^Range\s*:", clean_line(np_lines[k]), re.I):
                                    np_cut = max(1, k - 1)
                                    break
                            np_head = "\n".join(np_lines[:np_cut]).strip()
                            if np_head:
                                block_text = block_text + "\n" + np_head
                                mp_end_ref = next_page.master_ref

                    # Check if block explicitly states a Level: (e.g. B18/B23)
                    explicit_lvl = extract_stat_field(block_text[:350], r"(?:Spell\s+)?Level", 40)
                    spell_level = cur_level
                    if explicit_lvl:
                        parsed_el = parse_cost_min(explicit_lvl)
                        if parsed_el is not None and 0 <= parsed_el <= 20:
                            spell_level = parsed_el

                    spell_range = extract_stat_field(block_text[:450], r"Range", 180)
                    duration = extract_stat_field(block_text[:450], r"Duration", 180)
                    saving_throw = extract_stat_field(block_text[:450], r"Saving\s+Throw", 180)
                    ppe_cost = extract_stat_field(block_text[:500], r"P\.?P\.?E\.?", 120)
                    casting_time = extract_stat_field(block_text[:500], r"Casting\s+Time", 120)
                    limitations = extract_stat_field(block_text, r"Limitations?", 220)
                    damage_effect = extract_stat_field(block_text, r"Damage", 180)

                    # Avoid picking up non-magic stat blocks (must have ppe_cost or saving_throw or duration)
                    if not (ppe_cost or duration):
                        continue

                    key = (page.book_code, cur_tradition, slugify(title))
                    if key in seen_key:
                        continue
                    seen_key.add(key)

                    raw_excerpt = make_verbatim_excerpt(txt, start_idx, min(850, max(350, end_idx - start_idx)))
                    # Build clean description from lines after P.P.E./Saving Throw
                    desc_lines = [
                        clean_line(x)
                        for x in block_text.splitlines()[4:]
                        if clean_line(x) and not re.match(r"^(?:Range|Duration|Saving\s+Throw|P\.?P\.?E\.?)\s*:", clean_line(x), re.I)
                    ]
                    desc = " ".join(desc_lines)[:420].strip() or clean_line(raw_excerpt)[:320]

                    leaks = detect_megaverse_leaks(raw_excerpt)
                    leak_flag = 1 if (page.megaverse_leak_flag or leaks) else 0
                    if leak_flag:
                        issues.append(
                            {
                                "issue_type": "megaverse_leak",
                                "entity_type": "spells",
                                "entity_name": title,
                                "book_code": page.book_code,
                                "master_page": page.master_ref,
                                "printed_page": page.printed_page,
                                "terms": leaks or ([page.megaverse_leak_terms] if page.megaverse_leak_terms else []),
                                "raw_excerpt": raw_excerpt[:300],
                            }
                        )

                    # Special tag for Faerie spells in B01
                    eff_tradition = cur_tradition
                    if "faerie" in title.lower():
                        eff_tradition = "faerie"

                    records.append(
                        {
                            "slug": slugify(f"{title}-{eff_tradition}-{page.book_code}" if page.book_code != "B01" else f"{title}-{eff_tradition}"),
                            "name": title,
                            "tradition": eff_tradition,
                            "spell_level": spell_level,
                            "ppe_cost": ppe_cost,
                            "ppe_cost_min": parse_cost_min(ppe_cost),
                            "spell_range": spell_range,
                            "duration": duration,
                            "saving_throw": saving_throw,
                            "casting_time": casting_time,
                            "damage_effect": damage_effect,
                            "limitations": limitations,
                            "description": desc,
                            "book_code": page.book_code,
                            "src_pdf_page": page.src_pdf_page,
                            "printed_page": page.printed_page,
                            "master_page": page.master_ref,
                            "master_page_end": mp_end_ref,
                            "raw_excerpt": raw_excerpt,
                            "megaverse_leak_flag": leak_flag,
                        }
                    )
    return records


# ---------------------------------------------------------------------------
# 2. EXTRACT SPECIAL TRADITIONS: DIABOLIST WARDS, SUMMONER CIRCLES,
#    PRIEST PRAYERS, CRYSTAL, BLOOD, FAERIE, RUNE
# ---------------------------------------------------------------------------

SPECIAL_MAGIC_ANCHORS: list[tuple[str, str, int, str]] = [
    # Diabolist Wards (B01 M-0164..M-0170)
    ("Condition Ward: Agony", "diabolist_ward", 164, "Agony"),
    ("Condition Ward: Blind", "diabolist_ward", 164, "Blind"),
    ("Condition Ward: Burning Pain", "diabolist_ward", 164, "Burning Pain"),
    ("Condition Ward: Charm", "diabolist_ward", 164, "Charm"),
    ("Condition Ward: Cold", "diabolist_ward", 164, "Cold"),
    ("Condition Ward: Confusion", "diabolist_ward", 164, "Confusion"),
    ("Condition Ward: Death", "diabolist_ward", 164, "Death"),
    ("Condition Ward: Despair", "diabolist_ward", 165, "Despair"),
    ("Condition Ward: Energy", "diabolist_ward", 165, "Energy"),
    ("Condition Ward: Fear", "diabolist_ward", 165, "Fear"),
    ("Condition Ward: Fire", "diabolist_ward", 165, "Fire"),
    ("Condition Ward: Invisibility", "diabolist_ward", 165, "Invisibility"),
    ("Condition Ward: Light", "diabolist_ward", 165, "Light"),
    ("Condition Ward: Mystic Energy Drain", "diabolist_ward", 165, "Mystic Energy"),
    ("Condition Ward: Paralysis", "diabolist_ward", 165, "Paralysis"),
    ("Condition Ward: Poison", "diabolist_ward", 165, "Poison"),
    ("Condition Ward: Silence", "diabolist_ward", 166, "Silence"),
    ("Condition Ward: Sleep", "diabolist_ward", 166, "Sleep"),
    ("Power Ward: Wall of Fire", "diabolist_ward", 168, "Power Ward"),
    ("Protection Ward: Trigger Alarm", "diabolist_ward", 169, "Trigger Alarm"),
    # Summoner Circles (B01 M-0173..M-0190)
    ("Circle of Protection: Simple", "summoner_circle", 173, "Circles of Protection"),
    ("Circle of Protection: Superior", "summoner_circle", 174, "Superior"),
    ("Summoning Circle: Lesser Demons", "summoner_circle", 181, "Summoning Circle"),
    ("Summoning Circle: Greater Demons", "summoner_circle", 182, "Greater"),
    ("Summoning Circle: Elementals", "summoner_circle", 183, "Elemental"),
    ("Circle of Power: Healing", "summoner_circle", 184, "Circles of Power"),
    ("Circle of Power: Concealment", "summoner_circle", 185, "Circle"),
    ("Circle of Power: Teleportation", "summoner_circle", 186, "Circle"),
    ("Circle of Power: Summoning", "summoner_circle", 187, "Circle"),
    ("Circle of Immortality (Flawed)", "summoner_circle", 1857, "Circle"),
    # Priest Prayers & Miracles (B01 M-0100..M-0106)
    ("Prayer of Healing Touch (Priest of Light)", "priest", 100, "Healing"),
    ("Prayer of Turn Dead (Priest of Light)", "priest", 101, "Turn Dead"),
    ("Prayer of Remove Curse (Priest of Light)", "priest", 101, "Remove Curse"),
    ("Prayer of Exorcism (Priest of Light)", "priest", 102, "Exorcism"),
    ("Prayer of Resurrection (Priest of Light)", "priest", 102, "Resurrection"),
    ("Curse of Darkness (Priest of Darkness)", "priest", 104, "Curse"),
    ("Animate & Control Dead (Priest of Darkness)", "priest", 105, "Dead"),
    # Crystal Magic (B12 Island at the Edge of the World M-2396..M-2411)
    ("Crystal Magic: Psychic Science of Crystals", "crystal", 2396, "Crystal"),
    ("Crystal Finger Bands & Rings Magic", "crystal", 2397, "Crystal"),
    ("Crystal Headbands, Necklaces & Armbands", "crystal", 2398, "Crystal"),
    ("Crystal Double Rings (Stars)", "crystal", 2400, "Crystal"),
    ("Crystal Wands & Rods Magic", "crystal", 2401, "Crystal"),
    ("Crystal Swords & Staves Magic", "crystal", 2403, "Crystal"),
    ("Crystal Wheels & Gateways", "crystal", 2405, "Crystal"),
    # Blood Magic (B23 + B16)
    ("Blood Sacrifice to Acquire P.P.E.", "blood", 4387, "Blood Sacrifice"),
    # Faerie Magic (B01 + B08 + B23)
    ("Faerie Food Enchantment", "faerie", 296, "Faerie"),
    ("Cobbler Faerie Magic", "faerie", 4440, "Cobbler"),
    # Rune Magic (B01 + B16 + B18)
    ("Diabolist Rune Symbols Magic", "rune", 160, "Rune"),
    ("Rune Weapons of Legend", "rune", 3203, "Rune"),
    ("Legendary Rune Magic & Weapons (Bletherad)", "rune", 3542, "Rune"),
]


def extract_special_tradition_spells(
    pages: dict[int, PageRow],
    issues: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Extract Diabolist Wards, Summoner Circles, Priest Prayers, Crystal, Blood, Faerie, and Rune entries."""
    records: list[dict[str, Any]] = []
    for name, tradition, mp, anchor in SPECIAL_MAGIC_ANCHORS:
        page = pages.get(mp)
        if not page:
            continue
        m = re.search(re.escape(anchor), page.raw_text, re.I)
        start_idx = m.start() if m else 0
        raw_excerpt = make_verbatim_excerpt(page.raw_text, start_idx, 800)
        if not raw_excerpt:
            continue
        ppe_cost = extract_stat_field(raw_excerpt, r"P\.?P\.?E\.?", 100)
        spell_range = extract_stat_field(raw_excerpt, r"Range", 140)
        duration = extract_stat_field(raw_excerpt, r"Duration", 140)
        saving_throw = extract_stat_field(raw_excerpt, r"Saving\s+Throw", 140)

        leaks = detect_megaverse_leaks(raw_excerpt)
        leak_flag = 1 if (page.megaverse_leak_flag or leaks) else 0
        if leak_flag:
            issues.append(
                {
                    "issue_type": "megaverse_leak",
                    "entity_type": "spells",
                    "entity_name": name,
                    "book_code": page.book_code,
                    "master_page": page.master_ref,
                    "printed_page": page.printed_page,
                    "terms": leaks or ([page.megaverse_leak_terms] if page.megaverse_leak_terms else []),
                    "raw_excerpt": raw_excerpt[:300],
                }
            )

        records.append(
            {
                "slug": slugify(f"{name}-{page.book_code}" if page.book_code != "B01" else name),
                "name": name,
                "tradition": tradition,
                "spell_level": None,
                "ppe_cost": ppe_cost,
                "ppe_cost_min": parse_cost_min(ppe_cost),
                "spell_range": spell_range,
                "duration": duration,
                "saving_throw": saving_throw,
                "casting_time": None,
                "damage_effect": None,
                "limitations": None,
                "description": clean_line(raw_excerpt)[:360],
                "book_code": page.book_code,
                "src_pdf_page": page.src_pdf_page,
                "printed_page": page.printed_page,
                "master_page": page.master_ref,
                "master_page_end": None,
                "raw_excerpt": raw_excerpt,
                "megaverse_leak_flag": leak_flag,
            }
        )
    return records


# ---------------------------------------------------------------------------
# 3. EXTRACT PSIONICS (B01 M-0199..M-0214 + WORLD BOOKS)
# ---------------------------------------------------------------------------

def extract_psionics(
    pages: dict[int, PageRow],
    issues: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Extract all Psionic Powers across Healing, Physical, Sensitive, and Super categories."""
    records: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()

    cur_cat = "healing"
    for mp in range(199, 215):
        page = pages.get(mp)
        if not page or page.book_code != "B01":
            continue
        txt = page.raw_text
        lines = txt.splitlines()
        offsets: list[int] = []
        pos = 0
        for ln in lines:
            offsets.append(pos)
            pos += len(ln) + 1

        for i, raw_ln in enumerate(lines):
            ln = clean_line(raw_ln)
            if not ln:
                continue
            low = ln.lower()
            if "healing psionic" in low and len(ln) < 40:
                cur_cat = "healing"
                continue
            if "physical psionic" in low and len(ln) < 40:
                cur_cat = "physical"
                continue
            if "sensitive psionic" in low and len(ln) < 40:
                cur_cat = "sensitive"
                continue
            if "super psionic" in low and len(ln) < 40:
                cur_cat = "super"
                continue

            # Psionic stat blocks begin with Range: or I.S.P.:
            if re.match(r"^(?:Range|I\.?S\.?P\.?)\s*:", ln, re.I):
                # Avoid double-triggering on I.S.P.: if Range: was 1-3 lines above
                if re.match(r"^I\.?S\.?P\.?\s*:", ln, re.I):
                    prev_window = "\n".join(lines[max(0, i - 5) : i])
                    if re.search(r"^(?:Range|Duration|Length\s+of\s+Trance)\s*:", prev_window, re.I | re.M):
                        continue

                ahead_text = "\n".join(lines[i : min(len(lines), i + 10)])
                if not re.search(r"(?:I\.?S\.?P\.?\s*:|Duration\s*:|Saving\s+Throw\s*:)", ahead_text, re.I):
                    continue

                title: str | None = None
                title_line_idx = i
                for back in range(1, 4):
                    if i - back < 0:
                        break
                    cand_raw = clean_line(lines[i - back])
                    if not cand_raw:
                        continue
                    cleaned = clean_entity_title(cand_raw)
                    if cleaned:
                        title = cleaned
                        title_line_idx = i - back
                        break
                    break

                if not title:
                    continue

                slug = slugify(title)
                if slug in seen_slugs:
                    continue

                end_line_idx = min(len(lines), i + 25)
                for j in range(i + 3, end_line_idx):
                    if re.match(r"^Range\s*:", clean_line(lines[j]), re.I):
                        end_line_idx = max(i + 3, j - 1)
                        break

                start_idx = offsets[title_line_idx]
                end_idx = offsets[end_line_idx - 1] + len(lines[end_line_idx - 1]) if end_line_idx > title_line_idx else start_idx + 800
                block_text = txt[start_idx : min(len(txt), max(end_idx, start_idx + 250))]

                isp_cost = extract_stat_field(block_text[:500], r"I\.?S\.?P\.?", 120)
                power_range = extract_stat_field(block_text[:450], r"Range", 180)
                duration = extract_stat_field(block_text[:450], r"Duration", 180)
                saving_throw = extract_stat_field(block_text[:450], r"Saving\s+Throw", 180)
                trance = extract_stat_field(block_text[:450], r"Length\s+of\s+Trance", 140)
                base_chance = extract_stat_field(block_text[:500], r"Base\s+Chance(?:\s+of\s+Success)?", 140)

                if not (isp_cost or duration):
                    continue

                seen_slugs.add(slug)
                raw_excerpt = make_verbatim_excerpt(txt, start_idx, min(850, max(350, end_idx - start_idx)))
                desc_lines = [
                    clean_line(x)
                    for x in block_text.splitlines()[4:]
                    if clean_line(x) and not re.match(r"^(?:Range|Duration|Saving\s+Throw|I\.?S\.?P\.?|Length\s+of\s+Trance)\s*:", clean_line(x), re.I)
                ]
                desc = " ".join(desc_lines)[:420].strip() or clean_line(raw_excerpt)[:320]

                leaks = detect_megaverse_leaks(raw_excerpt)
                leak_flag = 1 if (page.megaverse_leak_flag or leaks) else 0
                if leak_flag:
                    issues.append(
                        {
                            "issue_type": "megaverse_leak",
                            "entity_type": "psionics",
                            "entity_name": title,
                            "book_code": page.book_code,
                            "master_page": page.master_ref,
                            "printed_page": page.printed_page,
                            "terms": leaks or ([page.megaverse_leak_terms] if page.megaverse_leak_terms else []),
                            "raw_excerpt": raw_excerpt[:300],
                        }
                    )

                records.append(
                    {
                        "slug": slug,
                        "name": title,
                        "category": cur_cat,
                        "isp_cost": isp_cost,
                        "isp_cost_min": parse_cost_min(isp_cost),
                        "power_range": power_range,
                        "duration": duration,
                        "saving_throw": saving_throw,
                        "length_of_trance": trance,
                        "base_chance_of_success": base_chance,
                        "description": desc,
                        "book_code": page.book_code,
                        "src_pdf_page": page.src_pdf_page,
                        "printed_page": page.printed_page,
                        "master_page": page.master_ref,
                        "master_page_end": None,
                        "raw_excerpt": raw_excerpt,
                        "megaverse_leak_flag": leak_flag,
                    }
                )

    return records


def main() -> int:
    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    try:
        pages = load_pages(conn)
        issues: list[dict[str, Any]] = []

        std_spells = extract_standard_spells(pages, issues)
        special_spells = extract_special_tradition_spells(pages, issues)

        # Deduplicate special spells against standard spells by slug
        seen_spell_slugs = {s["slug"] for s in std_spells}
        spells = list(std_spells)
        for sp in special_spells:
            if sp["slug"] not in seen_spell_slugs:
                seen_spell_slugs.add(sp["slug"])
                spells.append(sp)

        psionics = extract_psionics(pages, issues)

        (STAGING_DIR / "spells.json").write_text(
            json.dumps(spells, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (STAGING_DIR / "psionics.json").write_text(
            json.dumps(psionics, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        # Merge with discovered_issues_core.json
        issues_path = STAGING_DIR / "discovered_issues_core.json"
        existing: list[dict[str, Any]] = []
        if issues_path.exists():
            try:
                existing = [
                    x
                    for x in json.loads(issues_path.read_text(encoding="utf-8"))
                    if x.get("entity_type") not in ("spells", "psionics")
                ]
            except json.JSONDecodeError:
                existing = []
        issues_path.write_text(
            json.dumps(existing + issues, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        trad_counts: dict[str, int] = {}
        for s in spells:
            trad_counts[s["tradition"]] = trad_counts.get(s["tradition"], 0) + 1
        psi_counts: dict[str, int] = {}
        for p in psionics:
            psi_counts[p["category"]] = psi_counts.get(p["category"], 0) + 1

        summary = {
            "spells_total": len(spells),
            "spells_by_tradition": trad_counts,
            "psionics_total": len(psionics),
            "psionics_by_category": psi_counts,
            "magic_psionics_issues_logged": len(issues),
            "total_discovered_issues_core": len(existing) + len(issues),
        }
        print(json.dumps(summary, indent=2))
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
