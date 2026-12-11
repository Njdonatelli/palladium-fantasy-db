"""True-scale map footprints and numbered key labels for the World Atlas.

Run after etl/12 (which resets footprints) and after the plate OCR cache exists:
    data/map_ocr/<slug>.json   tokens from RapidOCR: {t: text, s: score, b: [x0, y0, x1, y1] normalized}

What it does
  1. Scale: finds the printed scale bar ("Scale in Feet  0 120 240") among OCR tokens, fits a line through
     the tick numbers' x positions, and sizes the footprint so the whole plate spans its true width.
     Maps without a readable bar get the median size of measured maps of the same tier (marked estimated).
     Centers never move: only the extent changes, because the anchor point is the best location we have.
  2. Labels: integer tokens on the plate are matched to the numbered key ("98. Victory Restaurant") printed
     near the map in the book. A number is kept only if the key lists it, which filters building-outline noise.
  3. Links: each label links to an entity whose name it contains (e.g. a deity's statue), otherwise to the
     map's own subject article, which carries the full key.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
OCR_DIR = PROJECT_ROOT / "data" / "map_ocr"
DIMS_PATH = PROJECT_ROOT / "data" / "map_images" / "manifest.json"
MIGRATION = PROJECT_ROOT / "db" / "migrations" / "007_map_calibration_labels.up.sql"

FEET_PER_MILE = 5280.0
# Plausible plate widths (miles) per tier; a fit outside these is an OCR misread, not a real scale.
# Only towns and dungeons are recalibrated. Local-area maps run from a keep's environs to whole
# islands and are often page insets, so neither a scale-bar width nor a tier median fits them.
ESTIMATE_TIERS = {"city_town", "dungeon_interior"}
WIDTH_LIMITS_MI = {
    "city_town": (0.05, 20.0),
    "dungeon_interior": (0.003, 5.0),
    "local_area": (0.5, 900.0),
}
KEY_ENTRY_RE = re.compile(r"(?m)^\s*(\d{1,3})\s*(?:\.\)|\.|\))\s+([A-Z\"'][^\n]{1,160})")
INT_TOKEN_RE = re.compile(r"^(\d{1,3})[.,]?$")
# Shop and inn names reuse animal and item words ("Wild Boar Inn"), so only gods and places link by name.
LINK_TYPES = ("deities", "locations")
GENERIC_NAMES = {
    "temple", "the temple", "shrine", "tavern", "inn", "guild", "market", "palace", "castle", "tower",
    "barracks", "stables", "docks", "harbor", "library", "prison", "arena", "cemetery", "graveyard",
    "warehouse", "residence", "private residence", "about the island", "the city", "the town",
    "kingdom", "the kingdom", "black", "island", "the island",
}


def center(b: list[float]) -> tuple[float, float]:
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def _fit(vals: list[int], pos: list[float]) -> tuple[float, float] | None:
    """Least-squares slope of position per unit, plus worst residual; None if not monotonic."""
    if len(vals) < 2 or any(b <= a for a, b in zip(pos, pos[1:])):
        return None
    n = len(vals)
    mv, mp = sum(vals) / n, sum(pos) / n
    den = sum((v - mv) ** 2 for v in vals)
    if den == 0:
        return None
    slope = sum((v - mv) * (q - mp) for v, q in zip(vals, pos)) / den
    if slope <= 0:
        return None
    resid = max(abs(mp + slope * (v - mv) - q) for v, q in zip(vals, pos))
    return slope, resid


def measure_scale(
    tokens: list[dict[str, Any]], printed: str | None, aspect: float = 1650 / 1275
) -> tuple[float, str] | None:
    """Return (plate width in miles, unit) from the scale-bar tick numbers, or None.

    Ticks are grouped into a single row (horizontal bar) or column (vertical bar) so stray digits
    elsewhere on the plate cannot bend the fit; the fit must be near-linear to be trusted.
    """
    best: tuple[float, str] | None = None
    best_key: tuple[float, ...] = (0, -1.0, 0, -1.0)
    printed_ticks = {int(x) for x in re.findall(r"\d+", (printed or "").replace(",", ""))}
    for st in (t for t in tokens if re.search(r"scale", t["t"], re.I)):
        unit_src = f"{st['t']} {printed or ''}".lower()
        unit = "feet" if "feet" in unit_src or "feel" in unit_src else "miles" if "mile" in unit_src else None
        if unit is None:
            continue
        sx, sy = center(st["b"])
        cands: list[tuple[int, float, float]] = []
        for t in tokens:
            m = re.fullmatch(r"\d{1,5}", t["t"].replace(",", ""))
            if m:
                cx, cy = center(t["b"])
                v = int(m.group())
                # A misread tick ("264" for "2640") would poison every row it joins; when the book's
                # bar is known, only its values can be ticks.
                if len(printed_ticks) >= 3 and v not in printed_ticks:
                    continue
                if abs(cy - sy) <= 0.08 and abs(cx - sx) <= 0.3:
                    cands.append((v, cx, cy))
        for axis in (0, 1):  # 0: horizontal bar, ticks share y; 1: vertical bar, ticks share x
            for anchor in cands:
                row = [c for c in cands if abs((c[2] if axis == 0 else c[1]) - (anchor[2] if axis == 0 else anchor[1])) < 0.008]
                by_val: dict[int, float] = {}
                for v, cx, cy in row:
                    by_val.setdefault(v, cx if axis == 0 else cy)
                vals = sorted(by_val)
                fit = _fit(vals, [by_val[v] for v in vals])
                if fit is None:
                    # vertical bars can run bottom-to-top
                    fit = _fit(vals, [-by_val[v] for v in vals]) if axis == 1 else None
                if fit is None or fit[1] > 0.012:
                    continue
                # Two ticks can line up by accident; accept them only when the book's printed bar has them.
                if len(vals) < 3 and not (printed_ticks and set(vals) <= printed_ticks):
                    continue
                # Room numbers (23, 24, 25...) line up like ticks; no bar in feet steps by 1.
                if unit == "feet" and len(vals) >= 3 and all(b - a == 1 for a, b in zip(vals, vals[1:])):
                    continue
                span_units = 1.0 / fit[0]
                width_units = span_units if axis == 0 else span_units / aspect
                # The real bar sits right beside its "Scale" label; stray number rows sit further off.
                off = abs(sum((c[2] if axis == 0 else c[1]) for c in row) / len(row) - (sy if axis == 0 else sx))
                key = (min(len(vals), 3), -round(off, 2), len(vals), -fit[1])
                if key > best_key:
                    best_key = key
                    best = (width_units / FEET_PER_MILE if unit == "feet" else width_units, unit)
    return best


def parse_key_runs(pages: list[tuple[int, str]]) -> list[list[tuple[int, int, str]]]:
    """Split numbered key entries into runs of increasing numbers; a drop in numbering starts a new key."""
    runs: list[list[tuple[int, int, str]]] = []
    cur: list[tuple[int, int, str]] = []
    for mp, text in pages:
        for m in KEY_ENTRY_RE.finditer(text or ""):
            n = int(m.group(1))
            if n == 0:  # map keys start at 1; a "0." line is an OCR split of "10." and so on
                continue
            name = re.split(r"(?<=[a-z\)])[.;:](?:\s|$)", m.group(2).strip())[0].strip().rstrip(",")
            if cur and not (cur[-1][0] < n <= cur[-1][0] + 4):
                runs.append(cur)
                cur = []
            cur.append((n, mp, name[:120]))
    if cur:
        runs.append(cur)
    return [r for r in runs if len(r) >= 3]


def build_entity_index(con: sqlite3.Connection) -> list[tuple[re.Pattern[str], str, str, str]]:
    index: list[tuple[re.Pattern[str], str, str, str]] = []
    for et in LINK_TYPES:
        for slug, name in con.execute(f"SELECT slug, name FROM {et}"):  # noqa: S608 - fixed table names
            nm = (name or "").strip()
            if len(nm) < 5 or nm.lower() in GENERIC_NAMES or not nm[0].isupper():
                continue
            index.append((re.compile(rf"\b{re.escape(nm)}\b"), et, str(slug), nm))
    # Longest names first so "Zandragal the Red" beats "Zandragal".
    index.sort(key=lambda r: -len(r[3]))
    return index


def run(dry_run: bool = False) -> dict[str, Any]:
    con = sqlite3.connect(str(DB_PATH))
    con.executescript(MIGRATION.read_text(encoding="utf-8"))
    cols = {r[1] for r in con.execute("PRAGMA table_info(world_maps)")}
    if "footprint_source" not in cols:
        con.execute("ALTER TABLE world_maps ADD COLUMN footprint_source TEXT DEFAULT 'legacy'")

    dims = json.loads(DIMS_PATH.read_text(encoding="utf-8")).get("dimensions", {})
    maps = con.execute(
        """SELECT slug, scale_tier, printed_scale_text, center_x_mi, center_y_mi, master_page, book_code
           FROM world_maps WHERE scale_tier IN ('city_town','dungeon_interior','local_area')"""
    ).fetchall()
    subject = {
        r[0]: r[1]
        for r in con.execute(
            """SELECT map_slug, location_slug FROM world_map_locations
               ORDER BY CASE match_kind WHEN 'primary_subject' THEN 0 WHEN 'depicted' THEN 1 ELSE 2 END DESC"""
        )
    }
    entity_index = build_entity_index(con)
    loc_by_name: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for lslug, lname in con.execute("SELECT slug, name FROM locations"):
        loc_by_name[(lname or "").strip().lower()].append((str(lslug), str(lslug).rsplit("-", 1)[-1].upper()))
    titles = dict(con.execute("SELECT slug, title FROM world_maps"))
    for mslug, title in titles.items():
        if mslug in subject:
            continue
        # Prefer the same book's article, else any book's, for maps the aggregator left unlinked.
        cands = loc_by_name.get(re.split(r"[:·(]", str(title))[0].strip().lower(), [])
        if cands:
            book = mslug.rsplit("-", 2)[-2].upper()
            subject[mslug] = next((c[0] for c in cands if c[1] == book), cands[0][0])

    measured: dict[str, float] = {}
    tier_widths: dict[str, list[float]] = defaultdict(list)
    ocr_cache: dict[str, dict[str, Any]] = {}
    for slug, tier, printed, *_ in maps:
        f = OCR_DIR / f"{slug}.json"
        if not f.exists():
            continue
        ocr_cache[slug] = json.loads(f.read_text(encoding="utf-8"))
        d = dims.get(slug, {"width": 1275, "height": 1650})
        res = measure_scale(ocr_cache[slug]["tokens"], printed, d["height"] / d["width"])
        if res is None:
            continue
        lo, hi = WIDTH_LIMITS_MI[tier]
        if lo <= res[0] <= hi:
            measured[slug] = res[0]
            tier_widths[tier].append(res[0])

    tier_median = {t: statistics.median(v) for t, v in tier_widths.items() if v}
    label_rows: list[tuple[Any, ...]] = []
    stats: dict[str, Any] = defaultdict(int)
    for slug, tier, printed, cx, cy, master_page, book in maps:
        d = dims.get(slug, {"width": 1275, "height": 1650})
        aspect = d["height"] / d["width"]
        src = None
        if tier not in ESTIMATE_TIERS:
            # Local-area maps are often small insets on a text page: the scale bar gives the page's
            # width, not the map's, so their hand-placed footprints stay.
            pass
        elif slug in measured:
            w, src = measured[slug], "printed_scale"
        elif tier in ESTIMATE_TIERS and tier in tier_median and slug in ocr_cache:
            w, src = tier_median[tier], "tier_estimate"
        if src is None:
            stats["unchanged"] += 1
        else:
            h = w * aspect
            stats[src] += 1
            if not dry_run:
                con.execute(
                    """UPDATE world_maps SET min_x_mi=?, max_x_mi=?, min_y_mi=?, max_y_mi=?, footprint_source=?
                       WHERE slug=?""",
                    (cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2, src, slug),
                )

        ocr = ocr_cache.get(slug)
        if not ocr:
            continue
        found: dict[int, list[tuple[float, float, float]]] = defaultdict(list)
        for t in ocr["tokens"]:
            m = INT_TOKEN_RE.fullmatch(t["t"].strip())
            if not m:
                continue
            x, y = center(t["b"])
            n = int(m.group(1))
            if n == 0:  # scale-bar origin, never a key number
                continue
            if any(abs(x - px) < 0.012 and abs(y - py) < 0.012 for px, py, _ in found[n]):
                continue
            found[n].append((x, y, t["s"]))
        if not found:
            continue
        pages = con.execute(
            """SELECT master_page, COALESCE(NULLIF(raw_text,''), reocr_text, legacy_raw_text) FROM book_pages
               WHERE book_code=? AND master_page BETWEEN ? AND ? ORDER BY master_page""",
            (book, master_page - 4, master_page + 8),
        ).fetchall()
        runs = parse_key_runs(pages)
        on_map = set(found)

        def run_score(r: list[tuple[int, int, str]]) -> float:
            nums = {e[0] for e in r}
            dist = min(abs(e[1] - master_page) for e in r)
            return len(nums & on_map) - 0.5 * dist - (0.25 if r[0][1] < master_page else 0)

        key: dict[int, tuple[int, str]] = {}
        for r in sorted(runs, key=run_score):
            for n, mp, name in r:
                key[n] = (mp, name)  # better-scoring runs are applied last and win
        if not key or len(on_map & set(key)) < max(3, 0.3 * len(on_map)):
            stats["no_key_match"] += 1
            continue
        stats["maps_labelled"] += 1
        for n, occ in found.items():
            if n not in key:
                continue
            kp, name = key[n]
            et = es = kind = None
            for pat, etype, eslug, _nm in entity_index:
                if pat.search(name):
                    et, es, kind = etype, eslug, "named_entity"
                    break
            if es is None and slug in subject:
                et, es, kind = "locations", subject[slug], "map_subject"
            for x, y, score in occ[:3]:
                label_rows.append((slug, n, round(x, 4), round(y, 4), name, kp, et, es, kind, score))
                stats["labels"] += 1
                stats[f"link_{kind}"] += 1

    if not dry_run:
        con.execute("DELETE FROM world_map_labels")
        con.executemany(
            """INSERT INTO world_map_labels
               (map_slug, n, x, y, name, key_master_page, entity_type, entity_slug, link_kind, ocr_score)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            label_rows,
        )
        con.commit()
    con.close()
    stats["tier_median_width_mi"] = {k: round(v, 3) for k, v in tier_median.items()}
    stats["ocr_maps"] = len(ocr_cache)
    return dict(stats)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    print(json.dumps(run(dry_run=args.dry_run), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
