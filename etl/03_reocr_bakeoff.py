"""20-page Palladium Fantasy OCR bakeoff: gemini-4-hydrogen vs gemini-4-neon.

Tests clean verbatim plain-text transcription across ClearScan core pages (300 DPI)
and Tier-3 degraded 150-DPI pages, measuring exact token usage, latency, and
defect reduction vs legacy_raw_text before launching the full 1,677-page Batch job.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

import pymupdf
from google import genai
from google.genai import types

PROJECT_ROOT = Path(__file__).resolve().parent.parent
COMPENDIUM_ROOT = Path(
    os.environ.get(
        "PFRPG_COMPENDIUM_ROOT",
        str(PROJECT_ROOT.parent / "palladium-fantasy-compendium"),
    )
)
SOURCES_DIR = COMPENDIUM_ROOT / "sources"
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
OUT_DIR = PROJECT_ROOT / "data" / "reocr_cache" / "bakeoff"

OCR_SYSTEM_PROMPT = """You are a precision archival OCR transcriber for Palladium Fantasy RPG books.
Transcribe EVERY word, heading, stat block, spell entry, and table on this page verbatim in clean plain text.

STRICT RULES:
1. Reading order: full-width title/intro first, then LEFT column top-to-bottom, then RIGHT column top-to-bottom. Never interleave columns.
2. Output PLAIN TEXT ONLY: NO Markdown bold (**), NO Markdown headings (#), NO code fences, NO commentary, NO summaries, NO invented text.
3. Preserve exact Palladium RPG notation: O.C.C., R.C.C., P.P.E., I.S.P., S.D.C., H.P., A.R., I.Q., M.E., M.A., P.S., P.P., P.E., P.B., Spd., W.P., and dice formulas (1D6, 2D4x10, 1D4+1) with NO broken spaces inside numbers (write 10, not 1 0; write 1D6, not 1 06 or ID6).
4. Rejoin words broken by end-of-line hyphens cleanly (e.g. "super-\nnatural" -> "supernatural"). Keep genuine compound hyphens (e.g. "hand-to-hand", "Half-Elf").
5. Preserve section headings and field labels (Range:, Duration:, Saving Throw:, P.P.E.:, Hit Points:, S.D.C.:, Natural A.R.:, Horror Factor:, Attributes:, Skills:) on clean lines.
6. For tables, keep one row per line with columns separated by " | ".
7. If a page is purely an illustration or blank with only a page number, output only the visible text (or empty string if none).
"""

# 20 representative tough pages (ClearScan core + Tier-3 degraded scans)
BAKEOFF_TARGETS: list[tuple[str, int, str]] = [
    ("B03", 104, "ClearScan creature stat blocks"),
    ("B03", 145, "ClearScan monster stats/dice"),
    ("B04", 42, "ClearScan dragon stats"),
    ("B04", 168, "ClearScan deity stats"),
    ("B06", 12, "ClearScan Minotaur R.C.C."),
    ("B06", 88, "ClearScan Timiro city/tables"),
    ("B08", 8, "Tier-3 High Seas 2e new skills"),
    ("B08", 10, "Tier-3 High Seas 2e spells/armor"),
    ("B08", 45, "Tier-3 High Seas 2e O.C.C."),
    ("B08", 120, "Tier-3 High Seas 2e island/lore"),
    ("B12", 18, "Tier-3 Island at Edge of World"),
    ("B12", 85, "Tier-3 Island Crystal Magic"),
    ("B15", 35, "Tier-3 Baalgor Wastelands"),
    ("B15", 112, "Tier-3 Baalgor monsters/stats"),
    ("B19", 40, "Tier-3 Northern Hinterlands"),
    ("B19", 110, "Tier-3 Northern Hinterlands stats"),
    ("B22", 25, "Tier-3 Wolfen Empire"),
    ("B22", 95, "Tier-3 Wolfen Empire O.C.C./stats"),
    ("B03", 210, "ClearScan Monsters & Animals"),
    ("B04", 230, "ClearScan Dragons & Gods weapons"),
]


def defect_metrics(text: str) -> dict[str, Any]:
    words = re.findall(r"\S+", text)
    n = max(len(words), 1)
    split_digits = len(re.findall(r"\b\d\s+\d(?:\s+\d)?\b", text))
    broken_dice = len(re.findall(r"\b(?:1\s+0\d|ID\d|lD\d|lO)\b", text))
    broken_pal = len(re.findall(r"\b(?:O\.c\.c|R\.c\.c|S\.d\.c|P\.p\.e|I\.s\.p|a\.c\.c|e\.e\.e)\b", text))
    stray_sym = len(re.findall(r"[~`^\\|{}\[\]¬£¢¥§°•\xad]", text))
    garble_words = len(re.findall(r"\b(?:lhe|wilh|tbe|annor|fonn|ofthe|inthe|tonnent)\b", text, re.I))
    return {
        "chars": len(text),
        "words": len(words),
        "split_digits": split_digits,
        "broken_dice": broken_dice,
        "broken_pal": broken_pal,
        "stray_sym": stray_sym,
        "garble_words": garble_words,
        "total_defects": split_digits + broken_dice + broken_pal + stray_sym + garble_words,
        "defects_per_1k_words": round(1000.0 * (split_digits + broken_dice + broken_pal + stray_sym + garble_words) / n, 2),
    }


def render_page_png(pdf_path: Path, src_pdf_page: int, dpi: int) -> bytes:
    doc = pymupdf.open(pdf_path)
    sp = doc[src_pdf_page - 1]
    if sp.rotation != 0:
        sp.remove_rotation()
    pix = sp.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    data = pix.tobytes("png")
    doc.close()
    return data


def transcribe(client: genai.Client, model: str, png_bytes: bytes) -> tuple[str, int, int, float]:
    t0 = time.time()
    cfg = types.GenerateContentConfig(
        system_instruction=OCR_SYSTEM_PROMPT,
        temperature=0.0,
        max_output_tokens=4096,
        thinking_config=types.ThinkingConfig(thinking_budget=0),
    )
    resp = client.models.generate_content(
        model=model,
        contents=[
            types.Part.from_bytes(data=png_bytes, mime_type="image/png"),
            "Transcribe this Palladium Fantasy RPG page verbatim in plain text.",
        ],
        config=cfg,
    )
    dt = time.time() - t0
    usage = getattr(resp, "usage_metadata", None)
    in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
    out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
    return (resp.text or "").strip(), in_tok, out_tok, dt


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    fn_map = dict(con.execute("SELECT book_code, filename FROM sources").fetchall())
    client = genai.Client()

    results: list[dict[str, Any]] = []
    totals = {
        "legacy": {"defects": 0, "words": 0},
        "gemini-4-hydrogen": {"defects": 0, "words": 0, "in_tok": 0, "out_tok": 0, "sec": 0.0},
        "gemini-4-neon": {"defects": 0, "words": 0, "in_tok": 0, "out_tok": 0, "sec": 0.0},
    }

    # Test 20 pages on gemini-4-hydrogen, and 6 hardest pages on gemini-4-neon for comparison
    neon_indices = {0, 3, 6, 10, 13, 17}

    for idx, (bcode, src_p, label) in enumerate(BAKEOFF_TARGETS):
        row = con.execute(
            "SELECT master_page, COALESCE(legacy_raw_text, raw_text) FROM book_pages "
            "WHERE book_code = ? AND src_pdf_page = ?",
            (bcode, src_p),
        ).fetchone()
        mp, leg_txt = row[0], row[1] or ""
        dpi = 250 if bcode in ("B03", "B04", "B06", "B01") else 200
        png = render_page_png(SOURCES_DIR / fn_map[bcode], src_p, dpi=dpi)
        leg_m = defect_metrics(leg_txt)
        totals["legacy"]["defects"] += leg_m["total_defects"]
        totals["legacy"]["words"] += leg_m["words"]

        h_txt, h_in, h_out, h_dt = transcribe(client, "gemini-4-hydrogen", png)
        h_m = defect_metrics(h_txt)
        totals["gemini-4-hydrogen"]["defects"] += h_m["total_defects"]
        totals["gemini-4-hydrogen"]["words"] += h_m["words"]
        totals["gemini-4-hydrogen"]["in_tok"] += h_in
        totals["gemini-4-hydrogen"]["out_tok"] += h_out
        totals["gemini-4-hydrogen"]["sec"] += h_dt

        rec: dict[str, Any] = {
            "book_code": bcode,
            "src_pdf_page": src_p,
            "master_page": mp,
            "label": label,
            "png_kb": round(len(png) / 1024, 1),
            "legacy": leg_m,
            "hydrogen": {**h_m, "in_tok": h_in, "out_tok": h_out, "sec": round(h_dt, 2)},
            "hydrogen_sample": h_txt[:400],
            "legacy_sample": leg_txt[:400],
        }

        if idx in neon_indices:
            n_txt, n_in, n_out, n_dt = transcribe(client, "gemini-4-neon", png)
            n_m = defect_metrics(n_txt)
            totals["gemini-4-neon"]["defects"] += n_m["total_defects"]
            totals["gemini-4-neon"]["words"] += n_m["words"]
            totals["gemini-4-neon"]["in_tok"] += n_in
            totals["gemini-4-neon"]["out_tok"] += n_out
            totals["gemini-4-neon"]["sec"] += n_dt
            rec["neon"] = {**n_m, "in_tok": n_in, "out_tok": n_out, "sec": round(n_dt, 2)}
            rec["neon_sample"] = n_txt[:400]

        results.append(rec)
        n_str = f" | neon_def={rec['neon']['total_defects']}" if "neon" in rec else ""
        print(
            f"[{idx+1:2d}/20] {bcode} p.{src_p:3d} (M-{mp:04d}) | "
            f"legacy_def={leg_m['total_defects']:3d} -> hydro_def={h_m['total_defects']:2d}{n_str} | "
            f"tok={h_in}/{h_out} ({h_dt:.1f}s)"
        )

    con.close()
    summary = {"totals": totals, "results": results}
    out_file = OUT_DIR / "bakeoff_results.json"
    out_file.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    # Estimate exact 1,677-page Batch cost (50% off standard)
    avg_in = totals["gemini-4-hydrogen"]["in_tok"] / 20.0
    avg_out = totals["gemini-4-hydrogen"]["out_tok"] / 20.0
    est_batch_1677 = (1677 * avg_in / 1e6) * 0.75 + (1677 * avg_out / 1e6) * 3.75
    print("\n=== BAKEOFF SUMMARY ===")
    print(f"Legacy defects across 20 pages        : {totals['legacy']['defects']}")
    print(f"gemini-4-hydrogen defects across 20p  : {totals['gemini-4-hydrogen']['defects']}")
    print(f"Avg tokens/page (hydrogen)            : in={avg_in:.0f}, out={avg_out:.0f}")
    print(f"Projected 1,677p Batch cost (hydrogen): ${est_batch_1677:.2f}")
    print(f"Saved: {out_file}")


if __name__ == "__main__":
    main()
