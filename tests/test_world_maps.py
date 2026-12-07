"""Verification tests for complete 27-book ingestion and Layer 5 World Cartographic Atlas."""

from __future__ import annotations

import json
import re
import sqlite3
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
SCHEMA_SQL = PROJECT_ROOT / "db" / "schema.sql"
WORLD_MAPS_PUBLIC = PROJECT_ROOT / "web" / "public" / "data" / "world_maps.json"


class TestAllBooksAndWorldAtlas(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.conn = sqlite3.connect(str(DB_PATH))
        cls.conn.execute("PRAGMA foreign_keys = ON;")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.conn.close()

    def test_all_27_books_ingested_and_gaps_closed(self) -> None:
        sources = self.conn.execute(
            "SELECT book_code, page_count FROM sources ORDER BY book_code"
        ).fetchall()
        self.assertEqual(len(sources), 27)
        codes = [r[0] for r in sources]
        self.assertEqual(codes[0], "B01")
        self.assertEqual(codes[-1], "B27")

        # Verify every book has 100% of its pages indexed
        for bc, expected_pages in sources:
            actual = self.conn.execute(
                "SELECT COUNT(*) FROM book_pages WHERE book_code = ? AND is_divider = 0",
                (bc,),
            ).fetchone()[0]
            self.assertEqual(actual, expected_pages, f"{bc} page count mismatch")

        # Verify zero personal buyer order-watermark leaks in raw_text
        wm = self.conn.execute(
            "SELECT COUNT(*) FROM book_pages WHERE raw_text LIKE '%(Order #%'"
        ).fetchone()[0]
        self.assertEqual(wm, 0)

        # Verify B10, B11, B25, B26, B27 all have verified structured entities
        entity_tables = ("occs", "races", "creatures", "spells", "psionics", "skills", "items", "deities", "locations", "rules")
        for bc, min_ent in (("B10", 10), ("B11", 8), ("B25", 100), ("B26", 3), ("B27", 5)):
            total = sum(
                self.conn.execute(
                    f"SELECT COUNT(*) FROM {tbl} e JOIN book_pages bp ON bp.master_page = e.master_page WHERE bp.book_code = ?",
                    (bc,),
                ).fetchone()[0]
                for tbl in entity_tables
            )
            self.assertGreaterEqual(total, min_ent, f"{bc} expected >= {min_ent} entities, got {total}")

    def test_new_book_excerpts_are_verbatim_substrings(self) -> None:
        entity_tables = ("occs", "races", "creatures", "spells", "items", "deities", "locations", "rules")
        checked = 0
        for tbl in entity_tables:
            rows = self.conn.execute(
                f"""
                SELECT e.slug, e.raw_excerpt, bp.raw_text, bp.master_ref
                FROM {tbl} e
                JOIN book_pages bp ON bp.master_page = e.master_page
                WHERE bp.book_code IN ('B10', 'B11', 'B25', 'B26', 'B27')
                """
            ).fetchall()
            for slug, excerpt, page_text, mref in rows:
                checked += 1
                self.assertIn(
                    excerpt,
                    page_text,
                    f"{tbl}.{slug} raw_excerpt not verbatim on {mref}",
                )
        self.assertGreaterEqual(checked, 170)

    def test_world_regions_and_maps_integrity(self) -> None:
        regions = self.conn.execute(
            "SELECT slug, min_x_mi, min_y_mi, max_x_mi, max_y_mi, center_x_mi, center_y_mi, polygon_json FROM world_regions"
        ).fetchall()
        self.assertEqual(len(regions), 23)
        for slug, x0, y0, x1, y1, cx, cy, poly_json in regions:
            self.assertGreaterEqual(x1, x0, f"Region {slug} invalid X bounds")
            self.assertGreaterEqual(y1, y0, f"Region {slug} invalid Y bounds")
            self.assertTrue(x0 <= cx <= x1 and y0 <= cy <= y1, f"Region {slug} center outside bounds")
            poly = json.loads(poly_json)
            self.assertIsInstance(poly, list)
            self.assertGreaterEqual(len(poly), 2)

        maps = self.conn.execute(
            """
            SELECT slug, book_code, master_page, scale_tier, region_slug,
                   min_x_mi, min_y_mi, max_x_mi, max_y_mi, center_x_mi, center_y_mi, quad_code,
                   printed_scale_text, printed_page
            FROM world_maps
            """
        ).fetchall()
        self.assertGreaterEqual(len(maps), 290)
        books_covered = {m[1] for m in maps}
        self.assertGreaterEqual(len(books_covered), 24)
        # Ensure previously missed books/maps are present (B16 Mount Nimro, B25 back cover, B26 east half, B13 world map, B18 Library)
        mps = {m[2] for m in maps}
        for required_mp in (739, 1797, 2518, 3075, 3270, 3476, 3588, 4890, 4905):
            self.assertIn(required_mp, mps, f"Verified map M-{required_mp:04d} missing from world_maps")
        self.assertIn("B16", books_covered, "Book 10: Mount Nimro (B16) must have its Invasion Targets map")

        # Ensure known TOC/prose false positives are NOT in world_maps
        for bad_mp in (388, 2850, 4012, 4205, 4698):
            self.assertNotIn(bad_mp, mps, f"False positive TOC M-{bad_mp:04d} leaked into world_maps")

        # Validate PCRS-1 quad codes, geometry, and clean scale text (no swallowed trailing page numbers)
        quad_rx = re.compile(r"^(?:Q-WORLD|Q-PLANAR|Q-[NS]\d{2}-[EW]\d{2})$")
        for slug, bc, mp, tier, reg, x0, y0, x1, y1, cx, cy, quad, scale_txt, pr_p in maps:
            self.assertRegex(quad, quad_rx, f"{slug} invalid quad_code {quad!r}")
            self.assertGreaterEqual(x1, x0)
            self.assertGreaterEqual(y1, y0)
            self.assertTrue(x0 <= cx <= x1 and y0 <= cy <= y1)
            if scale_txt and "0 200 400 600" in scale_txt:
                self.assertFalse(
                    scale_txt.endswith(f" {pr_p}"),
                    f"{slug} printed_scale_text swallowed printed page {pr_p}: {scale_txt!r}",
                )
            if tier == "extradimensional":
                self.assertEqual(quad, "Q-PLANAR")
                self.assertEqual(reg, "extradimensional-realms")

        # Canonical geography sanity checks
        ice = self.conn.execute(
            "SELECT center_y_mi FROM world_regions WHERE slug = 'great-ice-shelf'"
        ).fetchone()[0]
        biz = self.conn.execute(
            "SELECT center_y_mi FROM world_regions WHERE slug = 'bizantium'"
        ).fetchone()[0]
        self.assertGreater(ice - biz, 650, "Great Ice Shelf must lie ~800 mi north of Bizantium (B25 p.78)")

        we = self.conn.execute(
            "SELECT max_x_mi - min_x_mi FROM world_regions WHERE slug = 'western-empire'"
        ).fetchone()[0]
        self.assertTrue(1050 <= we <= 1350, f"Western Empire E-W width should be ~1,200 mi (B14 p.12), got {we}")

        # Verify static export matches live DB count
        self.assertTrue(WORLD_MAPS_PUBLIC.exists())
        pub = json.loads(WORLD_MAPS_PUBLIC.read_text(encoding="utf-8"))
        self.assertEqual(pub["summary"]["maps_total"], len(maps))
        self.assertEqual(pub["summary"]["regions_total"], len(regions))

    def test_world_maps_schema_checks_reject_invalid_geometry(self) -> None:
        mem = sqlite3.connect(":memory:")
        try:
            mem.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))
            mem.execute("PRAGMA foreign_keys = ON;")
            # Reject inverted bbox in world_regions
            with self.assertRaises(sqlite3.IntegrityError):
                mem.execute(
                    """
                    INSERT INTO world_regions (
                        slug, name, region_kind, min_x_mi, min_y_mi, max_x_mi, max_y_mi,
                        center_x_mi, center_y_mi, biome, summary, polygon_json, color_hex
                    ) VALUES ('bad', 'Bad', 'wilderness', 100, 0, -100, 100, 0, 50, 'x', 'y', '[]', '#112233')
                    """
                )
            # Reject center outside bbox
            with self.assertRaises(sqlite3.IntegrityError):
                mem.execute(
                    """
                    INSERT INTO world_regions (
                        slug, name, region_kind, min_x_mi, min_y_mi, max_x_mi, max_y_mi,
                        center_x_mi, center_y_mi, biome, summary, polygon_json, color_hex
                    ) VALUES ('bad2', 'Bad2', 'wilderness', 0, 0, 100, 100, 150, 50, 'x', 'y', '[]', '#112233')
                    """
                )
        finally:
            mem.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
