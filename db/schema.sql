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
