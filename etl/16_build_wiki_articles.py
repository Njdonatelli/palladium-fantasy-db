"""Build wiki articles for every entity from its own section of the sourcebook text.

Nothing is written or paraphrased: each article is the entity's verbatim section, located and cut
deterministically, then split into a lead, an infobox of "Label: value" facts, headed sections, and
numbered key lists. Map-plate pages inside a section are dropped (their OCR text is label soup), as are
bare page numbers and scale-bar captions.

How a section is found
  start: the first short line on the entity's master page (or the next page) whose normalized text
         matches the entity's core name ("Pirate O.C.C." matches "The Pirate"). If none matches, the
         article starts at the top of the master page and is marked confidence="page_start".
  end:   the next same-type entity's heading in the same book, the end of master_page_end, or a
         per-type length cap, whichever comes first.

Output: web/public/data/articles/<entity_type>.json  ({slug: article})
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
OUT_DIR = PROJECT_ROOT / "web" / "public" / "data" / "articles"

ENTITY_TYPES = ("occs", "races", "creatures", "spells", "psionics", "skills", "items", "deities", "locations", "rules")
# Upper bound on section length (characters) so a missed end heading cannot swallow a chapter.
CAP_CHARS = {
    "spells": 7000, "psionics": 6000, "skills": 5000, "items": 8000, "creatures": 14000,
    "deities": 18000, "rules": 14000, "races": 24000, "occs": 24000, "locations": 30000,
}
MAX_PAGES_AFTER = {"locations": 10, "races": 8, "occs": 8, "deities": 6, "rules": 6}
# No trailing \b: "O.C.C." ends in a period, which would defeat a word boundary.
SUFFIX_RE = re.compile(r"\b[opr]\.?\s?c\.?\s?c\b\.?", re.I)
PAGE_NUM_RE = re.compile(r"^\s*\d{1,4}\s*$")
NUM_SOUP_RE = re.compile(r"^(?:\s*\d{1,4}[\s,.]*){1,}$")
SCALE_RE = re.compile(r"^\s*scale\s+(in|of)\s+(feet|miles)\b|^\s*(?:\d+\s+){2,}\d+\s*$", re.I)
LABEL_RE = re.compile(r"^([A-Z][A-Za-z.&'/ \-()]{2,38}?):\s")
# Labels that open a stat block; a second one means the next being's block started.
STAT_ANCHORS = {
    "alignment", "attributes", "hit points", "s.d.c.", "natural a.r.", "a.r.", "p.p.e.", "i.s.p.",
    "horror factor", "horror/awe factor", "natural abilities", "deific powers", "average life span",
    "experience levels", "attacks per melee round", "attacks per melee", "habitat", "size",
}
ROLE_ORDER = {"primary_subject": 0, "labelled": 1, "depicted": 2}
FACT_RE = re.compile(r"^([A-Z][A-Za-z.&'/ \-()]{1,38}?):\s+(.{1,220})$")
NUMBERED_RE = re.compile(r"^\s*(\d{1,3})\s*(?:\.\)|\.|\))\s+(.+)$")


def core_name(name: str) -> str:
    n = SUFFIX_RE.sub("", name)
    n = re.sub(r"\(.*?\)", "", n)
    n = re.sub(r"^(the|a|an)\s+", "", n.strip(), flags=re.I)
    return re.sub(r"[^a-z0-9]+", " ", n.lower()).strip()


def norm_line(line: str) -> str:
    n = SUFFIX_RE.sub("", line)
    n = re.sub(r"^(the|a|an)\s+", "", n.strip(), flags=re.I)
    return re.sub(r"[^a-z0-9]+", " ", n.lower()).strip()


def is_heading_line(line: str) -> bool:
    s = line.strip()
    if not (2 < len(s) <= 70) or s.endswith((".", ",", ";")) or ":" in s or NUMBERED_RE.match(s):
        return False
    words = [w for w in re.split(r"\s+", s) if w]
    if len(words) > 10 or not s[0].isupper():
        return False
    caps = sum(1 for w in words if w[0].isupper() or not w[0].isalpha())
    return s.isupper() or caps / len(words) >= 0.6


class BookText:
    """One book as a single string, with page offsets so positions map back to master pages."""

    def __init__(self, pages: list[tuple[int, str]], skip_pages: set[int]) -> None:
        parts: list[str] = []
        self.starts: list[int] = []
        self.pages: list[int] = []
        pos = 0
        for mp, txt in pages:
            body = "" if mp in skip_pages else (txt or "")
            self.starts.append(pos)
            self.pages.append(mp)
            parts.append(body + "\n\n")
            pos += len(body) + 2
        self.text = "".join(parts)

    def page_at(self, pos: int) -> int:
        return self.pages[max(0, bisect_right(self.starts, pos) - 1)]

    def offset_of(self, mp: int) -> int | None:
        try:
            return self.starts[self.pages.index(mp)]
        except ValueError:
            return None


def _tokens(s: str) -> set[str]:
    return {t for t in s.split() if t not in {"or", "and", "of", "the"}}


def find_heading(book: BookText, name: str, mp: int) -> tuple[int, str]:
    """Locate the entity's start. Returns (position, kind) with kind in heading | inline | mention | none.

    heading: a short line naming the entity ("The Pirate", "OLD TIMIRO").
    inline:  a line opening with the name and a colon ("Brewing: Is the making of ...").
    mention: the paragraph where the full name first appears; used only when neither exists.
    """
    target = core_name(name)
    first = book.offset_of(mp)
    if first is None or not target:
        return -1, "none"
    nxt = book.offset_of(mp + 2)
    window_end = nxt if nxt is not None else len(book.text)
    tset = _tokens(target)
    pos = first
    mention = -1
    para_start = first
    for line in book.text[first:window_end].split("\n"):
        s = line.strip()
        if not s:
            para_start = pos + len(line) + 1
        elif not SUFFIX_RE.sub("", s).strip().endswith(".") and len(s) <= max(70, len(name) + 30):
            nl = norm_line(s)
            lset = _tokens(nl)
            if nl == target or (nl.startswith(target) and len(nl) <= len(target) + 22) or (
                len(tset) >= 2 and lset and len(tset & lset) / len(tset | lset) >= 0.75 and len(nl) <= len(target) + 22
            ):
                return pos, "heading"
        if ":" in s[: len(name) + 4]:
            lead = norm_line(s.split(":", 1)[0])
            if lead == target:
                return pos, "inline"
        if mention < 0 and target in norm_line(s) and len(target) >= 6:
            mention = para_start
        pos += len(line) + 1
    return (mention, "mention") if mention >= 0 else (-1, "none")


def structure(text: str, stop_on_repeat: bool = False) -> dict[str, Any]:
    """Split a verbatim section into lead, facts, and blocks (h / p / kv / ol).

    stop_on_repeat: a stat-block label seen twice ("Natural abilities:" again) means the next
    stat block started, often for a being with no entity row, so the section ends there.
    """
    lines = [ln.rstrip() for ln in text.split("\n")]
    blocks: list[dict[str, Any]] = []
    facts: list[list[str]] = []
    para: list[str] = []
    para_label: list[str] = []  # holds the label while para is a wrapped "Label: value"
    olist: list[dict[str, Any]] = []
    seen_labels: dict[str, int] = {}  # label -> len(blocks) when first seen
    last_heading: tuple[int, int] | None = None  # (len(blocks), len(facts)) before the latest heading

    def repeated(label: str) -> int | None:
        key = label.strip().lower()
        if key in seen_labels:
            return seen_labels[key]
        seen_labels[key] = len(blocks)
        return None

    def cut(first_seen: int) -> None:
        # Only a heading between the two occurrences can be the next being's name.
        if last_heading is not None and last_heading[0] > first_seen:
            del blocks[last_heading[0]:]
            del facts[last_heading[1]:]

    def flush_para() -> None:
        if para:
            text = " ".join(x.strip() for x in para).strip()
            if para_label:
                key = para_label.pop()
                # Short label/value pairs become infobox facts; long ones stay in the body with a bold label.
                if len(text) <= 120 and len(facts) < 30 and not any(f[0] == key for f in facts):
                    facts.append([key, text])
                else:
                    blocks.append({"t": "kv", "k": key, "v": text})
            else:
                blocks.append({"t": "p", "text": text})
            para.clear()
        para_label.clear()

    def flush_list() -> None:
        if olist:
            blocks.append({"t": "ol", "items": list(olist)})
            olist.clear()

    prev_len = 0
    for raw in lines:
        s = raw.strip()
        if not s:
            flush_para()
            prev_len = 0
            continue
        # A short "Population: 92,000" line is complete; only a long (wrapped) value line or a
        # lowercase continuation carries on into the next line.
        if para_label and prev_len < 45 and not s[0].islower():
            flush_para()
        prev_len = len(s)
        # Some re-OCR pages have no blank lines, so a finished sentence followed by a label or
        # short heading line is treated as a paragraph break.
        if para and (para_label or para[-1].endswith((".", "!", "?", '"', "\u201d"))) and (
            LABEL_RE.match(s) or (len(s) <= 40 and is_heading_line(s))
        ):
            flush_para()
        if stop_on_repeat and not para and (lm := LABEL_RE.match(s)) and lm.group(1).strip().lower() in STAT_ANCHORS:
            first_seen = repeated(lm.group(1))
            if first_seen is not None:
                flush_list()
                cut(first_seen)
                break
        if PAGE_NUM_RE.match(s) or NUM_SOUP_RE.match(s) or SCALE_RE.match(s):
            continue
        m = NUMBERED_RE.match(s)
        if m and len(m.group(2)) > 1:
            flush_para()
            olist.append({"n": int(m.group(1)), "text": m.group(2).strip()})
            continue
        if olist and not m:
            # A wrapped key line continues the previous item.
            if not is_heading_line(s) and not FACT_RE.match(s) and len(s) < 120 and s[0].islower():
                olist[-1]["text"] += " " + s
                continue
            flush_list()
        fm = FACT_RE.match(s)
        if fm and not para:
            para_label.append(fm.group(1).strip())
            para.append(fm.group(2).strip())
            continue
        if is_heading_line(s) and not para:
            flush_list()
            last_heading = (len(blocks), len(facts))
            blocks.append({"t": "h", "text": s.title() if s.isupper() else s})
            continue
        para.append(s)
    flush_para()
    flush_list()

    # Drop empty headings (a heading followed directly by another heading or the end).
    cleaned: list[dict[str, Any]] = []
    for i, b in enumerate(blocks):
        if b["t"] == "h" and (i + 1 == len(blocks) or blocks[i + 1]["t"] == "h"):
            continue
        cleaned.append(b)
    lead = ""
    for b in cleaned:
        if b["t"] == "p" and len(b["text"]) >= 60:
            lead = b["text"]
            break
    return {"lead": lead, "facts": facts, "blocks": cleaned}


def build() -> dict[str, Any]:
    con = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    map_pages: dict[int, list[str]] = defaultdict(list)
    for slug, mp in con.execute("SELECT slug, master_page FROM world_maps"):
        map_pages[int(mp)].append(str(slug))
    books: dict[str, BookText] = {}
    for (bk,) in con.execute("SELECT DISTINCT book_code FROM book_pages"):
        rows = con.execute(
            """SELECT master_page, COALESCE(NULLIF(raw_text,''), reocr_text, legacy_raw_text)
               FROM book_pages WHERE book_code=? ORDER BY master_page""",
            (bk,),
        ).fetchall()
        books[str(bk)] = BookText([(int(r[0]), r[1]) for r in rows], set(map_pages))

    map_links: dict[str, list[dict[str, str]]] = defaultdict(list)
    for mslug, lslug, kind in con.execute("SELECT map_slug, location_slug, match_kind FROM world_map_locations"):
        map_links[f"locations:{lslug}"].append({"slug": str(mslug), "role": str(kind)})
    has_labels = con.execute("SELECT 1 FROM sqlite_master WHERE name='world_map_labels'").fetchone()
    if has_labels:
        for mslug, et, es in con.execute(
            "SELECT DISTINCT map_slug, entity_type, entity_slug FROM world_map_labels WHERE link_kind='named_entity'"
        ):
            map_links[f"{et}:{es}"].append({"slug": str(mslug), "role": "labelled"})

    stats: dict[str, Any] = defaultdict(int)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for et in ENTITY_TYPES:
        ents = con.execute(
            f"""SELECT e.slug, e.name, bp.book_code, e.master_page, e.master_page_end
                FROM {et} e JOIN book_pages bp ON bp.master_page = e.master_page
                ORDER BY bp.book_code, e.master_page"""  # noqa: S608 - fixed table names
        ).fetchall()
        located: list[tuple[str, str, str, int, int | None, int, bool]] = []
        for slug, name, bk, mp, mpe in ents:
            book = books.get(str(bk))
            if not book or mp is None:
                continue
            pos, kind = find_heading(book, str(name), int(mp))
            if pos >= 0:
                located.append((str(slug), str(name), str(bk), int(mp), mpe, pos, kind))
            else:
                stats[f"{et}_not_found"] += 1
        by_book: dict[str, list[int]] = defaultdict(list)
        for row in located:
            if row[6] in ("heading", "inline"):
                by_book[row[2]].append(row[5])
        for v in by_book.values():
            v.sort()

        articles: dict[str, Any] = {}
        for slug, name, bk, mp, mpe, pos, kind in located:
            book = books[bk]
            starts = by_book[bk]
            i = bisect_right(starts, pos)
            end = starts[i] if i < len(starts) else len(book.text)
            if mpe:
                last = book.offset_of(int(mpe) + 1)
                if last is not None:
                    end = min(end, last)
            span_pages = MAX_PAGES_AFTER.get(et, 4)
            hard = book.offset_of(mp + span_pages + 1)
            if hard is not None:
                end = min(end, hard)
            # A mention-anchored section has no reliable end heading, so keep it short.
            end = min(end, pos + (CAP_CHARS[et] if kind != "mention" else min(CAP_CHARS[et], 2500)))
            section = book.text[pos:end]
            # Skip the heading line itself; the article title already shows it.
            if kind == "heading" and "\n" in section:
                section = section.split("\n", 1)[1]
            elif kind == "inline":
                section = section.split(":", 1)[1].lstrip()
            art = structure(section, stop_on_repeat=et in ("deities", "creatures", "races", "occs"))
            # "Cost to\nZandragal: 500 P.P.E." wraps into a fake "Zandragal" label; the title is never a stat.
            own = norm_line(str(name))
            art["facts"] = [f for f in art["facts"] if norm_line(f[0]) != own]
            if not art["blocks"] and not art["facts"]:
                stats[f"{et}_empty"] += 1
                continue
            p0, p1 = mp, book.page_at(max(pos, end - 1))
            maps = sorted(map_links.get(f"{et}:{slug}", []), key=lambda m: ROLE_ORDER.get(m["role"], 9))
            seen = {m["slug"] for m in maps}
            for page in range(p0, p1 + 1):
                for ms in map_pages.get(page, []):
                    if ms not in seen:
                        maps.append({"slug": ms, "role": "in_section"})
                        seen.add(ms)
            art.update(
                {
                    "start_page": p0,
                    "end_page": p1,
                    "confidence": kind,
                    "maps": maps[:8],
                    "chars": len(section),
                }
            )
            articles[slug] = art
            stats[f"{et}_{kind}"] += 1
        (OUT_DIR / f"{et}.json").write_text(
            json.dumps(articles, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
        stats[f"{et}_total"] = len(ents)
        stats[f"{et}_articles"] = len(articles)
    con.close()
    return dict(stats)


def main() -> int:
    print(json.dumps(build(), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
