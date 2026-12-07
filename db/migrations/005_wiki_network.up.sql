-- Migration 005 UP: Wiki Network Layer (subject-groups, first-link paths, lore inconsistency review queue, auto-amend change triggers, and graph metadata)
PRAGMA foreign_keys = ON;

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

INSERT INTO schema_migrations (version, description)
VALUES ('005', 'Wiki network layer: subject-groups, first-link paths, inconsistency review queue, auto-amend triggers, and graph metadata');
