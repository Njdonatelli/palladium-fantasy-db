-- Migration 002 UP: Palladium Fantasy domain entity tables (10 BCNF entity tables)
PRAGMA foreign_keys = ON;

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

INSERT INTO schema_migrations (version, description)
VALUES ('002', 'Palladium Fantasy domain entity tables and composite indexes');
