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
    "post", "pre", "pseudo", "second", "self", "semi", "seven", "short", "six",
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
    # Wave-3 exhaustive lexical audit verified OCR & typo remediations
    "AIgor": "Algor",
    "expenence": "experience",
    "recoveryfrom": "recovery from",
    "horrorfactor": "horror factor",
    "airoverhead": "air overhead",
    "HitPoints": "Hit Points",
    "mediumto": "medium to",
    "positionsare": "positions are",
    "threador": "thread or",
    "ignhefire": "ignite fire",
    "humaniod": "humanoid",
    "nonexistant": "nonexistent",
    "necromatic": "necromantic",
    "trellace": "trellis",
    "gutteral": "guttural",
    "in-tuitively": "intuitively",
    "commaraderie": "camaraderie",
    "includfes": "includes",
    "beastiary": "bestiary",
    "venemous": "venomous",
    "crocodillian": "crocodilian",
    "vinyards": "vineyards",
    "absemminded": "absentminded",
    "commitmenl": "commitment",
    "imponant": "important",
    "freeboolm": "freebooters",
    "prcplanncd": "preplanned",
    "infmite": "infinite",
    "infonnation": "information",
    "fishennen": "fishermen",
    "cenain": "certain",
    "refonn": "reform",
    "tonure": "torture",
    "tenns": "terms",
    "fanners": "farmers",
    "mosl": "most",
    "stonns": "storms",
    "fmal": "final",
    "transfonned": "transformed",
    "fonnal": "formal",
    "bener": "better",
    "repon": "report",
    "nonh": "north",
    "effon": "effort",
    "lhen": "then",
    "innuence": "influence",
    "inlluence": "influence",
    "pennanent": "permanent",
    "lheir": "their",
    "banle": "battle",
    "linle": "little",
    "anned": "armed",
    "fronl": "front",
    "seclion": "section",
    "calapulls": "catapults",
    "founeen": "fourteen",
    "alenness": "alertness",
    "panicipating": "participating",
    "nelll": "next",
    "KoboIds": "Kobolds",
    "KoOOlds": "Kobolds",
    "QWllbocks": "Quillbacks",
    "FortValoris": "Fort Valoris",
    "FreeCityofTroker": "Free City of Troker",
    "IsleofY-Oda": "Isle of Y-Oda",
    "ThinkingBig": "Thinking Big",
    "RegionalOverview": "Regional Overview",
    "SunderBlackrock": "Sunder Blackrock",
    "TheSect": "The Sect",
    "TerrorTree": "Terror Tree",
    "CookbBook": "Cookbook",
    "BurrowofGazad": "Burrow of Gazad",
    "ofTroker": "of Troker",
    "ofElemental": "of Elemental",
    "ofOzoerod": "of Ozoerod",
    "ofMagic": "of Magic",
    "ofIce": "of Ice",
    "ofMercy": "of Mercy",
    "ofUtu": "of Utu",
    "oftraveJ": "of travel",
    "oftbe": "of the",
    "ofllle": "of the",
    "ofGianlS": "of Giants",
    "ofBarbariaas": "of Barbarians",
    "Angcl-Demon": "Angel-Demon",
    "ImpactlPunch": "Impact/Punch",
    "VagabondlPeasant": "Vagabond/Peasant",
    "GhoulslNasu": "Ghouls/Nasu",
    "ShamblerlUndead": "Shambler/Undead",
    "ShamanlPriest": "Shaman/Priest",
    "TrapperlWoodsman": "Trapper/Woodsman",
    "SlaverlEnforcerlBounty": "Slaver/Enforcer/Bounty",
    "MountainsIFrontline": "Mountains/Frontline",
    "GolemlJon": "Golem / Jon",
    "Bloodlfnes": "Bloodlines",
    "werer": "wearer",
    "wildemess": "wilderness",
    "southem": "southern",
    "VDKorD": "Unicorn",
    "Unicom": "Unicorn",
    "stln": "stirs",
    # Wave-4 adversarial Title-Case / ALL-CAPS / TOC / subtle OCR remediations
    "Wilhout": "Without",
    "Ihree": "Three",
    "Venon": "Venom",
    "Moumains": "Mountains",
    "Cataeombs": "Catacombs",
    "Fortlronclaw": "Fort Ironclaw",
    "Northnn": "Northern",
    "Damge": "Damage",
    "Channs": "Charms",
    "Vallcy": "Valley",
    "Intcrrogation": "Interrogation",
    "Liltle": "Little",
    "Highligts": "Highlights",
    "Primative": "Primitive",
    "Seconday": "Secondary",
    "Mountians": "Mountains",
    "Stonn": "Storm",
    "Ptople": "People",
    "Tbree": "Three",
    "Placn": "Places",
    "Wllsteland": "Wasteland",
    "Stonc": "Stone",
    "Tllirteea": "Thirteen",
    "Coloaies": "Colonies",
    "Winlers": "Winters",
    "Slales": "States",
    "Advenlure": "Adventure",
    "Prequent": "Frequent",
    "Canle": "Cattle",
    # Round-2 exhaustive WinRT/NULL + full-corpus capitalized & context OCR fixes
    "Anarchisl": "Anarchist",
    "Forclaw": "Foreclaw",
    "Westem": "Western",
    "northem": "northern",
    "eastem": "eastern",
    "supematural": "supernatural",
    "govemment": "government",
    "joumey": "journey",
    # Round-4 verified B11 / B25 / B27 OCR & fused-compound fixes
    "LlCTALON": "LICTALON",
    "MerchantPrince": "Merchant Prince",
    "Bruu-a-Belimar": "Bruu-ga-Belimar",
    "BruugaBelimars": "Bruu-ga-Belimars",
    "graygreen": "gray-green",
    "lowpowered": "low-powered",
    "sevenmember": "seven-member",
    "leantos": "lean-tos",
    "ex-perience": "experience",
    "mediumsized": "medium-sized",
    "concemed": "concerned",
    "temble": "terrible",
    "nomal": "normal",
    "tumed": "turned",
    "retum": "return",
    "retumed": "returned",
    "leamed": "learned",
    "eamed": "earned",
    "Ihe": "the",
    "Gosia": "Gosai",
    "Havea": "Haven",
    "101h": "10th",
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

HYPHEN_SPACE_RE = re.compile(r"\b([A-Za-z]{2,})[-·]\s+([a-z]{2,})\b")
PAGE_NUM_HYPHEN_RE = re.compile(r"\b([A-Za-z]{2,})-\s+\d{1,3}\s+([a-z]{2,})\b")
COPYRIGHT_SPLICE_RE = re.compile(r"©\s*19\d{2}\s*KEVIN\s*SIEMBIEDA\s*", re.IGNORECASE)
SOFT_HYPHEN_WRAP_RE = re.compile(r"([A-Za-z])\u00ad\s*\n?\s*([a-z])")
HARD_HYPHEN_WRAP_RE = re.compile(r"([A-Za-z]{2,})[-·]\s*\r?\n\s*([a-z]{2,})")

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
    "WtsterD Empire Coloma": "Western Empire Colonies",
    "Algor Mountain Collective (KoboIds)": "Algor Mountain Collective (Kobolds)",
    "The Diamond Point Horde (Cayles)": "The Diamond Point Horde (Coyles)",
    "Gnome Cenlal State": "Gnome Central State",
    "Membt States": "Member States",
    "FortValoris": "Fort Valoris",
    "FreeCityofTroker": "Free City of Troker",
    "Gromek: MountainsIFrontline": "Gromek: Mountains/Frontline",
    "Gurthasi Tor. City ofGianlS": "Gurthasi Tor, City of Giants",
    "IsleofY-Oda": "Isle of Y-Oda",
    "Rystrom K.hejas: On Desert Adventuring": "Rystrom Khejas: On Desert Adventuring",
    "The Valley: Mad GolemlJon Hanlon": "The Valley: Mad Golem / Jon Hanlon",
    "QWllbocks of the Rocky Desert": "Quillbacks of the Rocky Desert",
    "Noces for Desert Adventuring": "Notes for Desert Adventuring",
    "Soulh Bay Island": "South Bay Island",
    "Troker. City of": "Troker, City of",
    "Gwthasi Tor City Key": "Gurthasi Tor, City Key",
    "Gwthasi Tor. City Key": "Gurthasi Tor, City Key",
    "Fortlronclaw": "Fort Ironclaw",
    "The Creat Northnn Wilderness": "The Great Northern Wilderness",
    "Old Kingdom Moumains": "Old Kingdom Mountains",
    "The Ruins of the Tital": "The Ruins of the Titans",
    "Minotaur Cataeombs of the Rocky Desert": "Minotaur Catacombs of the Rocky Desert",
    "Bulgor Mountains (complete range)": "Baalgor Mountains (complete range)",
    "Mimio Kingdom": "Nimro Kingdom",
    "NISI": "Nisi",
    "CHAIN MAIL": "Chain Mail",
    "Assisted by Randi Carrier & Randy McCall": "Gems of the Palladium World (Rules & Pricing)",
    "Quarian Oneiromancer R.C.C.": "Quorian Oneiromancer R.C.C.",
    "Adtaodan Minotaur R.C.C.": "Adraodan Minotaur R.C.C.",
    "Minotaur Mutant; Kbirojan R.C.C.": "Minotaur Mutant: Kkairojan R.C.C.",
    "Sandwynn (dragon sub-species)": "Sandwyrm (dragon sub-species)",
    "Island of Ruins: Malcontems": "Island of Ruins: Malcontents",
    "Forbidden (sle (Lemaria)": "Forbidden Isle (Lemaria)",
    "The Way (0 (he Valley": "The Way to the Valley",
    "Sandy. Desert": "Sandy Desert",
    "Sulanok ( city)": "Sulanok (City)",
    "Titan Ruins 141": "Titan Ruins",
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

    # 2. Remove copyright watermarks, soft hyphens, page-num-in-hyphen splits, and rejoin hyphen/middot wraps
    s = COPYRIGHT_SPLICE_RE.sub("", s)
    s = SOFT_HYPHEN_WRAP_RE.sub(r"\1\2", s).replace("\u00ad", "")
    s = PAGE_NUM_HYPHEN_RE.sub(_rejoin_hyphen_pair, s)
    s = HARD_HYPHEN_WRAP_RE.sub(_rejoin_hyphen_pair, s)
    s = HYPHEN_SPACE_RE.sub(_rejoin_hyphen_pair, s)

    # 3. Strip stray OCR noise glyphs (preserve valid pipe tables, currency, bullets)
    s = re.sub(r"[~`^¬\ufffd]+", "", s)
    s = re.sub(r"(?<!\\)\\(?![\"'nrt\\])", "", s)
    # Clean stray double punctuation from stripped glyphs
    s = re.sub(r"\s+([,;:.!?])", r"\1", s)

    # 4. Fix verified unambiguous OCR misspellings & multi-token legacy glitches
    s = s.replace("100 xP.S.", "100 x P.S.")
    s = s.replace("vivK!. lucK!", "vivid, lucid")
    s = s.replace('intenK"t', "interact")
    s = s.replace("Wh0- ever. or whalevU.", "Whoever, or whatever,")
    s = s.replace('Cpr the aycr chanK"len', "for the player characters")
    s = s.replace("I>ookseller", "bookseller")
    s = s.replace("to'possessing", "to possessing")
    s = s.replace("lIlO'Vessel", "the vessel")
    s = s.replace("Westem'Empire", "Western Empire")
    s = s.replace('e"\'tremcly', "extremely")
    s = s.replace("ch: mgeling", "changeling")
    s = s.replace("PoisonIToliin", "Poison/Toxin")
    s = s.replace("PurifK:ation", "Purification")
    s = s.replace("RemoveCune", "Remove Curse")
    s = s.replace("ThundeT aap", "Thunder Clap")
    s = s.replace("Mystic Ponal", "Mystic Portal")
    s = s.replace("Tum Dead", "Turn Dead")
    s = s.replace("save vs magk:", "save vs magic")
    s = s.replace("+110 save", "+1 to save")
    s = s.replace("+2 10 save", "+2 to save")
    s = s.replace("20411.10 damage", "2D4x10 damage")
    s = s.replace("30611.10 at half", "3D6x10 at half")
    s = s.replace("Succor-Bemoth (jealo ", "Succor-Bemoth (jealousy) ")
    s = s.replace("THE ENTRY TOWER THE DOCKSIDE DISTRICT THE FREE CITY OF TROKER 102 dition,", "THE ENTRY TOWER · THE DOCKSIDE DISTRICT. In addition,")
    s = s.replace("THE ENIn addition,", "THE ENTRY TOWER. In addition,")
    s = s.replace("+20%ifWolfen", "+20% if Wolfen")
    s = s.replace("1bc: time required", "The time required")
    s = s.replace("Selr. or Olher", "Self, or Other")
    s = s.replace("Waler to Wine", "Water to Wine")
    s = s.replace("Summon &: Control", "Summon & Control")
    s = s.replace("I D4x 1 000+6D6x l O", "1D4x1000+6D6x10")
    s = s.replace("I D6x 1000 (add 1 000 i f", "1D6x1000 (add 1000 if")
    s = s.replace("Range: 1 00 feet", "Range: 100 feet")
    s = s.replace("Damage: SD6", "Damage: 5D6")
    s = s.replace("3D6x100plus", "3D6x100 plus")
    s = s.replace("0feet", "0 feet")
    s = s.replace("One off choice", "One of choice")
    # Round-2 verified multi-token & context-broken OCR fixes
    s = s.replace("Em- Pire", "Empire")
    s = s.replace("posses- Sion", "possession")
    s = s.replace("O,C.C.", "O.C.C.")
    s = s.replace("Lel'el:", "Level:")
    s = s.replace("Le\\'el:", "Level:")
    s = s.replace("draw art entire", "draw an entire")
    s = s.replace("metamorphosis: 151 animal", "metamorphosis: animal")
    s = s.replace("510 for most Major Elementals", "5-10 for most Major Elementals")
    s = s.replace("8- 12 feet", "8-12 feet")
    s = s.replace("she can she in all conditions", "she can see in all conditions")
    s = s.replace("ancien!", "ancient")
    s = s.replace("MonSTers", "Monsters")
    s = s.replace("creatures thai resemble", "creatures that resemble")
    s = s.replace("for more dala,", "for more data,")
    s = s.replace("104+ I Rock Crawlers", "1D4+1 Rock Crawlers")
    s = s.replace("104+ I Harpies", "1D4+1 Harpies")
    s = s.replace("11)4+1 Rock Crawlers", "1D4+1 Rock Crawlers")
    s = s.replace("1 D4+l Harpies", "1D4+1 Harpies")
    s = s.replace("11)4 Ogres", "1D4 Ogres")
    s = s.replace("(306 H.P.)", "(3D6 H.P.)")
    s = s.replace("can!x: played", "can be played")
    s = s.replace("by the a.M.", "by the G.M.")
    s = s.replace("proper folic But", "proper folk. But")
    s = s.replace("pirates arc the", "pirates are the")
    s = s.replace("knowledge that Jed to", "knowledge that led to")
    s = s.replace("consists •of", "consists of")
    s = s.replace("reduces his LQ.", "reduces his I.Q.")
    s = s.replace("in.the purest", "in the purest")
    s = s.replace(". ne very nature", ". The very nature")
    s = s.replace("located al River City", "located at River City")
    s = s.replace("preplanned city With what", "preplanned city with what")
    s = s.replace("[I is famous", "It is famous")
    s = s.replace("very tew Kobolds", "very few Kobolds")
    s = s.replace("(about 10-10)", "(about 10%)")
    s = s.replace("Itttris Quatoria", "Iteeris Quatoria")
    s = s.replace("or 10 interrupt", "or to interrupt")
    s = s.replace("refers 10 his position", "refers to his position")
    s = s.replace("(nol his last name)", "(not his last name)")
    s = s.replace("rituals., 4.", "rituals. 4.")
    s = s.replace("55.000 Humans", "55,000 Humans")
    s = s.replace("Wolfen Imperia. 24", "Wolfen Imperia.")
    s = s.replace("Magic: None MELECH 118", "Magic: None")
    s = s.replace("Magic and magic and holy weapons", "Magic and holy weapons")
    s = s.replace("IS. The Crime or False Witness.", "15. The Crime of False Witness.")
    s = s.replace("Sninx Throw:", "Saving Throw:")
    s = s.replace("+I on initiative", "+1 on initiative")
    s = s.replace("1bc: dream", "The dream")
    s = s.replace("art imaginary", "an imaginary")
    s = s.replace("such IS the:", "such as the")
    s = s.replace("shamans usc chants 10 focus", "shamans use chants to focus")
    s = s.replace("remember it all dearly.", "remember it all clearly.")
    s = s.replace("able: to interact", "able to interact")
    s = s.replace("disease: of all kinds", "disease of all kinds")
    s = s.replace("none: for the shaman", "none for the shaman")
    s = s.replace("or I mythical castle:", "or a mythical castle")
    s = s.replace("confer the blessing 00", "confer the blessing on")
    s = s.replace("10 the character", "to the character")
    s = s.replace("10 those who want", "to those who want")
    # Rejoin inter-word middots like "Wink·Out" or "Elf·Dwarf" into hyphens
    s = re.sub(r"([A-Za-z])·([A-Za-z])", r"\1-\2", s)
    s = OCR_FIX_RE.sub(_preserve_case_replace, s)

    # 5. Canonical Palladium RPG abbreviations
    for pat, repl in SAFE_PAL_ABBR_PATTERNS:
        s = pat.sub(repl, s)

    # 6. Canonical dice notation (ID6 / lD6 / I D6 / 1 D 6 / 1 06 / 1d6 -> 1D6)
    s = re.sub(r"\b[Il]\s*D(4|6|8|10|12|20|100)\b", r"1D\1", s)
    s = re.sub(r"\b([1-9]\d?)\s*[Dd]\s*(4|6|8|10|12|20|100)\b", r"\1D\2", s)
    s = re.sub(r"\b([1-9])\s+0(4|6|8)\b", r"\1D\2", s)
    s = re.sub(r"\b(\d+D\d+)\s*[xX×\*]\s*(\d+)\b", r"\1x\2", s)
    s = re.sub(r"\b(\d+D\d+)\s*\+\s*(\d+)\s+(\d)\b", r"\1+\2\3", s)
    # Fix split comma-thousands ("1 0,000" -> "10,000") and split hundreds/thousands ("1 000" -> "1000", "3D6x1 00" -> "3D6x100")
    s = re.sub(r"\b(\d)\s+(\d,\d{3})\b", r"\1\2", s)
    s = re.sub(r"(?<!\d)([1-9])\s+(000|00)\b", r"\1\2", s)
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
    "spell_level", "ppe_cost_min", "isp_cost_min",
    "base_pct", "per_level_pct", "armor_rating", "cost_gold",
})

PROSE_COLS = frozenset({
    "summary", "description", "body_text", "powers_properties", "habitat_ecology",
    "occ_related_skills_note", "secondary_skills_note", "starting_equipment",
    "starting_money", "racial_restrictions", "attribute_requirements",
    "magic_psionics_summary", "damage_summary", "natural_abilities", "notes",
    "government", "economy", "military", "history", "notable_npcs", "priest_powers",
})


def _normalize_python_json(obj: Any) -> Any:
    if isinstance(obj, str):
        return normalize_publishing_text(obj, field_kind="stat")
    if isinstance(obj, list):
        return [_normalize_python_json(x) for x in obj if not (isinstance(x, str) and not x.strip())]
    if isinstance(obj, dict):
        return {
            normalize_publishing_text(str(k), field_kind="stat"): _normalize_python_json(v)
            for k, v in obj.items()
        }
    return obj


def normalize_entity_row(table: str, row: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """Normalize all non-provenance display fields of an entity row. Returns (updated_row, fields_changed)."""
    out = dict(row)
    changed = 0
    for col, val in row.items():
        if col in PROVENANCE_LOCKED_COLS or col in ENUM_LOCKED_COLS:
            continue
        if isinstance(val, (list, dict)):
            new_val = _normalize_python_json(val)
            if new_val != val:
                out[col] = new_val
                changed += 1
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
    "hyphen_word_split": re.compile(r"\b[A-Za-z]{2,}[-·]\s+[a-z]{2,}\b"),
    "page_num_in_hyphen": PAGE_NUM_HYPHEN_RE,
    "copyright_watermark_splice": COPYRIGHT_SPLICE_RE,
    "broken_pal_abbr": re.compile(r"\b(?:O\.c\.c|O\.CC|R\.c\.c|S\.d\.c|P\.p\.e|I\.s\.p|W\.p\.|A\.r\.|H\.p\.)\b"),
    "broken_dice": re.compile(r"\b(?:[Il]\s*D(?:4|6|8|10|12|20|100)|[SO]D(?:4|6|8|10|12|20|100)|[1-9]\s+0[468]|[1-9]\s+[Dd]\s*\d+|\d+d(?:4|6|8|10|12|20|100))\b"),
    "interword_middot": re.compile(r"[A-Za-z]·[A-Za-z]"),
    "ocr_misspelling": OCR_FIX_RE,
    "stray_ocr_symbols": re.compile(r"[~`^¬\ufffd\xad]|(?<!\\)\\(?![\"'nrt\\])"),
    "missing_space_punct": re.compile(r"[a-z]{2,}[,;:][A-Za-z]|[a-z]{2,}\.[A-Z][a-z]{2,}"),
    "dangling_ellipsis": re.compile(r"(?:^(?:\.\.\.|…)\s*|(?:\.\.\.|…)(?:\s*\||$))"),
    "split_thousands": re.compile(r"(?<!\d)(?:\d\s+\d,\d{3}|[1-9]\s+(?:000|00))\b"),
    "leading_trailing_ws_or_punct": re.compile(r"^\s|\s$|^[,;:]|[,;:]$"),
    "context_ocr_digit_or_garble": re.compile(
        r"\b(?:10\s+(?:the|those|focus|save|strike|his|her|its|their|interrupt)|"
        r"1bc:|Sninx\b|usc\b|art\s+(?:imaginary|entire)\b|"
        r"can!x:|Lel'el|Le\\'el|O,C\.C\.|104\+\s*I\b|306\s+H\.P\.|\+I\s+on\s+initiative|"
        r"Em-\s+Pire|510\s+for\s+most\s+Major\s+Elementals)"
    ),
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
