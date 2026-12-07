/**
 * Palladium Fantasy RPG 2nd Edition — Creature Rapid Stat Generator & Combat-Ready Encounter Engine.
 *
 * Zero-hallucination design:
 *  - Rolls ONLY the creature's printed dice formulas (attributes_json, hit_points, sdc, ppe, isp,
 *    natural_ar, horror_factor, attacks_per_melee, damage_summary, bonuses_summary).
 *  - Unprinted / "Not applicable" / "None" / "Varies" fields are faithfully marked unspecified
 *    and NEVER fabricated with invented defaults.
 *  - Reuses authentic 2e attribute bonus rules from palladiumRules.ts (B01 M-0050..M-0053).
 *  - Zero DOM dependencies — directly unit-testable in Node.
 */

import type { CompendiumEntity } from '../types/compendium';
import {
  ATTR_LABELS,
  getAttributeBonusText,
  getIqSkillBonus,
  type AttrKey,
} from './palladiumRules.ts';

export type RngFn = () => number;
export type CreatureAgeStage = 'default' | 'adult' | 'hatchling';
export type CombatantStatus = 'Active' | 'Bloodied' | 'Incapacitated' | 'Dead';

export interface FormulaContext {
  level?: number;
  stage?: CreatureAgeStage;
  attrs?: Partial<Record<AttrKey, number>>;
  allowExceptional?: boolean;
  rng?: RngFn;
}

export interface RolledFormulaResult {
  raw: string | null;
  activeFormula: string | null;
  rollable: boolean;
  total: number | null;
  breakdown: string;
  note: string | null;
}

export interface RolledCreatureAttr {
  key: AttrKey;
  label: string;
  formula: string;
  total: number | null;
  breakdown: string;
  bonusText: string;
  isSupernatural?: boolean;
}

export interface DerivedAttrBonuses {
  iqSkillBonus: number;
  mePsionicSave: number;
  meInsanitySave: number;
  psDamageBonus: number;
  psSupernatural: boolean;
  ppCombatBonus: number;
  peComaBonus: number;
  peMagicPoisonSave: number;
  spdFtPerMelee: number | null;
}

export interface ParsedCreatureBonuses {
  initiative: number;
  strike: number;
  parry: number;
  dodge: number;
  damage: number;
  rollWithImpact: number;
  pullPunch: number;
  saveMagic: number;
  savePoison: number;
  savePsionics: number;
  saveHorrorFactor: number;
  saveAll: number;
  rawSummary: string | null;
}

export interface CreatureAttackOption {
  id: string;
  label: string;
  formula: string;
  addsPsBonus: boolean;
  note: string | null;
}

export interface GeneratedCreatureSpecimen {
  index: number;
  label: string;
  creatureName: string;
  slug: string;
  bookCode: string | null;
  masterRef: string | null;
  creatureType: string | null;
  alignment: string | null;
  level: number;
  stage: CreatureAgeStage;
  attributes: RolledCreatureAttr[];
  attrValues: Partial<Record<AttrKey, number>>;
  derivedBonuses: DerivedAttrBonuses;
  hitPoints: RolledFormulaResult;
  sdc: RolledFormulaResult;
  ppe: RolledFormulaResult;
  isp: RolledFormulaResult;
  naturalAr: RolledFormulaResult;
  horrorFactor: RolledFormulaResult;
  attacksPerMelee: {
    count: number | null;
    raw: string | null;
    note: string | null;
  };
  parsedBonuses: ParsedCreatureBonuses;
  attacks: CreatureAttackOption[];
}

export interface CombatantPools {
  hpCurrent: number | null;
  hpMax: number | null;
  sdcCurrent: number | null;
  sdcMax: number | null;
  ppeCurrent: number | null;
  ppeMax: number | null;
  ispCurrent: number | null;
  ispMax: number | null;
}

export interface CombatReadyCreature {
  id: string;
  label: string;
  specimen: GeneratedCreatureSpecimen;
  initiativeDie: number;
  initiativeBonus: number;
  initiativeTotal: number;
  attacksPerMelee: number | null;
  attacksRemaining: number | null;
  naturalAr: number | null;
  horrorFactor: number | null;
  combatTotals: {
    initiative: number;
    strike: number;
    parry: number;
    dodge: number;
    damageBonus: number;
    rollWithImpact: number;
    pullPunch: number;
  };
  saves: {
    magic: number;
    poison: number;
    psionics: number;
    horrorFactor: number;
    comaDeathPct: number;
  };
  pools: CombatantPools;
  status: CombatantStatus;
  lastActionNote: string | null;
}

export interface CombatEncounterState {
  creatureName: string;
  slug: string;
  level: number;
  stage: CreatureAgeStage;
  round: number;
  combatants: CombatReadyCreature[];
}

export interface DamageResolution {
  combatant: CombatReadyCreature;
  outcome: string;
  penetrated: boolean;
  sdcTaken: number;
  hpTaken: number;
}

const ATTR_ORDER: AttrKey[] = ['IQ', 'ME', 'MA', 'PS', 'PP', 'PE', 'PB', 'Spd'];

const ATTR_KEY_MAP: Record<string, AttrKey> = {
  iq: 'IQ',
  me: 'ME',
  ma: 'MA',
  ps: 'PS',
  pp: 'PP',
  pe: 'PE',
  pb: 'PB',
  spd: 'Spd',
  speed: 'Spd',
};

const WORD_NUMBERS: Record<string, number> = {
  one: 1,
  two: 2,
  three: 3,
  four: 4,
  five: 5,
  six: 6,
  seven: 7,
  eight: 8,
  nine: 9,
  ten: 10,
  eleven: 11,
  twelve: 12,
};

const NON_ROLLABLE_RE = /^(?:none|n\/a|not\s+applicable|inapplicable|varies|variable|unknown|special|see\s+)/i;

function rollDie(sides: number, rng: RngFn = Math.random): number {
  const safeSides = Math.max(1, Math.floor(sides));
  return Math.floor(rng() * safeSides) + 1;
}

function rollDice(count: number, sides: number, rng: RngFn = Math.random): number[] {
  const safeCount = Math.max(0, Math.min(100, Math.floor(count)));
  const out: number[] = [];
  for (let i = 0; i < safeCount; i += 1) {
    out.push(rollDie(sides, rng));
  }
  return out;
}

function pickStr(entity: CompendiumEntity, ...keys: string[]): string | null {
  for (const k of keys) {
    const v = entity[k];
    if (v !== null && v !== undefined && String(v).trim() !== '') {
      return String(v).trim();
    }
  }
  return null;
}

/** Detect whether a creature defines Adult vs Hatchling stat lines (e.g. Dragons). */
export function detectCreatureAgeStages(creature: CompendiumEntity): CreatureAgeStage[] {
  const fields = [
    pickStr(creature, 'hit_points', 'hp'),
    pickStr(creature, 'sdc'),
    pickStr(creature, 'ppe'),
    pickStr(creature, 'natural_ar', 'ar'),
    pickStr(creature, 'horror_factor'),
  ]
    .filter(Boolean)
    .join(' ');
  if (/\badult\s*:/i.test(fields) && /\bhatchling\s*:/i.test(fields)) {
    return ['adult', 'hatchling'];
  }
  return ['default'];
}

/** Slice stage-specific clause ("Adult: ...; Hatchling: ...") when present. */
export function selectStageClause(raw: string, stage: CreatureAgeStage): string {
  const text = raw.trim();
  if (!text) return '';
  if (stage === 'hatchling') {
    const hm = text.match(/hatchling\s*:\s*([^;\n]+)/i);
    if (hm) return hm[1].trim();
  }
  if (stage === 'adult' || stage === 'default') {
    const am = text.match(/adult\s*:\s*([^;\n]+)/i);
    if (am) return am[1].trim();
  }
  return text;
}

/**
 * Parse and roll a Palladium Fantasy dice/stat formula faithfully.
 * Supports:
 *   - 3D6, 2D6+5, 4D6+10, 2D4x10, 1D6x10+40, 3D4x100+40, 6D6x3
 *   - Prefix flat+dice: 24+2D6, 14+1D6, 16+2D6 (20 minimum)
 *   - Attribute-derived: "P.E. attribute number plus 1D6 per level of experience",
 *     "P.E. +20 in addition to 2D6 per level of experience",
 *     "6D6x10 +P.E. attribute number", "M.E.x5", "M.A.x10+10", "200 +M.E. attribute number"
 *   - Flat numbers ("55", "12") and word numbers ("One point")
 *   - Gracefully marks non-rollable/missing entries without inventing stats.
 */
export function parseCreatureFormula(
  raw: string | null | undefined,
  context: FormulaContext = {},
): RolledFormulaResult {
  if (!raw || !raw.trim()) {
    return {
      raw: null,
      activeFormula: null,
      rollable: false,
      total: null,
      breakdown: 'Not specified in source',
      note: null,
    };
  }

  const rng = context.rng ?? Math.random;
  const level = Math.max(1, Math.min(20, Math.floor(context.level ?? 1)));
  const stage = context.stage ?? 'default';
  const attrs = context.attrs ?? {};
  const clause = selectStageClause(raw, stage);

  // Guard against explicitly non-rollable text ("Not applicable", "None", "Varies")
  if (NON_ROLLABLE_RE.test(clause)) {
    return {
      raw,
      activeFormula: clause,
      rollable: false,
      total: null,
      breakdown: clause,
      note: null,
    };
  }

  // Extract optional "(X minimum)" clamp
  const minMatch = clause.match(/\((\d+)\s*min(?:imum)?\)/i);
  const minClamp = minMatch ? Number(minMatch[1]) : null;

  // Strip trailing non-formula prose after first semicolon or "S.D.C.:" bleed
  const primarySegment = clause.split(/;\s*|\bS\.D\.C\.?\s*:/i)[0].trim();

  // Track components cleanly
  const parts: string[] = [];
  let total = 0;
  let matchedSomething = false;
  let working = primarySegment;

  // 1. Check for Attribute * Multiplier (e.g., "M.E.x5", "M.E. x2", "M.A.x10+10")
  const attrMultRe = /\b(P\.?E\.?|M\.?E\.?|M\.?A\.?|P\.?S\.?|I\.?Q\.?)\s*[x×*]\s*(\d+)(?:\s*\+\s*(\d+))?/i;
  const attrMultMatch = working.match(attrMultRe);
  if (attrMultMatch) {
    const key = ATTR_KEY_MAP[attrMultMatch[1].replace(/\./g, '').toLowerCase()];
    const mult = Number(attrMultMatch[2]);
    const addFlat = attrMultMatch[3] ? Number(attrMultMatch[3]) : 0;
    const attrVal = key ? attrs[key] : undefined;
    if (attrVal !== undefined) {
      const subtotal = attrVal * mult + addFlat;
      total += subtotal;
      parts.push(
        addFlat > 0
          ? `${key}(${attrVal})×${mult}+${addFlat}=${subtotal}`
          : `${key}(${attrVal})×${mult}=${subtotal}`,
      );
      matchedSomething = true;
      working = working.replace(attrMultRe, ' ');
    } else {
      return {
        raw,
        activeFormula: primarySegment,
        rollable: false,
        total: null,
        breakdown: `${primarySegment} (requires rolled ${key ?? 'attribute'})`,
        note: 'Source formula depends on an attribute not specified in this stat block.',
      };
    }
  }

  // 2. Check for standalone attribute addition ("P.E. attribute number", "+P.E.", "P.E. +20")
  const attrRefRe = /(?:\bplus\s+|\+\s*)?\b(P\.?E\.?|M\.?E\.?|M\.?A\.?)(?:\s+attribute)?(?:\s+number)?\b/i;
  const attrRefMatch = working.match(attrRefRe);
  if (attrRefMatch) {
    const key = ATTR_KEY_MAP[attrRefMatch[1].replace(/\./g, '').toLowerCase()];
    const attrVal = key ? attrs[key] : undefined;
    if (attrVal !== undefined) {
      total += attrVal;
      parts.push(`${key}(${attrVal})`);
      matchedSomething = true;
      working = working.replace(attrRefRe, ' ');
    } else {
      // If a dice expression is ALSO present (e.g., "6D6 + P.E." on a creature without attributes_json),
      // still roll the dice portion and note that P.E. must be added if known.
      working = working.replace(attrRefRe, ' ');
      parts.push(`+${key ?? 'Attr'}(unprinted)`);
    }
  }

  // 3. Check for per-level dice ("+ 1D6 per level", "plus 2D6 per level of experience", "10 points per each additional level")
  const perLvlDiceRe = /(?:plus|in\s+addition\s+to|\+)?\s*(\d+)D(\d+)\s*(?:[x×*]\s*(\d+))?\s*per\s+(?:each\s+)?(?:additional\s+)?level(?:\s+of\s+experience)?/i;
  const perLvlDiceMatch = working.match(perLvlDiceRe);
  if (perLvlDiceMatch) {
    const perCount = Number(perLvlDiceMatch[1]);
    const perSides = Number(perLvlDiceMatch[2]);
    const perMult = perLvlDiceMatch[3] ? Number(perLvlDiceMatch[3]) : 1;
    const isAdditional = /additional\s+level/i.test(perLvlDiceMatch[0]);
    const lvlCount = isAdditional ? Math.max(0, level - 1) : level;
    if (lvlCount > 0) {
      const dice = rollDice(perCount * lvlCount, perSides, rng);
      const sum = dice.reduce((a, b) => a + b, 0) * perMult;
      total += sum;
      const multStr = perMult > 1 ? `×${perMult}` : '';
      parts.push(`Lvl${level}(${perCount}D${perSides}${multStr}/lvl)=${sum}`);
    } else {
      parts.push(`Lvl1(+0 additional)`);
    }
    matchedSomething = true;
    working = working.replace(perLvlDiceRe, ' ');
  } else {
    const perLvlFlatRe = /(?:gains\s+(?:an\s+additional\s+)?|gets\s+|\+\s*)(\d+|ten|five|six|eight|four|two)\s*(?:points?\s+)?per\s+(?:each\s+)?(?:additional\s+)?level/i;
    const perLvlFlatMatch = working.match(perLvlFlatRe);
    if (perLvlFlatMatch) {
      const rawAmt = perLvlFlatMatch[1].toLowerCase();
      const perAmt = WORD_NUMBERS[rawAmt] ?? Number(rawAmt);
      const isAdditional = /additional/i.test(perLvlFlatMatch[0]);
      const lvlCount = isAdditional ? Math.max(0, level - 1) : level;
      const bonus = perAmt * lvlCount;
      total += bonus;
      parts.push(`Lvl${level}(+${perAmt}/lvl)=+${bonus}`);
      matchedSomething = true;
      working = working.replace(perLvlFlatRe, ' ');
    }
  }

  // 4. Primary dice expression: supports BOTH "24+2D6" (prefix flat) and "3D4x100+40" (suffix mult/flat)
  const diceRe = /(?:(\d+)\s*\+\s*)?(\d+)D(\d+)(?:\s*[x×*]\s*(\d+))?(?:\s*([+-])\s*(\d+))?/i;
  const diceMatch = working.match(diceRe);
  if (diceMatch) {
    const prefixFlat = diceMatch[1] ? Number(diceMatch[1]) : 0;
    const count = Number(diceMatch[2]);
    const sides = Number(diceMatch[3]);
    const mult = diceMatch[4] ? Number(diceMatch[4]) : 1;
    const sign = diceMatch[5] === '-' ? -1 : 1;
    const suffixFlat = diceMatch[6] ? Number(diceMatch[6]) * sign : 0;

    const baseDice = rollDice(count, sides, rng);
    const natSum = baseDice.reduce((a, b) => a + b, 0);

    // Palladium 2e exceptional attribute rule (B01 M-0050, p.14) — ONLY when explicitly requested on attributes
    const excDice: number[] = [];
    if (context.allowExceptional && sides === 6 && mult === 1 && prefixFlat === 0) {
      if (count === 3 && natSum >= 16) {
        const b1 = rollDie(6, rng);
        excDice.push(b1);
        if (b1 === 6) excDice.push(rollDie(6, rng));
      } else if (count === 2 && natSum === 12) {
        excDice.push(rollDie(6, rng));
      }
    }

    const excSum = excDice.reduce((a, b) => a + b, 0);
    const rollSubtotal = prefixFlat + natSum * mult + suffixFlat + excSum;
    total += rollSubtotal;
    matchedSomething = true;

    const diceStr = `${count}D${sides}[${baseDice.join(',')}]`;
    const multStr = mult > 1 ? `×${mult}` : '';
    const preStr = prefixFlat > 0 ? `${prefixFlat}+` : '';
    const sufStr = suffixFlat > 0 ? `+${suffixFlat}` : suffixFlat < 0 ? `${suffixFlat}` : '';
    const excStr = excDice.length > 0 ? `+exc[${excDice.join(',')}]` : '';
    parts.push(`${preStr}${diceStr}${multStr}${sufStr}${excStr}=${rollSubtotal}`);
    working = working.replace(diceRe, ' ');

    // Also capture any leading flat modifier left behind (e.g., "P.E. +20" where P.E. was already consumed)
    const leftoverFlat = working.match(/^\s*\+\s*(\d+)\b/);
    if (leftoverFlat) {
      const f = Number(leftoverFlat[1]);
      total += f;
      parts.push(`+${f}`);
    }
  } else if (matchedSomething) {
    // Attribute/per-level matched without extra dice; check for flat bonus like "P.E. +20" or "200 + M.E."
    const flatLead = working.match(/(?:^|\s)\+?\s*(\d+)\b/);
    if (flatLead) {
      const f = Number(flatLead[1]);
      total += f;
      parts.push(`+${f}`);
    }
  } else {
    // 5. Flat numeric value (e.g., "55", "12", "10 (11 for Elders)", "One point")
    const numMatch = primarySegment.match(/^(?:about\s+|approximately\s+)?(\d+)\b/i);
    if (numMatch) {
      total = Number(numMatch[1]);
      parts.push(`Flat ${total}`);
      matchedSomething = true;
    } else {
      const wordMatch = primarySegment.match(/^(?:a\s+single\s+[\w\s]+has\s+a\s+[\w\s]+of\s+)?(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b/i);
      if (wordMatch) {
        total = WORD_NUMBERS[wordMatch[1].toLowerCase()];
        parts.push(`Flat ${total}`);
        matchedSomething = true;
      }
    }
  }

  if (!matchedSomething) {
    return {
      raw,
      activeFormula: primarySegment,
      rollable: false,
      total: null,
      breakdown: primarySegment,
      note: 'Non-standard stat text — see printed entry.',
    };
  }

  if (minClamp !== null && total < minClamp) {
    parts.push(`min→${minClamp}`);
    total = minClamp;
  }

  total = Math.max(0, total);
  const note = raw.length > primarySegment.length + 3 ? raw : null;
  return {
    raw,
    activeFormula: primarySegment,
    rollable: true,
    total,
    breakdown: parts.join(' + ').replace(/\+ \+/g, '+ '),
    note,
  };
}

/** Parse attributes_json / attributes field on a creature into normalized AttrKey -> formula map. */
export function parseCreatureAttributesMap(creature: CompendiumEntity): Partial<Record<AttrKey, string>> {
  const raw = creature.attributes_json ?? creature.attributes;
  if (!raw) return {};

  let obj: Record<string, unknown> | null = null;
  if (typeof raw === 'object' && !Array.isArray(raw)) {
    obj = raw as Record<string, unknown>;
  } else if (typeof raw === 'string') {
    const trimmed = raw.trim();
    if (trimmed.startsWith('{')) {
      try {
        const parsed = JSON.parse(trimmed);
        if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
          obj = parsed as Record<string, unknown>;
        }
      } catch {
        obj = null;
      }
    }
  }

  const out: Partial<Record<AttrKey, string>> = {};
  if (obj) {
    for (const [k, v] of Object.entries(obj)) {
      const mapped = ATTR_KEY_MAP[k.replace(/\./g, '').trim().toLowerCase()];
      if (mapped && v !== null && v !== undefined && String(v).trim() !== '') {
        out[mapped] = String(v).trim();
      }
    }
  }
  return out;
}

/** Compute numeric Palladium 2e attribute bonuses (B01 M-0052, p.16). */
export function computeDerivedAttrBonuses(
  attrs: Partial<Record<AttrKey, number>>,
  psSupernatural = false,
): DerivedAttrBonuses {
  const iq = attrs.IQ ?? 0;
  const me = attrs.ME ?? 0;
  const ps = attrs.PS ?? 0;
  const pp = attrs.PP ?? 0;
  const pe = attrs.PE ?? 0;
  const spd = attrs.Spd;

  const comaTable: Record<number, number> = {
    16: 4, 17: 5, 18: 6, 19: 8, 20: 10, 21: 12, 22: 14, 23: 16,
    24: 18, 25: 20, 26: 22, 27: 24, 28: 26, 29: 28, 30: 30,
  };

  return {
    iqSkillBonus: iq >= 16 ? getIqSkillBonus(iq) : 0,
    mePsionicSave: me >= 16 ? Math.floor((me - 14) / 2) : 0,
    meInsanitySave: me >= 20 ? me - 17 : me >= 16 ? Math.floor((me - 14) / 2) : 0,
    psDamageBonus: ps >= 16 ? ps - 15 : 0,
    psSupernatural,
    ppCombatBonus: pp >= 16 ? Math.floor((pp - 14) / 2) : 0,
    peComaBonus: pe >= 16 ? (pe >= 30 ? 30 : (comaTable[pe] ?? 4)) : 0,
    peMagicPoisonSave: pe >= 16 ? Math.floor((pe - 14) / 2) : 0,
    spdFtPerMelee: spd !== undefined ? spd * 15 : null,
  };
}

/** Parse numeric Attacks per Melee from Palladium text ("Four", "Nine (9)", "2; claws...", "1D4+2"). */
export function parseCreatureAttacksPerMelee(
  raw: string | null | undefined,
  rng: RngFn = Math.random,
): { count: number | null; raw: string | null; note: string | null } {
  if (!raw || !raw.trim()) {
    return { count: null, raw: null, note: null };
  }
  const text = raw.trim();
  if (NON_ROLLABLE_RE.test(text)) {
    return { count: null, raw: text, note: text };
  }

  // Dice formula first (e.g. "1D4+2 attacks per melee")
  const diceM = text.match(/^(\d+)D(\d+)(?:\+(\d+))?/i);
  if (diceM) {
    const rolled = parseCreatureFormula(diceM[0], { rng });
    return { count: rolled.total, raw: text, note: text };
  }

  // Parenthetical digit like "Nine (9) attacks"
  const parenM = text.match(/^(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s*\((\d+)\)/i);
  if (parenM) {
    return { count: Number(parenM[1]), raw: text, note: text.length > 24 ? text : null };
  }

  // Leading integer ("2", "5", "4 hand to hand") — ignore "+1 attack per melee" (modifier, not base)
  const leadNum = text.match(/^(\d+)\b/);
  if (leadNum && !text.startsWith('+')) {
    return { count: Number(leadNum[1]), raw: text, note: text.length > 16 ? text : null };
  }

  // Leading English number word ("Four hand to hand attacks per melee")
  const leadWord = text.match(/^(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b/i);
  if (leadWord) {
    return {
      count: WORD_NUMBERS[leadWord[1].toLowerCase()],
      raw: text,
      note: text.length > 16 ? text : null,
    };
  }

  return { count: null, raw: text, note: text };
}

/** Parse Palladium bonuses_summary strings (including chained "+3 to strike, parry, dodge"). */
export function parseCreatureBonuses(bonusesSummary: string | null | undefined): ParsedCreatureBonuses {
  const result: ParsedCreatureBonuses = {
    initiative: 0,
    strike: 0,
    parry: 0,
    dodge: 0,
    damage: 0,
    rollWithImpact: 0,
    pullPunch: 0,
    saveMagic: 0,
    savePoison: 0,
    savePsionics: 0,
    saveHorrorFactor: 0,
    saveAll: 0,
    rawSummary: bonusesSummary?.trim() || null,
  };
  if (!bonusesSummary || !bonusesSummary.trim()) return result;

  // Match each "+N <clause up to next +N or sentence boundary>"
  const clauseRe = /([+-]\d+)\s+([^+.;\n]+)/g;
  for (const m of bonusesSummary.matchAll(clauseRe)) {
    const val = Number(m[1]);
    const desc = m[2].toLowerCase();
    // Skip conditional/parenthetical percent bonuses like "+10% to track"
    if (desc.startsWith('%')) continue;

    if (/\binitiative\b/.test(desc)) {
      result.initiative = Math.max(result.initiative, val);
    }
    if (/\bstrike\b/.test(desc)) {
      result.strike = Math.max(result.strike, val);
    }
    if (/\bparry\b/.test(desc)) {
      result.parry = Math.max(result.parry, val);
    }
    if (/\bdodge\b/.test(desc)) {
      result.dodge = Math.max(result.dodge, val);
    }
    if (/\bto\s+damage\b|\bdamage\s+bonus\b/.test(desc)) {
      result.damage = Math.max(result.damage, val);
    }
    if (/\broll\s+with\b/.test(desc)) {
      result.rollWithImpact = Math.max(result.rollWithImpact, val);
    }
    if (/\bpull\s+punch\b/.test(desc)) {
      result.pullPunch = Math.max(result.pullPunch, val);
    }
    if (/\ball\s+saving\s+throws?\b|\bto\s+all\s+saves?\b/.test(desc)) {
      result.saveAll = Math.max(result.saveAll, val);
    }
    if (/\bmagic\b/.test(desc) && /\bsav|throw|vs\b/.test(desc)) {
      result.saveMagic = Math.max(result.saveMagic, val);
    }
    if (/\bpoison|toxin|disease\b/.test(desc) && /\bsav|throw|vs\b/.test(desc)) {
      result.savePoison = Math.max(result.savePoison, val);
    }
    if (/\bpsionic|mind\s+control|insanity\b/.test(desc) && /\bsav|throw|vs\b/.test(desc)) {
      result.savePsionics = Math.max(result.savePsionics, val);
    }
    if (/\bhorror\s+factor|\bh\.f\.\b/.test(desc)) {
      result.saveHorrorFactor = Math.max(result.saveHorrorFactor, val);
    }
  }

  return result;
}

/** Parse clickable attack options directly from printed damage_summary (zero invented attacks). */
export function parseCreatureAttacks(damageSummary: string | null | undefined): CreatureAttackOption[] {
  if (!damageSummary || !damageSummary.trim()) return [];
  const text = damageSummary.trim();
  const attacks: CreatureAttackOption[] = [];
  const seen = new Set<string>();

  // Pattern 1: "<Attack Name> (does|inflicts|:) <DiceFormula>"
  const rx = /([A-Za-z][A-Za-z0-9/\s-]{1,28}?)\s*(?::|\b(?:does|do|inflicts?|deals?)\b)\s*(\d+D\d+(?:\s*[x×*]\s*\d+)?(?:\s*[+-]\s*\d+)?|\bone\b(?:\s+S\.D\.C\.)?\s+point)/gi;
  // Pattern 2: Palladium shorthand without verb/colon ("punch 2D6", "bite 1D6", "head butt 2D4+2")
  const shorthandRx = /\b(bite|punch(?:es)?|kick(?:s)?|claws?|talons?|horns?|tusks?|fangs?|tail(?:\s+(?:slap|swipe|whip|strike))?|head\s*butt|gore|trample|stomp|swipe|slash|sting(?:er)?|venom|acid|breath(?:\s+weapon)?|constriction|crush|tentacles?|pincers?|beak|ram|club|sword|weapon)\s+(\d+D\d+(?:\s*[x×*]\s*\d+)?(?:\s*[+-]\s*\d+)?)/gi;
  let idx = 0;
  const pushAttack = (rawLabel: string, rawFormula: string, afterText: string) => {
    const cleaned = rawLabel
      .replace(/^(?:and|or|a|an|the|their|its|his|her|with|each|from)\s+/i, '')
      .trim();
    if (!cleaned || cleaned.length > 32) return;
    const formula = /\bone\b/i.test(rawFormula) ? '1' : rawFormula.replace(/\s+/g, '');
    const key = `${cleaned.toLowerCase()}:${formula.toLowerCase()}`;
    if (seen.has(key)) return;
    seen.add(key);

    const addsPsBonus =
      /\+?\s*p\.?s\.?\s*(?:damage\s*)?bonus|\+\s*p\.?s\./i.test(afterText) ||
      /punch|kick|claw|swipe|tail|club|weapon|strike|bite|gore|trample|ram|horn|crush/i.test(cleaned);

    idx += 1;
    attacks.push({
      id: `atk-${idx}`,
      label: cleaned.charAt(0).toUpperCase() + cleaned.slice(1),
      formula,
      addsPsBonus,
      note: null,
    });
  };

  for (const m of text.matchAll(rx)) {
    const after = text.slice(m.index! + m[0].length, m.index! + m[0].length + 45);
    pushAttack(m[1], m[2], after);
    if (attacks.length >= 8) break;
  }
  if (attacks.length < 8) {
    for (const m of text.matchAll(shorthandRx)) {
      const after = text.slice(m.index! + m[0].length, m.index! + m[0].length + 45);
      pushAttack(m[1], m[2], after);
      if (attacks.length >= 8) break;
    }
  }

  // Fallback if damage_summary contains a bare dice formula with no preceding attack name
  if (attacks.length === 0) {
    const bareDice = text.match(/\b(\d+D\d+(?:\s*[x×*]\s*\d+)?(?:\s*[+-]\s*\d+)?)\b/i);
    if (bareDice) {
      attacks.push({
        id: 'atk-1',
        label: 'Primary Attack',
        formula: bareDice[1].replace(/\s+/g, ''),
        addsPsBonus: /\bp\.?s\.?\b/i.test(text),
        note: text.length > 90 ? `${text.slice(0, 87)}...` : text,
      });
    }
  }

  return attacks;
}

/** Roll an attack's printed damage formula + optional P.S. / printed damage bonus. */
export function rollCreatureAttackDamage(
  attack: CreatureAttackOption,
  damageBonus: number,
  rng: RngFn = Math.random,
): { total: number; breakdown: string } {
  const rolled = parseCreatureFormula(attack.formula, { rng });
  const base = rolled.total ?? 0;
  const bonus = attack.addsPsBonus ? damageBonus : 0;
  const total = Math.max(1, base + bonus);
  const bonusStr = bonus > 0 ? ` + ${bonus} (dmg bonus)` : '';
  return {
    total,
    breakdown: `${attack.label}: ${rolled.breakdown}${bonusStr} = ${total}`,
  };
}

/**
 * Rapid Stat Generator — rolls one complete specimen from a creature's verbatim printed formulas.
 */
export function generateRapidCreatureStats(
  creature: CompendiumEntity,
  opts: {
    index?: number;
    level?: number;
    stage?: CreatureAgeStage;
    allowExceptional?: boolean;
    rng?: RngFn;
  } = {},
): GeneratedCreatureSpecimen {
  const rng = opts.rng ?? Math.random;
  const index = opts.index ?? 1;
  const level = Math.max(1, Math.min(20, Math.floor(opts.level ?? 1)));
  const stages = detectCreatureAgeStages(creature);
  const stage: CreatureAgeStage =
    opts.stage && stages.includes(opts.stage) ? opts.stage : stages[0];

  const attrMap = parseCreatureAttributesMap(creature);
  const attributes: RolledCreatureAttr[] = [];
  const attrValues: Partial<Record<AttrKey, number>> = {};
  let psSupernatural = /supernatural\s+p\.?s\.?/i.test(
    `${pickStr(creature, 'damage_summary', 'damage') ?? ''} ${String(attrMap.PS ?? '')}`,
  );

  for (const key of ATTR_ORDER) {
    const formula = attrMap[key];
    if (!formula) continue;
    const isSup = key === 'PS' && /supernatural/i.test(formula);
    if (isSup) psSupernatural = true;

    const rolled = parseCreatureFormula(formula, {
      level,
      stage,
      allowExceptional: opts.allowExceptional ?? false,
      rng,
    });
    if (rolled.total !== null) {
      attrValues[key] = rolled.total;
    }
    attributes.push({
      key,
      label: ATTR_LABELS[key].short,
      formula,
      total: rolled.total,
      breakdown: rolled.breakdown,
      bonusText:
        rolled.total !== null
          ? getAttributeBonusText(key, rolled.total)
          : 'See printed entry',
      isSupernatural: isSup || undefined,
    });
  }

  const derivedBonuses = computeDerivedAttrBonuses(attrValues, psSupernatural);
  const ctx: FormulaContext = { level, stage, attrs: attrValues, rng };

  const hitPoints = parseCreatureFormula(pickStr(creature, 'hit_points', 'hp'), ctx);
  const sdc = parseCreatureFormula(pickStr(creature, 'sdc'), ctx);
  const ppe = parseCreatureFormula(pickStr(creature, 'ppe'), ctx);
  const isp = parseCreatureFormula(pickStr(creature, 'isp'), ctx);
  const naturalAr = parseCreatureFormula(pickStr(creature, 'natural_ar', 'ar'), ctx);
  const horrorFactor = parseCreatureFormula(pickStr(creature, 'horror_factor'), ctx);
  const attacksPerMelee = parseCreatureAttacksPerMelee(
    pickStr(creature, 'attacks_per_melee'),
    rng,
  );
  const parsedBonuses = parseCreatureBonuses(
    pickStr(creature, 'bonuses_summary', 'bonuses'),
  );
  const attacks = parseCreatureAttacks(
    pickStr(creature, 'damage_summary', 'damage'),
  );

  const stageTag = stage === 'hatchling' ? ' [Hatchling]' : stage === 'adult' ? ' [Adult]' : '';
  return {
    index,
    label: `${creature.name}${stageTag} #${index}`,
    creatureName: creature.name,
    slug: creature.slug,
    bookCode: pickStr(creature, 'book_code'),
    masterRef:
      pickStr(creature, 'master_ref', 'master_id') ??
      (typeof creature.master_page === 'number'
        ? `M-${String(creature.master_page).padStart(4, '0')}`
        : null),
    creatureType: pickStr(creature, 'creature_type', 'category'),
    alignment: pickStr(creature, 'alignment'),
    level,
    stage,
    attributes,
    attrValues,
    derivedBonuses,
    hitPoints,
    sdc,
    ppe,
    isp,
    naturalAr,
    horrorFactor,
    attacksPerMelee,
    parsedBonuses,
    attacks,
  };
}

/** Determine combatant status from current/max H.P. and S.D.C. */
export function computeCombatantStatus(pools: CombatantPools): CombatantStatus {
  if (pools.hpMax !== null && pools.hpCurrent !== null) {
    if (pools.hpCurrent <= 0) return 'Dead';
    if (pools.hpCurrent <= Math.ceil(pools.hpMax * 0.25)) return 'Incapacitated';
    if (pools.hpCurrent <= Math.floor(pools.hpMax * 0.5)) return 'Bloodied';
  }
  if (pools.sdcMax !== null && pools.sdcCurrent !== null && pools.sdcMax > 0) {
    if (pools.sdcCurrent <= 0 && pools.hpMax === null) return 'Incapacitated';
    if (pools.sdcCurrent <= 0) return 'Bloodied';
  }
  return 'Active';
}

/**
 * Combat-Ready Generator — builds an encounter of 1..6 ready-to-run combatants
 * sorted by rolled Initiative (1D20 + Initiative bonus).
 */
export function generateCombatReadyEncounter(
  creature: CompendiumEntity,
  opts: {
    count?: number;
    level?: number;
    stage?: CreatureAgeStage;
    allowExceptional?: boolean;
    rng?: RngFn;
  } = {},
): CombatEncounterState {
  const rng = opts.rng ?? Math.random;
  const count = Math.max(1, Math.min(6, Math.floor(opts.count ?? 1)));
  const level = Math.max(1, Math.min(20, Math.floor(opts.level ?? 1)));
  const stages = detectCreatureAgeStages(creature);
  const stage: CreatureAgeStage =
    opts.stage && stages.includes(opts.stage) ? opts.stage : stages[0];

  const combatants: CombatReadyCreature[] = [];
  for (let i = 1; i <= count; i += 1) {
    const specimen = generateRapidCreatureStats(creature, {
      index: i,
      level,
      stage,
      allowExceptional: opts.allowExceptional ?? false,
      rng,
    });

    const b = specimen.parsedBonuses;
    const d = specimen.derivedBonuses;
    const initDie = rollDie(20, rng);
    const initBonus = b.initiative;
    const pools: CombatantPools = {
      hpCurrent: specimen.hitPoints.total,
      hpMax: specimen.hitPoints.total,
      sdcCurrent: specimen.sdc.total,
      sdcMax: specimen.sdc.total,
      ppeCurrent: specimen.ppe.total,
      ppeMax: specimen.ppe.total,
      ispCurrent: specimen.isp.total,
      ispMax: specimen.isp.total,
    };

    combatants.push({
      id: `${creature.slug}-${i}-${Math.floor(rng() * 1e6)}`,
      label: specimen.label,
      specimen,
      initiativeDie: initDie,
      initiativeBonus: initBonus,
      initiativeTotal: initDie + initBonus,
      attacksPerMelee: specimen.attacksPerMelee.count,
      attacksRemaining: specimen.attacksPerMelee.count,
      naturalAr: specimen.naturalAr.total,
      horrorFactor: specimen.horrorFactor.total,
      combatTotals: {
        initiative: initBonus,
        strike: b.strike + d.ppCombatBonus,
        parry: b.parry + d.ppCombatBonus,
        dodge: b.dodge + d.ppCombatBonus,
        damageBonus: b.damage + d.psDamageBonus,
        rollWithImpact: b.rollWithImpact,
        pullPunch: b.pullPunch,
      },
      saves: {
        magic: b.saveMagic + b.saveAll + d.peMagicPoisonSave,
        poison: b.savePoison + b.saveAll + d.peMagicPoisonSave,
        psionics: b.savePsionics + b.saveAll + d.mePsionicSave,
        horrorFactor: b.saveHorrorFactor + b.saveAll,
        comaDeathPct: d.peComaBonus,
      },
      pools,
      status: computeCombatantStatus(pools),
      lastActionNote: null,
    });
  }

  combatants.sort((a, b) => b.initiativeTotal - a.initiativeTotal || a.specimen.index - b.specimen.index);

  return {
    creatureName: creature.name,
    slug: creature.slug,
    level,
    stage,
    round: 1,
    combatants,
  };
}

/** Re-roll 1D20 + Initiative for all combatants and reset per-round attacks remaining. */
export function rerollEncounterInitiative(
  encounter: CombatEncounterState,
  rng: RngFn = Math.random,
): CombatEncounterState {
  const next = encounter.combatants
    .map((c) => {
      const die = rollDie(20, rng);
      return {
        ...c,
        initiativeDie: die,
        initiativeTotal: die + c.initiativeBonus,
        attacksRemaining: c.attacksPerMelee,
      };
    })
    .sort((a, b) => b.initiativeTotal - a.initiativeTotal || a.specimen.index - b.specimen.index);

  return {
    ...encounter,
    round: encounter.round + 1,
    combatants: next,
  };
}

/**
 * Apply incoming damage using authentic Palladium Fantasy 2e Natural A.R. bands:
 *   - Attack roll 1-4: automatic miss (0 damage).
 *   - Attack roll 5..Natural A.R.: strikes natural armor, deals 0 damage to creature's H.P./S.D.C.
 *   - Attack roll > Natural A.R. (or omitted/direct damage): depletes S.D.C. first, overflow hits H.P.
 */
export function applyDamageToCombatant(
  combatant: CombatReadyCreature,
  amount: number,
  attackRoll?: number | null,
): DamageResolution {
  const dmg = Math.max(0, Math.floor(amount));
  if (dmg === 0) {
    return { combatant, outcome: '0 damage applied.', penetrated: false, sdcTaken: 0, hpTaken: 0 };
  }

  if (attackRoll !== undefined && attackRoll !== null) {
    if (attackRoll <= 4) {
      const updated = { ...combatant, lastActionNote: `Attack roll ${attackRoll} missed (1–4 misses).` };
      return { combatant: updated, outcome: updated.lastActionNote!, penetrated: false, sdcTaken: 0, hpTaken: 0 };
    }
    if (combatant.naturalAr !== null && attackRoll <= combatant.naturalAr) {
      const updated = {
        ...combatant,
        lastActionNote: `Roll ${attackRoll} ≤ Natural A.R. ${combatant.naturalAr} — deflected (0 dmg).`,
      };
      return { combatant: updated, outcome: updated.lastActionNote!, penetrated: false, sdcTaken: 0, hpTaken: 0 };
    }
  }

  let remaining = dmg;
  let sdcTaken = 0;
  let hpTaken = 0;
  const pools: CombatantPools = { ...combatant.pools };

  if (pools.sdcCurrent !== null && pools.sdcCurrent > 0) {
    sdcTaken = Math.min(pools.sdcCurrent, remaining);
    pools.sdcCurrent -= sdcTaken;
    remaining -= sdcTaken;
  }
  if (remaining > 0 && pools.hpCurrent !== null) {
    hpTaken = remaining;
    pools.hpCurrent = Math.max(0, pools.hpCurrent - remaining);
    remaining = 0;
  }

  const status = computeCombatantStatus(pools);
  const parts: string[] = [];
  if (sdcTaken > 0) parts.push(`-${sdcTaken} S.D.C.`);
  if (hpTaken > 0) parts.push(`-${hpTaken} H.P.`);
  if (parts.length === 0) parts.push(`${dmg} dmg noted (no numeric H.P./S.D.C. pool)`);
  const rollTag = attackRoll != null ? `Roll ${attackRoll} penetrated: ` : '';
  const outcome = `${rollTag}${parts.join(', ')} (${status}).`;

  return {
    combatant: {
      ...combatant,
      pools,
      status,
      lastActionNote: outcome,
    },
    outcome,
    penetrated: true,
    sdcTaken,
    hpTaken,
  };
}

/** Adjust a specific resource pool (hp, sdc, ppe, isp) by delta (clamped to [0, max]). */
export function adjustCombatantPool(
  combatant: CombatReadyCreature,
  pool: 'hp' | 'sdc' | 'ppe' | 'isp',
  delta: number,
): CombatReadyCreature {
  const curKey = `${pool}Current` as keyof CombatantPools;
  const maxKey = `${pool}Max` as keyof CombatantPools;
  const cur = combatant.pools[curKey];
  const max = combatant.pools[maxKey];
  if (cur === null || max === null) return combatant;

  const nextVal = Math.max(0, Math.min(max, cur + delta));
  const pools: CombatantPools = { ...combatant.pools, [curKey]: nextVal };
  return {
    ...combatant,
    pools,
    status: computeCombatantStatus(pools),
    lastActionNote: `${pool.toUpperCase()} ${delta >= 0 ? `+${delta}` : delta} → ${nextVal}/${max}`,
  };
}

/** Format one or more Rapid Stat Generator specimens as a clean plain-text block for clipboard copy. */
export function formatSpecimensText(specimens: GeneratedCreatureSpecimen[]): string {
  return specimens
    .map((s) => {
      const lines: string[] = [
        `=== ${s.label} (Lvl ${s.level}) ===`,
        `Source: ${s.bookCode ?? '—'} ${s.masterRef ?? ''} | Alignment: ${s.alignment ?? 'Unspecified'}`,
      ];
      if (s.attributes.length > 0) {
        lines.push(
          `Attributes: ${s.attributes
            .map((a) => `${a.label} ${a.total ?? a.formula}${a.isSupernatural ? ' (SN)' : ''}`)
            .join(' · ')}`,
        );
      }
      const statParts = [
        `H.P.: ${s.hitPoints.total ?? s.hitPoints.breakdown}`,
        `S.D.C.: ${s.sdc.total ?? s.sdc.breakdown}`,
        `Natural A.R.: ${s.naturalAr.total ?? s.naturalAr.breakdown}`,
        `P.P.E.: ${s.ppe.total ?? s.ppe.breakdown}`,
      ];
      if (s.isp.raw) statParts.push(`I.S.P.: ${s.isp.total ?? s.isp.breakdown}`);
      if (s.horrorFactor.raw) statParts.push(`H.F.: ${s.horrorFactor.total ?? s.horrorFactor.breakdown}`);
      lines.push(statParts.join(' | '));
      if (s.attacksPerMelee.raw) {
        lines.push(`Attacks/Melee: ${s.attacksPerMelee.count ?? s.attacksPerMelee.raw}`);
      }
      if (s.attacks.length > 0) {
        lines.push(
          `Attacks: ${s.attacks
            .map((a) => `${a.label} (${a.formula}${a.addsPsBonus && s.derivedBonuses.psDamageBonus > 0 ? `+${s.derivedBonuses.psDamageBonus}` : ''})`)
            .join('; ')}`,
        );
      }
      return lines.join('\n');
    })
    .join('\n\n');
}

/** Format an active Combat-Ready Encounter as a Markdown tabletop sheet for GM notes. */
export function formatEncounterMarkdown(encounter: CombatEncounterState): string {
  const header = [
    `## Encounter: ${encounter.creatureName} ×${encounter.combatants.length} (Level ${encounter.level}, Round ${encounter.round})`,
    '',
  ];
  const cards = encounter.combatants.map((c) => {
    const fmtBonus = (n: number) => (n >= 0 ? `+${n}` : `${n}`);
    const hpStr = c.pools.hpMax !== null ? `${c.pools.hpCurrent}/${c.pools.hpMax}` : (c.specimen.hitPoints.raw ?? '—');
    const sdcStr = c.pools.sdcMax !== null ? `${c.pools.sdcCurrent}/${c.pools.sdcMax}` : (c.specimen.sdc.raw ?? '—');
    const ppeStr = c.pools.ppeMax !== null ? `${c.pools.ppeCurrent}/${c.pools.ppeMax}` : (c.specimen.ppe.raw ?? '—');
    const rows = [
      `### ${c.label} — Init **${c.initiativeTotal}** (d20=${c.initiativeDie}${fmtBonus(c.initiativeBonus)}) · **${c.status}**`,
      `- **Pools:** H.P. ${hpStr} | S.D.C. ${sdcStr} | Natural A.R. ${c.naturalAr ?? 'None'} | P.P.E. ${ppeStr} | H.F. ${c.horrorFactor ?? '—'}`,
      `- **Combat:** Attacks/Melee ${c.attacksPerMelee ?? '—'} | Strike ${fmtBonus(c.combatTotals.strike)} | Parry ${fmtBonus(c.combatTotals.parry)} | Dodge ${fmtBonus(c.combatTotals.dodge)} | Dmg Bonus ${fmtBonus(c.combatTotals.damageBonus)}`,
      `- **Saves:** Magic ${fmtBonus(c.saves.magic)} | Poison ${fmtBonus(c.saves.poison)} | Psionics ${fmtBonus(c.saves.psionics)} | H.F. ${fmtBonus(c.saves.horrorFactor)} | Coma/Death +${c.saves.comaDeathPct}%`,
    ];
    if (c.specimen.attacks.length > 0) {
      rows.push(
        `- **Attacks:** ${c.specimen.attacks
          .map((a) => `${a.label}: ${a.formula}${a.addsPsBonus && c.combatTotals.damageBonus > 0 ? `+${c.combatTotals.damageBonus}` : ''}`)
          .join(' · ')}`,
      );
    }
    return rows.join('\n');
  });
  return [...header, ...cards].join('\n\n');
}
