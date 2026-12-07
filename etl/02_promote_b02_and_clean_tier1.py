"""Apply Migration 004 (re-OCR layers), strip Tier-1 soft hyphens, and project
clean 300-DPI B02 Main Book text onto aligned B01 ClearScan pages.

Preserves original embedded OCR text in book_pages.legacy_raw_text so all
existing M-XXXX anchors and verbatim rules_issues citations remain 100% intact.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
MIGRATION_004 = PROJECT_ROOT / "db" / "migrations" / "004_reocr_layers.up.sql"
CACHE_DIR = PROJECT_ROOT / "data" / "reocr_cache"

TIER1_BOOKS = ("B05", "B20", "B02", "B14", "B16", "B18", "B17")


def word_tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", text.lower())}


def jaccard(a: str, b: str) -> float:
    sa, sb = word_tokens(a), word_tokens(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def strip_soft_hyphens(text: str) -> str:
    # Remove invisible soft hyphens (\xad) and rejoin soft-hyphen line breaks
    cleaned = re.sub(r"\xad\s*\n\s*", "", text)
    cleaned = cleaned.replace("\xad", "")
    return cleaned


def apply_migration_004(con: sqlite3.Connection) -> None:
    cols = {r[1] for r in con.execute("PRAGMA table_info(book_pages)").fetchall()}
    if "legacy_raw_text" not in cols:
        con.executescript(MIGRATION_004.read_text(encoding="utf-8"))
        print("Applied migration 004_reocr_layers.up.sql")
    # Snapshot original raw_text into legacy_raw_text once (immutable)
    cur = con.execute(
        "UPDATE book_pages SET legacy_raw_text = raw_text WHERE legacy_raw_text IS NULL"
    )
    print(f"Snapshotted legacy_raw_text on {cur.rowcount} rows")


def main() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")

    with con:
        apply_migration_004(con)

        # 1. Strip soft hyphens across Tier-1 books (and B02 before projecting onto B01)
        t1_updated = 0
        for bcode in TIER1_BOOKS:
            rows = con.execute(
                "SELECT master_page, legacy_raw_text FROM book_pages "
                "WHERE book_code = ? AND is_divider = 0",
                (bcode,),
            ).fetchall()
            for mp, leg in rows:
                if "\xad" in (leg or ""):
                    cleaned = strip_soft_hyphens(leg)
                    con.execute(
                        """
                        UPDATE book_pages
                        SET reocr_text = ?, raw_text = ?, char_count = ?,
                            reocr_engine = 'soft_hyphen_strip',
                            reocr_confidence = 0.99,
                            reocr_updated_at = ?
                        WHERE master_page = ?
                        """,
                        (cleaned, cleaned, len(cleaned), now_iso, mp),
                    )
                    t1_updated += 1
        print(f"Tier-1 soft-hyphen cleanup updated {t1_updated} pages")

        # 2. Project B02 (300 DPI JBIG2) clean text onto aligned B01 (ClearScan) pages
        b1_rows = con.execute(
            "SELECT src_pdf_page, master_page, legacy_raw_text FROM book_pages "
            "WHERE book_code = 'B01' AND is_divider = 0 ORDER BY src_pdf_page"
        ).fetchall()
        b2_map = {
            r[0]: (r[1], r[2])
            for r in con.execute(
                "SELECT src_pdf_page, master_page, raw_text FROM book_pages "
                "WHERE book_code = 'B02' AND is_divider = 0"
            ).fetchall()
        }

        projected = 0
        fallback_pages: list[dict[str, object]] = []
        ad_pages_skipped = 0

        for src_p, b1_mp, b1_txt in b1_rows:
            # Pages 338..344 of B01 are 2014-2017 Rifts/Robotech catalog ads (not in B02)
            if src_p >= 338:
                ad_pages_skipped += 1
                continue

            # Verified alignment: B02 duplicated printed p.17 on src_pdf_page 18 & 19
            # So B01[1..18] -> B02[p], B01[19..337] -> B02[p+1]
            candidates = [src_p, src_p + 1, src_p - 1]
            best_score = -1.0
            best_b2_p = None
            best_b2_txt = ""
            for cand in candidates:
                if cand in b2_map:
                    _, cand_txt = b2_map[cand]
                    sc = jaccard(b1_txt or "", cand_txt or "")
                    if sc > best_score:
                        best_score = sc
                        best_b2_p = cand
                        best_b2_txt = cand_txt or ""

            b1_len = len((b1_txt or "").strip())
            b2_len = len(best_b2_txt.strip())

            # Project B02 if strong semantic match and B02 is not truncated/blank
            if (
                best_b2_p is not None
                and best_score >= 0.45
                and b2_len >= max(80, int(b1_len * 0.65))
            ):
                cleaned = strip_soft_hyphens(best_b2_txt)
                con.execute(
                    """
                    UPDATE book_pages
                    SET reocr_text = ?, raw_text = ?, char_count = ?,
                        reocr_engine = ?,
                        reocr_confidence = ?,
                        reocr_updated_at = ?
                    WHERE master_page = ?
                    """,
                    (
                        cleaned,
                        cleaned,
                        len(cleaned),
                        f"b02_300dpi_projection(B02_p{best_b2_p})",
                        round(best_score, 3),
                        now_iso,
                        b1_mp,
                    ),
                )
                projected += 1
            elif b1_len >= 120:
                fallback_pages.append({
                    "book_code": "B01",
                    "src_pdf_page": src_p,
                    "master_page": b1_mp,
                    "b1_len": b1_len,
                    "best_b2_p": best_b2_p,
                    "best_b2_len": b2_len,
                    "jaccard": round(best_score, 3),
                })

        # Rebuild book_pages_fts cleanly so FTS matches updated raw_text
        con.execute("INSERT INTO book_pages_fts(book_pages_fts) VALUES('rebuild')")

    con.close()

    fb_path = CACHE_DIR / "b01_fallback_pages.json"
    fb_path.write_text(json.dumps(fallback_pages, indent=2), encoding="utf-8")
    print(
        f"B02->B01 projection complete: projected={projected}/337 content pages, "
        f"fallback_for_reocr={len(fallback_pages)}, ad_pages_skipped={ad_pages_skipped}"
    )
    print(f"Fallback list written to {fb_path}")


if __name__ == "__main__":
    main()
