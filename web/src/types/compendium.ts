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
  | 'issues'
  | 'network'
  | 'atlas';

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
  direction?: 'outgoing' | 'incoming';
  is_first_link?: boolean;
  evidence_master_page?: number | null;
  note?: string | null;
}

export interface WikiSubjectGroup {
  slug: string;
  name: string;
  description: string;
  color_hex: string;
  hub_entity_type: string | null;
  hub_entity_slug: string | null;
  sort_order: number;
}

export interface EntityWikiGroupTag {
  slug: string;
  name: string;
  color_hex: string;
  is_primary: boolean;
  subcluster?: string | null;
}

export interface WikiFirstLinkStep {
  type: EntityType | string;
  slug: string;
  name: string;
  group: string;
  relation?: string;
}

export interface WikiFirstLinkInfo {
  target_type: string | null;
  target_slug: string | null;
  relation: string | null;
  matched_field?: string | null;
  matched_term?: string | null;
  path: WikiFirstLinkStep[];
  path_length: number;
  terminal_type: string | null;
  terminal_slug: string | null;
  cycle_detected: boolean;
}

export interface WikiInconsistency {
  inconsistency_code: string;
  kind: string;
  severity: 'critical' | 'high' | 'medium' | 'low' | string;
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

export interface WikiGraphNode {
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

export interface WikiGraphEdge {
  source: string;
  target: string;
  relation: string;
  is_first_link: boolean;
  evidence_master_page?: number | null;
}

export interface WikiNetworkPayload {
  meta: WikiNetworkStatus;
  subject_groups: WikiSubjectGroup[];
  nodes: WikiGraphNode[];
  edges: WikiGraphEdge[];
  inconsistencies: WikiInconsistency[];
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
  wiki_groups?: EntityWikiGroupTag[];
  first_link?: WikiFirstLinkInfo | null;
  wiki_inconsistencies?: WikiInconsistency[];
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
  /** How the footprint size was derived: measured from the printed scale bar, or estimated. */
  footprint_source?: 'printed_scale' | 'tier_estimate' | 'legacy';
  labels?: MapPlateLabel[];
  quad_code: string;
  notes: string | null;
  raw_excerpt: string;
  locations: WorldMapLocationLink[];
}

export interface WorldBasemapMeta {
  id: string;
  label: string;
  book_code: string;
  src_pdf_page: number;
  width: number;
  height: number;
  bounds: {
    min_x_mi: number;
    max_x_mi: number;
    min_y_mi: number;
    max_y_mi: number;
  };
  attribution: string;
  /** Tile pyramid for deep zoom; z=0 is the coarsest level. */
  pyramid?: {
    tile: number;
    levels: Array<{ z: number; width: number; height: number; cols: number; rows: number }>;
  };
}

export type MapImageSize = 'thumb' | 'mid' | 'full';

/** A numbered key label printed on a map plate, positioned in plate-relative 0..1 coordinates. */
export interface MapPlateLabel {
  n: number;
  x: number;
  y: number;
  name: string | null;
  entity_type: string | null;
  entity_slug: string | null;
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
  map_images?: {
    available: boolean;
    count: number;
    basemaps: WorldBasemapMeta[];
  };
}

export interface DashboardStats {
  sources: number;
  book_pages: number;
  toc_entries: number;
  megaverse_leaks: number;
  rules_issues: number;
  rectifications: number;
  visual_pages?: number;
  world_maps?: number;
  wiki_links?: number;
  wiki_inconsistencies?: number;
  wiki_version?: string;
  counts: Record<EntityType, number>;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
  facets?: Record<string, string[]>;
}

/** A verbatim wiki article cut from the entity's own section of its sourcebook (etl/16). */
export type WikiArticleBlock =
  | { t: 'h'; text: string }
  | { t: 'p'; text: string }
  | { t: 'kv'; k: string; v: string }
  | { t: 'ol'; items: Array<{ n: number; text: string }> };

export interface WikiArticle {
  lead: string;
  facts: Array<[string, string]>;
  blocks: WikiArticleBlock[];
  start_page: number;
  end_page: number;
  /** heading/inline: section starts at the entity's own heading; mention: anchored on the first mention. */
  confidence: 'heading' | 'inline' | 'mention';
  maps: Array<{ slug: string; role: string }>;
  chars: number;
}
