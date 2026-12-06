"""Ingest the 23 Palladium Fantasy RPG source PDFs and Master Index into SQLite.

Populates:
  - sources (23 books)
  - book_pages (4,426 rows: 23 dividers + 4,403 source pages, M-0035..M-4460)
  - toc_entries (3,801 rows)
  - book_pages_fts (synced via triggers + verified)
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

import pymupdf

PROJECT_ROOT = Path(__file__).resolve().parent.parent
COMPENDIUM_ROOT = Path(
    os.environ.get(
        "PFRPG_COMPENDIUM_ROOT",
        str(PROJECT_ROOT.parent / "palladium-fantasy-compendium"),
    )
)
SOURCES_DIR = COMPENDIUM_ROOT / "sources"
MASTER_INDEX_PATH = (
    COMPENDIUM_ROOT / "output" / "Palladium_Fantasy_RPG_Master_Index.json"
)
MIGRATIONS_DIR = PROJECT_ROOT / "db" / "migrations"
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"

CORE_BOOK_CODES = {"B01", "B02", "B03", "B04"}

# Megaverse leakage patterns (non-Fantasy Palladium product/system spillover).
# Case-sensitive where generic English words ("rifts", "coalition") appear in
# Palladium Fantasy prose; case-insensitive for unambiguous proper nouns.
MEGAVERSE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Rifts", re.compile(r"\b(?:Rifts|RIFTS)\b")),
    ("M.D.C.", re.compile(r"\bM\.D\.C\.?\b|\bMDC\b|Mega-Damage", re.IGNORECASE)),
    ("Megaverse", re.compile(r"\bMegaverse\b", re.IGNORECASE)),
    ("Coalition", re.compile(r"\bCoalition(?:\s+(?:States|Army|Military|War|SAMAS))?\b")),
    ("Splugorth", re.compile(r"\bSplugorth\b", re.IGNORECASE)),
    ("Nightbane", re.compile(r"\bNightbane\b", re.IGNORECASE)),
    ("Robotech", re.compile(r"\bRobotech\b", re.IGNORECASE)),
    (
        "TMNT",
        re.compile(r"\bTMNT\b|Teenage\s+Mutant\s+Ninja\s+Turtles", re.IGNORECASE),
    ),
    ("Heroes Unlimited", re.compile(r"\bHeroes\s+Unlimited\b", re.IGNORECASE)),
]

# Known mis-scanned non-Fantasy pages in source PDFs that omit the product title
# verbatim on one of the pages (B16 Mount Nimro p.5-6 contain Nightbane: Survival
# in the Nightlands Quick Find TOC).
KNOWN_SOURCE_LEAK_PAGES: dict[tuple[str, int], str] = {
    ("B16", 5): "Nightbane/Nightlands (mis-scanned source PDF p.5 Quick Find TOC)",
    ("B16", 6): "Nightbane/Nightlands (mis-scanned source PDF p.6 Quick Find TOC)",
}


def normalize_edition(edition_label: str) -> str:
    """Map Master Index edition strings to canonical CHECK-constrained values."""
    lower = edition_label.lower()
    if "2nd edition" in lower:
        return "2e"
    if "1st/revised" in lower or "revised" in lower:
        return "1e_revised"
    if "1st edition" in lower:
        return "1e"
    raise ValueError(f"Unrecognized edition label: {edition_label!r}")


def detect_megaverse_leaks(
    text: str,
    book_code: str | None = None,
    src_pdf_page: int | None = None,
) -> tuple[int, str | None]:
    """Return (flag, comma_joined_terms) for Megaverse/Rifts spillover hits."""
    hits: list[str] = []
    for label, pattern in MEGAVERSE_PATTERNS:
        if pattern.search(text):
            hits.append(label)
    if book_code is not None and src_pdf_page is not None:
        known = KNOWN_SOURCE_LEAK_PAGES.get((book_code, src_pdf_page))
        if known and known not in hits:
            hits.append(known)
    if hits:
        return 1, ", ".join(hits)
    return 0, None


def init_database(db_path: Path) -> sqlite3.Connection:
    """Recreate the SQLite database from migrations 001..003.up.sql."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(f"{db_path}{suffix}")
        if candidate.exists():
            candidate.unlink()

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")

    up_migrations = sorted(MIGRATIONS_DIR.glob("*.up.sql"))
    if len(up_migrations) != 3:
        raise RuntimeError(
            f"Expected 3 up migrations in {MIGRATIONS_DIR}, found {len(up_migrations)}"
        )
    for mig_path in up_migrations:
        conn.executescript(mig_path.read_text(encoding="utf-8"))
        # executescript resets PRAGMA foreign_keys in some edge cases; re-assert
        conn.execute("PRAGMA foreign_keys = ON;")

    return conn


def ingest(db_path: Path = DB_PATH) -> dict[str, Any]:
    """Ingest all 23 books, 4,426 master pages, and 3,801 TOC entries."""
    t0 = time.perf_counter()
    if not MASTER_INDEX_PATH.exists():
        raise FileNotFoundError(f"Master Index not found: {MASTER_INDEX_PATH}")

    master_index: dict[str, Any] = json.loads(
        MASTER_INDEX_PATH.read_text(encoding="utf-8")
    )
    books: list[dict[str, Any]] = master_index["books"]
    conn = init_database(db_path)

    total_pages = 0
    total_dividers = 0
    total_toc = 0
    total_leaks = 0
    leaks_by_book: dict[str, int] = {}

    try:
        with conn:
            for book in books:
                code: str = book["code"]
                edition_label: str = book["edition"]
                edition = normalize_edition(edition_label)
                page_offset: int = int(book["offset"])
                divider_mp: int = int(book["divider_master_page"])
                start_mp: int = int(book["content_start_master_page"])
                end_mp: int = int(book["end_master_page"])
                page_count: int = int(book["page_count"])
                filename: str = book["filename"]
                pdf_path = SOURCES_DIR / filename

                if not pdf_path.exists():
                    raise FileNotFoundError(f"Missing source PDF for {code}: {pdf_path}")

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
                        code,
                        book["part"],
                        book["title"],
                        book["short_title"],
                        edition,
                        edition_label,
                        filename,
                        book.get("notes"),
                        page_count,
                        page_offset,
                        float(book["text_coverage_pct"]),
                        divider_mp,
                        start_mp,
                        end_mp,
                        1 if code in CORE_BOOK_CODES else 0,
                    ),
                )

                # Insert the book's divider page row (M-XXXX)
                divider_text = (
                    f"{code} — {book['title']} ({edition_label}) | "
                    f"{book['part']} | Pages: {page_count}"
                )
                conn.execute(
                    """
                    INSERT INTO book_pages (
                        master_page, master_ref, book_code, src_pdf_page, printed_page,
                        is_divider, char_count, raw_text, megaverse_leak_flag,
                        megaverse_leak_terms
                    ) VALUES (?, ?, ?, NULL, NULL, 1, ?, ?, 0, NULL)
                    """,
                    (
                        divider_mp,
                        f"M-{divider_mp:04d}",
                        code,
                        len(divider_text),
                        divider_text,
                    ),
                )
                total_dividers += 1

                # Extract verbatim text for every PDF page
                page_rows: list[tuple[Any, ...]] = []
                book_leaks = 0
                with pymupdf.open(str(pdf_path)) as doc:
                    if len(doc) != page_count:
                        raise ValueError(
                            f"{code} page count mismatch: PDF has {len(doc)}, "
                            f"Master Index says {page_count}"
                        )
                    for idx_zero, page in enumerate(doc):
                        src_pdf_page = idx_zero + 1
                        master_page = start_mp + idx_zero
                        if master_page > end_mp:
                            raise ValueError(
                                f"{code} master_page {master_page} exceeds end {end_mp}"
                            )
                        computed_printed = src_pdf_page - page_offset
                        printed_page: int | None = (
                            computed_printed if computed_printed >= 1 else None
                        )
                        raw_text = page.get_text("text") or ""
                        leak_flag, leak_terms = detect_megaverse_leaks(
                            raw_text, book_code=code, src_pdf_page=src_pdf_page
                        )
                        if leak_flag:
                            book_leaks += 1
                            total_leaks += 1
                        page_rows.append(
                            (
                                master_page,
                                f"M-{master_page:04d}",
                                code,
                                src_pdf_page,
                                printed_page,
                                0,
                                len(raw_text),
                                raw_text,
                                leak_flag,
                                leak_terms,
                            )
                        )
                        total_pages += 1

                conn.executemany(
                    """
                    INSERT INTO book_pages (
                        master_page, master_ref, book_code, src_pdf_page, printed_page,
                        is_divider, char_count, raw_text, megaverse_leak_flag,
                        megaverse_leak_terms
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    page_rows,
                )
                leaks_by_book[code] = book_leaks

                # Insert TOC entries for this book
                toc_rows: list[tuple[Any, ...]] = []
                for sort_order, entry in enumerate(book.get("toc", [])):
                    toc_rows.append(
                        (
                            code,
                            int(entry["master_page"]),
                            str(entry["title"]),
                            int(entry["level"]),
                            int(entry["src_pdf_page"]),
                            int(entry["printed_page"])
                            if entry.get("printed_page") is not None
                            else None,
                            sort_order,
                        )
                    )
                    total_toc += 1

                conn.executemany(
                    """
                    INSERT INTO toc_entries (
                        book_code, master_page, title, level,
                        src_pdf_page, printed_page, sort_order
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    toc_rows,
                )

        # Optimize FTS5 index and verify integrity
        conn.execute("INSERT INTO book_pages_fts(book_pages_fts) VALUES('optimize');")
        conn.execute(
            "INSERT INTO book_pages_fts(book_pages_fts) VALUES('integrity-check');"
        )
        fk_errors = conn.execute("PRAGMA foreign_key_check;").fetchall()
        if fk_errors:
            raise RuntimeError(f"Foreign key check failed: {fk_errors[:5]}")

        sources_cnt = conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
        pages_cnt = conn.execute("SELECT COUNT(*) FROM book_pages").fetchone()[0]
        toc_cnt = conn.execute("SELECT COUNT(*) FROM toc_entries").fetchone()[0]
        fts_cnt = conn.execute("SELECT COUNT(*) FROM book_pages_fts").fetchone()[0]
        elapsed = round(time.perf_counter() - t0, 2)

        return {
            "db_path": str(db_path),
            "sources": sources_cnt,
            "book_pages": pages_cnt,
            "source_pdf_pages": total_pages,
            "dividers": total_dividers,
            "toc_entries": toc_cnt,
            "book_pages_fts": fts_cnt,
            "megaverse_leak_pages": total_leaks,
            "leaks_by_book": leaks_by_book,
            "elapsed_sec": elapsed,
        }
    finally:
        conn.close()


if __name__ == "__main__":
    stats = ingest()
    print(json.dumps(stats, indent=2))
    assert stats["sources"] == 23, f"Expected 23 sources, got {stats['sources']}"
    assert stats["book_pages"] == 4426, f"Expected 4426 pages, got {stats['book_pages']}"
    assert stats["toc_entries"] == 3801, f"Expected 3801 toc, got {stats['toc_entries']}"
    assert stats["book_pages_fts"] == 4426, (
        f"Expected 4426 FTS rows, got {stats['book_pages_fts']}"
    )
    sys.exit(0)
