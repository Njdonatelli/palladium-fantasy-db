export type EditionFilter = '2e' | '1e' | 'all';
export type EngineMode = 'raw' | 'rectified';

export type EntityType =
  | 'occs'
  | 'races'
  | 'creatures'
  | 'spells'
  | 'psionics'
  | 'skills'
  | 'items'
  | 'deities'
  | 'locations'
  | 'rules';

export type AppViewId =
  | 'dashboard'
  | EntityType
  | 'issues';

export interface SourceBook {
  id?: number;
  code: string;
  part?: string | null;
  title: string;
  short_title?: string | null;
  edition?: string | null;
  edition_code?: string | null;
  edition_label?: string | null;
  page_count?: number | null;
  divider_master_page?: number | null;
  content_start_master_page?: number | null;
  end_master_page?: number | null;
  text_coverage_pct?: number | null;
  notes?: string | null;
}

export interface BookPage {
  id?: number;
  book_code: string;
  book_title?: string | null;
  book_short_title?: string | null;
  edition?: string | null;
  master_page: number;
  master_id: string;
  src_pdf_page?: number | null;
  printed_page?: number | null;
  is_divider?: number | boolean;
  megaverse_leak_flag?: number | boolean;
  megaverse_terms?: string | null;
  text_content: string;
  prev_master_page?: number | null;
  next_master_page?: number | null;
}

export interface RectificationDiff {
  issue_code: string;
  title?: string;
  severity?: string;
  category?: string;
  rationale?: string;
  patch: Record<string, unknown>;
  raw_values?: Record<string, unknown>;
}

export interface CrossReference {
  source_type?: string;
  source_slug?: string;
  target_type: string;
  target_slug: string;
  target_name?: string;
  relation?: string;
}

export interface CompendiumEntity {
  id?: number;
  slug: string;
  name: string;
  book_code?: string | null;
  book_title?: string | null;
  edition?: string | null;
  src_pdf_page?: number | null;
  printed_page?: number | null;
  master_page?: number | null;
  master_id?: string | null;
  megaverse_leak_flag?: number | boolean;
  raw_excerpt?: string | null;
  description?: string | null;
  // Common domain fields across all 10 tables
  category?: string | null;
  subcategory?: string | null;
  tradition?: string | null;
  magic_type?: string | null;
  level?: number | string | null;
  ppe_cost?: string | number | null;
  isp_cost?: string | number | null;
  range_text?: string | null;
  duration_text?: string | null;
  saving_throw?: string | null;
  damage?: string | null;
  base_pct?: number | string | null;
  per_level_pct?: number | string | null;
  alignment?: string | null;
  attributes?: string | Record<string, unknown> | null;
  attribute_requirements?: string | null;
  hp?: string | number | null;
  sdc?: string | number | null;
  ar?: string | number | null;
  ppe?: string | number | null;
  isp?: string | number | null;
  horror_factor?: string | number | null;
  attacks_per_melee?: string | number | null;
  bonuses?: string | null;
  natural_abilities?: string | null;
  occ_skills?: string | null;
  related_skills?: string | null;
  secondary_skills?: string | null;
  starting_equipment?: string | null;
  money?: string | null;
  eligible_occs?: string | null;
  lifespan?: string | null;
  habitat?: string | null;
  item_type?: string | null;
  cost_gold?: string | number | null;
  weight?: string | null;
  properties?: string | null;
  pantheon?: string | null;
  deity_type?: string | null;
  spheres?: string | null;
  worshippers?: string | null;
  region?: string | null;
  location_type?: string | null;
  population?: string | null;
  ruler?: string | null;
  rule_domain?: string | null;
  summary?: string | null;
  table_data?: string | Record<string, unknown> | null;
  // Overlay metadata returned by CompendiumStore
  is_rectified?: boolean;
  rectifications?: RectificationDiff[];
  raw_snapshot?: Record<string, unknown>;
  crossrefs?: CrossReference[];
  [key: string]: unknown;
}

export interface RulesIssue {
  id?: number;
  issue_code: string;
  title: string;
  category: string;
  severity: 'critical' | 'major' | 'minor' | 'quarantine' | string;
  status?: string;
  edition_scope?: string | null;
  summary: string;
  verbatim_quote_a?: string | null;
  quote_a_master_id?: string | null;
  quote_a_book_code?: string | null;
  verbatim_quote_b?: string | null;
  quote_b_master_id?: string | null;
  quote_b_book_code?: string | null;
  affected_entities?: string | string[] | null;
  rectification_rationale?: string | null;
  rectified_patch_json?: string | Record<string, unknown> | null;
  rectifications?: Array<{
    entity_type?: string;
    entity_slug?: string;
    field_name?: string;
    raw_value?: unknown;
    rectified_value?: unknown;
    patch_json?: string | Record<string, unknown>;
    rationale?: string;
  }>;
  [key: string]: unknown;
}

export interface SearchHit {
  kind: 'entity' | 'page';
  entity_type?: EntityType;
  slug?: string;
  name: string;
  book_code?: string | null;
  edition?: string | null;
  master_id?: string | null;
  master_page?: number | null;
  snippet?: string | null;
  megaverse_leak_flag?: number | boolean;
}

export interface VisualPageRecord {
  master_page: number;
  master_ref: string;
  book_code: string;
  book_title: string;
  edition: string;
  src_pdf_page: number;
  printed_page: number | null;
  visual_type: string;
  caption: string;
  is_color: boolean;
  is_landscape: boolean;
  ink_ratio: number;
  color_ratio: number;
  heavy_art_blocks: number;
  word_count: number;
  char_count: number;
}

export interface VisualPagesCatalog {
  scanned_books: number;
  scanned_pages: number;
  visual_pages_total: number;
  by_type: Record<string, number>;
  per_book: Array<{
    book_code: string;
    short_title: string;
    edition: string;
    page_count: number;
    visual_total: number;
    by_type: Record<string, number>;
  }>;
  pages: VisualPageRecord[];
}

export interface DashboardStats {
  sources: number;
  book_pages: number;
  toc_entries: number;
  megaverse_leaks: number;
  rules_issues: number;
  rectifications: number;
  visual_pages?: number;
  counts: Record<EntityType, number>;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
  facets?: Record<string, string[]>;
}
