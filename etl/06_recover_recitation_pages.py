"""Recover the 173 Gemini-RECITATION-skipped prose pages in data/palladium_fantasy.db
using zero-cost local sources:
  1. Cross-printing Gemini re-OCR match (B01 <-> B02)
  2. Cleaner Vault 2.0 PDF embedded text layers (B04 Dragons & Gods, B06 Old Ones, B11 Book 05)
  3. 300-DPI Dual-Column Windows WinRT OCR (Windows.Media.Ocr.OcrEngine)

Strict invariants:
  - Always preserves legacy_raw_text untouched for provenance & rules_issues verification.
  - Only promotes candidate text when word_count >= 72% of legacy AND lexical defect rate
    strictly improves.
  - Re-anchors any staging/DB entity raw_excerpt on modified pages to the clean verbatim
    substring in the updated book_pages.raw_text (preserving 100% test_etl_core/world parity).

Usage:
  python etl/06_recover_recitation_pages.py --dry-run
  python etl/06_recover_recitation_pages.py --apply
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf
import wordfreq
from spellchecker import SpellChecker

PROJECT_ROOT = Path(__file__).resolve().parent.parent
COMPENDIUM_ROOT = Path(
    os.environ.get(
        "PFRPG_COMPENDIUM_ROOT",
        str(PROJECT_ROOT.parent / "palladium-fantasy-compendium"),
    )
)
SOURCES_DIR = COMPENDIUM_ROOT / "sources"
VAULT2_DIR = Path(
    os.environ.get(
        "PFRPG_VAULT2_DIR",
        str(
            Path.home()
            / "Downloads"
            / "docs"
            / "Tabletop Gamez"
            / "Vault 2.0"
            / "Vault2.0.-.TTRPG-Gamebooks"
            / "Palladium Fantasy"
        ),
    )
)
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
STAGING_DIR = PROJECT_ROOT / "data" / "staging"
CACHE_DIR = PROJECT_ROOT / "data" / "reocr_cache" / "local_recovery"

VAULT2_CLEAN_MAP: dict[str, list[str]] = {
    "B01": [
        r"2nd edition\PFRPG 2nd ed - Corebook - Main Book - 1st 1996 {PAL450P}.pdf",
        r"2nd edition\PFRPG 2nd ed - Corebook - Main Book - 3rd 1998 {PAL450}.pdf",
    ],
    "B02": [
        r"2nd edition\PFRPG 2nd ed - Corebook - Main Book - 3rd 1998 {PAL450}.pdf",
        r"2nd edition\PFRPG 2nd ed - Corebook - Main Book - 1st 1996 {PAL450P}.pdf",
    ],
    "B04": [
        r"2nd edition\PFRPG 2nd ed - Sourcebook - Dragons & Gods {PAL451}.pdf",
        r"2nd edition\PFRPG 2nd ed - Sourcebook - Dragons & Gods {PAL451P}.pdf",
    ],
    "B06": [
        r"2nd edition\PFRPG 2nd ed - Book 02 - Old Ones {PAL453P}.pdf",
    ],
    "B07": [
        r"1st edition\PFRPG 1st ed - Book 02 - Old Ones {PAL453P}.pdf",
    ],
    "B08": [
        r"2nd edition\PFRPG 2nd ed - Book 03 - Adventures on the High Seas {PAL455}.pdf",
    ],
    "B09": [
        r"1st edition\PFRPG 1st ed - Book 03 - Adventures on the High Seas {PAL455P}.pdf",
    ],
    "B11": [
        r"1st edition\PFRPG 1st ed - Book 05 - Further Adventures in the Northern Wilderness - 1st ed {PAL457}.pdf",
    ],
    "B12": [
        r"1st edition\PFRPG 1st ed - Book 06 - Island at the Edge of the World - 2nd Print {PAL458}.pdf",
        r"PFRPG - Book 06 - Island at the Edge of the World - 1st Ed 1st Print- PAL458P.pdf",
    ],
    "B13": [
        r"PFRPG - Book 07 - Yin - Sloth Jungles - 1st Ed - PAL459P.pdf",
    ],
    "B14": [
        r"1st edition\PFRPG 1st ed - Book 08 - The Western Empire {PAL462}.pdf",
    ],
    "B17": [
        r"1st edition\PFRPG 1st ed - Book 11 - Eastern Territory {PAL465}.pdf",
    ],
    "B18": [
        r"1st edition\PFRPG 1st ed - Book 12 - Library Of Bletherad {PAL466}.pdf",
    ],
    "B19": [
        r"1st edition\PFRPG 1st ed - Book 13 - Northern Hinterlands {PAL467}.pdf",
    ],
    "B20": [
        r"1st edition\PFRPG 1st ed - Book 14 - Lands Of The Damned 1 - Chaos Lands - PAL468.pdf",
    ],
}

ENTITY_TABLES = (
    "occs", "races", "creatures", "spells", "psionics",
    "skills", "items", "deities", "locations", "rules",
)

WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\u2019-]*[A-Za-z]|[A-Za-z]{2,}")
HYPHEN_LINE_RE = re.compile(r"([A-Za-z]{2,})[-·\u00ad]\s*\r?\n\s*([a-z]{2,})")

COMPOUND_KEEP = frozenset({
    "all", "anti", "co", "cross", "double", "extra", "first", "five", "four", "full",
    "half", "hand", "high", "long", "low", "mega", "mid", "mini", "multi", "non",
    "off", "one", "out", "over", "post", "pre", "pseudo", "second", "self",
    "semi", "short", "six", "sub", "super", "third", "three", "tri", "two", "ultra",
    "under", "well", "wolf", "man", "god", "fire", "ice", "iron", "stone", "silver",
    "gold", "blood", "shadow", "soul", "mind", "spell", "magic", "rune", "battle", "war",
})

# Safe, unambiguous OCR typo replacements for non-Gemini (WinRT/NULL/Vault2) book_pages.
# Strict rule: NEVER alters valid English or Palladium canon; always keeps legacy_raw_text intact.
SAFE_PAGE_OCR_FIXES: dict[str, str] = {
    "southem": "southern",
    "northem": "northern",
    "westem": "western",
    "eastem": "eastern",
    "wildemess": "wilderness",
    "supematural": "supernatural",
    "govemment": "government",
    "govemments": "governments",
    "joumey": "journey",
    "joumeys": "journeys",
    "concemed": "concerned",
    "conceming": "concerning",
    "temble": "terrible",
    "tembly": "terribly",
    "nomal": "normal",
    "nomally": "normally",
    "tumed": "turned",
    "tuming": "turning",
    "retum": "return",
    "retums": "returns",
    "retumed": "returned",
    "retuming": "returning",
    "leam": "learn",
    "leams": "learns",
    "leamed": "learned",
    "leaming": "learning",
    "eamed": "earned",
    "eaming": "earning",
    "pennanent": "permanent",
    "pennanently": "permanently",
    "lhey": "they",
    "lhe": "the",
    "tbe": "the",
    "thc": "the",
    "Ihe": "the",
    "TIle": "The",
    "wilh": "with",
    "witb": "with",
    "fanners": "farmers",
    "anned": "armed",
    "femwood": "fernwood",
    "femwoods": "fernwoods",
    "camage": "carnage",
    "adventunng": "adventuring",
    "amvals": "arrivals",
    "amval": "arrival",
    "AIthough": "Although",
    "Elf-DwarfWar": "Elf-Dwarf War",
    "poinlS": "points",
    "prieslS": "priests",
    "laslS": "lasts",
    "invisibililY": "invisibility",
    "aclually": "actually",
    "fcxus": "focus",
    "perfom": "perform",
    "exFrience": "experience",
    "protecticyt": "protection",
    "imtiative": "initiative",
    "uue": "true",
    "increasingiy": "increasingly",
    "suecessful": "successful",
    "infonnation": "information",
    "imponant": "important",
    "cenain": "certain",
    "bener": "better",
    "effon": "effort",
    "nonh": "north",
    "banle": "battle",
    "linle": "little",
    "fronl": "front",
    "seclion": "section",
    "calapulls": "catapults",
    "founeen": "fourteen",
    "alenness": "alertness",
    "panicipating": "participating",
    "transfonned": "transformed",
    "fonnal": "formal",
    "refonn": "reform",
    "stonns": "storms",
    "tenns": "terms",
    "tonure": "torture",
    "fmal": "final",
    "infmite": "infinite",
    "innuence": "influence",
    "inlluence": "influence",
    "fishennen": "fishermen",
    "repon": "report",
    "lheir": "their",
    "lhen": "then",
    "mosl": "most",
    "Anarchisl": "Anarchist",
    "expenence": "experience",
    "rnagic": "magic",
    "rnore": "more",
    "rnost": "most",
    "frorn": "from",
    "tirne": "time",
    "hurnan": "human",
    "darnage": "damage",
    "sorne": "some",
    "corne": "come",
    "becorne": "become",
    "horne": "home",
    "sarne": "same",
    "narne": "name",
    "narned": "named",
    "garne": "game",
    "flarne": "flame",
    "storrn": "storm",
    "enerny": "enemy",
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
    "pcrcent": "percent",
    "whieh": "which",
    "whicb": "which",
    "whcn": "when",
    "whcrc": "where",
    "bctween": "between",
    "cvery": "every",
    "bave": "have",
    "beeu": "been",
    "eould": "could",
    "wonld": "would",
    "shonld": "should",
    "snch": "such",
    "mnch": "much",
    "mnst": "must",
    "abont": "about",
    "npon": "upon",
    "nnder": "under",
    "yonr": "your",
    "lcvcl": "level",
    "wcapon": "weapon",
    "wcapons": "weapons",
    "shicld": "shield",
    "knlght": "knight",
    "wlzard": "wizard",
    "prlest": "priest",
    "pslonlc": "psionic",
    "pslonlcs": "psionics",
    "annor": "armor",
    "fonn": "form",
    "fonns": "forms",
    "tonnent": "torment",
    "nurnber": "number",
    "feef": "feet",
    "Ihree": "Three",
    "lotal": "total",
    "Sludies": "studies",
    "tcn": "ten",
    "IWO": "two",
    "twO": "two",
    "101h": "10th",
    "re-duced": "reduced",
    "re-ceive": "receive",
    "re-ceived": "received",
    "re-ceives": "receives",
    "re-ceiving": "receiving",
    "re-gardless": "regardless",
    "re-ligious": "religious",
    "re-ligion": "religion",
    "re-sponsibility": "responsibility",
    "re-sponsible": "responsible",
    "re-fers": "refers",
    "re-ferred": "referred",
    "re-quire": "require",
    "re-quired": "required",
    "re-quires": "requires",
    "re-quiring": "requiring",
    "re-main": "remain",
    "re-mains": "remains",
    "re-mained": "remained",
    "re-maining": "remaining",
    "re-sult": "result",
    "re-sults": "results",
    "re-turn": "return",
    "re-turned": "returned",
    "re-turning": "returning",
    "re-lease": "release",
    "re-leased": "released",
    "re-member": "remember",
    "re-members": "remembers",
    "re-cently": "recently",
    "re-ally": "really",
    "over-heard": "overheard",
    # Round-3 verified unambiguous non-Gemini book_pages OCR typos
    "moming": "morning",
    "momings": "mornings",
    "aftemoon": "afternoon",
    "aftemoons": "afternoons",
    "fumiture": "furniture",
    "furnirure": "furniture",
    "detemined": "determined",
    "detennined": "determined",
    "transfomed": "transformed",
    "sornebody": "somebody",
    "eastemmost": "easternmost",
    "westemmost": "westernmost",
    "northemmost": "northernmost",
    "southemmost": "southernmost",
    "kingdorns": "kingdoms",
    "kingdorn": "kingdom",
    "joumeymen": "journeymen",
    "jouneyman": "journeyman",
    "infemals": "infernals",
    "infemal": "infernal",
    "etemally": "eternally",
    "etemity": "eternity",
    "etemal": "eternal",
    "moumed": "mourned",
    "mouming": "mourning",
    "fimly": "firmly",
    "finnly": "firmly",
    "norrnal": "normal",
    "norrnally": "normally",
    "completeiy": "completely",
    "fonner": "former",
    "fonnerly": "formerly",
    "fomer": "former",
    "diffcult": "difficult",
    "diffculty": "difficulty",
    "bumed": "burned",
    "buming": "burning",
    "sharnan": "shaman",
    "sharnans": "shamans",
    "becorning": "becoming",
    "confinn": "confirm",
    "confinned": "confirmed",
    "altemative": "alternative",
    "altematives": "alternatives",
    "pattem": "pattern",
    "pattems": "patterns",
    "conunon": "common",
    "conunonly": "commonly",
    "govem": "govern",
    "govemed": "governed",
    "goveming": "governing",
    "undemeath": "underneath",
    "stubbom": "stubborn",
    "stubbomly": "stubbornly",
    "pennission": "permission",
    "forrns": "forms",
    "forrn": "form",
    "lhis": "this",
    "lhere": "there",
    "lhose": "those",
    "lhese": "these",
    "littie": "little",
    "cornplete": "complete",
    "cornpletely": "completely",
    "segrnent": "segment",
    "segrnents": "segments",
    "evetybody": "everybody",
    "individuai": "individual",
    "walchman's": "watchman's",
    "walchman": "watchman",
    "infliclS": "inflicts",
    "adull": "adult",
    "assislants": "assistants",
    "cilizens": "citizens",
    "proponions": "proportions",
    "reponed": "reported",
    "vesseis": "vessels",
    "behalfof": "behalf of",
    "ofworks": "of works",
    "andthis": "and this",
    "oftiny": "of tiny",
    "thepower": "the power",
    "ofcrafting": "of crafting",
    "ofCircle": "of Circle",
    "expenenced": "experienced",
    "exFrienced": "experienced",
    "specificany": "specifically",
    "taxidemied": "taxidermied",
    "destuction": "destruction",
    "trutn": "truth",
    "tertible": "terrible",
    "refom": "reform",
    "refoms": "reforms",
    "unomcial": "unofficial",
    "offcers": "officers",
    "omcers": "officers",
    "offigers": "officers",
    "civilizd": "civilized",
    "civilimtion": "civilization",
    "consuuction": "construction",
    "rarppant": "rampant",
    "selectton": "selection",
    "gound": "ground",
    "barbaians": "barbarians",
    "hallucinagemc": "hallucinogenic",
    "prtnciply": "principally",
    "occpies": "occupies",
    "camion-eaters": "carrion-eaters",
    "ireconcilable": "irreconcilable",
    "havg": "have",
    "incrediffy": "incredibly",
    "engagtng": "engaging",
    "posesses": "possesses",
    "vamish": "varnish",
    "amving": "arriving",
    "believd": "believed",
    "ummportant": "unimportant",
    "gaveyard": "graveyard",
    "railmg": "railing",
    "geople": "people",
    "zoncem": "concern",
    "zourse": "course",
    "workrcxyns": "workrooms",
    "fnends": "friends",
    "psitive": "positive",
    "directio'n": "direction",
    "krumrnholz": "krummholz",
    "re-quirements": "requirements",
    "re-ality": "reality",
    "re-moval": "removal",
    "re-spond": "respond",
    "re-bels": "rebels",
    "re-puted": "reputed",
    "war-riors": "warriors",
    "kneees": "knees",
}

_SAFE_PAGE_OCR_RE = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in sorted(SAFE_PAGE_OCR_FIXES, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)


def clean_non_gemini_page_text(text: str) -> str:
    """Apply safe deterministic OCR typo fixes to non-Gemini book_pages text."""
    if not text:
        return ""
    s = rejoin_wraps(text)
    s = s.replace("xlO", "x10").replace("xIO", "x10").replace("x1O", "x10")
    s = s.replace("O,C.C.", "O.C.C.").replace("Lel'el:", "Level:").replace("Le\\'el:", "Level:")
    s = s.replace("citi2\nzen", "citizen").replace("theret\nfore", "therefore")
    s = s.replace("(306 H.P.)", "(3D6 H.P.)").replace("(seln", "(self)")
    s = s.replace("just relu.", "just relax.")

    def _rep(m: re.Match[str]) -> str:
        src = m.group(1)
        if src in SAFE_PAGE_OCR_FIXES:
            return SAFE_PAGE_OCR_FIXES[src]
        repl = SAFE_PAGE_OCR_FIXES.get(src.lower())
        if repl is None:
            return src
        if src.isupper() and len(src) > 1:
            return repl.upper()
        if src[0].isupper():
            return repl[0].upper() + repl[1:]
        return repl

    s = _SAFE_PAGE_OCR_RE.sub(_rep, s)
    return s

_SPELL = SpellChecker()


def _is_known_word(tok: str) -> bool:
    t = tok.strip("'-'\u2019").replace("\u2019", "'")
    if len(t) <= 1:
        return True
    tl = t.lower()
    if tl in _SPELL or wordfreq.zipf_frequency(tl, "en") >= 1.5:
        return True
    if tl.endswith("'s") and _is_known_word(tl[:-2]):
        return True
    if "-" in tl:
        parts = [p for p in tl.split("-") if p]
        if parts and all(len(p) <= 1 or p in _SPELL or wordfreq.zipf_frequency(p, "en") >= 1.5 for p in parts):
            return True
    if re.fullmatch(r"[ivxlcdm]+", tl) and len(tl) <= 6:
        return True
    return False


def text_defect_score(text: str) -> tuple[float, int, int]:
    """Return (oov_per_1k_lowercase_mixed, defect_count, total_words)."""
    toks = WORD_RE.findall(text or "")
    n = len(toks)
    if n == 0:
        return 999.0, 0, 0
    bad = 0
    for w in toks:
        # Focus strongly on lowercase/mixed-case OOV + obvious OCR noise (ignores Title-Case fantasy names)
        if not _is_known_word(w):
            if w.islower() or (any(c.isupper() for c in w[1:]) and not w.isupper()):
                bad += 1
            elif len(w) >= 4 and re.search(r"[Il][A-Z]|[a-z][A-Z]|rn|nn|cl", w):
                bad += 1
    # Also penalize stray OCR symbols and middot word splits
    bad += len(re.findall(r"[~`^¬\ufffd]|·\s+[a-z]", text or ""))
    return round(1000.0 * bad / n, 2), bad, n


def rejoin_wraps(text: str) -> str:
    def _rep(m: re.Match[str]) -> str:
        a, b = m.group(1), m.group(2)
        al = a.lower()
        bl = b.lower()
        if al == "re":
            if bl in ("roll", "enter", "equip", "arm", "enact", "use", "try", "ignite", "examine") or f"re{bl}" not in _SPELL:
                return f"{a}-{b}"
            return f"{a}{b}"
        if al in COMPOUND_KEEP:
            # Don't keep hyphen on "over-heard" if closed word is standard and not a compound prefix like "half-"
            if al in ("over", "under", "out", "sub", "pre", "post") and f"{al}{bl}" in _SPELL:
                return f"{a}{b}"
            return f"{a}-{b}"
        return f"{a}{b}"
    s = text.replace("\r\n", "\n").replace("\r", "\n")
    s = HYPHEN_LINE_RE.sub(_rep, s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def extract_two_col_pdf_text(page: pymupdf.Page) -> str:
    """Extract embedded PDF text blocks in clean 2-column reading order."""
    rect = page.rect
    mid = rect.width * 0.5
    blocks = page.get_text("blocks")
    top_wide: list[tuple[float, float, str]] = []
    left_col: list[tuple[float, float, str]] = []
    right_col: list[tuple[float, float, str]] = []
    for b in blocks:
        if len(b) < 5 or (len(b) >= 7 and b[6] != 0):
            continue
        x0, y0, x1, y1, txt = b[0], b[1], b[2], b[3], str(b[4] or "").strip()
        if not txt:
            continue
        width = x1 - x0
        if width > rect.width * 0.62 and x0 < mid - 20 and x1 > mid + 20:
            top_wide.append((y0, x0, txt))
        elif (x0 + x1) * 0.5 < mid:
            left_col.append((y0, x0, txt))
        else:
            right_col.append((y0, x0, txt))
    top_wide.sort()
    left_col.sort()
    right_col.sort()
    # Place full-width headers before columns and full-width footers after
    header_wide = [t for y, _, t in top_wide if y < rect.height * 0.25]
    mid_wide = [t for y, _, t in top_wide if rect.height * 0.25 <= y <= rect.height * 0.85]
    footer_wide = [t for y, _, t in top_wide if y > rect.height * 0.85]
    parts = header_wide + [t for _, _, t in left_col] + mid_wide + [t for _, _, t in right_col] + footer_wide
    return rejoin_wraps("\n".join(parts))


def jaccard_sim(a: str, b: str) -> float:
    sa = {w.lower() for w in WORD_RE.findall(a) if len(w) >= 4}
    sb = {w.lower() for w in WORD_RE.findall(b) if len(w) >= 4}
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def detect_gutter_and_crop_rects(page: pymupdf.Page) -> list[pymupdf.Rect]:
    """Detect if a scanned page has a clean 2-column vertical gutter and return ordered crop rects."""
    rect = page.rect
    pix = page.get_pixmap(dpi=60, colorspace=pymupdf.csGRAY, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    h, w = arr.shape
    # Check vertical center band [0.45w .. 0.55w] excluding top 12% and bottom 8%
    y_top = int(h * 0.14)
    y_bot = int(h * 0.92)
    x_l = int(w * 0.45)
    x_r = int(w * 0.55)
    band = arr[y_top:y_bot, x_l:x_r]
    col_ink = np.mean(band < 175, axis=0)
    min_idx = int(np.argmin(col_ink))
    min_ink = float(col_ink[min_idx])

    if min_ink <= 0.025:
        split_x = rect.width * ((x_l + min_idx) / max(w, 1))
        # Check if there's a wide banner header across the gutter at top 14%
        top_band = arr[int(h * 0.04) : y_top, x_l:x_r]
        top_gutter_ink = float(np.min(np.mean(top_band < 175, axis=0))) if top_band.size else 0.0
        if top_gutter_ink > 0.04:
            hdr_y = rect.height * 0.14
            return [
                pymupdf.Rect(0, 0, rect.width, hdr_y + 4),
                pymupdf.Rect(0, hdr_y, split_x + 3, rect.height),
                pymupdf.Rect(split_x - 3, hdr_y, rect.width, rect.height),
            ]
        return [
            pymupdf.Rect(0, 0, split_x + 3, rect.height),
            pymupdf.Rect(split_x - 3, 0, rect.width, rect.height),
        ]
    return [rect]


def run_batched_winrt_ocr(image_paths: list[Path]) -> dict[str, str]:
    """Run Windows WinRT OcrEngine in a single PowerShell process over all PNG strips."""
    if not image_paths:
        return {}
    ps_script = r"""
param([string]$ManifestPath, [string]$OutPath)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.StorageFile,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
$paths = Get-Content -LiteralPath $ManifestPath -Encoding UTF8 | ConvertFrom-Json
$results = @{}
foreach ($p in $paths) {
    try {
        $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($p)) ([Windows.Storage.StorageFile])
        $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bmp = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $res = Await ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
        $lines = @()
        foreach ($line in $res.Lines) { $lines += $line.Text }
        $results[$p] = ($lines -join "`n")
        $stream.Dispose()
    } catch {
        $results[$p] = ""
    }
}
$results | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $OutPath -Encoding UTF8
"""
    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        ps_file = td_p / "batch_ocr.ps1"
        manifest = td_p / "manifest.json"
        out_json = td_p / "out.json"
        ps_file.write_text(ps_script, encoding="utf-8")
        manifest.write_text(json.dumps([str(p) for p in image_paths]), encoding="utf-8")
        subprocess.run(
            [
                "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                "-File", str(ps_file),
                "-ManifestPath", str(manifest),
                "-OutPath", str(out_json),
            ],
            check=True,
        )
        return json.loads(out_json.read_text(encoding="utf-8-sig"))


def find_matching_excerpt(new_page_text: str, old_excerpt: str, entity_name: str) -> str | None:
    """Locate the cleanest verbatim substring in new_page_text matching old_excerpt."""
    if not new_page_text or not old_excerpt:
        return None
    if old_excerpt in new_page_text:
        return old_excerpt

    target_len = max(120, min(len(old_excerpt), 650))
    # 1. Try anchoring directly on entity name
    name_clean = re.sub(r"\s*\([^)]*\)$", "", entity_name).strip()
    search_terms = [entity_name.strip(), name_clean]
    if ":" in name_clean:
        search_terms.append(name_clean.split(":", 1)[1].strip())
        search_terms.append(name_clean.split(":", 1)[0].strip())

    for term in search_terms:
        if len(term) < 4:
            continue
        m = re.search(re.escape(term), new_page_text, re.IGNORECASE)
        if m:
            start = max(0, m.start() - 20)
            # Snap start to line start if close
            nl = new_page_text.rfind("\n", max(0, start - 40), m.start())
            if nl != -1:
                start = nl + 1
            end = min(len(new_page_text), start + target_len)
            sub = new_page_text[start:end].strip()
            if len(sub) >= 25 and sub in new_page_text:
                return sub

    # 2. Sliding window Jaccard token match against old_excerpt
    old_words = {w.lower() for w in WORD_RE.findall(old_excerpt) if len(w) >= 4}
    if not old_words:
        return None
    step = 40
    best_score = 0.0
    best_span: tuple[int, int] | None = None
    for start in range(0, max(1, len(new_page_text) - 80), step):
        end = min(len(new_page_text), start + target_len)
        win = new_page_text[start:end]
        win_words = {w.lower() for w in WORD_RE.findall(win) if len(w) >= 4}
        if not win_words:
            continue
        inter = len(old_words & win_words)
        score = inter / max(1, min(len(old_words), len(win_words)))
        if score > best_score:
            best_score = score
            best_span = (start, end)
    if best_span and best_score >= 0.25:
        sub = new_page_text[best_span[0] : best_span[1]].strip()
        if len(sub) >= 25 and sub in new_page_text:
            return sub
    return None


def recover_pages(apply: bool = False, dpi: int = 300) -> dict[str, Any]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB_PATH))
    con.execute("PRAGMA foreign_keys = ON;")

    fn_map = dict(con.execute("SELECT book_code, filename FROM sources").fetchall())
    targets = con.execute(
        """
        SELECT master_page, master_ref, book_code, src_pdf_page, printed_page, raw_text, legacy_raw_text, reocr_engine
        FROM book_pages
        WHERE is_divider = 0 AND char_count >= 150
          AND (
            reocr_engine IS NULL
            OR (
              reocr_engine NOT LIKE 'gemini%'
              AND reocr_engine NOT LIKE 'b02_gemini%'
              AND reocr_engine NOT LIKE 'cross_gemini%'
            )
          )
        ORDER BY master_page
        """
    ).fetchall()

    # Preload Gemini re-OCR pages for B01 & B02 cross-matching
    b01_b02_clean: dict[str, list[tuple[int | None, str, str]]] = {"B01": [], "B02": []}
    for bc in ("B01", "B02"):
        for pp, mref, rt in con.execute(
            "SELECT printed_page, master_ref, raw_text FROM book_pages "
            "WHERE book_code = ? AND is_divider = 0 AND reocr_engine LIKE 'gemini%'",
            (bc,),
        ):
            b01_b02_clean[bc].append((pp, str(mref), str(rt or "")))

    # Preload Vault 2.0 clean PDFs (list per book_code)
    vault_docs: dict[str, list[tuple[str, pymupdf.Document]]] = {}
    for bc, rels in VAULT2_CLEAN_MAP.items():
        for rel in rels:
            vp = VAULT2_DIR / rel
            if vp.exists():
                vault_docs.setdefault(bc, []).append((Path(rel).name, pymupdf.open(str(vp))))

    candidates: dict[int, dict[str, Any]] = {}
    need_winrt: list[tuple[int, str, str, int, str]] = []

    for mp, mref, bc, src_p, printed_p, raw_text, _leg, cur_eng in targets:
        old_rate, old_bad, old_words = text_defect_score(raw_text)
        best: dict[str, Any] = {
            "master_page": mp,
            "master_ref": mref,
            "book_code": bc,
            "src_pdf_page": src_p,
            "cur_engine": cur_eng,
            "old_rate": old_rate,
            "old_bad": old_bad,
            "old_words": old_words,
            "best_engine": None,
            "best_text": None,
            "best_rate": old_rate,
            "best_bad": old_bad,
            "best_words": old_words,
        }

        # Pass A: B01 <-> B02 cross-match
        if bc in ("B01", "B02"):
            other = "B02" if bc == "B01" else "B01"
            for opp, omref, ort in b01_b02_clean[other]:
                if printed_p is not None and opp is not None and abs(printed_p - opp) > 6:
                    continue
                sim = jaccard_sim(raw_text, ort)
                if sim >= 0.65:
                    nr, nb, nw = text_defect_score(ort)
                    if nw >= 0.72 * old_words and nr < best["best_rate"]:
                        best.update({
                            "best_engine": f"cross_gemini_{other}({omref})",
                            "best_text": ort,
                            "best_rate": nr,
                            "best_bad": nb,
                            "best_words": nw,
                        })

        # Pass B: Vault 2.0 cleaner embedded text layers (all matching same-edition PDFs)
        if bc in vault_docs:
            for vname, vdoc in vault_docs[bc]:
                best_sim = 0.0
                best_vidx = -1
                lo = max(0, src_p - 15)
                hi = min(len(vdoc), src_p + 15)
                for idx in range(lo, hi):
                    vtxt_quick = vdoc[idx].get_text("text")
                    sim = jaccard_sim(raw_text, vtxt_quick)
                    if sim > best_sim:
                        best_sim = sim
                        best_vidx = idx
                if best_sim >= 0.55 and best_vidx >= 0:
                    vtxt = clean_non_gemini_page_text(extract_two_col_pdf_text(vdoc[best_vidx]))
                    nr, nb, nw = text_defect_score(vtxt)
                    if nw >= 0.72 * old_words and nr < best["best_rate"]:
                        best.update({
                            "best_engine": f"vault2_clean_layer(p{best_vidx + 1})",
                            "best_text": vtxt,
                            "best_rate": nr,
                            "best_bad": nb,
                            "best_words": nw,
                        })

        # Pass C (cached WinRT + safe cleanup)
        cache_file = CACHE_DIR / f"{mref}_winrt.json"
        if cache_file.exists():
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            wtxt_raw = cached.get("text", "")
            if wtxt_raw:
                wtxt = clean_non_gemini_page_text(wtxt_raw)
                nr, nb, nw = text_defect_score(wtxt)
                if nw >= 0.72 * old_words and nr < best["best_rate"]:
                    best.update({
                        "best_engine": "winrt_ocr_300dpi_2col+clean",
                        "best_text": wtxt,
                        "best_rate": nr,
                        "best_bad": nb,
                        "best_words": nw,
                    })
        elif cur_eng is None and (best["best_text"] is None or best["best_rate"] > 4.0):
            need_winrt.append((mp, mref, bc, src_p, fn_map[bc]))

        # Pass D: Safe deterministic OCR cleanup on existing non-Gemini raw_text itself
        cleaned_cur = clean_non_gemini_page_text(raw_text)
        if cleaned_cur != raw_text:
            nr, nb, nw = text_defect_score(cleaned_cur)
            if nw >= 0.90 * old_words and nr <= best["best_rate"] and (nr < best["best_rate"] or best["best_text"] is None):
                eng_base = (cur_eng or "legacy_embedded").split("+")[0]
                best.update({
                    "best_engine": f"{eng_base}+clean",
                    "best_text": cleaned_cur,
                    "best_rate": nr,
                    "best_bad": nb,
                    "best_words": nw,
                })

        candidates[mp] = best

    for doc_list in vault_docs.values():
        for _vname, d in doc_list:
            d.close()

    # Pass C: Batched 300-DPI Dual-Column WinRT OCR
    if need_winrt:
        t0 = time.time()
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            open_docs: dict[str, pymupdf.Document] = {}
            page_strips: dict[int, list[Path]] = {}
            all_imgs: list[Path] = []
            try:
                for mp, mref, bc, src_p, fn in need_winrt:
                    if fn not in open_docs:
                        if len(open_docs) >= 3:
                            old_k = next(iter(open_docs))
                            open_docs.pop(old_k).close()
                        open_docs[fn] = pymupdf.open(str(SOURCES_DIR / fn))
                    page = open_docs[fn][src_p - 1]
                    rects = detect_gutter_and_crop_rects(page)
                    strips: list[Path] = []
                    for si, r in enumerate(rects):
                        out_img = td_p / f"{mref}_s{si}.png"
                        page.get_pixmap(dpi=dpi, clip=r, colorspace=pymupdf.csRGB).save(str(out_img))
                        strips.append(out_img)
                        all_imgs.append(out_img)
                    page_strips[mp] = strips
            finally:
                for d in open_docs.values():
                    d.close()

            ocr_map = run_batched_winrt_ocr(all_imgs)
            for mp, mref, bc, src_p, _fn in need_winrt:
                parts = [ocr_map.get(str(p), "").strip() for p in page_strips[mp]]
                wtxt = rejoin_wraps("\n\n".join(p for p in parts if p))
                (CACHE_DIR / f"{mref}_winrt.json").write_text(
                    json.dumps({"master_page": mp, "master_ref": mref, "book_code": bc, "src_pdf_page": src_p, "text": wtxt}, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                best = candidates[mp]
                nr, nb, nw = text_defect_score(wtxt)
                if nw >= 0.72 * best["old_words"] and nr < best["best_rate"]:
                    best.update({
                        "best_engine": "winrt_ocr_300dpi_2col",
                        "best_text": wtxt,
                        "best_rate": nr,
                        "best_bad": nb,
                        "best_words": nw,
                    })
        print(f"WinRT OCR processed {len(need_winrt)} pages ({len(all_imgs)} column strips) in {time.time() - t0:.1f}s")

    promoted = [c for c in candidates.values() if c["best_text"] is not None]
    unchanged = [c for c in candidates.values() if c["best_text"] is None]
    old_total_bad = sum(c["old_bad"] for c in promoted)
    new_total_bad = sum(c["best_bad"] for c in promoted)

    applied_pages = 0
    skipped_for_anchor = 0
    reanchored_entities = 0

    if apply and promoted:
        # Load staging JSONs so we can verify & re-anchor raw_excerpt atomically!
        staging_data: dict[str, list[dict[str, Any]]] = {}
        for t in ENTITY_TABLES:
            sp = STAGING_DIR / f"{t}.json"
            if sp.exists():
                staging_data[t] = json.loads(sp.read_text(encoding="utf-8"))

        # Map master_page -> list of (table, idx, rec)
        ents_by_mp: dict[int, list[tuple[str, int, dict[str, Any]]]] = {}
        for t, rows in staging_data.items():
            for idx, rec in enumerate(rows):
                mp_raw = rec.get("master_page")
                if isinstance(mp_raw, str) and mp_raw.startswith("M-"):
                    mp_int = int(mp_raw[2:])
                else:
                    mp_int = int(mp_raw)
                ents_by_mp.setdefault(mp_int, []).append((t, idx, rec))

        now_iso = datetime.now(timezone.utc).isoformat()
        with con:
            for c in promoted:
                mp = c["master_page"]
                new_text = c["best_text"]
                affected = ents_by_mp.get(mp, [])
                # Verify every entity on this page can be cleanly re-anchored before promoting!
                new_excerpts: list[tuple[str, int, dict[str, Any], str]] = []
                all_ok = True
                for t, idx, rec in affected:
                    matched = find_matching_excerpt(new_text, str(rec.get("raw_excerpt") or ""), str(rec.get("name") or ""))
                    if matched is None:
                        all_ok = False
                        break
                    new_excerpts.append((t, idx, rec, matched))
                if not all_ok:
                    skipped_for_anchor += 1
                    continue

                con.execute(
                    """
                    UPDATE book_pages
                    SET legacy_raw_text = COALESCE(legacy_raw_text, raw_text),
                        reocr_text = ?,
                        raw_text = ?,
                        char_count = ?,
                        reocr_engine = ?,
                        reocr_updated_at = ?
                    WHERE master_page = ?
                    """,
                    (new_text, new_text, len(new_text), c["best_engine"], now_iso, mp),
                )
                applied_pages += 1

                for t, idx, rec, new_exc in new_excerpts:
                    rec["raw_excerpt"] = new_exc
                    con.execute(f"UPDATE {t} SET raw_excerpt = ? WHERE slug = ?", (new_exc, rec["slug"]))
                    reanchored_entities += 1

            # Rebuild entities_fts after raw_excerpt updates
            import sys
            sys.path.insert(0, str(PROJECT_ROOT / "etl"))
            from load_staging_to_sqlite import rebuild_entities_fts
            rebuild_entities_fts(con)

        # Persist updated staging JSONs
        for t, rows in staging_data.items():
            (STAGING_DIR / f"{t}.json").write_text(
                json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
            )

    con.close()
    by_engine: dict[str, int] = {}
    for c in promoted:
        eng = c["best_engine"].split("(")[0]
        by_engine[eng] = by_engine.get(eng, 0) + 1

    return {
        "target_prose_pages": len(targets),
        "promoted_candidates": len(promoted),
        "unchanged_already_cleaner": len(unchanged),
        "by_engine": by_engine,
        "defects_before_on_promoted": old_total_bad,
        "defects_after_on_promoted": new_total_bad,
        "defect_reduction_pct": round(100.0 * (old_total_bad - new_total_bad) / max(old_total_bad, 1), 1),
        "applied_pages": applied_pages,
        "skipped_for_anchor": skipped_for_anchor,
        "reanchored_entities": reanchored_entities,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dpi", type=int, default=300)
    args = ap.parse_args()
    res = recover_pages(apply=args.apply, dpi=args.dpi)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
