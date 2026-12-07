"""Load validated staging JSON files into data/palladium_fantasy.db and rebuild entities_fts.

Zero-hallucination provenance checks enforced on every staging record:
  1. master_page MUST exist in book_pages (supports int or 'M-XXXX' string).
  2. If book_code is provided in staging, it MUST match book_pages.book_code.
  3. If src_pdf_page is provided, it MUST match book_pages.src_pdf_page.
  4. raw_excerpt MUST be non-empty.
  5. slug MUST be unique per table (auto-disambiguated by book_code only if colliding
     across editions, never silently overwritten without logging).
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

# Pages confirmed to be non-Palladium-Fantasy foreign material (e.g., B16 p.5-6
# Nightbane Quick Find TOC mis-scans). Canon Palladium Fantasy pages that merely
# contain parenthetical "Compatible with Rifts" / M.D.C. / Megaverse conversion
# sidebars remain tracked on book_pages.megaverse_leak_flag without quarantining
# canon Palladium Fantasy entities.
FOREIGN_QUARANTINE_PAGES: frozenset[tuple[str, int]] = frozenset(
    {
        ("B16", 5),
        ("B16", 6),
    }
)

# Exact schema column specs per entity table (excluding id and created_at)
TABLE_COLUMNS: dict[str, list[str]] = {
    "occs": [
        "slug",
        "name",
        "category",
        "alignment_restriction",
        "attribute_requirements",
        "racial_restrictions",
        "base_sdc",
        "base_ppe",
        "base_isp",
        "hand_to_hand",
        "occ_skills_json",
        "occ_related_skills_note",
        "secondary_skills_note",
        "special_abilities_json",
        "starting_equipment",
        "starting_money",
        "xp_table_ref",
        "is_npc_only",
        "summary",
        "master_page",
        "master_page_end",
        "raw_excerpt",
        "megaverse_leak_flag",
    ],
    "races": [
        "slug",
        "name",
        "race_type",
        "alignment_tendency",
        "attributes_json",
        "hit_points_formula",
        "sdc_formula",
        "ppe_formula",
        "isp_formula",
        "natural_ar",
        "horror_factor",
        "size_height",
        "weight",
        "lifespan",
        "disposition",
        "natural_abilities_json",
        "allowed_occs_note",
        "summary",
        "master_page",
        "master_page_end",
        "raw_excerpt",
        "megaverse_leak_flag",
    ],
    "creatures": [
        "slug",
        "name",
        "creature_type",
        "alignment",
        "attributes_json",
        "hit_points",
        "sdc",
        "natural_ar",
        "ppe",
        "isp",
        "horror_factor",
        "attacks_per_melee",
        "damage_summary",
        "bonuses_summary",
        "magic_psionics_summary",
        "habitat",
        "size_length",
        "vulnerabilities",
        "summary",
        "master_page",
        "master_page_end",
        "raw_excerpt",
        "megaverse_leak_flag",
    ],
    "spells": [
        "slug",
        "name",
        "tradition",
        "spell_level",
        "ppe_cost",
        "ppe_cost_min",
        "spell_range",
        "duration",
        "saving_throw",
        "casting_time",
        "damage_effect",
        "limitations",
        "description",
        "master_page",
        "master_page_end",
        "raw_excerpt",
        "megaverse_leak_flag",
    ],
    "psionics": [
        "slug",
        "name",
        "category",
        "isp_cost",
        "isp_cost_min",
        "power_range",
        "duration",
        "saving_throw",
        "length_of_trance",
        "base_chance_of_success",
        "description",
        "master_page",
        "master_page_end",
        "raw_excerpt",
        "megaverse_leak_flag",
    ],
    "skills": [
        "slug",
        "name",
        "category",
        "base_pct",
        "per_level_pct",
        "max_pct_note",
        "is_wp",
        "prerequisites",
        "attribute_bonuses",
        "description",
        "master_page",
        "master_page_end",
        "raw_excerpt",
        "megaverse_leak_flag",
    ],
    "items": [
        "slug",
        "name",
        "item_type",
        "subtype",
        "damage",
        "armor_rating",
        "sdc",
        "weight",
        "item_range",
        "cost_text",
        "cost_gold",
        "alignment",
        "powers_properties",
        "description",
        "master_page",
        "master_page_end",
        "raw_excerpt",
        "megaverse_leak_flag",
    ],
    "deities": [
        "slug",
        "name",
        "pantheon",
        "deity_rank",
        "alignment",
        "domains",
        "attributes_json",
        "hit_points",
        "sdc",
        "natural_ar",
        "ppe",
        "isp",
        "horror_factor",
        "holy_symbols",
        "priest_powers",
        "summary",
        "master_page",
        "master_page_end",
        "raw_excerpt",
        "megaverse_leak_flag",
    ],
    "locations": [
        "slug",
        "name",
        "location_type",
        "parent_region",
        "population",
        "government_ruler",
        "alignment_tendency",
        "major_races",
        "economy_trade",
        "military_notes",
        "summary",
        "master_page",
        "master_page_end",
        "raw_excerpt",
        "megaverse_leak_flag",
    ],
    "rules": [
        "slug",
        "name",
        "rule_category",
        "summary",
        "mechanics_json",
        "body_text",
        "master_page",
        "master_page_end",
        "raw_excerpt",
        "megaverse_leak_flag",
    ],
}

# Category column and summary/description column per table for entities_fts
FTS_FIELD_MAP: dict[str, tuple[str, str]] = {
    "occs": ("category", "summary"),
    "races": ("race_type", "summary"),
    "creatures": ("creature_type", "summary"),
    "spells": ("tradition", "description"),
    "psionics": ("category", "description"),
    "skills": ("category", "description"),
    "items": ("item_type", "description"),
    "deities": ("pantheon", "summary"),
    "locations": ("location_type", "summary"),
    "rules": ("rule_category", "summary"),
}

# Enumerated CHECK domains to safely normalize staging values without silent corruption
ENUM_DEFAULTS: dict[tuple[str, str], tuple[set[str], str]] = {
    (
        "occs",
        "category",
    ): (
        {
            "men_of_arms",
            "men_of_magic",
            "clergy",
            "psychic",
            "optional",
            "npc_villain",
            "other",
        },
        "other",
    ),
    (
        "races",
        "race_type",
    ): ({"core_pc", "optional_pc", "rcc", "monster_race", "fae", "other"}, "other"),
    (
        "creatures",
        "creature_type",
    ): (
        {
            "monster",
            "animal",
            "dragon",
            "demon",
            "deevil",
            "faerie",
            "undead",
            "alien_intelligence",
            "elemental",
            "construct",
            "other",
        },
        "other",
    ),
    (
        "spells",
        "tradition",
    ): (
        {
            "invocation",
            "elemental_air",
            "elemental_earth",
            "elemental_fire",
            "elemental_water",
            "warlock",
            "diabolist_ward",
            "summoner_circle",
            "priest",
            "necromancy",
            "crystal",
            "blood",
            "faerie",
            "rune",
            "witchery",
            "alchemy",
            "other",
        },
        "other",
    ),
    (
        "psionics",
        "category",
    ): ({"healing", "physical", "sensitive", "super", "other"}, "other"),
    (
        "skills",
        "category",
    ): (
        {
            "communications",
            "domestic",
            "espionage",
            "horsemanship",
            "medical",
            "military",
            "physical",
            "rogue",
            "scholar_noble",
            "science",
            "technical",
            "wilderness",
            "weapon_proficiency",
            "hand_to_hand",
            "other",
        },
        "other",
    ),
    (
        "items",
        "item_type",
    ): (
        {
            "weapon",
            "armor",
            "shield",
            "gear",
            "herb_poison",
            "crystal_item",
            "rune_weapon",
            "magic_item",
            "potion",
            "vehicle_ship",
            "other",
        },
        "other",
    ),
    (
        "deities",
        "deity_rank",
    ): (
        {
            "greater_god",
            "lesser_god",
            "demigod",
            "old_one",
            "demon_lord",
            "deevil_lord",
            "elemental_lord",
            "spirit_totem",
            "other",
        },
        "other",
    ),
    (
        "locations",
        "location_type",
    ): (
        {
            "continent",
            "region",
            "kingdom_empire",
            "city",
            "town_village",
            "fort_castle",
            "ruin_dungeon",
            "island",
            "landmark",
            "plane_dimension",
            "other",
        },
        "other",
    ),
    (
        "rules",
        "rule_category",
    ): (
        {
            "attributes",
            "combat",
            "armor_damage",
            "saving_throws",
            "magic",
            "psionics",
            "skills",
            "experience",
            "alignment",
            "movement_env",
            "equipment_economy",
            "gm_guidance",
            "other",
        },
        "other",
    ),
}

# Field aliases accepted from staging JSONs to keep ETL workers decoupled
FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "spell_range": ("range",),
    "power_range": ("range",),
    "item_range": ("range",),
    "occ_skills_json": ("occ_skills",),
    "special_abilities_json": ("special_abilities",),
    "attributes_json": ("attributes",),
    "natural_abilities_json": ("natural_abilities",),
    "mechanics_json": ("mechanics", "table_data"),
}


def slugify(text: str) -> str:
    """Create a deterministic lowercase ASCII slug."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned or "unnamed"


def parse_master_page(value: Any) -> int | None:
    """Parse integer master_page or 'M-0047' formatted string."""
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        stripped = value.strip().upper()
        if stripped.startswith("M-"):
            stripped = stripped[2:]
        if stripped.isdigit():
            return int(stripped)
    raise ValueError(f"Invalid master_page value: {value!r}")


def serialize_if_json_col(col: str, val: Any) -> Any:
    """Serialize dicts/lists to compact JSON strings for *_json columns."""
    if val is None:
        return None
    if col.endswith("_json") and not isinstance(val, str):
        return json.dumps(val, ensure_ascii=False)
    if isinstance(val, (list, dict)):
        return json.dumps(val, ensure_ascii=False)
    return val


def load_page_lookup(
    conn: sqlite3.Connection,
) -> dict[int, tuple[str, int | None, int | None, int]]:
    """Map master_page -> (book_code, src_pdf_page, printed_page, megaverse_leak_flag)."""
    return {
        int(row[0]): (str(row[1]), row[2], row[3], int(row[4]))
        for row in conn.execute(
            "SELECT master_page, book_code, src_pdf_page, printed_page, megaverse_leak_flag "
            "FROM book_pages"
        )
    }


def resolve_record_value(record: dict[str, Any], col: str) -> Any:
    """Read column value or recognized alias from a staging JSON record."""
    if col in record and record[col] is not None:
        return record[col]
    for alias in FIELD_ALIASES.get(col, ()):
        if alias in record and record[alias] is not None:
            return record[alias]
    return None


def coerce_int_in_range(
    value: Any, low: int | None = None, high: int | None = None
) -> int | None:
    """Safely parse integer within CHECK bounds or return None."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, float):
        parsed = int(value)
    elif isinstance(value, str):
        m = re.search(r"-?\d+", value)
        if not m:
            return None
        parsed = int(m.group(0))
    else:
        return None
    if low is not None and parsed < low:
        return None
    if high is not None and parsed > high:
        return None
    return parsed


def load_table_staging(
    conn: sqlite3.Connection,
    table: str,
    staging_path: Path,
    page_lookup: dict[int, tuple[str, int | None, int | None, int]],
    strict: bool = True,
) -> dict[str, int]:
    """Validate and replace-load one entity table from its staging JSON file."""
    raw_data = json.loads(staging_path.read_text(encoding="utf-8"))
    records: list[dict[str, Any]] = (
        raw_data if isinstance(raw_data, list) else raw_data.get(table, raw_data.get("records", []))
    )

    cols = TABLE_COLUMNS[table]
    seen_slugs: set[str] = set()
    rows_to_insert: list[tuple[Any, ...]] = []
    skipped = 0
    leaked = 0

    for idx, rec in enumerate(records):
        name = str(rec.get("name") or "").strip()
        if not name:
            if strict:
                raise ValueError(f"{table}[{idx}] missing required 'name'")
            skipped += 1
            continue

        mp = parse_master_page(rec.get("master_page") or rec.get("master_id") or rec.get("master_ref"))
        if mp is None or mp not in page_lookup:
            if strict:
                raise ValueError(
                    f"{table}[{idx}] ({name}) has invalid master_page={rec.get('master_page')!r}"
                )
            skipped += 1
            continue

        bp_book, bp_src, _bp_printed, bp_leak = page_lookup[mp]
        rec_book = rec.get("book_code")
        if rec_book and str(rec_book).strip().upper() != bp_book:
            raise ValueError(
                f"{table}[{idx}] ({name}) book_code mismatch: staging={rec_book!r} vs "
                f"book_pages[{mp}]={bp_book!r}"
            )
        rec_src = rec.get("src_pdf_page")
        if rec_src is not None and bp_src is not None and int(rec_src) != int(bp_src):
            raise ValueError(
                f"{table}[{idx}] ({name}) src_pdf_page mismatch: staging={rec_src!r} vs "
                f"book_pages[{mp}]={bp_src!r}"
            )

        mp_end = parse_master_page(rec.get("master_page_end"))
        if mp_end is not None and (mp_end not in page_lookup or mp_end < mp):
            mp_end = None

        raw_excerpt = str(rec.get("raw_excerpt") or "").strip()
        if not raw_excerpt:
            if strict:
                raise ValueError(f"{table}[{idx}] ({name}) missing verbatim raw_excerpt")
            skipped += 1
            continue

        base_slug = str(rec.get("slug") or "").strip() or slugify(name)
        slug = base_slug
        if slug in seen_slugs:
            slug = f"{base_slug}-{bp_book.lower()}"
        suffix = 2
        while slug in seen_slugs:
            slug = f"{base_slug}-{bp_book.lower()}-{suffix}"
            suffix += 1
        seen_slugs.add(slug)

        is_foreign_page = (
            bp_src is not None and (bp_book, int(bp_src)) in FOREIGN_QUARANTINE_PAGES
        )
        leak_flag = 1 if (int(bool(rec.get("megaverse_leak_flag", 0))) or is_foreign_page) else 0
        if leak_flag:
            leaked += 1

        row_vals: list[Any] = []
        for col in cols:
            if col == "slug":
                val: Any = slug
            elif col == "name":
                val = name
            elif col == "master_page":
                val = mp
            elif col == "master_page_end":
                val = mp_end
            elif col == "raw_excerpt":
                val = raw_excerpt
            elif col == "megaverse_leak_flag":
                val = leak_flag
            elif col in ("is_npc_only", "is_wp"):
                val = 1 if rec.get(col) else 0
            elif col == "pantheon":
                val = str(resolve_record_value(rec, col) or "Other").strip() or "Other"
            elif (table, col) in ENUM_DEFAULTS:
                allowed, default_val = ENUM_DEFAULTS[(table, col)]
                raw_v = str(resolve_record_value(rec, col) or default_val).strip().lower()
                raw_v = re.sub(r"[\s/-]+", "_", raw_v)
                val = raw_v if raw_v in allowed else default_val
            elif col == "spell_level":
                val = coerce_int_in_range(resolve_record_value(rec, col), 0, 20)
            elif col in ("ppe_cost_min", "isp_cost_min"):
                raw_min = resolve_record_value(rec, col)
                if raw_min is None:
                    raw_min = resolve_record_value(
                        rec, "ppe_cost" if col == "ppe_cost_min" else "isp_cost"
                    )
                val = coerce_int_in_range(raw_min, 0, None)
            elif col == "natural_ar" and table == "races":
                val = coerce_int_in_range(resolve_record_value(rec, col), 0, 20)
            elif col == "horror_factor" and table == "races":
                val = coerce_int_in_range(resolve_record_value(rec, col), 1, 30)
            elif col == "base_pct":
                val = coerce_int_in_range(resolve_record_value(rec, col), 0, 100)
            elif col == "per_level_pct":
                val = coerce_int_in_range(resolve_record_value(rec, col), 0, 50)
            elif col == "armor_rating":
                val = coerce_int_in_range(resolve_record_value(rec, col), 0, 25)
            elif col == "cost_gold":
                raw_g = resolve_record_value(rec, col)
                if raw_g is None or raw_g == "":
                    val = None
                else:
                    try:
                        parsed_g = float(raw_g)
                        val = parsed_g if parsed_g >= 0 else None
                    except (TypeError, ValueError):
                        val = None
            else:
                val = serialize_if_json_col(col, resolve_record_value(rec, col))
            row_vals.append(val)
        rows_to_insert.append(tuple(row_vals))

    placeholders = ", ".join("?" for _ in cols)
    col_sql = ", ".join(cols)
    conn.execute(f"DELETE FROM {table};")
    conn.executemany(
        f"INSERT INTO {table} ({col_sql}) VALUES ({placeholders});",
        rows_to_insert,
    )
    return {"loaded": len(rows_to_insert), "skipped": skipped, "leaked": leaked}


def build_edition_crossrefs(conn: sqlite3.Connection) -> int:
    """Link 1e/1e_revised and 2e entities that share the same normalized name."""
    conn.execute("DELETE FROM entity_crossrefs WHERE relation_type = 'edition_counterpart';")
    inserted = 0
    for table in TABLE_COLUMNS:
        rows = conn.execute(
            f"""
            SELECT e.slug, LOWER(TRIM(e.name)) AS norm_name, s.edition, e.master_page
            FROM {table} e
            JOIN book_pages bp ON bp.master_page = e.master_page
            JOIN sources s ON s.book_code = bp.book_code
            """
        ).fetchall()
        by_name: dict[str, list[tuple[str, str, int]]] = {}
        for slug, norm_name, edition, mp in rows:
            by_name.setdefault(norm_name, []).append((slug, edition, int(mp)))

        for items in by_name.values():
            ed_2e = [x for x in items if x[1] == "2e"]
            ed_1e = [x for x in items if x[1] != "2e"]
            for s2, _, mp2 in ed_2e:
                for s1, _, _ in ed_1e:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO entity_crossrefs (
                            from_entity_type, from_entity_slug,
                            to_entity_type, to_entity_slug,
                            relation_type, evidence_master_page, note
                        ) VALUES (?, ?, ?, ?, 'edition_counterpart', ?, ?)
                        """,
                        (
                            table,
                            s2,
                            table,
                            s1,
                            mp2,
                            "2nd Edition counterpart to 1st Edition / Revised entry",
                        ),
                    )
                    inserted += 1
    return inserted


def rebuild_entities_fts(conn: sqlite3.Connection) -> int:
    """Rebuild entities_fts across all 10 domain entity tables."""
    conn.execute("DELETE FROM entities_fts;")
    total = 0
    for table, (cat_col, sum_col) in FTS_FIELD_MAP.items():
        rows = conn.execute(
            f"""
            SELECT
                e.slug,
                bp.book_code,
                s.edition,
                e.master_page,
                e.name,
                COALESCE(e.{cat_col}, ''),
                COALESCE(e.{sum_col}, ''),
                e.raw_excerpt
            FROM {table} e
            JOIN book_pages bp ON bp.master_page = e.master_page
            JOIN sources s ON s.book_code = bp.book_code
            """
        ).fetchall()
        conn.executemany(
            """
            INSERT INTO entities_fts (
                entity_type, entity_slug, book_code, edition, master_page,
                name, category, summary, raw_excerpt
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [(table, *row) for row in rows],
        )
        total += len(rows)
    conn.execute("INSERT INTO entities_fts(entities_fts) VALUES('optimize');")
    conn.execute("INSERT INTO entities_fts(entities_fts) VALUES('integrity-check');")
    return total


def load_all(
    db_path: Path = DB_PATH,
    staging_dir: Path = STAGING_DIR,
    strict: bool = True,
) -> dict[str, Any]:
    """Load every available staging JSON into SQLite and rebuild FTS5 + crossrefs."""
    if not db_path.exists():
        raise FileNotFoundError(
            f"Database not found at {db_path}. Run etl/01_ingest_pages.py first."
        )

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        page_lookup = load_page_lookup(conn)
        results: dict[str, dict[str, int]] = {}
        missing_files: list[str] = []

        with conn:
            for table in TABLE_COLUMNS:
                staging_path = staging_dir / f"{table}.json"
                if not staging_path.exists():
                    missing_files.append(f"{table}.json")
                    continue
                results[table] = load_table_staging(
                    conn, table, staging_path, page_lookup, strict=strict
                )

            crossrefs_added = build_edition_crossrefs(conn)
            fts_count = rebuild_entities_fts(conn)

        from wiki_network_engine import sync_wiki_network  # noqa: E402
        wiki_summary = sync_wiki_network(conn, force=True)

        fk_errors = conn.execute("PRAGMA foreign_key_check;").fetchall()
        if fk_errors:
            raise RuntimeError(f"Foreign key violations after load: {fk_errors[:5]}")

        return {
            "db_path": str(db_path),
            "tables": results,
            "missing_staging_files": missing_files,
            "edition_crossrefs_created": crossrefs_added,
            "entities_fts_rows": fts_count,
            "wiki_network": wiki_summary,
        }
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Load data/staging/*.json into data/palladium_fantasy.db"
    )
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--staging-dir", type=Path, default=STAGING_DIR)
    parser.add_argument(
        "--lenient",
        action="store_true",
        help="Skip malformed rows instead of raising ValueError",
    )
    args = parser.parse_args()
    summary = load_all(
        db_path=args.db, staging_dir=args.staging_dir, strict=not args.lenient
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
