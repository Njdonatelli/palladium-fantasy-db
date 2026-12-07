"""Database integrity, migration reversibility, and FTS5 test suite."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
SCHEMA_SQL = PROJECT_ROOT / "db" / "schema.sql"
MIGRATIONS_DIR = PROJECT_ROOT / "db" / "migrations"
SCHEMA_ANALYSIS_JSON = PROJECT_ROOT / "docs" / "schema_analysis.json"
INDEX_ANALYSIS_JSON = PROJECT_ROOT / "docs" / "index_analysis.json"
SCHEMA_ERD_MD = PROJECT_ROOT / "docs" / "SCHEMA_ERD.md"


class TestMigrationsAndConstraints(unittest.TestCase):
    """Verify reversible migrations 001..003 and SQLite FK/CHECK enforcement."""

    def test_up_down_up_matches_schema_sql(self) -> None:
        ups = sorted(MIGRATIONS_DIR.glob("*.up.sql"))
        downs = sorted(MIGRATIONS_DIR.glob("*.down.sql"), reverse=True)
        self.assertEqual(len(ups), 6)
        self.assertEqual(len(downs), 6)

        conn = sqlite3.connect(":memory:")
        try:
            for up in ups:
                conn.executescript(up.read_text(encoding="utf-8"))
            tables_up1 = sorted(
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' "
                    "AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '%_fts_%'"
                )
            )
            self.assertEqual(len(tables_up1), 28)

            for down in downs:
                conn.executescript(down.read_text(encoding="utf-8"))
            remaining = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' "
                    "AND name NOT LIKE 'sqlite_%'"
                )
            ]
            self.assertEqual(remaining, [])

            for up in ups:
                conn.executescript(up.read_text(encoding="utf-8"))
            tables_up2 = sorted(
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' "
                    "AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '%_fts_%'"
                )
            )
            self.assertEqual(tables_up1, tables_up2)

            ref = sqlite3.connect(":memory:")
            try:
                ref.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))
                ref_tables = sorted(
                    r[0]
                    for r in ref.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' "
                        "AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '%_fts_%'"
                    )
                )
                self.assertEqual(tables_up2, ref_tables)
            finally:
                ref.close()
        finally:
            conn.close()

    def test_foreign_keys_and_checks_reject_bad_rows(self) -> None:
        conn = sqlite3.connect(":memory:")
        try:
            conn.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))
            conn.execute("PRAGMA foreign_keys = ON;")

            # Invalid book_code pattern
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO sources (
                        book_code, part, title, short_title, edition, edition_label,
                        filename, page_count, page_offset, text_coverage_pct,
                        divider_master_page, content_start_master_page, end_master_page
                    ) VALUES ('BAD', 'P', 'T', 'S', '2e', '2e', 'f.pdf', 10, 1, 90.0, 1, 2, 11)
                    """
                )

            # Seed valid source + book_page
            conn.execute(
                """
                INSERT INTO sources (
                    book_code, part, title, short_title, edition, edition_label,
                    filename, page_count, page_offset, text_coverage_pct,
                    divider_master_page, content_start_master_page, end_master_page
                ) VALUES ('B01', 'Core', 'Main', 'Main', '2e', '2nd Ed', 'main.pdf', 10, 1, 95.0, 35, 36, 45)
                """
            )
            conn.execute(
                """
                INSERT INTO book_pages (
                    master_page, master_ref, book_code, src_pdf_page, printed_page,
                    is_divider, char_count, raw_text, megaverse_leak_flag
                ) VALUES (36, 'M-0036', 'B01', 1, NULL, 0, 11, 'Wizard text', 0)
                """
            )

            # Reject entity pointing to nonexistent master_page (FK)
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO occs (slug, name, category, master_page, raw_excerpt)
                    VALUES ('wizard', 'Wizard', 'men_of_magic', 9999, 'excerpt')
                    """
                )

            # Reject invalid category (CHECK)
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO occs (slug, name, category, master_page, raw_excerpt)
                    VALUES ('wizard', 'Wizard', 'not_a_category', 36, 'excerpt')
                    """
                )

            # Reject duplicate slug (UNIQUE)
            conn.execute(
                """
                INSERT INTO occs (slug, name, category, master_page, raw_excerpt)
                VALUES ('wizard', 'Wizard', 'men_of_magic', 36, 'excerpt')
                """
            )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO occs (slug, name, category, master_page, raw_excerpt)
                    VALUES ('wizard', 'Wizard Dup', 'men_of_magic', 36, 'excerpt')
                    """
                )
        finally:
            conn.close()


class TestPopulatedDatabase(unittest.TestCase):
    """Verify live data/palladium_fantasy.db provenance, FTS5, and docs artifacts."""

    @classmethod
    def setUpClass(cls) -> None:
        if not DB_PATH.exists():
            raise unittest.SkipTest(f"Database not built yet: {DB_PATH}")
        cls.conn = sqlite3.connect(str(DB_PATH))
        cls.conn.execute("PRAGMA foreign_keys = ON;")

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "conn"):
            cls.conn.close()

    def test_sqlite_integrity_and_foreign_keys(self) -> None:
        ic = self.conn.execute("PRAGMA integrity_check;").fetchall()
        self.assertEqual(ic, [("ok",)])
        fk = self.conn.execute("PRAGMA foreign_key_check;").fetchall()
        self.assertEqual(fk, [])

    def test_exact_provenance_row_counts(self) -> None:
        sources = self.conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
        pages = self.conn.execute("SELECT COUNT(*) FROM book_pages").fetchone()[0]
        dividers = self.conn.execute(
            "SELECT COUNT(*) FROM book_pages WHERE is_divider = 1"
        ).fetchone()[0]
        content_pages = self.conn.execute(
            "SELECT COUNT(*) FROM book_pages WHERE is_divider = 0"
        ).fetchone()[0]
        tocs = self.conn.execute("SELECT COUNT(*) FROM toc_entries").fetchone()[0]
        fts_pages = self.conn.execute(
            "SELECT COUNT(*) FROM book_pages_fts"
        ).fetchone()[0]

        self.assertEqual(sources, 27)
        self.assertEqual(dividers, 27)
        self.assertEqual(content_pages, 5177)
        self.assertEqual(pages, 5204)
        self.assertEqual(tocs, 4301)
        self.assertEqual(fts_pages, 5204)

    def test_master_page_continuity(self) -> None:
        min_mp, max_mp, cnt = self.conn.execute(
            "SELECT MIN(master_page), MAX(master_page), COUNT(*) FROM book_pages"
        ).fetchone()
        self.assertEqual(min_mp, 35)
        self.assertEqual(max_mp, 5238)
        self.assertEqual(cnt, max_mp - min_mp + 1)

    def test_megaverse_leak_flags_well_formed(self) -> None:
        leaked = self.conn.execute(
            "SELECT COUNT(*) FROM book_pages WHERE megaverse_leak_flag = 1"
        ).fetchone()[0]
        self.assertGreater(leaked, 0)
        missing_terms = self.conn.execute(
            "SELECT COUNT(*) FROM book_pages "
            "WHERE megaverse_leak_flag = 1 AND (megaverse_leak_terms IS NULL OR megaverse_leak_terms = '')"
        ).fetchone()[0]
        self.assertEqual(missing_terms, 0)

    def test_fts5_search_and_integrity(self) -> None:
        self.conn.execute(
            "INSERT INTO book_pages_fts(book_pages_fts) VALUES('integrity-check');"
        )
        self.conn.execute(
            "INSERT INTO entities_fts(entities_fts) VALUES('integrity-check');"
        )
        hits = self.conn.execute(
            "SELECT COUNT(*) FROM book_pages_fts WHERE book_pages_fts MATCH 'Palladium'"
        ).fetchone()[0]
        self.assertGreater(hits, 50)

    def test_loaded_domain_entities_and_entities_fts_parity(self) -> None:
        entity_tables = (
            "occs",
            "races",
            "creatures",
            "spells",
            "psionics",
            "skills",
            "items",
            "deities",
            "locations",
            "rules",
        )
        counts = {
            tbl: self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            for tbl in entity_tables
        }
        total_entities = sum(counts.values())
        fts_entities = self.conn.execute(
            "SELECT COUNT(*) FROM entities_fts"
        ).fetchone()[0]
        self.assertEqual(fts_entities, total_entities)
        if total_entities > 0:
            # Verify minimum Stage 2 targets across all 10 tables
            self.assertGreaterEqual(counts["occs"], 60)
            self.assertGreaterEqual(counts["races"], 30)
            self.assertGreaterEqual(counts["creatures"], 250)
            self.assertGreaterEqual(counts["spells"], 300)
            self.assertGreaterEqual(counts["psionics"], 70)
            self.assertGreaterEqual(counts["skills"], 100)
            self.assertGreaterEqual(counts["items"], 200)
            self.assertGreaterEqual(counts["deities"], 50)
            self.assertGreaterEqual(counts["locations"], 150)
            self.assertGreaterEqual(counts["rules"], 25)
            # Verify live FTS5 MATCH works on entities_fts
            ent_hits = self.conn.execute(
                "SELECT COUNT(*) FROM entities_fts WHERE entities_fts MATCH 'Wizard'"
            ).fetchone()[0]
            self.assertGreater(ent_hits, 0)

    def test_b16_nightbane_misscan_pages_flagged(self) -> None:
        import sys

        sys.path.insert(0, str(PROJECT_ROOT / "etl"))
        import importlib

        ingest_mod = importlib.import_module("01_ingest_pages")
        # Both B16 p.5 (M-3068) and B16 p.6 (M-3069) must be flagged by detector and live DB
        for src_p in (5, 6):
            flag, terms = ingest_mod.detect_megaverse_leaks(
                "Quick Find TOC Atlantis Foundation Chicago",
                book_code="B16",
                src_pdf_page=src_p,
            )
            self.assertEqual(flag, 1)
            self.assertIsNotNone(terms)
            self.assertIn("Nightbane", terms)

        rows = self.conn.execute(
            "SELECT master_page, src_pdf_page, megaverse_leak_flag, megaverse_leak_terms "
            "FROM book_pages WHERE book_code = 'B16' AND src_pdf_page IN (5, 6) "
            "ORDER BY src_pdf_page"
        ).fetchall()
        self.assertEqual(len(rows), 2)
        for mp, src_p, flag, terms in rows:
            self.assertEqual(flag, 1, f"B16 p.{src_p} (M-{mp:04d}) must be flagged")
            self.assertTrue(terms, f"B16 p.{src_p} (M-{mp:04d}) missing leak terms")

    def test_layer3_rules_issues_and_rectifications_integrity(self) -> None:
        import re

        def norm(text: str | None) -> str:
            return re.sub(r"\s+", " ", text or "").strip().lower()

        issues = self.conn.execute(
            "SELECT issue_code, primary_master_page, raw_quote_primary, "
            "secondary_master_page, raw_quote_secondary FROM rules_issues"
        ).fetchall()
        rects = self.conn.execute(
            "SELECT slug, issue_id, target_table, target_slug, rectified_patch_json "
            "FROM rectifications"
        ).fetchall()
        if not issues:
            return

        self.assertGreaterEqual(len(issues), 25)
        self.assertGreaterEqual(len(rects), 25)

        bp_cols = {r[1] for r in self.conn.execute("PRAGMA table_info(book_pages)").fetchall()}
        has_legacy = "legacy_raw_text" in bp_cols
        sel_sql = (
            "SELECT raw_text, legacy_raw_text FROM book_pages WHERE master_page = ?"
            if has_legacy
            else "SELECT raw_text, NULL FROM book_pages WHERE master_page = ?"
        )

        for code, p_mp, p_quote, s_mp, s_quote in issues:
            p_row = self.conn.execute(sel_sql, (p_mp,)).fetchone()
            self.assertIsNotNone(p_row, f"{code} missing primary master_page {p_mp}")
            npq = norm(p_quote)
            self.assertTrue(
                npq in norm(p_row[0]) or (p_row[1] and npq in norm(p_row[1])),
                f"{code} primary quote not found verbatim on M-{p_mp:04d}",
            )
            if s_mp is not None and s_quote:
                s_row = self.conn.execute(sel_sql, (s_mp,)).fetchone()
                self.assertIsNotNone(s_row, f"{code} missing secondary master_page {s_mp}")
                nsq = norm(s_quote)
                self.assertTrue(
                    nsq in norm(s_row[0]) or (s_row[1] and nsq in norm(s_row[1])),
                    f"{code} secondary quote not found verbatim on M-{s_mp:04d}",
                )

        allowed_tables = {
            "occs",
            "races",
            "creatures",
            "spells",
            "psionics",
            "skills",
            "items",
            "deities",
            "locations",
            "rules",
            "book_pages",
        }
        for slug, issue_id, target_table, target_slug, patch_json in rects:
            self.assertIn(target_table, allowed_tables)
            parsed = json.loads(patch_json)
            self.assertIsInstance(parsed, dict, f"{slug} patch JSON must be an object")
            if target_table == "book_pages":
                hit = self.conn.execute(
                    "SELECT 1 FROM book_pages WHERE master_ref = ?", (target_slug,)
                ).fetchone()
            else:
                hit = self.conn.execute(
                    f"SELECT 1 FROM {target_table} WHERE slug = ?", (target_slug,)
                ).fetchone()
            self.assertIsNotNone(
                hit,
                f"Rectification {slug} (issue_id={issue_id}) points to missing "
                f"{target_table}.{target_slug}",
            )

    def test_b10_b11_b25_ingestion_numeric_and_prose_integrity(self) -> None:
        # Guard against clean_prose leading-number clipping, curly-apostrophe spell drops,
        # ppe_cost_min misparses, 2-column bleeds, and truncated summaries.
        row = self.conn.execute(
            "SELECT spell_level, ppe_cost, ppe_cost_min, duration, description "
            "FROM spells WHERE slug = 'fragile-bone-to-steel-b25'"
        ).fetchone()
        self.assertIsNotNone(row)
        self.assertTrue(str(row[1]).startswith("15 points"), f"Clipped ppe_cost: {row[1]!r}")
        self.assertEqual(row[2], 15)
        self.assertTrue(str(row[3]).startswith("30 minutes"), f"Clipped duration: {row[3]!r}")
        self.assertIn("80-100", row[4])
        self.assertNotIn("80100", row[4])

        de = self.conn.execute(
            "SELECT spell_level, ppe_cost_min FROM spells WHERE slug = 'death-s-embrace-b25'"
        ).fetchone()
        self.assertEqual(de, (9, 35))

        ba = self.conn.execute(
            "SELECT duration, description FROM spells WHERE slug = 'breathe-air-without-gills-b25'"
        ).fetchone()
        self.assertIsNotNone(ba)
        self.assertTrue(str(ba[0]).startswith("10 minutes"))
        self.assertNotIn("warm bath water", ba[1])

        sk = self.conn.execute(
            "SELECT ppe_cost_min FROM spells WHERE slug = 'skull-of-knowledge-b25'"
        ).fetchone()
        self.assertEqual(sk[0], 320)

        b10_burn = self.conn.execute(
            "SELECT hit_points, natural_ar FROM creatures WHERE slug = 'the-burning-b10'"
        ).fetchone()
        self.assertEqual(b10_burn, ("44", "12"))

        b10_cd = self.conn.execute(
            "SELECT hit_points, natural_ar FROM creatures WHERE slug = 'ceratus-dominus-the-abomination-b10'"
        ).fetchone()
        self.assertEqual(b10_cd, ("360", "15"))

        lex = json.loads((PROJECT_ROOT / "data" / "staging" / "lexical_audit_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(lex["after"]["dqs"]["dqs"], 100.0)
        self.assertEqual(lex["after"]["entities"]["truncations_or_clips_remaining"], 0)
        self.assertEqual(lex["after"]["entities"]["oov_lowercase_mixed_unique"], 0)

    def test_design_artifacts_exist_and_clean(self) -> None:
        self.assertTrue(SCHEMA_ANALYSIS_JSON.exists())
        self.assertTrue(INDEX_ANALYSIS_JSON.exists())
        self.assertTrue(SCHEMA_ERD_MD.exists())
        sa = json.loads(SCHEMA_ANALYSIS_JSON.read_text(encoding="utf-8"))
        self.assertEqual(sa["normalization_analysis"]["total_issues"], 0)
        self.assertEqual(sa["data_type_analysis"]["total_issues"], 0)
        self.assertEqual(sa["constraint_analysis"]["total_issues"], 0)
        self.assertEqual(sa["naming_analysis"]["total_issues"], 0)

    def test_staging_loader_roundtrip_on_temp_copy(self) -> None:
        import sys

        sys.path.insert(0, str(PROJECT_ROOT / "etl"))
        import load_staging_to_sqlite as loader

        # Fetch one real source + page from live DB to seed a lightweight temp copy
        src_row = self.conn.execute(
            "SELECT book_code, part, title, short_title, edition, edition_label, "
            "filename, notes, page_count, page_offset, text_coverage_pct, "
            "divider_master_page, content_start_master_page, end_master_page, is_core "
            "FROM sources WHERE book_code = 'B01'"
        ).fetchone()
        page_row = self.conn.execute(
            "SELECT master_page, master_ref, book_code, src_pdf_page, printed_page, "
            "is_divider, char_count, raw_text, megaverse_leak_flag, megaverse_leak_terms "
            "FROM book_pages WHERE master_page = 47"
        ).fetchone()
        self.assertIsNotNone(src_row)
        self.assertIsNotNone(page_row)

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            tmp_db = td_path / "test.db"
            dst = sqlite3.connect(str(tmp_db))
            try:
                dst.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))
                dst.execute("PRAGMA foreign_keys = ON;")
                dst.execute(
                    "INSERT INTO sources (book_code, part, title, short_title, edition, "
                    "edition_label, filename, notes, page_count, page_offset, text_coverage_pct, "
                    "divider_master_page, content_start_master_page, end_master_page, is_core) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    src_row,
                )
                dst.execute(
                    "INSERT INTO book_pages (master_page, master_ref, book_code, src_pdf_page, "
                    "printed_page, is_divider, char_count, raw_text, megaverse_leak_flag, "
                    "megaverse_leak_terms) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    page_row,
                )
                dst.commit()
            finally:
                dst.close()

            staging = td_path / "staging"
            staging.mkdir()
            (staging / "occs.json").write_text(
                json.dumps(
                    [
                        {
                            "slug": "test-wizard-2e",
                            "name": "Wizard",
                            "category": "men_of_magic",
                            "book_code": "B01",
                            "master_page": 47,
                            "raw_excerpt": "Test verbatim excerpt from B01 M-0047.",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            res = loader.load_all(db_path=tmp_db, staging_dir=staging, strict=True)
            self.assertEqual(res["tables"]["occs"]["loaded"], 1)
            self.assertEqual(res["entities_fts_rows"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
