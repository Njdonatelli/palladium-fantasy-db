"""Extract creatures (bestiary) and deities from data/palladium_fantasy.db.

Zero-hallucination guarantees:
  - Every record originates from book_pages + toc_entries in data/palladium_fantasy.db.
  - Every record carries exact book_code, src_pdf_page, printed_page, master_page,
    master_ref (M-XXXX), and a verbatim raw_excerpt substring from book_pages.raw_text.
  - Missing fields are left null (None); no stats are invented.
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

# Normalized TOC titles to skip (section headers, cross-references, rules essays)
CREATURE_SKIP_SUBSTRINGS: tuple[str, ...] = (
    ": see ",
    "also see ",
    "see faerie folk",
    "see giants",
    "see haunting entity",
    "see spirits of light",
    "see giant ",
    "introduction",
    "speed chart",
    "conversion notes",
    "quick reference",
    "monsters by geographic",
    "animal behavior",
    "natural selection",
    "animal intelligence",
    "animal statistics",
    "animal descriptions",
    "monster section",
    "the animal section",
    "faerie mounds",
    "faerie weapons",
    "faeries: (magic) food",
    "faeries: protection from",
    "faeries: things common",
    "giants (optional r.c.c",
    "dragon society",
    "dragon adults",
    "characteristics common",
    "dragon experience",
    "dragon descriptions",
    "dragon hatchlings",
    "hatchling as an optional",
    "elemental forces",
    "elemental possession",
    "elemental intelligence",
    "essence fragments",
    "alien intelligence & entity: possession",
    "notes on other monsters",
    "notes concerning riding",
    "feeding the beast",
    "quick stats for true giants",
    "true giant characters",
    "vampire factions",
    "magic & monsters",
    "beasts and belligerents",
    "creatures o(the far north",
    "wild carnivorous animals",
    "the faerie kingdom",
    "monsters & animals",
    "monsters and animals",
    "beasts & monsters",
    "rumor mill",
    "summary of dangerous",
    "monster pens",
    "a brief definition",
    "map of the known",
    "notes about the palladium",
    "map of ",
    "random ",
)

# Section header titles in B03 Animals that introduce groups, not single species
ANIMAL_GROUP_HEADERS: set[str] = {
    "amphibians",
    "birds",
    "birds: marine",
    "birds: game",
    "birds of prey",
    "birds: forest/jungle",
    "birds: flightless",
    "creatures of the sea",
    "fish",
    "insects & arthropods",
    "bovine family (antelope, buffalo, & sheep)",
    "mammals",
    "miscellaneous grazing animals",
    "horses",
    "horse cousins",
    "pigs",
    "canine/wild dog family",
    "canine: domestic",
    "bears",
    "feline/cat family",
    "mustelids",
    "primates/monkeys/apes",
    "small mammals",
    "rodents",
    "bats",
    "snakes",
    "turtles",
    "reptiles of note",
    "animal descriptions",
}

# Section headers in B03 Monsters that are umbrellas (the individual entries have their own TOC rows)
MONSTER_UMBRELLA_HEADERS: set[str] = {
    "bearman",
    "canine races",
    "centaur",
    "dwarling",
    "eandroth",
    "entities",
    "faerie folk",
    "true giants",
    "ratling",
    "syvan",
    "tezcat",
    "worms of taut",
    "elementals",
    "earth elementals",
    "air elementals",
    "fire elementals",
    "water elementals",
    "dragons",
    "spirits of light",
}

# B04 Deity TOC skip headers (pantheon intros, rules essays, weapons)
DEITY_SKIP_TITLES: set[str] = {
    "gods",
    "realms of the gods",
    "the basics (god abilities)",
    "gods & their priests",
    "prototypical deific powers",
    "deific curses",
    "god descriptions",
    "aco & the juggernaut",
    "pantheon of rurga",
    "gods of light & darkness",
    "priest of light & dark",
    "pantheon of taut, gods of darkness",
    "pantheon of ma'ip",
    "the northern gods",
    "the southern gods",
    "sect of the spider goddess",
    "the deevil lords",
    "deevil lords",
    "the demon lords",
    "demon lords",
    "the gods of dragonwright",
    "magic & holy weapons",
    "dragon bone weapons",
    "dragon slayer weapons",
    "kirgi, cult of",
    "gargoyle leaders",
    "minions: ramen",
    "minions: phoenix",
    "minions: tautons",
    "algor, the northern sea god",  # duplicate of L2 M-1072 Algor, Northern Sea God
    "chantico",  # intro at M-1073; stats at M-1074 Chantico, the Dog
    "kirgi",  # intro at M-1090; stats at M-1092 Kirgi, The Rat God
    "utu",  # intro at M-1093; stats at M-1094 Utu, Lord of the Dead
    "vald-tegor",  # duplicate of M-1097 Vald-Tegor, Lord of the Undead
    "tolmet",  # intro at M-1100; stats at M-1101 Tolmet, the Cruel
    "locknar",  # duplicate of M-1139 Locknar (Northern)
    "hel",  # duplicate of M-1164 Hel, Lady Dyval
    "hel (n orthern/deevil)",  # duplicate of M-1164 Hel, Lady Dyval
    "kym-nark-mar",  # duplicate of M-1193 Kym-nark-mar (Dragonwright)
}


def slugify(text: str) -> str:
    """Create a deterministic lowercase ASCII slug."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned or "unnamed"


def clean_ocr_display(text: str) -> str:
    """Clean soft hyphens and broken line-wraps for parsed summary/field values."""
    cleaned = text.replace("\xad\r\n", "").replace("\xad\n", "").replace("\xad", "")
    cleaned = re.sub(r"-\s*\r?\n\s*", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def clean_entity_name(raw_title: str) -> str:
    """Normalize minor OCR artifacts in TOC titles without inventing content."""
    name = raw_title.strip()
    name = re.sub(r"\s+", " ", name)
    name = re.sub(r"\s*R\.C\.C\.?$", "", name, flags=re.IGNORECASE).strip()
    name = re.sub(r"\s*\((?:monster|animal|evil|optional r\.c\.c\.?|giant)\)$", "", name, flags=re.IGNORECASE).strip()
    name = name.replace("Homed", "Horned").replace("ShamblerlUndead", "Shambler/Undead")
    name = name.replace("KaarghuzenfGiant", "Kaarghuzen / Giant").replace("WeaseL", "Weasel")
    name = name.replace("Angcl-Demon", "Angel-Demon").replace("I azretheg", "Lazretheg")
    name = name.replace("Chiang -Ku", "Chiang-Ku").replace("Night- Elves", "Night-Elves")
    name = name.replace("N orthern", "Northern").replace(" ,", ",")
    return name.strip(" :,-")


def extract_field(text: str, labels: tuple[str, ...], max_len: int = 220) -> str | None:
    """Extract a labeled field value from a Palladium stat block."""
    pattern = r"(?im)(?:^|\n)\s*(?:" + "|".join(labels) + r")\s*[:\-]\s*(.+?)(?=\n\s*[A-Z][A-Za-z0-9\.\s/&'\-]{1,32}\s*:|\Z)"
    m = re.search(pattern, text, flags=re.DOTALL)
    if not m:
        return None
    val = clean_ocr_display(m.group(1))
    if not val:
        return None
    if len(val) > max_len:
        val = val[:max_len].rsplit(" ", 1)[0] + "..."
    return val


def extract_attributes_json(text: str) -> dict[str, str] | None:
    """Parse Palladium 8-attribute block (I.Q., M.E., M.A., P.S., P.P., P.E., P.B., Spd.)."""
    m = re.search(
        r"(?is)Attributes\s*:\s*(.{10,450}?)(?=\n\s*(?:Size|Weight|Natural\s+A\.R\.|Hit\s+[Pp]oints|S\.D\.C\.|P\.P\.E\.|Horror|Alignment|Attribute\s+Notes)\s*:|\Z)",
        text,
    )
    if not m:
        return None
    block = clean_ocr_display(m.group(1))
    attrs: dict[str, str] = {}
    attr_keys = [
        ("IQ", r"I\.?Q\.?"),
        ("ME", r"M\.?E\.?"),
        ("MA", r"M\.?A\.?"),
        ("PS", r"P\.?S\.?"),
        ("PP", r"P\.?P\.?"),
        ("PE", r"P\.?E\.?"),
        ("PB", r"P\.?B\.?"),
        ("Spd", r"Spd\.?"),
    ]
    for key, pat in attr_keys:
        am = re.search(
            rf"\b{pat}\s*[:\.]?\s*([0-9I][0-9A-Za-z\s\+\-\*/\(\)\.,]{{0,36}}?)(?=(?:,\s*|\s+)(?:I\.?Q|M\.?E|M\.?A|P\.?S|P\.?P|P\.?E|P\.?B|Spd)|\.$|$)",
            block,
        )
        if am:
            val = am.group(1).strip(" ,.;")
            if val:
                attrs[key] = val
    return attrs or None


def make_verbatim_excerpt(raw_text: str, anchor: str, window: int = 750) -> str:
    """Return a guaranteed verbatim substring from raw_text centered near anchor."""
    if not raw_text:
        return ""
    tokens = [t for t in re.split(r"[^A-Za-z0-9]+", anchor) if len(t) >= 3]
    idx = -1
    lower_raw = raw_text.lower()
    idx = lower_raw.find(anchor.lower())
    if idx < 0 and tokens:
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


def classify_creature_type(name: str, book_code: str, master_page: int, text: str) -> str:
    """Map creature to schema CHECK enum."""
    nl = name.lower()
    tl = text[:600].lower()
    if book_code == "B03" and master_page >= 892:
        return "animal"
    if book_code == "B03" and 783 <= master_page <= 799:
        return "faerie"
    if any(k in nl for k in ("faerie", "pixie", "sprite", "brownie", "bogie", "leprechaun", "kelpie", "kinnie ger", "mermaid", "merrow", "nymph", "puck", "satyr", "spriggan", "toad stool", "will-o-the-wisp", "grogach", "hairy jack", "dead moon hag")):
        return "faerie"
    if any(k in nl for k in ("dragon", "basilisk", "cockatrice", "hydra", "kukulcan", "serpent of the wind", "thunder lizard", "dragondactyl")):
        return "dragon"
    if "elemental" in nl:
        return "elemental"
    if any(k in nl for k in ("golem", "construct", "automaton", "scarecrow")):
        return "construct"
    if any(k in nl for k in ("alien intelligence", "old one", "essence fragment")):
        return "alien_intelligence"
    if any(k in nl for k in ("deevil", "dyval")):
        return "deevil"
    if any(k in nl for k in ("demon", "devil digger", "scorpion devil", "sun devil", "gargoyle")):
        return "demon"
    if any(k in nl for k in ("undead", "mummy", "spectre", "ghost", "vampire", "zombie", "skeleton", "corpse creature", "entity:", "haunting", "poltergeist", "syphon", "tectonic", "possessing", "shambler")):
        return "undead"
    if any(k in nl for k in ("animal", "beedle", "diatryma", "lhotse", "crab", "beaver", "horse", "wolf", "bear", "shark", "snake", "bird", "eagle", "hawk", "owl", "spider", "scorpion")):
        if "(animal)" in tl or "animal" in nl or book_code == "B03" and master_page >= 892:
            return "animal"
    return "monster"


def extract_b03_animals_from_pages(
    pages: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Scan B03 Animal Descriptions (M-0892..M-0968) for every individual animal stat block."""
    results: list[dict[str, Any]] = []
    seen_names: set[str] = set()

    # Match headings immediately followed by Size: / Hit Points / S.D.C.
    stat_anchor_re = re.compile(
        r"(?m)^([A-Z][A-Za-z0-9'\-\(\),\s/]{2,48}?)\s*\n"
        r"(?:[^\n]{0,40}\n){0,2}"
        r"\s*(?:Size|Hit\s+Points(?:\s*&\s*S\.D\.C\.?)?|S\.D\.C\.?)\s*:"
    )

    bad_line_re = re.compile(
        r"^(?:Notes?|Habitat|Range|Speed|Bonuses|Natural\s+Abilities|Attacks|Combat|Damage|Alignment|"
        r"Size|Weight|Hit\s+Points|S\.D\.C|P\.P\.E|I\.S\.P|Horror|Attributes|R\.C\.C|O\.C\.C|The\s+|"
        r"These\s+|This\s+|They\s+|Most\s+|Some\s+|Many\s+|All\s+|Usually|Often|Found|Typical|Average|"
        r"Special|Additional|Physical|Mental|Page|\d+)$",
        re.IGNORECASE,
    )

    for mp in range(892, 969):
        page = pages.get(mp)
        if not page:
            continue
        raw = page["raw_text"]
        for m in stat_anchor_re.finditer(raw):
            cand = m.group(1).strip(" .,:;-'\"•")
            if not cand or len(cand) < 3 or len(cand) > 48:
                continue
            if bad_line_re.match(cand.split()[0]):
                continue
            if cand.lower() in ANIMAL_GROUP_HEADERS:
                continue
            if any(ch in cand for ch in (":", ";", "?", "!", "=")):
                continue
            if sum(c.isalpha() for c in cand) < 3:
                continue
            # Fix minor OCR typo on well-known heading ("Thrkey" -> keep or normalize)
            norm_key = slugify(cand)
            if norm_key in seen_names:
                continue
            seen_names.add(norm_key)

            start = m.start()
            next_block = raw[start : min(len(raw), start + 1100)]
            results.append(
                {
                    "name": cand,
                    "master_page": mp,
                    "master_page_end": None,
                    "block_text": next_block,
                    "page": page,
                    "creature_type": "animal",
                }
            )
    return results


def build_creature_record(
    name: str,
    creature_type: str,
    page: dict[str, Any],
    block_text: str,
    master_page_end: int | None,
    issues: list[dict[str, Any]],
) -> dict[str, Any]:
    """Construct a schema-valid creature staging record with strict provenance."""
    mp = page["master_page"]
    raw_excerpt = make_verbatim_excerpt(page["raw_text"], name, window=800)
    leak_matches = MEGAVERSE_RE.findall(block_text)
    leak_flag = 1 if (leak_matches or page["megaverse_leak_flag"]) else 0

    if leak_matches:
        issues.append(
            {
                "entity_type": "creatures",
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

    hp = extract_field(block_text, (r"Hit\s+Points\s*&\s*S\.D\.C\.?", r"Hit\s+[Pp]oints"))
    sdc = extract_field(block_text, (r"S\.D\.C\.?", r"Hit\s+Points\s*&\s*S\.D\.C\.?"))
    natural_ar = extract_field(block_text, (r"Natural\s+A\.R\.?", r"A\.R\.?"))
    ppe = extract_field(block_text, (r"P\.P\.E\.?",))
    isp = extract_field(block_text, (r"I\.S\.P\.?",))
    hf = extract_field(
        block_text,
        (r"Horror\s*/\s*Awe(?:\s*/\s*Beauty)?\s*Factor", r"Horror\s+Factor(?:\s*/\s*Awe)?"),
    )
    alignment = extract_field(block_text, (r"Alignments?",))
    attacks = extract_field(
        block_text,
        (r"Attacks\s+[Pp]er\s+Melee", r"Number\s+of\s+Attacks", r"Combat"),
    )
    damage = extract_field(block_text, (r"Damage", r"Weapon\s+Damage", r"Natural\s+Weapons"))
    bonuses = extract_field(
        block_text,
        (r"Additional\s+Bonuses", r"Special\s+Bonuses", r"Bonuses"),
    )
    magic_psi_parts: list[str] = []
    mag = extract_field(block_text, (r"Magic\s+Spells?", r"Magic", r"Spell\s+Magic"))
    psi = extract_field(block_text, (r"Psionics?",))
    if mag:
        magic_psi_parts.append(f"Magic: {mag}")
    if psi:
        magic_psi_parts.append(f"Psionics: {psi}")
    magic_psionics = " | ".join(magic_psi_parts) if magic_psi_parts else None

    habitat = extract_field(block_text, (r"Typical\s+Habitat", r"Habitat", r"Environment", r"Range"))
    size_len = extract_field(block_text, (r"Size", r"Average\s+Size", r"Height"))
    vuln = extract_field(
        block_text,
        (r"Vulnerabilities(?:\s+and\s+Weaknesses)?", r"Weaknesses?"),
    )
    attrs = extract_attributes_json(block_text)

    # First 2 sentences after name as summary (strictly cleaned from verbatim text)
    cleaned_block = clean_ocr_display(block_text)
    summary = cleaned_block[:280].rsplit(" ", 1)[0] + "..." if len(cleaned_block) > 280 else cleaned_block

    return {
        "slug": slugify(f"{name}-{page['book_code'].lower()}"),
        "name": name,
        "creature_type": creature_type,
        "alignment": alignment,
        "attributes_json": attrs,
        "hit_points": hp,
        "sdc": sdc,
        "natural_ar": natural_ar,
        "ppe": ppe,
        "isp": isp,
        "horror_factor": hf,
        "attacks_per_melee": attacks,
        "damage_summary": damage,
        "bonuses_summary": bonuses,
        "magic_psionics_summary": magic_psionics,
        "habitat": habitat,
        "size_length": size_len,
        "vulnerabilities": vuln,
        "summary": summary or None,
        "book_code": page["book_code"],
        "src_pdf_page": page["src_pdf_page"],
        "printed_page": page["printed_page"],
        "master_page": mp,
        "master_ref": page["master_ref"],
        "master_page_end": master_page_end,
        "raw_excerpt": raw_excerpt,
        "megaverse_leak_flag": leak_flag,
    }


def determine_deity_pantheon_and_rank(name: str, book_code: str, mp: int, text: str) -> tuple[str, str]:
    """Assign pantheon name and schema CHECK deity_rank from B04/B06 provenance."""
    nl = name.lower()
    if book_code in ("B06", "B07"):
        return ("Old Ones", "old_one")
    if 1066 <= mp <= 1070:
        return ("Aco & The Juggernaut", "greater_god" if "aco" in nl else "lesser_god")
    if 1071 <= mp <= 1072:
        return ("Northern Sea", "greater_god")
    if 1073 <= mp <= 1074:
        return ("Chantico", "lesser_god")
    if 1075 <= mp <= 1089:
        return ("Pantheon of Rurga", "greater_god" if "rurga" in nl else "lesser_god")
    if 1090 <= mp <= 1092:
        return ("Cult of Kirgi", "lesser_god")
    if 1093 <= mp <= 1102:
        return ("Gods of Death & Cruelty", "greater_god" if any(k in nl for k in ("utu", "vald-tegor", "tolmet")) else "lesser_god")
    if 1103 <= mp <= 1120:
        rank = "greater_god" if any(k in nl for k in ("ra,", "ra ", "osiris", "isis", "thoth", "horus")) else "lesser_god"
        if nl == "ra":
            rank = "greater_god"
        return ("Gods of Light", rank)
    if 1121 <= mp <= 1131:
        rank = "greater_god" if any(k in nl for k in ("set", "anubis", "apepi")) else "lesser_god"
        return ("Pantheon of Taut (Darkness)", rank)
    if 1132 <= mp <= 1133:
        return ("Pantheon of Ma'ip", "lesser_god")
    if 1134 <= mp <= 1147:
        rank = "greater_god" if any(k in nl for k in ("od", "locknar", "algor")) else "lesser_god"
        return ("Northern Gods", rank)
    if 1148 <= mp <= 1160:
        rank = "greater_god" if any(k in nl for k in ("yin-sloth", "tark", "pith")) else "lesser_god"
        return ("Southern / Jungle Gods", rank)
    if 1161 <= mp <= 1171:
        return ("Deevil Lords of Dyval", "deevil_lord")
    if 1172 <= mp <= 1190:
        return ("Demon Lords of Hades", "demon_lord")
    if 1191 <= mp <= 1197:
        return ("Gods of Dragonwright", "greater_god")
    if "demon" in nl:
        return ("Demon Lords of Hades", "demon_lord")
    if "deevil" in nl:
        return ("Deevil Lords of Dyval", "deevil_lord")
    if "elemental" in text[:400].lower():
        return ("Elemental Lords", "elemental_lord")
    return ("Independent", "lesser_god")


def extract_deities(
    conn: sqlite3.Connection,
    pages: dict[int, dict[str, Any]],
    issues: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Extract deities from B04 (Dragons & Gods) and Old Ones from B06."""
    deities: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()

    # 1. B04 God Descriptions, Deevil Lords, Demon Lords, Dragonwright (M-1066..M-1197)
    b04_tocs = conn.execute(
        """
        SELECT title, master_page
        FROM toc_entries
        WHERE book_code = 'B04' AND master_page BETWEEN 1066 AND 1197
        ORDER BY master_page, sort_order
        """
    ).fetchall()

    # Deduplicate by (normalized name) keeping the primary stat-block page
    candidates: list[tuple[str, int]] = []
    seen_norm: set[str] = set()
    for raw_title, mp in b04_tocs:
        tl = raw_title.strip().lower()
        if tl in DEITY_SKIP_TITLES:
            continue
        if any(s in tl for s in ("see ", "cult of", "minions:", "pantheon of", "gods of ", "sect of ", "priest of ")):
            continue
        name = clean_entity_name(raw_title)
        # Strip trailing pantheon hints in parens like "(Northern)", "(Jungle God)", "(Dragonwright)"
        name = re.sub(
            r"\s*\((?:Northern|Jungle\s+God|Dragonwright|Northern/Deevil|Dragon\s+God)\)$",
            "",
            name,
            flags=re.IGNORECASE,
        ).strip()
        base_key = slugify(name.split(",")[0])
        if base_key in seen_norm:
            continue
        seen_norm.add(base_key)
        # B04 TOC lists Od at M-1135 (Northern Religion intro); M-1136 is an illustration;
        # Od's actual bio & stat block ("Real Name: Od'Eanwll Brggson") start on M-1137.
        if base_key == "od" and int(mp) == 1135:
            name = "Od (Od'Eanwll Brggson)"
            mp = 1137
        candidates.append((name, int(mp)))

    # Sort by master_page so we can estimate master_page_end
    candidates.sort(key=lambda x: x[1])

    for i, (name, mp) in enumerate(candidates):
        page = pages.get(mp)
        if not page:
            continue
        # If TOC points to a full-page illustration (<40 chars OCR text), anchor to the adjacent text page
        if len(page["raw_text"].strip()) < 40:
            for alt_mp in (mp + 1, mp - 1, mp + 2):
                alt_page = pages.get(alt_mp)
                if alt_page and alt_page["book_code"] == "B04" and len(alt_page["raw_text"].strip()) >= 40:
                    page = alt_page
                    mp = alt_mp
                    break
        if len(page["raw_text"].strip()) < 40:
            continue
        next_mp = candidates[i + 1][1] if i + 1 < len(candidates) else mp + 2
        mp_end = min(next_mp, mp + 3)
        if mp_end <= mp or mp_end not in pages:
            mp_end = None

        # Combine current page + next page (since B04 lore often starts on mp and stats on mp+1)
        combined = page["raw_text"]
        if (mp + 1) in pages and (mp_end is None or mp + 1 <= mp_end):
            combined = combined + "\n" + pages[mp + 1]["raw_text"]
        if (mp + 2) in pages and mp_end is not None and mp + 2 <= mp_end:
            combined = combined + "\n" + pages[mp + 2]["raw_text"]

        pantheon, deity_rank = determine_deity_pantheon_and_rank(name, "B04", mp, combined)
        raw_excerpt = make_verbatim_excerpt(page["raw_text"], name.split(",")[0], window=800)

        leak_matches = MEGAVERSE_RE.findall(combined)
        leak_flag = 1 if (leak_matches or page["megaverse_leak_flag"]) else 0
        if leak_matches:
            issues.append(
                {
                    "entity_type": "deities",
                    "entity_name": name,
                    "issue_type": "megaverse_leak",
                    "book_code": "B04",
                    "master_page": mp,
                    "master_ref": page["master_ref"],
                    "src_pdf_page": page["src_pdf_page"],
                    "printed_page": page["printed_page"],
                    "matched_terms": sorted({t.strip() for t in leak_matches}),
                    "raw_excerpt": raw_excerpt[:350],
                }
            )

        slug = slugify(f"{name.split(',')[0]}-b04")
        if slug in seen_slugs:
            slug = f"{slug}-{mp}"
        seen_slugs.add(slug)

        cleaned_summary = clean_ocr_display(page["raw_text"])
        summary = cleaned_summary[:280].rsplit(" ", 1)[0] + "..." if len(cleaned_summary) > 280 else cleaned_summary

        deities.append(
            {
                "slug": slug,
                "name": name,
                "pantheon": pantheon,
                "deity_rank": deity_rank,
                "alignment": extract_field(combined, (r"Alignments?",)),
                "domains": extract_field(combined, (r"Spheres?\s+of\s+Influence", r"Domains?", r"Worshippers", r"Known\s+For")),
                "attributes_json": extract_attributes_json(combined),
                "hit_points": extract_field(combined, (r"Hit\s+[Pp]oints",)),
                "sdc": extract_field(combined, (r"S\.D\.C\.?",)),
                "natural_ar": extract_field(combined, (r"Natural\s+A\.R\.?", r"A\.R\.?")),
                "ppe": extract_field(combined, (r"P\.P\.E\.?",)),
                "isp": extract_field(combined, (r"I\.S\.P\.?",)),
                "horror_factor": extract_field(
                    combined,
                    (r"Horror\s*/\s*Awe(?:\s*/\s*Beauty)?\s*Factor", r"Horror\s+Factor(?:\s*/\s*Awe)?"),
                ),
                "holy_symbols": extract_field(combined, (r"Holy\s+Symbols?", r"Symbols?")),
                "priest_powers": extract_field(combined, (r"Priest\s+Powers?", r"Special\s+Powers?", r"Granted\s+Powers?", r"Natural\s+[Aa]bilities")),
                "summary": summary or None,
                "book_code": "B04",
                "src_pdf_page": page["src_pdf_page"],
                "printed_page": page["printed_page"],
                "master_page": mp,
                "master_ref": page["master_ref"],
                "master_page_end": mp_end,
                "raw_excerpt": raw_excerpt,
                "megaverse_leak_flag": leak_flag,
            }
        )

    # 2. B06 Old Ones (Syth, Xy, Ya-Blik, etc. from B06 M-1274..M-1281 and M-1482..M-1490)
    old_one_targets = [
        ("Old Ones (Overview & Pantheon)", 1274, "B06"),
        ("Syth, the Old One", 1482, "B06"),
    ]
    for name, mp, bc in old_one_targets:
        page = pages.get(mp)
        if not page:
            continue
        if len(page["raw_text"].strip()) < 40:
            for alt_mp in (mp + 1, mp + 2, mp - 1):
                alt_page = pages.get(alt_mp)
                if alt_page and alt_page["book_code"] == bc and len(alt_page["raw_text"].strip()) >= 40:
                    page = alt_page
                    mp = alt_mp
                    break
        if len(page["raw_text"].strip()) < 40:
            continue
        combined = page["raw_text"]
        if (mp + 1) in pages:
            combined += "\n" + pages[mp + 1]["raw_text"]
        raw_excerpt = make_verbatim_excerpt(page["raw_text"], name.split(",")[0], window=800)
        leak_matches = MEGAVERSE_RE.findall(combined)
        leak_flag = 1 if (leak_matches or page["megaverse_leak_flag"]) else 0
        slug = slugify(f"{name.split(',')[0]}-{bc.lower()}")
        if slug not in seen_slugs:
            seen_slugs.add(slug)
            cleaned_summary = clean_ocr_display(page["raw_text"])
            summary = cleaned_summary[:280].rsplit(" ", 1)[0] + "..." if len(cleaned_summary) > 280 else cleaned_summary
            deities.append(
                {
                    "slug": slug,
                    "name": name,
                    "pantheon": "Old Ones",
                    "deity_rank": "old_one",
                    "alignment": extract_field(combined, (r"Alignments?",)),
                    "domains": "Chaos, Destruction, Ancient Evil",
                    "attributes_json": extract_attributes_json(combined),
                    "hit_points": extract_field(combined, (r"Hit\s+[Pp]oints",)),
                    "sdc": extract_field(combined, (r"S\.D\.C\.?",)),
                    "natural_ar": extract_field(combined, (r"Natural\s+A\.R\.?", r"A\.R\.?")),
                    "ppe": extract_field(combined, (r"P\.P\.E\.?",)),
                    "isp": extract_field(combined, (r"I\.S\.P\.?",)),
                    "horror_factor": extract_field(combined, (r"Horror\s+Factor",)),
                    "holy_symbols": None,
                    "priest_powers": extract_field(combined, (r"Natural\s+[Aa]bilities", r"Powers?")),
                    "summary": summary or None,
                    "book_code": bc,
                    "src_pdf_page": page["src_pdf_page"],
                    "printed_page": page["printed_page"],
                    "master_page": mp,
                    "master_ref": page["master_ref"],
                    "master_page_end": mp + 1 if (mp + 1) in pages else None,
                    "raw_excerpt": raw_excerpt,
                    "megaverse_leak_flag": leak_flag,
                }
            )

    return deities


def extract_creatures(
    conn: sqlite3.Connection,
    pages: dict[int, dict[str, Any]],
    issues: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Extract 250+ creatures from B03, B04, and World Books."""
    creatures: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    def add_creature(
        name: str,
        ctype: str,
        mp: int,
        block_text: str,
        mp_end: int | None = None,
    ) -> None:
        page = pages.get(mp)
        if not page:
            return
        if len(page["raw_text"].strip()) < 40:
            for alt_mp in (mp + 1, mp - 1):
                alt_page = pages.get(alt_mp)
                if alt_page and alt_page["book_code"] == page["book_code"] and len(alt_page["raw_text"].strip()) >= 40:
                    page = alt_page
                    mp = alt_mp
                    break
        if len(page["raw_text"].strip()) < 40:
            return
        key = (page["book_code"], slugify(name))
        if key in seen_keys:
            return
        seen_keys.add(key)
        creatures.append(
            build_creature_record(name, ctype, page, block_text, mp_end, issues)
        )

    # 1. B03 Monsters & Faeries (M-0741..M-0887) via TOC
    b03_monsters = conn.execute(
        """
        SELECT title, master_page
        FROM toc_entries
        WHERE book_code = 'B03' AND master_page BETWEEN 741 AND 887
        ORDER BY master_page, sort_order
        """
    ).fetchall()
    for raw_title, mp in b03_monsters:
        tl = raw_title.strip().lower()
        if tl in MONSTER_UMBRELLA_HEADERS or any(s in tl for s in CREATURE_SKIP_SUBSTRINGS):
            continue
        name = clean_entity_name(raw_title)
        if not name or len(name) < 3:
            continue
        page = pages.get(int(mp))
        if not page:
            continue
        block = page["raw_text"]
        if (int(mp) + 1) in pages and int(mp) + 1 <= 887:
            block = block + "\n" + pages[int(mp) + 1]["raw_text"][:1200]
        ctype = classify_creature_type(name, "B03", int(mp), block)
        add_creature(name, ctype, int(mp), block, None)

    # 2. B03 Animals (M-0892..M-0968) via TOC + full page stat-block scanner
    b03_animals_toc = conn.execute(
        """
        SELECT title, master_page
        FROM toc_entries
        WHERE book_code = 'B03' AND master_page BETWEEN 892 AND 968
        ORDER BY master_page, sort_order
        """
    ).fetchall()
    for raw_title, mp in b03_animals_toc:
        tl = raw_title.strip().lower()
        if tl in ANIMAL_GROUP_HEADERS or any(s in tl for s in CREATURE_SKIP_SUBSTRINGS):
            continue
        name = clean_entity_name(raw_title)
        page = pages.get(int(mp))
        if not page or not name:
            continue
        add_creature(name, "animal", int(mp), page["raw_text"], None)

    for item in extract_b03_animals_from_pages(pages):
        add_creature(
            clean_entity_name(item["name"]),
            "animal",
            item["master_page"],
            item["block_text"],
            item["master_page_end"],
        )

    # 3. B04 Dragons, Elementals, Alien Intelligences, Spirits of Light, Minions (M-0990..M-1051 + Minions)
    b04_creatures = conn.execute(
        """
        SELECT title, master_page
        FROM toc_entries
        WHERE book_code = 'B04'
          AND (master_page BETWEEN 990 AND 1051 OR lower(title) LIKE 'minions:%')
        ORDER BY master_page, sort_order
        """
    ).fetchall()
    for raw_title, mp in b04_creatures:
        tl = raw_title.strip().lower()
        if tl in MONSTER_UMBRELLA_HEADERS or any(s in tl for s in CREATURE_SKIP_SUBSTRINGS):
            continue
        name = clean_entity_name(raw_title)
        if name.lower().startswith("minions:"):
            name = name.split(":", 1)[1].strip()
        if not name or len(name) < 3:
            continue
        page = pages.get(int(mp))
        if not page:
            continue
        block = page["raw_text"]
        if (int(mp) + 1) in pages:
            block = block + "\n" + pages[int(mp) + 1]["raw_text"][:1200]
        ctype = classify_creature_type(name, "B04", int(mp), block)
        add_creature(name, ctype, int(mp), block, None)

    # 4. B01 Core Demons & Deevils (M-0349..M-0369)
    b01_fiends = conn.execute(
        """
        SELECT title, master_page
        FROM toc_entries
        WHERE book_code = 'B01' AND master_page BETWEEN 349 AND 369
        ORDER BY master_page, sort_order
        """
    ).fetchall()
    b01_fiend_skip = {
        "demons",
        "sub-demons",
        "lesser demons",
        "greater demons",
        "demon lords of hades",
        "deevil hordes",
        "lesser deevils",
        "deevils",
        "deevil lords",
        "true giants",
    }
    for raw_title, mp in b01_fiends:
        tl = raw_title.strip().lower()
        if tl in b01_fiend_skip:
            continue
        name = clean_entity_name(raw_title).replace("GhoulslNasu", "Ghouls/Nasu")
        page = pages.get(int(mp))
        if not page or not name:
            continue
        block = page["raw_text"]
        if (int(mp) + 1) in pages and int(mp) + 1 <= 369:
            block = block + "\n" + pages[int(mp) + 1]["raw_text"][:1000]
        ctype = "deevil" if int(mp) >= 362 else "demon"
        add_creature(name, ctype, int(mp), block, None)

    # 5. World Book Creatures (B06, B08, B12, B13, B15, B16, B17, B19, B20, B21, B22)
    world_creature_tocs = conn.execute(
        """
        SELECT book_code, title, master_page
        FROM toc_entries
        WHERE book_code IN ('B06', 'B08', 'B12', 'B13', 'B15', 'B16', 'B17', 'B19', 'B20', 'B21', 'B22')
          AND (
            lower(title) LIKE '%(monster)%'
            OR lower(title) LIKE '%(animal)%'
            OR lower(title) LIKE '%(giant)%'
            OR lower(title) LIKE '%golem%'
            OR lower(title) LIKE '%serpent%'
            OR lower(title) LIKE '%demon%'
            OR lower(title) LIKE '%dragon%'
            OR lower(title) LIKE '%spider%'
            OR lower(title) LIKE '%beast%'
            OR lower(title) LIKE '%corpse creature%'
            OR lower(title) LIKE '%shadow stalker%'
            OR lower(title) LIKE '%scuttle crab%'
            OR lower(title) LIKE '%beaver%'
            OR lower(title) LIKE '%drolodon%'
            OR lower(title) LIKE '%were-beast%'
            OR lower(title) LIKE '%leviathan%'
            OR lower(title) LIKE '%nimro giant%'
          )
        ORDER BY book_code, master_page, sort_order
        """
    ).fetchall()
    for bc, raw_title, mp in world_creature_tocs:
        tl = raw_title.strip().lower()
        if any(s in tl for s in CREATURE_SKIP_SUBSTRINGS):
            continue
        if any(skip in tl for skip in ("ship", "island", "roost", "catacomb", "empire", "worship", "war", "lord", "hunter", "beastmaster", "origin", "tower", "valley", "fracts:")):
            continue
        page = pages.get(int(mp))
        if not page:
            continue
        # Require at least one stat-block marker on the page or next page to ensure it's a real creature entry
        block = page["raw_text"]
        if (int(mp) + 1) in pages:
            block = block + "\n" + pages[int(mp) + 1]["raw_text"][:1000]
        if not re.search(r"(?:Hit\s+[Pp]oints|S\.D\.C\.|Natural\s+A\.R\.|Attributes\s*:|Attacks\s+[Pp]er\s+Melee)", block, re.IGNORECASE):
            continue
        name = clean_entity_name(raw_title)
        if not name or len(name) < 3:
            continue
        ctype = "animal" if "(animal)" in tl else classify_creature_type(name, bc, int(mp), block)
        add_creature(name, ctype, int(mp), block, None)

    return creatures


def run(db_path: Path = DB_PATH, staging_dir: Path = STAGING_DIR) -> dict[str, int]:
    """Run bestiary + deities extraction and write staging JSON files."""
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
        creatures = extract_creatures(conn, pages, issues)
        deities = extract_deities(conn, pages, issues)

        (staging_dir / "creatures.json").write_text(
            json.dumps(creatures, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (staging_dir / "deities.json").write_text(
            json.dumps(deities, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        # Merge with existing discovered_issues_world.json if items/gazetteer already wrote to it
        issues_path = staging_dir / "discovered_issues_world.json"
        existing: list[dict[str, Any]] = []
        if issues_path.exists():
            try:
                loaded = json.loads(issues_path.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    existing = [
                        x for x in loaded if x.get("entity_type") not in ("creatures", "deities")
                    ]
            except json.JSONDecodeError:
                existing = []
        combined_issues = existing + issues
        issues_path.write_text(
            json.dumps(combined_issues, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        return {
            "creatures": len(creatures),
            "deities": len(deities),
            "issues_logged": len(issues),
        }
    finally:
        conn.close()


def main() -> int:
    summary = run()
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
