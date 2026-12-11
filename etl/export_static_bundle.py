"""Export structured reference data from data/palladium_fantasy.db to web/public/data/.

Excludes full copyrighted book_pages.raw_text dumps; exports only structured
entities, source metadata, rules_issues, rectifications, crossrefs, and a
compact search index for static GitHub Pages hosting.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
OUT_DIR = PROJECT_ROOT / "web" / "public" / "data"
ENTITIES_DIR = OUT_DIR / "entities"

ENTITY_TABLES = [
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
]


def query_dicts(con: sqlite3.Connection, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    cur = con.execute(sql, params)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def category_for(entity_type: str, row: dict[str, Any]) -> str:
    if entity_type == "occs":
        return str(row.get("category") or "Other")
    if entity_type == "races":
        return str(row.get("race_type") or row.get("race_group") or "Other")
    if entity_type == "creatures":
        return str(row.get("creature_type") or row.get("taxonomy") or "Other")
    if entity_type == "spells":
        return str(row.get("tradition") or "Other")
    if entity_type in ("psionics", "skills"):
        return str(row.get("category") or "Other")
    if entity_type == "items":
        return str(row.get("item_type") or "Other")
    if entity_type == "deities":
        return str(row.get("pantheon") or row.get("deity_rank") or "Other")
    if entity_type == "locations":
        return str(row.get("location_type") or "Other")
    if entity_type == "rules":
        return str(row.get("rule_category") or row.get("subsystem") or "Other")
    return "Other"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ENTITIES_DIR.mkdir(parents=True, exist_ok=True)

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)

    sources = query_dicts(con, "SELECT * FROM sources ORDER BY divider_master_page ASC")
    for s in sources:
        bc = s.get("book_code") or s.get("code") or ""
        s["code"] = bc
        s["book_code"] = bc
        ed = s.get("edition_code") or s.get("edition") or ""
        s["edition"] = ed
        s["edition_code"] = ed

    issues = query_dicts(
        con,
        """
        SELECT i.*,
               bp1.master_ref AS quote_a_master_id,
               bp1.book_code AS quote_a_book_code,
               bp2.master_ref AS quote_b_master_id,
               bp2.book_code AS quote_b_book_code
        FROM rules_issues i
        LEFT JOIN book_pages bp1 ON bp1.master_page = i.primary_master_page
        LEFT JOIN book_pages bp2 ON bp2.master_page = i.secondary_master_page
        ORDER BY i.issue_code ASC
        """,
    )
    rectifications = query_dicts(con, "SELECT * FROM rectifications ORDER BY id ASC")
    # Keep manifest.json lightweight (~150 KB): curated rules_issues crossrefs live in manifest;
    # full 5,500+ entity-to-entity wiki graph edges live in wiki_network.json (loaded lazily & cached).
    crossrefs = query_dicts(
        con,
        "SELECT * FROM entity_crossrefs WHERE from_entity_type = 'rules_issues' OR to_entity_type = 'rules_issues' ORDER BY id ASC",
    )

    rects_by_issue: dict[int, list[dict[str, Any]]] = {}
    for r in rectifications:
        rects_by_issue.setdefault(int(r["issue_id"]), []).append(r)
    for iss in issues:
        attached = rects_by_issue.get(int(iss["id"]), [])
        iss["rectifications"] = attached
        iss["verbatim_quote_a"] = iss.get("raw_quote_primary")
        iss["verbatim_quote_b"] = iss.get("raw_quote_secondary")
        iss["summary"] = iss.get("analysis")
        iss["rectification_rationale"] = iss.get("recommended_ruling")
        if not iss.get("quote_a_master_id") and iss.get("primary_master_page") is not None:
            iss["quote_a_master_id"] = f"M-{int(iss['primary_master_page']):04d}"
        if not iss.get("quote_b_master_id") and iss.get("secondary_master_page") is not None:
            iss["quote_b_master_id"] = f"M-{int(iss['secondary_master_page']):04d}"
        if attached:
            first_patch = attached[0].get("rectified_patch_json")
            if isinstance(first_patch, str):
                try:
                    iss["rectified_patch_json"] = json.loads(first_patch)
                except json.JSONDecodeError:
                    iss["rectified_patch_json"] = None
            else:
                iss["rectified_patch_json"] = first_patch
        else:
            iss["rectified_patch_json"] = None

    counts: dict[str, int] = {}
    search_index: list[dict[str, Any]] = []

    for etype in ENTITY_TABLES:
        rows = query_dicts(
            con,
            f"""
            SELECT e.*, bp.book_code, bp.master_ref, bp.src_pdf_page, bp.printed_page,
                   s.edition, s.short_title AS book_short_title, s.title AS book_title
            FROM {etype} e
            JOIN book_pages bp ON bp.master_page = e.master_page
            JOIN sources s ON s.book_code = bp.book_code
            ORDER BY e.name ASC, e.id ASC
            """,
        )
        counts[etype] = len(rows)
        for row in rows:
            row["entity_type"] = etype
            mp = row.get("master_page")
            if mp is not None and not row.get("master_ref"):
                row["master_ref"] = f"M-{int(mp):04d}"
            row["master_id"] = row.get("master_ref")
            if etype == "items":
                row["cost"] = row.get("cost_text")
            if etype == "rules" and "name" not in row:
                row["name"] = row.get("title", "")

            name = str(row.get("name") or row.get("title") or "")
            cat = category_for(etype, row)
            excerpt = str(row.get("summary") or row.get("description") or row.get("raw_excerpt") or "")[:180]
            search_index.append({
                "entity_type": etype,
                "slug": row["slug"],
                "name": name,
                "category": cat,
                "book_code": row.get("book_code"),
                "edition": row.get("edition"),
                "master_page": mp,
                "master_id": row.get("master_ref"),
                "megaverse_leak_flag": int(row.get("megaverse_leak_flag") or 0),
                "snippet": excerpt,
            })

        (ENTITIES_DIR / f"{etype}.json").write_text(
            json.dumps(rows, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )

    book_pages_count = con.execute("SELECT COUNT(*) FROM book_pages").fetchone()[0]
    toc_count = con.execute("SELECT COUNT(*) FROM toc_entries").fetchone()[0]
    leaks_count = con.execute("SELECT COUNT(*) FROM book_pages WHERE megaverse_leak_flag = 1").fetchone()[0]

    visual_pages_total = 0
    visual_src = PROJECT_ROOT / "data" / "staging" / "visual_pages.json"
    if visual_src.exists():
        visual_payload = json.loads(visual_src.read_text(encoding="utf-8"))
        visual_pages_total = int(visual_payload.get("visual_pages_total") or len(visual_payload.get("pages") or []))
        (OUT_DIR / "visual_pages.json").write_text(
            json.dumps(visual_payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )

    # Export Wiki Network graph, subject-groups, first-link paths, and inconsistency queue
    import sys
    sys.path.insert(0, str(PROJECT_ROOT / "etl"))
    from wiki_network_engine import build_wiki_network_payload  # noqa: E402

    wiki_meta = {"node_count": 0, "edge_count": 0, "inconsistency_count": 0, "version_hash": ""}
    has_wiki = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='wiki_subject_groups'"
    ).fetchone()
    if has_wiki:
        wiki_payload = build_wiki_network_payload(con)
        wiki_meta = wiki_payload["meta"]
        (OUT_DIR / "wiki_network.json").write_text(
            json.dumps(wiki_payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )

    # Export World Atlas (world_regions, world_maps, world_map_locations)
    world_maps_total = 0
    has_world_maps = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='world_maps'"
    ).fetchone()
    if has_world_maps:
        atlas_regions = query_dicts(con, "SELECT * FROM world_regions ORDER BY sort_order ASC, name ASC")
        for r in atlas_regions:
            if isinstance(r.get("polygon_json"), str):
                try:
                    r["polygon"] = json.loads(r["polygon_json"])
                except json.JSONDecodeError:
                    r["polygon"] = []
            else:
                r["polygon"] = []

        atlas_maps = query_dicts(
            con,
            """
            SELECT m.*, s.short_title AS book_short_title, s.title AS book_title,
                   r.name AS region_name
            FROM world_maps m
            JOIN sources s ON s.book_code = m.book_code
            JOIN world_regions r ON r.slug = m.region_slug
            ORDER BY m.master_page ASC, m.slug ASC
            """,
        )
        loc_links_rows = query_dicts(
            con,
            """
            SELECT wml.map_slug, wml.location_slug AS slug, wml.match_kind,
                   l.name, l.location_type
            FROM world_map_locations wml
            JOIN locations l ON l.slug = wml.location_slug
            ORDER BY CASE wml.match_kind WHEN 'primary_subject' THEN 0 WHEN 'depicted' THEN 1 ELSE 2 END, l.name ASC
            """,
        )
        links_by_map: dict[str, list[dict[str, Any]]] = {}
        for lr in loc_links_rows:
            mslug = str(lr["map_slug"])
            links_by_map.setdefault(mslug, []).append({
                "slug": lr["slug"],
                "name": lr["name"],
                "location_type": lr["location_type"],
                "match_kind": lr["match_kind"],
            })
        labels_by_map: dict[str, list[dict[str, Any]]] = {}
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='world_map_labels'").fetchone():
            for lb in query_dicts(
                con,
                "SELECT map_slug, n, x, y, name, entity_type, entity_slug FROM world_map_labels ORDER BY map_slug, n",
            ):
                labels_by_map.setdefault(str(lb.pop("map_slug")), []).append(lb)
        by_tier: dict[str, int] = {}
        by_book: dict[str, int] = {}
        for m in atlas_maps:
            m["is_color"] = bool(m.get("is_color"))
            m["is_landscape"] = bool(m.get("is_landscape"))
            m["locations"] = links_by_map.get(str(m["slug"]), [])
            m["labels"] = labels_by_map.get(str(m["slug"]), [])
            m["footprint_source"] = m.get("footprint_source") or "legacy"
            t_key = str(m["scale_tier"])
            b_key = str(m["book_code"])
            by_tier[t_key] = by_tier.get(t_key, 0) + 1
            by_book[b_key] = by_book.get(b_key, 0) + 1

        world_maps_total = len(atlas_maps)
        world_atlas_payload = {
            "datum": {
                "code": "PCRS-1",
                "name": "Tristine Meridian & Parallel Grid",
                "miles_per_degree": 60,
                "quad_size_deg": 5,
                "quad_size_mi": 300,
                "world_bounds_mi": {"min_x_mi": -1800, "min_y_mi": -1800, "max_x_mi": 1800, "max_y_mi": 2400},
                "origin_note": "0°00'N, 0°00'E (0 mi E, 0 mi N) at the Lopan–Scarlet Sea Axis; 1 arcminute = 1 Palladium Mile.",
            },
            "summary": {
                "regions_total": len(atlas_regions),
                "maps_total": world_maps_total,
                "books_with_maps": len(by_book),
                "location_links_total": len(loc_links_rows),
                "by_scale_tier": by_tier,
                "by_book": by_book,
            },
            "regions": atlas_regions,
            "maps": atlas_maps,
        }
        (OUT_DIR / "world_maps.json").write_text(
            json.dumps(world_atlas_payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )

    manifest = {
        "stats": {
            "sources": len(sources),
            "book_pages": book_pages_count,
            "toc_entries": toc_count,
            "megaverse_leaks": leaks_count,
            "rules_issues": len(issues),
            "rectifications": len(rectifications),
            "visual_pages": visual_pages_total,
            "world_maps": world_maps_total,
            "wiki_links": wiki_meta["edge_count"],
            "wiki_inconsistencies": wiki_meta["inconsistency_count"],
            "wiki_version": wiki_meta["version_hash"],
            "counts": counts,
        },
        "sources": sources,
        "issues": issues,
        "rectifications": rectifications,
        "crossrefs": crossrefs,
    }
    (OUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    (OUT_DIR / "search_index.json").write_text(
        json.dumps(search_index, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    con.close()

    total_kb = sum(p.stat().st_size for p in OUT_DIR.rglob("*.json")) / 1024
    print(f"Exported static bundle: {sum(counts.values())} entities, {len(issues)} issues, total={total_kb:.1f} KB ({total_kb/1024:.2f} MB)")


if __name__ == "__main__":
    main()
