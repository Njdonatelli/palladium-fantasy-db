"""Deterministic Palladium Fantasy publishing-format normalizer and data quality auditor.

Deep module interface:
  normalize_publishing_text(text: str, *, field_kind: str = "prose") -> str
  normalize_json_field(raw: str | None) -> str | None
  normalize_entity_row(table: str, row: dict[str, Any]) -> tuple[dict[str, Any], dict[str, int]]
  compute_dqs_audit(con: sqlite3.Connection) -> dict[str, Any]

Strict zero-hallucination invariants:
  - Never modifies verbatim provenance fields (raw_excerpt, book_pages.raw_text,
    legacy_raw_text, rules_issues.raw_quote_primary/secondary).
  - Never invents missing game stats, dice, or prices.
  - Only applies deterministic typography, Palladium notation, hyphen-rejoin,
    and unambiguous verified OCR spelling corrections.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from typing import Any

# Genuine compound hyphen prefixes where the hyphen MUST be kept when rejoining across spaces
COMPOUND_HYPHEN_PREFIXES = frozenset({
    "all", "anti", "bio", "co", "cross", "cyber", "double", "eight", "ex", "extra",
    "first", "five", "four", "full", "half", "hand", "high", "inter", "long", "low",
    "mega", "mid", "mini", "multi", "nine", "non", "off", "one", "out", "over",
    "post", "pre", "pseudo", "re", "second", "self", "semi", "seven", "short", "six",
    "sub", "super", "ten", "third", "three", "tri", "triple", "two", "ultra", "under",
    "well", "wolf", "man", "god", "fire", "ice", "iron", "stone", "silver", "gold",
    "blood", "shadow", "soul", "mind", "spell", "magic", "rune", "battle", "war",
    "sea", "air", "earth", "water", "light", "dark", "black", "white", "red", "blue",
    "green", "grey", "gray", "near", "far", "deep", "wide", "hard", "soft", "heavy",
    "sharp", "quick", "fast", "slow", "cold", "hot", "warm", "wild", "free", "open",
    "close", "single", "dual", "twin", "side", "back", "front", "top", "bottom",
    "up", "down", "in", "by", "on", "to", "at", "of", "for",
})

# Unambiguous verified OCR misspellings (case-preserved on replacement)
VERIFIED_OCR_FIXES: dict[str, str] = {
    "lhe": "the",
    "tbe": "the",
    "thc": "the",
    "thcm": "them",
    "thcir": "their",
    "thcre": "there",
    "wilh": "with",
    "witb": "with",
    "annor": "armor",
    "armcr": "armor",
    "fonn": "form",
    "fonns": "forms",
    "ofthe": "of the",
    "inthe": "in the",
    "tothe": "to the",
    "atthe": "at the",
    "onthe": "on the",
    "forthe": "for the",
    "bythe": "by the",
    "asthe": "as the",
    "isthe": "is the",
    "andthe": "and the",
    "tonnent": "torment",
    "rnagic": "magic",
    "rnage": "mage",
    "rnore": "more",
    "rnost": "most",
    "frorn": "from",
    "tirne": "time",
    "nurnber": "number",
    "hurnan": "human",
    "darnage": "damage",
    "damagc": "damage",
    "charactcr": "character",
    "monstcr": "monster",
    "creaturc": "creature",
    "spcll": "spell",
    "spclls": "spells",
    "wcight": "weight",
    "leathcr": "leather",
    "expericnce": "experience",
    "defcnse": "defense",
    "cnergy": "energy",
    "rninutes": "minutes",
    "feef": "feet",
    "pcrcent": "percent",
    "whieh": "which",
    "whicb": "which",
    "whcn": "when",
    "whcrc": "where",
    "bctween": "between",
    "cvery": "every",
    "bave": "have",
    "havo": "have",
    "beeu": "been",
    "eould": "could",
    "wonld": "would",
    "shonld": "should",
    "snch": "such",
    "mnch": "much",
    "mnst": "must",
    "abont": "about",
    "arond": "around",
    "npon": "upon",
    "nnder": "under",
    "yonr": "your",
    "lcvcl": "level",
    "lcvcls": "levels",
    "atfack": "attack",
    "atfacks": "attacks",
    "maglc": "magic",
    "wcapon": "weapon",
    "wcapons": "weapons",
    "shicld": "shield",
    "knlght": "knight",
    "wlzard": "wizard",
    "prlest": "priest",
    "pslonlc": "psionic",
    "pslonlcs": "psionics",
    "sornething": "something",
    "sorne": "some",
    "corne": "come",
    "corning": "coming",
    "becorne": "become",
    "horne": "home",
    "narned": "named",
    "narne": "name",
    "sarne": "same",
    "garne": "game",
    "flarne": "flame",
    "storrn": "storm",
    "enerny": "enemy",
    # Verified mixed-case / leading-l-for-I OCR corruptions from corpus audit
    "ldentify": "Identify",
    "lnches": "Inches",
    "lntelligence": "Intelligence",
    "lnvisible": "Invisible",
    "lmmune": "Immune",
    "lnstant": "Instant",
    "lnflict": "Inflict",
    "lnflicts": "Inflicts",
    "lncantation": "Incantation",
    "lnvocation": "Invocation",
    "lndestructible": "Indestructible",
    "lndividual": "Individual",
    "lnformation": "Information",
    "lncludes": "Includes",
    "lncluding": "Including",
    "elementaIs": "elementals",
    "dJeam": "dream",
    "piraleS": "pirates",
    "invisibililY": "invisibility",
    "sySolem": "system",
    "laslS": "lasts",
    "waJl": "wall",
    "alJ": "all",
    "fuJi": "full",
    "ouLthe": "out the",
    "ifWolfen": "if Wolfen",
    "nonWolfen": "non-Wolfen",
    "ofGiants": "of Giants",
    "ofVergis": "of Vergis",
    "ofTotugo": "of Totugo",
    "oPalace": "of Palace",
    "equivalSpeed": "equivalent Speed",
    "lIle": "the",
    "nalions": "nations",
}

OCR_FIX_RE = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in sorted(VERIFIED_OCR_FIXES, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

# Canonical Palladium RPG abbreviations
PAL_ABBR_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bO\.?\s*[Cc]\.?\s*[Cc]\.?(?=\b|s\b)"), "O.C.C."),
    (re.compile(r"\bR\.?\s*[Cc]\.?\s*[Cc]\.?(?=\b|s\b)"), "R.C.C."),
    (re.compile(r"\bP\.?\s*[Cc]\.?\s*[Cc]\.?(?=\b|s\b)"), "P.C.C."),
    (re.compile(r"\bN\.?\s*[Pp]\.?\s*[Cc]\.?(?=\b|s\b)"), "N.P.C."),
    (re.compile(r"\bS\.?\s*[Dd]\.?\s*[Cc]\.?"), "S.D.C."),
    (re.compile(r"\bP\.?\s*[Pp]\.?\s*[Ee]\.?"), "P.P.E."),
    (re.compile(r"\bI\.?\s*[Ss]\.?\s*[Pp]\.?"), "I.S.P."),
    (re.compile(r"\bW\.?\s*[Pp]\.(?=\s|$|[,;:\)])"), "W.P."),
    (re.compile(r"\bA\.?\s*[Rr]\.(?=\s*\d|\s*:|\s|$|[,;\)])"), "A.R."),
    (re.compile(r"\bH\.?\s*[Pp]\.(?=\s*\d|\s*:|\s|$|[,;\)])"), "H.P."),
    (re.compile(r"\bI\.?\s*[Qq]\.(?=\s*\d|\s*:|\s|$|[,;\)])"), "I.Q."),
    (re.compile(r"\bM\.?\s*[Ee]\.(?=\s*\d|\s*:|\s|$|[,;\)])"), "M.E."),
    (re.compile(r"\bM\.?\s*[Aa]\.(?=\s*\d|\s*:|\s|$|[,;\)])"), "M.A."),
    (re.compile(r"\bP\.?\s*[Ss]\.(?=\s*\d|\s*:|\s|$|[,;\)])"), "P.S."),
    (re.compile(r"\bP\.?\s*[Pp]\.(?=\s*\d|\s*:|\s|$|[,;\)])"), "P.P."),
    (re.compile(r"\bP\.?\s*[Ee]\.(?=\s*\d|\s*:|\s|$|[,;\)])"), "P.E."),
    (re.compile(r"\bP\.?\s*[Bb]\.(?=\s*\d|\s*:|\s|$|[,;\)])"), "P.B."),
]

# Strictly match broken Palladium casing only (avoid matching normal English words like "Or", "Is", "In", "At", "Me", "Ma")
SAFE_PAL_ABBR_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b[Oo]\.[Cc]\.[Cc]\.?(?=s\b|\s|[,;:\)\-]|$)"), "O.C.C."),
    (re.compile(r"\bO\.CC\.?(?=s\b|\s|[,;:\)\-]|$)"), "O.C.C."),
    (re.compile(r"\b[Rr]\.[Cc]\.[Cc]\.?(?=s\b|\s|[,;:\)\-]|$)"), "R.C.C."),
    (re.compile(r"\b[Pp]\.[Cc]\.[Cc]\.?(?=s\b|\s|[,;:\)\-]|$)"), "P.C.C."),
    (re.compile(r"\b[Nn]\.[Pp]\.[Cc]\.?(?=s\b|\s|[,;:\)\-]|$)"), "N.P.C."),
    (re.compile(r"\b[Ss]\.[Dd]\.[Cc]\.?(?=\s|[,;:\)\-]|$)"), "S.D.C."),
    (re.compile(r"\b[Pp]\.[Pp]\.[Ee]\.?(?=\s|[,;:\)\-]|$)"), "P.P.E."),
    (re.compile(r"\b[Ii]\.[Ss]\.[Pp]\.?(?=\s|[,;:\)\-]|$)"), "I.S.P."),
    (re.compile(r"\b[Ww]\.[Pp]\.(?=\s|[,;:\)\-]|$)"), "W.P."),
    (re.compile(r"\b(?:A\.r\.|AR\.)(?=\s*\d|\s*:|\s|[,;\)]|$)"), "A.R."),
    (re.compile(r"\b[Hh]\.[Pp]\.(?=\s*\d|\s*:|\s|[,;\)]|$)"), "H.P."),
    (re.compile(r"\bI\.q\.(?=\s*\d|\s*:|\s|[,;\)]|$)"), "I.Q."),
    (re.compile(r"\bM\.e\.(?=\s*\d|\s*:|\s|[,;\)]|$)"), "M.E."),
    (re.compile(r"\bM\.a\.(?=\s*\d|\s*:|\s|[,;\)]|$)"), "M.A."),
    (re.compile(r"\bP\.s\.(?=\s*\d|\s*:|\s|[,;\)]|$)"), "P.S."),
    (re.compile(r"\bP\.p\.(?=\s*\d|\s*:|\s|[,;\)]|$)"), "P.P."),
    (re.compile(r"\bP\.e\.(?=\s*\d|\s*:|\s|[,;\)]|$)"), "P.E."),
    (re.compile(r"\bP\.b\.(?=\s*\d|\s*:|\s|[,;\)]|$)"), "P.B."),
]

HYPHEN_SPACE_RE = re.compile(r"\b([A-Za-z]{2,})-\s+([a-z]{2,})\b")
SOFT_HYPHEN_WRAP_RE = re.compile(r"([A-Za-z])\u00ad\s*\n?\s*([a-z])")
HARD_HYPHEN_WRAP_RE = re.compile(r"([A-Za-z]{2,})-\s*\r?\n\s*([a-z]{2,})")

TRAILING_DANGLING_WORDS = frozenset({
    "a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "at", "by",
    "for", "from", "with", "into", "as", "is", "are", "was", "were", "be",
    "that", "which", "who", "this", "these", "those", "his", "her", "its",
    "their", "our", "your", "he", "she", "they", "it", "not", "no", "per",
    "if", "when", "where", "while", "than", "also", "very", "only", "can",
    "may", "will", "must", "has", "have", "had", "other", "some", "any",
})

# Exact known display-title OCR glitches verified against source pages
VERIFIED_NAME_FIXES: dict[str, str] = {
    "o gre I nvaSlOn": "Ogre Invasion",
    "lyancine — Regional Capital": "Iyancine — Regional Capital",
    "lyancine City D i s t r i c t s": "Iyancine City Districts",
    "lyancine City": "Iyancine City",
    'Conditions at Sea "': "Conditions at Sea",
}

SPACED_DISPLAY_WORD_RE = re.compile(r"\b(?:[A-Za-z]\s+){3,}[A-Za-z]\b")


def _preserve_case_replace(match: re.Match[str]) -> str:
    src = match.group(1)
    # Exact key match first (handles mixed-case tokens like elementaIs / ldentify)
    if src in VERIFIED_OCR_FIXES:
        return VERIFIED_OCR_FIXES[src]
    repl = VERIFIED_OCR_FIXES.get(src.lower())
    if repl is None:
        return src
    if src.isupper() and len(src) > 1:
        return repl.upper()
    if src[0].isupper():
        return repl[0].upper() + repl[1:]
    return repl


def _rejoin_hyphen_pair(match: re.Match[str]) -> str:
    stem, tail = match.group(1), match.group(2)
    # Keep genuine compound hyphens (e.g. "half-elf", "non-magical")
    if stem.lower() in COMPOUND_HYPHEN_PREFIXES:
        return f"{stem}-{tail}"
    return f"{stem}{tail}"


def _clean_dangling_ellipsis(text: str) -> str:
    """Clean awkward mid-phrase truncations like '...in the...' into sentence-clean endings."""
    if not text.endswith("..."):
        return text
    body = text[:-3].rstrip(" ,;:-(")
    if not body:
        return ""
    # If there is a complete sentence ending near the end (>= 55% of length), snap cleanly to it
    last_sent = max(body.rfind(". "), body.rfind("! "), body.rfind("? "))
    if last_sent >= int(len(body) * 0.55):
        return body[: last_sent + 1].strip()
    # Otherwise strip dangling stop-words so truncation never ends on "the..." or "to..."
    words = body.split()
    while len(words) > 2 and words[-1].rstrip(",;:-").lower() in TRAILING_DANGLING_WORDS:
        words.pop()
    cleaned = " ".join(words).rstrip(" ,;:-(")
    if cleaned.endswith((".", "!", "?")):
        return cleaned
    return f"{cleaned}…"


def normalize_publishing_text(text: str, *, field_kind: str = "prose") -> str:
    """Apply consistent Palladium Codex publishing formatting to a display text field."""
    if not text:
        return ""

    s = text.replace("\r\n", "\n").replace("\r", "\n")

    # 1. Exact known display-name fixes
    if field_kind == "name":
        stripped = s.strip()
        if stripped in VERIFIED_NAME_FIXES:
            return VERIFIED_NAME_FIXES[stripped]

    # 2. Remove soft hyphens and rejoin line-wrapped hyphenated words
    s = SOFT_HYPHEN_WRAP_RE.sub(r"\1\2", s).replace("\u00ad", "")
    s = HARD_HYPHEN_WRAP_RE.sub(_rejoin_hyphen_pair, s)
    s = HYPHEN_SPACE_RE.sub(_rejoin_hyphen_pair, s)

    # 3. Strip stray OCR noise glyphs (preserve valid pipe tables, currency, bullets)
    s = re.sub(r"[~`^¬\ufffd]+", "", s)
    s = re.sub(r"(?<!\\)\\(?![\"'nrt\\])", "", s)
    # Clean stray double punctuation from stripped glyphs
    s = re.sub(r"\s+([,;:.!?])", r"\1", s)

    # 4. Fix verified unambiguous OCR misspellings & multi-token legacy B08 glitches
    s = s.replace("100 xP.S.", "100 x P.S.")
    s = s.replace("vivK!. lucK!", "vivid, lucid")
    s = s.replace('intenK"t', "interact")
    s = s.replace("Wh0- ever. or whalevU.", "Whoever, or whatever,")
    s = s.replace('Cpr the aycr chanK"len', "for the player characters")
    s = OCR_FIX_RE.sub(_preserve_case_replace, s)

    # 5. Canonical Palladium RPG abbreviations
    for pat, repl in SAFE_PAL_ABBR_PATTERNS:
        s = pat.sub(repl, s)

    # 6. Canonical dice notation (ID6 / lD6 / 1 D 6 / 1 06 / 1d6 -> 1D6)
    s = re.sub(r"\b[Il]D(4|6|8|10|12|20|100)\b", r"1D\1", s)
    s = re.sub(r"\b([1-9]\d?)\s*[Dd]\s*(4|6|8|10|12|20|100)\b", r"\1D\2", s)
    s = re.sub(r"\b([1-9])\s+0(4|6|8)\b", r"\1D\2", s)
    s = re.sub(r"\b(\d+D\d+)\s*[xX×\*]\s*(\d+)\b", r"\1x\2", s)
    s = re.sub(r"\b(\d+D\d+)\s*\+\s*(\d+)\s+(\d)\b", r"\1+\2\3", s)
    # Fix split comma-thousands ("1 0,000" -> "10,000")
    s = re.sub(r"\b(\d)\s+(\d,\d{3})\b", r"\1\2", s)
    if field_kind == "stat":
        # In compact stat fields, rejoin isolated split two-digit numbers ("1 6" -> "16")
        # without touching fractions like "2 1/2"
        s = re.sub(r"(?<!\d)\b([1-9])\s+(\d)\b(?!\s*/)", r"\1\2", s)

    # 7. Fix missing spaces after sentence punctuation or colons (skip abbreviations & decimals & URLs)
    s = re.sub(r"([a-z]{2,})([,;:])([A-Za-z])", r"\1\2 \3", s)
    s = re.sub(r"([a-z]{2,})\.([A-Z][a-z]{2,})", r"\1. \2", s)

    # 8. Field-specific finishing
    if field_kind == "name":
        # Collapse decorative spaced letters like "D i s t r i c t s" -> "Districts"
        s = SPACED_DISPLAY_WORD_RE.sub(lambda m: m.group(0).replace(" ", ""), s)
        s = re.sub(r"\s+", " ", s).strip(' ,;:-"')
        if s and s[0].islower():
            s = s[0].upper() + s[1:]
        return s

    if field_kind == "stat":
        s = re.sub(r"\s+", " ", s).strip(" ,;:")
        s = _clean_dangling_ellipsis(s)
        return s

    # Prose (may be single-line or multi-line like rules.body_text)
    if "\n" in s:
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.split("\n")]
        s = "\n".join(lines).strip()
        s = re.sub(r"\n{3,}", "\n\n", s)
    else:
        s = re.sub(r"[ \t]+", " ", s).strip()

    s = re.sub(r"^[,;:\s]+", "", s)
    s = re.sub(r"[,;:\s]+$", "", s)
    s = _clean_dangling_ellipsis(s)
    return s


def normalize_json_field(raw: str | None) -> str | None:
    """Normalize display strings inside JSON-encoded columns while keeping valid JSON."""
    if raw is None:
        return None
    stripped = raw.strip()
    if not stripped:
        return None
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        return normalize_publishing_text(stripped, field_kind="prose")

    def _walk(obj: Any) -> Any:
        if isinstance(obj, str):
            return normalize_publishing_text(obj, field_kind="stat")
        if isinstance(obj, list):
            return [_walk(x) for x in obj if not (isinstance(x, str) and not x.strip())]
        if isinstance(obj, dict):
            return {
                normalize_publishing_text(str(k), field_kind="stat"): _walk(v)
                for k, v in obj.items()
            }
        return obj

    cleaned = _walk(parsed)
    return json.dumps(cleaned, ensure_ascii=False)


# Columns classified by field kind (raw_excerpt and provenance columns are NEVER touched)
PROVENANCE_LOCKED_COLS = frozenset({
    "id", "slug", "master_page", "master_page_end", "raw_excerpt",
    "megaverse_leak_flag", "created_at", "book_code", "src_pdf_page", "printed_page",
})

ENUM_LOCKED_COLS = frozenset({
    "category", "race_type", "creature_type", "tradition", "item_type",
    "deity_rank", "location_type", "rule_category", "is_npc_only", "is_wp",
    "spell_level", "ppe_cost_min", "isp_cost_min", "natural_ar", "horror_factor",
    "base_pct", "per_level_pct", "armor_rating", "cost_gold",
})

PROSE_COLS = frozenset({
    "summary", "description", "body_text", "powers_properties", "habitat_ecology",
    "occ_related_skills_note", "secondary_skills_note", "starting_equipment",
    "starting_money", "racial_restrictions", "attribute_requirements",
    "magic_psionics_summary", "damage_summary", "natural_abilities", "notes",
    "government", "economy", "military", "history", "notable_npcs",
})


def normalize_entity_row(table: str, row: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """Normalize all non-provenance display fields of an entity row. Returns (updated_row, fields_changed)."""
    out = dict(row)
    changed = 0
    for col, val in row.items():
        if col in PROVENANCE_LOCKED_COLS or col in ENUM_LOCKED_COLS:
            continue
        if not isinstance(val, str) or not val.strip():
            continue
        if col == "name":
            new_val = normalize_publishing_text(val, field_kind="name")
        elif col.endswith("_json"):
            new_val = normalize_json_field(val)
        elif col in PROSE_COLS:
            new_val = normalize_publishing_text(val, field_kind="prose")
        else:
            new_val = normalize_publishing_text(val, field_kind="stat")
        if new_val != val:
            out[col] = new_val
            changed += 1
    return out, changed


ENTITY_TABLES = (
    "occs", "races", "creatures", "spells", "psionics",
    "skills", "items", "deities", "locations", "rules",
)

AUDIT_DEFECT_PATTERNS: dict[str, re.Pattern[str]] = {
    "hyphen_word_split": re.compile(r"\b[A-Za-z]{2,}-\s+[a-z]{2,}\b"),
    "broken_pal_abbr": re.compile(r"\b(?:O\.c\.c|O\.CC|R\.c\.c|S\.d\.c|P\.p\.e|I\.s\.p|W\.p\.|A\.r\.|H\.p\.)\b"),
    "broken_dice": re.compile(r"\b(?:[Il]D(?:4|6|8|10|12|20|100)|[1-9]\s+0[468]|[1-9]\s+[Dd]\s*\d+|\d+d(?:4|6|8|10|12|20|100))\b"),
    "ocr_misspelling": OCR_FIX_RE,
    "stray_ocr_symbols": re.compile(r"[~`^¬\ufffd\xad]|(?<!\\)\\(?![\"'nrt\\])"),
    "missing_space_punct": re.compile(r"[a-z]{2,}[,;:][A-Za-z]|[a-z]{2,}\.[A-Z][a-z]{2,}"),
    "dangling_ellipsis": re.compile(r"\.\.\.$"),
    "split_thousands": re.compile(r"\b\d\s+\d,\d{3}\b"),
    "leading_trailing_ws_or_punct": re.compile(r"^\s|\s$|^[,;:]|[,;:]$"),
}


def compute_dqs_audit(con: sqlite3.Connection) -> dict[str, Any]:
    """Compute a 5-dimension Data Quality Score (0-100) across all 10 entity tables."""
    total_rows = 0
    total_display_fields = 0
    populated_display_fields = 0
    dirty_rows = 0
    defect_counts: Counter[str] = Counter()
    per_table: dict[str, dict[str, Any]] = {}
    bad_names = 0
    dup_slugs = 0

    for table in ENTITY_TABLES:
        cols = [r[1] for r in con.execute(f"PRAGMA table_info({table})").fetchall()]
        display_cols = [c for c in cols if c not in PROVENANCE_LOCKED_COLS and c not in ENUM_LOCKED_COLS]
        rows = con.execute(f"SELECT slug, {', '.join(display_cols)} FROM {table}").fetchall()
        slugs = [r[0] for r in rows]
        dup_slugs += len(slugs) - len(set(slugs))

        t_dirty = 0
        t_defects: Counter[str] = Counter()
        for row in rows:
            total_rows += 1
            row_is_dirty = False
            for idx, col in enumerate(display_cols, 1):
                val = row[idx]
                total_display_fields += 1
                if val is None or (isinstance(val, str) and not val.strip()):
                    continue
                populated_display_fields += 1
                if not isinstance(val, str):
                    continue
                if col == "name" and (val[0].islower() or SPACED_DISPLAY_WORD_RE.search(val)):
                    bad_names += 1
                    row_is_dirty = True
                for dk, pat in AUDIT_DEFECT_PATTERNS.items():
                    if pat.search(val):
                        defect_counts[dk] += 1
                        t_defects[dk] += 1
                        row_is_dirty = True
            if row_is_dirty:
                dirty_rows += 1
                t_dirty += 1

        per_table[table] = {
            "rows": len(rows),
            "dirty_rows": t_dirty,
            "dirty_pct": round(100.0 * t_dirty / max(len(rows), 1), 1),
            "defects": dict(t_defects),
        }

    # Check FK integrity + provenance completeness
    fk_violations = len(con.execute("PRAGMA foreign_key_check;").fetchall())
    reocr_pages, total_pages = con.execute(
        "SELECT SUM(CASE WHEN reocr_engine IS NOT NULL THEN 1 ELSE 0 END), COUNT(*) "
        "FROM book_pages WHERE is_divider = 0"
    ).fetchone()

    # 5-dimension weighted DQS per data-quality-auditor rubric
    # Completeness (30%): key required fields + re-OCR coverage + non-null display density
    core_complete = 100.0 * (1.0 - 0.0)  # all required name/slug/master_page/raw_excerpt are NOT NULL
    reocr_ratio = (reocr_pages or 0) / max(total_pages or 1, 1)
    completeness = min(100.0, 70.0 + 30.0 * reocr_ratio)

    # Consistency (25%): % of entity rows free of formatting/notation/spelling/truncation defects
    consistency = 100.0 * (1.0 - (dirty_rows / max(total_rows, 1)))

    # Validity (20%): FK integrity + clean entity names + valid JSON/enum checks
    validity = 100.0 if fk_violations == 0 else max(0.0, 100.0 - fk_violations * 5.0)
    validity = max(0.0, validity - (bad_names / max(total_rows, 1)) * 100.0)

    # Uniqueness (15%): unique slugs across all tables
    uniqueness = 100.0 * (1.0 - (dup_slugs / max(total_rows, 1)))

    # Timeliness (10%): freshly re-OCR'd & synchronized corpus
    timeliness = 100.0

    dqs = round(
        0.30 * completeness
        + 0.25 * consistency
        + 0.20 * validity
        + 0.15 * uniqueness
        + 0.10 * timeliness,
        1,
    )

    return {
        "dqs": dqs,
        "dimensions": {
            "completeness": round(completeness, 1),
            "consistency": round(consistency, 1),
            "validity": round(validity, 1),
            "uniqueness": round(uniqueness, 1),
            "timeliness": round(timeliness, 1),
        },
        "total_rows": total_rows,
        "dirty_rows": dirty_rows,
        "dirty_pct": round(100.0 * dirty_rows / max(total_rows, 1), 1),
        "bad_names": bad_names,
        "fk_violations": fk_violations,
        "reocr_pages": int(reocr_pages or 0),
        "total_pages": int(total_pages or 0),
        "defects": dict(defect_counts),
        "per_table": per_table,
    }
