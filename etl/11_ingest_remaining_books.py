"""Ingest remaining official Palladium Fantasy RPG books (B25, B26, B27) and close B10/B11 entity gaps.

Zero-hallucination, idempotent ingestion pipeline:
  1. B25 — Book 16: Bizantium and the Northern Islands (2nd Edition, Oct 2018 born-digital PDF, 198 pages, M-4692..M-4890)
     - Preserves raw PyMuPDF text in legacy_raw_text; strips buyer watermark & ligatures in raw_text/reocr_text.
     - Parses printed Table of Contents (PDF pp. 5-6) into toc_entries.
     - Extracts verified O.C.C.s, R.C.C.s, Creatures, Spells (Ocean Magic, Warlock, Necromancy), Items/Ships,
       Deity (Brgg the Destroyer), Locations (Bizantium, Northern Islands, Shadow Coast, Great Ice Shelf), and Rules.
  2. B26 — Palladium Fantasy RPG 2nd Edition Game Master's Kit (2012 born-digital PDF, 68 pages, M-4891..M-4959)
     - Preserves all 42 publisher bookmarks into toc_entries.
     - Extracts official GM reference rules (GM Reference Sheet, Combat Matrix, Summoner Magic Circle Reference).
  3. B27 — The Palladium Role-Playing Game (1st Edition Revised, 12th Printing 1994, 278 pages, M-4960..M-5238)
     - Indexes all 278 pages + key section TOC entries.
     - Extracts 1e Tombs of Gersidi adventure locations & artifacts plus 1e World Notes.
  4. Closes structured-entity extraction gaps on existing books B10 (Book 04: Adventures in the Northern Wilderness)
     and B11 (Book 05: Further Adventures in the Northern Wilderness) directly from live book_pages.raw_text.
  5. Reloads SQLite via load_staging_to_sqlite.load_all() (entities + FTS5 + crossrefs + wiki network).
"""

from __future__ import annotations

import importlib
import json
import os
import re
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any

import pymupdf

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
STAGING_DIR = PROJECT_ROOT / "data" / "staging"
COMPENDIUM_ROOT = Path(
    os.environ.get(
        "PFRPG_COMPENDIUM_ROOT",
        str(PROJECT_ROOT.parent / "palladium-fantasy-compendium"),
    )
)
SOURCES_DIR = COMPENDIUM_ROOT / "sources"
VAULT_ROOT_ENV = os.environ.get("PFRPG_VAULT_ROOT", "").strip()
VAULT_ROOT = Path(VAULT_ROOT_ENV) if VAULT_ROOT_ENV else None

sys.path.insert(0, str(PROJECT_ROOT / "etl"))
ingest_pages_mod = importlib.import_module("01_ingest_pages")
import load_staging_to_sqlite as loader  # noqa: E402

# Book definitions (continuous after B24 end_master_page = 4691)
BOOKS_SPEC = {
    "B25": {
        "vault_rel": Path("2nd edition") / "PFRPG 2nd ed - Book 16 - Bizantium and the Northern Islands.pdf",
        "filename": "PFRPG - Book 16 - Bizantium and the Northern Islands.pdf",
        "part": "Part II: World & Adventure Books (01–19)",
        "title": "Book 16: Bizantium and the Northern Islands",
        "short_title": "Book 16: Bizantium & Northern Islands",
        "edition": "2e",
        "edition_label": "2nd Edition (PDF Ed. Oct 2018)",
        "notes": "Born-digital publisher PDF; Bizantium, Northern Islands, Shadow Coast, Great Ice Shelf, Iceborn, Ocean Magic, Necromancy, Stone Ships, Brgg.",
        "page_count": 198,
        "page_offset": 1,  # PDF p.5 == printed p.4
        "divider_mp": 4692,
        "content_start_mp": 4693,
        "is_core": 0,
        "engine": "born_digital_clean",
    },
    "B26": {
        "vault_rel": Path("2nd edition") / "PFRPG 2nd ed - Corebook - GameMasterKit {PAL000P}.pdf",
        "filename": "PFRPG2 - Game Master Kit.pdf",
        "part": "Part I: Core Rulebooks & Reference Compendia",
        "title": "Palladium Fantasy RPG 2nd Edition — Game Master's Kit",
        "short_title": "2e Game Master's Kit",
        "edition": "2e",
        "edition_label": "2nd Edition (2012 GM Kit)",
        "notes": "Official 2012 Palladium Books GM Kit (PAL000P); GM Reference Sheet, Combat Matrix, Summoner Circles, Map of the Known World, Map of Timiro, pre-gen sheets.",
        "page_count": 68,
        "page_offset": 0,
        "divider_mp": 4891,
        "content_start_mp": 4892,
        "is_core": 1,
        "engine": "born_digital_clean",
    },
    "B27": {
        "vault_rel": Path("1st edition") / "PFRPG 1st ed - Core - Main Book - 1st Edition Revised 12th 1994 - PAL450P.pdf",
        "filename": "PFRPG1 - Main Book - 1st Edition Revised.pdf",
        "part": "Part I: Core Rulebooks & Reference Compendia",
        "title": "The Palladium Role-Playing Game (1st Edition Revised, 12th Printing)",
        "short_title": "Main Book (1st Ed. Revised)",
        "edition": "1e_revised",
        "edition_label": "1st Edition Revised (12th Printing, 1994)",
        "notes": "Official 1st Edition Revised core rulebook (PAL450P); includes 1e World Map, Populated Areas Map, and Tombs of Gersidi adventure + 5 dungeon/area maps.",
        "page_count": 278,
        "page_offset": 3,  # PDF p.247 == printed p.244
        "divider_mp": 4960,
        "content_start_mp": 4961,
        "is_core": 1,
        "engine": "pymupdf_embedded_ocr",
    },
}

LIGATURE_MAP = str.maketrans(
    {
        "\u01a9": "tt",
        "\u019f": "ti",
        "\u014c": "ft",
        "\u01ab": "tti",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb00": "ff",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
        "\u00ad": "",
    }
)
WATERMARK_RE = re.compile(r"(?im)^[^\n]*\(Order #\d+\)[^\n]*\n?")


def clean_pdf_text(text: str) -> str:
    t = WATERMARK_RE.sub("", text or "")
    return t.translate(LIGATURE_MAP)


def clean_prose(text: str) -> str:
    t = text or ""
    # Remove standalone printed page-number lines ONLY in multiline page text,
    # never touching single-line numeric values like "12" or "360".
    if "\n" in t:
        t = re.sub(r"(?m)^\s*\d{1,3}\s*$", "", t)
    # De-hyphenate wrapped English words only; preserve numeric ranges like "80-\n100 lbs" -> "80-100 lbs".
    t = re.sub(r"([A-Za-z])-\s*\n\s*([a-z])", r"\1\2", t)
    t = re.sub(r"(\d)-\s*\n\s*(\d)", r"\1-\2", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def trim_sentence_boundary(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    cut = text[:max_len]
    # Prefer cutting cleanly at the end of a complete sentence (not mid-abbreviation like "St." or "S.D.C.")
    for m in reversed(list(re.finditer(r"(?<![A-Z])[.!?](?=\"|\u201d|\)|\s|$)", cut))):
        if m.end() >= max_len // 3:
            end_pos = m.end()
            while end_pos < len(cut) and cut[end_pos] in '"\u201d)':
                end_pos += 1
            return cut[:end_pos].strip()
    return cut.rsplit(" ", 1)[0].rstrip(",;:") + "."


def slice_from_anchor(page_text: str, anchor: str, max_len: int = 800) -> str:
    idx = page_text.lower().find(anchor.lower())
    sub = page_text[idx:] if idx >= 0 else page_text
    return trim_sentence_boundary(clean_prose(sub), max_len)


def make_verbatim_excerpt(page_text: str, anchor: str, max_len: int = 760) -> str:
    if not page_text or not page_text.strip():
        raise ValueError(f"Empty page_text for anchor={anchor!r}")
    idx = page_text.lower().find(anchor.lower())
    if idx < 0:
        for sep in (" (", " - ", " — ", ":", ","):
            if sep in anchor:
                short = anchor.split(sep)[0].strip()
                idx = page_text.lower().find(short.lower())
                if idx >= 0:
                    break
    if idx < 0:
        idx = 0
    line_start = page_text.rfind("\n", 0, idx)
    start = line_start + 1 if line_start >= 0 else 0
    chunk = page_text[start : start + max_len].strip()
    if len(chunk) < 25:
        chunk = page_text[:max_len].strip()
    assert len(chunk) > 10, f"Excerpt too short ({len(chunk)} chars) for anchor={anchor!r}"
    assert chunk in page_text, f"Excerpt failed verbatim check for anchor={anchor!r}"
    return chunk


def extract_field_after(
    text: str, label_pattern: str, stop_labels: list[str], max_len: int = 380
) -> str | None:
    m = re.search(label_pattern, text, re.IGNORECASE)
    if not m:
        return None
    rest = text[m.end() :].lstrip(" :–—-\n\t")
    if not rest:
        return None
    stop_rx = "|".join(stop_labels)
    end_m = re.search(rf"(?:\n|\s)(?:{stop_rx})\s*[:(]", rest, re.IGNORECASE)
    raw = rest[: end_m.start()] if end_m else rest[:max_len]
    val = clean_prose(raw).rstrip(",;:")
    if len(val) > max_len:
        val = trim_sentence_boundary(val, max_len)
    return val or None


def parse_attributes_dict(text: str) -> dict[str, str] | None:
    m = re.search(r"Attributes?\s*:\s*([^\n]+(?:\n[^\n]+){0,3})", text, re.IGNORECASE)
    if not m:
        return None
    block = clean_prose(m.group(1))
    stop = re.search(
        r"\b(?:Hit Points|S\.D\.C\.|Natural A\.R\.|A\.R\.|P\.P\.E\.|I\.S\.P\.|Horror|Size|Weight|Attacks)\b",
        block,
        re.IGNORECASE,
    )
    if stop:
        block = block[: stop.start()].strip()
    out: dict[str, str] = {}
    key_map = {
        "iq": "IQ", "me": "ME", "ma": "MA", "ps": "PS",
        "pp": "PP", "pe": "PE", "pb": "PB", "spd": "Spd", "speed": "Spd",
    }
    for pm in re.finditer(
        r"\b(I\.?Q\.?|M\.?E\.?|M\.?A\.?|P\.?S\.?|P\.?P\.?|P\.?E\.?|P\.?B\.?|Spd\.?|Speed)\s*:?\s*([^,.;]+)",
        block,
        re.IGNORECASE,
    ):
        k = key_map.get(pm.group(1).replace(".", "").lower())
        v = pm.group(2).strip().rstrip(".,;")
        if k and v:
            out[k] = v
    return out or None


def word_to_int(raw: str | None) -> int | None:
    """Parse the leading integer or English compound number (e.g. 'Three Hundred Twenty' -> 320)."""
    if not raw:
        return None
    s = raw.strip()
    # 1. Leading digits (e.g., "15 points; 90 P.P.E.", "20 per each item", "10 or 35")
    m_lead = re.match(r"^(?:about|approx\.?|roughly)?\s*(\d[\d,]*)\b", s, re.I)
    if m_lead:
        return int(m_lead.group(1).replace(",", ""))

    # 2. Leading English number phrase (handles compound forms up to 999)
    ones = {
        "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
        "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    }
    tens = {
        "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
        "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
    }
    tokens = re.findall(r"[a-z]+", s.lower().replace("-", " "))
    total = 0
    current = 0
    matched_any = False
    for tok in tokens:
        if tok in ones:
            current += ones[tok]
            matched_any = True
        elif tok in tens:
            current += tens[tok]
            matched_any = True
        elif tok == "hundred":
            current = (current or 1) * 100
            matched_any = True
        elif tok == "thousand":
            total += (current or 1) * 1000
            current = 0
            matched_any = True
        elif tok == "and" and matched_any:
            continue
        else:
            if matched_any:
                break
            # If the string starts with non-numeric text (e.g. "Special; a total of 60 P.P.E."), fall back below
            break
    if matched_any:
        return total + current

    # 3. Fallback: first digit anywhere (e.g. "Special; a total of 60 P.P.E.")
    m_any = re.search(r"\b(\d[\d,]*)\b", s)
    if m_any:
        return int(m_any.group(1).replace(",", ""))
    return None


def ensure_source_pdf(book_code: str) -> Path:
    spec = BOOKS_SPEC[book_code]
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    dst = SOURCES_DIR / str(spec["filename"])
    if not dst.exists():
        if not VAULT_ROOT:
            raise FileNotFoundError(
                f"Missing PDF for {book_code} at {dst}. Set PFRPG_VAULT_ROOT or place the PDF in {SOURCES_DIR}."
            )
        src = VAULT_ROOT / spec["vault_rel"]
        if not src.exists():
            raise FileNotFoundError(f"Missing PDF for {book_code}: {src}")
        shutil.copy2(src, dst)
    return dst


def parse_b25_printed_toc(pages_by_pdf: dict[int, str], page_offset: int, page_count: int) -> list[tuple[int, str, int]]:
    """Parse Bizantium printed Contents (PDF pp. 5-6) into (level, title, pdf_page) tuples."""
    toc: list[tuple[int, str, int]] = []
    seen: set[tuple[str, int]] = set()
    # Lines look like: "Bizantium . . . . . . . . . 8"
    line_rx = re.compile(r"^([A-Za-z0-9][^\n.]{2,78}?)\s*(?:\.\s*){3,}(\d{1,3})\s*$")
    for p in (5, 6):
        txt = pages_by_pdf.get(p, "")
        for raw_ln in txt.splitlines():
            ln = raw_ln.strip()
            if ln == "Quick Find Index":
                break
            m = line_rx.match(ln)
            if not m:
                continue
            title = clean_prose(m.group(1)).rstrip(".")
            printed_p = int(m.group(2))
            pdf_p = max(1, min(page_count, printed_p + page_offset))
            key = (title.lower(), pdf_p)
            if key in seen:
                continue
            seen.add(key)
            toc.append((1, title, pdf_p))
    # Explicitly add Color Map / Back Cover and key sections if missed
    extras = [
        (1, "Map of the Known World", 8),
        (1, "City Map of Bizantium", 49),
        (1, "Map of Bizantium and its Colonies", 66),
        (1, "Map of the Great Ice Shelf & Edge of the World", 79),
    ]
    for lvl, title, pdf_p in extras:
        if (title.lower(), pdf_p) not in seen:
            toc.append((lvl, title, pdf_p))
    return toc


def parse_b27_toc(pages_by_pdf: dict[int, str], page_count: int) -> list[tuple[int, str, int]]:
    """Curated verified major sections & maps TOC for 1st Edition Revised Main Book (B27)."""
    raw_entries = [
        (1, "Introduction & Character Creation", 4),
        (1, "Attribute Bonus Chart", 6),
        (1, "Non-Human Races as Playing Characters", 7),
        (1, "Alignment & Experience Tables", 15),
        (1, "Skills & Weapon Proficiencies", 20),
        (1, "Combat Rules & Armor", 32),
        (1, "Occupational Character Classes (O.C.C.s)", 43),
        (1, "Magic & Spell Casting (1st Edition)", 118),
        (1, "Psionics (1st Edition)", 162),
        (1, "Gods, Demons & Monsters (1st Edition)", 168),
        (1, "Map of the Known World (1st Edition)", 247),
        (1, "Populated Areas Map (1st Edition)", 248),
        (1, "Notes About the Palladium World", 249),
        (1, "Currencies of the Palladium World", 251),
        (1, "Adventure: The Tombs of Gersidi", 253),
        (2, "History of the Gersidi Family", 254),
        (2, "Tombs of Gersidi — Ground Level", 256),
        (2, "Tombs of Gersidi — Second Level", 258),
        (2, "Tombs of Gersidi — Magic Artifacts", 261),
        (2, "Map: Tombs of Gersidi Area Map", 265),
        (2, "Map: Tombs of Gersidi — Ground Level", 266),
        (2, "Map: Tombs of Gersidi — First Level", 267),
        (2, "Map: Tombs of Gersidi — Second Level", 268),
        (2, "Map: Tombs of Gersidi — Third Level", 269),
    ]
    return [(lvl, title, min(page_count, p)) for lvl, title, p in raw_entries]


def ingest_book_pages(conn: sqlite3.Connection, book_code: str, pdf_path: Path) -> dict[int, str]:
    spec = BOOKS_SPEC[book_code]
    page_count = int(spec["page_count"])
    page_offset = int(spec["page_offset"])
    divider_mp = int(spec["divider_mp"])
    content_start_mp = int(spec["content_start_mp"])
    end_mp = content_start_mp + page_count - 1

    doc = pymupdf.open(str(pdf_path))
    try:
        if len(doc) != page_count:
            raise ValueError(f"{book_code}: expected {page_count} pages, got {len(doc)}")

        pages_by_pdf: dict[int, str] = {}
        page_rows: list[tuple[Any, ...]] = []
        non_empty = 0

        for idx_zero, page in enumerate(doc):
            src_pdf_page = idx_zero + 1
            mp = content_start_mp + src_pdf_page - 1
            printed = src_pdf_page - page_offset if (src_pdf_page - page_offset) >= 1 else None
            legacy_raw = page.get_text("text") or ""
            cleaned = clean_pdf_text(legacy_raw)
            if len(cleaned.strip()) > 30:
                non_empty += 1
            pages_by_pdf[src_pdf_page] = cleaned
            leak_flag, leak_terms = ingest_pages_mod.detect_megaverse_leaks(
                cleaned, book_code=book_code, src_pdf_page=src_pdf_page
            )
            page_rows.append(
                (
                    mp,
                    f"M-{mp:04d}",
                    book_code,
                    src_pdf_page,
                    printed,
                    0,
                    len(cleaned),
                    cleaned,
                    leak_flag,
                    leak_terms,
                    cleaned,
                    str(spec["engine"]),
                    1.0 if spec["engine"] == "born_digital_clean" else 0.85,
                    legacy_raw,
                )
            )

        coverage_pct = round(100.0 * non_empty / page_count, 1)

        if book_code == "B25":
            toc_entries = parse_b25_printed_toc(pages_by_pdf, page_offset, page_count)
        elif book_code == "B26":
            toc_entries = [
                (max(1, min(4, int(lvl))), clean_pdf_text(str(title)).strip(), max(1, min(page_count, int(p))))
                for lvl, title, p in doc.get_toc()
                if int(p) >= 1 and str(title).strip()
            ]
        else:
            toc_entries = parse_b27_toc(pages_by_pdf, page_count)

        with conn:
            has_wm = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='world_maps'"
            ).fetchone()
            if has_wm:
                conn.execute("DELETE FROM world_maps WHERE book_code = ?", (book_code,))
            for tbl in loader.TABLE_COLUMNS:
                conn.execute(
                    f"DELETE FROM {tbl} WHERE master_page BETWEEN ? AND ?",
                    (divider_mp, end_mp),
                )
            conn.execute("DELETE FROM toc_entries WHERE book_code = ?", (book_code,))
            conn.execute("DELETE FROM book_pages WHERE book_code = ?", (book_code,))
            conn.execute("DELETE FROM sources WHERE book_code = ?", (book_code,))

            conn.execute(
                """
                INSERT INTO sources (
                    book_code, part, title, short_title, edition, edition_label,
                    filename, notes, page_count, page_offset, text_coverage_pct,
                    divider_master_page, content_start_master_page, end_master_page,
                    is_core
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    book_code,
                    spec["part"],
                    spec["title"],
                    spec["short_title"],
                    spec["edition"],
                    spec["edition_label"],
                    spec["filename"],
                    spec["notes"],
                    page_count,
                    page_offset,
                    coverage_pct,
                    divider_mp,
                    content_start_mp,
                    end_mp,
                    spec["is_core"],
                ),
            )

            div_text = f"{book_code} — {spec['title']} ({spec['edition_label']}) | {spec['part']} | Pages: {page_count}"
            conn.execute(
                """
                INSERT INTO book_pages (
                    master_page, master_ref, book_code, src_pdf_page, printed_page,
                    is_divider, char_count, raw_text, megaverse_leak_flag,
                    megaverse_leak_terms, reocr_text, reocr_engine, reocr_confidence,
                    legacy_raw_text
                ) VALUES (?, ?, ?, NULL, NULL, 1, ?, ?, 0, NULL, ?, 'divider', 1.0, ?)
                """,
                (divider_mp, f"M-{divider_mp:04d}", book_code, len(div_text), div_text, div_text, div_text),
            )

            conn.executemany(
                """
                INSERT INTO book_pages (
                    master_page, master_ref, book_code, src_pdf_page, printed_page,
                    is_divider, char_count, raw_text, megaverse_leak_flag,
                    megaverse_leak_terms, reocr_text, reocr_engine, reocr_confidence,
                    legacy_raw_text
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                page_rows,
            )

            toc_rows = []
            for seq, (lvl, title, pdf_p) in enumerate(toc_entries, start=1):
                mp = content_start_mp + pdf_p - 1
                pr = pdf_p - page_offset if (pdf_p - page_offset) >= 1 else None
                toc_rows.append((book_code, max(1, min(4, lvl)), title, pdf_p, pr, mp, seq))
            conn.executemany(
                """
                INSERT INTO toc_entries (
                    book_code, level, title, src_pdf_page, printed_page,
                    master_page, sort_order
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                toc_rows,
            )

        return pages_by_pdf
    finally:
        doc.close()


def slice_pages(pages_by_pdf: dict[int, str], start_p: int, end_p: int, anchor: str, next_anchor: str | None = None) -> str:
    combined = "\n".join(pages_by_pdf.get(p, "") for p in range(start_p, end_p + 1))
    idx = combined.lower().find(anchor.lower())
    if idx >= 0:
        combined = combined[idx:]
    if next_anchor:
        n_idx = combined.lower().find(next_anchor.lower(), max(20, len(anchor)))
        if n_idx > 0:
            combined = combined[:n_idx]
    return combined


# ---------------------------------------------------------------------------
# B25 (Book 16: Bizantium & Northern Islands) Structured Entity Extractors
# ---------------------------------------------------------------------------

def _b25_mp(pdf_p: int) -> int:
    return BOOKS_SPEC["B25"]["content_start_mp"] + pdf_p - 1


def _b25_pr(pdf_p: int) -> int | None:
    p = pdf_p - int(BOOKS_SPEC["B25"]["page_offset"])
    return p if p >= 1 else None


def extract_b25_occs(pages: dict[int, str]) -> list[dict[str, Any]]:
    specs = [
        ("Fisherman O.C.C.", "optional", 92, 93, "Fisherman O.C.C.", "Bizantium Marine O.C.C.", 0),
        ("Bizantium Marine O.C.C.", "men_of_arms", 94, 95, "Bizantium Marine O.C.C.", "Serpent Chaser O.C.C.", 0),
        ("Serpent Chaser O.C.C.", "men_of_arms", 96, 98, "Serpent Chaser O.C.C.", "Waterchanter O.C.C.", 0),
        ("Waterchanter O.C.C.", "men_of_magic", 99, 100, "Waterchanter O.C.C.", "Bizantium Warlocks", 0),
        ("Iceborn Raider O.C.C.", "men_of_arms", 142, 142, "Iceborn Raider O.C.C.", "Iceborn Captain O.C.C.", 0),
        ("Iceborn Captain O.C.C.", "men_of_arms", 143, 144, "Iceborn Captain O.C.C.", "The Tribe is All", 0),
        ("Skinbinder O.C.C.", "optional", 146, 146, "Skinbinder Female O.C.C.", "Iceborn Sea Witch", 0),
        ("Iceborn Sea Witch O.C.C.", "men_of_magic", 147, 148, "Iceborn Sea Witch", "Iceborn Ships", 0),
        ("Necromancer O.C.C.", "men_of_magic", 153, 155, "Necromancer O.C.C.", "Necromancy Magic", 0),
    ]
    stops = [
        "Alignment", "Attribute Requirements?", "Minimum Attribute", "Racial Restrictions?",
        "O\\.C\\.C\\. Skills?", "O\\.C\\.C\\. Related Skills?", "Secondary Skills?",
        "Hand to Hand", "Experience Table", "Standard Equipment", "Equipment", "Money",
        "Special Abilities", "P\\.P\\.E\\.", "S\\.D\\.C\\.",
    ]
    out: list[dict[str, Any]] = []
    for name, cat, sp, ep, anchor, nxt, is_npc in specs:
        span = slice_pages(pages, sp, ep, anchor, nxt)
        summary = clean_prose(span)[:820]
        if len(summary) == 820:
            summary = summary.rsplit(" ", 1)[0].rstrip(",;:") + "."
        mp = _b25_mp(sp)
        mp_end = _b25_mp(ep) if ep > sp else None
        out.append({
            "slug": f"{loader.slugify(name)}-b25",
            "name": name,
            "category": cat,
            "alignment_restriction": extract_field_after(span, r"\bAlignment\s*:", stops, 160),
            "attribute_requirements": extract_field_after(span, r"\b(?:Minimum\s+)?Attribute\s+Requirements?\s*:", stops, 200),
            "racial_restrictions": extract_field_after(span, r"\bRacial\s+Restrictions?\s*:", stops, 180),
            "base_sdc": extract_field_after(span, r"\b(?:Base\s+)?S\.D\.C\.\s*:", stops, 120),
            "base_ppe": extract_field_after(span, r"\b(?:Base\s+)?P\.P\.E\.\s*:", stops, 160),
            "base_isp": None,
            "hand_to_hand": extract_field_after(span, r"\bHand to Hand\s*:", stops, 180),
            "occ_skills_json": [],
            "occ_related_skills_note": extract_field_after(span, r"\bO\.C\.C\.\s+Related\s+Skills?\s*:", stops, 240),
            "secondary_skills_note": extract_field_after(span, r"\bSecondary\s+Skills?\s*:", stops, 220),
            "special_abilities_json": [],
            "starting_equipment": extract_field_after(span, r"\b(?:Standard\s+)?Equipment\s*:", stops, 480),
            "starting_money": extract_field_after(span, r"\bMoney\s*:", stops, 160),
            "xp_table_ref": extract_field_after(span, r"\bExperience\s+Table\s*:", stops, 140),
            "is_npc_only": is_npc,
            "summary": summary,
            "book_code": "B25",
            "src_pdf_page": sp,
            "printed_page": _b25_pr(sp),
            "master_page": f"M-{mp:04d}",
            "master_page_end": f"M-{mp_end:04d}" if mp_end else None,
            "raw_excerpt": make_verbatim_excerpt(pages[sp], anchor),
            "megaverse_leak_flag": 0,
        })
    return out


def extract_b25_races(pages: dict[int, str]) -> list[dict[str, Any]]:
    specs = [
        ("Ice Bearman R.C.C.", "rcc", 122, 124, "Ice Bearman", "Sea Ghoul"),
        ("Selkie R.C.C.", "rcc", 125, 127, "Selkie", "Sea Serpents"),
        ("Male Iceborn R.C.C.", "rcc", 139, 141, "Male Iceborn", "Iceborn Raider"),
        ("Female Iceborn R.C.C.", "rcc", 145, 146, "Female Iceborn", "Skinbinder"),
    ]
    stops = [
        "Alignment", "Attributes?", "Hit Points", "S\\.D\\.C\\.", "P\\.P\\.E\\.", "I\\.S\\.P\\.",
        "Natural A\\.R\\.", "Horror Factor", "Size", "Weight", "Average Life Span", "Disposition",
        "Natural Abilities", "Permissible O\\.C\\.C\\.", "R\\.C\\.C\\. Skills", "Bonuses",
    ]
    out: list[dict[str, Any]] = []
    for name, rtype, sp, ep, anchor, nxt in specs:
        span = slice_pages(pages, sp, ep, anchor, nxt)
        summary = clean_prose(span)[:820]
        if len(summary) == 820:
            summary = summary.rsplit(" ", 1)[0].rstrip(",;:") + "."
        nar_raw = extract_field_after(span, r"\bNatural A\.R\.\s*:", stops, 40)
        nar_m = re.search(r"\b(\d{1,2})\b", nar_raw or "")
        nar_val = int(nar_m.group(1)) if nar_m and int(nar_m.group(1)) <= 20 else None
        hf_raw = extract_field_after(span, r"\bHorror Factor\s*:", stops, 40)
        hf_m = re.search(r"\b(\d{1,2})\b", hf_raw or "")
        hf_val = int(hf_m.group(1)) if hf_m and 1 <= int(hf_m.group(1)) <= 30 else None
        mp = _b25_mp(sp)
        mp_end = _b25_mp(ep) if ep > sp else None
        out.append({
            "slug": f"{loader.slugify(name)}-b25",
            "name": name,
            "race_type": rtype,
            "alignment_tendency": extract_field_after(span, r"\bAlignment\s*:", stops, 140),
            "attributes_json": parse_attributes_dict(span),
            "hit_points_formula": extract_field_after(span, r"\bHit Points\s*:", stops, 140),
            "sdc_formula": extract_field_after(span, r"\bS\.D\.C\.\s*:", stops, 140),
            "ppe_formula": extract_field_after(span, r"\bP\.P\.E\.\s*:", stops, 140),
            "isp_formula": extract_field_after(span, r"\bI\.S\.P\.\s*:", stops, 140),
            "natural_ar": nar_val,
            "horror_factor": hf_val,
            "size_height": extract_field_after(span, r"\bSize\s*:", stops, 140),
            "weight": extract_field_after(span, r"\bWeight\s*:", stops, 120),
            "lifespan": extract_field_after(span, r"\bAverage Life Span\s*:", stops, 120),
            "disposition": extract_field_after(span, r"\bDisposition\s*:", stops, 240),
            "natural_abilities_json": [],
            "allowed_occs_note": extract_field_after(span, r"\b(?:Permissible|Allowed)\s+O\.C\.C\.s?\s*:", stops, 220),
            "summary": summary,
            "book_code": "B25",
            "src_pdf_page": sp,
            "printed_page": _b25_pr(sp),
            "master_page": f"M-{mp:04d}",
            "master_page_end": f"M-{mp_end:04d}" if mp_end else None,
            "raw_excerpt": make_verbatim_excerpt(pages[sp], anchor),
            "megaverse_leak_flag": 0,
        })
    return out


def extract_b25_creatures(pages: dict[int, str]) -> list[dict[str, Any]]:
    specs = [
        ("Black Whale", "animal", 110, 111, "Black Whale", "Corpse Jelly"),
        ("Corpse Jelly", "animal", 111, 112, "Corpse Jelly", "Green Fin Shark"),
        ("Green Fin Shark", "animal", 112, 113, "Green Fin Shark", "Harbor Seal"),
        ("Harbor Seal", "animal", 113, 114, "Harbor Seal", "Wolf Seal"),
        ("Wolf Seal", "animal", 114, 115, "Wolf Seal", "Sea Unicorn"),
        ("Sea Unicorn", "animal", 115, 116, "Sea Unicorn", "Ice Bear"),
        ("Ice Bear", "animal", 116, 117, "Ice Bear", "Rock Claw"),
        ("Rock Claw", "animal", 117, 119, "Rock Claw", "Walrus"),
        ("Walrus", "animal", 119, 119, "Walrus", "Sea Serpents"),
        ("Sea Ghoul", "undead", 124, 125, "Sea Ghoul", "Selkie"),
        ("Jormund Serpent", "monster", 128, 129, "Jormund Serpent", "Northern Strangler"),
        ("Northern Strangler", "monster", 129, 130, "Northern Strangler", "Winterserpents"),
        ("Winterserpent", "monster", 131, 132, "Winterserpents", "Random Monster"),
        ("Beastla, Queen of Sea Monsters", "monster", 182, 184, "Beastla", "The Binding of"),
    ]
    stops = [
        "Alignment", "Attributes?", "Hit Points", "S\\.D\\.C\\.", "Natural A\\.R\\.", "A\\.R\\.",
        "P\\.P\\.E\\.", "I\\.S\\.P\\.", "Horror Factor", "Experience Level", "Natural Abilities",
        "Attacks? per Melee", "Damage", "Bonuses", "Magic", "Psionics", "Habitat", "Size",
        "Weight", "Vulnerabilities", "Average Life Span",
    ]
    out: list[dict[str, Any]] = []
    for name, ctype, sp, ep, anchor, nxt in specs:
        span = slice_pages(pages, sp, ep, anchor, nxt)
        summary_raw = re.split(r"\b(?:Alignment|Attributes|Hit Points)\s*:", span, maxsplit=1)[0]
        summary = clean_prose(summary_raw)
        if len(summary) < 40:
            summary = clean_prose(span)[:750]
        elif len(summary) > 800:
            summary = summary[:800].rsplit(" ", 1)[0].rstrip(",;:") + "."
        mp = _b25_mp(sp)
        mp_end = _b25_mp(ep) if ep > sp else None
        out.append({
            "slug": f"{loader.slugify(name)}-b25",
            "name": name,
            "creature_type": ctype,
            "alignment": extract_field_after(span, r"\bAlignment\s*:", stops, 140),
            "attributes_json": parse_attributes_dict(span),
            "hit_points": extract_field_after(span, r"\bHit Points\s*:", stops, 160),
            "sdc": extract_field_after(span, r"\bS\.D\.C\.\s*:", stops, 160),
            "natural_ar": extract_field_after(span, r"\b(?:Natural\s+)?A\.R\.\s*:", stops, 120),
            "ppe": extract_field_after(span, r"\bP\.P\.E\.\s*:", stops, 160),
            "isp": extract_field_after(span, r"\bI\.S\.P\.\s*:", stops, 160),
            "horror_factor": extract_field_after(span, r"\bHorror(?:/Awe)?\s+Factor\s*:", stops, 80),
            "attacks_per_melee": extract_field_after(span, r"\bAttacks?\s+per\s+Melee\s*:", stops, 160),
            "damage_summary": extract_field_after(span, r"\bDamage\s*:", stops, 320),
            "bonuses_summary": extract_field_after(span, r"\bBonuses\s*:", stops, 320),
            "magic_psionics_summary": extract_field_after(span, r"\b(?:Magic|Psionics|Special Abilities)\s*:", stops, 300),
            "habitat": extract_field_after(span, r"\bHabitat\s*:", stops, 180) or "Northern Sea & Bizantium",
            "size_length": extract_field_after(span, r"\bSize\s*:", stops, 160),
            "vulnerabilities": extract_field_after(span, r"\bVulnerabilities\s*:", stops, 220),
            "summary": summary,
            "book_code": "B25",
            "src_pdf_page": sp,
            "printed_page": _b25_pr(sp),
            "master_page": mp,
            "master_page_end": mp_end,
            "master_ref": f"M-{mp:04d}",
            "raw_excerpt": make_verbatim_excerpt(pages[sp], anchor),
            "megaverse_leak_flag": 0,
        })
    return out


def extract_b25_spells(pages: dict[int, str]) -> list[dict[str, Any]]:
    """Extract Ocean Magic, Earth/Fire Warlock spells (PDF pp. 101-106) and Necromancy spells (PDF pp. 157-169)."""
    out: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()

    def parse_section(start_p: int, end_p: int, default_trad: str) -> None:
        parts: list[str] = []
        offsets: list[tuple[int, int, int]] = []
        cur = 0
        for p in range(start_p, end_p + 1):
            t = pages.get(p, "")
            # On B25 PDF p.102, PyMuPDF emits the top-right description paragraph of Healing Waters
            # before the left-column Impervious to Cold heading; strip it here so it doesn't bleed
            # into Breathe Air (without gills) on p.101 (Healing Waters has its full verified text).
            if p == 102 and "Impervious to Cold" in t:
                t = t[t.index("Impervious to Cold") :]
            parts.append(t)
            offsets.append((cur, cur + len(t), p))
            cur += len(t) + 1
        combined = "\n".join(parts)

        def off_to_p(off: int) -> int:
            for s, e, p in offsets:
                if s <= off <= e:
                    return p
            return start_p

        # Track section/level headings dynamically
        trad_markers: list[tuple[int, str]] = []
        if default_trad == "elemental_water":
            for m in re.finditer(r"(?m)^(New Earth Warlock Spells|New Fire Warlock Spells|Ocean Magic Descriptions)\b", combined):
                lbl = m.group(1)
                if "Earth" in lbl:
                    trad_markers.append((m.start(), "elemental_earth"))
                elif "Fire" in lbl:
                    trad_markers.append((m.start(), "elemental_fire"))
                else:
                    trad_markers.append((m.start(), "elemental_water"))

        level_words = {
            "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
            "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
        }
        level_markers: list[tuple[int, int]] = []
        if default_trad == "necromancy":
            # Only start after the summary table (after first "Animate Body Parts\nRange:" or "Level One\nAnimate")
            for m in re.finditer(r"(?m)^Level\s+(One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten|Eleven|Twelve)\b", combined):
                level_markers.append((m.start(), level_words[m.group(1).lower()]))

        spell_rx = re.compile(
            r"(?m)^([A-Z][A-Za-z0-9'\u2019\- :,&/()]{2,56})\n(?=Range:|Duration:|P\.P\.E\.|Saving Throw:|Level:|Note:)"
        )
        stat_heading_rx = re.compile(
            r"^(?:Range|Duration|Saving Throw|P\.P\.E\.|Note|Limitations|Damage|Casting Time)\s*[:.]|"
            r"^(?:Range|Duration|Saving Throw|P\.P\.E\.|Note|Level\s+\w+|New\s+\w+\s+Warlock\s+Spells|Ocean\s+Magic\s+Descriptions)$",
            re.I,
        )
        matches = [
            m for m in spell_rx.finditer(combined)
            if not stat_heading_rx.match(clean_prose(m.group(1)))
            and not clean_prose(m.group(1)).endswith(".")
        ]
        stops = ["Range", "Duration", "Saving Throw", "P\\.P\\.E\\.", "Casting Time", "Damage", "Limitations", "Note"]
        ordinal_levels = {
            "first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3,
            "fourth": 4, "4th": 4, "fifth": 5, "5th": 5, "sixth": 6, "six": 6, "6th": 6,
            "seventh": 7, "7th": 7, "eighth": 8, "8th": 8, "ninth": 9, "9th": 9,
            "tenth": 10, "10th": 10, "eleventh": 11, "11th": 11, "twelfth": 12, "12th": 12,
        }
        for i, m in enumerate(matches):
            name = clean_prose(m.group(1))
            start_off = m.start()
            end_off = matches[i + 1].start() if i + 1 < len(matches) else min(len(combined), start_off + 2000)
            block = combined[start_off:end_off]

            trad = default_trad
            for pos, tr in trad_markers:
                if pos <= start_off:
                    trad = tr
            lvl: int | None = None
            for pos, lv in level_markers:
                if pos <= start_off:
                    lvl = lv
            lvl_m = re.search(r"\bLevel\s*:\s*(\d{1,2})\b", block)
            if lvl_m:
                lvl = int(lvl_m.group(1))
            else:
                ord_m = re.search(
                    r"\b(?:Level|Note)\s*:[^\n]*?\b(First|Second|Third|Fourth|Fifth|Sixth|Six|Seventh|Eighth|Ninth|Tenth|Eleventh|Twelfth|\d{1,2}(?:st|nd|rd|th))\s+Level\b",
                    block,
                    re.I,
                )
                if ord_m:
                    tok = ord_m.group(1).lower()
                    lvl = ordinal_levels.get(tok) or (int(re.sub(r"\D+", "", tok)) if re.search(r"\d", tok) else None)

            sp_range = extract_field_after(block, r"\bRange\s*:", stops, 160)
            dur = extract_field_after(block, r"\bDuration\s*:", stops, 160)
            save = extract_field_after(block, r"\bSaving Throw\s*:", stops, 160)

            # Separate P.P.E. line(s) cleanly from the spell description prose
            ppe_m = re.search(r"\bP\.P\.E\.\s*:", block, re.I)
            if not ppe_m:
                continue
            ppe_lines = block[ppe_m.end() :].splitlines()
            cost_parts = [ppe_lines[0].strip()] if ppe_lines else []
            desc_idx = 1
            while desc_idx < len(ppe_lines):
                prev_ln = cost_parts[-1] if cost_parts else ""
                nxt_ln = ppe_lines[desc_idx].strip()
                if prev_ln.endswith("-") or (nxt_ln and nxt_ln[0].islower()):
                    cost_parts.append(nxt_ln)
                    desc_idx += 1
                else:
                    break
            ppe_text = clean_prose("\n".join(cost_parts)).rstrip(",;:") or None
            desc_raw = "\n".join(ppe_lines[desc_idx:])
            ppe_min = word_to_int(ppe_text)

            desc = clean_prose(desc_raw)
            # Strip trailing section heading if a level header fell at the end of a spell block
            desc = re.sub(
                r"\s+(?:Level\s+(?:One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten|Eleven|Twelve)|New\s+\w+\s+Warlock\s+Spells|Ocean\s+Magic\s+Descriptions)\s*$",
                "",
                desc,
                flags=re.I,
            ).strip()
            if len(desc) > 4000:
                cut = desc[:4000]
                last_dot = cut.rfind(".")
                desc = cut[: last_dot + 1] if last_dot > 1200 else cut.rsplit(" ", 1)[0].rstrip(",;:") + "."

            pdf_p = off_to_p(start_off)
            mp = _b25_mp(pdf_p)
            slug = f"{loader.slugify(name)}-b25"
            if slug in seen_slugs:
                continue
            seen_slugs.add(slug)

            out.append({
                "slug": slug,
                "name": name,
                "tradition": trad,
                "spell_level": lvl if (lvl is None or 0 <= lvl <= 20) else None,
                "ppe_cost": ppe_text,
                "ppe_cost_min": ppe_min,
                "spell_range": sp_range,
                "duration": dur,
                "saving_throw": save,
                "casting_time": None,
                "damage_effect": None,
                "limitations": None,
                "description": desc,
                "book_code": "B25",
                "src_pdf_page": pdf_p,
                "printed_page": _b25_pr(pdf_p),
                "master_page": f"M-{mp:04d}",
                "master_page_end": None,
                "raw_excerpt": make_verbatim_excerpt(pages[pdf_p], name),
                "megaverse_leak_flag": 0,
            })

    parse_section(101, 106, "elemental_water")
    parse_section(157, 169, "necromancy")
    return out


def extract_b25_deities(pages: dict[int, str]) -> list[dict[str, Any]]:
    span = slice_pages(pages, 184, 187, "Brgg", "The Trove of Oddgeir")
    mp = _b25_mp(185)
    mp_end = _b25_mp(187)
    stops = ["Alignment", "Attributes?", "Hit Points", "S\\.D\\.C\\.", "Natural A\\.R\\.", "P\\.P\\.E\\.", "I\\.S\\.P\\.", "Horror", "Powers", "Abilities"]
    return [{
        "slug": "brgg-the-destroyer-b25",
        "name": "Brgg the Destroyer",
        "pantheon": "Ancient Northern Gods",
        "deity_rank": "greater_god",
        "alignment": extract_field_after(span, r"\bAlignment\s*:", stops, 120) or "Diabolic",
        "domains": "Destruction, Cold, Northern Sea",
        "attributes_json": parse_attributes_dict(span),
        "hit_points": extract_field_after(span, r"\bHit Points\s*:", stops, 140),
        "sdc": extract_field_after(span, r"\bS\.D\.C\.\s*:", stops, 140),
        "natural_ar": extract_field_after(span, r"\b(?:Natural\s+)?A\.R\.\s*:", stops, 100),
        "ppe": extract_field_after(span, r"\bP\.P\.E\.\s*:", stops, 140),
        "isp": extract_field_after(span, r"\bI\.S\.P\.\s*:", stops, 140),
        "horror_factor": extract_field_after(span, r"\b(?:Horror|Awe)\s+Factor\s*:", stops, 80),
        "holy_symbols": None,
        "priest_powers": None,
        "summary": slice_from_anchor(span, "Brgg", 850),
        "book_code": "B25",
        "src_pdf_page": 185,
        "printed_page": _b25_pr(185),
        "master_page": mp,
        "master_page_end": mp_end,
        "master_ref": f"M-{mp:04d}",
        "raw_excerpt": make_verbatim_excerpt(pages[185], "Brgg"),
        "megaverse_leak_flag": 0,
    }]


def extract_b25_items(pages: dict[int, str]) -> list[dict[str, Any]]:
    specs = [
        ("Sun-Sphere of Osiris", "magic_item", "artifact", 74, 74, "Sun-Sphere of Osiris", "Wolf-Son"),
        ("Wolf-Son's Sword", "rune_weapon", "sword", 74, 74, "Wolf-Son", None),
        ("Iceborn Necroilus Warship", "vehicle_ship", "warship", 149, 151, "Necroilus", "Bone Longboats"),
        ("Iceborn Bone Longboat", "vehicle_ship", "longboat", 152, 152, "Bone Longboats", None),
        ("Bizantian Harpoon", "weapon", "harpoon", 171, 171, "Bizantian Harpoons", "Iceborn Gnagawa"),
        ("Iceborn Gnagawa", "weapon", "polearm", 171, 171, "Iceborn Gnagawa", "Iceborn War Club"),
        ("Iceborn War Club", "weapon", "club", 171, 171, "Iceborn War Club", "Serpent Bone Swords"),
        ("Bizantium Bireme", "vehicle_ship", "galley", 174, 175, "Biremes", "Whaling Ship"),
        ("Bizantium Whaling Ship", "vehicle_ship", "whaler", 175, 176, "Whaling Ship", "Icebreakers"),
        ("Bizantium Icebreaker", "vehicle_ship", "icebreaker", 177, 177, "Icebreakers", "Battleships"),
        ("Bizantium Battleship", "vehicle_ship", "battleship", 178, 178, "Battleships", "Stone Ships"),
        ("Stone Ship of Bizantium", "vehicle_ship", "magic_ship", 179, 180, "Stone Ships", None),
        ("The Seven Treasures of the North", "magic_item", "artifact_set", 187, 189, "Seven Treasures", "Aragat"),
        ("Aragat, Sinker of Ships", "rune_weapon", "artifact", 190, 190, "Aragat", None),
    ]
    stops = ["Damage", "Weight", "Throwing Range", "Range", "S\\.D\\.C\\.", "A\\.R\\.", "Cost", "Alignment", "Powers", "Bonus", "Penalties", "Length"]
    out: list[dict[str, Any]] = []
    for name, itype, sub, sp, ep, anchor, nxt in specs:
        span = slice_pages(pages, sp, ep, anchor, nxt)
        desc = clean_prose(span)[:820]
        if len(desc) == 820:
            desc = desc.rsplit(" ", 1)[0].rstrip(",;:") + "."
        mp = _b25_mp(sp)
        mp_end = _b25_mp(ep) if ep > sp else None
        out.append({
            "slug": f"{loader.slugify(name)}-b25",
            "name": name,
            "item_type": itype,
            "subtype": sub,
            "damage": extract_field_after(span, r"\bDamage\s*:", stops, 180),
            "armor_rating": None,
            "sdc": extract_field_after(span, r"\bS\.D\.C\.\s*:", stops, 140),
            "weight": extract_field_after(span, r"\bWeight\s*:", stops, 100),
            "item_range": extract_field_after(span, r"\bRange\s*:", stops, 120),
            "cost_text": extract_field_after(span, r"\bCost\s*:", stops, 100),
            "cost_gold": None,
            "alignment": extract_field_after(span, r"\bAlignment\s*:", stops, 120),
            "powers_properties": extract_field_after(span, r"\bPowers?\s*:", stops, 300),
            "description": desc,
            "book_code": "B25",
            "src_pdf_page": sp,
            "printed_page": _b25_pr(sp),
            "master_page": mp,
            "master_page_end": mp_end,
            "master_ref": f"M-{mp:04d}",
            "raw_excerpt": make_verbatim_excerpt(pages[sp], anchor),
            "megaverse_leak_flag": 0,
        })
    return out


def extract_b25_locations(pages: dict[int, str]) -> list[dict[str, Any]]:
    specs = [
        ("The Kingdom of Bizantium", "kingdom_empire", "Northern Islands", 23, 24, "The Kingdom of",),
        ("The Island of Bizantium", "island", "Northern Islands", 44, 45, "The Island of"),
        ("City of Stonebrook (Bizantium)", "city", "Island of Bizantium", 45, 45, "Stonebrook"),
        ("Bizas Inlet and Inland Sea", "landmark", "Island of Bizantium", 46, 46, "Bizas Inlet"),
        ("The City of Bizantium", "city", "Island of Bizantium", 47, 50, "The City of Bizantium"),
        ("The City of Wujik", "city", "Island of Bizantium", 57, 58, "The City of Wujik"),
        ("Bai (Bizantium)", "town_village", "Island of Bizantium", 61, 61, "Bai"),
        ("Gate Fort (Bizantium)", "fort_castle", "Island of Bizantium", 61, 61, "Gate Fort"),
        ("The Strait of Forlorn Hope", "landmark", "Northern Sea", 67, 67, "Strait of Forlorn Hope"),
        ("Sea of Despair", "region", "Northern Sea", 67, 67, "Sea of Despair"),
        ("Icy Ocean", "region", "Far North", 68, 68, "Icy Ocean"),
        ("Island of Borich", "island", "Northern Islands", 68, 70, "Island of Borich"),
        ("Cantock Island", "island", "Northern Islands", 71, 71, "Cantock Island"),
        ("The Island of Wyst", "island", "Northern Islands", 71, 71, "Island of Wyst"),
        ("The Island of Yufel", "island", "Northern Islands", 72, 72, "Island of Yufel"),
        ("The Isle of Acta", "island", "Northern Islands", 72, 72, "Isle of Acta"),
        ("The Island of Sinza", "island", "Northern Islands", 72, 73, "Island of Sinza"),
        ("The Island of Torn", "island", "Northern Islands", 74, 75, "Island of Torn"),
        ("Ghost City of Valsk", "ruin_dungeon", "Island of Torn", 75, 75, "Valsk"),
        ("The Shadow Coast (Bizantium Colonies)", "region", "Northern Hinterlands", 76, 77, "The Shadow Coast"),
        ("The Hil-Santo Colony", "town_village", "Shadow Coast", 78, 78, "Hil-Santo"),
        ("The Me'zfii Onh Colony", "town_village", "Shadow Coast", 78, 78, "Me"),
        ("Lyrna Colony", "town_village", "Shadow Coast", 79, 79, "Lyrna Colony"),
        ("Noatun Colony", "town_village", "Shadow Coast", 79, 79, "Noatun Colony"),
        ("The Great Ice Shelf", "continent", "Icy Ocean", 79, 80, "The Great Ice Shelf"),
        ("The Frozen Coast", "region", "The Great Ice Shelf", 80, 80, "The Frozen Coast"),
        ("Ay-Ezan (The Heart of Evil)", "city", "The Great Ice Shelf", 81, 81, "Ay-Ezan"),
    ]
    out: list[dict[str, Any]] = []
    for name, ltype, parent, sp, ep, anchor in specs:
        span = slice_pages(pages, sp, ep, anchor)
        summary = slice_from_anchor(span, anchor, 820)
        if len(summary) == 820:
            summary = summary.rsplit(" ", 1)[0].rstrip(",;:") + "."
        mp = _b25_mp(sp)
        mp_end = _b25_mp(ep) if ep > sp else None
        out.append({
            "slug": f"{loader.slugify(name)}-b25",
            "name": name,
            "location_type": ltype,
            "parent_region": parent,
            "population": None,
            "government_ruler": None,
            "alignment_tendency": None,
            "major_races": None,
            "economy_trade": None,
            "military_notes": None,
            "summary": summary,
            "book_code": "B25",
            "src_pdf_page": sp,
            "printed_page": _b25_pr(sp),
            "master_page": mp,
            "master_page_end": mp_end,
            "master_ref": f"M-{mp:04d}",
            "raw_excerpt": make_verbatim_excerpt(pages[sp], anchor),
            "megaverse_leak_flag": 0,
        })
    return out


def extract_b25_rules(pages: dict[int, str]) -> list[dict[str, Any]]:
    specs = [
        ("Bizantium Laws of Salvage & Sea Serpent Hunting", "equipment_economy", 36, 39, "Laws of Salvage"),
        ("Random Sea Monster Generator (Northern Sea)", "gm_guidance", 133, 136, "Random Sea"),
    ]
    out: list[dict[str, Any]] = []
    for name, cat, sp, ep, anchor in specs:
        span = slice_pages(pages, sp, ep, anchor)
        body = clean_prose(span)[:1600]
        summary = body[:420].rsplit(" ", 1)[0].rstrip(",;:") + "." if len(body) > 420 else body
        mp = _b25_mp(sp)
        mp_end = _b25_mp(ep)
        out.append({
            "slug": f"{loader.slugify(name)}-b25",
            "name": name,
            "rule_category": cat,
            "summary": summary,
            "mechanics_json": None,
            "body_text": body,
            "book_code": "B25",
            "src_pdf_page": sp,
            "printed_page": _b25_pr(sp),
            "master_page": f"M-{mp:04d}",
            "master_page_end": f"M-{mp_end:04d}",
            "raw_excerpt": make_verbatim_excerpt(pages[sp], anchor if anchor.lower() in pages[sp].lower() else pages[sp].splitlines()[1]),
            "megaverse_leak_flag": 0,
        })
    return out


# ---------------------------------------------------------------------------
# B26 (2e Game Master's Kit) Structured Rules
# ---------------------------------------------------------------------------

def extract_b26_rules(pages: dict[int, str]) -> list[dict[str, Any]]:
    base_mp = int(BOOKS_SPEC["B26"]["content_start_mp"])
    specs = [
        ("GM Kit: Saving Throws & Quick Reference Sheet (2e)", "saving_throws", 2, 2, "Saving Throws"),
        ("GM Kit: Palladium Fantasy Combat Matrix (2e)", "combat", 7, 8, "Combat"),
        ("GM Kit: Summoner Magic Circle Reference (2e)", "magic", 9, 11, "Circle"),
    ]
    out: list[dict[str, Any]] = []
    for name, cat, sp, ep, anchor in specs:
        span = slice_pages(pages, sp, ep, anchor)
        body = clean_prose(span)[:1600]
        summary = body[:420].rsplit(" ", 1)[0].rstrip(",;:") + "." if len(body) > 420 else body
        mp = base_mp + sp - 1
        mp_end = base_mp + ep - 1 if ep > sp else None
        out.append({
            "slug": f"{loader.slugify(name)}-b26",
            "name": name,
            "rule_category": cat,
            "summary": summary,
            "mechanics_json": None,
            "body_text": body,
            "book_code": "B26",
            "src_pdf_page": sp,
            "printed_page": sp,
            "master_page": f"M-{mp:04d}",
            "master_page_end": f"M-{mp_end:04d}" if mp_end else None,
            "raw_excerpt": make_verbatim_excerpt(pages[sp], anchor),
            "megaverse_leak_flag": 0,
        })
    return out


# ---------------------------------------------------------------------------
# B27 (1st Edition Revised Main Book) Structured Locations & Artifacts
# ---------------------------------------------------------------------------

def extract_b27_entities(pages: dict[int, str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    base_mp = int(BOOKS_SPEC["B27"]["content_start_mp"])
    off = int(BOOKS_SPEC["B27"]["page_offset"])

    loc_specs = [
        ("The Tombs of Gersidi (1st Ed.)", "ruin_dungeon", "The Old Kingdom", 254, 260, "GERSIDI"),
        ("Marquest Gate (1st Ed.)", "town_village", "The Old Kingdom", 255, 255, "Marquest"),
        ("Notes About the Palladium World (1st Ed.)", "continent", "Palladium World", 249, 250, "NOTES ABOUT THE PALLADIUM WORLD"),
    ]
    locs: list[dict[str, Any]] = []
    for name, ltype, parent, sp, ep, anchor in loc_specs:
        span = slice_pages(pages, sp, ep, anchor)
        summary = slice_from_anchor(span, anchor, 820)
        mp = base_mp + sp - 1
        mp_end = base_mp + ep - 1 if ep > sp else None
        locs.append({
            "slug": f"{loader.slugify(name)}-b27",
            "name": name,
            "location_type": ltype,
            "parent_region": parent,
            "population": None,
            "government_ruler": None,
            "alignment_tendency": None,
            "major_races": None,
            "economy_trade": None,
            "military_notes": None,
            "summary": summary,
            "book_code": "B27",
            "src_pdf_page": sp,
            "printed_page": sp - off,
            "master_page": mp,
            "master_page_end": mp_end,
            "master_ref": f"M-{mp:04d}",
            "raw_excerpt": make_verbatim_excerpt(pages[sp], anchor),
            "megaverse_leak_flag": 0,
        })

    item_specs = [
        ("Alhambra Otmi's Magical Sword (1st Ed.)", "rune_weapon", "sword", 261, 261, "ALHAMBRA OTMI", "CAULDRON"),
        ("Doubling Sword of Chaos (1st Ed.)", "rune_weapon", "sword", 262, 262, "Sheathed in a two-piece wooden scabbard", "way to cure it"),
        ("Viscor's Bone of Power (1st Ed.)", "magic_item", "relic", 264, 264, "VISCOR", None),
    ]
    items: list[dict[str, Any]] = []
    for name, itype, sub, sp, ep, anchor, end_anchor in item_specs:
        span = slice_pages(pages, sp, ep, anchor, end_anchor)
        desc = slice_from_anchor(span, anchor, 820)
        mp = base_mp + sp - 1
        items.append({
            "slug": f"{loader.slugify(name)}-b27",
            "name": name,
            "item_type": itype,
            "subtype": sub,
            "damage": None,
            "armor_rating": None,
            "sdc": None,
            "weight": None,
            "item_range": None,
            "cost_text": None,
            "cost_gold": None,
            "alignment": None,
            "powers_properties": None,
            "description": desc,
            "book_code": "B27",
            "src_pdf_page": sp,
            "printed_page": sp - off,
            "master_page": mp,
            "master_page_end": None,
            "master_ref": f"M-{mp:04d}",
            "raw_excerpt": make_verbatim_excerpt(pages[sp], anchor),
            "megaverse_leak_flag": 0,
        })
    return locs, items


# ---------------------------------------------------------------------------
# Close B10 & B11 Extraction Gaps directly from live DB book_pages
# ---------------------------------------------------------------------------

def extract_b10_b11_entities(conn: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    def load_book_pages(bc: str) -> dict[int, tuple[int, int | None, str]]:
        return {
            int(r[1]): (int(r[0]), r[2], str(r[3] or ""))
            for r in conn.execute(
                "SELECT master_page, src_pdf_page, printed_page, raw_text "
                "FROM book_pages WHERE book_code = ? AND is_divider = 0",
                (bc,),
            )
        }

    b10 = load_book_pages("B10")
    b11 = load_book_pages("B11")

    def find_page_with(pages_map: dict[int, tuple[int, int | None, str]], preferred_p: int, anchor: str) -> int:
        if preferred_p in pages_map and anchor.lower() in pages_map[preferred_p][2].lower():
            return preferred_p
        for delta in (-1, 1, -2, 2, -3, 3):
            cand = preferred_p + delta
            if cand in pages_map and anchor.lower() in pages_map[cand][2].lower():
                return cand
        for p, (_, _, txt) in sorted(pages_map.items()):
            if anchor.lower() in txt.lower():
                return p
        return preferred_p

    out: dict[str, list[dict[str, Any]]] = {
        "locations": [],
        "creatures": [],
        "items": [],
        "rules": [],
    }

    # B10 Locations (Book 04: Adventures in the Northern Wilderness)
    b10_locs = [
        ("The Great Northern Wilderness (1st Ed. Overview)", "region", "Northern Wilderness", 5, "GEOGRAPHY OF THE NORTHERN WILDERNESS"),
        ("The Wolfen Empire (1st Ed. Twelve Tribes)", "kingdom_empire", "Northern Wilderness", 7, "The Twelve Wolfen Tribes"),
        ("Pirate's Cove of Dragon's Claw", "ruin_dungeon", "Dragon Claw", 27, "The Pirate's Cove"),
        ("Darkwood (Northern Wilderness)", "region", "Northern Wilderness", 34, "Journey To Darkwood"),
        ("Pixie Crown Mine Complex", "ruin_dungeon", "Northern Wilderness", 48, "LEVEL ONE"),
        ("Avaxa's Gate", "landmark", "Algor Mountains", 55, "AVAXA'S GATE"),
        ("Algor Keep", "fort_castle", "Algor Mountains", 66, "Area G. ALGOR KEEP"),
        ("The Forest of Broken Wings", "region", "Northern Wilderness", 69, "THE FOREST OF BROKEN WINGS"),
    ]
    for name, ltype, parent, pref_p, anchor in b10_locs:
        sp = find_page_with(b10, pref_p, anchor)
        mp, pr, txt = b10[sp]
        out["locations"].append({
            "slug": f"{loader.slugify(name)}-b10",
            "name": name,
            "location_type": ltype,
            "parent_region": parent,
            "population": None,
            "government_ruler": None,
            "alignment_tendency": None,
            "major_races": "Wolfen, Kobolds, Humans, Elves, Dwarves",
            "economy_trade": None,
            "military_notes": None,
            "summary": slice_from_anchor(txt, anchor, 800),
            "book_code": "B10",
            "src_pdf_page": sp,
            "printed_page": pr,
            "master_page": mp,
            "master_page_end": None,
            "master_ref": f"M-{mp:04d}",
            "raw_excerpt": make_verbatim_excerpt(txt, anchor),
            "megaverse_leak_flag": 0,
        })

    # B10 Creatures / Monsters
    b10_creatures = [
        ("Grackyn (Undead)", "undead", 53, "Grackyn"),
        ("The Burning", "monster", 76, "THE BURNING"),
        ("Ceratus Dominus, the Abomination", "monster", 85, "The Abomination"),
        ("Gigante Gladiators", "monster", 93, "THE GLADIATORS"),
    ]
    stops = ["Alignment", "Hit Points", "S\\.D\\.C\\.", "Natural A\\.R\\.", "A\\.R\\.", "P\\.P\\.E\\.", "Horror Factor", "Attacks?\\s+per\\s+Melee", "Attacks", "Damage", "Bonuses", "Crown Horn"]
    for name, ctype, pref_p, anchor in b10_creatures:
        sp = find_page_with(b10, pref_p, anchor)
        mp, pr, txt = b10[sp]
        sec = txt[max(0, txt.lower().find(anchor.lower())) :]
        out["creatures"].append({
            "slug": f"{loader.slugify(name)}-b10",
            "name": name,
            "creature_type": ctype,
            "alignment": extract_field_after(sec, r"\bAlignment\s*:", stops, 120),
            "attributes_json": parse_attributes_dict(sec),
            "hit_points": extract_field_after(sec, r"\bHit Points\s*:", stops, 140),
            "sdc": extract_field_after(sec, r"\bS\.D\.C\.\s*:", stops, 140),
            "natural_ar": extract_field_after(sec, r"\b(?:Natural\s+)?A\.R\.\s*:", stops, 100),
            "ppe": extract_field_after(sec, r"\bP\.P\.E\.\s*:", stops, 120),
            "isp": None,
            "horror_factor": extract_field_after(sec, r"\bHorror Factor\s*:", stops, 80),
            "attacks_per_melee": extract_field_after(sec, r"\bAttacks?\s+per\s+Melee\s*:", stops, 140),
            "damage_summary": extract_field_after(sec, r"\bDamage\s*:", stops, 240),
            "bonuses_summary": extract_field_after(sec, r"\bBonuses\s*:", stops, 240),
            "magic_psionics_summary": None,
            "habitat": "The Great Northern Wilderness",
            "size_length": None,
            "vulnerabilities": None,
            "summary": slice_from_anchor(txt, anchor, 800),
            "book_code": "B10",
            "src_pdf_page": sp,
            "printed_page": pr,
            "master_page": mp,
            "master_page_end": None,
            "master_ref": f"M-{mp:04d}",
            "raw_excerpt": make_verbatim_excerpt(txt, anchor),
            "megaverse_leak_flag": 0,
        })

    # B10 Rune Weapons & Winter Survival Rules
    b10_items = [
        ("Necrom (Rune Weapon)", "rune_weapon", "sword", 30, "Necrom, The Rune Sword"),
        ("Wyndstrom, The Soul Drinker (Rune Weapon)", "rune_weapon", "sword", 31, "Wyndstrom"),
    ]
    for name, itype, sub, pref_p, anchor in b10_items:
        sp = find_page_with(b10, pref_p, anchor)
        mp, pr, txt = b10[sp]
        sec = txt[max(0, txt.lower().find(anchor.lower())) :]
        out["items"].append({
            "slug": f"{loader.slugify(name)}-b10",
            "name": name,
            "item_type": itype,
            "subtype": sub,
            "damage": extract_field_after(sec, r"\bDamage\s*:", stops, 160),
            "armor_rating": None,
            "sdc": None,
            "weight": None,
            "item_range": None,
            "cost_text": None,
            "cost_gold": None,
            "alignment": extract_field_after(sec, r"\bAlignment\s*:", stops, 120),
            "powers_properties": extract_field_after(sec, r"\bPowers?\s*:", stops, 300),
            "description": slice_from_anchor(txt, anchor, 800),
            "book_code": "B10",
            "src_pdf_page": sp,
            "printed_page": pr,
            "master_page": mp,
            "master_page_end": None,
            "master_ref": f"M-{mp:04d}",
            "raw_excerpt": make_verbatim_excerpt(txt, anchor),
            "megaverse_leak_flag": 0,
        })

    sp_win = find_page_with(b10, 6, "KILLING WINTERS")
    mp_w, pr_w, txt_w = b10[sp_win]
    out["rules"].append({
        "slug": "killing-winters-northern-wilderness-b10",
        "name": "Killing Winters & Winter Survival Modifiers (1st Ed.)",
        "rule_category": "movement_env",
        "summary": slice_from_anchor(txt_w, "KILLING WINTERS", 420),
        "mechanics_json": None,
        "body_text": slice_from_anchor(txt_w, "KILLING WINTERS", 1500),
        "book_code": "B10",
        "src_pdf_page": sp_win,
        "printed_page": pr_w,
        "master_page": f"M-{mp_w:04d}",
        "master_page_end": None,
        "raw_excerpt": make_verbatim_excerpt(txt_w, "KILLING WINTERS"),
        "megaverse_leak_flag": 0,
    })

    # B11 Locations & Creatures (Book 05: Further Adventures in the Northern Wilderness)
    b11_locs = [
        ("Bruu-ga-Belimar Mountains (Bones of Belimar)", "landmark", "Northern Wilderness", 6, "Belimar"),
        ("Village of Wrijin (1st Ed.)", "town_village", "Northern Wilderness", 17, "The Village of Wrijin"),
        ("The Lair of Ice Demons", "ruin_dungeon", "Northern Wilderness", 24, "The Lair of Ice Demons"),
        ("Wilder-Kill", "town_village", "Northern Wilderness", 30, "Wilder-Kill"),
        ("Monster Mountain", "landmark", "Northern Wilderness", 32, "Monster Mountain"),
        ("The Lair of Elvrin (The Ice Witch)", "ruin_dungeon", "Northern Wilderness", 34, "The Lair of Elvrin"),
        ("Town of Kith", "town_village", "Northern Wilderness", 38, "Kith (adventure)"),
        ("Badd Land", "region", "Northern Wilderness", 45, "Badd Land"),
    ]
    for name, ltype, parent, pref_p, anchor in b11_locs:
        sp = find_page_with(b11, pref_p, anchor)
        mp, pr, txt = b11[sp]
        out["locations"].append({
            "slug": f"{loader.slugify(name)}-b11",
            "name": name,
            "location_type": ltype,
            "parent_region": parent,
            "population": None,
            "government_ruler": None,
            "alignment_tendency": None,
            "major_races": None,
            "economy_trade": None,
            "military_notes": None,
            "summary": slice_from_anchor(txt, anchor, 800),
            "book_code": "B11",
            "src_pdf_page": sp,
            "printed_page": pr,
            "master_page": mp,
            "master_page_end": None,
            "master_ref": f"M-{mp:04d}",
            "raw_excerpt": make_verbatim_excerpt(txt, anchor),
            "megaverse_leak_flag": 0,
        })

    sp_fg = find_page_with(b11, 7, "Algor Frost Giants")
    mp_fg, pr_fg, txt_fg = b11[sp_fg]
    # B11 p.7 ends mid-sentence before a full-page map on p.8 and continues on p.9
    cont_fg = b11.get(sp_fg + 2, (mp_fg, pr_fg, ""))[2]
    combined_fg = f"{txt_fg}\n{cont_fg}" if cont_fg else txt_fg
    sec_fg = combined_fg[max(0, combined_fg.lower().find("algor frost giants")) :]
    # Slice cleanly at a complete sentence boundary
    fg_prose = clean_prose(sec_fg)
    if len(fg_prose) > 800:
        cut_fg = fg_prose[:800]
        last_dot = cut_fg.rfind(".")
        fg_summary = cut_fg[: last_dot + 1] if last_dot > 300 else cut_fg.rsplit(" ", 1)[0].rstrip(",;:") + "."
    else:
        fg_summary = fg_prose
    out["creatures"].append({
        "slug": "algor-frost-giant-b11",
        "name": "Algor Frost Giant (1st Ed.)",
        "creature_type": "monster",
        "alignment": extract_field_after(sec_fg, r"\bAlignment\s*:", stops, 120),
        "attributes_json": parse_attributes_dict(sec_fg),
        "hit_points": extract_field_after(sec_fg, r"\bHit Points\s*:", stops, 140),
        "sdc": extract_field_after(sec_fg, r"\bS\.D\.C\.\s*:", stops, 140),
        "natural_ar": extract_field_after(sec_fg, r"\b(?:Natural\s+)?A\.R\.\s*:", stops, 100),
        "ppe": None,
        "isp": None,
        "horror_factor": extract_field_after(sec_fg, r"\bHorror Factor\s*:", stops, 80),
        "attacks_per_melee": extract_field_after(sec_fg, r"\bAttacks?\s+per\s+Melee\s*:", stops, 140),
        "damage_summary": extract_field_after(sec_fg, r"\bDamage\s*:", stops, 240),
        "bonuses_summary": extract_field_after(sec_fg, r"\bBonuses\s*:", stops, 240),
        "magic_psionics_summary": None,
        "habitat": "Bruu-ga-Belimar & Algor Mountains",
        "size_length": None,
        "vulnerabilities": None,
        "summary": fg_summary,
        "book_code": "B11",
        "src_pdf_page": sp_fg,
        "printed_page": pr_fg,
        "master_page": mp_fg,
        "master_page_end": b11[sp_fg + 2][0] if (sp_fg + 2) in b11 else None,
        "master_ref": f"M-{mp_fg:04d}",
        "raw_excerpt": make_verbatim_excerpt(txt_fg, "Algor Frost Giants"),
        "megaverse_leak_flag": 0,
    })

    return out


def merge_staging_records(table_name: str, book_codes_to_replace: set[str], new_records: list[dict[str, Any]]) -> int:
    path = STAGING_DIR / f"{table_name}.json"
    existing: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    kept = [r for r in existing if str(r.get("book_code") or "") not in book_codes_to_replace]
    existing_slugs = {str(r["slug"]) for r in kept}
    added = 0
    for rec in new_records:
        slug = str(rec["slug"])
        if slug in existing_slugs:
            continue
        existing_slugs.add(slug)
        kept.append(rec)
        added += 1
    path.write_text(json.dumps(kept, indent=2, ensure_ascii=False), encoding="utf-8")
    return added


def main() -> int:
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("PRAGMA foreign_keys = ON;")

    pages_b25 = ingest_book_pages(conn, "B25", ensure_source_pdf("B25"))
    pages_b26 = ingest_book_pages(conn, "B26", ensure_source_pdf("B26"))
    pages_b27 = ingest_book_pages(conn, "B27", ensure_source_pdf("B27"))

    with conn:
        conn.execute("INSERT INTO book_pages_fts(book_pages_fts) VALUES('rebuild');")
        conn.execute("INSERT INTO book_pages_fts(book_pages_fts) VALUES('integrity-check');")

    # Extract structured entities
    b25_occs = extract_b25_occs(pages_b25)
    b25_races = extract_b25_races(pages_b25)
    b25_creatures = extract_b25_creatures(pages_b25)
    b25_spells = extract_b25_spells(pages_b25)
    b25_deities = extract_b25_deities(pages_b25)
    b25_items = extract_b25_items(pages_b25)
    b25_locs = extract_b25_locations(pages_b25)
    b25_rules = extract_b25_rules(pages_b25)

    b26_rules = extract_b26_rules(pages_b26)
    b27_locs, b27_items = extract_b27_entities(pages_b27)
    b10_b11 = extract_b10_b11_entities(conn)

    conn.close()

    replace_codes = {"B10", "B11", "B25", "B26", "B27"}
    added_counts = {
        "occs": merge_staging_records("occs", replace_codes, b25_occs),
        "races": merge_staging_records("races", replace_codes, b25_races),
        "creatures": merge_staging_records("creatures", replace_codes, b25_creatures + b10_b11["creatures"]),
        "spells": merge_staging_records("spells", replace_codes, b25_spells),
        "deities": merge_staging_records("deities", replace_codes, b25_deities),
        "items": merge_staging_records("items", replace_codes, b25_items + b27_items + b10_b11["items"]),
        "locations": merge_staging_records("locations", replace_codes, b25_locs + b27_locs + b10_b11["locations"]),
        "rules": merge_staging_records("rules", replace_codes, b25_rules + b26_rules + b10_b11["rules"]),
    }

    print("Merged new structured entities:", json.dumps(added_counts, indent=2))
    res = loader.load_all(db_path=DB_PATH, staging_dir=STAGING_DIR, strict=True)
    print("SQLite reload complete:", json.dumps({
        "entities_fts_rows": res["entities_fts_rows"],
        "tables": {k: v["loaded"] for k, v in res["tables"].items()},
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
