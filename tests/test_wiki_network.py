"""Wiki network, first-link paths, inconsistency audit, and auto-amend trigger test suite."""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
SCHEMA_SQL = PROJECT_ROOT / "db" / "schema.sql"

sys.path.insert(0, str(PROJECT_ROOT / "etl"))
import wiki_network_engine as wne  # noqa: E402


class TestWikiNetworkAutoAmend(unittest.TestCase):
    """Test automatic SQLite trigger cascades and incremental link amendment on a temp DB."""

    def _create_fixture_db(self, db_path: Path) -> sqlite3.Connection:
        conn = sqlite3.connect(str(db_path))
        conn.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute(
            """
            INSERT INTO sources (
                book_code, part, title, short_title, edition, edition_label,
                filename, page_count, page_offset, text_coverage_pct,
                divider_master_page, content_start_master_page, end_master_page, is_core
            ) VALUES ('B01', 'Core', 'Main Book 2e', 'Main 2e', '2e', '2nd Ed',
                      'b01.pdf', 100, 0, 99.0, 35, 36, 135, 1)
            """
        )
        conn.execute(
            """
            INSERT INTO book_pages (
                master_page, master_ref, book_code, src_pdf_page, printed_page,
                is_divider, char_count, raw_text, megaverse_leak_flag
            ) VALUES
                (36, 'M-0036', 'B01', 1, 1, 0, 80, 'Wizard casts Fire Ball using P.P.E.', 0),
                (37, 'M-0037', 'B01', 2, 2, 0, 80, 'Western Empire and Timiro Kingdom.', 0)
            """
        )
        conn.execute(
            """
            INSERT INTO rules (slug, name, rule_category, summary, body_text, master_page, raw_excerpt)
            VALUES (
                'how-magic-works-p-p-e-sources',
                'How Magic Works & P.P.E. Sources',
                'magic',
                'Practitioners of magic expend P.P.E. to cast spells.',
                'All spells draw on P.P.E. energy.',
                36,
                'All spells draw on P.P.E. energy.'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO spells (
                slug, name, tradition, spell_level, ppe_cost, ppe_cost_min,
                description, master_page, raw_excerpt
            ) VALUES (
                'fire-ball-invocation',
                'Fire Ball',
                'invocation',
                5,
                '10 P.P.E.',
                10,
                'Hurls a blazing sphere of flame.',
                36,
                'Fire Ball costs 10 P.P.E.'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO occs (
                slug, name, category, summary, special_abilities_json, master_page, raw_excerpt
            ) VALUES (
                'wizard-o-c-c',
                'Wizard O.C.C.',
                'men_of_magic',
                'Master of arcane magic who frequently casts Fire Ball.',
                '["Starts with Fire Ball"]',
                36,
                'Wizard O.C.C. casts Fire Ball.'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO locations (
                slug, name, location_type, parent_region, summary, master_page, raw_excerpt
            ) VALUES
                ('the-western-empire-b01', 'The Western Empire', 'kingdom_empire', 'The Palladium World',
                 'Vast human empire of the west.', 37, 'The Western Empire.'),
                ('timiro-kingdom-b01', 'Timiro Kingdom', 'kingdom_empire', 'The Western Empire',
                 'Southern kingdom bordering The Western Empire.', 37, 'Timiro Kingdom.')
            """
        )
        conn.commit()
        return conn

    def test_insert_rename_edit_delete_auto_amend_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            conn = self._create_fixture_db(Path(td) / "wiki_test.db")
            try:
                # 1. Initial full build
                res1 = wne.sync_wiki_network(conn, force=True)
                self.assertTrue(res1["amended"])
                self.assertEqual(res1["node_count"], 5)
                v1 = res1["version_hash"]

                # Wizard must link to Fire Ball, and Fire Ball must link to How Magic Works
                edge = conn.execute(
                    "SELECT relation_type FROM entity_crossrefs "
                    "WHERE from_entity_type='occs' AND from_entity_slug='wizard-o-c-c' "
                    "AND to_entity_type='spells' AND to_entity_slug='fire-ball-invocation'"
                ).fetchone()
                self.assertIsNotNone(edge)

                # First-link path from Fire Ball -> How Magic Works (hub) must stop at hub on step 1 (no false cycle!)
                fb_fl = conn.execute(
                    "SELECT first_target_slug, path_length, cycle_detected FROM wiki_first_links "
                    "WHERE entity_type='spells' AND entity_slug='fire-ball-invocation'"
                ).fetchone()
                self.assertEqual(fb_fl, ("how-magic-works-p-p-e-sources", 1, 0))

                # First-link path from Wizard -> Fire Ball -> How Magic Works
                fl_row = conn.execute(
                    "SELECT first_target_slug, path_json FROM wiki_first_links "
                    "WHERE entity_type='occs' AND entity_slug='wizard-o-c-c'"
                ).fetchone()
                self.assertIsNotNone(fl_row)
                self.assertEqual(fl_row[0], "fire-ball-invocation")
                path_slugs = [p["slug"] for p in json.loads(fl_row[1])]
                self.assertIn("how-magic-works-p-p-e-sources", path_slugs)

                # 2. Idempotency: reconcile with no changes does nothing
                noop = wne.sync_wiki_network(conn, force=False)
                self.assertFalse(noop["amended"])
                self.assertEqual(noop["version_hash"], v1)

                # 3. INSERT new entity referencing Timiro Kingdom -> trigger logs + reconcile amends
                conn.execute(
                    """
                    INSERT INTO creatures (slug, name, creature_type, habitat, summary, master_page, raw_excerpt)
                    VALUES ('sand-wyrm-b01', 'Sand Wyrm', 'dragon', 'Timiro Kingdom',
                            'Hunts across Timiro Kingdom.', 37, 'Sand Wyrm of Timiro Kingdom.')
                    """
                )
                conn.commit()
                pending = conn.execute("SELECT COUNT(*) FROM wiki_change_logs WHERE processed = 0").fetchone()[0]
                self.assertEqual(pending, 1)

                res2 = wne.sync_wiki_network(conn, force=False)
                self.assertTrue(res2["amended"])
                self.assertEqual(res2["node_count"], 6)
                self.assertNotEqual(res2["version_hash"], v1)
                self.assertEqual(
                    conn.execute("SELECT COUNT(*) FROM wiki_change_logs WHERE processed = 0").fetchone()[0],
                    0,
                )
                wyrm_edge = conn.execute(
                    "SELECT 1 FROM entity_crossrefs WHERE from_entity_slug='sand-wyrm-b01' AND to_entity_slug='timiro-kingdom-b01'"
                ).fetchone()
                self.assertIsNotNone(wyrm_edge)

                # 4. SLUG RENAME trigger cascade: rename wizard-o-c-c -> arch-wizard-o-c-c
                conn.execute("UPDATE occs SET slug = 'arch-wizard-o-c-c' WHERE slug = 'wizard-o-c-c'")
                conn.commit()
                # Even BEFORE Python reconcile, trigger must have amended crossrefs, first_links, AND path_json!
                old_refs = conn.execute(
                    "SELECT COUNT(*) FROM entity_crossrefs WHERE from_entity_slug='wizard-o-c-c' OR to_entity_slug='wizard-o-c-c'"
                ).fetchone()[0]
                new_refs = conn.execute(
                    "SELECT COUNT(*) FROM entity_crossrefs WHERE from_entity_slug='arch-wizard-o-c-c'"
                ).fetchone()[0]
                pre_reconcile_path = conn.execute(
                    "SELECT path_json FROM wiki_first_links WHERE entity_type='occs' AND entity_slug='arch-wizard-o-c-c'"
                ).fetchone()
                self.assertEqual(old_refs, 0)
                self.assertGreater(new_refs, 0)
                self.assertIsNotNone(pre_reconcile_path)
                self.assertEqual(json.loads(pre_reconcile_path[0])[0]["slug"], "arch-wizard-o-c-c")

                res3 = wne.sync_wiki_network(conn, force=False)
                self.assertTrue(res3["amended"])
                self.assertNotEqual(res3["version_hash"], res2["version_hash"])
                renamed_path = conn.execute(
                    "SELECT path_json FROM wiki_first_links WHERE entity_type='occs' AND entity_slug='arch-wizard-o-c-c'"
                ).fetchone()
                self.assertIsNotNone(renamed_path)
                self.assertEqual(json.loads(renamed_path[0])[0]["slug"], "arch-wizard-o-c-c")

                # 5. DELETE trigger cascade: deleting Fire Ball immediately prunes dangling edges,
                # inconsistencies, hub pointers, and terminal pointers
                conn.execute(
                    """
                    INSERT INTO wiki_inconsistencies (
                        inconsistency_code, kind, severity, status, title,
                        entity_a_type, entity_a_slug, summary, review_note
                    ) VALUES (
                        'WIKI-INC-999', 'orphan_entity', 'low', 'needs_review', 'Temp test flag',
                        'spells', 'fire-ball-invocation', 'Temp summary', 'Temp note'
                    )
                    """
                )
                conn.commit()
                conn.execute("DELETE FROM spells WHERE slug = 'fire-ball-invocation'")
                conn.commit()
                dangling = conn.execute(
                    "SELECT COUNT(*) FROM entity_crossrefs WHERE from_entity_slug='fire-ball-invocation' OR to_entity_slug='fire-ball-invocation'"
                ).fetchone()[0]
                dangling_inc = conn.execute(
                    "SELECT COUNT(*) FROM wiki_inconsistencies WHERE entity_a_slug='fire-ball-invocation' OR entity_b_slug='fire-ball-invocation'"
                ).fetchone()[0]
                self.assertEqual(dangling, 0)
                self.assertEqual(dangling_inc, 0)

                # Deleting a hub clears hub_entity_slug and terminal_slug immediately
                conn.execute("DELETE FROM rules WHERE slug = 'how-magic-works-p-p-e-sources'")
                conn.commit()
                dangling_hub = conn.execute(
                    "SELECT COUNT(*) FROM wiki_subject_groups WHERE hub_entity_slug='how-magic-works-p-p-e-sources'"
                ).fetchone()[0]
                dangling_term = conn.execute(
                    "SELECT COUNT(*) FROM wiki_first_links WHERE terminal_slug='how-magic-works-p-p-e-sources'"
                ).fetchone()[0]
                self.assertEqual(dangling_hub, 0)
                self.assertEqual(dangling_term, 0)

                res4 = wne.sync_wiki_network(conn, force=False)
                self.assertTrue(res4["amended"])
                self.assertEqual(res4["node_count"], 4)
            finally:
                conn.close()

    def test_watch_step_auto_amends_on_sqlite_and_staging_edits(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            db_path = td_path / "watch_test.db"
            staging_dir = td_path / "staging"
            out_dir = td_path / "public_data"
            staging_dir.mkdir()
            out_dir.mkdir()

            conn = self._create_fixture_db(db_path)
            try:
                res0 = wne.sync_wiki_network(conn, force=True)
                v0 = res0["version_hash"]
            finally:
                conn.close()

            mtimes = wne._snapshot_staging_mtimes(staging_dir)
            # 1. No-op cycle when nothing changed
            noop = wne.watch_step(db_path, staging_dir, mtimes, export_static=True, out_dir=out_dir)
            self.assertFalse(noop.get("amended"))
            self.assertEqual(noop.get("trigger"), "noop")

            # 2. Direct SQLite insert triggers watch_step auto-amend + wiki_network.json export
            conn2 = sqlite3.connect(str(db_path))
            conn2.execute("PRAGMA foreign_keys = ON;")
            conn2.execute(
                """
                INSERT INTO creatures (slug, name, creature_type, habitat, summary, master_page, raw_excerpt)
                VALUES ('watch-drake-b01', 'Watch Drake', 'dragon', 'Timiro Kingdom',
                        'Nests near Timiro Kingdom.', 37, 'Watch Drake of Timiro Kingdom.')
                """
            )
            conn2.commit()
            conn2.close()

            res1 = wne.watch_step(db_path, staging_dir, mtimes, export_static=True, out_dir=out_dir)
            self.assertTrue(res1.get("amended"))
            self.assertEqual(res1.get("trigger"), "sqlite")
            self.assertNotEqual(res1.get("version_hash"), v0)
            self.assertTrue((out_dir / "wiki_network.json").exists())
            exported = json.loads((out_dir / "wiki_network.json").read_text(encoding="utf-8"))
            self.assertEqual(exported["meta"]["version_hash"], res1["version_hash"])
            self.assertEqual(exported["meta"]["node_count"], 6)

            # 3. Staging JSON edit triggers staging reload + auto-amend + wiki_network.json refresh
            (staging_dir / "occs.json").write_text(
                json.dumps(
                    [
                        {
                            "slug": "staging-mage-o-c-c",
                            "name": "Staging Mage O.C.C.",
                            "category": "men_of_magic",
                            "book_code": "B01",
                            "master_page": 36,
                            "summary": "Draws P.P.E. to cast Fire Ball.",
                            "raw_excerpt": "Staging Mage O.C.C.",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            res2 = wne.watch_step(db_path, staging_dir, mtimes, export_static=True, out_dir=out_dir)
            self.assertTrue(res2.get("amended"))
            self.assertEqual(res2.get("trigger"), "staging")
            exported2 = json.loads((out_dir / "wiki_network.json").read_text(encoding="utf-8"))
            self.assertEqual(exported2["meta"]["version_hash"], res2["version_hash"])
            self.assertTrue(any(n["slug"] == "staging-mage-o-c-c" for n in exported2["nodes"]))


class TestLiveWikiNetworkIntegrity(unittest.TestCase):
    """Verify full populated Palladium Fantasy Wiki Network integrity and zero false-positive flags."""

    @classmethod
    def setUpClass(cls) -> None:
        if not DB_PATH.exists():
            raise unittest.SkipTest("Live DB missing")
        cls.conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "conn"):
            cls.conn.close()

    def test_subject_groups_and_full_entity_coverage(self) -> None:
        groups = self.conn.execute("SELECT COUNT(*) FROM wiki_subject_groups").fetchone()[0]
        self.assertEqual(groups, 8)
        primary_rows = self.conn.execute(
            "SELECT COUNT(*) FROM wiki_entity_groups WHERE is_primary = 1"
        ).fetchone()[0]
        first_link_rows = self.conn.execute("SELECT COUNT(*) FROM wiki_first_links").fetchone()[0]
        total_entities = sum(
            self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in wne.ENTITY_TABLES
        )
        self.assertEqual(primary_rows, total_entities)
        self.assertEqual(first_link_rows, total_entities)

    def test_zero_broken_crossrefs_and_zero_self_loops(self) -> None:
        self_loops = self.conn.execute(
            "SELECT COUNT(*) FROM entity_crossrefs "
            "WHERE from_entity_type = to_entity_type AND from_entity_slug = to_entity_slug"
        ).fetchone()[0]
        self.assertEqual(self_loops, 0)

        valid_nodes: set[tuple[str, str]] = set()
        for t in wne.ENTITY_TABLES:
            for (slug,) in self.conn.execute(f"SELECT slug FROM {t}").fetchall():
                valid_nodes.add((t, slug))
        for (code,) in self.conn.execute("SELECT issue_code FROM rules_issues").fetchall():
            valid_nodes.add(("rules_issues", code))

        broken = 0
        for ft, fs, tt, ts in self.conn.execute(
            "SELECT from_entity_type, from_entity_slug, to_entity_type, to_entity_slug FROM entity_crossrefs"
        ).fetchall():
            if (ft, fs) not in valid_nodes or (tt, ts) not in valid_nodes:
                broken += 1
        self.assertEqual(broken, 0)

    def test_inconsistencies_high_signal_no_known_false_positives(self) -> None:
        titles = [
            r[0] for r in self.conn.execute("SELECT title FROM wiki_inconsistencies").fetchall()
        ]
        self.assertGreaterEqual(len(titles), 15)
        # Verify genuine inconsistencies ARE caught
        self.assertTrue(any("Winged Serpent Men" in t for t in titles))
        self.assertTrue(any("Quorian Oneiromancer" in t for t in titles))
        self.assertTrue(any("Dragonmen" in t for t in titles))
        # Verify false positives are NOT flagged and singular labels have no 'DEITIE' typo
        self.assertFalse(any("Call Lightning" in t and "Ball Lightning" in t for t in titles))
        self.assertFalse(any("Jar, 2 pints" in t for t in titles))
        self.assertFalse(any("DEITIE" in t for t in titles))

    def test_first_link_hub_stop_unique_first_edge_and_prose_hygiene(self) -> None:
        # 1. Entities whose first link IS a canonical hub must stop at path_length == 1 (zero overshoots)
        hubs = set(
            self.conn.execute(
                "SELECT hub_entity_type, hub_entity_slug FROM wiki_subject_groups "
                "WHERE hub_entity_type IS NOT NULL AND hub_entity_slug IS NOT NULL"
            ).fetchall()
        )
        overshoots = [
            (et, es, plen)
            for et, es, ft, fs, plen in self.conn.execute(
                "SELECT entity_type, entity_slug, first_target_type, first_target_slug, path_length "
                "FROM wiki_first_links WHERE first_target_slug IS NOT NULL"
            ).fetchall()
            if (ft, fs) in hubs and plen > 1
        ]
        self.assertEqual(overshoots, [], f"Found 1-step hub overshoots: {overshoots[:5]}")

        # 2. At most ONE edge per source may have is_first_link=True in serialized payload
        payload = wne.build_wiki_network_payload(self.conn)
        first_counts: dict[str, int] = {}
        for edge in payload["edges"]:
            if edge["is_first_link"]:
                first_counts[edge["source"]] = first_counts.get(edge["source"], 0) + 1
        multi_first = {k: v for k, v in first_counts.items() if v > 1}
        self.assertEqual(multi_first, {}, f"Sources with >1 first-link edge: {list(multi_first.items())[:5]}")

        # 3. No noisy generic single-word prose links to Adventures/Teleportation location pages
        noisy_prose = self.conn.execute(
            "SELECT COUNT(*) FROM entity_crossrefs "
            "WHERE note LIKE 'First-mention wiki link%' "
            "AND to_entity_type = 'locations' AND to_entity_slug IN ('adventures-b06', 'teleportation-b20')"
        ).fetchone()[0]
        self.assertEqual(noisy_prose, 0)

    def test_graph_snapshot_populated(self) -> None:
        snap = self.conn.execute(
            "SELECT version_hash, node_count, edge_count, inconsistency_count "
            "FROM wiki_graph_snapshots WHERE meta_key = 'current'"
        ).fetchone()
        self.assertIsNotNone(snap)
        self.assertEqual(len(snap[0]), 16)
        total_entities = sum(
            self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in wne.ENTITY_TABLES
        )
        self.assertEqual(snap[1], total_entities)
        self.assertGreaterEqual(snap[1], 2467)
        self.assertGreater(snap[2], 4000)
        entity_edges = self.conn.execute(
            "SELECT COUNT(*) FROM entity_crossrefs "
            "WHERE from_entity_type != 'rules_issues' AND to_entity_type != 'rules_issues'"
        ).fetchone()[0]
        self.assertEqual(snap[2], entity_edges)


if __name__ == "__main__":
    unittest.main(verbosity=2)
