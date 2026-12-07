import { DatabaseSync } from 'node:sqlite';

export type EditionFilter = '2e' | '1e' | '1e_revised' | 'all';
export type EngineMode = 'raw' | 'rectified';

export const ENTITY_TYPES = [
  'occs',
  'races',
  'creatures',
  'spells',
  'psionics',
  'skills',
  'items',
  'deities',
  'locations',
  'rules',
] as const;

export type EntityType = (typeof ENTITY_TYPES)[number];

export class StoreError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = 'StoreError';
    this.status = status;
    this.code = code;
  }
}

export interface DashboardStats {
  sources: number;
  book_pages: number;
  toc_entries: number;
  megaverse_leaks: number;
  rules_issues: number;
  rectifications: number;
  world_maps?: number;
  wiki_links?: number;
  wiki_inconsistencies?: number;
  wiki_version?: string;
  counts: Record<EntityType, number>;
}

export interface WorldRegionRecord {
  slug: string;
  name: string;
  region_kind: string;
  parent_slug: string | null;
  min_x_mi: number;
  min_y_mi: number;
  max_x_mi: number;
  max_y_mi: number;
  center_x_mi: number;
  center_y_mi: number;
  biome: string;
  scale_note: string | null;
  summary: string;
  polygon: Array<[number, number]>;
  color_hex: string;
  sort_order: number;
}

export interface WorldMapLocationLink {
  slug: string;
  name: string;
  location_type: string;
  match_kind: string;
}

export interface WorldMapRecord {
  id: number;
  slug: string;
  title: string;
  book_code: string;
  book_short_title: string;
  book_title: string;
  master_page: number;
  master_ref: string;
  src_pdf_page: number;
  printed_page: number | null;
  edition: string;
  scale_tier: string;
  map_style: string;
  printed_scale_text: string | null;
  is_color: boolean;
  is_landscape: boolean;
  region_slug: string;
  region_name: string;
  min_x_mi: number;
  min_y_mi: number;
  max_x_mi: number;
  max_y_mi: number;
  center_x_mi: number;
  center_y_mi: number;
  coord_confidence: string;
  quad_code: string;
  notes: string | null;
  raw_excerpt: string;
  locations: WorldMapLocationLink[];
}

export interface WorldAtlasPayload {
  datum: {
    code: string;
    name: string;
    miles_per_degree: number;
    quad_size_deg: number;
    quad_size_mi: number;
    world_bounds_mi: { min_x_mi: number; min_y_mi: number; max_x_mi: number; max_y_mi: number };
    origin_note: string;
  };
  summary: {
    regions_total: number;
    maps_total: number;
    books_with_maps: number;
    location_links_total: number;
    by_scale_tier: Record<string, number>;
    by_book: Record<string, number>;
  };
  regions: WorldRegionRecord[];
  maps: WorldMapRecord[];
}

export interface WorldMapsQueryOptions {
  x?: number;
  y?: number;
  tol?: number;
  minX?: number;
  minY?: number;
  maxX?: number;
  maxY?: number;
  region?: string;
  scaleTier?: string;
  book?: string;
  edition?: string;
  q?: string;
}

export interface WikiSubjectGroupRecord {
  slug: string;
  name: string;
  description: string;
  color_hex: string;
  hub_entity_type: string | null;
  hub_entity_slug: string | null;
  sort_order: number;
}

export interface WikiFirstLinkStep {
  type: string;
  slug: string;
  name: string;
  group: string;
  relation?: string;
}

export interface WikiFirstLinkRecord {
  target_type: string | null;
  target_slug: string | null;
  relation: string | null;
  matched_field: string | null;
  matched_term: string | null;
  path: WikiFirstLinkStep[];
  path_length: number;
  terminal_type: string | null;
  terminal_slug: string | null;
  cycle_detected: boolean;
}

export interface WikiInconsistencyRecord {
  inconsistency_code: string;
  kind: string;
  severity: string;
  status: string;
  title: string;
  entity_a_type: string;
  entity_a_slug: string;
  entity_b_type: string | null;
  entity_b_slug: string | null;
  evidence_a_master_page: number | null;
  evidence_a_master_ref: string | null;
  evidence_a_book_code: string | null;
  evidence_b_master_page: number | null;
  evidence_b_master_ref: string | null;
  evidence_b_book_code: string | null;
  verbatim_a: string | null;
  verbatim_b: string | null;
  summary: string;
  review_note: string;
  related_issue_code: string | null;
}

export interface WikiNetworkStatus {
  version_hash: string;
  node_count: number;
  edge_count: number;
  inconsistency_count: number;
  pending_changes: number;
  last_rebuilt_at: string;
}

export interface WikiGraphNodeRecord {
  id: string;
  entity_type: EntityType;
  slug: string;
  name: string;
  category: string;
  book_code: string;
  edition: string;
  master_page: number;
  master_ref: string;
  megaverse_leak_flag: number;
  group: string;
  secondary_groups: string[];
  subcluster: string | null;
  degree: number;
  in_degree: number;
  out_degree: number;
  inconsistency_count: number;
  first_link: string | null;
  first_link_path_len: number;
  first_link_cycle: boolean;
}

export interface WikiGraphEdgeRecord {
  source: string;
  target: string;
  relation: string;
  is_first_link: boolean;
  evidence_master_page: number | null;
}

export interface WikiNetworkPayload {
  meta: WikiNetworkStatus;
  subject_groups: WikiSubjectGroupRecord[];
  nodes: WikiGraphNodeRecord[];
  edges: WikiGraphEdgeRecord[];
  inconsistencies: WikiInconsistencyRecord[];
}

export interface WikiInconsistenciesQuery {
  severity?: string;
  kind?: string;
  status?: string;
  q?: string;
}

export interface SourceBookRecord {
  book_code: string;
  code: string;
  part: string;
  title: string;
  short_title: string;
  edition: string;
  edition_code: string;
  edition_label: string;
  filename: string;
  notes: string | null;
  page_count: number;
  page_offset: number;
  text_coverage_pct: number;
  divider_master_page: number;
  content_start_master_page: number;
  end_master_page: number;
  is_core: number;
}

export interface RectificationDiff {
  slug: string;
  issue_code: string;
  title: string;
  severity: string;
  category: string;
  patch_mode: string;
  effective_edition: string;
  rationale: string;
  patch: Record<string, unknown>;
  raw_values: Record<string, unknown>;
}

export interface CrossReferenceRecord {
  source_type: string;
  source_slug: string;
  target_type: string;
  target_slug: string;
  target_name?: string;
  relation: string;
  direction: 'outgoing' | 'incoming';
  is_first_link?: boolean;
  evidence_master_page: number | null;
  note: string | null;
}

export interface EntityWikiGroupTag {
  slug: string;
  name: string;
  color_hex: string;
  is_primary: boolean;
  subcluster: string | null;
}

export interface CompendiumEntityRecord {
  slug: string;
  name: string;
  entity_type: EntityType;
  book_code: string;
  book_title: string;
  edition: string;
  edition_label: string;
  src_pdf_page: number | null;
  printed_page: number | null;
  master_page: number;
  master_id: string;
  megaverse_leak_flag: number;
  raw_excerpt: string;
  is_rectified: boolean;
  quarantined?: boolean;
  rectifications?: RectificationDiff[];
  raw_snapshot?: Record<string, unknown>;
  crossrefs?: CrossReferenceRecord[];
  wiki_groups?: EntityWikiGroupTag[];
  first_link?: WikiFirstLinkRecord | null;
  wiki_inconsistencies?: WikiInconsistencyRecord[];
  [key: string]: unknown;
}

export interface ListEntitiesOptions {
  edition?: string;
  mode?: string;
  q?: string;
  book?: string;
  category?: string;
  hideLeaks?: boolean;
  sort?: string;
  limit?: number;
  offset?: number;
}

export interface PaginatedEntitiesResult {
  items: CompendiumEntityRecord[];
  total: number;
  limit: number;
  offset: number;
  facets: Record<string, string[]>;
}

export interface SearchOptions {
  q: string;
  edition?: string;
  mode?: string;
  hideLeaks?: boolean;
  limit?: number;
}

export interface SearchHitRecord {
  kind: 'entity' | 'page';
  entity_type?: EntityType;
  slug?: string;
  name: string;
  book_code: string | null;
  edition: string | null;
  master_id: string | null;
  master_page: number | null;
  snippet: string | null;
  megaverse_leak_flag: number;
}

export interface SearchResponse {
  query: string;
  entities: SearchHitRecord[];
  pages: SearchHitRecord[];
}

export interface BookPageRecord {
  master_page: number;
  master_ref: string;
  master_id: string;
  book_code: string;
  book_title: string;
  book_short_title: string;
  edition: string;
  edition_label: string;
  src_pdf_page: number | null;
  printed_page: number | null;
  is_divider: number;
  char_count: number;
  raw_text: string;
  text_content: string;
  megaverse_leak_flag: number;
  megaverse_leak_terms: string | null;
  megaverse_terms: string | null;
  prev_master_page: number | null;
  next_master_page: number | null;
}

export interface IssuesQuery {
  severity?: string;
  category?: string;
  status?: string;
  q?: string;
  issueCode?: string;
}

export interface RulesIssueRecord {
  id: number;
  issue_code: string;
  title: string;
  category: string;
  severity: string;
  status: string;
  affected_entity_type: string | null;
  affected_entity_slug: string | null;
  affected_entities: string[];
  primary_master_page: number;
  secondary_master_page: number | null;
  quote_a_master_id: string;
  quote_a_book_code: string;
  quote_b_master_id: string | null;
  quote_b_book_code: string | null;
  raw_quote_primary: string;
  raw_quote_secondary: string | null;
  verbatim_quote_a: string;
  verbatim_quote_b: string | null;
  analysis: string;
  summary: string;
  recommended_ruling: string;
  rectification_rationale: string;
  rectified_patch_json: Record<string, unknown> | null;
  rectifications: Array<{
    slug: string;
    entity_type: string;
    entity_slug: string;
    patch_mode: string;
    effective_edition: string;
    patch_json: Record<string, unknown>;
    rationale: string;
    is_active: number;
  }>;
}

interface EntityTableConfig {
  readonly table: EntityType;
  readonly categoryColumn: string;
  readonly sortColumns: Readonly<Record<string, string>>;
}

const ENTITY_CONFIGS: Readonly<Record<EntityType, EntityTableConfig>> = {
  occs: {
    table: 'occs',
    categoryColumn: 'category',
    sortColumns: {
      name: 'e.name COLLATE NOCASE ASC, e.id ASC',
      category: 'e.category ASC, e.name COLLATE NOCASE ASC',
      book_code: 'bp.book_code ASC, e.master_page ASC, e.name COLLATE NOCASE ASC',
      master_page: 'e.master_page ASC, e.name COLLATE NOCASE ASC',
    },
  },
  races: {
    table: 'races',
    categoryColumn: 'race_type',
    sortColumns: {
      name: 'e.name COLLATE NOCASE ASC, e.id ASC',
      category: 'e.race_type ASC, e.name COLLATE NOCASE ASC',
      race_type: 'e.race_type ASC, e.name COLLATE NOCASE ASC',
      book_code: 'bp.book_code ASC, e.master_page ASC, e.name COLLATE NOCASE ASC',
      master_page: 'e.master_page ASC, e.name COLLATE NOCASE ASC',
    },
  },
  creatures: {
    table: 'creatures',
    categoryColumn: 'creature_type',
    sortColumns: {
      name: 'e.name COLLATE NOCASE ASC, e.id ASC',
      category: 'e.creature_type ASC, e.name COLLATE NOCASE ASC',
      creature_type: 'e.creature_type ASC, e.name COLLATE NOCASE ASC',
      book_code: 'bp.book_code ASC, e.master_page ASC, e.name COLLATE NOCASE ASC',
      master_page: 'e.master_page ASC, e.name COLLATE NOCASE ASC',
    },
  },
  spells: {
    table: 'spells',
    categoryColumn: 'tradition',
    sortColumns: {
      name: 'e.name COLLATE NOCASE ASC, e.id ASC',
      category: 'e.tradition ASC, e.spell_level ASC, e.name COLLATE NOCASE ASC',
      tradition: 'e.tradition ASC, e.spell_level ASC, e.name COLLATE NOCASE ASC',
      level: 'COALESCE(e.spell_level, 999) ASC, e.name COLLATE NOCASE ASC',
      spell_level: 'COALESCE(e.spell_level, 999) ASC, e.name COLLATE NOCASE ASC',
      ppe_cost: 'COALESCE(e.ppe_cost_min, 999999) ASC, e.name COLLATE NOCASE ASC',
      ppe_cost_min: 'COALESCE(e.ppe_cost_min, 999999) ASC, e.name COLLATE NOCASE ASC',
      book_code: 'bp.book_code ASC, e.master_page ASC, e.name COLLATE NOCASE ASC',
      master_page: 'e.master_page ASC, e.name COLLATE NOCASE ASC',
    },
  },
  psionics: {
    table: 'psionics',
    categoryColumn: 'category',
    sortColumns: {
      name: 'e.name COLLATE NOCASE ASC, e.id ASC',
      category: 'e.category ASC, e.name COLLATE NOCASE ASC',
      isp_cost: 'COALESCE(e.isp_cost_min, 999999) ASC, e.name COLLATE NOCASE ASC',
      isp_cost_min: 'COALESCE(e.isp_cost_min, 999999) ASC, e.name COLLATE NOCASE ASC',
      book_code: 'bp.book_code ASC, e.master_page ASC, e.name COLLATE NOCASE ASC',
      master_page: 'e.master_page ASC, e.name COLLATE NOCASE ASC',
    },
  },
  skills: {
    table: 'skills',
    categoryColumn: 'category',
    sortColumns: {
      name: 'e.name COLLATE NOCASE ASC, e.id ASC',
      category: 'e.category ASC, e.name COLLATE NOCASE ASC',
      base_pct: 'COALESCE(e.base_pct, -1) DESC, e.name COLLATE NOCASE ASC',
      per_level_pct: 'COALESCE(e.per_level_pct, -1) DESC, e.name COLLATE NOCASE ASC',
      book_code: 'bp.book_code ASC, e.master_page ASC, e.name COLLATE NOCASE ASC',
      master_page: 'e.master_page ASC, e.name COLLATE NOCASE ASC',
    },
  },
  items: {
    table: 'items',
    categoryColumn: 'item_type',
    sortColumns: {
      name: 'e.name COLLATE NOCASE ASC, e.id ASC',
      category: 'e.item_type ASC, e.name COLLATE NOCASE ASC',
      item_type: 'e.item_type ASC, e.name COLLATE NOCASE ASC',
      cost_gold: 'COALESCE(e.cost_gold, 999999999) ASC, e.name COLLATE NOCASE ASC',
      armor_rating: 'COALESCE(e.armor_rating, -1) DESC, e.name COLLATE NOCASE ASC',
      book_code: 'bp.book_code ASC, e.master_page ASC, e.name COLLATE NOCASE ASC',
      master_page: 'e.master_page ASC, e.name COLLATE NOCASE ASC',
    },
  },
  deities: {
    table: 'deities',
    categoryColumn: 'pantheon',
    sortColumns: {
      name: 'e.name COLLATE NOCASE ASC, e.id ASC',
      category: 'e.pantheon ASC, e.name COLLATE NOCASE ASC',
      pantheon: 'e.pantheon ASC, e.name COLLATE NOCASE ASC',
      deity_rank: 'e.deity_rank ASC, e.name COLLATE NOCASE ASC',
      book_code: 'bp.book_code ASC, e.master_page ASC, e.name COLLATE NOCASE ASC',
      master_page: 'e.master_page ASC, e.name COLLATE NOCASE ASC',
    },
  },
  locations: {
    table: 'locations',
    categoryColumn: 'location_type',
    sortColumns: {
      name: 'e.name COLLATE NOCASE ASC, e.id ASC',
      category: 'e.location_type ASC, e.name COLLATE NOCASE ASC',
      location_type: 'e.location_type ASC, e.name COLLATE NOCASE ASC',
      region: 'COALESCE(e.parent_region, "") ASC, e.name COLLATE NOCASE ASC',
      parent_region: 'COALESCE(e.parent_region, "") ASC, e.name COLLATE NOCASE ASC',
      book_code: 'bp.book_code ASC, e.master_page ASC, e.name COLLATE NOCASE ASC',
      master_page: 'e.master_page ASC, e.name COLLATE NOCASE ASC',
    },
  },
  rules: {
    table: 'rules',
    categoryColumn: 'rule_category',
    sortColumns: {
      name: 'e.name COLLATE NOCASE ASC, e.id ASC',
      category: 'e.rule_category ASC, e.name COLLATE NOCASE ASC',
      rule_category: 'e.rule_category ASC, e.name COLLATE NOCASE ASC',
      book_code: 'bp.book_code ASC, e.master_page ASC, e.name COLLATE NOCASE ASC',
      master_page: 'e.master_page ASC, e.name COLLATE NOCASE ASC',
    },
  },
};

const ALLOWED_EDITIONS = new Set<string>(['2e', '1e', '1e_revised', 'all']);
const ALLOWED_MODES = new Set<string>(['raw', 'rectified']);
const ALLOWED_ISSUE_SEVERITIES = new Set<string>(['critical', 'high', 'medium', 'low']);
const ALLOWED_ISSUE_STATUSES = new Set<string>(['open', 'rectified', 'documented_raw', 'quarantined']);
const ALLOWED_ISSUE_CATEGORIES = new Set<string>([
  'edition_drift',
  'combat_ar_action',
  'magic_ppe_saves',
  'skill_caps',
  'race_occ_eligibility',
  'megaverse_leak',
  'source_anomaly',
  'stat_contradiction',
  'other',
]);
const FORBIDDEN_PATCH_KEYS = new Set<string>(['__proto__', 'constructor', 'prototype']);
const FTS_RESERVED_WORDS = new Set<string>(['and', 'or', 'not', 'near']);

function matchesEffectiveEdition(effectiveEdition: string, entityEdition?: string | null): boolean {
  if (!effectiveEdition || effectiveEdition === 'all') return true;
  if (!entityEdition) return true;
  if (effectiveEdition === '1e') {
    return entityEdition === '1e' || entityEdition === '1e_revised';
  }
  return effectiveEdition === entityEdition;
}

function assertEntityType(raw: string): EntityTableConfig {
  if (!Object.prototype.hasOwnProperty.call(ENTITY_CONFIGS, raw)) {
    throw new StoreError(400, 'INVALID_ENTITY_TYPE', `Unsupported entity type: ${raw}`);
  }
  return ENTITY_CONFIGS[raw as EntityType];
}

function normalizeEdition(raw?: string): EditionFilter {
  if (!raw || raw === 'all') return 'all';
  if (!ALLOWED_EDITIONS.has(raw)) {
    throw new StoreError(400, 'INVALID_EDITION', `Unsupported edition filter: ${raw}`);
  }
  return raw as EditionFilter;
}

function normalizeMode(raw?: string): EngineMode {
  if (!raw || raw === 'raw') return 'raw';
  if (!ALLOWED_MODES.has(raw)) {
    throw new StoreError(400, 'INVALID_MODE', `Unsupported engine mode: ${raw}`);
  }
  return raw as EngineMode;
}

function sanitizeFtsQuery(raw: string): string | null {
  const trimmed = raw.trim().slice(0, 200);
  if (!trimmed) return null;
  const matches = trimmed.match(/[\p{L}\p{N}]+/gu);
  if (!matches || matches.length === 0) return null;
  const tokens: string[] = [];
  for (const rawToken of matches) {
    const clean = rawToken.replace(/"/g, '');
    if (!clean) continue;
    // Quote every token so FTS5 operators (AND/OR/NOT/NEAR) and punctuation cannot inject syntax.
    if (FTS_RESERVED_WORDS.has(clean.toLowerCase()) && matches.length > 1) {
      tokens.push(`"${clean}"`);
    } else {
      tokens.push(`"${clean}"*`);
    }
    if (tokens.length >= 12) break;
  }
  return tokens.length > 0 ? tokens.join(' ') : null;
}

function safeJsonParseObject(raw: unknown): Record<string, unknown> {
  if (typeof raw !== 'string' || !raw.trim()) return {};
  try {
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {};
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(parsed as Record<string, unknown>)) {
      if (!FORBIDDEN_PATCH_KEYS.has(k)) {
        out[k] = v;
      }
    }
    return out;
  } catch {
    return {};
  }
}

function parseOptionalJsonString(raw: unknown): unknown {
  if (typeof raw !== 'string') return raw;
  const trimmed = raw.trim();
  if (!trimmed) return null;
  if ((trimmed.startsWith('{') && trimmed.endsWith('}')) || (trimmed.startsWith('[') && trimmed.endsWith(']'))) {
    try {
      return JSON.parse(trimmed);
    } catch {
      return raw;
    }
  }
  return raw;
}

function normalizeMasterRef(masterRef: string | number): number {
  if (typeof masterRef === 'number') {
    if (!Number.isInteger(masterRef) || masterRef < 1 || masterRef > 999999) {
      throw new StoreError(400, 'INVALID_MASTER_REF', 'Master page reference must be a positive integer.');
    }
    return masterRef;
  }
  const match = /^(?:M-)?(\d{1,6})$/i.exec(masterRef.trim());
  if (!match) {
    throw new StoreError(400, 'INVALID_MASTER_REF', 'Master page reference must match M-XXXX or positive integer.');
  }
  const num = Number.parseInt(match[1], 10);
  if (!Number.isInteger(num) || num < 1) {
    throw new StoreError(400, 'INVALID_MASTER_REF', 'Master page reference must be a positive integer.');
  }
  return num;
}

function normalizeBookCode(raw?: string): string | null {
  if (!raw) return null;
  const code = raw.trim().toUpperCase();
  if (!/^B\d{2}$/.test(code)) {
    throw new StoreError(400, 'INVALID_BOOK_CODE', 'Book code must match B00..B99.');
  }
  return code;
}

function normalizeLimit(raw: number | undefined, fallback: number, max: number): number {
  if (raw === undefined) return fallback;
  if (!Number.isFinite(raw) || raw < 1) {
    throw new StoreError(400, 'INVALID_LIMIT', `Limit must be between 1 and ${max}.`);
  }
  return Math.min(Math.floor(raw), max);
}

function normalizeOffset(raw: number | undefined): number {
  if (raw === undefined) return 0;
  if (!Number.isFinite(raw) || raw < 0) {
    throw new StoreError(400, 'INVALID_OFFSET', 'Offset must be a non-negative integer.');
  }
  return Math.floor(raw);
}

function editionPredicate(edition: EditionFilter, alias = 's'): { sql: string; params: string[] } {
  if (edition === 'all') return { sql: '', params: [] };
  if (edition === '1e') {
    return { sql: `${alias}.edition IN ('1e', '1e_revised')`, params: [] };
  }
  return { sql: `${alias}.edition = ?`, params: [edition] };
}

function formatMasterId(masterPage: number, masterRef?: string | null): string {
  if (masterRef && masterRef.trim()) return masterRef.trim();
  return `M-${String(masterPage).padStart(4, '0')}`;
}

function normalizeEntityRow(type: EntityType, rawRow: Record<string, unknown>): CompendiumEntityRecord {
  const row: Record<string, unknown> = { ...rawRow };
  const masterPage = Number(row.master_page ?? 0);
  const masterId = formatMasterId(masterPage, typeof row.master_ref === 'string' ? row.master_ref : null);

  row.entity_type = type;
  row.master_id = masterId;
  row.is_rectified = false;

  // Provide consistent cross-table aliases alongside canonical DB column names.
  switch (type) {
    case 'occs':
      row.alignment = row.alignment ?? row.alignment_restriction ?? null;
      row.sdc = row.sdc ?? row.base_sdc ?? null;
      row.ppe = row.ppe ?? row.base_ppe ?? null;
      row.isp = row.isp ?? row.base_isp ?? null;
      row.money = row.money ?? row.starting_money ?? null;
      row.occ_skills = row.occ_skills ?? row.occ_skills_json ?? null;
      row.related_skills = row.related_skills ?? row.occ_related_skills_note ?? null;
      row.secondary_skills = row.secondary_skills ?? row.secondary_skills_note ?? null;
      row.bonuses = row.bonuses ?? row.special_abilities_json ?? null;
      row.description = row.description ?? row.summary ?? null;
      break;
    case 'races':
      row.category = row.category ?? row.race_type ?? null;
      row.alignment = row.alignment ?? row.alignment_tendency ?? null;
      row.attributes = row.attributes ?? parseOptionalJsonString(row.attributes_json);
      row.hp = row.hp ?? row.hit_points_formula ?? null;
      row.sdc = row.sdc ?? row.sdc_formula ?? null;
      row.ppe = row.ppe ?? row.ppe_formula ?? null;
      row.isp = row.isp ?? row.isp_formula ?? null;
      row.ar = row.ar ?? row.natural_ar ?? null;
      row.natural_abilities = row.natural_abilities ?? row.natural_abilities_json ?? null;
      row.eligible_occs = row.eligible_occs ?? row.allowed_occs_note ?? null;
      row.description = row.description ?? row.summary ?? null;
      break;
    case 'creatures':
      row.category = row.category ?? row.creature_type ?? null;
      row.attributes = row.attributes ?? parseOptionalJsonString(row.attributes_json);
      row.hp = row.hp ?? row.hit_points ?? null;
      row.ar = row.ar ?? row.natural_ar ?? null;
      row.damage = row.damage ?? row.damage_summary ?? null;
      row.bonuses = row.bonuses ?? row.bonuses_summary ?? null;
      row.natural_abilities = row.natural_abilities ?? row.magic_psionics_summary ?? null;
      row.description = row.description ?? row.summary ?? null;
      break;
    case 'spells':
      row.category = row.category ?? row.tradition ?? null;
      row.level = row.level ?? row.spell_level ?? null;
      row.range_text = row.range_text ?? row.spell_range ?? null;
      row.duration_text = row.duration_text ?? row.duration ?? null;
      row.damage = row.damage ?? row.damage_effect ?? null;
      break;
    case 'psionics':
      row.range_text = row.range_text ?? row.power_range ?? null;
      row.duration_text = row.duration_text ?? row.duration ?? null;
      break;
    case 'skills':
      row.bonuses = row.bonuses ?? row.attribute_bonuses ?? null;
      break;
    case 'items':
      row.category = row.category ?? row.item_type ?? null;
      row.ar = row.ar ?? row.armor_rating ?? null;
      row.cost = row.cost ?? row.cost_text ?? row.cost_gold ?? null;
      row.properties = row.properties ?? row.powers_properties ?? null;
      break;
    case 'deities':
      row.category = row.category ?? row.pantheon ?? null;
      row.deity_type = row.deity_type ?? row.deity_rank ?? null;
      row.attributes = row.attributes ?? parseOptionalJsonString(row.attributes_json);
      row.hp = row.hp ?? row.hit_points ?? null;
      row.ar = row.ar ?? row.natural_ar ?? null;
      row.spheres = row.spheres ?? row.domains ?? null;
      row.worshippers = row.worshippers ?? row.priest_powers ?? null;
      row.description = row.description ?? row.summary ?? null;
      break;
    case 'locations':
      row.category = row.category ?? row.location_type ?? null;
      row.region = row.region ?? row.parent_region ?? null;
      row.ruler = row.ruler ?? row.government_ruler ?? null;
      row.alignment = row.alignment ?? row.alignment_tendency ?? null;
      row.description = row.description ?? row.summary ?? null;
      break;
    case 'rules':
      row.category = row.category ?? row.rule_category ?? null;
      row.rule_domain = row.rule_domain ?? row.rule_category ?? null;
      row.description = row.description ?? row.body_text ?? row.summary ?? null;
      row.table_data = row.table_data ?? parseOptionalJsonString(row.mechanics_json);
      break;
  }

  return row as CompendiumEntityRecord;
}

interface RawRectificationRow {
  slug: string;
  target_table: string;
  target_slug: string;
  patch_mode: string;
  rectified_patch_json: string;
  rationale: string;
  effective_edition: string;
  issue_code: string;
  issue_title: string;
  issue_severity: string;
  issue_category: string;
}

/**
 * Deep module encapsulating SQLite access, FTS5 sanitization, RAW-vs-Rectified
 * overlay merging, edition/leak filtering, and cross-references behind a small
 * 7-method query interface (+ close lifecycle).
 */
export class CompendiumStore {
  private readonly db: DatabaseSync;
  private closed = false;

  constructor(dbPath: string) {
    this.db = new DatabaseSync(dbPath, { readOnly: true });
    this.db.exec('PRAGMA busy_timeout = 5000');
  }

  close(): void {
    if (!this.closed) {
      this.db.close();
      this.closed = true;
    }
  }

  /** 1. Corpus-wide counts for the dashboard and navigation badges. */
  getStats(): DashboardStats {
    const scalar = (sql: string): number => {
      const row = this.db.prepare(sql).get() as { c?: number } | undefined;
      return Number(row?.c ?? 0);
    };

    const counts = {} as Record<EntityType, number>;
    for (const type of ENTITY_TYPES) {
      counts[type] = scalar(`SELECT COUNT(*) AS c FROM ${ENTITY_CONFIGS[type].table}`);
    }

    const wikiStatus = this.getWikiStatus();
    const hasMaps = Boolean(
      this.db.prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name='world_maps'").get(),
    );
    return {
      sources: scalar('SELECT COUNT(*) AS c FROM sources'),
      book_pages: scalar('SELECT COUNT(*) AS c FROM book_pages'),
      toc_entries: scalar('SELECT COUNT(*) AS c FROM toc_entries'),
      megaverse_leaks: scalar('SELECT COUNT(*) AS c FROM book_pages WHERE megaverse_leak_flag = 1'),
      rules_issues: scalar('SELECT COUNT(*) AS c FROM rules_issues'),
      rectifications: scalar('SELECT COUNT(*) AS c FROM rectifications WHERE is_active = 1'),
      world_maps: hasMaps ? scalar('SELECT COUNT(*) AS c FROM world_maps') : 0,
      wiki_links: wikiStatus.edge_count,
      wiki_inconsistencies: wikiStatus.inconsistency_count,
      wiki_version: wikiStatus.version_hash,
      counts,
    };
  }

  /** 2. List all source books, optionally filtered by edition. */
  listSources(editionRaw?: string): SourceBookRecord[] {
    const edition = normalizeEdition(editionRaw);
    const pred = editionPredicate(edition, 's');
    const whereClause = pred.sql ? `WHERE ${pred.sql}` : '';
    const rows = this.db
      .prepare(
        `SELECT s.book_code, s.part, s.title, s.short_title, s.edition, s.edition_label,
                s.filename, s.notes, s.page_count, s.page_offset, s.text_coverage_pct,
                s.divider_master_page, s.content_start_master_page, s.end_master_page, s.is_core
         FROM sources s
         ${whereClause}
         ORDER BY s.divider_master_page ASC`,
      )
      .all(...pred.params) as Array<Record<string, unknown>>;

    return rows.map((r) => ({
      book_code: String(r.book_code),
      code: String(r.book_code),
      part: String(r.part),
      title: String(r.title),
      short_title: String(r.short_title),
      edition: String(r.edition),
      edition_code: String(r.edition),
      edition_label: String(r.edition_label),
      filename: String(r.filename),
      notes: r.notes === null ? null : String(r.notes),
      page_count: Number(r.page_count),
      page_offset: Number(r.page_offset),
      text_coverage_pct: Number(r.text_coverage_pct),
      divider_master_page: Number(r.divider_master_page),
      content_start_master_page: Number(r.content_start_master_page),
      end_master_page: Number(r.end_master_page),
      is_core: Number(r.is_core),
    }));
  }

  /** 3. Paginated, filtered, sorted entity listing with optional rectified overlays and facets. */
  listEntities(typeRaw: string, options: ListEntitiesOptions = {}): PaginatedEntitiesResult {
    const cfg = assertEntityType(typeRaw);
    const edition = normalizeEdition(options.edition);
    const mode = normalizeMode(options.mode);
    const bookCode = normalizeBookCode(options.book);
    const limit = normalizeLimit(options.limit, 50, 200);
    const offset = normalizeOffset(options.offset);

    const sortKey = options.sort?.trim() || 'name';
    const orderBy = cfg.sortColumns[sortKey];
    if (!orderBy) {
      throw new StoreError(400, 'INVALID_SORT', `Unsupported sort column '${sortKey}' for ${cfg.table}.`);
    }

    const whereParts: string[] = [];
    const params: Array<string | number> = [];

    const edPred = editionPredicate(edition, 's');
    if (edPred.sql) {
      whereParts.push(edPred.sql);
      params.push(...edPred.params);
    }

    if (bookCode) {
      whereParts.push('bp.book_code = ?');
      params.push(bookCode);
    }

    if (options.category && options.category.trim()) {
      whereParts.push(`e.${cfg.categoryColumn} = ?`);
      params.push(options.category.trim());
    }

    if (options.hideLeaks) {
      whereParts.push('e.megaverse_leak_flag = 0 AND bp.megaverse_leak_flag = 0');
      if (mode === 'rectified') {
        whereParts.push(
          "NOT EXISTS (SELECT 1 FROM rectifications r WHERE r.target_table = ? AND r.target_slug = e.slug AND r.is_active = 1 AND r.patch_mode = 'quarantine')",
        );
        params.push(cfg.table);
      }
    }

    if (options.q && options.q.trim()) {
      const ftsQuery = sanitizeFtsQuery(options.q);
      if (!ftsQuery) {
        return { items: [], total: 0, limit, offset, facets: this.getEntityFacets(cfg, edition) };
      }
      const ftsPopulated = this.hasEntitiesFtsRows(cfg.table);
      if (ftsPopulated) {
        whereParts.push(
          'e.slug IN (SELECT entity_slug FROM entities_fts WHERE entity_type = ? AND entities_fts MATCH ?)',
        );
        params.push(cfg.table, ftsQuery);
      } else {
        const likePattern = `%${options.q.trim().slice(0, 120).replace(/[%_\\]/g, '\\$&')}%`;
        whereParts.push("(e.name LIKE ? ESCAPE '\\' OR e.raw_excerpt LIKE ? ESCAPE '\\')");
        params.push(likePattern, likePattern);
      }
    }

    const whereSql = whereParts.length > 0 ? `WHERE ${whereParts.join(' AND ')}` : '';
    const baseFrom = `
      FROM ${cfg.table} e
      JOIN book_pages bp ON bp.master_page = e.master_page
      JOIN sources s ON s.book_code = bp.book_code
    `;

    const totalRow = this.db
      .prepare(`SELECT COUNT(*) AS c ${baseFrom} ${whereSql}`)
      .get(...params) as { c?: number } | undefined;
    const total = Number(totalRow?.c ?? 0);

    const rows = this.db
      .prepare(
        `SELECT e.*, bp.book_code, bp.master_ref, bp.src_pdf_page, bp.printed_page,
                s.title AS book_title, s.edition, s.edition_label
         ${baseFrom}
         ${whereSql}
         ORDER BY ${orderBy}
         LIMIT ? OFFSET ?`,
      )
      .all(...params, limit, offset) as Array<Record<string, unknown>>;

    const normalizedItems = rows.map((row) => normalizeEntityRow(cfg.table, row));
    let items: CompendiumEntityRecord[];
    if (mode === 'rectified' && normalizedItems.length > 0) {
      const rectsBySlug = this.fetchRectificationsBatch(
        cfg.table,
        normalizedItems.map((e) => e.slug),
      );
      items = normalizedItems.map((entity) =>
        this.applyRectifications(cfg.table, entity, true, rectsBySlug.get(entity.slug) ?? []),
      );
    } else {
      items = normalizedItems;
    }

    return {
      items,
      total,
      limit,
      offset,
      facets: this.getEntityFacets(cfg, edition),
    };
  }

  /** 4. Single entity detail with RAW-vs-Rectified overlay and bidirectional crossrefs. */
  getEntity(typeRaw: string, slug: string, modeRaw: string = 'raw'): CompendiumEntityRecord | null {
    const cfg = assertEntityType(typeRaw);
    const mode = normalizeMode(modeRaw);
    const cleanSlug = slug.trim();
    if (!cleanSlug || cleanSlug.length > 200) {
      throw new StoreError(400, 'INVALID_SLUG', 'Invalid entity slug.');
    }

    const row = this.db
      .prepare(
        `SELECT e.*, bp.book_code, bp.master_ref, bp.src_pdf_page, bp.printed_page,
                s.title AS book_title, s.edition, s.edition_label
         FROM ${cfg.table} e
         JOIN book_pages bp ON bp.master_page = e.master_page
         JOIN sources s ON s.book_code = bp.book_code
         WHERE e.slug = ?`,
      )
      .get(cleanSlug) as Record<string, unknown> | undefined;

    if (!row) return null;

    const baseEntity = normalizeEntityRow(cfg.table, row);
    const entity = this.applyRectifications(cfg.table, baseEntity, mode === 'rectified');
    const firstLink = this.getEntityFirstLink(cfg.table, cleanSlug);
    entity.crossrefs = this.getEntityCrossrefs(cfg.table, cleanSlug, firstLink);
    entity.wiki_groups = this.getEntityWikiGroups(cfg.table, cleanSlug);
    entity.first_link = firstLink;
    entity.wiki_inconsistencies = this.getEntityWikiInconsistencies(cfg.table, cleanSlug);
    return entity;
  }

  /** 5. Global FTS5 search across entities_fts and book_pages_fts with strict query sanitization. */
  search(options: SearchOptions): SearchResponse {
    const rawQuery = options.q ?? '';
    const edition = normalizeEdition(options.edition);
    normalizeMode(options.mode);
    const limit = normalizeLimit(options.limit, 24, 100);
    const sanitized = sanitizeFtsQuery(rawQuery);

    if (!sanitized) {
      return { query: rawQuery.trim(), entities: [], pages: [] };
    }

    const entityLimit = Math.max(1, Math.ceil(limit * 0.65));
    const pageLimit = Math.max(1, limit - Math.min(entityLimit, Math.floor(limit / 2)));

    // 1) Search structured entities via entities_fts, then hydrate real leak/quarantine flags.
    const entWhere: string[] = ['entities_fts MATCH ?'];
    const entParams: Array<string | number> = [sanitized];
    if (edition === '1e') {
      entWhere.push("edition IN ('1e', '1e_revised')");
    } else if (edition !== 'all') {
      entWhere.push('edition = ?');
      entParams.push(edition);
    }

    const candidateLimit = options.hideLeaks ? Math.min(200, entityLimit * 4) : entityLimit;
    const entityRows = this.db
      .prepare(
        `SELECT entity_type, entity_slug, book_code, edition, master_page, name,
                snippet(entities_fts, 8, '', '', '...', 18) AS snippet,
                bm25(entities_fts, 0.0, 0.0, 0.0, 0.0, 0.0, 4.0, 1.5, 2.0, 1.0) AS rank
         FROM entities_fts
         WHERE ${entWhere.join(' AND ')}
         ORDER BY rank ASC
         LIMIT ?`,
      )
      .all(...entParams, candidateLimit) as Array<Record<string, unknown>>;

    const leakLookup = this.lookupEntityLeakFlags(entityRows);

    const entities: SearchHitRecord[] = [];
    for (const r of entityRows) {
      const entityType = String(r.entity_type) as EntityType;
      if (!Object.prototype.hasOwnProperty.call(ENTITY_CONFIGS, entityType)) continue;
      const slug = String(r.entity_slug);
      const leakFlag = leakLookup.get(`${entityType}:${slug}`) ?? 0;
      if (options.hideLeaks && leakFlag === 1) continue;
      const masterPage = r.master_page !== null && r.master_page !== undefined ? Number(r.master_page) : null;
      entities.push({
        kind: 'entity',
        entity_type: entityType,
        slug,
        name: String(r.name),
        book_code: r.book_code ? String(r.book_code) : null,
        edition: r.edition ? String(r.edition) : null,
        master_page: masterPage,
        master_id: masterPage ? formatMasterId(masterPage) : null,
        snippet: r.snippet ? String(r.snippet) : null,
        megaverse_leak_flag: leakFlag,
      });
      if (entities.length >= entityLimit) break;
    }

    // 2) Search verbatim book pages via book_pages_fts
    const pageWhere: string[] = ['book_pages_fts MATCH ?'];
    const pageParams: Array<string | number> = [sanitized];
    const edPred = editionPredicate(edition, 's');
    if (edPred.sql) {
      pageWhere.push(edPred.sql);
      pageParams.push(...edPred.params);
    }
    if (options.hideLeaks) {
      pageWhere.push('bp.megaverse_leak_flag = 0');
    }

    const pageRows = this.db
      .prepare(
        `SELECT bp.master_page, bp.master_ref, bp.book_code, bp.megaverse_leak_flag,
                s.edition, s.short_title,
                snippet(book_pages_fts, 2, '', '', '...', 22) AS snippet,
                bm25(book_pages_fts) AS rank
         FROM book_pages_fts
         JOIN book_pages bp ON bp.master_page = book_pages_fts.rowid
         JOIN sources s ON s.book_code = bp.book_code
         WHERE ${pageWhere.join(' AND ')}
         ORDER BY rank ASC
         LIMIT ?`,
      )
      .all(...pageParams, pageLimit) as Array<Record<string, unknown>>;

    const pages: SearchHitRecord[] = pageRows.map((p) => {
      const mp = Number(p.master_page);
      const ref = formatMasterId(mp, typeof p.master_ref === 'string' ? p.master_ref : null);
      return {
        kind: 'page',
        name: `${String(p.book_code)} · ${String(p.short_title ?? '')} (${ref})`.trim(),
        book_code: String(p.book_code),
        edition: String(p.edition),
        master_page: mp,
        master_id: ref,
        snippet: p.snippet ? String(p.snippet) : null,
        megaverse_leak_flag: Number(p.megaverse_leak_flag ?? 0),
      };
    });

    return {
      query: rawQuery.trim(),
      entities,
      pages,
    };
  }

  /** 6. Verbatim master page lookup by M-XXXX or integer master_page, with prev/next navigation. */
  getPage(masterRef: string | number): BookPageRecord | null {
    const masterPage = normalizeMasterRef(masterRef);

    const row = this.db
      .prepare(
        `SELECT bp.master_page, bp.master_ref, bp.book_code, bp.src_pdf_page, bp.printed_page,
                bp.is_divider, bp.char_count, bp.raw_text, bp.megaverse_leak_flag, bp.megaverse_leak_terms,
                s.title AS book_title, s.short_title AS book_short_title, s.edition, s.edition_label
         FROM book_pages bp
         JOIN sources s ON s.book_code = bp.book_code
         WHERE bp.master_page = ?`,
      )
      .get(masterPage) as Record<string, unknown> | undefined;

    if (!row) return null;

    const prevRow = this.db
      .prepare('SELECT MAX(master_page) AS p FROM book_pages WHERE master_page < ?')
      .get(masterPage) as { p?: number | null } | undefined;
    const nextRow = this.db
      .prepare('SELECT MIN(master_page) AS n FROM book_pages WHERE master_page > ?')
      .get(masterPage) as { n?: number | null } | undefined;

    const rawText = String(row.raw_text ?? '');
    const leakTerms = row.megaverse_leak_terms === null ? null : String(row.megaverse_leak_terms);
    const ref = formatMasterId(masterPage, typeof row.master_ref === 'string' ? row.master_ref : null);

    return {
      master_page: masterPage,
      master_ref: ref,
      master_id: ref,
      book_code: String(row.book_code),
      book_title: String(row.book_title),
      book_short_title: String(row.book_short_title),
      edition: String(row.edition),
      edition_label: String(row.edition_label),
      src_pdf_page: row.src_pdf_page === null ? null : Number(row.src_pdf_page),
      printed_page: row.printed_page === null ? null : Number(row.printed_page),
      is_divider: Number(row.is_divider ?? 0),
      char_count: Number(row.char_count ?? 0),
      raw_text: rawText,
      text_content: rawText,
      megaverse_leak_flag: Number(row.megaverse_leak_flag ?? 0),
      megaverse_leak_terms: leakTerms,
      megaverse_terms: leakTerms,
      prev_master_page: prevRow?.p ?? null,
      next_master_page: nextRow?.n ?? null,
    };
  }

  /** 7. Query rules inconsistency issues (all or a specific PF-ISS-XXX) with embedded rectifications. */
  getIssues(filters: IssuesQuery = {}): RulesIssueRecord[] {
    const whereParts: string[] = [];
    const params: string[] = [];

    if (filters.issueCode && filters.issueCode.trim()) {
      const code = filters.issueCode.trim().toUpperCase();
      if (!/^PF-ISS-\d{3,}$/.test(code)) {
        throw new StoreError(400, 'INVALID_ISSUE_CODE', 'Issue code must match PF-ISS-XXX.');
      }
      whereParts.push('ri.issue_code = ?');
      params.push(code);
    }

    if (filters.severity && filters.severity.trim()) {
      const sev = filters.severity.trim().toLowerCase();
      if (!ALLOWED_ISSUE_SEVERITIES.has(sev)) {
        throw new StoreError(400, 'INVALID_SEVERITY', `Unsupported severity: ${sev}`);
      }
      whereParts.push('ri.severity = ?');
      params.push(sev);
    }

    if (filters.status && filters.status.trim()) {
      const st = filters.status.trim().toLowerCase();
      if (!ALLOWED_ISSUE_STATUSES.has(st)) {
        throw new StoreError(400, 'INVALID_STATUS', `Unsupported status: ${st}`);
      }
      whereParts.push('ri.status = ?');
      params.push(st);
    }

    if (filters.category && filters.category.trim()) {
      const cat = filters.category.trim().toLowerCase();
      if (!ALLOWED_ISSUE_CATEGORIES.has(cat)) {
        throw new StoreError(400, 'INVALID_CATEGORY', `Unsupported issue category: ${cat}`);
      }
      whereParts.push('ri.category = ?');
      params.push(cat);
    }

    if (filters.q && filters.q.trim()) {
      const like = `%${filters.q.trim().slice(0, 120).replace(/[%_\\]/g, '\\$&')}%`;
      whereParts.push(
        "(ri.issue_code LIKE ? ESCAPE '\\' OR ri.title LIKE ? ESCAPE '\\' OR ri.analysis LIKE ? ESCAPE '\\' OR ri.recommended_ruling LIKE ? ESCAPE '\\')",
      );
      params.push(like, like, like, like);
    }

    const whereSql = whereParts.length > 0 ? `WHERE ${whereParts.join(' AND ')}` : '';
    const rows = this.db
      .prepare(
        `SELECT ri.*,
                bp1.master_ref AS quote_a_master_id, bp1.book_code AS quote_a_book_code,
                bp2.master_ref AS quote_b_master_id, bp2.book_code AS quote_b_book_code
         FROM rules_issues ri
         JOIN book_pages bp1 ON bp1.master_page = ri.primary_master_page
         LEFT JOIN book_pages bp2 ON bp2.master_page = ri.secondary_master_page
         ${whereSql}
         ORDER BY
           CASE ri.severity WHEN 'critical' THEN 1 WHEN 'high' THEN 2 WHEN 'medium' THEN 3 ELSE 4 END ASC,
           ri.issue_code ASC`,
      )
      .all(...params) as Array<Record<string, unknown>>;

    if (rows.length === 0) return [];

    const issueIds = rows.map((r) => Number(r.id));
    const placeholders = issueIds.map(() => '?').join(', ');
    const rectRows = this.db
      .prepare(
        `SELECT issue_id, slug, target_table, target_slug, patch_mode,
                rectified_patch_json, rationale, effective_edition, is_active
         FROM rectifications
         WHERE issue_id IN (${placeholders})
         ORDER BY id ASC`,
      )
      .all(...issueIds) as Array<Record<string, unknown>>;

    const rectsByIssue = new Map<number, RulesIssueRecord['rectifications']>();
    for (const r of rectRows) {
      const iid = Number(r.issue_id);
      const list = rectsByIssue.get(iid) ?? [];
      list.push({
        slug: String(r.slug),
        entity_type: String(r.target_table),
        entity_slug: String(r.target_slug),
        patch_mode: String(r.patch_mode),
        effective_edition: String(r.effective_edition),
        patch_json: safeJsonParseObject(r.rectified_patch_json),
        rationale: String(r.rationale),
        is_active: Number(r.is_active ?? 1),
      });
      rectsByIssue.set(iid, list);
    }

    return rows.map((r) => {
      const id = Number(r.id);
      const rects = rectsByIssue.get(id) ?? [];
      const affectedType = r.affected_entity_type ? String(r.affected_entity_type) : null;
      const affectedSlug = r.affected_entity_slug ? String(r.affected_entity_slug) : null;
      const affectedList = affectedType && affectedSlug ? [`${affectedType}/${affectedSlug}`] : [];
      const primaryMp = Number(r.primary_master_page);
      const secondaryMp = r.secondary_master_page === null ? null : Number(r.secondary_master_page);

      return {
        id,
        issue_code: String(r.issue_code),
        title: String(r.title),
        category: String(r.category),
        severity: String(r.severity),
        status: String(r.status),
        affected_entity_type: affectedType,
        affected_entity_slug: affectedSlug,
        affected_entities: affectedList,
        primary_master_page: primaryMp,
        secondary_master_page: secondaryMp,
        quote_a_master_id: formatMasterId(primaryMp, typeof r.quote_a_master_id === 'string' ? r.quote_a_master_id : null),
        quote_a_book_code: String(r.quote_a_book_code),
        quote_b_master_id:
          secondaryMp !== null
            ? formatMasterId(secondaryMp, typeof r.quote_b_master_id === 'string' ? r.quote_b_master_id : null)
            : null,
        quote_b_book_code: r.quote_b_book_code ? String(r.quote_b_book_code) : null,
        raw_quote_primary: String(r.raw_quote_primary),
        raw_quote_secondary: r.raw_quote_secondary === null ? null : String(r.raw_quote_secondary),
        verbatim_quote_a: String(r.raw_quote_primary),
        verbatim_quote_b: r.raw_quote_secondary === null ? null : String(r.raw_quote_secondary),
        analysis: String(r.analysis),
        summary: String(r.analysis),
        recommended_ruling: String(r.recommended_ruling),
        rectification_rationale: String(r.recommended_ruling),
        rectified_patch_json: rects.length > 0 ? rects[0].patch_json : null,
        rectifications: rects,
      };
    });
  }

  // ---- Private implementation helpers ----

  private hasEntitiesFtsRows(type: EntityType): boolean {
    const row = this.db
      .prepare('SELECT 1 AS ok FROM entities_fts WHERE entity_type = ? LIMIT 1')
      .get(type) as { ok?: number } | undefined;
    return row?.ok === 1;
  }

  private getEntityFacets(cfg: EntityTableConfig, edition: EditionFilter): Record<string, string[]> {
    const edPred = editionPredicate(edition, 's');
    const whereSql = edPred.sql ? `WHERE ${edPred.sql}` : '';
    const catRows = this.db
      .prepare(
        `SELECT DISTINCT e.${cfg.categoryColumn} AS val
         FROM ${cfg.table} e
         JOIN book_pages bp ON bp.master_page = e.master_page
         JOIN sources s ON s.book_code = bp.book_code
         ${whereSql}
         ORDER BY val ASC`,
      )
      .all(...edPred.params) as Array<{ val?: string | null }>;

    const bookRows = this.db
      .prepare(
        `SELECT DISTINCT bp.book_code AS val
         FROM ${cfg.table} e
         JOIN book_pages bp ON bp.master_page = e.master_page
         JOIN sources s ON s.book_code = bp.book_code
         ${whereSql}
         ORDER BY val ASC`,
      )
      .all(...edPred.params) as Array<{ val?: string | null }>;

    return {
      category: catRows.map((r) => r.val).filter((v): v is string => typeof v === 'string' && v.length > 0),
      book: bookRows.map((r) => r.val).filter((v): v is string => typeof v === 'string' && v.length > 0),
    };
  }

  private lookupEntityLeakFlags(entityRows: Array<Record<string, unknown>>): Map<string, number> {
    const result = new Map<string, number>();
    const slugsByType = new Map<EntityType, string[]>();

    for (const r of entityRows) {
      const entityType = String(r.entity_type) as EntityType;
      if (!Object.prototype.hasOwnProperty.call(ENTITY_CONFIGS, entityType)) continue;
      const slug = String(r.entity_slug);
      const list = slugsByType.get(entityType) ?? [];
      list.push(slug);
      slugsByType.set(entityType, list);
    }

    for (const [entityType, slugs] of slugsByType.entries()) {
      const uniqueSlugs = Array.from(new Set(slugs));
      if (uniqueSlugs.length === 0) continue;
      const placeholders = uniqueSlugs.map(() => '?').join(', ');
      const cfg = ENTITY_CONFIGS[entityType];

      const flagRows = this.db
        .prepare(
          `SELECT e.slug,
                  CASE
                    WHEN e.megaverse_leak_flag = 1 OR bp.megaverse_leak_flag = 1 THEN 1
                    WHEN EXISTS (
                      SELECT 1 FROM rectifications r
                      WHERE r.target_table = ? AND r.target_slug = e.slug
                        AND r.is_active = 1 AND r.patch_mode = 'quarantine'
                    ) THEN 1
                    ELSE 0
                  END AS leak_flag
           FROM ${cfg.table} e
           JOIN book_pages bp ON bp.master_page = e.master_page
           WHERE e.slug IN (${placeholders})`,
        )
        .all(cfg.table, ...uniqueSlugs) as Array<{ slug?: string; leak_flag?: number }>;

      for (const fr of flagRows) {
        if (typeof fr.slug === 'string') {
          result.set(`${entityType}:${fr.slug}`, Number(fr.leak_flag ?? 0));
        }
      }
    }

    return result;
  }

  private fetchRectificationsBatch(
    type: EntityType,
    slugs: string[],
  ): Map<string, RawRectificationRow[]> {
    const grouped = new Map<string, RawRectificationRow[]>();
    const uniqueSlugs = Array.from(new Set(slugs));
    if (uniqueSlugs.length === 0) return grouped;

    const placeholders = uniqueSlugs.map(() => '?').join(', ');
    const rows = this.db
      .prepare(
        `SELECT r.slug, r.target_table, r.target_slug, r.patch_mode, r.rectified_patch_json,
                r.rationale, r.effective_edition,
                ri.issue_code, ri.title AS issue_title, ri.severity AS issue_severity, ri.category AS issue_category
         FROM rectifications r
         JOIN rules_issues ri ON ri.id = r.issue_id
         WHERE r.target_table = ? AND r.is_active = 1 AND r.target_slug IN (${placeholders})
         ORDER BY r.id ASC`,
      )
      .all(type, ...uniqueSlugs) as unknown as RawRectificationRow[];

    for (const row of rows) {
      const list = grouped.get(row.target_slug) ?? [];
      list.push(row);
      grouped.set(row.target_slug, list);
    }
    return grouped;
  }

  private applyRectifications(
    type: EntityType,
    entity: CompendiumEntityRecord,
    applyOverlay: boolean,
    preloadedRows?: RawRectificationRow[],
  ): CompendiumEntityRecord {
    const allRectRows =
      preloadedRows ??
      (this.db
        .prepare(
          `SELECT r.slug, r.target_table, r.target_slug, r.patch_mode, r.rectified_patch_json,
                  r.rationale, r.effective_edition,
                  ri.issue_code, ri.title AS issue_title, ri.severity AS issue_severity, ri.category AS issue_category
           FROM rectifications r
           JOIN rules_issues ri ON ri.id = r.issue_id
           WHERE r.target_table = ? AND r.target_slug = ? AND r.is_active = 1
           ORDER BY r.id ASC`,
        )
        .all(type, entity.slug) as unknown as RawRectificationRow[]);

    const rectRows = allRectRows.filter((r) => matchesEffectiveEdition(r.effective_edition, entity.edition));
    if (rectRows.length === 0) {
      return entity;
    }

    const updated: CompendiumEntityRecord = { ...entity };
    const rawSnapshot: Record<string, unknown> = {};
    const diffs: RectificationDiff[] = [];

    for (const r of rectRows) {
      const patch = safeJsonParseObject(r.rectified_patch_json);
      const rawValues: Record<string, unknown> = {};

      if (applyOverlay) {
        if (r.patch_mode === 'merge' || r.patch_mode === 'replace_field' || r.patch_mode === 'note_only') {
          for (const [key, value] of Object.entries(patch)) {
            if (FORBIDDEN_PATCH_KEYS.has(key)) continue;
            if (!(key in rawSnapshot)) {
              rawSnapshot[key] = updated[key] ?? null;
            }
            rawValues[key] = entity[key] ?? null;
            updated[key] = value;
          }
        } else if (r.patch_mode === 'quarantine') {
          rawSnapshot.megaverse_leak_flag = updated.megaverse_leak_flag;
          rawValues.megaverse_leak_flag = entity.megaverse_leak_flag;
          updated.megaverse_leak_flag = 1;
          updated.quarantined = true;
        }
      } else {
        for (const key of Object.keys(patch)) {
          if (!FORBIDDEN_PATCH_KEYS.has(key)) {
            rawValues[key] = entity[key] ?? null;
          }
        }
      }

      diffs.push({
        slug: String(r.slug),
        issue_code: String(r.issue_code),
        title: String(r.issue_title),
        severity: String(r.issue_severity),
        category: String(r.issue_category),
        patch_mode: String(r.patch_mode),
        effective_edition: String(r.effective_edition),
        rationale: String(r.rationale),
        patch,
        raw_values: rawValues,
      });
    }

    // Apply patch against raw DB row first, then re-normalize aliases, then overlay any alias keys explicitly in patches.
    const mergedForNorm: Record<string, unknown> = { ...entity };
    if (applyOverlay) {
      for (const alias of [
        'alignment', 'sdc', 'ppe', 'isp', 'money', 'occ_skills', 'related_skills',
        'secondary_skills', 'bonuses', 'description', 'category', 'attributes', 'hp',
        'ar', 'natural_abilities', 'eligible_occs', 'damage', 'level', 'range_text',
        'duration_text', 'properties', 'deity_type', 'spheres', 'worshippers',
        'region', 'ruler', 'rule_domain', 'table_data', 'cost',
      ]) {
        if (!(alias in rawSnapshot)) {
          if (alias !== 'category' || (type !== 'occs' && type !== 'psionics' && type !== 'skills')) {
            if (alias !== 'alignment' || (type !== 'creatures' && type !== 'items' && type !== 'deities')) {
              if (alias !== 'sdc' || (type !== 'creatures' && type !== 'items' && type !== 'deities')) {
                if (alias !== 'ppe' || (type !== 'creatures' && type !== 'deities')) {
                  if (alias !== 'isp' || (type !== 'creatures' && type !== 'deities')) {
                    if (alias !== 'description' || (type !== 'spells' && type !== 'psionics' && type !== 'skills' && type !== 'items')) {
                      if (alias !== 'damage' || type !== 'items') {
                        delete mergedForNorm[alias];
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
      for (const d of diffs) {
        if (d.patch_mode === 'merge' || d.patch_mode === 'replace_field' || d.patch_mode === 'note_only') {
          Object.assign(mergedForNorm, d.patch);
        }
      }
      if (updated.quarantined) {
        mergedForNorm.megaverse_leak_flag = 1;
        mergedForNorm.quarantined = true;
      }
    }

    const finalEntity = applyOverlay ? normalizeEntityRow(type, mergedForNorm) : updated;
    if (applyOverlay) {
      for (const d of diffs) {
        if (d.patch_mode === 'merge' || d.patch_mode === 'replace_field' || d.patch_mode === 'note_only') {
          Object.assign(finalEntity, d.patch);
        }
      }
      if (updated.quarantined) {
        finalEntity.megaverse_leak_flag = 1;
        finalEntity.quarantined = true;
      }
    }
    finalEntity.is_rectified = applyOverlay && diffs.length > 0;
    finalEntity.rectifications = diffs;
    if (applyOverlay && Object.keys(rawSnapshot).length > 0) {
      finalEntity.raw_snapshot = rawSnapshot;
    }
    return finalEntity;
  }

  /** 8. Fast wiki network sync status (for live Obsidian-style graph polling). */
  getWikiStatus(): WikiNetworkStatus {
    if (!this.hasWikiTables()) {
      return {
        version_hash: '',
        node_count: 0,
        edge_count: 0,
        inconsistency_count: 0,
        pending_changes: 0,
        last_rebuilt_at: '',
      };
    }
    const snap = this.db
      .prepare(
        `SELECT version_hash, node_count, edge_count, inconsistency_count, last_rebuilt_at
         FROM wiki_graph_snapshots WHERE meta_key = 'current'`,
      )
      .get() as Record<string, unknown> | undefined;
    const pendingRow = this.db
      .prepare('SELECT COUNT(*) AS c FROM wiki_change_logs WHERE processed = 0')
      .get() as { c?: number } | undefined;
    return {
      version_hash: snap?.version_hash ? String(snap.version_hash) : '',
      node_count: Number(snap?.node_count ?? 0),
      edge_count: Number(snap?.edge_count ?? 0),
      inconsistency_count: Number(snap?.inconsistency_count ?? 0),
      pending_changes: Number(pendingRow?.c ?? 0),
      last_rebuilt_at: snap?.last_rebuilt_at ? String(snap.last_rebuilt_at) : '',
    };
  }

  /** 9. Query flagged wiki lore/data inconsistencies (for review queue). */
  getWikiInconsistencies(filters: WikiInconsistenciesQuery = {}): WikiInconsistencyRecord[] {
    if (!this.hasWikiTables()) return [];
    const whereParts: string[] = [];
    const params: string[] = [];

    const allowedKinds = new Set([
      'stat_contradiction',
      'duplicate_entity',
      'cross_type_collision',
      'dangling_reference',
      'alignment_conflict',
      'edition_drift',
      'megaverse_leak',
      'orphan_entity',
    ]);
    const allowedIncStatuses = new Set(['needs_review', 'confirmed_raw', 'linked_issue', 'resolved']);

    if (filters.severity && filters.severity.trim()) {
      const sev = filters.severity.trim().toLowerCase();
      if (!ALLOWED_ISSUE_SEVERITIES.has(sev)) {
        throw new StoreError(400, 'INVALID_SEVERITY', `Unsupported severity: ${sev}`);
      }
      whereParts.push('wi.severity = ?');
      params.push(sev);
    }
    if (filters.kind && filters.kind.trim()) {
      const k = filters.kind.trim().toLowerCase();
      if (!allowedKinds.has(k)) {
        throw new StoreError(400, 'INVALID_KIND', `Unsupported inconsistency kind: ${k}`);
      }
      whereParts.push('wi.kind = ?');
      params.push(k);
    }
    if (filters.status && filters.status.trim()) {
      const st = filters.status.trim().toLowerCase();
      if (!allowedIncStatuses.has(st)) {
        throw new StoreError(400, 'INVALID_STATUS', `Unsupported inconsistency status: ${st}`);
      }
      whereParts.push('wi.status = ?');
      params.push(st);
    }
    if (filters.q && filters.q.trim()) {
      const like = `%${filters.q.trim().slice(0, 120).replace(/[%_\\]/g, '\\$&')}%`;
      whereParts.push(
        "(wi.inconsistency_code LIKE ? ESCAPE '\\' OR wi.title LIKE ? ESCAPE '\\' OR wi.summary LIKE ? ESCAPE '\\' OR wi.entity_a_slug LIKE ? ESCAPE '\\')",
      );
      params.push(like, like, like, like);
    }

    const whereSql = whereParts.length > 0 ? `WHERE ${whereParts.join(' AND ')}` : '';
    const rows = this.db
      .prepare(
        `SELECT wi.inconsistency_code, wi.kind, wi.severity, wi.status, wi.title,
                wi.entity_a_type, wi.entity_a_slug, wi.entity_b_type, wi.entity_b_slug,
                wi.evidence_a_master_page, bp1.master_ref AS ev_a_ref, bp1.book_code AS ev_a_book,
                wi.evidence_b_master_page, bp2.master_ref AS ev_b_ref, bp2.book_code AS ev_b_book,
                wi.verbatim_a, wi.verbatim_b, wi.summary, wi.review_note, wi.related_issue_code
         FROM wiki_inconsistencies wi
         LEFT JOIN book_pages bp1 ON bp1.master_page = wi.evidence_a_master_page
         LEFT JOIN book_pages bp2 ON bp2.master_page = wi.evidence_b_master_page
         ${whereSql}
         ORDER BY wi.id ASC`,
      )
      .all(...params) as Array<Record<string, unknown>>;

    return rows.map((r) => ({
      inconsistency_code: String(r.inconsistency_code),
      kind: String(r.kind),
      severity: String(r.severity),
      status: String(r.status),
      title: String(r.title),
      entity_a_type: String(r.entity_a_type),
      entity_a_slug: String(r.entity_a_slug),
      entity_b_type: r.entity_b_type === null ? null : String(r.entity_b_type),
      entity_b_slug: r.entity_b_slug === null ? null : String(r.entity_b_slug),
      evidence_a_master_page: r.evidence_a_master_page === null ? null : Number(r.evidence_a_master_page),
      evidence_a_master_ref: r.ev_a_ref === null ? null : String(r.ev_a_ref),
      evidence_a_book_code: r.ev_a_book === null ? null : String(r.ev_a_book),
      evidence_b_master_page: r.evidence_b_master_page === null ? null : Number(r.evidence_b_master_page),
      evidence_b_master_ref: r.ev_b_ref === null ? null : String(r.ev_b_ref),
      evidence_b_book_code: r.ev_b_book === null ? null : String(r.ev_b_book),
      verbatim_a: r.verbatim_a === null ? null : String(r.verbatim_a),
      verbatim_b: r.verbatim_b === null ? null : String(r.verbatim_b),
      summary: String(r.summary),
      review_note: String(r.review_note),
      related_issue_code: r.related_issue_code === null ? null : String(r.related_issue_code),
    }));
  }

  /** 10. Full Wiki Network graph payload (nodes, edges, subject-groups, inconsistencies, status). */
  getWikiNetwork(): WikiNetworkPayload {
    const meta = this.getWikiStatus();
    if (!this.hasWikiTables()) {
      return { meta, subject_groups: [], nodes: [], edges: [], inconsistencies: [] };
    }

    const groupRows = this.db
      .prepare(
        `SELECT slug, name, description, color_hex, hub_entity_type, hub_entity_slug, sort_order
         FROM wiki_subject_groups ORDER BY sort_order ASC`,
      )
      .all() as Array<Record<string, unknown>>;
    const subject_groups: WikiSubjectGroupRecord[] = groupRows.map((r) => ({
      slug: String(r.slug),
      name: String(r.name),
      description: String(r.description),
      color_hex: String(r.color_hex),
      hub_entity_type: r.hub_entity_type === null ? null : String(r.hub_entity_type),
      hub_entity_slug: r.hub_entity_slug === null ? null : String(r.hub_entity_slug),
      sort_order: Number(r.sort_order ?? 0),
    }));

    const primaryGroup = new Map<string, { group: string; subcluster: string | null }>();
    const secondaryGroups = new Map<string, string[]>();
    const memRows = this.db
      .prepare('SELECT entity_type, entity_slug, group_slug, is_primary, subcluster FROM wiki_entity_groups')
      .all() as Array<Record<string, unknown>>;
    for (const r of memRows) {
      const k = `${String(r.entity_type)}:${String(r.entity_slug)}`;
      const gs = String(r.group_slug);
      if (Number(r.is_primary) === 1) {
        primaryGroup.set(k, { group: gs, subcluster: r.subcluster === null ? null : String(r.subcluster) });
      } else {
        const list = secondaryGroups.get(k) ?? [];
        list.push(gs);
        secondaryGroups.set(k, list);
      }
    }

    const firstLinkByNode = new Map<string, { target: string | null; relation: string | null; len: number; cycle: boolean }>();
    const flRows = this.db
      .prepare(
        'SELECT entity_type, entity_slug, first_target_type, first_target_slug, first_relation, path_length, cycle_detected FROM wiki_first_links',
      )
      .all() as Array<Record<string, unknown>>;
    for (const r of flRows) {
      const k = `${String(r.entity_type)}:${String(r.entity_slug)}`;
      const tgt =
        r.first_target_type && r.first_target_slug
          ? `${String(r.first_target_type)}:${String(r.first_target_slug)}`
          : null;
      firstLinkByNode.set(k, {
        target: tgt,
        relation: r.first_relation === null || r.first_relation === undefined ? null : String(r.first_relation),
        len: Number(r.path_length ?? 0),
        cycle: Number(r.cycle_detected ?? 0) === 1,
      });
    }

    const inconsistencies = this.getWikiInconsistencies();
    const incCount = new Map<string, number>();
    for (const inc of inconsistencies) {
      const ka = `${inc.entity_a_type}:${inc.entity_a_slug}`;
      incCount.set(ka, (incCount.get(ka) ?? 0) + 1);
      if (inc.entity_b_type && inc.entity_b_slug) {
        const kb = `${inc.entity_b_type}:${inc.entity_b_slug}`;
        incCount.set(kb, (incCount.get(kb) ?? 0) + 1);
      }
    }

    const nodeSet = new Set<string>();
    const rawNodes: Array<Omit<WikiGraphNodeRecord, 'degree' | 'in_degree' | 'out_degree'>> = [];
    for (const type of ENTITY_TYPES) {
      const cfg = ENTITY_CONFIGS[type];
      const rows = this.db
        .prepare(
          `SELECT e.slug, e.name, e.${cfg.categoryColumn} AS cat, e.master_page, e.megaverse_leak_flag,
                  bp.book_code, bp.master_ref, s.edition
           FROM ${cfg.table} e
           JOIN book_pages bp ON bp.master_page = e.master_page
           JOIN sources s ON s.book_code = bp.book_code
           ORDER BY e.id ASC`,
        )
        .all() as Array<Record<string, unknown>>;
      for (const r of rows) {
        const slug = String(r.slug);
        const id = `${type}:${slug}`;
        nodeSet.add(id);
        const pg = primaryGroup.get(id);
        const fl = firstLinkByNode.get(id);
        rawNodes.push({
          id,
          entity_type: type,
          slug,
          name: String(r.name),
          category: String(r.cat ?? 'other'),
          book_code: String(r.book_code),
          edition: String(r.edition),
          master_page: Number(r.master_page),
          master_ref: formatMasterId(Number(r.master_page), typeof r.master_ref === 'string' ? r.master_ref : null),
          megaverse_leak_flag: Number(r.megaverse_leak_flag ?? 0),
          group: pg?.group ?? 'core-mechanics',
          secondary_groups: secondaryGroups.get(id) ?? [],
          subcluster: pg?.subcluster ?? null,
          inconsistency_count: incCount.get(id) ?? 0,
          first_link: fl?.target ?? null,
          first_link_path_len: fl?.len ?? 0,
          first_link_cycle: fl?.cycle ?? false,
        });
      }
    }

    const edgeRows = this.db
      .prepare(
        `SELECT from_entity_type, from_entity_slug, to_entity_type, to_entity_slug,
                relation_type, evidence_master_page
         FROM entity_crossrefs
         WHERE from_entity_type != 'rules_issues' AND to_entity_type != 'rules_issues'
         ORDER BY id ASC`,
      )
      .all() as Array<Record<string, unknown>>;

    const inDeg = new Map<string, number>();
    const outDeg = new Map<string, number>();
    const edges: WikiGraphEdgeRecord[] = [];
    for (const r of edgeRows) {
      const source = `${String(r.from_entity_type)}:${String(r.from_entity_slug)}`;
      const target = `${String(r.to_entity_type)}:${String(r.to_entity_slug)}`;
      if (!nodeSet.has(source) || !nodeSet.has(target)) continue;
      const fl = firstLinkByNode.get(source);
      const rel = String(r.relation_type);
      edges.push({
        source,
        target,
        relation: rel,
        is_first_link: Boolean(fl && fl.target === target && (!fl.relation || fl.relation === rel)),
        evidence_master_page: r.evidence_master_page === null ? null : Number(r.evidence_master_page),
      });
      outDeg.set(source, (outDeg.get(source) ?? 0) + 1);
      inDeg.set(target, (inDeg.get(target) ?? 0) + 1);
    }

    const nodes: WikiGraphNodeRecord[] = rawNodes.map((n) => {
      const ind = inDeg.get(n.id) ?? 0;
      const outd = outDeg.get(n.id) ?? 0;
      return { ...n, degree: ind + outd, in_degree: ind, out_degree: outd };
    });

    return {
      meta: {
        ...meta,
        node_count: nodes.length,
        edge_count: edges.length,
        inconsistency_count: inconsistencies.length,
      },
      subject_groups,
      nodes,
      edges,
      inconsistencies,
    };
  }

  private hasWikiTables(): boolean {
    const row = this.db
      .prepare("SELECT 1 AS ok FROM sqlite_master WHERE type = 'table' AND name = 'wiki_subject_groups'")
      .get() as { ok?: number } | undefined;
    return row?.ok === 1;
  }

  private getEntityWikiGroups(type: EntityType, slug: string): EntityWikiGroupTag[] {
    if (!this.hasWikiTables()) return [];
    const rows = this.db
      .prepare(
        `SELECT g.slug, g.name, g.color_hex, eg.is_primary, eg.subcluster
         FROM wiki_entity_groups eg
         JOIN wiki_subject_groups g ON g.slug = eg.group_slug
         WHERE eg.entity_type = ? AND eg.entity_slug = ?
         ORDER BY eg.is_primary DESC, g.sort_order ASC`,
      )
      .all(type, slug) as Array<Record<string, unknown>>;
    return rows.map((r) => ({
      slug: String(r.slug),
      name: String(r.name),
      color_hex: String(r.color_hex),
      is_primary: Number(r.is_primary) === 1,
      subcluster: r.subcluster === null ? null : String(r.subcluster),
    }));
  }

  private getEntityFirstLink(type: EntityType, slug: string): WikiFirstLinkRecord | null {
    if (!this.hasWikiTables()) return null;
    const row = this.db
      .prepare(
        `SELECT first_target_type, first_target_slug, first_relation, matched_field, matched_term,
                path_json, path_length, terminal_type, terminal_slug, cycle_detected
         FROM wiki_first_links
         WHERE entity_type = ? AND entity_slug = ?`,
      )
      .get(type, slug) as Record<string, unknown> | undefined;
    if (!row) return null;
    let parsedPath: WikiFirstLinkStep[] = [];
    if (typeof row.path_json === 'string' && row.path_json.trim()) {
      try {
        const arr = JSON.parse(row.path_json);
        if (Array.isArray(arr)) parsedPath = arr as WikiFirstLinkStep[];
      } catch {
        parsedPath = [];
      }
    }
    return {
      target_type: row.first_target_type === null ? null : String(row.first_target_type),
      target_slug: row.first_target_slug === null ? null : String(row.first_target_slug),
      relation: row.first_relation === null ? null : String(row.first_relation),
      matched_field: row.matched_field === null ? null : String(row.matched_field),
      matched_term: row.matched_term === null ? null : String(row.matched_term),
      path: parsedPath,
      path_length: Number(row.path_length ?? 0),
      terminal_type: row.terminal_type === null ? null : String(row.terminal_type),
      terminal_slug: row.terminal_slug === null ? null : String(row.terminal_slug),
      cycle_detected: Number(row.cycle_detected ?? 0) === 1,
    };
  }

  private getEntityWikiInconsistencies(type: EntityType, slug: string): WikiInconsistencyRecord[] {
    if (!this.hasWikiTables()) return [];
    const rows = this.db
      .prepare(
        `SELECT wi.inconsistency_code, wi.kind, wi.severity, wi.status, wi.title,
                wi.entity_a_type, wi.entity_a_slug, wi.entity_b_type, wi.entity_b_slug,
                wi.evidence_a_master_page, bp1.master_ref AS ev_a_ref, bp1.book_code AS ev_a_book,
                wi.evidence_b_master_page, bp2.master_ref AS ev_b_ref, bp2.book_code AS ev_b_book,
                wi.verbatim_a, wi.verbatim_b, wi.summary, wi.review_note, wi.related_issue_code
         FROM wiki_inconsistencies wi
         LEFT JOIN book_pages bp1 ON bp1.master_page = wi.evidence_a_master_page
         LEFT JOIN book_pages bp2 ON bp2.master_page = wi.evidence_b_master_page
         WHERE (wi.entity_a_type = ? AND wi.entity_a_slug = ?)
            OR (wi.entity_b_type = ? AND wi.entity_b_slug = ?)
         ORDER BY wi.id ASC`,
      )
      .all(type, slug, type, slug) as Array<Record<string, unknown>>;
    return rows.map((r) => ({
      inconsistency_code: String(r.inconsistency_code),
      kind: String(r.kind),
      severity: String(r.severity),
      status: String(r.status),
      title: String(r.title),
      entity_a_type: String(r.entity_a_type),
      entity_a_slug: String(r.entity_a_slug),
      entity_b_type: r.entity_b_type === null ? null : String(r.entity_b_type),
      entity_b_slug: r.entity_b_slug === null ? null : String(r.entity_b_slug),
      evidence_a_master_page: r.evidence_a_master_page === null ? null : Number(r.evidence_a_master_page),
      evidence_a_master_ref: r.ev_a_ref === null ? null : String(r.ev_a_ref),
      evidence_a_book_code: r.ev_a_book === null ? null : String(r.ev_a_book),
      evidence_b_master_page: r.evidence_b_master_page === null ? null : Number(r.evidence_b_master_page),
      evidence_b_master_ref: r.ev_b_ref === null ? null : String(r.ev_b_ref),
      evidence_b_book_code: r.ev_b_book === null ? null : String(r.ev_b_book),
      verbatim_a: r.verbatim_a === null ? null : String(r.verbatim_a),
      verbatim_b: r.verbatim_b === null ? null : String(r.verbatim_b),
      summary: String(r.summary),
      review_note: String(r.review_note),
      related_issue_code: r.related_issue_code === null ? null : String(r.related_issue_code),
    }));
  }

  /** Query aggregated world regions & maps with optional USGS-style point/bbox/filter parameters. */
  getWorldAtlas(options: WorldMapsQueryOptions = {}): WorldAtlasPayload {
    const datum = {
      code: 'PCRS-1',
      name: 'Tristine Meridian & Parallel Grid',
      miles_per_degree: 60,
      quad_size_deg: 5,
      quad_size_mi: 300,
      world_bounds_mi: { min_x_mi: -1800, min_y_mi: -1800, max_x_mi: 1800, max_y_mi: 2400 },
      origin_note: "0°00'N, 0°00'E (0 mi E, 0 mi N) at the Lopan–Scarlet Sea Axis; 1 arcminute = 1 Palladium Mile.",
    };
    const hasMaps = Boolean(
      this.db.prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name='world_maps'").get(),
    );
    if (!hasMaps) {
      return {
        datum,
        summary: {
          regions_total: 0,
          maps_total: 0,
          books_with_maps: 0,
          location_links_total: 0,
          by_scale_tier: {},
          by_book: {},
        },
        regions: [],
        maps: [],
      };
    }

    const allowedTiers = new Set([
      'world',
      'regional',
      'local_area',
      'city_town',
      'dungeon_interior',
      'extradimensional',
    ]);
    if (options.scaleTier && !allowedTiers.has(options.scaleTier)) {
      throw new StoreError(400, 'INVALID_SCALE_TIER', `Invalid map scale_tier '${options.scaleTier}'.`);
    }
    const edition = normalizeEdition(options.edition);
    const bookCode = normalizeBookCode(options.book);

    const regionRows = this.db
      .prepare('SELECT * FROM world_regions ORDER BY sort_order ASC, name ASC')
      .all() as Array<Record<string, unknown>>;

    const regions: WorldRegionRecord[] = regionRows.map((r) => {
      let poly: Array<[number, number]> = [];
      if (typeof r.polygon_json === 'string') {
        try {
          const parsed = JSON.parse(r.polygon_json);
          if (Array.isArray(parsed)) poly = parsed as Array<[number, number]>;
        } catch {
          poly = [];
        }
      }
      return {
        slug: String(r.slug),
        name: String(r.name),
        region_kind: String(r.region_kind),
        parent_slug: r.parent_slug === null ? null : String(r.parent_slug),
        min_x_mi: Number(r.min_x_mi),
        min_y_mi: Number(r.min_y_mi),
        max_x_mi: Number(r.max_x_mi),
        max_y_mi: Number(r.max_y_mi),
        center_x_mi: Number(r.center_x_mi),
        center_y_mi: Number(r.center_y_mi),
        biome: String(r.biome),
        scale_note: r.scale_note === null ? null : String(r.scale_note),
        summary: String(r.summary),
        polygon: poly,
        color_hex: String(r.color_hex),
        sort_order: Number(r.sort_order),
      };
    });

    const whereParts: string[] = [];
    const params: Array<string | number> = [];

    const edPred = editionPredicate(edition, 'm');
    if (edPred.sql) {
      whereParts.push(edPred.sql);
      params.push(...edPred.params);
    }
    if (bookCode) {
      whereParts.push('m.book_code = ?');
      params.push(bookCode);
    }
    if (options.scaleTier) {
      whereParts.push('m.scale_tier = ?');
      params.push(options.scaleTier);
    }
    if (options.region && options.region.trim()) {
      whereParts.push('m.region_slug = ?');
      params.push(options.region.trim());
    }
    if (options.q && options.q.trim()) {
      const pat = `%${options.q.trim().slice(0, 120).replace(/[%_\\]/g, '\\$&')}%`;
      whereParts.push(
        "(m.title LIKE ? ESCAPE '\\' OR m.raw_excerpt LIKE ? ESCAPE '\\' OR r.name LIKE ? ESCAPE '\\' OR m.quad_code LIKE ? ESCAPE '\\')",
      );
      params.push(pat, pat, pat, pat);
    }

    const hasPoint = options.x !== undefined || options.y !== undefined;
    if (hasPoint) {
      if (options.x === undefined || options.y === undefined || !Number.isFinite(options.x) || !Number.isFinite(options.y)) {
        throw new StoreError(400, 'INVALID_COORDS', 'Point query requires finite numeric x and y coordinates.');
      }
      const tol = Math.max(0, Math.min(250, options.tol ?? 25));
      whereParts.push("m.scale_tier != 'extradimensional'");
      whereParts.push(
        `((? BETWEEN m.min_x_mi AND m.max_x_mi AND ? BETWEEN m.min_y_mi AND m.max_y_mi)
          OR (m.scale_tier IN ('dungeon_interior', 'city_town', 'local_area')
              AND ? BETWEEN (m.min_x_mi - ?) AND (m.max_x_mi + ?)
              AND ? BETWEEN (m.min_y_mi - ?) AND (m.max_y_mi + ?)))`,
      );
      params.push(options.x, options.y, options.x, tol, tol, options.y, tol, tol);
    }

    const hasBox =
      options.minX !== undefined ||
      options.minY !== undefined ||
      options.maxX !== undefined ||
      options.maxY !== undefined;
    if (hasBox) {
      if (
        options.minX === undefined ||
        options.minY === undefined ||
        options.maxX === undefined ||
        options.maxY === undefined ||
        !Number.isFinite(options.minX) ||
        !Number.isFinite(options.minY) ||
        !Number.isFinite(options.maxX) ||
        !Number.isFinite(options.maxY)
      ) {
        throw new StoreError(400, 'INVALID_BBOX', 'Area query requires finite min_x, min_y, max_x, and max_y.');
      }
      const x0 = Math.min(options.minX, options.maxX);
      const x1 = Math.max(options.minX, options.maxX);
      const y0 = Math.min(options.minY, options.maxY);
      const y1 = Math.max(options.minY, options.maxY);
      whereParts.push("m.scale_tier != 'extradimensional'");
      whereParts.push('m.min_x_mi <= ? AND m.max_x_mi >= ? AND m.min_y_mi <= ? AND m.max_y_mi >= ?');
      params.push(x1, x0, y1, y0);
    }

    const whereSql = whereParts.length > 0 ? `WHERE ${whereParts.join(' AND ')}` : '';
    const orderSql =
      hasPoint || hasBox
        ? `ORDER BY CASE m.scale_tier
             WHEN 'dungeon_interior' THEN 1
             WHEN 'city_town' THEN 2
             WHEN 'local_area' THEN 3
             WHEN 'regional' THEN 4
             WHEN 'world' THEN 5
             ELSE 6
           END ASC,
           ((m.max_x_mi - m.min_x_mi) * (m.max_y_mi - m.min_y_mi)) ASC,
           m.title ASC,
           m.slug ASC`
        : 'ORDER BY m.master_page ASC, m.slug ASC';
    const mapRows = this.db
      .prepare(
        `SELECT m.*, s.short_title AS book_short_title, s.title AS book_title, r.name AS region_name
         FROM world_maps m
         JOIN sources s ON s.book_code = m.book_code
         JOIN world_regions r ON r.slug = m.region_slug
         ${whereSql}
         ${orderSql}`,
      )
      .all(...params) as Array<Record<string, unknown>>;

    const linkRows = this.db
      .prepare(
        `SELECT wml.map_slug, wml.location_slug AS slug, wml.match_kind, l.name, l.location_type
         FROM world_map_locations wml
         JOIN locations l ON l.slug = wml.location_slug
         ORDER BY CASE wml.match_kind WHEN 'primary_subject' THEN 0 WHEN 'depicted' THEN 1 ELSE 2 END, l.name ASC`,
      )
      .all() as Array<Record<string, unknown>>;

    const linksByMap = new Map<string, WorldMapLocationLink[]>();
    for (const lr of linkRows) {
      const ms = String(lr.map_slug);
      const list = linksByMap.get(ms) ?? [];
      list.push({
        slug: String(lr.slug),
        name: String(lr.name),
        location_type: String(lr.location_type),
        match_kind: String(lr.match_kind),
      });
      linksByMap.set(ms, list);
    }

    const byTier: Record<string, number> = {};
    const byBook: Record<string, number> = {};
    let totalLinks = 0;

    const maps: WorldMapRecord[] = mapRows.map((m) => {
      const slug = String(m.slug);
      const tier = String(m.scale_tier);
      const bc = String(m.book_code);
      const locs = linksByMap.get(slug) ?? [];
      byTier[tier] = (byTier[tier] ?? 0) + 1;
      byBook[bc] = (byBook[bc] ?? 0) + 1;
      totalLinks += locs.length;
      return {
        id: Number(m.id),
        slug,
        title: String(m.title),
        book_code: bc,
        book_short_title: String(m.book_short_title),
        book_title: String(m.book_title),
        master_page: Number(m.master_page),
        master_ref: String(m.master_ref),
        src_pdf_page: Number(m.src_pdf_page),
        printed_page: m.printed_page === null ? null : Number(m.printed_page),
        edition: String(m.edition),
        scale_tier: tier,
        map_style: String(m.map_style),
        printed_scale_text: m.printed_scale_text === null ? null : String(m.printed_scale_text),
        is_color: Number(m.is_color) === 1,
        is_landscape: Number(m.is_landscape) === 1,
        region_slug: String(m.region_slug),
        region_name: String(m.region_name),
        min_x_mi: Number(m.min_x_mi),
        min_y_mi: Number(m.min_y_mi),
        max_x_mi: Number(m.max_x_mi),
        max_y_mi: Number(m.max_y_mi),
        center_x_mi: Number(m.center_x_mi),
        center_y_mi: Number(m.center_y_mi),
        coord_confidence: String(m.coord_confidence),
        quad_code: String(m.quad_code),
        notes: m.notes === null ? null : String(m.notes),
        raw_excerpt: String(m.raw_excerpt),
        locations: locs,
      };
    });

    return {
      datum,
      summary: {
        regions_total: regions.length,
        maps_total: maps.length,
        books_with_maps: Object.keys(byBook).length,
        location_links_total: totalLinks,
        by_scale_tier: byTier,
        by_book: byBook,
      },
      regions,
      maps,
    };
  }

  getWorldMapBySlug(slug: string): WorldMapRecord | null {
    const clean = slug.trim();
    if (!clean || clean.length > 160) {
      throw new StoreError(400, 'INVALID_SLUG', 'Invalid map slug.');
    }
    const hasMaps = Boolean(
      this.db.prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name='world_maps'").get(),
    );
    if (!hasMaps) return null;

    const m = this.db
      .prepare(
        `SELECT m.*, s.short_title AS book_short_title, s.title AS book_title, r.name AS region_name
         FROM world_maps m
         JOIN sources s ON s.book_code = m.book_code
         JOIN world_regions r ON r.slug = m.region_slug
         WHERE m.slug = ?`,
      )
      .get(clean) as Record<string, unknown> | undefined;
    if (!m) return null;

    const linkRows = this.db
      .prepare(
        `SELECT wml.location_slug AS slug, wml.match_kind, l.name, l.location_type
         FROM world_map_locations wml
         JOIN locations l ON l.slug = wml.location_slug
         WHERE wml.map_slug = ?
         ORDER BY CASE wml.match_kind WHEN 'primary_subject' THEN 0 WHEN 'depicted' THEN 1 ELSE 2 END, l.name ASC`,
      )
      .all(clean) as Array<Record<string, unknown>>;

    return {
      id: Number(m.id),
      slug: String(m.slug),
      title: String(m.title),
      book_code: String(m.book_code),
      book_short_title: String(m.book_short_title),
      book_title: String(m.book_title),
      master_page: Number(m.master_page),
      master_ref: String(m.master_ref),
      src_pdf_page: Number(m.src_pdf_page),
      printed_page: m.printed_page === null ? null : Number(m.printed_page),
      edition: String(m.edition),
      scale_tier: String(m.scale_tier),
      map_style: String(m.map_style),
      printed_scale_text: m.printed_scale_text === null ? null : String(m.printed_scale_text),
      is_color: Number(m.is_color) === 1,
      is_landscape: Number(m.is_landscape) === 1,
      region_slug: String(m.region_slug),
      region_name: String(m.region_name),
      min_x_mi: Number(m.min_x_mi),
      min_y_mi: Number(m.min_y_mi),
      max_x_mi: Number(m.max_x_mi),
      max_y_mi: Number(m.max_y_mi),
      center_x_mi: Number(m.center_x_mi),
      center_y_mi: Number(m.center_y_mi),
      coord_confidence: String(m.coord_confidence),
      quad_code: String(m.quad_code),
      notes: m.notes === null ? null : String(m.notes),
      raw_excerpt: String(m.raw_excerpt),
      locations: linkRows.map((lr) => ({
        slug: String(lr.slug),
        name: String(lr.name),
        location_type: String(lr.location_type),
        match_kind: String(lr.match_kind),
      })),
    };
  }

  private resolveTargetNames(targets: Array<{ type: string; slug: string }>): Map<string, string> {
    const map = new Map<string, string>();
    const byType = new Map<string, string[]>();
    for (const t of targets) {
      const list = byType.get(t.type) ?? [];
      list.push(t.slug);
      byType.set(t.type, list);
    }
    for (const [t, slugs] of byType.entries()) {
      const uniq = Array.from(new Set(slugs));
      if (uniq.length === 0) continue;
      const ph = uniq.map(() => '?').join(', ');
      if (t === 'rules_issues') {
        const rows = this.db
          .prepare(`SELECT issue_code, title FROM rules_issues WHERE issue_code IN (${ph})`)
          .all(...uniq) as Array<{ issue_code?: string; title?: string }>;
        for (const r of rows) {
          if (r.issue_code) map.set(`rules_issues:${r.issue_code}`, `${r.issue_code}: ${r.title ?? ''}`.trim());
        }
      } else if (Object.prototype.hasOwnProperty.call(ENTITY_CONFIGS, t)) {
        const cfg = ENTITY_CONFIGS[t as EntityType];
        const rows = this.db
          .prepare(`SELECT slug, name FROM ${cfg.table} WHERE slug IN (${ph})`)
          .all(...uniq) as Array<{ slug?: string; name?: string }>;
        for (const r of rows) {
          if (r.slug && r.name) map.set(`${t}:${r.slug}`, r.name);
        }
      }
    }
    return map;
  }

  private getEntityCrossrefs(
    type: EntityType,
    slug: string,
    firstLink?: WikiFirstLinkRecord | null,
  ): CrossReferenceRecord[] {
    const outRows = this.db
      .prepare(
        `SELECT from_entity_type, from_entity_slug, to_entity_type, to_entity_slug,
                relation_type, evidence_master_page, note
         FROM entity_crossrefs
         WHERE from_entity_type = ? AND from_entity_slug = ?
         ORDER BY id ASC`,
      )
      .all(type, slug) as Array<Record<string, unknown>>;

    const inRows = this.db
      .prepare(
        `SELECT from_entity_type, from_entity_slug, to_entity_type, to_entity_slug,
                relation_type, evidence_master_page, note
         FROM entity_crossrefs
         WHERE to_entity_type = ? AND to_entity_slug = ?
         ORDER BY id ASC`,
      )
      .all(type, slug) as Array<Record<string, unknown>>;

    const targetPairs: Array<{ type: string; slug: string }> = [
      ...outRows.map((r) => ({ type: String(r.to_entity_type), slug: String(r.to_entity_slug) })),
      ...inRows.map((r) => ({ type: String(r.from_entity_type), slug: String(r.from_entity_slug) })),
    ];
    const nameMap = this.resolveTargetNames(targetPairs);

    const refs: CrossReferenceRecord[] = [];
    for (const r of outRows) {
      const tt = String(r.to_entity_type);
      const ts = String(r.to_entity_slug);
      const rel = String(r.relation_type);
      refs.push({
        source_type: String(r.from_entity_type),
        source_slug: String(r.from_entity_slug),
        target_type: tt,
        target_slug: ts,
        target_name: nameMap.get(`${tt}:${ts}`) ?? ts,
        relation: rel,
        direction: 'outgoing',
        is_first_link: Boolean(
          firstLink &&
            firstLink.target_type === tt &&
            firstLink.target_slug === ts &&
            (!firstLink.relation || firstLink.relation === rel),
        ),
        evidence_master_page: r.evidence_master_page === null ? null : Number(r.evidence_master_page),
        note: r.note === null ? null : String(r.note),
      });
    }
    for (const r of inRows) {
      const tt = String(r.from_entity_type);
      const ts = String(r.from_entity_slug);
      refs.push({
        source_type: String(r.to_entity_type),
        source_slug: String(r.to_entity_slug),
        target_type: tt,
        target_slug: ts,
        target_name: nameMap.get(`${tt}:${ts}`) ?? ts,
        relation: String(r.relation_type),
        direction: 'incoming',
        is_first_link: false,
        evidence_master_page: r.evidence_master_page === null ? null : Number(r.evidence_master_page),
        note: r.note === null ? null : String(r.note),
      });
    }
    return refs;
  }
}
