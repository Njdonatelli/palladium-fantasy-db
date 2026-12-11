"""Build raster pyramids so the World Atlas can zoom from the whole world down to a single building.

Outputs (local, gitignored under data/map_images/, then mirrored to web/public/data/map_images/):
  - tiles/<basemap_id>/<z>/<col>_<row>.webp  512 px tile pyramid per world basemap (z=0 is coarsest)
  - mid/<slug>.webp                           ~900 px middle level between 360 px thumbs and 150 DPI plates
  - manifest.json                             basemaps gain a "pyramid" block; plates gain "levels"

Why tiles for basemaps only: a single basemap rendered at 400 DPI is ~4,000 px wide, too heavy to load
whole on a phone. Plates are one printed page each (1275x1650 at 150 DPI), so a 3-level
thumb/mid/full ladder is enough and avoids thousands of tiny files on GitHub Pages.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any

import pymupdf
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("render13", PROJECT_ROOT / "etl" / "13_render_map_images.py")
render13 = importlib.util.module_from_spec(_spec)  # type: ignore[arg-type]
_spec.loader.exec_module(render13)  # type: ignore[union-attr]

DB_PATH: Path = render13.DB_PATH
OUT_ROOT: Path = render13.OUT_ROOT
SOURCES_DIR: Path = render13.SOURCES_DIR
WEB_ROOT = PROJECT_ROOT / "web" / "public" / "data" / "map_images"
TILE = 512
BASEMAP_DPI = 400
MID_MAX_W = 900


def build_tile_pyramid(img: Image.Image, out_dir: Path) -> list[dict[str, int]]:
    """Halve the image until it fits one tile; z=0 is the coarsest level."""
    levels: list[Image.Image] = [img]
    while max(levels[-1].size) > TILE:
        prev = levels[-1]
        levels.append(prev.resize((max(1, prev.width // 2), max(1, prev.height // 2)), Image.Resampling.LANCZOS))
    levels.reverse()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    meta: list[dict[str, int]] = []
    for z, lvl in enumerate(levels):
        cols, rows = math.ceil(lvl.width / TILE), math.ceil(lvl.height / TILE)
        zdir = out_dir / str(z)
        zdir.mkdir(parents=True, exist_ok=True)
        for r in range(rows):
            for c in range(cols):
                box = (c * TILE, r * TILE, min(lvl.width, (c + 1) * TILE), min(lvl.height, (r + 1) * TILE))
                lvl.crop(box).save(zdir / f"{c}_{r}.webp", format="WEBP", quality=84, method=4)
        meta.append({"z": z, "width": lvl.width, "height": lvl.height, "cols": cols, "rows": rows})
    return meta


def build(force: bool = False) -> dict[str, Any]:
    manifest_path = OUT_ROOT / "manifest.json"
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))

    conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    source_files = {str(bk): SOURCES_DIR / str(fn) for bk, fn in conn.execute("SELECT book_code, filename FROM sources")}
    conn.close()

    basemaps_meta: list[dict[str, Any]] = []
    for spec in render13.BASEMAP_SPECS:
        pdf_path = source_files.get(spec["book_code"])
        if not pdf_path or not pdf_path.exists():
            print(f"skip basemap {spec['id']}: source PDF missing", file=sys.stderr)
            continue
        tiles_dir = OUT_ROOT / "tiles" / spec["id"]
        flat_path = OUT_ROOT / "basemaps" / f"{spec['id']}.webp"
        with pymupdf.open(str(pdf_path)) as doc:
            pix = doc[spec["src_pdf_page"] - 1].get_pixmap(dpi=BASEMAP_DPI, alpha=False)
            img = render13.pixmap_to_pil(pix)
        x0f, y0f, x1f, y1f = spec["crop_frac"]
        w, h = img.size
        img = img.crop((int(w * x0f), int(h * y0f), int(w * x1f), int(h * y1f)))
        levels = build_tile_pyramid(img, tiles_dir) if force or not tiles_dir.exists() else json.loads(
            (tiles_dir / "levels.json").read_text(encoding="utf-8")
        )
        (tiles_dir / "levels.json").write_text(json.dumps(levels), encoding="utf-8")
        # The flat image stays as the always-loaded coarse layer and as a fallback for old clients.
        flat = img.resize((img.width // 2, img.height // 2), Image.Resampling.LANCZOS)
        flat_path.parent.mkdir(parents=True, exist_ok=True)
        flat.save(flat_path, format="WEBP", quality=86, method=4)
        basemaps_meta.append(
            {
                "id": spec["id"],
                "label": spec["label"],
                "book_code": spec["book_code"],
                "src_pdf_page": spec["src_pdf_page"],
                "width": flat.width,
                "height": flat.height,
                "bounds": spec["bounds"],
                "attribution": spec["attribution"],
                "pyramid": {"tile": TILE, "levels": levels},
            }
        )
        print(f"basemap {spec['id']}: {img.width}x{img.height}, {len(levels)} levels")

    mid_dir = OUT_ROOT / "mid"
    mid_dir.mkdir(parents=True, exist_ok=True)
    made = 0
    for full_path in sorted((OUT_ROOT / "full").glob("*.webp")):
        out = mid_dir / full_path.name
        if out.exists() and not force:
            continue
        with Image.open(full_path) as im:
            ratio = min(1.0, MID_MAX_W / im.width)
            im.convert("RGB").resize(
                (max(1, round(im.width * ratio)), max(1, round(im.height * ratio))), Image.Resampling.LANCZOS
            ).save(out, format="WEBP", quality=80, method=4)
        made += 1

    manifest["basemaps"] = basemaps_meta
    manifest["levels"] = {"thumb": manifest.get("thumb_max_w", 360), "mid": MID_MAX_W, "full": "150dpi"}
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {"basemaps": len(basemaps_meta), "mid_made": made}


def mirror_to_web() -> None:
    """Copy the pyramid outputs the static Pages build serves."""
    for sub in ("tiles", "mid", "basemaps"):
        src = OUT_ROOT / sub
        dst = WEB_ROOT / sub
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
    shutil.copy2(OUT_ROOT / "manifest.json", WEB_ROOT / "manifest.json")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-mirror", action="store_true")
    args = ap.parse_args()
    print(json.dumps(build(force=args.force)))
    if not args.no_mirror:
        mirror_to_web()
    return 0


if __name__ == "__main__":
    sys.exit(main())
