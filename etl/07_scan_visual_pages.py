"""Scan all 23 Palladium Fantasy Master Compendium PDFs (plus optional Vault 2.0 PDFs)
to identify and classify visual pages (covers, maps, full-page art, illustrated plates,
character sheets, diagrams, ads/catalogs, blank pages, and OCR-suspect pages).

Outputs:
  - data/staging/visual_pages.json     (structured catalog for B01..B23)
  - reports/visual_pages_catalog.md    (human-readable audit report, gitignored)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf

PROJECT_ROOT = Path(__file__).resolve().parent.parent
COMPENDIUM_ROOT = Path(
    os.environ.get(
        "PFRPG_COMPENDIUM_ROOT",
        str(PROJECT_ROOT.parent / "palladium-fantasy-compendium"),
    )
)
SOURCES_DIR = COMPENDIUM_ROOT / "sources"
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
STAGING_OUT = PROJECT_ROOT / "data" / "staging" / "visual_pages.json"
REPORT_OUT = PROJECT_ROOT / "reports" / "visual_pages_catalog.md"

MAP_RE = re.compile(
    r"\b(?:map of|world map|regional map|city map|island map|kingdom map|continental map|"
    r"floor\s*plan|dungeon\s*map|castle\s*map|area\s*map|village\s*map|town\s*map|"
    r"scale\s+in\s+(?:miles|yards|feet)|"
    r"\d+\s+miles\s+per\s+inch|compass\s+rose|key\s+to\s+(?:the\s+)?map|trade\s+routes\s+map|"
    r"stronghold\s+level\s+(?:one|two|three|\d)|lower\s+mine-?shafts|south-?end\s+of\s+the\s+complex|"
    r"caravan\s+rest\s+area|0(?:\s+\d+){2,6}\s+(?:km|miles|feet)|"
    r"0\s+feet[\s\S]{0,60}\d[\d,]*\s+feet|steve\s+edwards[\s\S]{0,60}north|"
    r"tombs\s+of\s+gersidi\s*-\s*(?:ground|first|second|third)\s+level|"
    r"village\s+square[\s\S]{0,40}\b\d+\b|grand\s+valley[\s\S]{0,80}orgod's\s+backbone|"
    r"populated\s+areas[\s\S]{0,80}humans\s+75%|bizantium\s+islands[\s\S]{0,80}scale\s+in\s+miles|"
    r"edge\s+of\s+the\s+world[\s\S]{0,120}great\s+ice\s+shelf)\b",
    re.IGNORECASE,
)
MAP_SCALE_BAR_RE = re.compile(
    r"\b(?:scale\s+in\s+(?:miles|yards|feet)|0(?:\s+\d+){2,6}\s+(?:km|miles|feet)|"
    r"0\s+feet[\s\S]{0,60}\d[\d,]*\s+feet)\b",
    re.IGNORECASE,
)
MAP_TITLE_RE = re.compile(r"\bmaps?\b|\bfloor\s*plans?\b|\blayout\b", re.IGNORECASE)
CHAR_SHEET_RE = re.compile(
    r"\b(?:character\s+sheet|record\s+sheet|player\s+character\s+sheet|"
    r"character\s+record|hit\s+points\s*_{2,}|s\.d\.c\.\s*_{2,}|"
    r"name:\s*_{3,}.*alignment:\s*_{3,}|pantheon:\s*deity:\s*church\s+resources:)\b",
    re.IGNORECASE | re.DOTALL,
)
EXPERIENCE_TABLE_RE = re.compile(
    r"(?:\bexperience\s+tables?\b|1\s+0,000\s*-\s*2,\d{3}\s+2\s+2,\d{3})",
    re.IGNORECASE,
)
AD_CATALOG_RE = re.compile(
    r"(?:\b(?:order\s+form|mail\s+order|palladium\s+books\s+catalog|"
    r"available\s+from\s+palladium|other\s+palladium\s+books|"
    r"catalog\s+of\s+books|send\s+check\s+or\s+money\s+order|"
    r"shipping\s+and\s+handling|credit\s+card\s+orders|visit\s+our\s+web\s*site|"
    r"palladiumbooks\.com\s+.*order|robotech|macross|rpg\s+tactics|"
    r"zombie\s+apocalypse|imagine\s+earth\s+transformed|harmony\s+gold|"
    r"cat\.?\s*no\.?\s*\d{4,})\b|rifts®|robot[*äae]ch)",
    re.IGNORECASE,
)
TOC_PAGE_RE = re.compile(
    r"(?:^\s*(?:table\s+of\s+contents|contents|quick\s+find)\b|\.{4,}\s*\d{1,3}\b)",
    re.IGNORECASE | re.MULTILINE,
)
DIAGRAM_RE = re.compile(
    r"\b(?:diagram|heraldry|banners?\s+of|crests?\s+of|magic\s+circles?\s+diagram|"
    r"diabolist\s+wards?|protection\s+circles?|summoning\s+circles?|"
    r"ship\s+layout|deck\s+plan|weapon\s+illustrations?|armor\s+illustrations?)\b",
    re.IGNORECASE,
)
WORD_RE = re.compile(r"[A-Za-z]{2,}")


def analyze_page_raster(page: pymupdf.Page, dpi: int = 36) -> dict[str, Any]:
    """Render a PDF page at low DPI and compute visual/color/ink/texture metrics."""
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)

    # Crop outer 4% border margin to avoid scan edge shadows
    h, w, _ = arr.shape
    y0, y1 = max(1, int(h * 0.04)), max(2, int(h * 0.96))
    x0, x1 = max(1, int(w * 0.04)), max(2, int(w * 0.96))
    inner = arr[y0:y1, x0:x1]

    # Luminance & dark ink ratio
    gray = (
        0.299 * inner[:, :, 0].astype(np.float32)
        + 0.587 * inner[:, :, 1].astype(np.float32)
        + 0.114 * inner[:, :, 2].astype(np.float32)
    )
    ink_ratio = float(np.mean(gray < 175.0))
    heavy_dark_ratio = float(np.mean(gray < 80.0))

    # Color saturation (robust against uniform yellowed/sepia paper tint)
    ch_max = inner.max(axis=2).astype(np.int16)
    ch_min = inner.min(axis=2).astype(np.int16)
    spread = ch_max - ch_min
    # Estimate global paper chroma median and look for genuinely colored ink/art pixels
    med_spread = float(np.median(spread))
    color_mask = (spread > max(38.0, med_spread + 24.0)) & (ch_max > 45)
    color_ratio = float(np.mean(color_mask))

    # 8x6 block ink distribution (detects large shaded art blocks vs uniform prose)
    ih, iw = gray.shape
    bh, bw = max(1, ih // 8), max(1, iw // 6)
    heavy_art_blocks = 0
    populated_blocks = 0
    for r in range(8):
        for c in range(6):
            blk = gray[r * bh : (r + 1) * bh, c * bw : (c + 1) * bw]
            b_ink = float(np.mean(blk < 175.0))
            if b_ink >= 0.03:
                populated_blocks += 1
            if b_ink >= 0.30:
                heavy_art_blocks += 1

    # Horizontal row-projection periodicity (prose has many sharp white/dark horizontal text rows)
    row_ink = np.mean(gray < 175.0, axis=1)
    row_diff = float(np.mean(np.abs(np.diff(row_ink)))) if len(row_ink) > 1 else 0.0

    return {
        "ink_ratio": round(ink_ratio, 4),
        "heavy_dark_ratio": round(heavy_dark_ratio, 4),
        "color_ratio": round(color_ratio, 4),
        "is_color": bool(color_ratio >= 0.035),
        "heavy_art_blocks": int(heavy_art_blocks),
        "populated_blocks": int(populated_blocks),
        "row_diff": round(row_diff, 4),
        "aspect_ratio": round(w / max(h, 1), 3),
        "is_landscape": bool(w > h * 1.08),
    }


def classify_visual_page(
    *,
    src_pdf_page: int,
    page_count: int,
    raw_text: str,
    toc_titles: list[str],
    metrics: dict[str, Any],
) -> tuple[str | None, str]:
    """Classify whether a page is a notable visual page.

    Returns (visual_type_or_None, reason_or_caption).
    Returns (None, '') for standard prose pages without dominant visual role.
    """
    text = (raw_text or "").strip()
    words = WORD_RE.findall(text)
    word_count = len(words)
    toc_str = " · ".join(toc_titles)
    combined = f"{toc_str}\n{text[:1500]}"

    ink = metrics["ink_ratio"]
    heavy_blocks = metrics["heavy_art_blocks"]
    is_color = metrics["is_color"]

    # First meaningful line as caption
    first_line = ""
    for ln in text.splitlines():
        cleaned = re.sub(r"\s+", " ", ln).strip()
        if len(cleaned) >= 3 and not cleaned.isdigit():
            first_line = cleaned[:110]
            break
    caption = toc_str[:120] if toc_str else first_line

    # 1. Covers
    if src_pdf_page == 1:
        return "front_cover", caption or "Front Cover"
    if src_pdf_page == page_count:
        return "back_cover", caption or "Back Cover"

    # 2. Blank / Flyleaf pages
    if ink < 0.012 and word_count < 20:
        return "blank_divider", caption or "Blank / Flyleaf Page"

    # 3. Character / Record sheets
    if CHAR_SHEET_RE.search(combined) and word_count < 420:
        return "character_sheet", caption or "Character / Record Sheet"

    # 4. Back-of-book / front-matter Ads & Catalogs (checked BEFORE maps/color_plate so color ad inserts classify accurately)
    near_edge = src_pdf_page <= 5 or src_pdf_page >= max(1, page_count - 12)
    if near_edge and AD_CATALOG_RE.search(combined) and (word_count < 600 or heavy_blocks >= 6 or is_color):
        return "ad_catalog", caption or "Palladium Books Catalog / Advertisement"

    # 5. Front-matter Table of Contents / Quick Find pages are index text, not maps or art plates
    is_front_toc = src_pdf_page <= 12 and bool(
        TOC_PAGE_RE.search(text[:1200]) or re.search(r"\b(?:contents|quick find)\b", toc_str, re.IGNORECASE)
    )
    if is_front_toc and not is_color:
        return None, ""

    # 6. Maps & Floor Plans (including half-page embedded maps with explicit scale bars on prose pages)
    has_map_cue = bool(MAP_RE.search(combined) or MAP_TITLE_RE.search(toc_str))
    has_scale_bar_embedded = bool(MAP_SCALE_BAR_RE.search(text) and word_count < 1400)
    has_numbered_city_key = bool(
        word_count < 90
        and re.search(r"\bNorth\b", text)
        and len(re.findall(r"(?m)^\s*\d{1,2}[a-d]?\s*$", text)) >= 10
    )
    if (
        (has_map_cue and (word_count < 520 or is_color or heavy_blocks >= 6 or metrics["is_landscape"]))
        or has_scale_bar_embedded
        or has_numbered_city_key
    ):
        return "map", caption or "Map / Floor Plan"

    # 7. Full-color interior plates (maps/art printed in color)
    if is_color and src_pdf_page not in (1, page_count):
        if word_count < 280 or heavy_blocks >= 8:
            return "color_plate", caption or "Full-Color Interior Plate"

    # 8. Diagrams / Heraldry / Runes / Weapon-Armor visual charts / Experience Tables
    if EXPERIENCE_TABLE_RE.search(combined) and word_count < 160 and ink >= 0.03:
        return "diagram_chart", caption or "Experience / Reference Table"
    if DIAGRAM_RE.search(combined) and word_count < 260 and ink >= 0.04:
        return "diagram_chart", caption or "Diagram / Visual Reference Chart"

    # 8. Pure / near-pure full-page artwork vs OCR-suspect page
    if word_count < 40 and ink >= 0.02:
        # Distinguish a full-page prose scan that missed OCR (low heavy_blocks, high uniform populated_blocks, no color)
        if not is_color and heavy_blocks <= 2 and metrics["populated_blocks"] >= 30 and metrics["row_diff"] >= 0.045:
            return "ocr_suspect_visual", caption or "Low-text page with prose-like density (check OCR)"
        return "full_page_art", caption or "Full-Page Illustration / Splash Plate"

    # 9. Heavy illustrated plate with short title / caption / intro
    if word_count < 140 and (ink >= 0.055 or heavy_blocks >= 5):
        return "illustrated_plate", caption or "Illustrated Plate / Section Splash"

    # 10. Landscape spread / map / visual chart with moderate text
    if metrics["is_landscape"] and word_count < 300 and ink >= 0.04:
        return "map", caption or "Landscape Visual Spread / Map"

    return None, ""


def scan_compendium(db_path: Path = DB_PATH, dpi: int = 36) -> dict[str, Any]:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    sources = con.execute(
        "SELECT book_code, short_title, title, edition, page_count, filename "
        "FROM sources ORDER BY divider_master_page ASC"
    ).fetchall()

    # Preload TOC entries by master_page
    toc_by_mp: dict[int, list[str]] = {}
    for mp, title in con.execute("SELECT master_page, title FROM toc_entries ORDER BY sort_order"):
        toc_by_mp.setdefault(int(mp), []).append(str(title))

    pages_by_book: dict[str, list[tuple[int, str, int, int | None, str, str | None]]] = {}
    for row in con.execute(
        "SELECT master_page, master_ref, book_code, src_pdf_page, printed_page, raw_text, reocr_engine "
        "FROM book_pages WHERE is_divider = 0 ORDER BY master_page"
    ):
        pages_by_book.setdefault(str(row[2]), []).append(
            (int(row[0]), str(row[1]), int(row[3]), row[4], str(row[5] or ""), row[6])
        )
    con.close()

    visual_pages: list[dict[str, Any]] = []
    per_book_summary: list[dict[str, Any]] = []
    type_counts: Counter[str] = Counter()
    total_scanned = 0
    t0 = time.time()

    for book_code, short_title, title, edition, page_count, filename in sources:
        pdf_path = SOURCES_DIR / filename
        if not pdf_path.exists():
            raise FileNotFoundError(f"Source PDF missing: {pdf_path}")
        doc = pymupdf.open(str(pdf_path))
        book_vis_counts: Counter[str] = Counter()
        book_pages = pages_by_book.get(book_code, [])

        for mp, mref, src_p, printed_p, raw_text, reocr_eng in book_pages:
            if src_p < 1 or src_p > len(doc):
                continue
            total_scanned += 1
            page = doc[src_p - 1]
            metrics = analyze_page_raster(page, dpi=dpi)
            toc_titles = toc_by_mp.get(mp, [])
            vtype, caption = classify_visual_page(
                src_pdf_page=src_p,
                page_count=int(page_count),
                raw_text=raw_text,
                toc_titles=toc_titles,
                metrics=metrics,
            )
            if vtype is not None:
                wc = len(WORD_RE.findall(raw_text))
                rec = {
                    "master_page": mp,
                    "master_ref": mref,
                    "book_code": book_code,
                    "book_title": short_title,
                    "edition": edition,
                    "src_pdf_page": src_p,
                    "printed_page": printed_p,
                    "visual_type": vtype,
                    "caption": caption,
                    "is_color": metrics["is_color"],
                    "is_landscape": metrics["is_landscape"],
                    "ink_ratio": metrics["ink_ratio"],
                    "color_ratio": metrics["color_ratio"],
                    "heavy_art_blocks": metrics["heavy_art_blocks"],
                    "word_count": wc,
                    "char_count": len(raw_text.strip()),
                    "reocr_engine": reocr_eng,
                }
                visual_pages.append(rec)
                book_vis_counts[vtype] += 1
                type_counts[vtype] += 1

        doc.close()
        per_book_summary.append({
            "book_code": book_code,
            "short_title": short_title,
            "edition": edition,
            "page_count": int(page_count),
            "visual_total": sum(book_vis_counts.values()),
            "by_type": dict(sorted(book_vis_counts.items())),
        })

    elapsed = round(time.time() - t0, 1)
    return {
        "scanned_books": len(sources),
        "scanned_pages": total_scanned,
        "visual_pages_total": len(visual_pages),
        "elapsed_seconds": elapsed,
        "by_type": dict(type_counts.most_common()),
        "per_book": per_book_summary,
        "pages": visual_pages,
    }


def write_markdown_report(result: dict[str, Any], out_path: Path = REPORT_OUT) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = [
        f"# Palladium Fantasy {result['scanned_books']}-Book Visual Pages & Plates Catalog",
        "",
        f"- **Books scanned:** {result['scanned_books']} (`B01`–`B{result['scanned_books']:02d}`)",
        f"- **Content pages scanned:** {result['scanned_pages']:,}",
        f"- **Visual pages identified:** {result['visual_pages_total']:,}",
        f"- **Scan time:** {result['elapsed_seconds']}s (36 DPI raster + text/TOC classification)",
        "",
        "## Breakdown by Visual Classification",
        "",
        "| Classification | Count |",
        "|---|---:|",
    ]
    for k, v in result["by_type"].items():
        lines.append(f"| `{k}` | {v:,} |")

    lines += [
        "",
        "## Per-Book Visual Summary",
        "",
        "| Book | Title | Ed. | Pages | Visual | Maps | Full Art | Plates | Color | Sheets/Diag | Blank | Ads | OCR Suspect |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for b in result["per_book"]:
        bt = b["by_type"]
        sheets_diag = bt.get("character_sheet", 0) + bt.get("diagram_chart", 0)
        lines.append(
            f"| `{b['book_code']}` | {b['short_title']} | {b['edition']} | {b['page_count']} | "
            f"{b['visual_total']} | {bt.get('map', 0)} | {bt.get('full_page_art', 0)} | "
            f"{bt.get('illustrated_plate', 0)} | {bt.get('color_plate', 0)} | {sheets_diag} | "
            f"{bt.get('blank_divider', 0)} | {bt.get('ad_catalog', 0)} | {bt.get('ocr_suspect_visual', 0)} |"
        )

    # List all Maps, Character Sheets, Diagrams, Color Plates, and OCR-Suspect pages explicitly
    for section_title, vtypes in [
        ("Maps & Floor Plans", ("map",)),
        ("Character Sheets & Diagrams", ("character_sheet", "diagram_chart")),
        ("Interior Color Plates", ("color_plate",)),
        ("OCR-Suspect Low-Text Pages (Action Needed)", ("ocr_suspect_visual",)),
    ]:
        subset = [p for p in result["pages"] if p["visual_type"] in vtypes]
        lines += ["", f"## {section_title} ({len(subset)})", ""]
        if not subset:
            lines.append("_None detected._")
            continue
        lines += ["| Master Ref | Book | PDF p. | Printed p. | Type | Color | Words | Caption / TOC |", "|---|---|---:|---:|---|---|---:|---|"]
        for p in subset:
            cap = (p["caption"] or "—").replace("|", "\\|")
            lines.append(
                f"| `{p['master_ref']}` | `{p['book_code']}` | {p['src_pdf_page']} | "
                f"{p['printed_page'] or '—'} | `{p['visual_type']}` | "
                f"{'Yes' if p['is_color'] else 'No'} | {p['word_count']} | {cap} |"
            )

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def refine_existing_catalog(
    db_path: Path = DB_PATH,
    staging_path: Path = STAGING_OUT,
    dpi: int = 36,
) -> dict[str, Any]:
    """Re-apply classify_visual_page to already-scanned visual pages AND check newly-matched
    text/TOC map or chart candidate pages using current DB text & TOC."""
    existing = json.loads(staging_path.read_text(encoding="utf-8"))
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    src_pages = dict(con.execute("SELECT book_code, page_count FROM sources").fetchall())
    src_meta = {
        r[0]: (r[1], r[2], int(r[3]), r[4])
        for r in con.execute(
            "SELECT book_code, short_title, edition, page_count, filename "
            "FROM sources ORDER BY divider_master_page"
        )
    }
    toc_by_mp: dict[int, list[str]] = {}
    for mp, title in con.execute("SELECT master_page, title FROM toc_entries ORDER BY sort_order"):
        toc_by_mp.setdefault(int(mp), []).append(str(title))
    all_pages = {
        int(r[0]): (str(r[1]), str(r[2]), int(r[3]), r[4], str(r[5] or ""), r[6])
        for r in con.execute(
            "SELECT master_page, master_ref, book_code, src_pdf_page, printed_page, raw_text, reocr_engine "
            "FROM book_pages WHERE is_divider = 0"
        )
    }
    con.close()

    kept: list[dict[str, Any]] = []
    seen_mps: set[int] = set()
    type_counts: Counter[str] = Counter()
    per_book_counts: dict[str, Counter[str]] = {bc: Counter() for bc in src_meta}

    for rec in existing.get("pages", []):
        mp = int(rec["master_page"])
        seen_mps.add(mp)
        bc = str(rec["book_code"])
        _, _, _, _, raw_text, reocr_eng = all_pages.get(
            mp, (rec["master_ref"], bc, int(rec["src_pdf_page"]), rec.get("printed_page"), "", rec.get("reocr_engine"))
        )
        metrics = {
            "ink_ratio": rec["ink_ratio"],
            "heavy_art_blocks": rec["heavy_art_blocks"],
            "is_color": rec["is_color"],
            "is_landscape": rec.get("is_landscape", False),
            "populated_blocks": 0,
            "row_diff": 0.0,
        }
        vtype, caption = classify_visual_page(
            src_pdf_page=int(rec["src_pdf_page"]),
            page_count=int(src_pages.get(bc, 100)),
            raw_text=raw_text,
            toc_titles=toc_by_mp.get(mp, []),
            metrics=metrics,
        )
        if vtype is None:
            continue
        updated = dict(rec)
        updated["visual_type"] = vtype
        updated["caption"] = caption
        updated["word_count"] = len(WORD_RE.findall(raw_text))
        updated["char_count"] = len(raw_text.strip())
        updated["reocr_engine"] = reocr_eng
        kept.append(updated)
        type_counts[vtype] += 1
        per_book_counts[bc][vtype] += 1

    # Also rasterize & classify any previously-missed TOC map+scale or experience-table pages
    candidates_by_book: dict[str, list[int]] = {}
    for mp, (mref, bc, src_p, printed_p, raw_text, reocr_eng) in all_pages.items():
        if mp in seen_mps:
            continue
        toc_str = " · ".join(toc_by_mp.get(mp, []))
        wc = len(WORD_RE.findall(raw_text))
        if (MAP_TITLE_RE.search(toc_str) and MAP_SCALE_BAR_RE.search(raw_text)) or (
            EXPERIENCE_TABLE_RE.search(f"{toc_str}\n{raw_text[:1500]}") and wc < 160
        ):
            candidates_by_book.setdefault(bc, []).append(mp)

    for bc, mps in candidates_by_book.items():
        short_title, edition, page_count, filename = src_meta[bc]
        pdf_path = SOURCES_DIR / filename
        if not pdf_path.exists():
            continue
        doc = pymupdf.open(str(pdf_path))
        try:
            for mp in mps:
                mref, _, src_p, printed_p, raw_text, reocr_eng = all_pages[mp]
                if src_p < 1 or src_p > len(doc):
                    continue
                metrics = analyze_page_raster(doc[src_p - 1], dpi=dpi)
                vtype, caption = classify_visual_page(
                    src_pdf_page=src_p,
                    page_count=page_count,
                    raw_text=raw_text,
                    toc_titles=toc_by_mp.get(mp, []),
                    metrics=metrics,
                )
                if vtype is None:
                    continue
                kept.append({
                    "master_page": mp,
                    "master_ref": mref,
                    "book_code": bc,
                    "book_title": short_title,
                    "edition": edition,
                    "src_pdf_page": src_p,
                    "printed_page": printed_p,
                    "visual_type": vtype,
                    "caption": caption,
                    "is_color": metrics["is_color"],
                    "is_landscape": metrics["is_landscape"],
                    "ink_ratio": metrics["ink_ratio"],
                    "color_ratio": metrics["color_ratio"],
                    "heavy_art_blocks": metrics["heavy_art_blocks"],
                    "word_count": len(WORD_RE.findall(raw_text)),
                    "char_count": len(raw_text.strip()),
                    "reocr_engine": reocr_eng,
                })
                type_counts[vtype] += 1
                per_book_counts[bc][vtype] += 1
        finally:
            doc.close()

    kept.sort(key=lambda r: int(r["master_page"]))

    per_book = []
    for bc, (short_title, edition, page_count, _filename) in src_meta.items():
        bc_c = per_book_counts[bc]
        per_book.append({
            "book_code": bc,
            "short_title": short_title,
            "edition": edition,
            "page_count": page_count,
            "visual_total": sum(bc_c.values()),
            "by_type": dict(sorted(bc_c.items())),
        })

    return {
        "scanned_books": existing["scanned_books"],
        "scanned_pages": existing["scanned_pages"],
        "visual_pages_total": len(kept),
        "elapsed_seconds": existing.get("elapsed_seconds", 0.0),
        "by_type": dict(type_counts.most_common()),
        "per_book": per_book,
        "pages": kept,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dpi", type=int, default=36)
    ap.add_argument("--refine-existing", action="store_true")
    args = ap.parse_args()

    res = refine_existing_catalog() if args.refine_existing else scan_compendium(dpi=args.dpi)
    STAGING_OUT.parent.mkdir(parents=True, exist_ok=True)
    STAGING_OUT.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    write_markdown_report(res, REPORT_OUT)
    summary = {k: v for k, v in res.items() if k != "pages"}
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
