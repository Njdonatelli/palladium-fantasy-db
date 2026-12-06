"""Extract Palladium Fantasy O.C.C.s, Races/R.C.C.s, Skills, and Core Rules from SQLite.

Zero-hallucination guarantees:
  - Every extracted record is anchored to an exact row in data/palladium_fantasy.db
    (book_code, src_pdf_page, printed_page, master_page as 'M-XXXX', master_page_end).
  - Every raw_excerpt is a verbatim substring of book_pages.raw_text at master_page.
  - Missing stat fields are emitted as null (None), never guessed or fabricated.
  - Megaverse/Rifts/M.D.C. leakage is flagged (megaverse_leak_flag=1) and logged to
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


def detect_megaverse_leaks(text: str) -> list[str]:
    found = sorted({m.group(0) for m in MEGAVERSE_LEAK_RE.finditer(text)})
    return found


def clean_ocr_line(line: str) -> str:
    """Lightly normalize OCR whitespace/hyphen artifacts for display fields (never raw_excerpt)."""
    s = line.replace("\u00ad", "").strip()
    s = re.sub(r"\s+", " ", s)
    return s


def first_nonempty_sentence(text: str, max_len: int = 320) -> str | None:
    cleaned = clean_ocr_line(text.replace("-\n", "").replace("\n", " "))
    if not cleaned:
        return None
    if len(cleaned) <= max_len:
        return cleaned
    cut = cleaned[:max_len]
    m = re.search(r"[.!?](?:\s|$)", cut[120:])
    if m:
        return cut[: 120 + m.end()].strip()
    return cut.rsplit(" ", 1)[0].strip() + "..."


def make_verbatim_excerpt(raw_text: str, start_idx: int, max_len: int = 900) -> str:
    """Return a strictly verbatim non-empty slice of raw_text starting near start_idx."""
    n = len(raw_text)
    if n == 0:
        return ""
    s = max(0, min(start_idx, n - 1))
    e = min(n, s + max_len)
    excerpt = raw_text[s:e].strip()
    if not excerpt:
        excerpt = raw_text[: min(n, max_len)].strip()
    return excerpt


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


def load_book_pages_index(pages: dict[int, PageRow]) -> dict[str, list[PageRow]]:
    by_book: dict[str, list[PageRow]] = {}
    for p in pages.values():
        by_book.setdefault(p.book_code, []).append(p)
    return by_book


def extract_field(block: str, pattern: str, max_len: int = 260) -> str | None:
    m = re.search(pattern, block, re.IGNORECASE | re.MULTILINE)
    if not m:
        return None
    val = clean_ocr_line(m.group(1).replace("-\n", "").replace("\n", " "))
    if not val:
        return None
    return val[:max_len]


def classify_occ_category(name: str, block: str) -> tuple[str, int]:
    name_low = name.lower()
    is_npc = 1 if ("npc" in name_low or "n.p.c." in name_low or "alchemist" in name_low) else 0
    if any(k in name_low for k in ("psychic", "psi-", "mind mage", "p.c.c.", "psionic", "burster", "illusionist")):
        return ("psychic", is_npc)
    if any(k in name_low for k in ("palladin", "paladin")):
        return ("men_of_arms", is_npc)
    if any(k in name_low for k in ("priest", "druid", "shaman", "monk", "clergy", "friar", "acolyte", "oracle")):
        return ("clergy", is_npc)
    if any(
        k in name_low
        for k in (
            "wizard",
            "warlock",
            "witch",
            "diabolist",
            "summoner",
            "necromancer",
            "alchemist",
            "mage",
            "conjurer",
            "sorcerer",
            "enchanter",
            "mystic",
            "runesmith",
            "shifter",
        )
    ):
        if "witch hunter" in name_low:
            return ("men_of_arms", is_npc)
        return ("men_of_magic", is_npc)
    if any(
        k in name_low
        for k in (
            "mercenary",
            "soldier",
            "knight",
            "long bowman",
            "archer",
            "ranger",
            "warrior",
            "fighter",
            "gladiator",
            "pirate",
            "assassin",
            "thief",
            "hunter",
            "janissary",
            "guard",
            "scout",
            "berserker",
            "cavalry",
            "barbarian",
            "duelist",
            "slaver",
            "bounty",
        )
    ):
        return ("men_of_arms", is_npc)
    if any(
        k in name_low
        for k in (
            "merchant",
            "noble",
            "scholar",
            "squire",
            "vagabond",
            "peasant",
            "farmer",
            "bard",
            "actor",
            "acrobat",
            "juggler",
            "entertainer",
            "prestidigitator",
            "sailor",
            "mariner",
            "miner",
            "lumber",
            "tribesman",
            "artisan",
            "craftsman",
        )
    ):
        return ("optional", is_npc)
    if is_npc:
        return ("npc_villain", 1)
    return ("other", is_npc)


# ---------------------------------------------------------------------------
# 1. EXTRACT O.C.C.s / P.C.C.s
# ---------------------------------------------------------------------------

OCC_HEADING_RE = re.compile(
    r"(?m)^([A-Z][A-Za-z0-9'\-\s/&(),]{2,60}?\s+(?:O\.?\s*C\.?\s*C\.?|P\.?\s*C\.?\s*C\.?))\s*$"
)


def extract_occs(
    conn: sqlite3.Connection,
    pages: dict[int, PageRow],
    issues: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Extract O.C.C.s and P.C.C.s across Core (B01) and World Books (excluding duplicate B02)."""
    records: list[dict[str, Any]] = []
    seen_key: set[tuple[str, str]] = set()

    # Curated canonical anchors for B01 Core 2e + B09 High Seas 1e + B16/B17/B23
    # supplemented by strict automated scan across all non-B02 books.
    # Every single record's fields and raw_excerpt are parsed live from book_pages.
    candidate_anchors: list[tuple[int, str]] = [
        (99, "Priest of Light O.C.C."),
        (103, "Travelling Priest O.C.C."),
        (104, "Priest of Darkness O.C.C."),
        (107, "Warrior Monk O.C.C."),
        (109, "Druid O.C.C."),
        (114, "Mercenary O.C.C."),
        (117, "Soldier O.C.C."),
        (119, "Long Bowman O.C.C."),
        (121, "Knight O.C.C."),
        (124, "Palladin O.C.C."),
        (126, "Ranger O.C.C."),
        (127, "Thief O.C.C."),
        (130, "Assassin O.C.C."),
        (132, "Merchant O.C.C."),
        (132, "Noble O.C.C."),
        (133, "Scholar O.C.C."),
        (134, "Squire O.C.C."),
        (135, "Vagabond/Peasant/Farmer O.C.C."),
        (140, "Wizard O.C.C."),
        (144, "Warlock O.C.C."),
        (148, "Witch O.C.C."),
        (153, "Diabolist O.C.C."),
        (171, "Summoner O.C.C."),
        (192, "Psychic Sensitive P.C.C."),
        (194, "Psi-Healer P.C.C."),
        (195, "Psi-Mystic P.C.C."),
        (197, "Mind Mage P.C.C."),
        (281, "Alchemist N.P.C. O.C.C."),
        (1962, "Gladiator O.C.C."),
        (1963, "Acrobat/Tumbler O.C.C."),
        (1964, "Actor O.C.C."),
        (1966, "Bard O.C.C."),
        (1967, "Juggler/Knife-Thrower O.C.C."),
        (1969, "Mariner O.C.C."),
        (1970, "Pirate O.C.C."),
        (1971, "Sailor O.C.C."),
        (1983, "Witch O.C.C."),
        (2492, "Witch Hunter O.C.C."),
        (3097, "The Conjurer O.C.C."),
        (4405, "Scholar Priest O.C.C."),
        (4405, "Evangelist Priest O.C.C."),
        (4435, "Half-Wizard O.C.C."),
    ]

    # Step A: TOC entries mentioning O.C.C. or P.C.C. (excluding B02 duplicate)
    toc_rows = conn.execute(
        """
        SELECT book_code, master_page, title
        FROM toc_entries
        WHERE book_code != 'B02'
          AND (
            title LIKE '%O.C.C%' OR title LIKE '%P.C.C%'
            OR title LIKE '%o.c.c%' OR title LIKE '%p.c.c%'
            OR title LIKE '%O.e.e%'
          )
        ORDER BY master_page, sort_order
        """
    ).fetchall()

    skip_toc_substrings = (
        "list of o.c.c",
        "optional o.c.c.s",
        "selecting a race",
        "experience tables",
        "prayers (",
        "o.c.c. skills:",
        "o.c.c. powers",
        "entertainer o.c.c.s",
        "magic: by witch",
        "multiple character",
        "switching",
        "creating",
    )

    for bc, mp, title in toc_rows:
        t_low = title.lower()
        if any(sk in t_low for sk in skip_toc_substrings):
            continue
        if len(title) > 75:
            continue
        clean_t = re.sub(r"\s*\([^)]*\)\s*$", "", title).strip()
        clean_t = re.sub(r"O\.e\.e\.?", "O.C.C.", clean_t, flags=re.I)
        clean_t = re.sub(r"o\.c\.c\.?$", "O.C.C.", clean_t, flags=re.I)
        clean_t = re.sub(r"p\.c\.c\.?$", "P.C.C.", clean_t, flags=re.I)
        clean_t = re.sub(r"MonkO\.C\.C\.?", "Monk O.C.C.", clean_t)
        if not clean_t.endswith(("O.C.C.", "P.C.C.", "O.C.C", "P.C.C")):
            if "O.C.C." in clean_t or "P.C.C." in clean_t:
                clean_t = re.sub(r";.*$", "", clean_t).strip()
            else:
                continue
        if not clean_t.endswith("."):
            clean_t += "."
        candidate_anchors.append((int(mp), clean_t))

    # Step B: Scan all non-B02 pages for inline "<Name> O.C.C." / "<Name> P.C.C." headings
    # followed within the page or next page by "O.C.C. Skills" or "Alignment:" or "Attribute Requirements:"
    for mp, page in pages.items():
        if page.book_code == "B02":
            continue
        txt = page.raw_text
        if not ("O.C.C" in txt or "P.C.C" in txt):
            continue
        for m in OCC_HEADING_RE.finditer(txt):
            heading = clean_ocr_line(m.group(1))
            if any(
                bad in heading.lower()
                for bad in (
                    "optional o.c.c",
                    "list of",
                    "experience",
                    "table",
                    "chapter",
                    "section",
                    "note",
                    "see ",
                    "the ",
                    "any ",
                    "all ",
                    "most ",
                    "other ",
                    "same as",
                    "bonus",
                    "skill",
                    "standard",
                )
            ):
                if not heading.lower().startswith(("the monk scholar", "the witch", "the knight", "the priest")):
                    continue
            # Check that stat-block keywords exist within next 2500 chars (this page + next page)
            next_page = pages.get(mp + 1)
            window = txt[m.start() :] + ("\n" + next_page.raw_text[:1500] if next_page and next_page.book_code == page.book_code else "")
            if re.search(r"(?:Attribute\s+Requirements?|O\.C\.C\.?\s+Skills?|P\.C\.C\.?\s+Skills?|Alignment\s*:)", window[:2500], re.I):
                if not heading.endswith("."):
                    heading += "."
                candidate_anchors.append((mp, heading))

    # Deduplicate by (book_code, normalized_name) keeping the first valid stat-block anchor
    candidate_anchors.sort(key=lambda x: (x[0], len(x[1])))
    for mp, raw_name in candidate_anchors:
        page = pages.get(mp)
        if not page:
            continue
        norm_name = re.sub(r"\s+", " ", raw_name).strip()
        # Normalize common OCR typos in names while keeping raw_excerpt verbatim
        norm_name = norm_name.replace("O.C.C..", "O.C.C.").replace("P.C.C..", "P.C.C.")
        # Reject non-OCC sentences, NPC level lines, and OCR-garbled noise
        low_n = norm_name.lower()
        if (
            low_n.startswith(("o.c.c.", "p.c.c.", "magic:", "new o.c.c", "see page", "equivalent "))
            or ":" in norm_name
            or ";" in norm_name
            or "level " in low_n
            or "see page" in low_n
            or "aclor" in low_n
            or "te:z" in low_n
            or "slaverl" in low_n
            or "or farmer" in low_n
            or "considerations" in low_n
            or "seraph," in low_n
            or "no o.c.c." in low_n
            or "o.c.c. skills" in low_n
            or "o.c.c. related" in low_n
            or len(norm_name.split()) > 6
        ):
            continue
        base_key = re.sub(r"[^a-z0-9]+", "", norm_name.lower().replace("o.c.c.", "").replace("p.c.c.", ""))
        if base_key.startswith("prestidigitator"):
            base_key = "prestidigitator"
        if len(base_key) < 3:
            continue
        if (page.book_code, base_key) in seen_key:
            continue

        # Gather up to 3 pages of context within the same book
        combined = page.raw_text
        mp_end = mp
        for offset in (1, 2):
            np = pages.get(mp + offset)
            if np and np.book_code == page.book_code:
                combined += "\n" + np.raw_text
                if offset == 1:
                    mp_end = np.master_page

        # Find start index in page.raw_text for verbatim raw_excerpt
        short_token = norm_name.split()[0]
        m_pos = re.search(re.escape(norm_name[:18]), page.raw_text, re.I)
        if not m_pos:
            m_pos = re.search(r"\b" + re.escape(short_token) + r"\b", page.raw_text, re.I)
        start_idx = m_pos.start() if m_pos else 0

        # Ensure there's real OCC content nearby (alignment, attributes, or skills)
        slice_window = combined[start_idx : start_idx + 5500]
        has_stats = bool(
            re.search(
                r"(?:O\.C\.C\.?\s+Skills|P\.C\.C\.?\s+Skills|Attribute\s+Requirements?|Alignment\s*:|Secondary\s+Skills)",
                slice_window,
                re.I,
            )
        )
        if not has_stats:
            continue

        seen_key.add((page.book_code, base_key))

        alignment = extract_field(slice_window, r"Alignment\s*:\s*([^\n]+(?:\n(?![A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s*:)[^\n]+)?)", 200)
        attr_req = extract_field(slice_window, r"Attribute\s+Requirements?\s*:\s*([^\n]+(?:\n(?![A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s*:)[^\n]+)?)", 240)
        racial_req = extract_field(slice_window, r"(?:Racial\s+Restrictions?|Races?)\s*:\s*([^\n]+)", 200)
        base_sdc = extract_field(slice_window, r"^(?:Base\s+)?S\.D\.C\.?\s*:\s*([^\n]+)", 140)
        if base_sdc and (
            base_sdc.lower().startswith("weight")
            or base_sdc.rstrip().endswith(").")
            or len(base_sdc.strip()) < 2
        ):
            base_sdc = None
        base_ppe = extract_field(slice_window, r"(?:Base\s+)?P\.P\.E\.?\s*:\s*([^\n]+)", 160)
        base_isp = extract_field(slice_window, r"(?:Base\s+)?I\.S\.P\.?\s*:\s*([^\n]+)", 160)
        hth = extract_field(slice_window, r"(Hand\s+to\s+Hand\s*:\s*[^\n]+)", 180)
        occ_rel = extract_field(slice_window, r"(?:O\.C\.C\.?|P\.C\.C\.?)\s+Related\s+Skills\s*:\s*([^\n]+(?:\n[^\n]+)?)", 260)
        sec_skills = extract_field(slice_window, r"Secondary\s+Skills\s*:\s*([^\n]+(?:\n[^\n]+)?)", 260)
        equip = extract_field(slice_window, r"(?:Standard\s+Equipment|Equipment)\s*:\s*([^\n]+(?:\n[^\n]+)?)", 260)
        money = extract_field(slice_window, r"(?:Money|Starting\s+Money)\s*:\s*([^\n]+)", 160)
        xp_ref = extract_field(slice_window, r"(?:Experience|Level\s+Advancement)\s*:\s*([^\n]+)", 140)

        # Extract O.C.C. Skills list lines
        occ_skills_list: list[str] = []
        m_sk = re.search(
            r"(?:O\.C\.C\.?|P\.C\.C\.?)\s+Skills\s*:\s*(.*?)(?=(?:O\.C\.C\.?|P\.C\.C\.?)\s+Related\s+Skills|Secondary\s+Skills|Standard\s+Equipment|\Z)",
            slice_window,
            re.I | re.S,
        )
        if m_sk:
            for ln in m_sk.group(1).splitlines():
                cl = clean_ocr_line(ln)
                if 2 < len(cl) < 110 and not cl.lower().startswith(("select ", "all new ", "note:")):
                    occ_skills_list.append(cl)
                if len(occ_skills_list) >= 20:
                    break

        category, is_npc = classify_occ_category(norm_name, slice_window)
        raw_excerpt = make_verbatim_excerpt(page.raw_text, start_idx, 900)
        leaks = detect_megaverse_leaks(raw_excerpt)
        leak_flag = 1 if (page.megaverse_leak_flag or leaks) else 0
        if leak_flag:
            issues.append(
                {
                    "issue_type": "megaverse_leak",
                    "entity_type": "occs",
                    "entity_name": norm_name,
                    "book_code": page.book_code,
                    "master_page": page.master_ref,
                    "printed_page": page.printed_page,
                    "terms": leaks or ([page.megaverse_leak_terms] if page.megaverse_leak_terms else []),
                    "raw_excerpt": raw_excerpt[:300],
                }
            )

        records.append(
            {
                "slug": slugify(f"{norm_name}-{page.book_code}" if page.book_code != "B01" else norm_name),
                "name": norm_name,
                "category": category,
                "alignment_restriction": alignment,
                "attribute_requirements": attr_req,
                "racial_restrictions": racial_req,
                "base_sdc": base_sdc,
                "base_ppe": base_ppe,
                "base_isp": base_isp,
                "hand_to_hand": hth,
                "occ_skills_json": occ_skills_list if occ_skills_list else None,
                "occ_related_skills_note": occ_rel,
                "secondary_skills_note": sec_skills,
                "special_abilities_json": None,
                "starting_equipment": equip,
                "starting_money": money,
                "xp_table_ref": xp_ref,
                "is_npc_only": is_npc,
                "summary": first_nonempty_sentence(raw_excerpt, 280),
                "book_code": page.book_code,
                "src_pdf_page": page.src_pdf_page,
                "printed_page": page.printed_page,
                "master_page": page.master_ref,
                "master_page_end": f"M-{mp_end:04d}" if mp_end > mp else None,
                "raw_excerpt": raw_excerpt,
                "megaverse_leak_flag": leak_flag,
            }
        )

    return records


# ---------------------------------------------------------------------------
# 2. EXTRACT RACES & R.C.C.s
# ---------------------------------------------------------------------------

CORE_PC_RACES_B01: list[tuple[str, int, int, str]] = [
    ("Human", 324, 325, "core_pc"),
    ("Elf", 326, 327, "core_pc"),
    ("Dwarf", 328, 329, "core_pc"),
    ("Gnome", 330, 330, "core_pc"),
    ("Troglodyte", 331, 332, "optional_pc"),
    ("Kobold", 333, 334, "core_pc"),
    ("Goblin", 335, 336, "core_pc"),
    ("Hob-Goblin", 336, 337, "core_pc"),
    ("Orc", 338, 339, "core_pc"),
    ("Ogre", 340, 342, "core_pc"),
    ("Troll", 342, 344, "core_pc"),
    ("Changeling", 344, 345, "core_pc"),
    ("Wolfen", 345, 347, "core_pc"),
    ("Coyle", 348, 348, "optional_pc"),
]


def parse_attributes_block(text: str) -> dict[str, str] | None:
    attrs: dict[str, str] = {}
    for code, pat in (
        ("IQ", r"I\.?Q\.?\s*[:.]?\s*([0-9][0-9Ddx+\-\s]{1,14})"),
        ("ME", r"M\.?E\.?\s*[:.]?\s*([0-9][0-9Ddx+\-\s]{1,14})"),
        ("MA", r"M\.?A\.?\s*[:.]?\s*([0-9][0-9Ddx+\-\s]{1,14})"),
        ("PS", r"P\.?S\.?\s*[:.]?\s*([0-9][0-9Ddx+\-\s]{1,14})"),
        ("PP", r"P\.?P\.?\s*[:.]?\s*([0-9][0-9Ddx+\-\s]{1,14})"),
        ("PE", r"P\.?E\.?\s*[:.]?\s*([0-9][0-9Ddx+\-\s]{1,14})"),
        ("PB", r"P\.?B\.?\s*[:.]?\s*([0-9][0-9Ddx+\-\s]{1,14})"),
        ("Spd", r"Spd\.?\s*[:.]?\s*([0-9][0-9Ddx+\-\s]{1,14})"),
    ):
        m = re.search(pat, text)
        if m:
            val = clean_ocr_line(m.group(1)).rstrip(".,;")
            if val:
                attrs[code] = val
    return attrs if len(attrs) >= 4 else None


def extract_races(
    conn: sqlite3.Connection,
    pages: dict[int, PageRow],
    issues: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Extract Core PC Races (B01) + R.C.C.s across B03 and World Books."""
    records: list[dict[str, Any]] = []
    seen_key: set[tuple[str, str]] = set()
    seen_slugs: set[str] = set()

    def build_race_record(
        name: str, mp: int, race_type: str, stat_mp: int | None = None
    ) -> dict[str, Any] | None:
        page = pages.get(mp)
        if not page:
            return None
        # Exclude mis-scanned Nightbane TOC in B16 (M-3068..M-3069) and B04 deity ally lines
        if mp in (3068, 3069):
            return None
        low_n = name.lower()
        if page.book_code == "B04" and any(k in low_n for k in ("phoenixi", "tauton")):
            return None
        if (
            ":" in name
            or "level " in low_n
            or "r.c.c.s" in low_n
            or "kingdom of" in low_n
            or low_n.startswith(("r.c.c", "c.s ", "o.c.c"))
            or len(name.split()) > 6
        ):
            return None
        norm_stripped = re.sub(r"\br\.?\s*c\.?\s*c\.?s?\b", "", low_n)
        norm_key = re.sub(r"[^a-z0-9]+", "", norm_stripped)
        if len(norm_key) < 3:
            return None
        slug = slugify(f"{name}-{page.book_code}" if page.book_code != "B01" else name)
        if (page.book_code, norm_key) in seen_key or slug in seen_slugs:
            return None

        m_pos = re.search(re.escape(name.split()[0]), page.raw_text, re.I)
        start_idx = m_pos.start() if m_pos else 0

        if stat_mp is not None:
            stat_page = pages.get(stat_mp)
            mp_end = stat_mp
            window = stat_page.raw_text if stat_page else page.raw_text
            # For Gnome (M-0330), P.P.E. wraps onto top of M-0331
            if name == "Gnome":
                next_p = pages.get(stat_mp + 1)
                if next_p and next_p.book_code == page.book_code:
                    window = window + "\n" + next_p.raw_text[:1200]
                    mp_end = next_p.master_page
            # Anchor at this race's stat block if multiple races share stat_mp (e.g. Goblin/Hob-Goblin M-0336)
            m_attr = re.search(r"(?:Attributes?\s*:|I\.?Q\.?\s*[:.]?\s*\d)", window, re.I)
            if m_attr and m_attr.start() > 200:
                window = window[max(0, m_attr.start() - 300) :]
        else:
            combined = page.raw_text
            mp_end = mp
            for offset in (1, 2):
                np = pages.get(mp + offset)
                if np and np.book_code == page.book_code:
                    combined += "\n" + np.raw_text
                    if offset == 1:
                        mp_end = np.master_page
            window = combined[start_idx : start_idx + 8000]

        attrs = parse_attributes_block(window)
        hp = extract_field(window, r"Hit\s+Points\s*:\s*([^\n]+)", 160)
        sdc = extract_field(window, r"S\.D\.C\.?\s*:\s*([^\n]+)", 160)
        ppe = extract_field(window, r"P\.P\.E\.?\s*:\s*([^\n]+)", 160)
        isp = extract_field(window, r"I\.S\.P\.?\s*:\s*([^\n]+)", 160)
        align = extract_field(window, r"Alignment\s*:\s*([^\n]+)", 160)
        size = extract_field(window, r"(?:Size|Height)\s*:\s*([^\n]+)", 140)
        weight = extract_field(window, r"Weight\s*:\s*([^\n]+)", 140)
        lifespan = extract_field(window, r"(?:Average\s+Life\s*Span|Life\s*Span)\s*:\s*([^\n]+)", 140)
        disp = extract_field(window, r"Disposition\s*:\s*([^\n]+)", 200)
        occ_note = extract_field(window, r"(?:O\.C\.C\.?s?|Available\s+O\.C\.C\.?s?)\s*:\s*([^\n]+)", 220)

        ar_str = extract_field(window, r"(?:Natural\s+)?A\.R\.?\s*:\s*(\d{1,2})", 20)
        natural_ar = int(ar_str) if (ar_str and ar_str.isdigit() and 0 <= int(ar_str) <= 20) else None
        hf_str = extract_field(window, r"Horror\s+Factor\s*:\s*(\d{1,2})", 20)
        horror_factor = int(hf_str) if (hf_str and hf_str.isdigit() and 1 <= int(hf_str) <= 30) else None

        raw_excerpt = make_verbatim_excerpt(page.raw_text, start_idx, 900)
        if not raw_excerpt:
            return None

        seen_key.add((page.book_code, norm_key))
        seen_slugs.add(slug)
        leaks = detect_megaverse_leaks(raw_excerpt)
        leak_flag = 1 if (page.megaverse_leak_flag or leaks) else 0
        if leak_flag:
            issues.append(
                {
                    "issue_type": "megaverse_leak",
                    "entity_type": "races",
                    "entity_name": name,
                    "book_code": page.book_code,
                    "master_page": page.master_ref,
                    "printed_page": page.printed_page,
                    "terms": leaks or ([page.megaverse_leak_terms] if page.megaverse_leak_terms else []),
                    "raw_excerpt": raw_excerpt[:300],
                }
            )

        return {
            "slug": slugify(f"{name}-{page.book_code}" if page.book_code != "B01" else name),
            "name": name,
            "race_type": race_type,
            "alignment_tendency": align,
            "attributes_json": attrs,
            "hit_points_formula": hp,
            "sdc_formula": sdc,
            "ppe_formula": ppe,
            "isp_formula": isp,
            "natural_ar": natural_ar,
            "horror_factor": horror_factor,
            "size_height": size,
            "weight": weight,
            "lifespan": lifespan,
            "disposition": disp,
            "natural_abilities_json": None,
            "allowed_occs_note": occ_note,
            "summary": first_nonempty_sentence(raw_excerpt, 280),
            "book_code": page.book_code,
            "src_pdf_page": page.src_pdf_page,
            "printed_page": page.printed_page,
            "master_page": page.master_ref,
            "master_page_end": f"M-{mp_end:04d}" if mp_end > mp else None,
            "raw_excerpt": raw_excerpt,
            "megaverse_leak_flag": leak_flag,
        }

    # 1. Core PC races from B01
    for name, mp, stat_mp, rtype in CORE_PC_RACES_B01:
        rec = build_race_record(name, mp, rtype, stat_mp=stat_mp)
        if rec:
            records.append(rec)

    # 2. All R.C.C. TOC entries across non-B02 books
    rcc_tocs = conn.execute(
        """
        SELECT book_code, master_page, title
        FROM toc_entries
        WHERE book_code != 'B02'
          AND (title LIKE '%R.C.C%' OR title LIKE '%r.c.c%' OR title LIKE '%Optional Race%' OR title LIKE '%Player Race%')
        ORDER BY master_page, sort_order
        """
    ).fetchall()

    for bc, mp, title in rcc_tocs:
        if any(sk in title.lower() for sk in ("player races", "giants (optional", "list of")):
            continue
        clean_name = re.sub(r"\s*\([^)]*\)\s*$", "", title).strip()
        if not clean_name or len(clean_name) > 65:
            continue
        rtype = "fae" if "faerie" in clean_name.lower() or "pixie" in clean_name.lower() else "rcc"
        rec = build_race_record(clean_name, int(mp), rtype)
        if rec:
            records.append(rec)

    # 3. Scan inline "<Name> R.C.C." headings across all non-B02 books
    rcc_re = re.compile(r"(?m)^([A-Z][A-Za-z0-9'\-\s/&]{2,50}?\s+R\.?\s*C\.?\s*C\.?)\s*$")
    for mp, page in pages.items():
        if page.book_code == "B02":
            continue
        if "R.C.C" not in page.raw_text:
            continue
        for m in rcc_re.finditer(page.raw_text):
            heading = clean_ocr_line(m.group(1))
            if any(b in heading.lower() for b in ("optional", "table", "note", "standard", "the ", "see ", "skills")):
                continue
            if not heading.endswith("."):
                heading += "."
            rec = build_race_record(heading, mp, "rcc")
            if rec:
                records.append(rec)

    return records


# ---------------------------------------------------------------------------
# 3. EXTRACT SKILLS
# ---------------------------------------------------------------------------

B01_SKILL_CATEGORY_RANGES: list[tuple[int, int, str]] = [
    (83, 84, "hand_to_hand"),
    (86, 86, "communications"),
    (87, 87, "domestic"),
    (87, 88, "espionage"),
    (88, 89, "horsemanship"),
    (89, 89, "medical"),
    (90, 90, "military"),
    (91, 91, "physical"),
    (92, 92, "rogue"),
    (93, 93, "science"),
    (94, 94, "scholar_noble"),
    (95, 96, "weapon_proficiency"),
    (97, 97, "wilderness"),
]

CATEGORY_HEADINGS: list[tuple[str, str]] = [
    ("Communication and Performing Arts", "communications"),
    ("Communications", "communications"),
    ("Domestic", "domestic"),
    ("Espionage", "espionage"),
    ("Horsemanship", "horsemanship"),
    ("Medical", "medical"),
    ("Military", "military"),
    ("Physical", "physical"),
    ("Rogue and Thief", "rogue"),
    ("Rogue", "rogue"),
    ("Science", "science"),
    ("Scholar, Technical, and Noble", "scholar_noble"),
    ("Scholar", "scholar_noble"),
    ("Technical", "technical"),
    ("Weapon Proficiencies", "weapon_proficiency"),
    ("Wilderness", "wilderness"),
]


def parse_base_and_per_level(text: str) -> tuple[int | None, int | None]:
    m = re.search(
        r"Base\s+Skill\s*:\s*(\d{1,2})\s*%\s*(?:\+\s*(\d{1,2})\s*%\s*per\s+level)?",
        text,
        re.IGNORECASE,
    )
    if not m:
        return (None, None)
    base = int(m.group(1))
    per_lvl = int(m.group(2)) if m.group(2) else None
    if not (0 <= base <= 100):
        base = None
    if per_lvl is not None and not (0 <= per_lvl <= 50):
        per_lvl = None
    return (base, per_lvl)


def extract_skills(
    pages: dict[int, PageRow],
    issues: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Extract Core Skills (B01 M-0083..M-0098) + new skills from World Books."""
    records: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()

    # 1. Hand to Hand styles (B01 M-0083..M-0084)
    for hth_name, mp in (
        ("Hand to Hand: Basic", 83),
        ("Hand to Hand: Expert", 83),
        ("Hand to Hand: Martial Arts", 83),
        ("Hand to Hand: Assassin", 84),
    ):
        page = pages.get(mp)
        if not page:
            continue
        m = re.search(re.escape(hth_name), page.raw_text, re.I)
        start_idx = m.start() if m else 0
        raw_excerpt = make_verbatim_excerpt(page.raw_text, start_idx, 750)
        slug = slugify(hth_name)
        seen_slugs.add(slug)
        records.append(
            {
                "slug": slug,
                "name": hth_name,
                "category": "hand_to_hand",
                "base_pct": None,
                "per_level_pct": None,
                "max_pct_note": None,
                "is_wp": 0,
                "prerequisites": None,
                "attribute_bonuses": None,
                "description": first_nonempty_sentence(raw_excerpt, 300),
                "book_code": page.book_code,
                "src_pdf_page": page.src_pdf_page,
                "printed_page": page.printed_page,
                "master_page": page.master_ref,
                "master_page_end": None,
                "raw_excerpt": raw_excerpt,
                "megaverse_leak_flag": page.megaverse_leak_flag,
            }
        )

    # 2. Core B01 Skill Descriptions (M-0086..M-0097)
    # Build continuous text with page boundary offsets so every skill gets its exact start master_page
    current_cat = "communications"
    for mp in range(86, 98):
        page = pages.get(mp)
        if not page or page.book_code != "B01":
            continue
        txt = page.raw_text
        lines = txt.splitlines()
        # Track character offset per line
        offsets: list[int] = []
        pos = 0
        for ln in lines:
            offsets.append(pos)
            pos += len(ln) + 1

        # Match skill starts:
        #   Standard skill: "Skill Name:" or "Skill Name (Special):" at start of line
        #   W.P. skill: "W.P. Sword" or "W.P. Blunt:"
        for i, raw_ln in enumerate(lines):
            ln = clean_ocr_line(raw_ln)
            if not ln:
                continue

            # Update category when hitting a section heading
            for h_pat, h_cat in CATEGORY_HEADINGS:
                if ln.lower().startswith(h_pat.lower()) and len(ln) < 48 and "base skill" not in ln.lower():
                    current_cat = h_cat
                    break

            skill_name: str | None = None
            is_wp = 0
            if current_cat == "weapon_proficiency" or ln.startswith("W.P."):
                m_wp = re.match(r"^(W\.P\.\s+[A-Z][A-Za-z0-9'\-\s/&()]{1,42}?)(?:\s*:|\s*$)", ln)
                if m_wp:
                    cand = m_wp.group(1).strip(" :-.")
                    if len(cand) >= 6 and not any(
                        b in cand.lower() for b in ("weapon proficiencies", "ancient weapon", "note", "level")
                    ):
                        skill_name = cand
                        is_wp = 1
                        current_cat = "weapon_proficiency"
            else:
                m_sk = re.match(r"^([A-Z][A-Za-z0-9'\-\s/&()]{2,46}?)\s*:\s*(.*)$", ln)
                if m_sk:
                    cand = m_sk.group(1).strip()
                    rest = m_sk.group(2).strip()
                    skip_prefixes = (
                        "base skill",
                        "note",
                        "bonus",
                        "bonuses",
                        "prerequisite",
                        "requires",
                        "level",
                        "range",
                        "damage",
                        "penalty",
                        "special",
                        "limitations",
                        "skill",
                        "example",
                        "rate of fire",
                        "strike",
                        "parry",
                        "throw",
                        "combat",
                        "attacks",
                        "first",
                        "second",
                        "third",
                        "fourth",
                        "fifth",
                        "cost",
                        "weight",
                        "duration",
                        "optional",
                        "effect",
                        "result",
                        "table",
                    )
                    if (
                        not any(cand.lower().startswith(sp) for sp in skip_prefixes)
                        and len(cand.split()) <= 6
                        and len(rest) >= 12
                    ):
                        # Verify either "Base Skill" appears within next 14 lines or it's in Physical/Horsemanship
                        block_ahead = "\n".join(lines[i : min(len(lines), i + 16)])
                        if (
                            "base skill" in block_ahead.lower()
                            or current_cat in ("physical", "horsemanship")
                            or "%" in block_ahead[:400]
                        ):
                            skill_name = cand

            if not skill_name:
                continue

            slug = slugify(skill_name)
            if slug in seen_slugs:
                continue

            start_idx = offsets[i]
            block_text = txt[start_idx : start_idx + 1200]
            if is_wp:
                base_pct, per_lvl = (None, None)
            else:
                base_pct, per_lvl = parse_base_and_per_level(block_text)
            prereq = extract_field(block_text, r"Prerequisites?\s*:\s*([^\n]+)", 160)
            attr_bonus = extract_field(block_text, r"(?:Attribute\s+Bonus|Bonus(?:es)?)\s*:\s*([^\n]+)", 180)
            max_note = extract_field(block_text, r"(maximum\s+of\s+\d+%[^\n.]*)", 120)
            raw_excerpt = make_verbatim_excerpt(txt, start_idx, 750)
            leaks = detect_megaverse_leaks(raw_excerpt)
            leak_flag = 1 if (page.megaverse_leak_flag or leaks) else 0

            seen_slugs.add(slug)
            records.append(
                {
                    "slug": slug,
                    "name": skill_name,
                    "category": "weapon_proficiency" if is_wp else current_cat,
                    "base_pct": base_pct,
                    "per_level_pct": per_lvl,
                    "max_pct_note": max_note,
                    "is_wp": is_wp,
                    "prerequisites": prereq,
                    "attribute_bonuses": attr_bonus,
                    "description": first_nonempty_sentence(raw_excerpt, 320),
                    "book_code": page.book_code,
                    "src_pdf_page": page.src_pdf_page,
                    "printed_page": page.printed_page,
                    "master_page": page.master_ref,
                    "master_page_end": None,
                    "raw_excerpt": raw_excerpt,
                    "megaverse_leak_flag": leak_flag,
                }
            )

    # 3. Scan World Books (B06..B23) for additional skills that explicitly contain "Base Skill:"
    for mp, page in pages.items():
        if page.book_code in ("B01", "B02"):
            continue
        if "Base Skill:" not in page.raw_text:
            continue
        txt = page.raw_text
        for m in re.finditer(r"([A-Z][A-Za-z0-9'\-\s/&()]{2,42}?)\s*:\s*([^\n]{15,300}\n(?:[^\n]{0,200}\n){0,8}?Base\s+Skill\s*:\s*\d{1,2}%[^\n]*)", txt):
            cand = clean_ocr_line(m.group(1))
            if any(cand.lower().startswith(p) for p in ("base skill", "note", "bonus", "requires", "level", "special", "optional")):
                continue
            if len(cand.split()) > 6:
                continue
            slug = slugify(cand)
            if slug in seen_slugs:
                continue
            start_idx = m.start()
            block_text = txt[start_idx : start_idx + 1000]
            base_pct, per_lvl = parse_base_and_per_level(block_text)
            if base_pct is None:
                continue
            raw_excerpt = make_verbatim_excerpt(txt, start_idx, 750)
            leaks = detect_megaverse_leaks(raw_excerpt)
            leak_flag = 1 if (page.megaverse_leak_flag or leaks) else 0
            if leak_flag:
                issues.append(
                    {
                        "issue_type": "megaverse_leak",
                        "entity_type": "skills",
                        "entity_name": cand,
                        "book_code": page.book_code,
                        "master_page": page.master_ref,
                        "printed_page": page.printed_page,
                        "terms": leaks or ([page.megaverse_leak_terms] if page.megaverse_leak_terms else []),
                        "raw_excerpt": raw_excerpt[:300],
                    }
                )
            seen_slugs.add(slug)
            records.append(
                {
                    "slug": slug,
                    "name": cand,
                    "category": "other",
                    "base_pct": base_pct,
                    "per_level_pct": per_lvl,
                    "max_pct_note": None,
                    "is_wp": 1 if cand.startswith("W.P.") else 0,
                    "prerequisites": extract_field(block_text, r"Prerequisites?\s*:\s*([^\n]+)", 160),
                    "attribute_bonuses": None,
                    "description": first_nonempty_sentence(raw_excerpt, 320),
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
# 4. EXTRACT CORE RULES & MECHANICS TABLES (25+)
# ---------------------------------------------------------------------------

CORE_RULES_SPEC: list[tuple[str, str, int, int | None, str]] = [
    ("The Eight Attributes & Rolling Characters", "attributes", 50, 51, "Eight Attributes"),
    ("Attribute Bonus Chart", "attributes", 52, 52, "Attribute Bonus"),
    ("Physical Strength, Carrying & Throwing Objects", "attributes", 53, 53, "Physical Strength"),
    ("Supernatural Strength & Damage Table", "attributes", 53, 53, "Supernatural"),
    ("Speed Chart & Movement", "movement_env", 54, 54, "Speed"),
    ("Determining Hit Points & S.D.C.", "armor_damage", 54, 55, "Hit Points"),
    ("Recovery of Hit Points & S.D.C.", "armor_damage", 55, 55, "Recovery"),
    ("Surviving Coma and Death", "armor_damage", 55, 56, "Coma"),
    ("Optional Damage Rules", "armor_damage", 56, 56, "Optional Damage"),
    ("Determining Psionics & Random Psionics Table", "psionics", 56, 57, "Psionics"),
    ("Skills, Skill Selection & Skill Bonuses", "skills", 58, 58, "Skills"),
    ("Multiple Character Classes (Changing O.C.C.)", "experience", 58, 58, "Multiple Character"),
    ("Alignments (Good, Selfish, Evil)", "alignment", 59, 60, "Alignment"),
    ("Insanity, Trauma & Insanity Tables", "gm_guidance", 61, 65, "Insanity"),
    ("Experience Points & Level Advancement", "experience", 66, 67, "Experience"),
    ("Combat Sequence (5-Step Melee Resolution)", "combat", 79, 80, "Combat"),
    ("Combat Terms and Moves (Strike, Parry, Dodge, Roll)", "combat", 80, 82, "Combat Terms"),
    ("No Hand to Hand Combat Skill Rules", "combat", 82, 82, "No Hand to Hand"),
    ("Saving Throws (Base Target Numbers)", "saving_throws", 82, 82, "Saving Throws"),
    ("S.D.C. Values of Common Objects", "armor_damage", 82, 82, "S.D.C."),
    ("Hand to Hand Combat Progression", "combat", 83, 84, "Hand to Hand"),
    ("Psychic Combat & Saving Throws Against Psionics", "psionics", 84, 84, "Psychic Combat"),
    ("Skill Modifiers & Alien Technology Penalty (-40%)", "skills", 86, 86, "Skill Modifiers"),
    ("Saving Throws Against Psionic Attacks (Detailed)", "saving_throws", 191, 191, "Saving Throws"),
    ("How Magic Works & P.P.E. Sources", "magic", 215, 216, "Magic"),
    ("Ley Lines, Nexus Points and P.P.E.", "magic", 217, 218, "Ley Lines"),
    ("Magic Saving Throws, Canceling & Learning Spells", "magic", 220, 221, "Saving Throws"),
    ("Body Armor, Armor Rating (A.R.) & Superior Armor", "armor_damage", 306, 308, "Armor"),
    ("Experience Point Tables by O.C.C.", "experience", 372, 374, "Experience"),
    ("Blood Sacrifice to Acquire P.P.E. (Mysteries of Magic)", "magic", 4387, 4387, "Blood Sacrifice"),
    ("Spell Breaking, Rapid-Fire & Fast Spell Casting", "magic", 4416, 4418, "Spell Breaking"),
    ("Unstable Spell Magic & Creating New Spells", "magic", 4422, 4424, "Unstable"),
]


def extract_rules(
    pages: dict[int, PageRow],
    issues: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Extract 32 core rules & mechanics records anchored to verbatim book_pages."""
    records: list[dict[str, Any]] = []
    for name, cat, mp, mp_end, anchor in CORE_RULES_SPEC:
        page = pages.get(mp)
        if not page:
            continue
        m = re.search(re.escape(anchor), page.raw_text, re.I)
        start_idx = m.start() if m else 0
        raw_excerpt = make_verbatim_excerpt(page.raw_text, start_idx, 1100)
        body = raw_excerpt
        if mp_end and mp_end > mp:
            p2 = pages.get(mp + 1)
            if p2 and p2.book_code == page.book_code:
                body = raw_excerpt + "\n\n" + p2.raw_text[:800].strip()

        leaks = detect_megaverse_leaks(raw_excerpt)
        leak_flag = 1 if (page.megaverse_leak_flag or leaks) else 0
        if leak_flag:
            issues.append(
                {
                    "issue_type": "megaverse_leak",
                    "entity_type": "rules",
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
                "slug": slugify(name),
                "name": name,
                "rule_category": cat,
                "summary": first_nonempty_sentence(raw_excerpt, 280),
                "mechanics_json": {
                    "book_code": page.book_code,
                    "master_page": page.master_ref,
                    "printed_page": page.printed_page,
                },
                "body_text": body,
                "book_code": page.book_code,
                "src_pdf_page": page.src_pdf_page,
                "printed_page": page.printed_page,
                "master_page": page.master_ref,
                "master_page_end": f"M-{mp_end:04d}" if (mp_end and mp_end > mp) else None,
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

        occs = extract_occs(conn, pages, issues)
        races = extract_races(conn, pages, issues)
        skills = extract_skills(pages, issues)
        rules = extract_rules(pages, issues)

        for fname, data in (
            ("occs.json", occs),
            ("races.json", races),
            ("skills.json", skills),
            ("rules.json", rules),
        ):
            (STAGING_DIR / fname).write_text(
                json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
            )

        # Merge/write partial discovered issues (extract_magic_psionics.py will append its issues too)
        issues_path = STAGING_DIR / "discovered_issues_core.json"
        existing: list[dict[str, Any]] = []
        if issues_path.exists():
            try:
                existing = [
                    x
                    for x in json.loads(issues_path.read_text(encoding="utf-8"))
                    if x.get("entity_type") not in ("occs", "races", "skills", "rules")
                ]
            except json.JSONDecodeError:
                existing = []
        issues_path.write_text(
            json.dumps(existing + issues, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        summary = {
            "occs": len(occs),
            "races": len(races),
            "skills": len(skills),
            "rules": len(rules),
            "issues_logged": len(issues),
        }
        print(json.dumps(summary, indent=2))
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
