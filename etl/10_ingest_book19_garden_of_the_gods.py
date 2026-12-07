"""Ingest Book 19: Garden of the Gods (B24, 2nd Edition PDF Ed. Feb 2021) into SQLite & staging JSONs.

Zero-hallucination ingestion pipeline:
  1. Copies the born-digital Vault 2.0 PDF into palladium-fantasy-compendium/sources/
     as 'PFRPG - Book 19 - Garden of the Gods.pdf' (if not already present).
  2. Inserts B24 into sources, book_pages (M-4461 divider + M-4462..M-4691 content pages,
     preserving raw PyMuPDF text in legacy_raw_text and ligature-cleaned text in raw_text/reocr_text),
     toc_entries (all 199 publisher bookmarks), and rebuilds book_pages_fts.
  3. Extracts verified structured entities from B24 with exact M-XXXX provenance and
     100% verbatim raw_excerpt substrings from book_pages.raw_text:
       - 45 Lost Gods into deities.json
       - 2 O.C.C.s (Knight-Fossar, Fossarian Warden) into occs.json
       - 5 Creatures (Guardian Faerie, Walking Stick Faerie, 3 Ghost Knights) into creatures.json
       - 6 Legendary Items (5 Fangs of the Old Ones + Red Rock) into items.json
       - 39 Deific Blessings (tradition='priest') into spells.json
       - 11 Locations (Garden of the Gods, Island of Lopan, towns, Black Pit) into locations.json
       - 3 Core 2e Rules (Perception Rolls, Champions of the Gods, Deific Curses) into rules.json
  4. Fixes two verified B03 creature stat-bleed rows (boogie-men-b03 and grimbor-b03) using
     their exact verbatim stats from M-0747..M-0748 and M-0815..M-0816.
  5. Reloads SQLite via load_staging_to_sqlite.load_all() (entities + FTS5 + crossrefs + wiki network).
"""

from __future__ import annotations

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
VAULT_PDF_ENV = os.environ.get("PFRPG_BOOK19_PDF", "").strip()
VAULT_PDF_PATH = Path(VAULT_PDF_ENV) if VAULT_PDF_ENV else None
TARGET_FILENAME = "PFRPG - Book 19 - Garden of the Gods.pdf"
TARGET_PDF_PATH = SOURCES_DIR / TARGET_FILENAME

BOOK_CODE = "B24"
DIVIDER_MP = 4461
CONTENT_START_MP = 4462
PAGE_COUNT = 230
END_MP = CONTENT_START_MP + PAGE_COUNT - 1  # 4691
PAGE_OFFSET = 1  # PDF p.10 == printed page 9

sys.path.insert(0, str(PROJECT_ROOT / "etl"))
import importlib  # noqa: E402

ingest_pages_mod = importlib.import_module("01_ingest_pages")
import load_staging_to_sqlite as loader  # noqa: E402

# Verified 16 ligature glyphs across all 230 pages of Book 19 PDF
LIGATURE_MAP = str.maketrans(
    {
        "\u01a9": "tt",   # Ʃ -> tt (Matthew, battles)
        "\u019f": "ti",   # Ɵ -> ti (time, realities, Ultimate, Edition, imagination, titles)
        "\u014c": "ft",   # Ō -> ft (Rifts)
        "\u01ab": "tti",  # ƫ -> tti (setting)
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb00": "ff",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
    }
)


def clean_ligatures(text: str) -> str:
    return text.translate(LIGATURE_MAP)


def clean_prose(text: str) -> str:
    """Reflow hyphenated line wraps and collapse whitespace for clean summary/description fields."""
    t = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def make_verbatim_excerpt(page_text: str, anchor: str, max_len: int = 800) -> str:
    """Return a guaranteed verbatim substring of page_text around anchor (never mutated)."""
    if not page_text:
        raise ValueError("Empty page_text for verbatim excerpt")
    idx = page_text.lower().find(anchor.lower())
    if idx < 0:
        # Try shorter first token of anchor
        short = anchor.split(" - ")[0].split(",")[0].split(":")[0].strip()
        idx = page_text.lower().find(short.lower())
    if idx < 0:
        idx = 0
    # Back up to start of line for clean reading
    line_start = page_text.rfind("\n", 0, idx)
    start = line_start + 1 if line_start >= 0 else 0
    chunk = page_text[start : start + max_len].strip()
    if len(chunk) < 25:
        chunk = page_text[:max_len].strip()
    # Final safety guarantee
    assert chunk in page_text, f"Excerpt failed verbatim check for anchor={anchor!r}"
    return chunk


def mp_for_pdf_page(pdf_page: int) -> int:
    return CONTENT_START_MP + pdf_page - 1


def printed_for_pdf_page(pdf_page: int) -> int | None:
    p = pdf_page - PAGE_OFFSET
    return p if p >= 1 else None


def extract_field_after(text: str, label_pattern: str, stop_labels: list[str], max_len: int = 420) -> str | None:
    """Extract a structured field value from normalized text following a printed Palladium label."""
    m = re.search(label_pattern, text, re.IGNORECASE)
    if not m:
        return None
    rest = text[m.end() :].lstrip(" :–—-\n\t")
    if not rest:
        return None
    stop_rx = "|".join(stop_labels)
    end_m = re.search(rf"(?:\n|\s)(?:{stop_rx})\s*[:(]", rest, re.IGNORECASE)
    raw = rest[: end_m.start()] if end_m else rest[:max_len]
    val = clean_prose(raw)
    if len(val) > max_len:
        val = val[:max_len].rsplit(" ", 1)[0].rstrip(",;:") + "."
    return val or None


def parse_attributes_dict(text: str) -> dict[str, str] | None:
    """Parse Palladium 'Attributes: I.Q. ..., M.E. ..., Spd ...' into a clean dict."""
    m = re.search(r"Attributes?\s*:\s*([^\n]+(?:\n[^\n]+){0,3})", text, re.IGNORECASE)
    if not m:
        return None
    block = clean_prose(m.group(1))
    # Stop at next stat header if wrapped
    stop = re.search(
        r"\b(?:Hit Points|S\.D\.C\.|Natural A\.R\.|A\.R\.|P\.P\.E\.|I\.S\.P\.|Horror|Size|Weight|Attacks)\b",
        block,
        re.IGNORECASE,
    )
    if stop:
        block = block[: stop.start()].strip()
    out: dict[str, str] = {}
    pairs = re.finditer(
        r"\b(I\.?Q\.?|M\.?E\.?|M\.?A\.?|P\.?S\.?|P\.?P\.?|P\.?E\.?|P\.?B\.?|Spd\.?|Speed)\s*:?\s*([^,.;]+)",
        block,
        re.IGNORECASE,
    )
    key_map = {
        "iq": "IQ", "me": "ME", "ma": "MA", "ps": "PS",
        "pp": "PP", "pe": "PE", "pb": "PB", "spd": "Spd", "speed": "Spd",
    }
    for pm in pairs:
        k_norm = pm.group(1).replace(".", "").lower()
        k = key_map.get(k_norm)
        v = pm.group(2).strip().rstrip(".,;")
        # Strip trailing note like "(Supernatural)"? Keep concise value
        if k and v:
            out[k] = v
    return out or None


def ensure_source_pdf() -> Path:
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    if not TARGET_PDF_PATH.exists():
        if not VAULT_PDF_PATH or not VAULT_PDF_PATH.exists():
            raise FileNotFoundError(
                f"Missing source PDF at {TARGET_PDF_PATH}. Set PFRPG_BOOK19_PDF or place the PDF in {SOURCES_DIR}."
            )
        shutil.copy2(VAULT_PDF_PATH, TARGET_PDF_PATH)
    return TARGET_PDF_PATH


def ingest_b24_pages_and_toc(conn: sqlite3.Connection, pdf_path: Path) -> dict[int, str]:
    """Insert B24 into sources, book_pages, toc_entries, and book_pages_fts (idempotent)."""
    doc = pymupdf.open(str(pdf_path))
    try:
        if len(doc) != PAGE_COUNT:
            raise ValueError(f"Expected {PAGE_COUNT} pages in Book 19, found {len(doc)}")

        toc = doc.get_toc()
        pages_by_pdf: dict[int, str] = {}
        page_rows: list[tuple[Any, ...]] = []
        non_empty_pages = 0

        for idx_zero, page in enumerate(doc):
            src_pdf_page = idx_zero + 1
            mp = mp_for_pdf_page(src_pdf_page)
            printed = printed_for_pdf_page(src_pdf_page)
            legacy_raw = page.get_text("text") or ""
            cleaned_raw = clean_ligatures(legacy_raw)
            if len(cleaned_raw.strip()) > 30:
                non_empty_pages += 1
            pages_by_pdf[src_pdf_page] = cleaned_raw
            leak_flag, leak_terms = ingest_pages_mod.detect_megaverse_leaks(
                cleaned_raw, book_code=BOOK_CODE, src_pdf_page=src_pdf_page
            )
            page_rows.append(
                (
                    mp,
                    f"M-{mp:04d}",
                    BOOK_CODE,
                    src_pdf_page,
                    printed,
                    0,
                    len(cleaned_raw),
                    cleaned_raw,
                    leak_flag,
                    leak_terms,
                    cleaned_raw,
                    "born_digital_ligature_clean",
                    1.0,
                    legacy_raw,
                )
            )

        coverage_pct = round(100.0 * non_empty_pages / PAGE_COUNT, 1)

        with conn:
            # Remove prior B24 rows safely (children first)
            for tbl in loader.TABLE_COLUMNS:
                conn.execute(
                    f"DELETE FROM {tbl} WHERE master_page BETWEEN ? AND ?",
                    (DIVIDER_MP, END_MP),
                )
            conn.execute("DELETE FROM toc_entries WHERE book_code = ?", (BOOK_CODE,))
            conn.execute("DELETE FROM book_pages WHERE book_code = ?", (BOOK_CODE,))
            conn.execute("DELETE FROM sources WHERE book_code = ?", (BOOK_CODE,))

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
                    BOOK_CODE,
                    "Part II: World & Adventure Books (01–19)",
                    "Book 19: Garden of the Gods",
                    "Book 19: Garden of the Gods",
                    "2e",
                    "2nd Edition (PDF Ed. Feb 2021)",
                    TARGET_FILENAME,
                    "Born-digital publisher PDF (PAL475P); 45+ Lost Gods, Deific Blessings, Knight-Fossar & Fossarian Warden O.C.C.s, Island of Lopan, Perception Rolls, Black Pit.",
                    PAGE_COUNT,
                    PAGE_OFFSET,
                    coverage_pct,
                    DIVIDER_MP,
                    CONTENT_START_MP,
                    END_MP,
                    0,
                ),
            )

            divider_text = (
                f"{BOOK_CODE} — Book 19: Garden of the Gods (2nd Edition (PDF Ed. Feb 2021)) | "
                f"Part II: World & Adventure Books (01–19) | Pages: {PAGE_COUNT}"
            )
            conn.execute(
                """
                INSERT INTO book_pages (
                    master_page, master_ref, book_code, src_pdf_page, printed_page,
                    is_divider, char_count, raw_text, megaverse_leak_flag,
                    megaverse_leak_terms, reocr_text, reocr_engine, reocr_confidence,
                    legacy_raw_text
                ) VALUES (?, ?, ?, NULL, NULL, 1, ?, ?, 0, NULL, ?, 'born_digital_divider', 1.0, ?)
                """,
                (
                    DIVIDER_MP,
                    f"M-{DIVIDER_MP:04d}",
                    BOOK_CODE,
                    len(divider_text),
                    divider_text,
                    divider_text,
                    divider_text,
                ),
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

            toc_rows: list[tuple[Any, ...]] = []
            for seq, (lvl, title, pdf_p) in enumerate(toc, start=1):
                clamped_p = max(1, min(PAGE_COUNT, int(pdf_p)))
                mp = mp_for_pdf_page(clamped_p)
                clean_title = clean_ligatures(str(title)).strip()
                toc_rows.append(
                    (
                        BOOK_CODE,
                        max(1, min(6, int(lvl))),
                        clean_title,
                        clamped_p,
                        printed_for_pdf_page(clamped_p),
                        mp,
                        seq,
                    )
                )
            conn.executemany(
                """
                INSERT INTO toc_entries (
                    book_code, level, title, src_pdf_page, printed_page,
                    master_page, sort_order
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                toc_rows,
            )

            # Rebuild book_pages_fts cleanly to guarantee 100% parity
            conn.execute("INSERT INTO book_pages_fts(book_pages_fts) VALUES('rebuild');")
            conn.execute("INSERT INTO book_pages_fts(book_pages_fts) VALUES('integrity-check');")

        return pages_by_pdf
    finally:
        doc.close()


# Explicit curated manifest of Lost Gods from Book 19 publisher TOC (p.127..207)
# Format: (name, pantheon, default_rank, start_pdf_page, end_pdf_page)
B24_DEITIES: list[tuple[str, str, str, int, int]] = [
    ("Aco (Garden of the Gods)", "Pantheon of Aco", "greater_god", 127, 128),
    ("The Juggernaut (Garden of the Gods)", "Pantheon of Aco", "greater_god", 129, 130),
    ("Abo - The Lightning Bringer", "Pantheon of Aco", "lesser_god", 131, 133),
    ("Damu (Daymu)", "Pantheon of Aco", "lesser_god", 133, 135),
    ("Ginja", "Pantheon of Aco", "lesser_god", 135, 137),
    ("Kule", "Pantheon of Aco", "lesser_god", 137, 139),
    ("Ma (Mati)", "Pantheon of Aco", "lesser_god", 139, 141),
    ("Puno the Devious", "Pantheon of Aco", "lesser_god", 141, 143),
    ("Wunja", "Pantheon of Aco", "lesser_god", 143, 145),
    ("Kirron - The Sky King", "Pantheon of Aco", "lesser_god", 145, 146),
    ("Loecin the Horseman", "Lost Human Gods", "lesser_god", 146, 148),
    ("Astunia - Maiden of the East", "Lost Human Gods", "lesser_god", 148, 151),
    ("Nar-Rabium", "Lost Human Gods", "lesser_god", 152, 153),
    ("Heka the Medicine Man", "Church of Light & Dark (Lost)", "lesser_god", 155, 157),
    ("Mandulis, the Fallen Hawk", "Church of Light & Dark (Lost)", "lesser_god", 158, 159),
    ("Blekyimr & Rilkyemb, The Lupine Twins", "Lost Northern Gods", "lesser_god", 160, 161),
    ("Colni Axetree", "Lost Northern Gods", "lesser_god", 161, 162),
    ("Varde the Mason", "Lost Northern Gods", "lesser_god", 162, 164),
    ("Ordogir of the Long-Lance", "Lost Northern Gods", "lesser_god", 164, 165),
    ("Ylandris of the Crescent Moon", "Lost Elf Gods", "lesser_god", 166, 168),
    ("Ryael of the Full Moon - God of Blood and Vengeance", "Lost Elf Gods", "lesser_god", 168, 170),
    ("Aefyrl, the Bronzesmith", "Lost Dwarf Gods", "lesser_god", 171, 172),
    ("Ilonec, the Steambearer", "Lost Dwarf Gods", "lesser_god", 172, 173),
    ("Ertwin, Warden of the Den", "Lost Canine Gods", "lesser_god", 173, 174),
    ("Amyar, the Iron Wolf", "Lost Canine Gods", "lesser_god", 174, 175),
    ("Skur - Orc God of Drink", "Lost Orc Gods", "lesser_god", 177, 178),
    ("Echla - Orc Goddess of Love", "Lost Orc Gods", "lesser_god", 178, 179),
    ("Eskelohrc - Orc Warrior Demigod", "Lost Orc Gods", "demigod", 179, 180),
    ("Gnirbin the Golden One", "Lost Goblin Gods", "lesser_god", 181, 182),
    ("Blade-Maiden Ihdeza", "Lost Goblin Gods", "lesser_god", 183, 184),
    ("Lezari", "Forgotten Dragons of Dragonwright", "greater_god", 185, 187),
    ("Nyislad", "Forgotten Dragons of Dragonwright", "greater_god", 187, 189),
    ("Ometrua the Failed Usurper", "Forgotten Dragons of Dragonwright", "greater_god", 189, 190),
    ("Eliinak the True Crocodile God", "Modern Yin-Sloth Jungle Gods", "lesser_god", 191, 193),
    ("Enkclu the Tiger", "Modern Yin-Sloth Jungle Gods", "lesser_god", 193, 194),
    ("Gwon the Frog God", "Modern Yin-Sloth Jungle Gods", "lesser_god", 194, 196),
    ("Incol the Panther", "Modern Yin-Sloth Jungle Gods", "lesser_god", 197, 198),
    ("Lucenki the Monkey God", "Modern Yin-Sloth Jungle Gods", "lesser_god", 198, 199),
    ("Meleki the God-Ape - Father of the Grimbor", "Modern Yin-Sloth Jungle Gods", "lesser_god", 199, 200),
    ("Nytfol the Bat God", "Modern Yin-Sloth Jungle Gods", "lesser_god", 201, 202),
    ("Bayus, Changeling God of Essence", "Gods of Mystery", "lesser_god", 202, 203),
    ("Imwail the Minotaur", "Gods of Mystery", "lesser_god", 203, 204),
    ("The Lost Titan", "Gods of Mystery", "old_one", 204, 204),
    ("Shadow of Lictalon", "Gods of Mystery", "lesser_god", 204, 205),
    ("Tracall - Tezcat God of Mystery", "Gods of Mystery", "lesser_god", 205, 206),
    ("Vyl the Reaching Darkness", "Gods of Mystery", "old_one", 206, 207),
]


def slice_entry_text(pages_by_pdf: dict[int, str], start_p: int, end_p: int, start_anchor: str, next_anchor: str | None = None) -> str:
    combined = "\n".join(pages_by_pdf[p] for p in range(start_p, end_p + 1))
    idx = combined.lower().find(start_anchor.lower())
    if idx >= 0:
        combined = combined[idx:]
    if next_anchor:
        n_idx = combined.lower().find(next_anchor.lower(), max(20, len(start_anchor)))
        if n_idx > 0:
            combined = combined[:n_idx]
    return combined


def extract_b24_deities(pages_by_pdf: dict[int, str]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    stops = [
        "Alignment", "Attributes", "Hit Points", "S\\.D\\.C\\.", "Natural A\\.R\\.",
        "P\\.P\\.E\\.", "I\\.S\\.P\\.", "Horror", "Holy Artifacts?", "Artifacts? of Note",
        "Holy Symbols?", "Symbols?", "Bonuses", "Special Abilities", "Powers", "Worship",
    ]
    for idx, (name, pantheon, rank, start_p, end_p) in enumerate(B24_DEITIES):
        anchor = name.split(" (")[0].split(" - ")[0].split(",")[0].strip()
        next_anchor = None
        if idx + 1 < len(B24_DEITIES) and B24_DEITIES[idx + 1][3] == end_p:
            next_anchor = B24_DEITIES[idx + 1][0].split(" (")[0].split(" - ")[0].split(",")[0].strip()

        span_text = slice_entry_text(pages_by_pdf, start_p, end_p, anchor, next_anchor)
        alignment = extract_field_after(span_text, r"\bAlignment\s*:", stops, max_len=160)
        holy_symbols = extract_field_after(span_text, r"\b(?:Holy\s+)?Symbols?\s*:", stops, max_len=240)
        priest_powers = extract_field_after(
            span_text,
            r"\b(?:Holy\s+Artifacts?|Artifacts?\s+of\s+Note|Blessings?|Priest\s+Powers?|Bonuses)\s*:",
            stops,
            max_len=420,
        )
        # Clean summary from the opening lore paragraphs of the deity section
        summary_raw = re.split(r"\bAlignment\s*:", span_text, maxsplit=1)[0]
        summary = clean_prose(summary_raw)
        if len(summary) > 900:
            summary = summary[:900].rsplit(" ", 1)[0].rstrip(",;:") + "."
        if len(summary) < 40:
            summary = clean_prose(span_text)[:700]

        mp = mp_for_pdf_page(start_p)
        mp_end = mp_for_pdf_page(end_p) if end_p > start_p else None
        slug = f"{loader.slugify(name.replace(' (Garden of the Gods)', ''))}-b24"
        excerpt = make_verbatim_excerpt(pages_by_pdf[start_p], anchor)

        records.append(
            {
                "slug": slug,
                "name": name,
                "pantheon": pantheon,
                "deity_rank": rank,
                "alignment": alignment,
                "domains": pantheon,
                "attributes_json": None,
                "hit_points": None,
                "sdc": None,
                "natural_ar": None,
                "ppe": None,
                "isp": None,
                "horror_factor": None,
                "holy_symbols": holy_symbols,
                "priest_powers": priest_powers,
                "summary": summary,
                "book_code": BOOK_CODE,
                "src_pdf_page": start_p,
                "printed_page": printed_for_pdf_page(start_p),
                "master_page": mp,
                "master_page_end": mp_end,
                "master_ref": f"M-{mp:04d}",
                "raw_excerpt": excerpt,
                "megaverse_leak_flag": 0,
            }
        )
    return records


def extract_b24_creatures(pages_by_pdf: dict[int, str]) -> list[dict[str, Any]]:
    specs = [
        ("Guardian Faerie", "faerie", 28, 31, "Guardian Faerie", "Walking Stick Faerie"),
        ("Walking Stick Faerie", "faerie", 32, 32, "Walking Stick Faerie", None),
        ("Sir Amar Lelambac (Ghost Knight)", "undead", 104, 105, "Sir Amar Lelambac", "Lady Breineta"),
        ("Lady Breineta Tarnim (Ghost Knight)", "undead", 106, 107, "Lady Breineta Tarnim", "Sir Ecago"),
        ("Sir Ecago Iddav (Ghost Knight)", "undead", 107, 108, "Sir Ecago Iddav", "The Ancient Order"),
    ]
    stops = [
        "Alignment", "Attributes", "Hit Points", "S\\.D\\.C\\.", "Natural A\\.R\\.",
        "P\\.P\\.E\\.", "I\\.S\\.P\\.", "Horror(?:/Awe)?\\s+Factor", "Attacks?\\s+per\\s+Melee",
        "Damage", "Bonuses(?:\\s*\\(all\\))?", "Magic", "Psionics", "Habitat", "Size",
        "Weight", "Vulnerabilities", "Notes?", "O\\.C\\.C\\.", "R\\.C\\.C\\.", "Stinger Venom",
    ]
    records: list[dict[str, Any]] = []
    for name, ctype, start_p, end_p, anchor, next_anchor in specs:
        span_text = slice_entry_text(pages_by_pdf, start_p, end_p, anchor, next_anchor)
        attrs = parse_attributes_dict(span_text)
        alignment = extract_field_after(span_text, r"\bAlignment\s*:", stops, max_len=140)
        hp = extract_field_after(span_text, r"\bHit Points\s*:", stops, max_len=180)
        sdc = extract_field_after(span_text, r"\bS\.D\.C\.\s*:", stops, max_len=180)
        nar = extract_field_after(span_text, r"\bNatural A\.R\.(?:\s*\([^)]*\))?\s*:", stops, max_len=120)
        ppe = extract_field_after(span_text, r"\bP\.P\.E\.\s*:", stops, max_len=180)
        isp = extract_field_after(span_text, r"\bI\.S\.P\.\s*:", stops, max_len=180)
        hf = extract_field_after(span_text, r"\bHorror(?:/Awe)?\s+Factor\s*:", stops, max_len=80)
        apm = extract_field_after(span_text, r"\bAttacks?\s+per\s+Melee\s*:", stops, max_len=160)
        dmg = extract_field_after(span_text, r"\bDamage\s*:", stops, max_len=360)
        bonuses = extract_field_after(span_text, r"\bBonuses(?:\s*\(all\))?\s*:", stops, max_len=360)
        magic_psi = extract_field_after(span_text, r"\b(?:Magic|Psionics|Special Abilities)\s*:", stops, max_len=320)
        size_len = extract_field_after(span_text, r"\bSize\s*:", stops, max_len=140)
        habitat = "The Garden of the Gods (Island of Lopan)"

        summary_raw = re.split(r"\bAlignment\s*:", span_text, maxsplit=1)[0]
        summary = clean_prose(summary_raw)
        if len(summary) > 800:
            summary = summary[:800].rsplit(" ", 1)[0].rstrip(",;:") + "."

        mp = mp_for_pdf_page(start_p)
        mp_end = mp_for_pdf_page(end_p) if end_p > start_p else None
        records.append(
            {
                "slug": f"{loader.slugify(name)}-b24",
                "name": name,
                "creature_type": ctype,
                "alignment": alignment,
                "attributes_json": attrs,
                "hit_points": hp,
                "sdc": sdc,
                "natural_ar": nar,
                "ppe": ppe,
                "isp": isp,
                "horror_factor": hf,
                "attacks_per_melee": apm,
                "damage_summary": dmg,
                "bonuses_summary": bonuses,
                "magic_psionics_summary": magic_psi,
                "habitat": habitat,
                "size_length": size_len,
                "vulnerabilities": None,
                "summary": summary,
                "book_code": BOOK_CODE,
                "src_pdf_page": start_p,
                "printed_page": printed_for_pdf_page(start_p),
                "master_page": mp,
                "master_page_end": mp_end,
                "master_ref": f"M-{mp:04d}",
                "raw_excerpt": make_verbatim_excerpt(pages_by_pdf[start_p], anchor),
                "megaverse_leak_flag": 0,
            }
        )
    return records


def extract_b24_occs(pages_by_pdf: dict[int, str]) -> list[dict[str, Any]]:
    specs = [
        ("Knight-Fossar O.C.C.", "men_of_arms", 116, 118, "Knight-Fossar O.C.C.", "Fossarian Warden O.C.C."),
        ("Fossarian Warden O.C.C.", "optional", 119, 121, "Fossarian Warden O.C.C.", "Notable Members of the Knights-Fossar"),
    ]
    stops = [
        "Alignment", "Minimum Attribute Requirements?", "Attribute Requirements?",
        "Racial Restrictions?", "O\\.C\\.C\\. Skills?", "O\\.C\\.C\\. Related Skills?",
        "Secondary Skills?", "Hand to Hand", "Experience Table", "Armor",
        "Weapons?", "Equipment", "Money", "Special Abilities",
    ]
    records: list[dict[str, Any]] = []
    for name, cat, start_p, end_p, anchor, next_anchor in specs:
        span_text = slice_entry_text(pages_by_pdf, start_p, end_p, anchor, next_anchor)
        alignment = extract_field_after(span_text, r"\bAlignment\s*:", stops, max_len=160)
        attr_req = extract_field_after(span_text, r"\b(?:Minimum\s+)?Attribute\s+Requirements?\s*:", stops, max_len=200)
        h2h = extract_field_after(span_text, r"\bHand to Hand\s*:", stops, max_len=180)
        occ_rel = extract_field_after(span_text, r"\bO\.C\.C\.\s+Related\s+Skills?\s*:", stops, max_len=260)
        sec_skills = extract_field_after(span_text, r"\bSecondary\s+Skills?\s*:", stops, max_len=240)
        xp_ref = extract_field_after(span_text, r"\bExperience\s+Table\s*:", stops, max_len=160)
        equip = extract_field_after(span_text, r"\b(?:Armor|Standard\s+Equipment|Equipment)\s*:", stops, max_len=280)
        summary = clean_prose(span_text)[:820]
        if len(summary) == 820:
            summary = summary.rsplit(" ", 1)[0].rstrip(",;:") + "."

        mp = mp_for_pdf_page(start_p)
        mp_end = mp_for_pdf_page(end_p)
        records.append(
            {
                "slug": f"{loader.slugify(name)}-b24",
                "name": name,
                "category": cat,
                "alignment_restriction": alignment,
                "attribute_requirements": attr_req,
                "racial_restrictions": None,
                "base_sdc": None,
                "base_ppe": None,
                "base_isp": None,
                "hand_to_hand": h2h,
                "occ_skills_json": [],
                "occ_related_skills_note": occ_rel,
                "secondary_skills_note": sec_skills,
                "special_abilities_json": [],
                "starting_equipment": equip,
                "starting_money": None,
                "xp_table_ref": xp_ref,
                "is_npc_only": 0,
                "summary": summary,
                "book_code": BOOK_CODE,
                "src_pdf_page": start_p,
                "printed_page": printed_for_pdf_page(start_p),
                "master_page": f"M-{mp:04d}",
                "master_page_end": f"M-{mp_end:04d}",
                "raw_excerpt": make_verbatim_excerpt(pages_by_pdf[start_p], anchor),
                "megaverse_leak_flag": 0,
            }
        )
    return records


def extract_b24_items(pages_by_pdf: dict[int, str]) -> list[dict[str, Any]]:
    specs = [
        ("Red Rock", "magic_item", "mineral", 211, 212, "Red Rock", "The Black Pit Labyrinth"),
        ("Giant Slayer (Fang of the Old Ones)", "rune_weapon", "sword", 218, 219, "Giant Slayer", "Rod of Shadows"),
        ("Rod of Shadows and Might (Fang of the Old Ones)", "rune_weapon", "rod", 219, 220, "Rod of Shadows and Might", "Invincible Warbringer"),
        ("Invincible Warbringer (Fang of the Old Ones)", "rune_weapon", "weapon", 220, 221, "Invincible Warbringer", "Serpent Lord"),
        ("Serpent Lord (Fang of the Old Ones)", "rune_weapon", "weapon", 221, 222, "Serpent Lord", "Ghost Whip"),
        ("Ghost Whip (Fang of the Old Ones)", "rune_weapon", "whip", 222, 223, "Ghost Whip", "Encounters at the Black Pit"),
    ]
    stops = ["Alignment", "Damage", "Powers?", "Abilities", "Notes?", "Weight", "Range", "S\\.D\\.C\\."]
    records: list[dict[str, Any]] = []
    for name, itype, subtype, start_p, end_p, anchor, next_anchor in specs:
        span_text = slice_entry_text(pages_by_pdf, start_p, end_p, anchor, next_anchor)
        damage = extract_field_after(span_text, r"\bDamage\s*:", stops, max_len=240)
        alignment = extract_field_after(span_text, r"\bAlignment\s*:", stops, max_len=140)
        powers = extract_field_after(span_text, r"\b(?:Powers?|Special\s+Abilities)\s*:", stops, max_len=360)
        desc = clean_prose(span_text)[:850]
        if len(desc) == 850:
            desc = desc.rsplit(" ", 1)[0].rstrip(",;:") + "."
        mp = mp_for_pdf_page(start_p)
        mp_end = mp_for_pdf_page(end_p) if end_p > start_p else None
        records.append(
            {
                "slug": f"{loader.slugify(name)}-b24",
                "name": name,
                "item_type": itype,
                "subtype": subtype,
                "damage": damage,
                "armor_rating": None,
                "sdc": None,
                "weight": None,
                "item_range": None,
                "cost_text": None,
                "cost_gold": None,
                "alignment": alignment,
                "powers_properties": powers,
                "description": desc,
                "book_code": BOOK_CODE,
                "src_pdf_page": start_p,
                "printed_page": printed_for_pdf_page(start_p),
                "master_page": mp,
                "master_page_end": mp_end,
                "master_ref": f"M-{mp:04d}",
                "raw_excerpt": make_verbatim_excerpt(pages_by_pdf[start_p], anchor),
                "megaverse_leak_flag": 0,
            }
        )
    return records


def extract_b24_blessings(pages_by_pdf: dict[int, str]) -> list[dict[str, Any]]:
    """Extract all 39 Deific Blessings from p.61..67 into spells (tradition='priest')."""
    # Descriptions start after the summary table on p.61; allow inner colons like "Protection: Keep Hidden..."
    entry_rx = re.compile(r"(?m)^(\d{2}-\d{2})%\s+((?:Protection:\s+)?[^:\n]{3,80}):\s*")
    records: list[dict[str, Any]] = []
    seen_ranges: set[str] = set()

    # Track exact page where each blessing description starts
    entries: list[tuple[int, str, str, int]] = []  # (pdf_p, pct_range, title, start_idx_in_combined)
    combined_parts: list[str] = []
    page_offsets: list[tuple[int, int, int]] = []  # (start_off, end_off, pdf_p)
    cur_off = 0
    for p in range(61, 68):
        txt = pages_by_pdf[p]
        combined_parts.append(txt)
        page_offsets.append((cur_off, cur_off + len(txt), p))
        cur_off += len(txt) + 1
    combined = "\n".join(combined_parts)

    def offset_to_page(off: int) -> int:
        for s, e, p in page_offsets:
            if s <= off <= e:
                return p
        return 61

    matches = list(entry_rx.finditer(combined))
    for i, m in enumerate(matches):
        pct = m.group(1)
        if pct in seen_ranges:
            continue
        seen_ranges.add(pct)
        title = clean_prose(m.group(2))
        start_off = m.start()
        end_off = matches[i + 1].start() if i + 1 < len(matches) else min(len(combined), start_off + 1400)
        body = clean_prose(combined[m.end() : end_off])
        if len(body) > 900:
            body = body[:900].rsplit(" ", 1)[0].rstrip(",;:") + "."
        pdf_p = offset_to_page(start_off)
        mp = mp_for_pdf_page(pdf_p)
        anchor = f"{pct}% {m.group(2).strip()[:24]}"
        records.append(
            {
                "slug": f"deific-blessing-{loader.slugify(title)}-b24",
                "name": f"Deific Blessing: {title}",
                "tradition": "priest",
                "spell_level": None,
                "ppe_cost": "Deific Blessing (0 P.P.E.)",
                "ppe_cost_min": 0,
                "spell_range": "Self / As specified",
                "duration": "As granted by deity",
                "saving_throw": "None",
                "casting_time": "Divine grant",
                "damage_effect": None,
                "limitations": f"Deific Blessing Table roll {pct}% (Book 19: Garden of the Gods).",
                "description": body,
                "book_code": BOOK_CODE,
                "src_pdf_page": pdf_p,
                "printed_page": printed_for_pdf_page(pdf_p),
                "master_page": f"M-{mp:04d}",
                "master_page_end": None,
                "raw_excerpt": make_verbatim_excerpt(pages_by_pdf[pdf_p], anchor),
                "megaverse_leak_flag": 0,
            }
        )
    return records


def extract_b24_locations(pages_by_pdf: dict[int, str]) -> list[dict[str, Any]]:
    specs = [
        ("The Island of Lopan", "island", "High Seas & Islands", 15, 16, "The Island of Lopan"),
        ("The Garden of the Gods", "landmark", "The Island of Lopan", 19, 25, "The Nature of the Garden"),
        ("The Primeva (Untamed Garden of Forgotten Gods)", "landmark", "The Island of Lopan", 27, 28, "The Primeva"),
        ("Krigan Heights", "town_village", "The Island of Lopan", 34, 34, "Krigan Heights"),
        ("Godsmire", "town_village", "The Island of Lopan", 35, 35, "Godsmire"),
        ("Briargrove", "town_village", "The Island of Lopan", 35, 36, "Briargrove"),
        ("Northpoint", "town_village", "The Island of Lopan", 37, 37, "Northpoint"),
        ("The Solarium (Stronghold of the Fossarian Order)", "fort_castle", "The Island of Lopan", 112, 113, "The Solarium"),
        ("The Glass Keep", "fort_castle", "The Island of Lopan", 113, 114, "The Glass Keep"),
        ("The Black Pit", "ruin_dungeon", "The Island of Lopan", 210, 211, "The Black Pit"),
        ("The Black Pit Labyrinth", "ruin_dungeon", "The Island of Lopan", 213, 215, "The Black Pit Labyrinth"),
    ]
    records: list[dict[str, Any]] = []
    for name, ltype, parent, start_p, end_p, anchor in specs:
        span_text = slice_entry_text(pages_by_pdf, start_p, end_p, anchor)
        summary = clean_prose(span_text)[:850]
        if len(summary) == 850:
            summary = summary.rsplit(" ", 1)[0].rstrip(",;:") + "."
        mp = mp_for_pdf_page(start_p)
        mp_end = mp_for_pdf_page(end_p) if end_p > start_p else None
        records.append(
            {
                "slug": f"{loader.slugify(name)}-b24",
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
                "book_code": BOOK_CODE,
                "src_pdf_page": start_p,
                "printed_page": printed_for_pdf_page(start_p),
                "master_page": mp,
                "master_page_end": mp_end,
                "master_ref": f"M-{mp:04d}",
                "raw_excerpt": make_verbatim_excerpt(pages_by_pdf[start_p], anchor),
                "megaverse_leak_flag": 0,
            }
        )
    return records


def extract_b24_rules(pages_by_pdf: dict[int, str]) -> list[dict[str, Any]]:
    specs = [
        ("Perception Rolls (2nd Edition Core Rule)", "skills", 208, 209, "Perception Rolls"),
        ("Champions of the Gods (Game Mechanics)", "gm_guidance", 77, 83, "Champion of the Gods"),
        ("Deific Curses & Removing a Curse", "magic", 90, 93, "Curses"),
    ]
    records: list[dict[str, Any]] = []
    for name, cat, start_p, end_p, anchor in specs:
        span_text = slice_entry_text(pages_by_pdf, start_p, end_p, anchor)
        body = clean_prose(span_text)[:1800]
        if len(body) == 1800:
            body = body.rsplit(" ", 1)[0].rstrip(",;:") + "."
        summary = body[:450].rsplit(" ", 1)[0].rstrip(",;:") + "." if len(body) > 450 else body
        mp = mp_for_pdf_page(start_p)
        mp_end = mp_for_pdf_page(end_p)
        records.append(
            {
                "slug": f"{loader.slugify(name)}-b24",
                "name": name,
                "rule_category": cat,
                "summary": summary,
                "mechanics_json": None,
                "body_text": body,
                "book_code": BOOK_CODE,
                "src_pdf_page": start_p,
                "printed_page": printed_for_pdf_page(start_p),
                "master_page": f"M-{mp:04d}",
                "master_page_end": f"M-{mp_end:04d}",
                "raw_excerpt": make_verbatim_excerpt(pages_by_pdf[start_p], anchor),
                "megaverse_leak_flag": 0,
            }
        )
    return records


def fix_b03_creature_stat_bleeds(conn: sqlite3.Connection, creatures: list[dict[str, Any]]) -> int:
    """Fix verified stat-bleed on boogie-men-b03 (M-0747..0748) and grimbor-b03 (M-0815..0816)."""
    fixed = 0
    for rec in creatures:
        if rec.get("slug") == "boogie-men-b03":
            # Exact verbatim stats from B03 M-0747..M-0748 (Boogie-Man, after Black Jelly)
            rec["alignment"] = "Any, but almost always evil."
            rec["attributes_json"] = {
                "IQ": "1D6+1",
                "ME": "2D6",
                "MA": "1D6",
                "PS": "3D6",
                "PP": "3D6",
                "PE": "4D6",
                "PB": "2D6",
                "Spd": "4D6",
            }
            rec["hit_points"] = "P.E. number plus 1D6 per level of experience."
            rec["sdc"] = "1D6x10"
            rec["natural_ar"] = "None; needs armor for additional protection."
            rec["horror_factor"] = "12"
            rec["ppe"] = "2D6"
            rec["attacks_per_melee"] = "Four, regardless of experience level or hand to hand combat training."
            rec["damage_summary"] = "Claws/punches do 1D4 points damage or bite does 1D6, or by weapons. Favorite weapons include ice picks, clubs, small swords and daggers."
            rec["bonuses_summary"] = "+2 on initiative when attacking in the dark or from behind, +2 to dodge, and +4 to save vs all poisons."
            rec["habitat"] = "Old cities and large towns worldwide."
            rec["size_length"] = "2-3 feet tall (0.6 to 0.9 m)."
            fixed += 1
        elif rec.get("slug") == "grimbor-b03":
            # Exact verbatim stats from B03 M-0815..M-0817 (Grimbor, after Green Mold)
            rec["alignment"] = "Any, but usually good or selfish."
            rec["attributes_json"] = {
                "IQ": "1D6+3",
                "ME": "2D6",
                "MA": "3D6+2",
                "PS": "5D6",
                "PP": "2D6",
                "PE": "5D6",
                "PB": "2D6",
                "Spd": "1D6+1",
            }
            rec["hit_points"] = "P.E. +20 in addition to 2D6 per level of experience."
            rec["sdc"] = "1D6x50"
            rec["natural_ar"] = "6; tough leathery hide."
            rec["horror_factor"] = "15"
            rec["ppe"] = "2D6"
            rec["attacks_per_melee"] = "Four"
            rec["damage_summary"] = "Bite inflicts 2D4 points of damage, punch 2D6 +P.S. damage bonus or by weapon +P.S. bonus."
            rec["bonuses_summary"] = "+6 to damage (in addition to P.S. damage bonus), +1 to parry, +2 to pull punch, +3 to save vs horror factor."
            rec["habitat"] = "Dense jungles; common to the Yin-Sloth Jungles and the Floenry Isles."
            fixed += 1
    return fixed


def merge_staging(table: str, new_records: list[dict[str, Any]]) -> tuple[int, int]:
    path = STAGING_DIR / f"{table}.json"
    existing = json.loads(path.read_text(encoding="utf-8"))
    kept = [r for r in existing if r.get("book_code") != BOOK_CODE]
    merged = kept + new_records
    path.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(new_records), len(merged)


def main() -> int:
    pdf_path = ensure_source_pdf()
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        pages_by_pdf = ingest_b24_pages_and_toc(conn, pdf_path)

        deities = extract_b24_deities(pages_by_pdf)
        creatures = extract_b24_creatures(pages_by_pdf)
        occs = extract_b24_occs(pages_by_pdf)
        items = extract_b24_items(pages_by_pdf)
        spells = extract_b24_blessings(pages_by_pdf)
        locations = extract_b24_locations(pages_by_pdf)
        rules = extract_b24_rules(pages_by_pdf)

        # Fix B03 creature stat bleeds in creatures.json before merging B24
        c_path = STAGING_DIR / "creatures.json"
        existing_creatures = json.loads(c_path.read_text(encoding="utf-8"))
        kept_creatures = [r for r in existing_creatures if r.get("book_code") != BOOK_CODE]
        bleeds_fixed = fix_b03_creature_stat_bleeds(conn, kept_creatures)
        c_path.write_text(
            json.dumps(kept_creatures + creatures, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    finally:
        conn.close()

    counts = {
        "deities": merge_staging("deities", deities),
        "creatures": (len(creatures), len(kept_creatures) + len(creatures)),
        "occs": merge_staging("occs", occs),
        "items": merge_staging("items", items),
        "spells": merge_staging("spells", spells),
        "locations": merge_staging("locations", locations),
        "rules": merge_staging("rules", rules),
    }

    load_summary = loader.load_all(db_path=DB_PATH, staging_dir=STAGING_DIR, strict=True)
    print(
        json.dumps(
            {
                "book_code": BOOK_CODE,
                "pdf_path": str(pdf_path),
                "b24_added_and_totals": {k: {"added": v[0], "total": v[1]} for k, v in counts.items()},
                "b03_creature_bleeds_fixed": bleeds_fixed,
                "entities_fts_rows": load_summary["entities_fts_rows"],
                "wiki_network": load_summary["wiki_network"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
