import type { AppViewId, CompendiumEntity, EntityType } from '../types/compendium';
import { reflowArchivalText } from '../utils/textReflow';

export interface ColumnDef {
  key: string;
  label: string;
  mono?: boolean;
  align?: 'left' | 'right';
  render: (item: CompendiumEntity) => string;
}

export interface StatFieldDef {
  key: string;
  label: string;
  mono?: boolean;
  getValue: (item: CompendiumEntity) => string | number | null | undefined;
}

export interface ProseFieldDef {
  key: string;
  label: string;
  getValue: (item: CompendiumEntity) => string | null | undefined;
}

export interface CodexViewConfig {
  id: EntityType;
  label: string;
  singular: string;
  description: string;
  categoryFilterLabel?: string;
  defaultSort: string;
  sortOptions: Array<{ value: string; label: string }>;
  columns: ColumnDef[];
  statFields: StatFieldDef[];
  proseFields: ProseFieldDef[];
}

export function humanizeCode(val: string | null | undefined): string {
  if (!val) return '—';
  const trimmed = val.trim();
  if (!trimmed) return '—';
  const special: Record<string, string> = {
    men_of_arms: 'Men of Arms',
    men_of_magic: 'Men of Magic',
    npc_villain: 'NPC / Villain',
    core_pc: 'Core PC',
    optional_pc: 'Optional PC',
    rcc: 'R.C.C.',
    monster_race: 'Monster Race',
    alien_intelligence: 'Alien Intelligence',
    elemental_air: 'Elemental (Air)',
    elemental_earth: 'Elemental (Earth)',
    elemental_fire: 'Elemental (Fire)',
    elemental_water: 'Elemental (Water)',
    diabolist_ward: 'Diabolist Ward',
    summoner_circle: 'Summoner Circle',
    scholar_noble: 'Scholar & Noble',
    weapon_proficiency: 'Weapon Proficiency',
    hand_to_hand: 'Hand to Hand',
    herb_poison: 'Herb / Poison',
    crystal_item: 'Crystal Item',
    rune_weapon: 'Rune Weapon',
    magic_item: 'Magic Item',
    vehicle_ship: 'Vehicle / Ship',
    greater_god: 'Greater God',
    lesser_god: 'Lesser God',
    old_one: 'Old One',
    demon_lord: 'Demon Lord',
    deevil_lord: 'Deevil Lord',
    elemental_lord: 'Elemental Lord',
    spirit_totem: 'Spirit / Totem',
    kingdom_empire: 'Kingdom / Empire',
    town_village: 'Town / Village',
    fort_castle: 'Fort / Castle',
    ruin_dungeon: 'Ruin / Dungeon',
    plane_dimension: 'Plane / Dimension',
    armor_damage: 'Armor & Damage',
    saving_throws: 'Saving Throws',
    movement_env: 'Movement & Env.',
    equipment_economy: 'Equipment & Economy',
    gm_guidance: 'GM Guidance',
    edition_drift: '1e / 2e Drift',
    combat_ar_action: 'Combat / A.R. / Actions',
    magic_ppe_saves: 'Magic / P.P.E. / Saves',
    skill_caps: 'Skill % Caps',
    race_occ_eligibility: 'Race / O.C.C. Eligibility',
    megaverse_leak: 'Megaverse Leak',
    source_anomaly: 'Source Anomaly',
    stat_contradiction: 'Stat Contradiction',
    documented_raw: 'Documented RAW',
    duplicate_entity: 'Duplicate / OCR Split',
    cross_type_collision: 'Cross-Domain Collision',
    dangling_reference: 'Unresolved Reference',
    alignment_conflict: 'Alignment Conflict',
    orphan_entity: 'Orphan Entry',
    edition_counterpart: '1e / 2e Counterpart',
    grants_skill: 'Grants Skill',
    grants_spell: 'Grants Spell',
    grants_psionic: 'Grants Psionic',
    allowed_race: 'Allowed Race / O.C.C.',
    inhabits: 'Inhabits',
    worships: 'Worships',
    wields: 'Wields / Gear',
    references: 'References',
    contradicts: 'Contradicts',
    supersedes: 'Supersedes',
  };
  if (special[trimmed]) return special[trimmed];
  return trimmed
    .split('_')
    .map((w) => (w ? w[0].toUpperCase() + w.slice(1) : ''))
    .join(' ');
}

export function fmtJsonOrText(raw: unknown): string | null {
  if (raw === null || raw === undefined) return null;
  if (typeof raw === 'string') {
    const trimmed = raw.trim();
    if (!trimmed) return null;
    if ((trimmed.startsWith('[') && trimmed.endsWith(']')) || (trimmed.startsWith('{') && trimmed.endsWith('}'))) {
      try {
        return fmtJsonOrText(JSON.parse(trimmed));
      } catch {
        return reflowArchivalText(trimmed);
      }
    }
    return reflowArchivalText(trimmed);
  }
  if (Array.isArray(raw)) {
    const parts = raw
      .map((entry) => (typeof entry === 'string' ? entry.trim() : fmtJsonOrText(entry)))
      .filter((x): x is string => Boolean(x));
    return parts.length ? parts.map((p) => `• ${p}`).join('\n') : null;
  }
  if (typeof raw === 'object') {
    const entries = Object.entries(raw as Record<string, unknown>).filter(
      ([, v]) => v !== null && v !== undefined && String(v).trim() !== '',
    );
    if (!entries.length) return null;
    return entries.map(([k, v]) => `${k}: ${typeof v === 'object' ? JSON.stringify(v) : String(v)}`).join(' · ');
  }
  return String(raw);
}

export function fmtVal(v: unknown): string {
  if (v === null || v === undefined || v === '') return '—';
  if (typeof v === 'object') {
    return fmtJsonOrText(v) ?? '—';
  }
  return String(v);
}

function pickStr(item: CompendiumEntity, ...keys: string[]): string | null {
  for (const k of keys) {
    const v = item[k];
    if (v !== null && v !== undefined && String(v).trim() !== '') {
      return String(v);
    }
  }
  return null;
}

export function formatMasterId(item: Pick<CompendiumEntity, 'master_id' | 'master_page'> & { master_ref?: string | null }): string | null {
  if (typeof item.master_ref === 'string' && item.master_ref.trim()) return item.master_ref.trim();
  if (item.master_id && item.master_id.trim()) return item.master_id.trim();
  if (typeof item.master_page === 'number' && item.master_page > 0) {
    return `M-${String(item.master_page).padStart(4, '0')}`;
  }
  return null;
}

export function editionLabel(edition?: string | null): string {
  if (!edition) return '—';
  const lower = edition.toLowerCase();
  if (lower === '1e_revised') return '1e Rev.';
  if (lower.includes('2') || lower === '2e') return '2e';
  if (lower.includes('1') || lower === '1e') return '1e';
  return edition;
}

export const CODEX_VIEW_CONFIGS: Record<EntityType, CodexViewConfig> = {
  occs: {
    id: 'occs',
    label: 'O.C.C.s',
    singular: 'O.C.C.',
    description: 'Occupational Character Classes across Core Rulebooks and World Books.',
    categoryFilterLabel: 'Class Group',
    defaultSort: 'name',
    sortOptions: [
      { value: 'name', label: 'Name (A–Z)' },
      { value: 'category', label: 'Class Group' },
      { value: 'master_page', label: 'Master Page' },
    ],
    columns: [
      { key: 'name', label: 'Class Name', render: (i) => i.name },
      { key: 'category', label: 'Group', render: (i) => humanizeCode(pickStr(i, 'category')) },
      { key: 'book', label: 'Source', mono: true, render: (i) => pickStr(i, 'book_code') ?? '—' },
      { key: 'page', label: 'Page', mono: true, render: (i) => formatMasterId(i) ?? '—' },
    ],
    statFields: [
      { key: 'category', label: 'Class Group', getValue: (i) => humanizeCode(pickStr(i, 'category')) },
      { key: 'alignment_restriction', label: 'Alignment', getValue: (i) => pickStr(i, 'alignment_restriction', 'alignment') },
      { key: 'attribute_requirements', label: 'Attr. Requirements', mono: true, getValue: (i) => pickStr(i, 'attribute_requirements') },
      { key: 'racial_restrictions', label: 'Racial Restrictions', getValue: (i) => pickStr(i, 'racial_restrictions') },
      { key: 'base_sdc', label: 'Base S.D.C.', mono: true, getValue: (i) => pickStr(i, 'base_sdc', 'sdc') },
      { key: 'base_ppe', label: 'Base P.P.E.', mono: true, getValue: (i) => pickStr(i, 'base_ppe', 'ppe') },
      { key: 'base_isp', label: 'Base I.S.P.', mono: true, getValue: (i) => pickStr(i, 'base_isp', 'isp') },
      { key: 'hand_to_hand', label: 'Hand to Hand', getValue: (i) => pickStr(i, 'hand_to_hand') },
      { key: 'starting_money', label: 'Starting Gold', mono: true, getValue: (i) => pickStr(i, 'starting_money', 'money') },
      { key: 'xp_table_ref', label: 'XP Table', getValue: (i) => pickStr(i, 'xp_table_ref') },
    ],
    proseFields: [
      { key: 'summary', label: 'Overview', getValue: (i) => pickStr(i, 'summary', 'description') },
      { key: 'occ_skills_json', label: 'O.C.C. Skills', getValue: (i) => fmtJsonOrText(i.occ_skills_json ?? i.occ_skills) },
      { key: 'occ_related_skills_note', label: 'O.C.C. Related Skills', getValue: (i) => pickStr(i, 'occ_related_skills_note', 'related_skills') },
      { key: 'secondary_skills_note', label: 'Secondary Skills', getValue: (i) => pickStr(i, 'secondary_skills_note', 'secondary_skills') },
      { key: 'special_abilities_json', label: 'Special Abilities & Bonuses', getValue: (i) => fmtJsonOrText(i.special_abilities_json ?? i.bonuses) },
      { key: 'starting_equipment', label: 'Standard Equipment', getValue: (i) => pickStr(i, 'starting_equipment') },
    ],
  },

  races: {
    id: 'races',
    label: 'R.C.C.s & Races',
    singular: 'Race / R.C.C.',
    description: 'Playable races and Racial Character Classes with attribute dice and natural abilities.',
    categoryFilterLabel: 'Race Group',
    defaultSort: 'name',
    sortOptions: [
      { value: 'name', label: 'Name (A–Z)' },
      { value: 'race_type', label: 'Race Group' },
      { value: 'master_page', label: 'Master Page' },
    ],
    columns: [
      { key: 'name', label: 'Race / R.C.C.', render: (i) => i.name },
      { key: 'race_type', label: 'Type', render: (i) => humanizeCode(pickStr(i, 'race_type', 'category')) },
      { key: 'book', label: 'Source', mono: true, render: (i) => pickStr(i, 'book_code') ?? '—' },
      { key: 'page', label: 'Page', mono: true, render: (i) => formatMasterId(i) ?? '—' },
    ],
    statFields: [
      { key: 'race_type', label: 'Classification', getValue: (i) => humanizeCode(pickStr(i, 'race_type', 'category')) },
      { key: 'alignment_tendency', label: 'Alignment', getValue: (i) => pickStr(i, 'alignment_tendency', 'alignment') },
      { key: 'hit_points_formula', label: 'Hit Points', mono: true, getValue: (i) => pickStr(i, 'hit_points_formula', 'hp') },
      { key: 'sdc_formula', label: 'S.D.C.', mono: true, getValue: (i) => pickStr(i, 'sdc_formula', 'sdc') },
      { key: 'ppe_formula', label: 'P.P.E.', mono: true, getValue: (i) => pickStr(i, 'ppe_formula', 'ppe') },
      { key: 'isp_formula', label: 'I.S.P.', mono: true, getValue: (i) => pickStr(i, 'isp_formula', 'isp') },
      { key: 'natural_ar', label: 'Natural A.R.', mono: true, getValue: (i) => pickStr(i, 'natural_ar', 'ar') },
      { key: 'horror_factor', label: 'Horror Factor', mono: true, getValue: (i) => pickStr(i, 'horror_factor') },
      { key: 'size_height', label: 'Size / Height', getValue: (i) => pickStr(i, 'size_height') },
      { key: 'weight', label: 'Weight', getValue: (i) => pickStr(i, 'weight') },
      { key: 'lifespan', label: 'Lifespan', getValue: (i) => pickStr(i, 'lifespan') },
    ],
    proseFields: [
      { key: 'attributes_json', label: 'Attribute Dice', getValue: (i) => fmtJsonOrText(i.attributes_json ?? i.attributes) },
      { key: 'summary', label: 'Overview', getValue: (i) => pickStr(i, 'summary', 'description') },
      { key: 'disposition', label: 'Disposition', getValue: (i) => pickStr(i, 'disposition') },
      { key: 'natural_abilities_json', label: 'Natural Abilities', getValue: (i) => fmtJsonOrText(i.natural_abilities_json ?? i.natural_abilities) },
      { key: 'allowed_occs_note', label: 'Permissible O.C.C.s', getValue: (i) => pickStr(i, 'allowed_occs_note', 'eligible_occs') },
    ],
  },

  creatures: {
    id: 'creatures',
    label: 'Bestiary',
    singular: 'Creature',
    description: 'Monsters, animals, dragons, demons, deevils, faeries, undead, and alien intelligences.',
    categoryFilterLabel: 'Creature Type',
    defaultSort: 'name',
    sortOptions: [
      { value: 'name', label: 'Name (A–Z)' },
      { value: 'creature_type', label: 'Type' },
      { value: 'master_page', label: 'Master Page' },
    ],
    columns: [
      { key: 'name', label: 'Creature', render: (i) => i.name },
      { key: 'creature_type', label: 'Type', render: (i) => humanizeCode(pickStr(i, 'creature_type', 'category')) },
      { key: 'natural_ar', label: 'A.R.', mono: true, render: (i) => pickStr(i, 'natural_ar', 'ar') ?? '—' },
      { key: 'hit_points', label: 'H.P.', mono: true, render: (i) => pickStr(i, 'hit_points', 'hp') ?? '—' },
      { key: 'book', label: 'Source', mono: true, render: (i) => pickStr(i, 'book_code') ?? '—' },
    ],
    statFields: [
      { key: 'creature_type', label: 'Creature Type', getValue: (i) => humanizeCode(pickStr(i, 'creature_type', 'category')) },
      { key: 'alignment', label: 'Alignment', getValue: (i) => pickStr(i, 'alignment') },
      { key: 'natural_ar', label: 'Natural A.R.', mono: true, getValue: (i) => pickStr(i, 'natural_ar', 'ar') },
      { key: 'hit_points', label: 'Hit Points', mono: true, getValue: (i) => pickStr(i, 'hit_points', 'hp') },
      { key: 'sdc', label: 'S.D.C.', mono: true, getValue: (i) => pickStr(i, 'sdc') },
      { key: 'ppe', label: 'P.P.E.', mono: true, getValue: (i) => pickStr(i, 'ppe') },
      { key: 'isp', label: 'I.S.P.', mono: true, getValue: (i) => pickStr(i, 'isp') },
      { key: 'horror_factor', label: 'Horror Factor', mono: true, getValue: (i) => pickStr(i, 'horror_factor') },
      { key: 'attacks_per_melee', label: 'Attacks / Melee', mono: true, getValue: (i) => pickStr(i, 'attacks_per_melee') },
      { key: 'size_length', label: 'Size', getValue: (i) => pickStr(i, 'size_length') },
      { key: 'habitat', label: 'Habitat', getValue: (i) => pickStr(i, 'habitat') },
    ],
    proseFields: [
      { key: 'attributes_json', label: 'Attributes', getValue: (i) => fmtJsonOrText(i.attributes_json ?? i.attributes) },
      { key: 'summary', label: 'Description', getValue: (i) => pickStr(i, 'summary', 'description') },
      { key: 'damage_summary', label: 'Damage & Attacks', getValue: (i) => pickStr(i, 'damage_summary', 'damage') },
      { key: 'bonuses_summary', label: 'Bonuses & Saves', getValue: (i) => pickStr(i, 'bonuses_summary', 'bonuses') },
      { key: 'magic_psionics_summary', label: 'Magic & Psionics', getValue: (i) => pickStr(i, 'magic_psionics_summary') },
      { key: 'vulnerabilities', label: 'Vulnerabilities', getValue: (i) => pickStr(i, 'vulnerabilities') },
    ],
  },

  spells: {
    id: 'spells',
    label: 'Spells',
    singular: 'Spell',
    description: 'Invocation, Elemental, Diabolist, Summoner, Priest, Necromancy, Crystal, Blood, Faerie, and Rune magic.',
    categoryFilterLabel: 'Tradition',
    defaultSort: 'name',
    sortOptions: [
      { value: 'name', label: 'Name (A–Z)' },
      { value: 'spell_level', label: 'Spell Level' },
      { value: 'ppe_cost_min', label: 'P.P.E. Cost' },
      { value: 'master_page', label: 'Master Page' },
    ],
    columns: [
      { key: 'name', label: 'Spell', render: (i) => i.name },
      { key: 'tradition', label: 'Tradition', render: (i) => humanizeCode(pickStr(i, 'tradition', 'category')) },
      { key: 'spell_level', label: 'Lvl', mono: true, align: 'right', render: (i) => pickStr(i, 'spell_level', 'level') ?? '—' },
      { key: 'ppe_cost', label: 'P.P.E.', mono: true, align: 'right', render: (i) => pickStr(i, 'ppe_cost', 'ppe_cost_min') ?? '—' },
      { key: 'book', label: 'Source', mono: true, render: (i) => pickStr(i, 'book_code') ?? '—' },
    ],
    statFields: [
      { key: 'tradition', label: 'Magic Tradition', getValue: (i) => humanizeCode(pickStr(i, 'tradition', 'category')) },
      { key: 'spell_level', label: 'Spell Level', mono: true, getValue: (i) => pickStr(i, 'spell_level', 'level') },
      { key: 'ppe_cost', label: 'P.P.E. Cost', mono: true, getValue: (i) => pickStr(i, 'ppe_cost', 'ppe_cost_min') },
      { key: 'spell_range', label: 'Range', getValue: (i) => pickStr(i, 'spell_range', 'range_text') },
      { key: 'duration', label: 'Duration', getValue: (i) => pickStr(i, 'duration', 'duration_text') },
      { key: 'saving_throw', label: 'Saving Throw', getValue: (i) => pickStr(i, 'saving_throw') },
      { key: 'casting_time', label: 'Casting Time', getValue: (i) => pickStr(i, 'casting_time') },
      { key: 'damage_effect', label: 'Damage / Effect', mono: true, getValue: (i) => pickStr(i, 'damage_effect', 'damage') },
    ],
    proseFields: [
      { key: 'description', label: 'Spell Description', getValue: (i) => pickStr(i, 'description', 'summary') },
      { key: 'limitations', label: 'Limitations & Notes', getValue: (i) => pickStr(i, 'limitations') },
    ],
  },

  psionics: {
    id: 'psionics',
    label: 'Psionics',
    singular: 'Psionic Power',
    description: 'Sensitive, Healing, Physical, and Super Psionic abilities with I.S.P. costs.',
    categoryFilterLabel: 'Discipline',
    defaultSort: 'name',
    sortOptions: [
      { value: 'name', label: 'Name (A–Z)' },
      { value: 'category', label: 'Discipline' },
      { value: 'isp_cost_min', label: 'I.S.P. Cost' },
    ],
    columns: [
      { key: 'name', label: 'Power', render: (i) => i.name },
      { key: 'category', label: 'Discipline', render: (i) => humanizeCode(pickStr(i, 'category')) },
      { key: 'isp_cost', label: 'I.S.P.', mono: true, align: 'right', render: (i) => pickStr(i, 'isp_cost', 'isp_cost_min') ?? '—' },
      { key: 'book', label: 'Source', mono: true, render: (i) => pickStr(i, 'book_code') ?? '—' },
    ],
    statFields: [
      { key: 'category', label: 'Discipline', getValue: (i) => humanizeCode(pickStr(i, 'category')) },
      { key: 'isp_cost', label: 'I.S.P. Cost', mono: true, getValue: (i) => pickStr(i, 'isp_cost', 'isp_cost_min') },
      { key: 'power_range', label: 'Range', getValue: (i) => pickStr(i, 'power_range', 'range_text') },
      { key: 'duration', label: 'Duration', getValue: (i) => pickStr(i, 'duration', 'duration_text') },
      { key: 'saving_throw', label: 'Saving Throw', getValue: (i) => pickStr(i, 'saving_throw') },
      { key: 'length_of_trance', label: 'Length of Trance', getValue: (i) => pickStr(i, 'length_of_trance') },
      { key: 'base_chance_of_success', label: 'Base Chance', mono: true, getValue: (i) => pickStr(i, 'base_chance_of_success') },
    ],
    proseFields: [
      { key: 'description', label: 'Effect & Mechanics', getValue: (i) => pickStr(i, 'description', 'summary') },
    ],
  },

  skills: {
    id: 'skills',
    label: 'Skills',
    singular: 'Skill',
    description: 'Percentile skills, Weapon Proficiencies, and Physical training across editions.',
    categoryFilterLabel: 'Skill Category',
    defaultSort: 'name',
    sortOptions: [
      { value: 'name', label: 'Name (A–Z)' },
      { value: 'category', label: 'Category' },
      { value: 'base_pct', label: 'Base %' },
    ],
    columns: [
      { key: 'name', label: 'Skill', render: (i) => i.name },
      { key: 'category', label: 'Category', render: (i) => humanizeCode(pickStr(i, 'category')) },
      {
        key: 'base_pct',
        label: 'Base',
        mono: true,
        align: 'right',
        render: (i) => {
          const v = pickStr(i, 'base_pct');
          return v ? (v.includes('%') ? v : `${v}%`) : '—';
        },
      },
      {
        key: 'per_level_pct',
        label: '+/Lvl',
        mono: true,
        align: 'right',
        render: (i) => {
          const v = pickStr(i, 'per_level_pct');
          return v ? (v.includes('%') ? v : `+${v}%`) : '—';
        },
      },
      { key: 'book', label: 'Source', mono: true, render: (i) => pickStr(i, 'book_code') ?? '—' },
    ],
    statFields: [
      { key: 'category', label: 'Skill Category', getValue: (i) => humanizeCode(pickStr(i, 'category')) },
      { key: 'base_pct', label: 'Base %', mono: true, getValue: (i) => pickStr(i, 'base_pct') },
      { key: 'per_level_pct', label: 'Per-Level %', mono: true, getValue: (i) => pickStr(i, 'per_level_pct') },
      { key: 'max_pct_note', label: 'Cap / Max Note', getValue: (i) => pickStr(i, 'max_pct_note') },
      { key: 'prerequisites', label: 'Prerequisites', getValue: (i) => pickStr(i, 'prerequisites') },
      { key: 'attribute_bonuses', label: 'Attribute / Special Bonus', getValue: (i) => pickStr(i, 'attribute_bonuses', 'bonuses') },
    ],
    proseFields: [
      { key: 'description', label: 'Skill Description', getValue: (i) => pickStr(i, 'description', 'summary') },
    ],
  },

  items: {
    id: 'items',
    label: 'Items & Gear',
    singular: 'Item',
    description: 'Weapons, armor, adventuring gear, herbs, poisons, crystal items, and Rune Weapons.',
    categoryFilterLabel: 'Item Type',
    defaultSort: 'name',
    sortOptions: [
      { value: 'name', label: 'Name (A–Z)' },
      { value: 'item_type', label: 'Item Type' },
      { value: 'cost_gold', label: 'Cost (Gold)' },
    ],
    columns: [
      { key: 'name', label: 'Item', render: (i) => i.name },
      { key: 'item_type', label: 'Type', render: (i) => humanizeCode(pickStr(i, 'item_type', 'category')) },
      { key: 'damage', label: 'Dmg / A.R.', mono: true, render: (i) => pickStr(i, 'damage', 'armor_rating') ?? '—' },
      { key: 'cost_text', label: 'Cost', mono: true, align: 'right', render: (i) => pickStr(i, 'cost_text', 'cost_gold') ?? '—' },
      { key: 'book', label: 'Source', mono: true, render: (i) => pickStr(i, 'book_code') ?? '—' },
    ],
    statFields: [
      { key: 'item_type', label: 'Item Type', getValue: (i) => humanizeCode(pickStr(i, 'item_type', 'category')) },
      { key: 'subtype', label: 'Subtype', getValue: (i) => pickStr(i, 'subtype') },
      { key: 'cost_text', label: 'Cost', mono: true, getValue: (i) => pickStr(i, 'cost_text', 'cost_gold') },
      { key: 'weight', label: 'Weight', mono: true, getValue: (i) => pickStr(i, 'weight') },
      { key: 'damage', label: 'Damage', mono: true, getValue: (i) => pickStr(i, 'damage') },
      { key: 'armor_rating', label: 'Armor Rating (A.R.)', mono: true, getValue: (i) => pickStr(i, 'armor_rating', 'ar') },
      { key: 'sdc', label: 'S.D.C.', mono: true, getValue: (i) => pickStr(i, 'sdc') },
      { key: 'item_range', label: 'Range', mono: true, getValue: (i) => pickStr(i, 'item_range') },
      { key: 'alignment', label: 'Alignment', getValue: (i) => pickStr(i, 'alignment') },
    ],
    proseFields: [
      { key: 'powers_properties', label: 'Powers & Qualities', getValue: (i) => pickStr(i, 'powers_properties', 'properties') },
      { key: 'description', label: 'Description', getValue: (i) => pickStr(i, 'description', 'summary') },
    ],
  },

  deities: {
    id: 'deities',
    label: 'Deities',
    singular: 'Deity',
    description: 'Pantheons of Light & Darkness, Demon Lords, Deevil Lords, Elemental Lords, and Old Ones.',
    categoryFilterLabel: 'Pantheon / Rank',
    defaultSort: 'name',
    sortOptions: [
      { value: 'name', label: 'Name (A–Z)' },
      { value: 'pantheon', label: 'Pantheon' },
      { value: 'deity_rank', label: 'Rank' },
    ],
    columns: [
      { key: 'name', label: 'Deity / Lord', render: (i) => i.name },
      { key: 'pantheon', label: 'Pantheon', render: (i) => pickStr(i, 'pantheon') ?? '—' },
      { key: 'deity_rank', label: 'Rank', render: (i) => humanizeCode(pickStr(i, 'deity_rank')) },
      { key: 'book', label: 'Source', mono: true, render: (i) => pickStr(i, 'book_code') ?? '—' },
    ],
    statFields: [
      { key: 'pantheon', label: 'Pantheon', getValue: (i) => pickStr(i, 'pantheon') },
      { key: 'deity_rank', label: 'Rank', getValue: (i) => humanizeCode(pickStr(i, 'deity_rank')) },
      { key: 'alignment', label: 'Alignment', getValue: (i) => pickStr(i, 'alignment') },
      { key: 'hit_points', label: 'Hit Points', mono: true, getValue: (i) => pickStr(i, 'hit_points', 'hp') },
      { key: 'sdc', label: 'S.D.C.', mono: true, getValue: (i) => pickStr(i, 'sdc') },
      { key: 'natural_ar', label: 'Natural A.R.', mono: true, getValue: (i) => pickStr(i, 'natural_ar', 'ar') },
      { key: 'ppe', label: 'P.P.E.', mono: true, getValue: (i) => pickStr(i, 'ppe') },
      { key: 'isp', label: 'I.S.P.', mono: true, getValue: (i) => pickStr(i, 'isp') },
      { key: 'horror_factor', label: 'Awe / Horror Factor', mono: true, getValue: (i) => pickStr(i, 'horror_factor') },
    ],
    proseFields: [
      { key: 'domains', label: 'Domains & Spheres', getValue: (i) => pickStr(i, 'domains', 'spheres') },
      { key: 'attributes_json', label: 'Attributes', getValue: (i) => fmtJsonOrText(i.attributes_json ?? i.attributes) },
      { key: 'holy_symbols', label: 'Holy Symbols', getValue: (i) => pickStr(i, 'holy_symbols') },
      { key: 'priest_powers', label: 'Priest & Follower Powers', getValue: (i) => pickStr(i, 'priest_powers', 'worshippers') },
      { key: 'summary', label: 'Lore & Powers', getValue: (i) => pickStr(i, 'summary', 'description') },
    ],
  },

  locations: {
    id: 'locations',
    label: 'Gazetteer',
    singular: 'Location',
    description: 'Continents, kingdoms, cities, fortresses, ruins, and regions of the Palladium World.',
    categoryFilterLabel: 'Classification',
    defaultSort: 'name',
    sortOptions: [
      { value: 'name', label: 'Name (A–Z)' },
      { value: 'location_type', label: 'Type' },
      { value: 'parent_region', label: 'Region' },
    ],
    columns: [
      { key: 'name', label: 'Location', render: (i) => i.name },
      { key: 'parent_region', label: 'Region', render: (i) => pickStr(i, 'parent_region', 'region') ?? '—' },
      { key: 'location_type', label: 'Type', render: (i) => humanizeCode(pickStr(i, 'location_type')) },
      { key: 'book', label: 'Source', mono: true, render: (i) => pickStr(i, 'book_code') ?? '—' },
    ],
    statFields: [
      { key: 'location_type', label: 'Classification', getValue: (i) => humanizeCode(pickStr(i, 'location_type')) },
      { key: 'parent_region', label: 'Parent Region', getValue: (i) => pickStr(i, 'parent_region', 'region') },
      { key: 'population', label: 'Population', mono: true, getValue: (i) => pickStr(i, 'population') },
      { key: 'government_ruler', label: 'Government / Ruler', getValue: (i) => pickStr(i, 'government_ruler', 'ruler') },
      { key: 'alignment_tendency', label: 'Alignment Tendency', getValue: (i) => pickStr(i, 'alignment_tendency') },
      { key: 'major_races', label: 'Major Races', getValue: (i) => pickStr(i, 'major_races') },
    ],
    proseFields: [
      { key: 'summary', label: 'Gazetteer Entry', getValue: (i) => pickStr(i, 'summary', 'description') },
      { key: 'economy_trade', label: 'Economy & Trade', getValue: (i) => pickStr(i, 'economy_trade') },
      { key: 'military_notes', label: 'Military & Defenses', getValue: (i) => pickStr(i, 'military_notes') },
    ],
  },

  rules: {
    id: 'rules',
    label: 'Core Rules',
    singular: 'Rule',
    description: 'Core Palladium Fantasy tables, combat resolution, A.R., saves, experience, and recovery mechanics.',
    categoryFilterLabel: 'Rule Category',
    defaultSort: 'name',
    sortOptions: [
      { value: 'name', label: 'Title (A–Z)' },
      { value: 'rule_category', label: 'Category' },
      { value: 'master_page', label: 'Master Page' },
    ],
    columns: [
      { key: 'name', label: 'Rule / Table', render: (i) => i.name },
      { key: 'rule_category', label: 'Category', render: (i) => humanizeCode(pickStr(i, 'rule_category', 'category')) },
      { key: 'book', label: 'Source', mono: true, render: (i) => pickStr(i, 'book_code') ?? '—' },
      { key: 'page', label: 'Page', mono: true, render: (i) => formatMasterId(i) ?? '—' },
    ],
    statFields: [
      { key: 'rule_category', label: 'Rule Category', getValue: (i) => humanizeCode(pickStr(i, 'rule_category', 'category')) },
    ],
    proseFields: [
      { key: 'summary', label: 'Summary', getValue: (i) => pickStr(i, 'summary') },
      { key: 'body_text', label: 'Rules & Mechanics', getValue: (i) => pickStr(i, 'body_text', 'description') },
      { key: 'mechanics_json', label: 'Structured Mechanics Data', getValue: (i) => fmtJsonOrText(i.mechanics_json) },
    ],
  },
};

export interface NavGroup {
  label: string;
  items: Array<{
    id: AppViewId;
    label: string;
    countKey?: EntityType | 'issues' | 'wiki_links' | 'world_maps';
  }>;
}

export const NAV_GROUPS: NavGroup[] = [
  {
    label: 'Workbench',
    items: [
      { id: 'dashboard', label: 'Dashboard' },
      { id: 'network', label: 'Wiki Network', countKey: 'wiki_links' },
      { id: 'rules', label: 'Core Rules & Tools', countKey: 'rules' },
      { id: 'issues', label: 'Rules & Rectifications', countKey: 'issues' },
    ],
  },
  {
    label: 'Character & Play',
    items: [
      { id: 'occs', label: 'O.C.C.s', countKey: 'occs' },
      { id: 'races', label: 'R.C.C.s & Races', countKey: 'races' },
      { id: 'skills', label: 'Skills', countKey: 'skills' },
      { id: 'spells', label: 'Spells', countKey: 'spells' },
      { id: 'psionics', label: 'Psionics', countKey: 'psionics' },
    ],
  },
  {
    label: 'World & Lore',
    items: [
      { id: 'atlas', label: 'World Atlas (Maps)', countKey: 'world_maps' },
      { id: 'locations', label: 'Gazetteer', countKey: 'locations' },
      { id: 'creatures', label: 'Bestiary', countKey: 'creatures' },
      { id: 'items', label: 'Items & Gear', countKey: 'items' },
      { id: 'deities', label: 'Deities', countKey: 'deities' },
    ],
  },
];
