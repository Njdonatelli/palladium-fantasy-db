"""Verification test suite for etl-core staging outputs (zero-hallucination + schema compliance)."""

from __future__ import annotations

import json
import re
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
SCHEMA_PATH = PROJECT_ROOT / "db" / "schema.sql"
STAGING_DIR = PROJECT_ROOT / "data" / "staging"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from etl.load_staging_to_sqlite import (  # noqa: E402
    ENUM_DEFAULTS,
    FOREIGN_QUARANTINE_PAGES,
    load_page_lookup,
    load_table_staging,
    parse_master_page,
)

CORE_TABLES_MIN_COUNTS: dict[str, int] = {
    "occs": 60,
    "races": 30,
    "skills": 100,
    "rules": 25,
    "spells": 300,
    "psionics": 70,
}

REQUIRED_SPELL_TRADITIONS = {
    "invocation",
    "elemental_air",
    "elemental_earth",
    "elemental_fire",
    "elemental_water",
    "diabolist_ward",
    "summoner_circle",
    "priest",
    "necromancy",
    "crystal",
    "blood",
    "faerie",
    "rune",
}

REQUIRED_PSIONIC_CATEGORIES = {"healing", "physical", "sensitive", "super"}

MASTER_REF_RE = re.compile(r"^M-\d{4}$")


class TestEtlCore(unittest.TestCase):
    conn: sqlite3.Connection
    pages: dict[int, tuple[str, int | None, int | None, int, str]]
    staging: dict[str, list[dict[str, Any]]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.conn = sqlite3.connect(str(DB_PATH))
        cls.pages = {
            int(r[0]): (str(r[1]), r[2], r[3], int(r[4]), str(r[5] or ""))
            for r in cls.conn.execute(
                "SELECT master_page, book_code, src_pdf_page, printed_page, megaverse_leak_flag, raw_text "
                "FROM book_pages WHERE is_divider = 0"
            )
        }
        cls.staging = {}
        for table in CORE_TABLES_MIN_COUNTS:
            p = STAGING_DIR / f"{table}.json"
            assert p.exists(), f"Missing staging file: {p}"
            cls.staging[table] = json.loads(p.read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.conn.close()

    def test_minimum_counts_met(self) -> None:
        for table, min_count in CORE_TABLES_MIN_COUNTS.items():
            actual = len(self.staging[table])
            self.assertGreaterEqual(
                actual,
                min_count,
                f"{table}.json has {actual} rows, expected >= {min_count}",
            )

    def test_spell_traditions_and_psionic_categories_covered(self) -> None:
        spell_trads = {r["tradition"] for r in self.staging["spells"]}
        self.assertTrue(
            REQUIRED_SPELL_TRADITIONS.issubset(spell_trads),
            f"Missing spell traditions: {REQUIRED_SPELL_TRADITIONS - spell_trads}",
        )
        psi_cats = {r["category"] for r in self.staging["psionics"]}
        self.assertTrue(
            REQUIRED_PSIONIC_CATEGORIES.issubset(psi_cats),
            f"Missing psionic categories: {REQUIRED_PSIONIC_CATEGORIES - psi_cats}",
        )

    def test_strict_verbatim_provenance_all_records(self) -> None:
        for table, records in self.staging.items():
            seen_slugs: set[str] = set()
            for idx, rec in enumerate(records):
                with self.subTest(table=table, idx=idx, name=rec.get("name")):
                    slug = rec.get("slug")
                    self.assertTrue(isinstance(slug, str) and len(slug) > 0)
                    self.assertNotIn(slug, seen_slugs, f"Duplicate slug {slug} in {table}")
                    seen_slugs.add(slug)

                    mref = rec.get("master_page")
                    self.assertIsInstance(mref, str)
                    self.assertRegex(mref, MASTER_REF_RE)
                    mp = parse_master_page(mref)
                    self.assertIn(mp, self.pages)

                    bp_book, bp_src, bp_printed, bp_leak, bp_text = self.pages[mp]
                    self.assertEqual(rec.get("book_code"), bp_book)
                    self.assertEqual(rec.get("src_pdf_page"), bp_src)
                    self.assertEqual(rec.get("printed_page"), bp_printed)

                    excerpt = rec.get("raw_excerpt")
                    self.assertIsInstance(excerpt, str)
                    self.assertGreater(len(excerpt.strip()), 10)
                    self.assertIn(
                        excerpt,
                        bp_text,
                        f"{table}[{idx}] ({rec.get('name')}) raw_excerpt is not verbatim substring of {mref}",
                    )

                    self.assertIn(rec.get("megaverse_leak_flag"), (0, 1))
                    if bp_src is not None and (bp_book, int(bp_src)) in FOREIGN_QUARANTINE_PAGES:
                        self.assertEqual(
                            rec.get("megaverse_leak_flag"),
                            1,
                            f"{table}[{idx}] ({rec.get('name')}) on foreign quarantine page {mref} must have megaverse_leak_flag=1",
                        )

    def test_enum_and_check_constraints(self) -> None:
        for (table, col), (allowed, _default) in ENUM_DEFAULTS.items():
            if table not in self.staging:
                continue
            for rec in self.staging[table]:
                self.assertIn(
                    rec.get(col),
                    allowed,
                    f"{table} ({rec.get('name')}) has invalid {col}={rec.get(col)!r}",
                )

    def test_discovered_issues_core_logged(self) -> None:
        issues_path = STAGING_DIR / "discovered_issues_core.json"
        self.assertTrue(issues_path.exists(), "Missing discovered_issues_core.json")
        issues = json.loads(issues_path.read_text(encoding="utf-8"))
        self.assertIsInstance(issues, list)
        self.assertGreater(len(issues), 0, "Expected Megaverse leak issues to be logged")
        for item in issues:
            self.assertIn("master_page", item)
            self.assertRegex(item["master_page"], MASTER_REF_RE)
            self.assertTrue(item.get("raw_excerpt"))

    def test_finding_4_2_regressions(self) -> None:
        # 1. No spell titles starting with 'Level'
        bad_spells = [s["name"] for s in self.staging["spells"] if s["name"].lower().startswith("level")]
        self.assertEqual(bad_spells, [], f"Spells with 'Level' titles: {bad_spells}")

        # 2. B23 New Wizard Spells (M-4445..M-4452) stay invocation (not elemental_fire)
        b23_wiz = [
            s
            for s in self.staging["spells"]
            if s["book_code"] == "B23" and 4445 <= parse_master_page(s["master_page"]) <= 4452
        ]
        self.assertGreater(len(b23_wiz), 15)
        self.assertEqual({s["tradition"] for s in b23_wiz}, {"invocation"})

        # 3. Page-wrapped spell header (fire-ball-elemental-fire M-0271->M-0272) captures P.P.E. & Saving Throw
        fb = [s for s in self.staging["spells"] if s["slug"] == "fire-ball-elemental-fire"]
        self.assertEqual(len(fb), 1)
        self.assertEqual(fb[0]["master_page"], "M-0271")
        self.assertEqual(fb[0]["master_page_end"], "M-0272")
        self.assertEqual(fb[0]["ppe_cost_min"], 10)
        self.assertTrue(fb[0]["saving_throw"])

        # 4. Excluded noisy races (B16 Nightbane TOC + B04 deity ally lines)
        race_slugs = {r["slug"] for r in self.staging["races"]}
        for forbidden in ("flint-people-r-c-c-b16", "phoenixi-r-c-c-b04", "tautons-r-c-c-b04"):
            self.assertNotIn(forbidden, race_slugs)

        # 5. All 14 B01 core races capture hit_points_formula, sdc_formula, ppe_formula
        b01_races = [r for r in self.staging["races"] if r["book_code"] == "B01"]
        self.assertEqual(len(b01_races), 14)
        for r in b01_races:
            self.assertTrue(r.get("hit_points_formula"), f"{r['name']} missing hit_points_formula")
            self.assertTrue(r.get("sdc_formula"), f"{r['name']} missing sdc_formula")
            self.assertTrue(r.get("ppe_formula"), f"{r['name']} missing ppe_formula")

        # 6. OCC fixes: no B09 blank-sheet necromancer, conjurer base_sdc clean, prestidigitator deduped
        occ_by_slug = {o["slug"]: o for o in self.staging["occs"]}
        self.assertNotIn("necromancer-o-c-c-b09", occ_by_slug)
        self.assertNotEqual(occ_by_slug["the-conjurer-o-c-c-b16"].get("base_sdc"), "20).")
        prest_slugs = [s for s in occ_by_slug if "prestidigitator" in s]
        self.assertEqual(len(prest_slugs), 1)

    def test_strict_load_into_temp_sqlite_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_db = Path(tmpdir) / "test_core.db"
            tconn = sqlite3.connect(str(tmp_db))
            try:
                tconn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
                tconn.execute("PRAGMA foreign_keys = ON;")

                # Copy sources & book_pages from real DB
                sources_rows = self.conn.execute("SELECT * FROM sources").fetchall()
                s_placeholders = ", ".join("?" for _ in range(len(sources_rows[0])))
                tconn.executemany(f"INSERT INTO sources VALUES ({s_placeholders})", sources_rows)

                bp_rows = self.conn.execute("SELECT * FROM book_pages").fetchall()
                bp_placeholders = ", ".join("?" for _ in range(len(bp_rows[0])))
                tconn.executemany(f"INSERT INTO book_pages VALUES ({bp_placeholders})", bp_rows)

                page_lookup = load_page_lookup(tconn)
                for table in CORE_TABLES_MIN_COUNTS:
                    res = load_table_staging(
                        tconn, table, STAGING_DIR / f"{table}.json", page_lookup, strict=True
                    )
                    self.assertEqual(res["loaded"], len(self.staging[table]))
                    self.assertEqual(res["skipped"], 0)

                fk_errs = tconn.execute("PRAGMA foreign_key_check;").fetchall()
                self.assertEqual(fk_errs, [], f"FK violations: {fk_errs}")
            finally:
                tconn.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
