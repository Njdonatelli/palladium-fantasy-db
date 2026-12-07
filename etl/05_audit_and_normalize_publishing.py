"""Run a full Data Quality Audit and deterministic publishing-format sweep on data/palladium_fantasy.db.

Usage:
  python etl/05_audit_and_normalize_publishing.py --audit-only
  python etl/05_audit_and_normalize_publishing.py --apply
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
STAGING_DIR = PROJECT_ROOT / "data" / "staging"

sys.path.insert(0, str(PROJECT_ROOT / "etl"))
from publishing_normalizer import (  # noqa: E402
    ENTITY_TABLES,
    compute_dqs_audit,
    normalize_entity_row,
)


def apply_publishing_sweep_to_staging_and_db(
    db_path: Path = DB_PATH,
    staging_dir: Path = STAGING_DIR,
) -> dict[str, Any]:
    con = sqlite3.connect(str(db_path))
    con.execute("PRAGMA foreign_keys = ON;")

    before = compute_dqs_audit(con)

    # 1. Normalize staging JSONs in-place (keeps staging <-> SQLite parity for roundtrip tests!)
    staging_changes: dict[str, dict[str, int]] = {}
    for table in ENTITY_TABLES:
        sp = staging_dir / f"{table}.json"
        if not sp.exists():
            continue
        rows = json.loads(sp.read_text(encoding="utf-8"))
        rows_touched = 0
        fields_touched = 0
        new_rows: list[dict[str, Any]] = []
        for rec in rows:
            cleaned, n_changed = normalize_entity_row(table, rec)
            if n_changed > 0:
                rows_touched += 1
                fields_touched += n_changed
            new_rows.append(cleaned)
        sp.write_text(json.dumps(new_rows, indent=2, ensure_ascii=False), encoding="utf-8")
        staging_changes[table] = {"rows_touched": rows_touched, "fields_touched": fields_touched}

    # 2. Apply identical normalization directly to SQLite entity display columns + rebuild entities_fts
    db_changes: dict[str, dict[str, int]] = {}
    with con:
        for table in ENTITY_TABLES:
            cols = [r[1] for r in con.execute(f"PRAGMA table_info({table})").fetchall()]
            raw_rows = con.execute(f"SELECT {', '.join(cols)} FROM {table}").fetchall()
            rows_touched = 0
            fields_touched = 0
            for raw_tuple in raw_rows:
                rec = dict(zip(cols, raw_tuple))
                cleaned, n_changed = normalize_entity_row(table, rec)
                if n_changed > 0:
                    changed_cols = [c for c in cols if cleaned[c] != rec[c]]
                    set_sql = ", ".join(f"{c} = ?" for c in changed_cols)
                    params = [cleaned[c] for c in changed_cols] + [rec["id"]]
                    con.execute(f"UPDATE {table} SET {set_sql} WHERE id = ?", params)
                    rows_touched += 1
                    fields_touched += n_changed
            db_changes[table] = {"rows_touched": rows_touched, "fields_touched": fields_touched}

        # Rebuild entities_fts to index the cleaned spellings
        from load_staging_to_sqlite import rebuild_entities_fts  # noqa: E402
        fts_rows = rebuild_entities_fts(con)

    from wiki_network_engine import sync_wiki_network  # noqa: E402
    wiki_summary = sync_wiki_network(con, force=False)

    after = compute_dqs_audit(con)
    con.close()

    return {
        "before": before,
        "after": after,
        "staging_changes": staging_changes,
        "db_changes": db_changes,
        "entities_fts_rows": fts_rows,
        "wiki_network": wiki_summary,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit-only", action="store_true")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    if args.apply:
        res = apply_publishing_sweep_to_staging_and_db()
        print(json.dumps(res, indent=2))
        return 0

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    report = compute_dqs_audit(con)
    con.close()
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
