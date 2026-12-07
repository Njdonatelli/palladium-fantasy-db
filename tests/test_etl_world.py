"""Verification tests for etl-world staging outputs.

Validates:
  1. Record count targets (creatures >= 250, deities >= 50, items >= 200, locations >= 150).
  2. Strict zero-hallucination provenance against data/palladium_fantasy.db:
     book_code, src_pdf_page, printed_page, master_page, master_ref (M-XXXX),
     and verbatim raw_excerpt substring match in book_pages.raw_text.
  3. Schema CHECK enum & numeric bounds compliance + unique slugs.
  4. Megaverse leakage quarantine logging in discovered_issues_world.json.
  5. Strict dry-run load via etl.load_staging_to_sqlite.load_table_staging into a
     temporary SQLite copy (does not mutate production DB).
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from etl.load_staging_to_sqlite import (  # noqa: E402
    ENUM_DEFAULTS,
    FOREIGN_QUARANTINE_PAGES,
    load_page_lookup,
    load_table_staging,
)

DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
STAGING_DIR = PROJECT_ROOT / "data" / "staging"

WORLD_TARGETS: dict[str, int] = {
    "creatures": 250,
    "deities": 50,
    "items": 200,
    "locations": 150,
}


class TestEtlWorld(unittest.TestCase):
    """Comprehensive zero-hallucination and schema compliance tests for etl-world."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.conn = sqlite3.connect(str(DB_PATH))
        cls.pages: dict[int, dict[str, Any]] = {}
        for row in cls.conn.execute(
            """
            SELECT master_page, master_ref, book_code, src_pdf_page, printed_page,
                   raw_text, megaverse_leak_flag
            FROM book_pages
            WHERE is_divider = 0
            """
        ):
            cls.pages[int(row[0])] = {
                "master_ref": str(row[1]),
                "book_code": str(row[2]),
                "src_pdf_page": row[3],
                "printed_page": row[4],
                "raw_text": str(row[5] or ""),
                "megaverse_leak_flag": int(row[6]),
            }

        cls.datasets: dict[str, list[dict[str, Any]]] = {}
        for table in WORLD_TARGETS:
            path = STAGING_DIR / f"{table}.json"
            assert path.exists(), f"Missing staging file: {path}"
            cls.datasets[table] = json.loads(path.read_text(encoding="utf-8"))

        issues_path = STAGING_DIR / "discovered_issues_world.json"
        assert issues_path.exists(), f"Missing issues file: {issues_path}"
        cls.issues = json.loads(issues_path.read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.conn.close()

    def test_minimum_record_counts(self) -> None:
        for table, minimum in WORLD_TARGETS.items():
            count = len(self.datasets[table])
            self.assertGreaterEqual(
                count,
                minimum,
                f"{table} count {count} is below target {minimum}",
            )

    def test_strict_provenance_and_verbatim_excerpts(self) -> None:
        for table, records in self.datasets.items():
            seen_slugs: set[str] = set()
            for idx, rec in enumerate(records):
                self.assertTrue(rec.get("name"), f"{table}[{idx}] missing name")
                slug = rec.get("slug")
                self.assertTrue(slug, f"{table}[{idx}] missing slug")
                self.assertNotIn(slug, seen_slugs, f"{table} duplicate slug: {slug}")
                seen_slugs.add(slug)

                mp = rec.get("master_page")
                self.assertIn(mp, self.pages, f"{table}[{idx}] invalid master_page={mp}")
                bp = self.pages[mp]

                self.assertEqual(rec.get("master_ref"), bp["master_ref"])
                self.assertEqual(rec.get("book_code"), bp["book_code"])
                self.assertEqual(rec.get("src_pdf_page"), bp["src_pdf_page"])
                self.assertEqual(rec.get("printed_page"), bp["printed_page"])

                excerpt = str(rec.get("raw_excerpt") or "")
                self.assertGreater(len(excerpt.strip()), 10, f"{table}[{idx}] empty raw_excerpt")
                self.assertIn(
                    excerpt,
                    bp["raw_text"],
                    f"{table}[{idx}] ({rec['name']}) raw_excerpt is NOT verbatim in M-{mp:04d}",
                )

                leak = rec.get("megaverse_leak_flag")
                self.assertIn(leak, (0, 1))
                if (
                    bp["src_pdf_page"] is not None
                    and (bp["book_code"], int(bp["src_pdf_page"])) in FOREIGN_QUARANTINE_PAGES
                ):
                    self.assertEqual(
                        leak,
                        1,
                        f"{table}[{idx}] ({rec['name']}) missed foreign quarantine page megaverse_leak_flag=1",
                    )

    def test_enum_and_numeric_constraints(self) -> None:
        enum_cols = {
            "creatures": "creature_type",
            "deities": "deity_rank",
            "items": "item_type",
            "locations": "location_type",
        }
        for table, col in enum_cols.items():
            allowed, _ = ENUM_DEFAULTS[(table, col)]
            for idx, rec in enumerate(self.datasets[table]):
                val = rec.get(col)
                self.assertIn(
                    val,
                    allowed,
                    f"{table}[{idx}] ({rec['name']}) invalid {col}={val!r}",
                )

        for idx, rec in enumerate(self.datasets["items"]):
            ar = rec.get("armor_rating")
            if ar is not None:
                self.assertTrue(0 <= ar <= 25, f"items[{idx}] armor_rating out of range: {ar}")
            cost = rec.get("cost_gold")
            if cost is not None:
                self.assertGreaterEqual(cost, 0, f"items[{idx}] negative cost_gold: {cost}")

    def test_discovered_issues_world_logged(self) -> None:
        self.assertIsInstance(self.issues, list)
        self.assertGreater(len(self.issues), 0, "Expected Megaverse leak issues to be logged")
        for idx, iss in enumerate(self.issues):
            self.assertIn(iss.get("entity_type"), WORLD_TARGETS)
            self.assertIn(iss.get("master_page"), self.pages)
            self.assertTrue(iss.get("raw_excerpt"), f"issue[{idx}] missing raw_excerpt")

    def test_adversarial_regression_exclusions(self) -> None:
        item_slugs = {rec["slug"] for rec in self.datasets["items"]}
        for forbidden in (
            "manifestations-or-avatars-b04",
            "telephone-number-b04",
            "notable-drugs-note-b14",
            "studded-leather-and-b01",
        ):
            self.assertNotIn(forbidden, item_slugs)

        loc_slugs = {rec["slug"] for rec in self.datasets["locations"]}
        for forbidden in (
            "laws-of-the-valley-b12",
            "crystal-magic-the-valley-b12",
            "places-concerning-mount-nimrod-b16",
        ):
            self.assertNotIn(forbidden, loc_slugs)

        od_records = [r for r in self.datasets["deities"] if r["name"].startswith("Od ")]
        self.assertEqual(len(od_records), 1)
        self.assertEqual(od_records[0]["master_page"], 1137)
        self.assertIn("Od'Eanwll Brggson", od_records[0]["raw_excerpt"])

    def test_strict_sqlite_staging_load_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_db = Path(tmpdir) / "test_world.db"
            shutil.copy2(DB_PATH, tmp_db)
            conn = sqlite3.connect(str(tmp_db))
            conn.execute("PRAGMA foreign_keys = ON;")
            try:
                page_lookup = load_page_lookup(conn)
                with conn:
                    for table in WORLD_TARGETS:
                        res = load_table_staging(
                            conn,
                            table,
                            STAGING_DIR / f"{table}.json",
                            page_lookup,
                            strict=True,
                        )
                        self.assertEqual(res["skipped"], 0)
                        self.assertEqual(res["loaded"], len(self.datasets[table]))
                fk_errors = conn.execute("PRAGMA foreign_key_check;").fetchall()
                self.assertEqual(fk_errors, [])
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
