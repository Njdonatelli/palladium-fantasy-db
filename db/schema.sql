-- Palladium Fantasy RPG Compendium Database Schema
-- SQLite 3.50+ | 3NF / BCNF Normalized | Strict Provenance & Zero-Hallucination Design
-- Source of truth: 23 Palladium Fantasy RPG PDFs (4,426 master pages M-0035..M-4460)

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

-- ============================================================================
-- LAYER 1: CORE PROVENANCE & COMPENDIUM INDEX
-- ============================================================================

CREATE TABLE sources (
    book_code TEXT PRIMARY KEY,
    part TEXT NOT NULL,
    title TEXT NOT NULL,
    short_title TEXT NOT NULL,
    edition TEXT NOT NULL,
    edition_label TEXT NOT NULL,
    filename TEXT NOT NULL UNIQUE,
    notes TEXT,
    page_count INTEGER NOT NULL,
    page_offset INTEGER NOT NULL,
    text_coverage_pct REAL NOT NULL,
    divider_master_page INTEGER NOT NULL UNIQUE,
    content_start_master_page INTEGER NOT NULL UNIQUE,
    end_master_page INTEGER NOT NULL UNIQUE,
    is_core INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (book_code GLOB 'B[0-9][0-9]'),
    CHECK (edition IN ('2e', '1e', '1e_revised')),
    CHECK (page_count > 0),
    CHECK (page_offset >= 0),
    CHECK (text_coverage_pct >= 0.0 AND text_coverage_pct <= 100.0),
    CHECK (divider_master_page >= 1),
    CHECK (content_start_master_page > divider_master_page),
    CHECK (end_master_page >= content_start_master_page),
    CHECK (is_core IN (0, 1))
);

CREATE TABLE book_pages (
    master_page INTEGER PRIMARY KEY,
    master_ref TEXT NOT NULL UNIQUE,
    book_code TEXT NOT NULL,
    src_pdf_page INTEGER,
    printed_page INTEGER,
    is_divider INTEGER NOT NULL DEFAULT 0,
    char_count INTEGER NOT NULL DEFAULT 0,
    raw_text TEXT NOT NULL DEFAULT '',
    megaverse_leak_flag INTEGER NOT NULL DEFAULT 0,
    megaverse_leak_terms TEXT,
    legacy_raw_text TEXT,
    reocr_text TEXT,
    reocr_engine TEXT,
    reocr_confidence REAL,
    reocr_updated_at TEXT,
    FOREIGN KEY (book_code) REFERENCES sources(book_code) ON DELETE RESTRICT,
    UNIQUE (book_code, src_pdf_page),
    CHECK (master_page >= 1),
    CHECK (master_ref GLOB 'M-[0-9][0-9][0-9][0-9]'),
    CHECK (is_divider IN (0, 1)),
    CHECK ((is_divider = 1 AND src_pdf_page IS NULL) OR (is_divider = 0 AND src_pdf_page >= 1)),
    CHECK (printed_page IS NULL OR printed_page >= 1),
    CHECK (char_count >= 0),
    CHECK (megaverse_leak_flag IN (0, 1))
);

CREATE TABLE toc_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_code TEXT NOT NULL,
    master_page INTEGER NOT NULL,
    title TEXT NOT NULL,
    level INTEGER NOT NULL,
    src_pdf_page INTEGER NOT NULL,
    printed_page INTEGER,
    sort_order INTEGER NOT NULL,
    FOREIGN KEY (book_code) REFERENCES sources(book_code) ON DELETE CASCADE,
    FOREIGN KEY (master_page) REFERENCES book_pages(master_page) ON DELETE CASCADE,
    UNIQUE (book_code, sort_order),
    CHECK (level BETWEEN 1 AND 4),
    CHECK (src_pdf_page >= 1),
    CHECK (printed_page IS NULL OR printed_page >= 1),
    CHECK (sort_order >= 0)
);

CREATE TABLE schema_migrations (
    version TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- LAYER 2: PALLADIUM FANTASY DOMAIN ENTITIES (BCNF ANCHORED TO book_pages)
-- ============================================================================

CREATE TABLE occs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    alignment_restriction TEXT,
    attribute_requirements TEXT,
    racial_restrictions TEXT,
    base_sdc TEXT,
    base_ppe TEXT,
    base_isp TEXT,
    hand_to_hand TEXT,
    occ_skills_json TEXT,
    occ_related_skills_note TEXT,
    secondary_skills_note TEXT,
    special_abilities_json TEXT,
    starting_equipment TEXT,
    starting_money TEXT,
    xp_table_ref TEXT,
    is_npc_only INTEGER NOT NULL DEFAULT 0,
    summary TEXT,
    master_page INTEGER NOT NULL,
    master_page_end INTEGER,
    raw_excerpt TEXT NOT NULL,
    megaverse_leak_flag INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (master_page) REFERENCES book_pages(master_page) ON DELETE RESTRICT,
    FOREIGN KEY (master_page_end) REFERENCES book_pages(master_page) ON DELETE SET NULL,
    CHECK (category IN ('men_of_arms', 'men_of_magic', 'clergy', 'psychic', 'optional', 'npc_villain', 'other')),
    CHECK (is_npc_only IN (0, 1)),
    CHECK (master_page_end IS NULL OR master_page_end >= master_page),
    CHECK (megaverse_leak_flag IN (0, 1))
);

CREATE TABLE races (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    race_type TEXT NOT NULL,
    alignment_tendency TEXT,
    attributes_json TEXT,
    hit_points_formula TEXT,
    sdc_formula TEXT,
    ppe_formula TEXT,
    isp_formula TEXT,
    natural_ar INTEGER,
    horror_factor INTEGER,
    size_height TEXT,
    weight TEXT,
    lifespan TEXT,
    disposition TEXT,
    natural_abilities_json TEXT,
    allowed_occs_note TEXT,
    summary TEXT,
    master_page INTEGER NOT NULL,
    master_page_end INTEGER,
    raw_excerpt TEXT NOT NULL,
    megaverse_leak_flag INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (master_page) REFERENCES book_pages(master_page) ON DELETE RESTRICT,
    FOREIGN KEY (master_page_end) REFERENCES book_pages(master_page) ON DELETE SET NULL,
    CHECK (race_type IN ('core_pc', 'optional_pc', 'rcc', 'monster_race', 'fae', 'other')),
    CHECK (natural_ar IS NULL OR natural_ar BETWEEN 0 AND 20),
    CHECK (horror_factor IS NULL OR horror_factor BETWEEN 1 AND 30),
    CHECK (master_page_end IS NULL OR master_page_end >= master_page),
    CHECK (megaverse_leak_flag IN (0, 1))
);

CREATE TABLE creatures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    creature_type TEXT NOT NULL,
    alignment TEXT,
    attributes_json TEXT,
    hit_points TEXT,
    sdc TEXT,
    natural_ar TEXT,
    ppe TEXT,
    isp TEXT,
    horror_factor TEXT,
    attacks_per_melee TEXT,
    damage_summary TEXT,
    bonuses_summary TEXT,
    magic_psionics_summary TEXT,
    habitat TEXT,
    size_length TEXT,
    vulnerabilities TEXT,
    summary TEXT,
    master_page INTEGER NOT NULL,
    master_page_end INTEGER,
    raw_excerpt TEXT NOT NULL,
    megaverse_leak_flag INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (master_page) REFERENCES book_pages(master_page) ON DELETE RESTRICT,
    FOREIGN KEY (master_page_end) REFERENCES book_pages(master_page) ON DELETE SET NULL,
    CHECK (creature_type IN ('monster', 'animal', 'dragon', 'demon', 'deevil', 'faerie', 'undead', 'alien_intelligence', 'elemental', 'construct', 'other')),
    CHECK (master_page_end IS NULL OR master_page_end >= master_page),
    CHECK (megaverse_leak_flag IN (0, 1))
);

CREATE TABLE spells (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    tradition TEXT NOT NULL,
    spell_level INTEGER,
    ppe_cost TEXT,
    ppe_cost_min INTEGER,
    spell_range TEXT,
    duration TEXT,
    saving_throw TEXT,
    casting_time TEXT,
    damage_effect TEXT,
    limitations TEXT,
    description TEXT,
    master_page INTEGER NOT NULL,
    master_page_end INTEGER,
    raw_excerpt TEXT NOT NULL,
    megaverse_leak_flag INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (master_page) REFERENCES book_pages(master_page) ON DELETE RESTRICT,
    FOREIGN KEY (master_page_end) REFERENCES book_pages(master_page) ON DELETE SET NULL,
    CHECK (tradition IN ('invocation', 'elemental_air', 'elemental_earth', 'elemental_fire', 'elemental_water', 'warlock', 'diabolist_ward', 'summoner_circle', 'priest', 'necromancy', 'crystal', 'blood', 'faerie', 'rune', 'witchery', 'alchemy', 'other')),
    CHECK (spell_level IS NULL OR spell_level BETWEEN 0 AND 20),
    CHECK (ppe_cost_min IS NULL OR ppe_cost_min >= 0),
    CHECK (master_page_end IS NULL OR master_page_end >= master_page),
    CHECK (megaverse_leak_flag IN (0, 1))
);

CREATE TABLE psionics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    isp_cost TEXT,
    isp_cost_min INTEGER,
    power_range TEXT,
    duration TEXT,
    saving_throw TEXT,
    length_of_trance TEXT,
    base_chance_of_success TEXT,
    description TEXT,
    master_page INTEGER NOT NULL,
    master_page_end INTEGER,
    raw_excerpt TEXT NOT NULL,
    megaverse_leak_flag INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (master_page) REFERENCES book_pages(master_page) ON DELETE RESTRICT,
    FOREIGN KEY (master_page_end) REFERENCES book_pages(master_page) ON DELETE SET NULL,
    CHECK (category IN ('healing', 'physical', 'sensitive', 'super', 'other')),
    CHECK (isp_cost_min IS NULL OR isp_cost_min >= 0),
    CHECK (master_page_end IS NULL OR master_page_end >= master_page),
    CHECK (megaverse_leak_flag IN (0, 1))
);

CREATE TABLE skills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    base_pct INTEGER,
    per_level_pct INTEGER,
    max_pct_note TEXT,
    is_wp INTEGER NOT NULL DEFAULT 0,
    prerequisites TEXT,
    attribute_bonuses TEXT,
    description TEXT,
    master_page INTEGER NOT NULL,
    master_page_end INTEGER,
    raw_excerpt TEXT NOT NULL,
    megaverse_leak_flag INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (master_page) REFERENCES book_pages(master_page) ON DELETE RESTRICT,
    FOREIGN KEY (master_page_end) REFERENCES book_pages(master_page) ON DELETE SET NULL,
    CHECK (category IN ('communications', 'domestic', 'espionage', 'horsemanship', 'medical', 'military', 'physical', 'rogue', 'scholar_noble', 'science', 'technical', 'wilderness', 'weapon_proficiency', 'hand_to_hand', 'other')),
    CHECK (base_pct IS NULL OR base_pct BETWEEN 0 AND 100),
    CHECK (per_level_pct IS NULL OR per_level_pct BETWEEN 0 AND 50),
    CHECK (is_wp IN (0, 1)),
    CHECK (master_page_end IS NULL OR master_page_end >= master_page),
    CHECK (megaverse_leak_flag IN (0, 1))
);

CREATE TABLE items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    item_type TEXT NOT NULL,
    subtype TEXT,
    damage TEXT,
    armor_rating INTEGER,
    sdc TEXT,
    weight TEXT,
    item_range TEXT,
    cost_text TEXT,
    cost_gold REAL,
    alignment TEXT,
    powers_properties TEXT,
    description TEXT,
    master_page INTEGER NOT NULL,
    master_page_end INTEGER,
    raw_excerpt TEXT NOT NULL,
    megaverse_leak_flag INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (master_page) REFERENCES book_pages(master_page) ON DELETE RESTRICT,
    FOREIGN KEY (master_page_end) REFERENCES book_pages(master_page) ON DELETE SET NULL,
    CHECK (item_type IN ('weapon', 'armor', 'shield', 'gear', 'herb_poison', 'crystal_item', 'rune_weapon', 'magic_item', 'potion', 'vehicle_ship', 'other')),
    CHECK (armor_rating IS NULL OR armor_rating BETWEEN 0 AND 25),
    CHECK (cost_gold IS NULL OR cost_gold >= 0),
    CHECK (master_page_end IS NULL OR master_page_end >= master_page),
    CHECK (megaverse_leak_flag IN (0, 1))
);

CREATE TABLE deities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    pantheon TEXT NOT NULL,
    deity_rank TEXT NOT NULL,
    alignment TEXT,
    domains TEXT,
    attributes_json TEXT,
    hit_points TEXT,
    sdc TEXT,
    natural_ar TEXT,
    ppe TEXT,
    isp TEXT,
    horror_factor TEXT,
    holy_symbols TEXT,
    priest_powers TEXT,
    summary TEXT,
    master_page INTEGER NOT NULL,
    master_page_end INTEGER,
    raw_excerpt TEXT NOT NULL,
    megaverse_leak_flag INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (master_page) REFERENCES book_pages(master_page) ON DELETE RESTRICT,
    FOREIGN KEY (master_page_end) REFERENCES book_pages(master_page) ON DELETE SET NULL,
    CHECK (deity_rank IN ('greater_god', 'lesser_god', 'demigod', 'old_one', 'demon_lord', 'deevil_lord', 'elemental_lord', 'spirit_totem', 'other')),
    CHECK (master_page_end IS NULL OR master_page_end >= master_page),
    CHECK (megaverse_leak_flag IN (0, 1))
);

CREATE TABLE locations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    location_type TEXT NOT NULL,
    parent_region TEXT,
    population TEXT,
    government_ruler TEXT,
    alignment_tendency TEXT,
    major_races TEXT,
    economy_trade TEXT,
    military_notes TEXT,
    summary TEXT,
    master_page INTEGER NOT NULL,
    master_page_end INTEGER,
    raw_excerpt TEXT NOT NULL,
    megaverse_leak_flag INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (master_page) REFERENCES book_pages(master_page) ON DELETE RESTRICT,
    FOREIGN KEY (master_page_end) REFERENCES book_pages(master_page) ON DELETE SET NULL,
    CHECK (location_type IN ('continent', 'region', 'kingdom_empire', 'city', 'town_village', 'fort_castle', 'ruin_dungeon', 'island', 'landmark', 'plane_dimension', 'other')),
    CHECK (master_page_end IS NULL OR master_page_end >= master_page),
    CHECK (megaverse_leak_flag IN (0, 1))
);

CREATE TABLE rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    rule_category TEXT NOT NULL,
    summary TEXT,
    mechanics_json TEXT,
    body_text TEXT,
    master_page INTEGER NOT NULL,
    master_page_end INTEGER,
    raw_excerpt TEXT NOT NULL,
    megaverse_leak_flag INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (master_page) REFERENCES book_pages(master_page) ON DELETE RESTRICT,
    FOREIGN KEY (master_page_end) REFERENCES book_pages(master_page) ON DELETE SET NULL,
    CHECK (rule_category IN ('attributes', 'combat', 'armor_damage', 'saving_throws', 'magic', 'psionics', 'skills', 'experience', 'alignment', 'movement_env', 'equipment_economy', 'gm_guidance', 'other')),
    CHECK (master_page_end IS NULL OR master_page_end >= master_page),
    CHECK (megaverse_leak_flag IN (0, 1))
);

-- ============================================================================
-- LAYER 3: RULES INCONSISTENCY AUDIT, RECTIFICATIONS & CROSS-REFERENCES
-- ============================================================================

CREATE TABLE rules_issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    issue_code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    affected_entity_type TEXT,
    affected_entity_slug TEXT,
    primary_master_page INTEGER NOT NULL,
    secondary_master_page INTEGER,
    raw_quote_primary TEXT NOT NULL,
    raw_quote_secondary TEXT,
    analysis TEXT NOT NULL,
    recommended_ruling TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (primary_master_page) REFERENCES book_pages(master_page) ON DELETE RESTRICT,
    FOREIGN KEY (secondary_master_page) REFERENCES book_pages(master_page) ON DELETE SET NULL,
    CHECK (issue_code GLOB 'PF-ISS-[0-9][0-9][0-9]*'),
    CHECK (category IN ('edition_drift', 'combat_ar_action', 'magic_ppe_saves', 'skill_caps', 'race_occ_eligibility', 'megaverse_leak', 'source_anomaly', 'stat_contradiction', 'other')),
    CHECK (severity IN ('critical', 'high', 'medium', 'low')),
    CHECK (status IN ('open', 'rectified', 'documented_raw', 'quarantined')),
    CHECK (affected_entity_type IS NULL OR affected_entity_type IN ('occs', 'races', 'creatures', 'spells', 'psionics', 'skills', 'items', 'deities', 'locations', 'rules', 'book_pages', 'sources'))
);

CREATE TABLE rectifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    issue_id INTEGER NOT NULL,
    target_table TEXT NOT NULL,
    target_slug TEXT NOT NULL,
    patch_mode TEXT NOT NULL DEFAULT 'merge',
    rectified_patch_json TEXT NOT NULL,
    rationale TEXT NOT NULL,
    effective_edition TEXT NOT NULL DEFAULT '2e',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (issue_id) REFERENCES rules_issues(id) ON DELETE CASCADE,
    CHECK (target_table IN ('occs', 'races', 'creatures', 'spells', 'psionics', 'skills', 'items', 'deities', 'locations', 'rules', 'book_pages')),
    CHECK (patch_mode IN ('merge', 'replace_field', 'quarantine', 'note_only')),
    CHECK (effective_edition IN ('2e', '1e', 'all')),
    CHECK (is_active IN (0, 1))
);

CREATE TABLE entity_crossrefs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_entity_type TEXT NOT NULL,
    from_entity_slug TEXT NOT NULL,
    to_entity_type TEXT NOT NULL,
    to_entity_slug TEXT NOT NULL,
    relation_type TEXT NOT NULL,
    evidence_master_page INTEGER,
    note TEXT,
    FOREIGN KEY (evidence_master_page) REFERENCES book_pages(master_page) ON DELETE SET NULL,
    UNIQUE (from_entity_type, from_entity_slug, to_entity_type, to_entity_slug, relation_type),
    CHECK (from_entity_type IN ('occs', 'races', 'creatures', 'spells', 'psionics', 'skills', 'items', 'deities', 'locations', 'rules', 'rules_issues')),
    CHECK (to_entity_type IN ('occs', 'races', 'creatures', 'spells', 'psionics', 'skills', 'items', 'deities', 'locations', 'rules', 'rules_issues')),
    CHECK (relation_type IN ('edition_counterpart', 'grants_skill', 'grants_spell', 'grants_psionic', 'allowed_race', 'inhabits', 'worships', 'wields', 'references', 'contradicts', 'supersedes'))
);

-- ============================================================================
-- FULL-TEXT SEARCH (FTS5) VIRTUAL TABLES & SYNC TRIGGERS
-- ============================================================================

CREATE VIRTUAL TABLE book_pages_fts USING fts5(
    master_ref,
    book_code,
    raw_text,
    content='book_pages',
    content_rowid='master_page',
    tokenize='porter unicode61'
);

CREATE TRIGGER trg_book_pages_ai AFTER INSERT ON book_pages BEGIN
    INSERT INTO book_pages_fts(rowid, master_ref, book_code, raw_text)
    VALUES (new.master_page, new.master_ref, new.book_code, new.raw_text);
END;

CREATE TRIGGER trg_book_pages_ad AFTER DELETE ON book_pages BEGIN
    INSERT INTO book_pages_fts(book_pages_fts, rowid, master_ref, book_code, raw_text)
    VALUES ('delete', old.master_page, old.master_ref, old.book_code, old.raw_text);
END;

CREATE TRIGGER trg_book_pages_au AFTER UPDATE ON book_pages BEGIN
    INSERT INTO book_pages_fts(book_pages_fts, rowid, master_ref, book_code, raw_text)
    VALUES ('delete', old.master_page, old.master_ref, old.book_code, old.raw_text);
    INSERT INTO book_pages_fts(rowid, master_ref, book_code, raw_text)
    VALUES (new.master_page, new.master_ref, new.book_code, new.raw_text);
END;

CREATE VIRTUAL TABLE entities_fts USING fts5(
    entity_type UNINDEXED,
    entity_slug UNINDEXED,
    book_code UNINDEXED,
    edition UNINDEXED,
    master_page UNINDEXED,
    name,
    category,
    summary,
    raw_excerpt,
    tokenize='porter unicode61'
);

-- ============================================================================
-- COMPOSITE & FOREIGN-KEY INDEXES (OPTIMIZED VIA index_optimizer.py)
-- ============================================================================

CREATE INDEX idx_sources_edition_divider ON sources (edition, divider_master_page);
CREATE INDEX idx_book_pages_book_printed_mp ON book_pages (book_code, printed_page, master_page);
CREATE INDEX idx_book_pages_leak_book_mp ON book_pages (megaverse_leak_flag, book_code, master_page);
CREATE INDEX idx_toc_entries_book_level_sort ON toc_entries (book_code, level, sort_order);
CREATE INDEX idx_toc_entries_master_page ON toc_entries (master_page);

CREATE INDEX idx_occs_master_page ON occs (master_page);
CREATE INDEX idx_occs_master_page_end ON occs (master_page_end);
CREATE INDEX idx_occs_cat_npc_leak_name ON occs (category, is_npc_only, megaverse_leak_flag, name);

CREATE INDEX idx_races_master_page ON races (master_page);
CREATE INDEX idx_races_master_page_end ON races (master_page_end);
CREATE INDEX idx_races_type_leak_name ON races (race_type, megaverse_leak_flag, name);

CREATE INDEX idx_creatures_master_page ON creatures (master_page);
CREATE INDEX idx_creatures_master_page_end ON creatures (master_page_end);
CREATE INDEX idx_creatures_type_leak_name ON creatures (creature_type, megaverse_leak_flag, name);

CREATE INDEX idx_spells_master_page ON spells (master_page);
CREATE INDEX idx_spells_master_page_end ON spells (master_page_end);
CREATE INDEX idx_spells_trad_lvl_ppe_name ON spells (tradition, spell_level, ppe_cost_min, name);

CREATE INDEX idx_psionics_master_page ON psionics (master_page);
CREATE INDEX idx_psionics_master_page_end ON psionics (master_page_end);
CREATE INDEX idx_psionics_cat_isp_name ON psionics (category, isp_cost_min, name);

CREATE INDEX idx_skills_master_page ON skills (master_page);
CREATE INDEX idx_skills_master_page_end ON skills (master_page_end);
CREATE INDEX idx_skills_cat_wp_name ON skills (category, is_wp, name);

CREATE INDEX idx_items_master_page ON items (master_page);
CREATE INDEX idx_items_master_page_end ON items (master_page_end);
CREATE INDEX idx_items_type_sub_cost_name ON items (item_type, subtype, cost_gold, name);

CREATE INDEX idx_deities_master_page ON deities (master_page);
CREATE INDEX idx_deities_master_page_end ON deities (master_page_end);
CREATE INDEX idx_deities_pantheon_rank_name ON deities (pantheon, deity_rank, name);

CREATE INDEX idx_locations_master_page ON locations (master_page);
CREATE INDEX idx_locations_master_page_end ON locations (master_page_end);
CREATE INDEX idx_locations_type_region_name ON locations (location_type, parent_region, name);

CREATE INDEX idx_rules_master_page ON rules (master_page);
CREATE INDEX idx_rules_master_page_end ON rules (master_page_end);
CREATE INDEX idx_rules_category_name ON rules (rule_category, name);

CREATE INDEX idx_rules_issues_primary_mp ON rules_issues (primary_master_page);
CREATE INDEX idx_rules_issues_secondary_mp ON rules_issues (secondary_master_page);
CREATE INDEX idx_rules_issues_status_sev_cat_code ON rules_issues (status, severity, category, issue_code);
CREATE INDEX idx_rules_issues_entity ON rules_issues (affected_entity_type, affected_entity_slug);

CREATE INDEX idx_rectifications_issue_id ON rectifications (issue_id);
CREATE INDEX idx_rectifications_target_active_ed ON rectifications (target_table, target_slug, is_active, effective_edition);

CREATE INDEX idx_entity_crossrefs_from_rel ON entity_crossrefs (from_entity_type, from_entity_slug, relation_type);
CREATE INDEX idx_entity_crossrefs_to_rel ON entity_crossrefs (to_entity_type, to_entity_slug, relation_type);
CREATE INDEX idx_entity_crossrefs_evidence_mp ON entity_crossrefs (evidence_master_page);

-- ============================================================================
-- LAYER 4: WIKI NETWORK, SUBJECT GROUPS, FIRST-LINK PATHS & AUTO-AMEND TRIGGERS
-- ============================================================================

CREATE TABLE wiki_subject_groups (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL,
    color_hex TEXT NOT NULL,
    hub_entity_type TEXT,
    hub_entity_slug TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    CHECK (color_hex GLOB '#[0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f]'),
    CHECK (hub_entity_type IS NULL OR hub_entity_type IN ('occs', 'races', 'creatures', 'spells', 'psionics', 'skills', 'items', 'deities', 'locations', 'rules')),
    CHECK (sort_order >= 0)
);

CREATE TABLE wiki_entity_groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,
    entity_slug TEXT NOT NULL,
    group_slug TEXT NOT NULL,
    is_primary INTEGER NOT NULL DEFAULT 1,
    subcluster TEXT,
    confidence REAL NOT NULL DEFAULT 1.0,
    FOREIGN KEY (group_slug) REFERENCES wiki_subject_groups(slug) ON DELETE CASCADE,
    UNIQUE (entity_type, entity_slug, group_slug),
    CHECK (entity_type IN ('occs', 'races', 'creatures', 'spells', 'psionics', 'skills', 'items', 'deities', 'locations', 'rules')),
    CHECK (is_primary IN (0, 1)),
    CHECK (confidence >= 0.0 AND confidence <= 1.0)
);

CREATE TABLE wiki_first_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,
    entity_slug TEXT NOT NULL,
    first_target_type TEXT,
    first_target_slug TEXT,
    first_relation TEXT,
    matched_field TEXT,
    matched_term TEXT,
    path_json TEXT NOT NULL DEFAULT '[]',
    path_length INTEGER NOT NULL DEFAULT 0,
    terminal_type TEXT,
    terminal_slug TEXT,
    cycle_detected INTEGER NOT NULL DEFAULT 0,
    content_hash TEXT NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (entity_type, entity_slug),
    CHECK (entity_type IN ('occs', 'races', 'creatures', 'spells', 'psionics', 'skills', 'items', 'deities', 'locations', 'rules')),
    CHECK (first_target_type IS NULL OR first_target_type IN ('occs', 'races', 'creatures', 'spells', 'psionics', 'skills', 'items', 'deities', 'locations', 'rules')),
    CHECK (first_relation IS NULL OR first_relation IN ('edition_counterpart', 'grants_skill', 'grants_spell', 'grants_psionic', 'allowed_race', 'inhabits', 'worships', 'wields', 'references', 'contradicts', 'supersedes')),
    CHECK (terminal_type IS NULL OR terminal_type IN ('occs', 'races', 'creatures', 'spells', 'psionics', 'skills', 'items', 'deities', 'locations', 'rules')),
    CHECK (path_length >= 0),
    CHECK (cycle_detected IN (0, 1))
);

CREATE TABLE wiki_inconsistencies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inconsistency_code TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'needs_review',
    title TEXT NOT NULL,
    entity_a_type TEXT NOT NULL,
    entity_a_slug TEXT NOT NULL,
    entity_b_type TEXT,
    entity_b_slug TEXT,
    evidence_a_master_page INTEGER,
    evidence_b_master_page INTEGER,
    verbatim_a TEXT,
    verbatim_b TEXT,
    summary TEXT NOT NULL,
    review_note TEXT NOT NULL,
    related_issue_code TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (evidence_a_master_page) REFERENCES book_pages(master_page) ON DELETE SET NULL,
    FOREIGN KEY (evidence_b_master_page) REFERENCES book_pages(master_page) ON DELETE SET NULL,
    CHECK (inconsistency_code GLOB 'WIKI-INC-[0-9][0-9][0-9]*'),
    CHECK (kind IN ('stat_contradiction', 'duplicate_entity', 'cross_type_collision', 'dangling_reference', 'alignment_conflict', 'edition_drift', 'megaverse_leak', 'orphan_entity')),
    CHECK (severity IN ('critical', 'high', 'medium', 'low')),
    CHECK (status IN ('needs_review', 'confirmed_raw', 'linked_issue', 'resolved')),
    CHECK (entity_a_type IN ('occs', 'races', 'creatures', 'spells', 'psionics', 'skills', 'items', 'deities', 'locations', 'rules')),
    CHECK (entity_b_type IS NULL OR entity_b_type IN ('occs', 'races', 'creatures', 'spells', 'psionics', 'skills', 'items', 'deities', 'locations', 'rules'))
);

CREATE TABLE wiki_change_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,
    action TEXT NOT NULL,
    old_slug TEXT,
    new_slug TEXT,
    old_name TEXT,
    new_name TEXT,
    processed INTEGER NOT NULL DEFAULT 0,
    changed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (entity_type IN ('occs', 'races', 'creatures', 'spells', 'psionics', 'skills', 'items', 'deities', 'locations', 'rules')),
    CHECK (action IN ('insert', 'update', 'delete')),
    CHECK (processed IN (0, 1))
);

CREATE TABLE wiki_graph_snapshots (
    meta_key TEXT PRIMARY KEY,
    version_hash TEXT NOT NULL,
    node_count INTEGER NOT NULL DEFAULT 0,
    edge_count INTEGER NOT NULL DEFAULT 0,
    inconsistency_count INTEGER NOT NULL DEFAULT 0,
    last_rebuilt_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (node_count >= 0),
    CHECK (edge_count >= 0),
    CHECK (inconsistency_count >= 0)
);

-- Indexes for fast wiki graph, subject-group, first-link, and inconsistency queries
CREATE INDEX idx_wiki_entity_groups_group_primary ON wiki_entity_groups (group_slug, is_primary, entity_type, entity_slug);
CREATE INDEX idx_wiki_entity_groups_entity ON wiki_entity_groups (entity_type, entity_slug, is_primary);
CREATE INDEX idx_wiki_first_links_target ON wiki_first_links (first_target_type, first_target_slug);
CREATE INDEX idx_wiki_first_links_terminal ON wiki_first_links (terminal_type, terminal_slug);
CREATE INDEX idx_wiki_inconsistencies_sev_kind ON wiki_inconsistencies (status, severity, kind, inconsistency_code);
CREATE INDEX idx_wiki_inconsistencies_entity_a ON wiki_inconsistencies (entity_a_type, entity_a_slug);
CREATE INDEX idx_wiki_inconsistencies_entity_b ON wiki_inconsistencies (entity_b_type, entity_b_slug);
CREATE INDEX idx_wiki_inconsistencies_ev_a ON wiki_inconsistencies (evidence_a_master_page);
CREATE INDEX idx_wiki_inconsistencies_ev_b ON wiki_inconsistencies (evidence_b_master_page);
CREATE INDEX idx_wiki_change_logs_pending ON wiki_change_logs (processed, id);

-- Automatic wiki link amendment & change-log triggers on all 10 domain entity tables
-- occs
CREATE TRIGGER trg_wiki_occs_ai AFTER INSERT ON occs BEGIN
    INSERT INTO wiki_change_logs (entity_type, action, new_slug, new_name, processed)
    VALUES ('occs', 'insert', new.slug, new.name, 0);
END;
CREATE TRIGGER trg_wiki_occs_au AFTER UPDATE ON occs BEGIN
    UPDATE OR IGNORE entity_crossrefs SET from_entity_slug = new.slug
    WHERE old.slug != new.slug AND from_entity_type = 'occs' AND from_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND from_entity_type = 'occs' AND from_entity_slug = old.slug;
    UPDATE OR IGNORE entity_crossrefs SET to_entity_slug = new.slug
    WHERE old.slug != new.slug AND to_entity_type = 'occs' AND to_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND to_entity_type = 'occs' AND to_entity_slug = old.slug;
    UPDATE OR IGNORE wiki_entity_groups SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'occs' AND entity_slug = old.slug;
    DELETE FROM wiki_entity_groups
    WHERE old.slug != new.slug AND entity_type = 'occs' AND entity_slug = old.slug;
    UPDATE OR IGNORE wiki_first_links SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'occs' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links
    WHERE old.slug != new.slug AND entity_type = 'occs' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_slug = new.slug
    WHERE old.slug != new.slug AND first_target_type = 'occs' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_slug = new.slug
    WHERE old.slug != new.slug AND terminal_type = 'occs' AND terminal_slug = old.slug;
    UPDATE wiki_first_links
    SET path_json = replace(path_json, '"type": "occs", "slug": "' || old.slug || '"', '"type": "occs", "slug": "' || new.slug || '"')
    WHERE old.slug != new.slug AND instr(path_json, '"type": "occs", "slug": "' || old.slug || '"') > 0;
    UPDATE wiki_subject_groups SET hub_entity_slug = new.slug
    WHERE old.slug != new.slug AND hub_entity_type = 'occs' AND hub_entity_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_a_slug = new.slug
    WHERE old.slug != new.slug AND entity_a_type = 'occs' AND entity_a_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_b_slug = new.slug
    WHERE old.slug != new.slug AND entity_b_type = 'occs' AND entity_b_slug = old.slug;
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, new_slug, old_name, new_name, processed)
    VALUES ('occs', 'update', old.slug, new.slug, old.name, new.name, 0);
END;
CREATE TRIGGER trg_wiki_occs_ad AFTER DELETE ON occs BEGIN
    DELETE FROM entity_crossrefs
    WHERE (from_entity_type = 'occs' AND from_entity_slug = old.slug)
       OR (to_entity_type = 'occs' AND to_entity_slug = old.slug);
    DELETE FROM wiki_entity_groups WHERE entity_type = 'occs' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links WHERE entity_type = 'occs' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_type = NULL, first_target_slug = NULL, first_relation = NULL
    WHERE first_target_type = 'occs' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_type = NULL, terminal_slug = NULL
    WHERE terminal_type = 'occs' AND terminal_slug = old.slug;
    UPDATE wiki_subject_groups SET hub_entity_type = NULL, hub_entity_slug = NULL
    WHERE hub_entity_type = 'occs' AND hub_entity_slug = old.slug;
    DELETE FROM wiki_inconsistencies
    WHERE (entity_a_type = 'occs' AND entity_a_slug = old.slug)
       OR (entity_b_type = 'occs' AND entity_b_slug = old.slug);
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, old_name, processed)
    VALUES ('occs', 'delete', old.slug, old.name, 0);
END;

-- races
CREATE TRIGGER trg_wiki_races_ai AFTER INSERT ON races BEGIN
    INSERT INTO wiki_change_logs (entity_type, action, new_slug, new_name, processed)
    VALUES ('races', 'insert', new.slug, new.name, 0);
END;
CREATE TRIGGER trg_wiki_races_au AFTER UPDATE ON races BEGIN
    UPDATE OR IGNORE entity_crossrefs SET from_entity_slug = new.slug
    WHERE old.slug != new.slug AND from_entity_type = 'races' AND from_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND from_entity_type = 'races' AND from_entity_slug = old.slug;
    UPDATE OR IGNORE entity_crossrefs SET to_entity_slug = new.slug
    WHERE old.slug != new.slug AND to_entity_type = 'races' AND to_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND to_entity_type = 'races' AND to_entity_slug = old.slug;
    UPDATE OR IGNORE wiki_entity_groups SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'races' AND entity_slug = old.slug;
    DELETE FROM wiki_entity_groups
    WHERE old.slug != new.slug AND entity_type = 'races' AND entity_slug = old.slug;
    UPDATE OR IGNORE wiki_first_links SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'races' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links
    WHERE old.slug != new.slug AND entity_type = 'races' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_slug = new.slug
    WHERE old.slug != new.slug AND first_target_type = 'races' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_slug = new.slug
    WHERE old.slug != new.slug AND terminal_type = 'races' AND terminal_slug = old.slug;
    UPDATE wiki_first_links
    SET path_json = replace(path_json, '"type": "races", "slug": "' || old.slug || '"', '"type": "races", "slug": "' || new.slug || '"')
    WHERE old.slug != new.slug AND instr(path_json, '"type": "races", "slug": "' || old.slug || '"') > 0;
    UPDATE wiki_subject_groups SET hub_entity_slug = new.slug
    WHERE old.slug != new.slug AND hub_entity_type = 'races' AND hub_entity_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_a_slug = new.slug
    WHERE old.slug != new.slug AND entity_a_type = 'races' AND entity_a_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_b_slug = new.slug
    WHERE old.slug != new.slug AND entity_b_type = 'races' AND entity_b_slug = old.slug;
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, new_slug, old_name, new_name, processed)
    VALUES ('races', 'update', old.slug, new.slug, old.name, new.name, 0);
END;
CREATE TRIGGER trg_wiki_races_ad AFTER DELETE ON races BEGIN
    DELETE FROM entity_crossrefs
    WHERE (from_entity_type = 'races' AND from_entity_slug = old.slug)
       OR (to_entity_type = 'races' AND to_entity_slug = old.slug);
    DELETE FROM wiki_entity_groups WHERE entity_type = 'races' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links WHERE entity_type = 'races' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_type = NULL, first_target_slug = NULL, first_relation = NULL
    WHERE first_target_type = 'races' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_type = NULL, terminal_slug = NULL
    WHERE terminal_type = 'races' AND terminal_slug = old.slug;
    UPDATE wiki_subject_groups SET hub_entity_type = NULL, hub_entity_slug = NULL
    WHERE hub_entity_type = 'races' AND hub_entity_slug = old.slug;
    DELETE FROM wiki_inconsistencies
    WHERE (entity_a_type = 'races' AND entity_a_slug = old.slug)
       OR (entity_b_type = 'races' AND entity_b_slug = old.slug);
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, old_name, processed)
    VALUES ('races', 'delete', old.slug, old.name, 0);
END;

-- creatures
CREATE TRIGGER trg_wiki_creatures_ai AFTER INSERT ON creatures BEGIN
    INSERT INTO wiki_change_logs (entity_type, action, new_slug, new_name, processed)
    VALUES ('creatures', 'insert', new.slug, new.name, 0);
END;
CREATE TRIGGER trg_wiki_creatures_au AFTER UPDATE ON creatures BEGIN
    UPDATE OR IGNORE entity_crossrefs SET from_entity_slug = new.slug
    WHERE old.slug != new.slug AND from_entity_type = 'creatures' AND from_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND from_entity_type = 'creatures' AND from_entity_slug = old.slug;
    UPDATE OR IGNORE entity_crossrefs SET to_entity_slug = new.slug
    WHERE old.slug != new.slug AND to_entity_type = 'creatures' AND to_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND to_entity_type = 'creatures' AND to_entity_slug = old.slug;
    UPDATE OR IGNORE wiki_entity_groups SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'creatures' AND entity_slug = old.slug;
    DELETE FROM wiki_entity_groups
    WHERE old.slug != new.slug AND entity_type = 'creatures' AND entity_slug = old.slug;
    UPDATE OR IGNORE wiki_first_links SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'creatures' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links
    WHERE old.slug != new.slug AND entity_type = 'creatures' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_slug = new.slug
    WHERE old.slug != new.slug AND first_target_type = 'creatures' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_slug = new.slug
    WHERE old.slug != new.slug AND terminal_type = 'creatures' AND terminal_slug = old.slug;
    UPDATE wiki_first_links
    SET path_json = replace(path_json, '"type": "creatures", "slug": "' || old.slug || '"', '"type": "creatures", "slug": "' || new.slug || '"')
    WHERE old.slug != new.slug AND instr(path_json, '"type": "creatures", "slug": "' || old.slug || '"') > 0;
    UPDATE wiki_subject_groups SET hub_entity_slug = new.slug
    WHERE old.slug != new.slug AND hub_entity_type = 'creatures' AND hub_entity_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_a_slug = new.slug
    WHERE old.slug != new.slug AND entity_a_type = 'creatures' AND entity_a_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_b_slug = new.slug
    WHERE old.slug != new.slug AND entity_b_type = 'creatures' AND entity_b_slug = old.slug;
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, new_slug, old_name, new_name, processed)
    VALUES ('creatures', 'update', old.slug, new.slug, old.name, new.name, 0);
END;
CREATE TRIGGER trg_wiki_creatures_ad AFTER DELETE ON creatures BEGIN
    DELETE FROM entity_crossrefs
    WHERE (from_entity_type = 'creatures' AND from_entity_slug = old.slug)
       OR (to_entity_type = 'creatures' AND to_entity_slug = old.slug);
    DELETE FROM wiki_entity_groups WHERE entity_type = 'creatures' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links WHERE entity_type = 'creatures' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_type = NULL, first_target_slug = NULL, first_relation = NULL
    WHERE first_target_type = 'creatures' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_type = NULL, terminal_slug = NULL
    WHERE terminal_type = 'creatures' AND terminal_slug = old.slug;
    UPDATE wiki_subject_groups SET hub_entity_type = NULL, hub_entity_slug = NULL
    WHERE hub_entity_type = 'creatures' AND hub_entity_slug = old.slug;
    DELETE FROM wiki_inconsistencies
    WHERE (entity_a_type = 'creatures' AND entity_a_slug = old.slug)
       OR (entity_b_type = 'creatures' AND entity_b_slug = old.slug);
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, old_name, processed)
    VALUES ('creatures', 'delete', old.slug, old.name, 0);
END;

-- spells
CREATE TRIGGER trg_wiki_spells_ai AFTER INSERT ON spells BEGIN
    INSERT INTO wiki_change_logs (entity_type, action, new_slug, new_name, processed)
    VALUES ('spells', 'insert', new.slug, new.name, 0);
END;
CREATE TRIGGER trg_wiki_spells_au AFTER UPDATE ON spells BEGIN
    UPDATE OR IGNORE entity_crossrefs SET from_entity_slug = new.slug
    WHERE old.slug != new.slug AND from_entity_type = 'spells' AND from_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND from_entity_type = 'spells' AND from_entity_slug = old.slug;
    UPDATE OR IGNORE entity_crossrefs SET to_entity_slug = new.slug
    WHERE old.slug != new.slug AND to_entity_type = 'spells' AND to_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND to_entity_type = 'spells' AND to_entity_slug = old.slug;
    UPDATE OR IGNORE wiki_entity_groups SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'spells' AND entity_slug = old.slug;
    DELETE FROM wiki_entity_groups
    WHERE old.slug != new.slug AND entity_type = 'spells' AND entity_slug = old.slug;
    UPDATE OR IGNORE wiki_first_links SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'spells' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links
    WHERE old.slug != new.slug AND entity_type = 'spells' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_slug = new.slug
    WHERE old.slug != new.slug AND first_target_type = 'spells' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_slug = new.slug
    WHERE old.slug != new.slug AND terminal_type = 'spells' AND terminal_slug = old.slug;
    UPDATE wiki_first_links
    SET path_json = replace(path_json, '"type": "spells", "slug": "' || old.slug || '"', '"type": "spells", "slug": "' || new.slug || '"')
    WHERE old.slug != new.slug AND instr(path_json, '"type": "spells", "slug": "' || old.slug || '"') > 0;
    UPDATE wiki_subject_groups SET hub_entity_slug = new.slug
    WHERE old.slug != new.slug AND hub_entity_type = 'spells' AND hub_entity_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_a_slug = new.slug
    WHERE old.slug != new.slug AND entity_a_type = 'spells' AND entity_a_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_b_slug = new.slug
    WHERE old.slug != new.slug AND entity_b_type = 'spells' AND entity_b_slug = old.slug;
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, new_slug, old_name, new_name, processed)
    VALUES ('spells', 'update', old.slug, new.slug, old.name, new.name, 0);
END;
CREATE TRIGGER trg_wiki_spells_ad AFTER DELETE ON spells BEGIN
    DELETE FROM entity_crossrefs
    WHERE (from_entity_type = 'spells' AND from_entity_slug = old.slug)
       OR (to_entity_type = 'spells' AND to_entity_slug = old.slug);
    DELETE FROM wiki_entity_groups WHERE entity_type = 'spells' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links WHERE entity_type = 'spells' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_type = NULL, first_target_slug = NULL, first_relation = NULL
    WHERE first_target_type = 'spells' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_type = NULL, terminal_slug = NULL
    WHERE terminal_type = 'spells' AND terminal_slug = old.slug;
    UPDATE wiki_subject_groups SET hub_entity_type = NULL, hub_entity_slug = NULL
    WHERE hub_entity_type = 'spells' AND hub_entity_slug = old.slug;
    DELETE FROM wiki_inconsistencies
    WHERE (entity_a_type = 'spells' AND entity_a_slug = old.slug)
       OR (entity_b_type = 'spells' AND entity_b_slug = old.slug);
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, old_name, processed)
    VALUES ('spells', 'delete', old.slug, old.name, 0);
END;

-- psionics
CREATE TRIGGER trg_wiki_psionics_ai AFTER INSERT ON psionics BEGIN
    INSERT INTO wiki_change_logs (entity_type, action, new_slug, new_name, processed)
    VALUES ('psionics', 'insert', new.slug, new.name, 0);
END;
CREATE TRIGGER trg_wiki_psionics_au AFTER UPDATE ON psionics BEGIN
    UPDATE OR IGNORE entity_crossrefs SET from_entity_slug = new.slug
    WHERE old.slug != new.slug AND from_entity_type = 'psionics' AND from_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND from_entity_type = 'psionics' AND from_entity_slug = old.slug;
    UPDATE OR IGNORE entity_crossrefs SET to_entity_slug = new.slug
    WHERE old.slug != new.slug AND to_entity_type = 'psionics' AND to_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND to_entity_type = 'psionics' AND to_entity_slug = old.slug;
    UPDATE OR IGNORE wiki_entity_groups SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'psionics' AND entity_slug = old.slug;
    DELETE FROM wiki_entity_groups
    WHERE old.slug != new.slug AND entity_type = 'psionics' AND entity_slug = old.slug;
    UPDATE OR IGNORE wiki_first_links SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'psionics' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links
    WHERE old.slug != new.slug AND entity_type = 'psionics' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_slug = new.slug
    WHERE old.slug != new.slug AND first_target_type = 'psionics' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_slug = new.slug
    WHERE old.slug != new.slug AND terminal_type = 'psionics' AND terminal_slug = old.slug;
    UPDATE wiki_first_links
    SET path_json = replace(path_json, '"type": "psionics", "slug": "' || old.slug || '"', '"type": "psionics", "slug": "' || new.slug || '"')
    WHERE old.slug != new.slug AND instr(path_json, '"type": "psionics", "slug": "' || old.slug || '"') > 0;
    UPDATE wiki_subject_groups SET hub_entity_slug = new.slug
    WHERE old.slug != new.slug AND hub_entity_type = 'psionics' AND hub_entity_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_a_slug = new.slug
    WHERE old.slug != new.slug AND entity_a_type = 'psionics' AND entity_a_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_b_slug = new.slug
    WHERE old.slug != new.slug AND entity_b_type = 'psionics' AND entity_b_slug = old.slug;
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, new_slug, old_name, new_name, processed)
    VALUES ('psionics', 'update', old.slug, new.slug, old.name, new.name, 0);
END;
CREATE TRIGGER trg_wiki_psionics_ad AFTER DELETE ON psionics BEGIN
    DELETE FROM entity_crossrefs
    WHERE (from_entity_type = 'psionics' AND from_entity_slug = old.slug)
       OR (to_entity_type = 'psionics' AND to_entity_slug = old.slug);
    DELETE FROM wiki_entity_groups WHERE entity_type = 'psionics' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links WHERE entity_type = 'psionics' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_type = NULL, first_target_slug = NULL, first_relation = NULL
    WHERE first_target_type = 'psionics' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_type = NULL, terminal_slug = NULL
    WHERE terminal_type = 'psionics' AND terminal_slug = old.slug;
    UPDATE wiki_subject_groups SET hub_entity_type = NULL, hub_entity_slug = NULL
    WHERE hub_entity_type = 'psionics' AND hub_entity_slug = old.slug;
    DELETE FROM wiki_inconsistencies
    WHERE (entity_a_type = 'psionics' AND entity_a_slug = old.slug)
       OR (entity_b_type = 'psionics' AND entity_b_slug = old.slug);
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, old_name, processed)
    VALUES ('psionics', 'delete', old.slug, old.name, 0);
END;

-- skills
CREATE TRIGGER trg_wiki_skills_ai AFTER INSERT ON skills BEGIN
    INSERT INTO wiki_change_logs (entity_type, action, new_slug, new_name, processed)
    VALUES ('skills', 'insert', new.slug, new.name, 0);
END;
CREATE TRIGGER trg_wiki_skills_au AFTER UPDATE ON skills BEGIN
    UPDATE OR IGNORE entity_crossrefs SET from_entity_slug = new.slug
    WHERE old.slug != new.slug AND from_entity_type = 'skills' AND from_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND from_entity_type = 'skills' AND from_entity_slug = old.slug;
    UPDATE OR IGNORE entity_crossrefs SET to_entity_slug = new.slug
    WHERE old.slug != new.slug AND to_entity_type = 'skills' AND to_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND to_entity_type = 'skills' AND to_entity_slug = old.slug;
    UPDATE OR IGNORE wiki_entity_groups SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'skills' AND entity_slug = old.slug;
    DELETE FROM wiki_entity_groups
    WHERE old.slug != new.slug AND entity_type = 'skills' AND entity_slug = old.slug;
    UPDATE OR IGNORE wiki_first_links SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'skills' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links
    WHERE old.slug != new.slug AND entity_type = 'skills' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_slug = new.slug
    WHERE old.slug != new.slug AND first_target_type = 'skills' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_slug = new.slug
    WHERE old.slug != new.slug AND terminal_type = 'skills' AND terminal_slug = old.slug;
    UPDATE wiki_first_links
    SET path_json = replace(path_json, '"type": "skills", "slug": "' || old.slug || '"', '"type": "skills", "slug": "' || new.slug || '"')
    WHERE old.slug != new.slug AND instr(path_json, '"type": "skills", "slug": "' || old.slug || '"') > 0;
    UPDATE wiki_subject_groups SET hub_entity_slug = new.slug
    WHERE old.slug != new.slug AND hub_entity_type = 'skills' AND hub_entity_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_a_slug = new.slug
    WHERE old.slug != new.slug AND entity_a_type = 'skills' AND entity_a_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_b_slug = new.slug
    WHERE old.slug != new.slug AND entity_b_type = 'skills' AND entity_b_slug = old.slug;
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, new_slug, old_name, new_name, processed)
    VALUES ('skills', 'update', old.slug, new.slug, old.name, new.name, 0);
END;
CREATE TRIGGER trg_wiki_skills_ad AFTER DELETE ON skills BEGIN
    DELETE FROM entity_crossrefs
    WHERE (from_entity_type = 'skills' AND from_entity_slug = old.slug)
       OR (to_entity_type = 'skills' AND to_entity_slug = old.slug);
    DELETE FROM wiki_entity_groups WHERE entity_type = 'skills' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links WHERE entity_type = 'skills' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_type = NULL, first_target_slug = NULL, first_relation = NULL
    WHERE first_target_type = 'skills' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_type = NULL, terminal_slug = NULL
    WHERE terminal_type = 'skills' AND terminal_slug = old.slug;
    UPDATE wiki_subject_groups SET hub_entity_type = NULL, hub_entity_slug = NULL
    WHERE hub_entity_type = 'skills' AND hub_entity_slug = old.slug;
    DELETE FROM wiki_inconsistencies
    WHERE (entity_a_type = 'skills' AND entity_a_slug = old.slug)
       OR (entity_b_type = 'skills' AND entity_b_slug = old.slug);
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, old_name, processed)
    VALUES ('skills', 'delete', old.slug, old.name, 0);
END;

-- items
CREATE TRIGGER trg_wiki_items_ai AFTER INSERT ON items BEGIN
    INSERT INTO wiki_change_logs (entity_type, action, new_slug, new_name, processed)
    VALUES ('items', 'insert', new.slug, new.name, 0);
END;
CREATE TRIGGER trg_wiki_items_au AFTER UPDATE ON items BEGIN
    UPDATE OR IGNORE entity_crossrefs SET from_entity_slug = new.slug
    WHERE old.slug != new.slug AND from_entity_type = 'items' AND from_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND from_entity_type = 'items' AND from_entity_slug = old.slug;
    UPDATE OR IGNORE entity_crossrefs SET to_entity_slug = new.slug
    WHERE old.slug != new.slug AND to_entity_type = 'items' AND to_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND to_entity_type = 'items' AND to_entity_slug = old.slug;
    UPDATE OR IGNORE wiki_entity_groups SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'items' AND entity_slug = old.slug;
    DELETE FROM wiki_entity_groups
    WHERE old.slug != new.slug AND entity_type = 'items' AND entity_slug = old.slug;
    UPDATE OR IGNORE wiki_first_links SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'items' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links
    WHERE old.slug != new.slug AND entity_type = 'items' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_slug = new.slug
    WHERE old.slug != new.slug AND first_target_type = 'items' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_slug = new.slug
    WHERE old.slug != new.slug AND terminal_type = 'items' AND terminal_slug = old.slug;
    UPDATE wiki_first_links
    SET path_json = replace(path_json, '"type": "items", "slug": "' || old.slug || '"', '"type": "items", "slug": "' || new.slug || '"')
    WHERE old.slug != new.slug AND instr(path_json, '"type": "items", "slug": "' || old.slug || '"') > 0;
    UPDATE wiki_subject_groups SET hub_entity_slug = new.slug
    WHERE old.slug != new.slug AND hub_entity_type = 'items' AND hub_entity_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_a_slug = new.slug
    WHERE old.slug != new.slug AND entity_a_type = 'items' AND entity_a_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_b_slug = new.slug
    WHERE old.slug != new.slug AND entity_b_type = 'items' AND entity_b_slug = old.slug;
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, new_slug, old_name, new_name, processed)
    VALUES ('items', 'update', old.slug, new.slug, old.name, new.name, 0);
END;
CREATE TRIGGER trg_wiki_items_ad AFTER DELETE ON items BEGIN
    DELETE FROM entity_crossrefs
    WHERE (from_entity_type = 'items' AND from_entity_slug = old.slug)
       OR (to_entity_type = 'items' AND to_entity_slug = old.slug);
    DELETE FROM wiki_entity_groups WHERE entity_type = 'items' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links WHERE entity_type = 'items' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_type = NULL, first_target_slug = NULL, first_relation = NULL
    WHERE first_target_type = 'items' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_type = NULL, terminal_slug = NULL
    WHERE terminal_type = 'items' AND terminal_slug = old.slug;
    UPDATE wiki_subject_groups SET hub_entity_type = NULL, hub_entity_slug = NULL
    WHERE hub_entity_type = 'items' AND hub_entity_slug = old.slug;
    DELETE FROM wiki_inconsistencies
    WHERE (entity_a_type = 'items' AND entity_a_slug = old.slug)
       OR (entity_b_type = 'items' AND entity_b_slug = old.slug);
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, old_name, processed)
    VALUES ('items', 'delete', old.slug, old.name, 0);
END;

-- deities
CREATE TRIGGER trg_wiki_deities_ai AFTER INSERT ON deities BEGIN
    INSERT INTO wiki_change_logs (entity_type, action, new_slug, new_name, processed)
    VALUES ('deities', 'insert', new.slug, new.name, 0);
END;
CREATE TRIGGER trg_wiki_deities_au AFTER UPDATE ON deities BEGIN
    UPDATE OR IGNORE entity_crossrefs SET from_entity_slug = new.slug
    WHERE old.slug != new.slug AND from_entity_type = 'deities' AND from_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND from_entity_type = 'deities' AND from_entity_slug = old.slug;
    UPDATE OR IGNORE entity_crossrefs SET to_entity_slug = new.slug
    WHERE old.slug != new.slug AND to_entity_type = 'deities' AND to_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND to_entity_type = 'deities' AND to_entity_slug = old.slug;
    UPDATE OR IGNORE wiki_entity_groups SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'deities' AND entity_slug = old.slug;
    DELETE FROM wiki_entity_groups
    WHERE old.slug != new.slug AND entity_type = 'deities' AND entity_slug = old.slug;
    UPDATE OR IGNORE wiki_first_links SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'deities' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links
    WHERE old.slug != new.slug AND entity_type = 'deities' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_slug = new.slug
    WHERE old.slug != new.slug AND first_target_type = 'deities' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_slug = new.slug
    WHERE old.slug != new.slug AND terminal_type = 'deities' AND terminal_slug = old.slug;
    UPDATE wiki_first_links
    SET path_json = replace(path_json, '"type": "deities", "slug": "' || old.slug || '"', '"type": "deities", "slug": "' || new.slug || '"')
    WHERE old.slug != new.slug AND instr(path_json, '"type": "deities", "slug": "' || old.slug || '"') > 0;
    UPDATE wiki_subject_groups SET hub_entity_slug = new.slug
    WHERE old.slug != new.slug AND hub_entity_type = 'deities' AND hub_entity_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_a_slug = new.slug
    WHERE old.slug != new.slug AND entity_a_type = 'deities' AND entity_a_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_b_slug = new.slug
    WHERE old.slug != new.slug AND entity_b_type = 'deities' AND entity_b_slug = old.slug;
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, new_slug, old_name, new_name, processed)
    VALUES ('deities', 'update', old.slug, new.slug, old.name, new.name, 0);
END;
CREATE TRIGGER trg_wiki_deities_ad AFTER DELETE ON deities BEGIN
    DELETE FROM entity_crossrefs
    WHERE (from_entity_type = 'deities' AND from_entity_slug = old.slug)
       OR (to_entity_type = 'deities' AND to_entity_slug = old.slug);
    DELETE FROM wiki_entity_groups WHERE entity_type = 'deities' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links WHERE entity_type = 'deities' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_type = NULL, first_target_slug = NULL, first_relation = NULL
    WHERE first_target_type = 'deities' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_type = NULL, terminal_slug = NULL
    WHERE terminal_type = 'deities' AND terminal_slug = old.slug;
    UPDATE wiki_subject_groups SET hub_entity_type = NULL, hub_entity_slug = NULL
    WHERE hub_entity_type = 'deities' AND hub_entity_slug = old.slug;
    DELETE FROM wiki_inconsistencies
    WHERE (entity_a_type = 'deities' AND entity_a_slug = old.slug)
       OR (entity_b_type = 'deities' AND entity_b_slug = old.slug);
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, old_name, processed)
    VALUES ('deities', 'delete', old.slug, old.name, 0);
END;

-- locations
CREATE TRIGGER trg_wiki_locations_ai AFTER INSERT ON locations BEGIN
    INSERT INTO wiki_change_logs (entity_type, action, new_slug, new_name, processed)
    VALUES ('locations', 'insert', new.slug, new.name, 0);
END;
CREATE TRIGGER trg_wiki_locations_au AFTER UPDATE ON locations BEGIN
    UPDATE OR IGNORE entity_crossrefs SET from_entity_slug = new.slug
    WHERE old.slug != new.slug AND from_entity_type = 'locations' AND from_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND from_entity_type = 'locations' AND from_entity_slug = old.slug;
    UPDATE OR IGNORE entity_crossrefs SET to_entity_slug = new.slug
    WHERE old.slug != new.slug AND to_entity_type = 'locations' AND to_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND to_entity_type = 'locations' AND to_entity_slug = old.slug;
    UPDATE OR IGNORE wiki_entity_groups SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'locations' AND entity_slug = old.slug;
    DELETE FROM wiki_entity_groups
    WHERE old.slug != new.slug AND entity_type = 'locations' AND entity_slug = old.slug;
    UPDATE OR IGNORE wiki_first_links SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'locations' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links
    WHERE old.slug != new.slug AND entity_type = 'locations' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_slug = new.slug
    WHERE old.slug != new.slug AND first_target_type = 'locations' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_slug = new.slug
    WHERE old.slug != new.slug AND terminal_type = 'locations' AND terminal_slug = old.slug;
    UPDATE wiki_first_links
    SET path_json = replace(path_json, '"type": "locations", "slug": "' || old.slug || '"', '"type": "locations", "slug": "' || new.slug || '"')
    WHERE old.slug != new.slug AND instr(path_json, '"type": "locations", "slug": "' || old.slug || '"') > 0;
    UPDATE wiki_subject_groups SET hub_entity_slug = new.slug
    WHERE old.slug != new.slug AND hub_entity_type = 'locations' AND hub_entity_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_a_slug = new.slug
    WHERE old.slug != new.slug AND entity_a_type = 'locations' AND entity_a_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_b_slug = new.slug
    WHERE old.slug != new.slug AND entity_b_type = 'locations' AND entity_b_slug = old.slug;
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, new_slug, old_name, new_name, processed)
    VALUES ('locations', 'update', old.slug, new.slug, old.name, new.name, 0);
END;
CREATE TRIGGER trg_wiki_locations_ad AFTER DELETE ON locations BEGIN
    DELETE FROM entity_crossrefs
    WHERE (from_entity_type = 'locations' AND from_entity_slug = old.slug)
       OR (to_entity_type = 'locations' AND to_entity_slug = old.slug);
    DELETE FROM wiki_entity_groups WHERE entity_type = 'locations' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links WHERE entity_type = 'locations' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_type = NULL, first_target_slug = NULL, first_relation = NULL
    WHERE first_target_type = 'locations' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_type = NULL, terminal_slug = NULL
    WHERE terminal_type = 'locations' AND terminal_slug = old.slug;
    UPDATE wiki_subject_groups SET hub_entity_type = NULL, hub_entity_slug = NULL
    WHERE hub_entity_type = 'locations' AND hub_entity_slug = old.slug;
    DELETE FROM wiki_inconsistencies
    WHERE (entity_a_type = 'locations' AND entity_a_slug = old.slug)
       OR (entity_b_type = 'locations' AND entity_b_slug = old.slug);
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, old_name, processed)
    VALUES ('locations', 'delete', old.slug, old.name, 0);
END;

-- rules
CREATE TRIGGER trg_wiki_rules_ai AFTER INSERT ON rules BEGIN
    INSERT INTO wiki_change_logs (entity_type, action, new_slug, new_name, processed)
    VALUES ('rules', 'insert', new.slug, new.name, 0);
END;
CREATE TRIGGER trg_wiki_rules_au AFTER UPDATE ON rules BEGIN
    UPDATE OR IGNORE entity_crossrefs SET from_entity_slug = new.slug
    WHERE old.slug != new.slug AND from_entity_type = 'rules' AND from_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND from_entity_type = 'rules' AND from_entity_slug = old.slug;
    UPDATE OR IGNORE entity_crossrefs SET to_entity_slug = new.slug
    WHERE old.slug != new.slug AND to_entity_type = 'rules' AND to_entity_slug = old.slug;
    DELETE FROM entity_crossrefs
    WHERE old.slug != new.slug AND to_entity_type = 'rules' AND to_entity_slug = old.slug;
    UPDATE OR IGNORE wiki_entity_groups SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'rules' AND entity_slug = old.slug;
    DELETE FROM wiki_entity_groups
    WHERE old.slug != new.slug AND entity_type = 'rules' AND entity_slug = old.slug;
    UPDATE OR IGNORE wiki_first_links SET entity_slug = new.slug
    WHERE old.slug != new.slug AND entity_type = 'rules' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links
    WHERE old.slug != new.slug AND entity_type = 'rules' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_slug = new.slug
    WHERE old.slug != new.slug AND first_target_type = 'rules' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_slug = new.slug
    WHERE old.slug != new.slug AND terminal_type = 'rules' AND terminal_slug = old.slug;
    UPDATE wiki_first_links
    SET path_json = replace(path_json, '"type": "rules", "slug": "' || old.slug || '"', '"type": "rules", "slug": "' || new.slug || '"')
    WHERE old.slug != new.slug AND instr(path_json, '"type": "rules", "slug": "' || old.slug || '"') > 0;
    UPDATE wiki_subject_groups SET hub_entity_slug = new.slug
    WHERE old.slug != new.slug AND hub_entity_type = 'rules' AND hub_entity_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_a_slug = new.slug
    WHERE old.slug != new.slug AND entity_a_type = 'rules' AND entity_a_slug = old.slug;
    UPDATE wiki_inconsistencies SET entity_b_slug = new.slug
    WHERE old.slug != new.slug AND entity_b_type = 'rules' AND entity_b_slug = old.slug;
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, new_slug, old_name, new_name, processed)
    VALUES ('rules', 'update', old.slug, new.slug, old.name, new.name, 0);
END;
CREATE TRIGGER trg_wiki_rules_ad AFTER DELETE ON rules BEGIN
    DELETE FROM entity_crossrefs
    WHERE (from_entity_type = 'rules' AND from_entity_slug = old.slug)
       OR (to_entity_type = 'rules' AND to_entity_slug = old.slug);
    DELETE FROM wiki_entity_groups WHERE entity_type = 'rules' AND entity_slug = old.slug;
    DELETE FROM wiki_first_links WHERE entity_type = 'rules' AND entity_slug = old.slug;
    UPDATE wiki_first_links SET first_target_type = NULL, first_target_slug = NULL, first_relation = NULL
    WHERE first_target_type = 'rules' AND first_target_slug = old.slug;
    UPDATE wiki_first_links SET terminal_type = NULL, terminal_slug = NULL
    WHERE terminal_type = 'rules' AND terminal_slug = old.slug;
    UPDATE wiki_subject_groups SET hub_entity_type = NULL, hub_entity_slug = NULL
    WHERE hub_entity_type = 'rules' AND hub_entity_slug = old.slug;
    DELETE FROM wiki_inconsistencies
    WHERE (entity_a_type = 'rules' AND entity_a_slug = old.slug)
       OR (entity_b_type = 'rules' AND entity_b_slug = old.slug);
    INSERT INTO wiki_change_logs (entity_type, action, old_slug, old_name, processed)
    VALUES ('rules', 'delete', old.slug, old.name, 0);
END;

-- ============================================================================
-- LAYER 5: WORLD ATLAS, REGIONS & AGGREGATED MAPS (PCRS-1 COORDINATE SYSTEM)
-- ============================================================================

CREATE TABLE world_regions (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    region_kind TEXT NOT NULL,
    parent_slug TEXT,
    min_x_mi REAL NOT NULL,
    min_y_mi REAL NOT NULL,
    max_x_mi REAL NOT NULL,
    max_y_mi REAL NOT NULL,
    center_x_mi REAL NOT NULL,
    center_y_mi REAL NOT NULL,
    biome TEXT NOT NULL,
    scale_note TEXT,
    summary TEXT NOT NULL,
    polygon_json TEXT NOT NULL,
    color_hex TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (parent_slug) REFERENCES world_regions(slug) ON DELETE SET NULL,
    CHECK (region_kind IN ('continent_region', 'kingdom_empire', 'wilderness', 'island_group', 'sea_ocean', 'mountain_range', 'polar_ice', 'extradimensional')),
    CHECK (max_x_mi >= min_x_mi AND max_y_mi >= min_y_mi),
    CHECK (center_x_mi >= min_x_mi AND center_x_mi <= max_x_mi),
    CHECK (center_y_mi >= min_y_mi AND center_y_mi <= max_y_mi),
    CHECK (color_hex GLOB '#[0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f]'),
    CHECK (sort_order >= 0)
);

CREATE TABLE world_maps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    book_code TEXT NOT NULL,
    master_page INTEGER NOT NULL,
    master_ref TEXT NOT NULL,
    src_pdf_page INTEGER NOT NULL,
    printed_page INTEGER,
    edition TEXT NOT NULL,
    scale_tier TEXT NOT NULL,
    map_style TEXT NOT NULL,
    printed_scale_text TEXT,
    is_color INTEGER NOT NULL DEFAULT 0,
    is_landscape INTEGER NOT NULL DEFAULT 0,
    region_slug TEXT NOT NULL,
    min_x_mi REAL NOT NULL,
    min_y_mi REAL NOT NULL,
    max_x_mi REAL NOT NULL,
    max_y_mi REAL NOT NULL,
    center_x_mi REAL NOT NULL,
    center_y_mi REAL NOT NULL,
    coord_confidence TEXT NOT NULL,
    quad_code TEXT NOT NULL,
    notes TEXT,
    raw_excerpt TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (book_code) REFERENCES sources(book_code) ON DELETE RESTRICT,
    FOREIGN KEY (master_page) REFERENCES book_pages(master_page) ON DELETE RESTRICT,
    FOREIGN KEY (region_slug) REFERENCES world_regions(slug) ON DELETE RESTRICT,
    UNIQUE (master_page, slug),
    CHECK (master_ref GLOB 'M-[0-9][0-9][0-9][0-9]'),
    CHECK (src_pdf_page >= 1),
    CHECK (printed_page IS NULL OR printed_page >= 1),
    CHECK (edition IN ('2e', '1e', '1e_revised')),
    CHECK (scale_tier IN ('world', 'regional', 'local_area', 'city_town', 'dungeon_interior', 'extradimensional')),
    CHECK (map_style IN ('overland', 'city_plan', 'floor_plan', 'nautical', 'topographic', 'demographic', 'planar')),
    CHECK (is_color IN (0, 1)),
    CHECK (is_landscape IN (0, 1)),
    CHECK (max_x_mi >= min_x_mi AND max_y_mi >= min_y_mi),
    CHECK (center_x_mi >= min_x_mi AND center_x_mi <= max_x_mi),
    CHECK (center_y_mi >= min_y_mi AND center_y_mi <= max_y_mi),
    CHECK (coord_confidence IN ('exact_printed', 'region_anchored', 'estimated_lore', 'planar_nonspatial'))
);

CREATE TABLE world_map_locations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    map_slug TEXT NOT NULL,
    location_slug TEXT NOT NULL,
    match_kind TEXT NOT NULL DEFAULT 'depicted',
    FOREIGN KEY (map_slug) REFERENCES world_maps(slug) ON DELETE CASCADE,
    FOREIGN KEY (location_slug) REFERENCES locations(slug) ON DELETE CASCADE,
    UNIQUE (map_slug, location_slug),
    CHECK (match_kind IN ('primary_subject', 'depicted', 'region_contains'))
);

CREATE INDEX idx_world_regions_parent_sort ON world_regions (parent_slug, sort_order);
CREATE INDEX idx_world_maps_spatial_bbox ON world_maps (scale_tier, min_x_mi, max_x_mi, min_y_mi, max_y_mi);
CREATE INDEX idx_world_maps_region_tier ON world_maps (region_slug, scale_tier, title);
CREATE INDEX idx_world_maps_book_mp ON world_maps (book_code, master_page);
CREATE INDEX idx_world_maps_master_page ON world_maps (master_page);
CREATE INDEX idx_world_map_locations_map ON world_map_locations (map_slug, match_kind);
CREATE INDEX idx_world_map_locations_loc ON world_map_locations (location_slug);

-- Migration 007. world_maps.footprint_source ('legacy' | 'printed_scale' | 'tier_estimate') is added
-- by etl/15_calibrate_maps_and_labels.py, which measures it from each plate's scale bar.
CREATE TABLE world_map_labels (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    map_slug      TEXT NOT NULL REFERENCES world_maps(slug) ON DELETE CASCADE,
    n             INTEGER NOT NULL,
    x             REAL NOT NULL CHECK (x BETWEEN 0 AND 1),
    y             REAL NOT NULL CHECK (y BETWEEN 0 AND 1),
    name          TEXT,
    key_master_page INTEGER,
    entity_type   TEXT,
    entity_slug   TEXT,
    link_kind     TEXT CHECK (link_kind IN ('named_entity', 'map_subject') OR link_kind IS NULL),
    ocr_score     REAL
);
CREATE INDEX idx_world_map_labels_map ON world_map_labels (map_slug, n);
CREATE INDEX idx_world_map_labels_entity ON world_map_labels (entity_type, entity_slug);
