/**
 * Deep module for reflowing archival OCR/PDF text into readable paragraphs.
 *
 * Interface:
 *   reflowArchivalText(raw: string): string
 *
 * Invariants:
 *   - Pure, deterministic, zero side effects; never mutates DB provenance.
 *   - Removes hard PDF column-wrap line breaks, soft hyphens, and unnecessary
 *     blank lines / spurious paragraph splits.
 *   - Preserves genuine semantic structure: labeled Palladium stat/field lines,
 *     pipe-separated tables, numbered/bulleted lists, short Title-Case lists,
 *     and true paragraph breaks between multi-sentence narrative blocks.
 */

const COMPOUND_HYPHEN_PREFIXES = new Set([
  'all',
  'anti',
  'bio',
  'co',
  'cross',
  'cyber',
  'double',
  'eight',
  'ex',
  'extra',
  'first',
  'five',
  'four',
  'full',
  'half',
  'hand',
  'high',
  'inter',
  'long',
  'low',
  'mega',
  'mid',
  'mini',
  'multi',
  'nine',
  'non',
  'off',
  'one',
  'out',
  'over',
  'post',
  'pre',
  'pseudo',
  're',
  'second',
  'self',
  'semi',
  'seven',
  'short',
  'six',
  'sub',
  'super',
  'ten',
  'third',
  'three',
  'tri',
  'triple',
  'two',
  'ultra',
  'under',
  'well',
]);

const SENTENCE_END_RE = /[.!?:]["')\]\u201d\u2019]*$/;
const TABLE_ROW_RE = /\s\|\s|^\|/;
const BULLET_OR_NUMBERED_RE = /^(?:[•▪◦*]|\-\s+|(?:\d{1,2}|[A-Za-z])[.)]\s+)/;
const LABELED_FIELD_RE = /^[A-Z][A-Za-z0-9.\s/&'()-]{1,34}:(?:\s|$)/;
const STEP_OR_LEVEL_RE =
  /^(?:Step\s+\d+|Level\s+(?:\d+|One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten|Eleven|Twelve|Thirteen|Fourteen|Fifteen)\b|Part\s+[IVX\d]+)/i;
const CONTINUATION_START_RE = /^(?:[a-z]|&|\+\d|-\d|\d+%|\)|\]|,|;)/;
const TRAILING_CONNECTOR_RE =
  /\b(?:a|an|the|and|or|but|of|to|in|on|at|by|for|from|with|into|onto|upon|as|is|are|was|were|be|that|which|who|whose|when|where|while|if|than|per|his|her|its|their|our|your|this|these|those|not|no|can|may|will|must|should|would|could|has|have|had|very|only|also|even|just|more|most|much|such|both|each|every|some|any)$/i;

function isTableLine(line: string): boolean {
  return TABLE_ROW_RE.test(line);
}

function isBulletLine(line: string): boolean {
  return BULLET_OR_NUMBERED_RE.test(line);
}

function isLabeledField(line: string): boolean {
  if (!LABELED_FIELD_RE.test(line)) return false;
  // Exclude regular prose sentences that happen to contain a colon far into the line
  const colonIdx = line.indexOf(':');
  const label = line.slice(0, colonIdx).trim();
  return label.split(/\s+/).length <= 5;
}

function isHeadingOrShortItem(line: string): boolean {
  if (line.length === 0 || line.length > 48) return false;
  if (isTableLine(line) || isBulletLine(line) || isLabeledField(line)) return false;
  if (/[.!?,;-]$/.test(line)) return false;
  if (!/^[A-Z0-9]/.test(line)) return false;
  const words = line.split(/\s+/);
  if (words.length > 6) return false;
  if (TRAILING_CONNECTOR_RE.test(line)) return false;
  // Reject lowercase prose fragments that just happen to start with a capitalized word
  const capWords = words.filter((w) => /^[A-Z0-9&(]/.test(w)).length;
  return capWords / words.length >= 0.6;
}

function isStructuralStart(line: string): boolean {
  return (
    isTableLine(line) ||
    isBulletLine(line) ||
    isLabeledField(line) ||
    STEP_OR_LEVEL_RE.test(line)
  );
}

function joinWrappedLine(prev: string, next: string): string {
  // Rejoin end-of-line hyphenation splits (e.g. "tempo-" + "rarily" -> "temporarily")
  const hyphenMatch = prev.match(/^(.*?)([A-Za-z]{2,})-$/);
  if (hyphenMatch && /^[a-z]{2,}/.test(next)) {
    const [, prefix, stem] = hyphenMatch;
    if (COMPOUND_HYPHEN_PREFIXES.has(stem.toLowerCase())) {
      return `${prefix}${stem}-${next}`;
    }
    return `${prefix}${stem}${next}`;
  }
  return `${prev} ${next}`;
}

interface RawLine {
  text: string;
  hadBlankBefore: boolean;
}

/**
 * Reflow archival OCR / PDF column-wrapped text into clean readable paragraphs.
 * Preserves tables, labeled stat lines, lists, and genuine narrative paragraphs
 * while removing hard column-wrap breaks and unnecessary blank lines.
 */
export function reflowArchivalText(raw: string): string {
  if (!raw) return '';

  // 1. Normalize line endings and soft hyphens
  const normalized = raw
    .replace(/\r\n?/g, '\n')
    .replace(/([A-Za-z])\u00ad\s*\n\s*([a-z])/g, '$1$2')
    .replace(/\u00ad/g, '');

  // 2. Collect non-empty trimmed lines while recording whether a blank line preceded each
  const rawLines: RawLine[] = [];
  let sawBlank = false;
  for (const part of normalized.split('\n')) {
    const cleaned = part.replace(/[ \t]+/g, ' ').trim();
    if (!cleaned) {
      if (rawLines.length > 0) sawBlank = true;
      continue;
    }
    rawLines.push({ text: cleaned, hadBlankBefore: sawBlank });
    sawBlank = false;
  }

  if (rawLines.length === 0) return '';

  interface OutputBlock {
    text: string;
    kind: 'prose' | 'heading' | 'field' | 'list' | 'table';
    blankBefore: boolean;
  }

  const classify = (line: string): OutputBlock['kind'] => {
    if (isTableLine(line)) return 'table';
    if (isBulletLine(line)) return 'list';
    if (isLabeledField(line) || STEP_OR_LEVEL_RE.test(line)) return 'field';
    if (isHeadingOrShortItem(line)) return 'heading';
    return 'prose';
  };

  const blocks: OutputBlock[] = [];

  for (let i = 0; i < rawLines.length; i++) {
    const { text, hadBlankBefore } = rawLines[i];
    const kind = classify(text);

    if (blocks.length === 0) {
      blocks.push({ text, kind, blankBefore: false });
      continue;
    }

    const prev = blocks[blocks.length - 1];
    const prevEndedSentence = SENTENCE_END_RE.test(prev.text);
    const prevEndedHyphen = /[A-Za-z]{2,}-$/.test(prev.text);
    const nextContinuesSentence = CONTINUATION_START_RE.test(text);

    // Always keep tables and explicit structural starts on their own line
    if (kind === 'table' || prev.kind === 'table') {
      const wantBlank = hadBlankBefore && prev.kind !== 'table' && kind === 'table';
      blocks.push({ text, kind, blankBefore: wantBlank });
      continue;
    }

    if (isStructuralStart(text)) {
      // Collapse blank lines between consecutive fields/lists or after headings
      const wantBlank =
        hadBlankBefore &&
        prev.kind === 'prose' &&
        prevEndedSentence &&
        prev.text.length >= 120;
      blocks.push({ text, kind, blankBefore: wantBlank });
      continue;
    }

    // Continuation of an unfinished sentence or hyphenated word — ALWAYS merge,
    // even if a spurious blank line intervened (the core "unnecessary new-paragraph" case).
    if (prevEndedHyphen || nextContinuesSentence) {
      prev.text = joinWrappedLine(prev.text, text);
      if (prev.kind === 'heading') prev.kind = 'prose';
      continue;
    }

    // Mid-sentence wrap where previous prose/field/list line did not finish a sentence
    if (
      (prev.kind === 'prose' || prev.kind === 'field' || prev.kind === 'list') &&
      !prevEndedSentence
    ) {
      // Short complete labeled field (e.g. "P.P.E.: One", "Duration: Instant") followed by a
      // capitalized narrative sentence: start the body prose cleanly on the next line.
      const prevIsShortCompleteField =
        prev.kind === 'field' &&
        prev.text.length <= 44 &&
        !/[,;(\-]$/.test(prev.text) &&
        !TRAILING_CONNECTOR_RE.test(prev.text) &&
        /^[A-Z]/.test(text);
      if (prevIsShortCompleteField) {
        blocks.push({ text, kind, blankBefore: false });
        continue;
      }
      // Exception: preserve short Title-Case list items that follow another short list item
      if (kind === 'heading' && prev.kind === 'list' && prev.text.length <= 42) {
        blocks.push({ text, kind: 'heading', blankBefore: false });
        continue;
      }
      prev.text = joinWrappedLine(prev.text, text);
      continue;
    }

    // Short Title-Case heading or vertical list item (e.g., spell list or section title)
    if (kind === 'heading') {
      const wantBlank =
        hadBlankBefore && prev.kind === 'prose' && prev.text.length >= 120;
      blocks.push({ text, kind: 'heading', blankBefore: wantBlank });
      continue;
    }

    // Previous block was a heading — start body directly beneath with NO blank line
    if (prev.kind === 'heading') {
      blocks.push({ text, kind, blankBefore: false });
      continue;
    }

    // Previous block ended a sentence and next line starts a new Capitalized sentence:
    // - If there was NO blank line and the previous line was a narrow PDF column wrap,
    //   keep flowing in the same paragraph (avoids single-sentence choppy paragraphs!).
    // - If there WAS an explicit blank line AND both sides look like full paragraphs,
    //   preserve a single clean paragraph break (\n\n).
    if (!hadBlankBefore) {
      if (prev.kind === 'prose') {
        prev.text = joinWrappedLine(prev.text, text);
        continue;
      }
      // After a labeled field (e.g. "P.P.E.: One") or bullet, start body prose on next line
      blocks.push({ text, kind, blankBefore: false });
      continue;
    }

    // Explicit blank line between two complete prose blocks: preserve paragraph break
    // only if previous prose block is substantial (>= 100 chars) so stray short fragments don't split.
    const preserveParagraphBreak = prev.kind === 'prose' && prev.text.length >= 100;
    if (preserveParagraphBreak) {
      blocks.push({ text, kind, blankBefore: true });
    } else if (prev.kind === 'prose') {
      prev.text = joinWrappedLine(prev.text, text);
    } else {
      blocks.push({ text, kind, blankBefore: false });
    }
  }

  let out = '';
  for (let i = 0; i < blocks.length; i++) {
    const b = blocks[i];
    if (i > 0) {
      out += b.blankBefore ? '\n\n' : '\n';
    }
    out += b.text;
  }
  return out;
}
