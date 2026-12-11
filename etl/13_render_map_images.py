"""Render local-only (gitignored) actual scanned map plates & world basemaps for the 2D World Atlas.

Reads `world_maps` and `sources` from `data/palladium_fantasy.db` and renders:
  - data/map_images/thumbs/<slug>.webp   (crisp <= 360px thumbnails for all 292 source maps)
  - data/map_images/full/<slug>.webp     (150 DPI high-resolution plates for zoom/pan inspection)
  - data/map_images/basemaps/b26-color.webp   (B26 p.13 C. Gleba 2012 Color World Map, cropped)
  - data/map_images/basemaps/b26-relief.webp  (B26 p.14 Watercolor Relief World Map, cropped)
  - data/map_images/basemaps/b01-ink.webp     (B01 p.288 Map of the Known World, cropped)
  - data/map_images/manifest.json        (metadata & PCRS-1 basemap registration rects)

Copyright safety:
  - Output lives exclusively under `data/map_images/`, which is gitignored and never
    committed or uploaded to public GitHub Pages.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import pymupdf
from PIL import Image, ImageDraw

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
OUT_ROOT = PROJECT_ROOT / "data" / "map_images"
COMPENDIUM_ROOT = Path(
    os.environ.get(
        "PFRPG_COMPENDIUM_ROOT",
        str(PROJECT_ROOT.parent / "palladium-fantasy-compendium"),
    )
)
SOURCES_DIR = COMPENDIUM_ROOT / "sources"

# Official world basemaps cropped to landmass/ocean frame and registered in PCRS-1 miles.
# svg_x = min_x_mi, svg_y = -max_y_mi, svg_w = max_x_mi - min_x_mi, svg_h = max_y_mi - min_y_mi
BASEMAP_SPECS: list[dict[str, Any]] = [
    {
        "id": "b26-color",
        "label": "Color Atlas (GM Kit)",
        "book_code": "B26",
        "src_pdf_page": 13,
        "crop_frac": (0.024, 0.024, 0.976, 0.968),
        "bounds": {
            "min_x_mi": -2100,
            "max_x_mi": 1816,
            "min_y_mi": -1554,
            "max_y_mi": 1424,
        },
        "attribution": "B26 p.13 — Color Map of the Known World (C. Gleba, 2012 GM Kit)",
    },
    {
        "id": "b26-relief",
        "label": "Terrain Relief (GM Kit)",
        "book_code": "B26",
        "src_pdf_page": 14,
        "crop_frac": (0.0, 0.16, 1.0, 0.91),
        "bounds": {
            "min_x_mi": -1737,
            "max_x_mi": 1758,
            "min_y_mi": -1539,
            "max_y_mi": 1439,
        },
        "attribution": "B26 p.14 — Unlabeled Relief Map of the Known World (2012 GM Kit)",
    },
    {
        "id": "b01-ink",
        "label": "Classic Ink (Main 2e)",
        "book_code": "B01",
        "src_pdf_page": 288,
        "crop_frac": (0.036, 0.195, 0.964, 0.915),
        "bounds": {
            "min_x_mi": -1718,
            "max_x_mi": 1685,
            "min_y_mi": -1573,
            "max_y_mi": 1490,
        },
        "attribution": "B01 p.288 (printed p.287) — Map of the Known World (K. Siembieda)",
    },
    {
        # Registered by least-squares fit of 6 landmarks (Bizantium, Floenry Isles, Zy, Isle of the
        # Cyclops, Lopan, Phi) against b26-relief; residuals ~50 mi. Crop stays inside the frame so the
        # purchaser stamp printed below the art is never rendered.
        "id": "b25-color",
        "label": "Bizantium Color Map (2013)",
        "book_code": "B25",
        "src_pdf_page": 198,
        "crop_frac": (0.0761, 0.0352, 0.9239, 0.7345),
        "bounds": {
            "min_x_mi": -1935,
            "max_x_mi": 1816,
            "min_y_mi": -1479,
            "max_y_mi": 1979,
        },
        "attribution": "B25 back cover — Palladium Map of the Known World (Tad Davis, 2013)",
    },
]


def pixmap_to_pil(pix: pymupdf.Pixmap) -> Image.Image:
    if pix.n >= 4:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def blank_purchaser_stamp(page: pymupdf.Page, img: Image.Image) -> int:
    """White out the store's per-purchaser watermark line ("Name (Order #...)") on a rendered page.

    The stamp carries a buyer's name and order number, so it must never reach a published plate.
    Returns the number of lines blanked.
    """
    sx, sy = img.width / page.rect.width, img.height / page.rect.height
    draw = ImageDraw.Draw(img)
    hits = 0
    for x0, y0, x1, y1, text, *_ in page.get_text("blocks"):
        if "(Order #" in text:
            draw.rectangle([x0 * sx - 4, y0 * sy - 4, x1 * sx + 4, y1 * sy + 4], fill="white")
            hits += 1
    return hits


def render_all(
    db_path: Path = DB_PATH,
    sources_dir: Path = SOURCES_DIR,
    out_root: Path = OUT_ROOT,
    dpi: int = 150,
    thumb_max_w: int = 360,
    force: bool = False,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    thumbs_dir = out_root / "thumbs"
    full_dir = out_root / "full"
    basemaps_dir = out_root / "basemaps"
    for d in (thumbs_dir, full_dir, basemaps_dir):
        d.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(db_path))
    try:
        source_files: dict[str, Path] = {
            str(bk): sources_dir / str(fn)
            for bk, fn in conn.execute("SELECT book_code, filename FROM sources").fetchall()
        }
        maps_rows = conn.execute(
            """
            SELECT slug, book_code, src_pdf_page, master_page, is_landscape
            FROM world_maps
            ORDER BY book_code, src_pdf_page, slug
            """
        ).fetchall()
    finally:
        conn.close()

    # 1. Render cropped high-res official world basemaps
    basemaps_meta: list[dict[str, Any]] = []
    for spec in BASEMAP_SPECS:
        pdf_path = source_files.get(spec["book_code"])
        if not pdf_path or not pdf_path.exists():
            continue
        out_path = basemaps_dir / f"{spec['id']}.webp"
        with pymupdf.open(str(pdf_path)) as doc:
            page = doc[spec["src_pdf_page"] - 1]
            pix = page.get_pixmap(dpi=200, alpha=False)
            img = pixmap_to_pil(pix)
        x0f, y0f, x1f, y1f = spec["crop_frac"]
        w, h = img.size
        cropped = img.crop((int(w * x0f), int(h * y0f), int(w * x1f), int(h * y1f)))
        cropped.save(out_path, format="WEBP", quality=86, method=4)
        basemaps_meta.append(
            {
                "id": spec["id"],
                "label": spec["label"],
                "book_code": spec["book_code"],
                "src_pdf_page": spec["src_pdf_page"],
                "width": cropped.width,
                "height": cropped.height,
                "bounds": spec["bounds"],
                "attribution": spec["attribution"],
            }
        )

    # 2. Render all 292 source map plates grouped by PDF (open each PDF only once)
    by_book: dict[str, list[tuple[str, int, int, int]]] = defaultdict(list)
    for slug, bk, src_p, mp, is_land in maps_rows:
        by_book[str(bk)].append((str(slug), int(src_p), int(mp), int(is_land or 0)))

    rendered = 0
    skipped = 0
    missing_books: list[str] = []
    map_dims: dict[str, dict[str, int]] = {}

    for bk, items in sorted(by_book.items()):
        pdf_path = source_files.get(bk)
        if not pdf_path or not pdf_path.exists():
            missing_books.append(bk)
            continue

        # Cache rendered PIL image per (bk, src_pdf_page) when multiple maps share a page
        page_cache: dict[int, Image.Image] = {}
        with pymupdf.open(str(pdf_path)) as doc:
            for slug, src_p, _mp, _is_land in items:
                full_path = full_dir / f"{slug}.webp"
                thumb_path = thumbs_dir / f"{slug}.webp"
                if not force and full_path.exists() and thumb_path.exists():
                    with Image.open(full_path) as existing:
                        map_dims[slug] = {"width": existing.width, "height": existing.height}
                    skipped += 1
                    continue

                img = page_cache.get(src_p)
                if img is None:
                    page = doc[src_p - 1]
                    pix = page.get_pixmap(dpi=dpi, alpha=False)
                    img = pixmap_to_pil(pix)
                    blank_purchaser_stamp(page, img)
                    page_cache[src_p] = img

                img.save(full_path, format="WEBP", quality=82, method=4)
                map_dims[slug] = {"width": img.width, "height": img.height}

                # Crisp thumbnail
                ratio = min(1.0, thumb_max_w / max(1, img.width))
                tw = max(1, int(round(img.width * ratio)))
                th = max(1, int(round(img.height * ratio)))
                thumb = img.resize((tw, th), Image.Resampling.LANCZOS)
                thumb.save(thumb_path, format="WEBP", quality=76, method=4)
                rendered += 1

    manifest = {
        "total_maps": len(maps_rows),
        "rendered_images": len(map_dims),
        "dpi": dpi,
        "thumb_max_w": thumb_max_w,
        "basemaps": basemaps_meta,
        "dimensions": map_dims,
    }
    (out_root / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )

    total_bytes = sum(p.stat().st_size for p in out_root.rglob("*.webp"))
    return {
        "total_maps": len(maps_rows),
        "rendered": rendered,
        "skipped": skipped,
        "missing_books": missing_books,
        "basemaps_count": len(basemaps_meta),
        "total_mb": round(total_bytes / (1024 * 1024), 2),
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Render local WebP plates & basemaps for World Atlas.")
    parser.add_argument("--dpi", type=int, default=150)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    summary = render_all(dpi=args.dpi, force=args.force)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
