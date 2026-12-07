"""Targeted Gemini 4 Hydrogen Batch API re-OCR pipeline for priority Palladium Fantasy books.

Scope (1,677 priority pages):
  - B01 Main Book fallback pages (11p where B02 was blank/missing) [250 DPI]
  - Tier 2A ClearScan core: B03 (248p), B04 (240p), B06 (232p)     [250 DPI]
  - Tier 3 degraded 150-DPI: B08 (226p), B12 (146p), B15 (218p),
                             B19 (194p), B22 (162p)                 [200 DPI]

Usage:
  python etl/04_batch_reocr_gemini.py --submit [--shard-size 180] [--limit N]
  python etl/04_batch_reocr_gemini.py --poll [--wait]
  python etl/04_batch_reocr_gemini.py --apply
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pymupdf
from google import genai

PROJECT_ROOT = Path(__file__).resolve().parent.parent
COMPENDIUM_ROOT = Path(
    os.environ.get(
        "PFRPG_COMPENDIUM_ROOT",
        str(PROJECT_ROOT.parent / "palladium-fantasy-compendium"),
    )
)
SOURCES_DIR = COMPENDIUM_ROOT / "sources"
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
CACHE_ROOT = PROJECT_ROOT / "data" / "reocr_cache" / "gemini-4-hydrogen"
SHARDS_DIR = CACHE_ROOT / "shards"
PAGES_DIR = CACHE_ROOT / "pages"
JOBS_FILE = CACHE_ROOT / "batch_jobs.json"
FALLBACK_FILE = PROJECT_ROOT / "data" / "reocr_cache" / "b01_fallback_pages.json"

MODEL_ID = "models/gemini-4-hydrogen"

CLEARSCAN_BOOKS = ("B03", "B04", "B06")
TIER3_BOOKS = ("B08", "B12", "B15", "B19", "B22")
REMAINING14_BOOKS = (
    "B02", "B05", "B07", "B09", "B10", "B11", "B13",
    "B14", "B16", "B17", "B18", "B20", "B21", "B23",
)

OCR_SYSTEM_PROMPT = """You are a precision archival OCR transcriber for Palladium Fantasy RPG books.
Transcribe EVERY word, heading, stat block, spell entry, and table on this page verbatim in clean plain text.

STRICT RULES:
1. Reading order: full-width title/intro first, then LEFT column top-to-bottom, then RIGHT column top-to-bottom. Never interleave columns.
2. Output PLAIN TEXT ONLY: NO Markdown bold (**), NO Markdown headings (#), NO code fences, NO commentary, NO summaries, NO invented text.
3. Preserve exact Palladium RPG notation: O.C.C., R.C.C., P.P.E., I.S.P., S.D.C., H.P., A.R., I.Q., M.E., M.A., P.S., P.P., P.E., P.B., Spd., W.P., and dice formulas (1D6, 2D4x10, 1D4+1) with NO broken spaces inside numbers (write 10, not 1 0; write 1D6, not 1 06 or ID6).
4. Rejoin words broken by end-of-line hyphens cleanly (e.g. "super-\\nnatural" -> "supernatural"). Keep genuine compound hyphens (e.g. "hand-to-hand", "Half-Elf").
5. Preserve section headings and field labels (Range:, Duration:, Saving Throw:, P.P.E.:, Hit Points:, S.D.C.:, Natural A.R.:, Horror Factor:, Attributes:, Skills:) on clean lines.
6. For tables, keep one row per line with columns separated by " | ".
7. If a page is purely an illustration or blank with only a page number, output only the visible text (or empty string if none).
"""


def collect_target_pages(con: sqlite3.Connection, scope: str = "priority9") -> list[dict[str, Any]]:
    fn_map = dict(con.execute("SELECT book_code, filename FROM sources").fetchall())
    targets: list[dict[str, Any]] = []

    if scope == "remaining14":
        for bcode in REMAINING14_BOOKS:
            rows = con.execute(
                "SELECT master_page, master_ref, src_pdf_page FROM book_pages "
                "WHERE book_code = ? AND is_divider = 0 ORDER BY src_pdf_page",
                (bcode,),
            ).fetchall()
            for mp, mref, src_p in rows:
                targets.append({
                    "master_page": int(mp),
                    "master_ref": str(mref),
                    "book_code": bcode,
                    "src_pdf_page": int(src_p),
                    "filename": fn_map[bcode],
                    "dpi": 200,
                })
        return targets

    # 1. B01 fallback pages
    if FALLBACK_FILE.exists():
        fb = json.loads(FALLBACK_FILE.read_text(encoding="utf-8"))
        for item in fb:
            targets.append({
                "master_page": int(item["master_page"]),
                "master_ref": f"M-{int(item['master_page']):04d}",
                "book_code": "B01",
                "src_pdf_page": int(item["src_pdf_page"]),
                "filename": fn_map["B01"],
                "dpi": 250,
            })

    # 2. ClearScan core + Tier-3 degraded books
    for bcode in CLEARSCAN_BOOKS + TIER3_BOOKS:
        dpi = 250 if bcode in CLEARSCAN_BOOKS else 200
        rows = con.execute(
            "SELECT master_page, master_ref, src_pdf_page FROM book_pages "
            "WHERE book_code = ? AND is_divider = 0 ORDER BY src_pdf_page",
            (bcode,),
        ).fetchall()
        for mp, mref, src_p in rows:
            targets.append({
                "master_page": int(mp),
                "master_ref": str(mref),
                "book_code": bcode,
                "src_pdf_page": int(src_p),
                "filename": fn_map[bcode],
                "dpi": dpi,
            })

    return targets


def build_and_submit_pipelined(
    client: genai.Client,
    targets: list[dict[str, Any]],
    shard_size: int,
    prefix: str = "shard",
    jpg_quality: int = 82,
) -> list[dict[str, Any]]:
    SHARDS_DIR.mkdir(parents=True, exist_ok=True)
    PAGES_DIR.mkdir(parents=True, exist_ok=True)

    pending = [t for t in targets if not (PAGES_DIR / f"{t['master_ref']}.json").exists()]
    print(f"Targets total={len(targets)}, already_cached={len(targets) - len(pending)}, pending={len(pending)}")
    if not pending:
        return []

    jobs: list[dict[str, Any]] = []
    if JOBS_FILE.exists():
        jobs = json.loads(JOBS_FILE.read_text(encoding="utf-8"))

    open_docs: dict[str, pymupdf.Document] = {}
    try:
        for s_idx in range(0, len(pending), shard_size):
            chunk = pending[s_idx : s_idx + shard_size]
            shard_num = (s_idx // shard_size) + 1
            shard_path = SHARDS_DIR / f"{prefix}_{shard_num:02d}.jsonl"
            t0 = time.time()
            with shard_path.open("w", encoding="utf-8") as fh:
                for t in chunk:
                    fn = t["filename"]
                    if fn not in open_docs:
                        if len(open_docs) >= 2:
                            old_k = next(iter(open_docs))
                            open_docs.pop(old_k).close()
                        open_docs[fn] = pymupdf.open(SOURCES_DIR / fn)
                    doc = open_docs[fn]
                    sp = doc[t["src_pdf_page"] - 1]
                    if sp.rotation != 0:
                        sp.remove_rotation()
                    pix = sp.get_pixmap(dpi=t["dpi"], colorspace=pymupdf.csGRAY)
                    jpg_bytes = pix.tobytes("jpeg", jpg_quality=jpg_quality)
                    b64 = base64.b64encode(jpg_bytes).decode("ascii")

                    req_obj = {
                        "key": t["master_ref"],
                        "request": {
                            "system_instruction": {
                                "parts": [{"text": OCR_SYSTEM_PROMPT}]
                            },
                            "contents": [
                                {
                                    "role": "user",
                                    "parts": [
                                        {
                                            "inline_data": {
                                                "mime_type": "image/jpeg",
                                                "data": b64,
                                            }
                                        },
                                        {
                                            "text": "Transcribe this Palladium Fantasy RPG page verbatim in plain text."
                                        },
                                    ],
                                }
                            ],
                            "generation_config": {
                                "temperature": 0.0,
                                "max_output_tokens": 4096,
                                "thinking_config": {"thinking_budget": 0},
                            },
                        },
                    }
                    fh.write(json.dumps(req_obj, separators=(",", ":")) + "\n")
            mb = shard_path.stat().st_size / (1024 * 1024)
            print(f"Built {shard_path.name}: {len(chunk)} pages, {mb:.1f} MB in {time.time()-t0:.1f}s")

            # Submit immediately so server-side batch starts while next shard renders
            print(f"  Uploading {shard_path.name} ({mb:.1f} MB) ...")
            uploaded = client.files.upload(file=str(shard_path), config={"mime_type": "jsonl"})
            display = f"pfrpg-reocr-{shard_path.stem}-{int(time.time())}"
            batch_job = client.batches.create(
                model=MODEL_ID,
                src=uploaded.name,
                config={"display_name": display},
            )
            rec = {
                "shard": shard_path.name,
                "file_name": uploaded.name,
                "job_name": batch_job.name,
                "display_name": display,
                "state": str(batch_job.state),
                "submitted_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "downloaded": False,
            }
            jobs.append(rec)
            JOBS_FILE.write_text(json.dumps(jobs, indent=2), encoding="utf-8")
            print(f"  Submitted {batch_job.name} (state={batch_job.state})")
    finally:
        for d in open_docs.values():
            d.close()

    return jobs


def build_jsonl_shards(targets: list[dict[str, Any]], shard_size: int) -> list[Path]:
    SHARDS_DIR.mkdir(parents=True, exist_ok=True)
    PAGES_DIR.mkdir(parents=True, exist_ok=True)

    # Filter out already-cached pages
    pending = [t for t in targets if not (PAGES_DIR / f"{t['master_ref']}.json").exists()]
    print(f"Targets total={len(targets)}, already_cached={len(targets) - len(pending)}, pending={len(pending)}")
    if not pending:
        return []

    # Group by filename so each PDF is opened only once
    by_file: dict[str, list[dict[str, Any]]] = {}
    for t in pending:
        by_file.setdefault(t["filename"], []).append(t)

    # Render in original order by keeping open doc cache per book
    shard_paths: list[Path] = []
    open_docs: dict[str, pymupdf.Document] = {}

    try:
        for s_idx in range(0, len(pending), shard_size):
            chunk = pending[s_idx : s_idx + shard_size]
            shard_num = (s_idx // shard_size) + 1
            shard_path = SHARDS_DIR / f"shard_{shard_num:02d}.jsonl"
            t0 = time.time()
            with shard_path.open("w", encoding="utf-8") as fh:
                for t in chunk:
                    fn = t["filename"]
                    if fn not in open_docs:
                        # Keep at most 2 PDFs open to bound RAM
                        if len(open_docs) >= 2:
                            old_k = next(iter(open_docs))
                            open_docs.pop(old_k).close()
                        open_docs[fn] = pymupdf.open(SOURCES_DIR / fn)
                    doc = open_docs[fn]
                    sp = doc[t["src_pdf_page"] - 1]
                    if sp.rotation != 0:
                        sp.remove_rotation()
                    pix = sp.get_pixmap(dpi=t["dpi"], colorspace=pymupdf.csGRAY)
                    jpg_bytes = pix.tobytes("jpeg", jpg_quality=88)
                    b64 = base64.b64encode(jpg_bytes).decode("ascii")

                    req_obj = {
                        "key": t["master_ref"],
                        "request": {
                            "system_instruction": {
                                "parts": [{"text": OCR_SYSTEM_PROMPT}]
                            },
                            "contents": [
                                {
                                    "role": "user",
                                    "parts": [
                                        {
                                            "inline_data": {
                                                "mime_type": "image/jpeg",
                                                "data": b64,
                                            }
                                        },
                                        {
                                            "text": "Transcribe this Palladium Fantasy RPG page verbatim in plain text."
                                        },
                                    ],
                                }
                            ],
                            "generation_config": {
                                "temperature": 0.0,
                                "max_output_tokens": 4096,
                                "thinking_config": {"thinking_budget": 0},
                            },
                        },
                    }
                    fh.write(json.dumps(req_obj, separators=(",", ":")) + "\n")
            mb = shard_path.stat().st_size / (1024 * 1024)
            print(f"Built {shard_path.name}: {len(chunk)} pages, {mb:.1f} MB in {time.time()-t0:.1f}s")
            shard_paths.append(shard_path)
    finally:
        for d in open_docs.values():
            d.close()

    return shard_paths


def submit_shards(client: genai.Client, shard_paths: list[Path]) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    if JOBS_FILE.exists():
        jobs = json.loads(JOBS_FILE.read_text(encoding="utf-8"))

    for sp in shard_paths:
        print(f"Uploading {sp.name} ({sp.stat().st_size/(1024*1024):.1f} MB) ...")
        uploaded = client.files.upload(file=str(sp), config={"mime_type": "jsonl"})
        display = f"pfrpg-reocr-{sp.stem}-{int(time.time())}"
        batch_job = client.batches.create(
            model=MODEL_ID,
            src=uploaded.name,
            config={"display_name": display},
        )
        rec = {
            "shard": sp.name,
            "file_name": uploaded.name,
            "job_name": batch_job.name,
            "display_name": display,
            "state": str(batch_job.state),
            "submitted_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "downloaded": False,
        }
        jobs.append(rec)
        JOBS_FILE.write_text(json.dumps(jobs, indent=2), encoding="utf-8")
        print(f"  Submitted {batch_job.name} (state={batch_job.state})")

    return jobs


def extract_text_from_batch_line(rec: dict[str, Any]) -> tuple[str | None, int, int, str | None]:
    if "error" in rec and rec["error"]:
        return None, 0, 0, str(rec["error"])
    resp = rec.get("response") or {}
    usage = resp.get("usageMetadata") or {}
    in_tok = int(usage.get("promptTokenCount") or 0)
    out_tok = int(usage.get("candidatesTokenCount") or 0)
    cands = resp.get("candidates") or []
    if not cands:
        return "", in_tok, out_tok, "no_candidates"
    parts = (cands[0].get("content") or {}).get("parts") or []
    text = "".join(str(p.get("text") or "") for p in parts).strip()
    return text, in_tok, out_tok, None


def poll_and_download(client: genai.Client, wait: bool) -> dict[str, int]:
    PAGES_DIR.mkdir(parents=True, exist_ok=True)
    if not JOBS_FILE.exists():
        raise FileNotFoundError(f"No batch_jobs.json found at {JOBS_FILE}")
    jobs = json.loads(JOBS_FILE.read_text(encoding="utf-8"))

    terminal_ok = {"JOB_STATE_SUCCEEDED", "JobState.JOB_STATE_SUCCEEDED"}
    terminal_bad = {
        "JOB_STATE_FAILED",
        "JOB_STATE_CANCELLED",
        "JOB_STATE_EXPIRED",
        "JobState.JOB_STATE_FAILED",
        "JobState.JOB_STATE_CANCELLED",
        "JobState.JOB_STATE_EXPIRED",
    }

    while True:
        counts = {"succeeded": 0, "running": 0, "failed": 0, "pages_saved": 0, "errors": 0}
        for job_rec in jobs:
            if job_rec.get("downloaded"):
                counts["succeeded"] += 1
                continue
            j = client.batches.get(name=job_rec["job_name"])
            st = str(j.state)
            job_rec["state"] = st
            if st in terminal_ok:
                dest_file = getattr(getattr(j, "dest", None), "file_name", None)
                if dest_file:
                    print(f"Downloading results for {job_rec['shard']} ({dest_file}) ...")
                    raw_bytes = client.files.download(file=dest_file)
                    saved = 0
                    errs = 0
                    in_tot = 0
                    out_tot = 0
                    for ln in (raw_bytes or b"").decode("utf-8", errors="replace").splitlines():
                        if not ln.strip():
                            continue
                        obj = json.loads(ln)
                        key = str(obj.get("key") or "")
                        txt, itok, otok, err = extract_text_from_batch_line(obj)
                        in_tot += itok
                        out_tot += otok
                        if err and txt is None:
                            errs += 1
                            continue
                        if key.startswith("M-"):
                            (PAGES_DIR / f"{key}.json").write_text(
                                json.dumps(
                                    {
                                        "master_ref": key,
                                        "master_page": int(key[2:]),
                                        "engine": "gemini-4-hydrogen-batch",
                                        "in_tok": itok,
                                        "out_tok": otok,
                                        "error": err,
                                        "text": txt or "",
                                    },
                                    ensure_ascii=False,
                                ),
                                encoding="utf-8",
                            )
                            saved += 1
                    job_rec["downloaded"] = True
                    job_rec["saved_pages"] = saved
                    job_rec["errors"] = errs
                    job_rec["in_tok"] = in_tot
                    job_rec["out_tok"] = out_tot
                    counts["pages_saved"] += saved
                    counts["errors"] += errs
                    print(f"  Saved {saved} pages (errors={errs}, tok={in_tot:,}/{out_tot:,})")
                counts["succeeded"] += 1
            elif st in terminal_bad:
                counts["failed"] += 1
                print(f"  FAILED: {job_rec['shard']} ({job_rec['job_name']}) state={st} err={getattr(j, 'error', None)}")
            else:
                counts["running"] += 1

        JOBS_FILE.write_text(json.dumps(jobs, indent=2), encoding="utf-8")
        print(
            f"[{datetime.now().strftime('%H:%M:%S')}] Jobs: "
            f"succeeded={counts['succeeded']}/{len(jobs)} running={counts['running']} failed={counts['failed']}"
        )
        if not wait or counts["running"] == 0:
            return counts
        time.sleep(30)


def apply_cached_to_db(con: sqlite3.Connection) -> None:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    page_files = sorted(PAGES_DIR.glob("M-*.json"))
    if not page_files:
        print("No cached re-OCR pages found to apply.")
        return

    updated = 0
    total_in = 0
    total_out = 0
    with con:
        for pf in page_files:
            rec = json.loads(pf.read_text(encoding="utf-8"))
            mp = int(rec["master_page"])
            txt = str(rec.get("text") or "")
            total_in += int(rec.get("in_tok") or 0)
            total_out += int(rec.get("out_tok") or 0)
            # Guard: do not overwrite non-empty legacy page with empty failure string
            cur_row = con.execute(
                "SELECT length(COALESCE(legacy_raw_text, raw_text)) FROM book_pages WHERE master_page = ?",
                (mp,),
            ).fetchone()
            if cur_row is None:
                continue
            if len(txt.strip()) == 0 and int(cur_row[0] or 0) > 120:
                continue
            con.execute(
                """
                UPDATE book_pages
                SET reocr_text = ?, raw_text = ?, char_count = ?,
                    reocr_engine = ?, reocr_confidence = 0.99, reocr_updated_at = ?
                WHERE master_page = ?
                """,
                (txt, txt, len(txt), rec.get("engine", "gemini-4-hydrogen-batch"), now_iso, mp),
            )
            updated += 1
        con.execute("INSERT INTO book_pages_fts(book_pages_fts) VALUES('rebuild')")

    est_cost = (total_in / 1e6) * 0.75 + (total_out / 1e6) * 3.75
    print(
        f"Applied {updated}/{len(page_files)} re-OCR pages to book_pages + rebuilt book_pages_fts | "
        f"tokens={total_in:,} in / {total_out:,} out | est_batch_cost=${est_cost:.2f}"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--submit", action="store_true")
    ap.add_argument("--poll", action="store_true")
    ap.add_argument("--wait", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--shard-size", type=int, default=180)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--scope", choices=("priority9", "remaining14"), default="priority9")
    args = ap.parse_args()

    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")
    client = genai.Client()

    if args.submit:
        targets = collect_target_pages(con, scope=args.scope)
        if args.limit > 0:
            targets = targets[: args.limit]
        prefix = "shard_w2" if args.scope == "remaining14" else "shard"
        build_and_submit_pipelined(client, targets, shard_size=args.shard_size, prefix=prefix)

    if args.poll:
        poll_and_download(client, wait=args.wait)

    if args.apply:
        apply_cached_to_db(con)

    con.close()


if __name__ == "__main__":
    main()
