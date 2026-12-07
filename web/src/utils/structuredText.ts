/**
 * Pure parser turning reflowed Palladium Fantasy archival text into scannable
 * semantic blocks (paragraphs, labeled key/value rows, bullet lists, tables,
 * subheadings) and attribute pill strips.
 */

import { reflowArchivalText } from './textReflow.ts';

export type StructuredBlock =
  | { kind: 'paragraph'; text: string }
  | { kind: 'subheading'; text: string }
  | { kind: 'field'; label: string; value: string }
  | { kind: 'list'; items: Array<{ label?: string; text: string }> }
  | { kind: 'table'; headers: string[]; rows: string[][] };

export interface AttributePill {
  key: string;
  value: string;
}

const TABLE_LINE_RE = /\s\|\s|^\|/;
const BULLET_LINE_RE = /^(?:[•▪◦*]|\-\s+)\s*(.+)$/;
const NUMBERED_LINE_RE = /^(\d{1,2}[.)])\s+(.+)$/;
const LABELED_LINE_RE = /^([A-Z][A-Za-z0-9.\s/&'()-]{1,36}):\s+(.+)$/;

// Inline mechanical section labels that frequently appear mid-paragraph in Palladium books
const INLINE_LABEL_SPLIT_RE =
  /(?<=[.!?)])\s+((?:Note|Notes|Special|Special Note|Bonuses|Bonus|Penalties|Penalty|Limitations|Limitation|Natural Abilities|Combat|Attacks per Melee|Damage|Weapons|Equipment|Habitat|Allies|Enemies|Alignment|Attributes|Hit Points|S\.D\.C\.|P\.P\.E\.|I\.S\.P\.|Natural A\.R\.|Horror Factor|Saving Throw|Range|Duration|Casting Time|Base Skill|Prerequisites|O\.C\.C\. Skills|Secondary Skills|Magic|Psionics|Skills|Languages|Vulnerabilities|Size|Weight|Lifespan|Disposition|Appearance|Economy|Government|Military|Population|Example|Examples):)\s+/g;

const ATTR_ORDER = ['I.Q.', 'M.E.', 'M.A.', 'P.S.', 'P.P.', 'P.E.', 'P.B.', 'Spd.'];
const ATTR_CANON: Record<string, string> = {
  iq: 'I.Q.',
  'i.q.': 'I.Q.',
  me: 'M.E.',
  'm.e.': 'M.E.',
  ma: 'M.A.',
  'm.a.': 'M.A.',
  ps: 'P.S.',
  'p.s.': 'P.S.',
  pp: 'P.P.',
  'p.p.': 'P.P.',
  pe: 'P.E.',
  'p.e.': 'P.E.',
  pb: 'P.B.',
  'p.b.': 'P.B.',
  spd: 'Spd.',
  'spd.': 'Spd.',
  speed: 'Spd.',
};

function isLikelySubheading(line: string): boolean {
  if (line.length < 3 || line.length > 52) return false;
  if (/[.!?,;:]$/.test(line)) return false;
  if (!/^[A-Z0-9]/.test(line)) return false;
  const words = line.split(/\s+/);
  if (words.length > 7) return false;
  const capCount = words.filter((w) => /^[A-Z0-9&(]/.test(w)).length;
  return capCount / words.length >= 0.65;
}

function splitTableCells(line: string): string[] {
  // Only strip outer pipes when BOTH leading and trailing pipes wrap the row (GFM style).
  // A leading-only pipe like "| 16 | 17 | 18" denotes an intentionally blank corner header cell.
  const trimmed = line.trim();
  const unwrapped =
    trimmed.startsWith('|') && trimmed.endsWith('|')
      ? trimmed.slice(1, -1)
      : trimmed;
  return unwrapped.split('|').map((c) => c.trim());
}

/**
 * Parse raw or reflowed archival text into scannable semantic blocks.
 */
export function parseStructuredBlocks(raw: string): StructuredBlock[] {
  if (!raw || !raw.trim()) return [];
  const reflowed = reflowArchivalText(raw);
  if (!reflowed) return [];

  // Promote embedded mechanical labels (e.g. "...damage. Bonuses: +2...") onto their own lines
  const expanded = reflowed.replace(INLINE_LABEL_SPLIT_RE, '\n$1 ');

  const lines = expanded.split('\n');
  const blocks: StructuredBlock[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i].trim();
    if (!line) {
      i += 1;
      continue;
    }

    // 1. Consecutive pipe-separated table rows
    if (TABLE_LINE_RE.test(line)) {
      const tableLines: string[][] = [];
      while (i < lines.length && TABLE_LINE_RE.test(lines[i].trim())) {
        const rawRow = lines[i].trim();
        // Skip markdown divider rows like --- | ---
        if (!/^[\s|:-]+$/.test(rawRow)) {
          tableLines.push(splitTableCells(rawRow));
        }
        i += 1;
      }
      if (tableLines.length >= 2) {
        const colCount = Math.max(...tableLines.map((r) => r.length));
        const padded = tableLines.map((r) =>
          r.length < colCount ? [...r, ...Array<string>(colCount - r.length).fill('')] : r,
        );
        const [headers, ...rows] = padded;
        blocks.push({ kind: 'table', headers, rows });
      } else if (tableLines.length === 1) {
        blocks.push({ kind: 'paragraph', text: tableLines[0].filter(Boolean).join(' · ') });
      }
      continue;
    }

    // 2. Consecutive bulleted or numbered list items
    if (BULLET_LINE_RE.test(line) || NUMBERED_LINE_RE.test(line)) {
      const items: Array<{ label?: string; text: string }> = [];
      while (i < lines.length) {
        const cur = lines[i].trim();
        if (!cur) break;
        const bm = cur.match(BULLET_LINE_RE);
        const nm = !bm ? cur.match(NUMBERED_LINE_RE) : null;
        if (!bm && !nm) break;
        const body = (bm ? bm[1] : `${nm![1]} ${nm![2]}`).trim();
        const lm = body.match(LABELED_LINE_RE);
        if (lm && lm[1].split(/\s+/).length <= 5) {
          items.push({ label: lm[1].trim(), text: lm[2].trim() });
        } else {
          items.push({ text: body });
        }
        i += 1;
      }
      if (items.length > 0) {
        blocks.push({ kind: 'list', items });
      }
      continue;
    }

    // 3. Labeled key/value line (e.g. "Bonuses: +2 to strike")
    const fieldMatch = line.match(LABELED_LINE_RE);
    if (fieldMatch && fieldMatch[1].split(/\s+/).length <= 5) {
      blocks.push({
        kind: 'field',
        label: fieldMatch[1].trim(),
        value: fieldMatch[2].trim(),
      });
      i += 1;
      continue;
    }

    // 4. Short Title-Case subheading followed by content
    if (isLikelySubheading(line) && i + 1 < lines.length && lines[i + 1].trim() !== '') {
      blocks.push({ kind: 'subheading', text: line });
      i += 1;
      continue;
    }

    // 5. Standard narrative paragraph
    blocks.push({ kind: 'paragraph', text: line });
    i += 1;
  }

  return blocks;
}

/**
 * Parse a Palladium attributes JSON/object field into an ordered attribute pill strip.
 */
export function parseAttributesStrip(raw: unknown): AttributePill[] {
  if (raw === null || raw === undefined) return [];
  let obj: unknown = raw;
  if (typeof raw === 'string') {
    const trimmed = raw.trim();
    if (!trimmed) return [];
    if (trimmed.startsWith('{') && trimmed.endsWith('}')) {
      try {
        obj = JSON.parse(trimmed);
      } catch {
        return [];
      }
    } else {
      return [];
    }
  }
  if (!obj || typeof obj !== 'object' || Array.isArray(obj)) return [];

  const entries: AttributePill[] = [];
  for (const [k, v] of Object.entries(obj as Record<string, unknown>)) {
    if (v === null || v === undefined || String(v).trim() === '') continue;
    const normKey = ATTR_CANON[k.trim().toLowerCase()] ?? k.trim();
    entries.push({ key: normKey, value: String(v).trim() });
  }

  entries.sort((a, b) => {
    const ia = ATTR_ORDER.indexOf(a.key);
    const ib = ATTR_ORDER.indexOf(b.key);
    if (ia !== -1 && ib !== -1) return ia - ib;
    if (ia !== -1) return -1;
    if (ib !== -1) return 1;
    return a.key.localeCompare(b.key);
  });

  return entries;
}
