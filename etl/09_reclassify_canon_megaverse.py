"""Reclassify canon Palladium Fantasy entities that carry parenthetical Rifts/Megaverse conversion notes.

Why this exists:
  - book_pages.megaverse_leak_flag marks EVERY source page that mentions Rifts, M.D.C.,
    Megaverse, Nightbane, Robotech, etc. (403 pages), including canon Palladium Fantasy
    books like B04 (Dragons & Gods, where almost every deity carries an M.D.C. conversion
    note) and B01 (Main Book 2e: Palladin, Wizard, Warlock, How Magic Works, etc.).
  - Previously, entity extractors and load_staging_to_sqlite.py blindly inherited
    book_pages.megaverse_leak_flag onto all 204 canon entities on those pages, hiding 65 of
    68 deities and core O.C.C.s whenever the UI's "Leaks Quarantined" toggle was ON.
  - This script separates genuine foreign/non-Palladium-Fantasy leaks (e.g., B16 p.5-6
    Nightbane TOC mis-scans, Robotech/Rifts catalog ads) from canon Palladium Fantasy
    entries across ALL 10 entity tables, updating both data/staging/*.json and SQLite
    while leaving book_pages.megaverse_leak_flag completely intact.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
STAGING_DIR = PROJECT_ROOT / "data" / "staging"

sys.path.insert(0, str(PROJECT_ROOT / "etl"))
from load_staging_to_sqlite import (  # noqa: E402
    FOREIGN_QUARANTINE_PAGES,
    TABLE_COLUMNS,
    parse_master_page,
)

# Entity names that would indicate a genuinely non-Palladium-Fantasy entity (never un-quarantine)
FOREIGN_ENTITY_NAME_RE = re.compile(
    r"\b(?:Nightbane|Nightlands|Coalition\s+States|Glitter\s+Boy|SAMAS|Juicer|"
    r"Crazy\s+O\.C\.C\.|Robotech|Zentraedi|Veritech|TMNT|Teenage\s+Mutant|"
    r"Heroes\s+Unlimited|Phase\s+World|Splicers|Rifts\s+Order\s+Form|Check\s+List)\b",
    re.IGNORECASE,
)


def is_genuine_foreign_entity(
    name: str,
    book_code: str,
    src_pdf_page: int | None,
) -> bool:
    """Return True ONLY if an entity is genuinely foreign / non-Palladium-Fantasy."""
    if src_pdf_page is not None and (book_code, int(src_pdf_page)) in FOREIGN_QUARANTINE_PAGES:
        return True
    if FOREIGN_ENTITY_NAME_RE.search(name):
        return True
    return False


def reclassify(
    db_path: Path = DB_PATH,
    staging_dir: Path = STAGING_DIR,
    apply: bool = False,
) -> dict[str, Any]:
    """Audit and optionally reclassify megaverse_leak_flag across all 10 entity tables."""
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        page_meta: dict[int, tuple[str, int | None, int]] = {
            int(r[0]): (str(r[1]), r[2], int(r[3]))
            for r in conn.execute(
                "SELECT master_page, book_code, src_pdf_page, megaverse_leak_flag FROM book_pages"
            )
        }

        report: dict[str, Any] = {
            "apply": apply,
            "tables": {},
            "total_unquarantined": 0,
            "total_kept_quarantined": 0,
            "book_pages_flagged_preserved": sum(1 for _, _, fl in page_meta.values() if fl == 1),
        }

        for table in TABLE_COLUMNS:
            staging_path = staging_dir / f"{table}.json"
            if not staging_path.exists():
                continue
            records = json.loads(staging_path.read_text(encoding="utf-8"))
            if not isinstance(records, list):
                continue

            before_flagged = 0
            unquarantined = 0
            kept_quarantined = 0
            changed = False

            for rec in records:
                old_flag = int(bool(rec.get("megaverse_leak_flag", 0)))
                if old_flag:
                    before_flagged += 1
                mp = parse_master_page(rec.get("master_page"))
                bp_book, bp_src, _ = page_meta.get(mp or -1, ("", None, 0))
                new_flag = 1 if is_genuine_foreign_entity(str(rec.get("name") or ""), bp_book, bp_src) else 0
                if old_flag == 1 and new_flag == 0:
                    unquarantined += 1
                    changed = True
                elif new_flag == 1:
                    kept_quarantined += 1
                if apply and old_flag != new_flag:
                    rec["megaverse_leak_flag"] = new_flag

            if apply and changed:
                staging_path.write_text(
                    json.dumps(records, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )

            if apply:
                # Sync SQLite directly to match staging classification
                rows = conn.execute(
                    f"""
                    SELECT e.id, e.name, bp.book_code, bp.src_pdf_page, e.megaverse_leak_flag
                    FROM {table} e
                    JOIN book_pages bp ON bp.master_page = e.master_page
                    """
                ).fetchall()
                updates: list[tuple[int, int]] = []
                for row_id, name, bk, src_p, cur_fl in rows:
                    target_fl = 1 if is_genuine_foreign_entity(str(name), str(bk), src_p) else 0
                    if int(cur_fl) != target_fl:
                        updates.append((target_fl, int(row_id)))
                if updates:
                    with conn:
                        conn.executemany(
                            f"UPDATE {table} SET megaverse_leak_flag = ? WHERE id = ?",
                            updates,
                        )

            report["tables"][table] = {
                "before_flagged": before_flagged,
                "unquarantined": unquarantined,
                "after_flagged": kept_quarantined,
            }
            report["total_unquarantined"] += unquarantined
            report["total_kept_quarantined"] += kept_quarantined

        return report
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Reclassify canon Palladium Fantasy entities with parenthetical Rifts/Megaverse notes."
    )
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--staging-dir", type=Path, default=STAGING_DIR)
    parser.add_argument("--apply", action="store_true", help="Apply updates to staging JSONs and SQLite")
    args = parser.parse_args()
    summary = reclassify(db_path=args.db, staging_dir=args.staging_dir, apply=args.apply)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
