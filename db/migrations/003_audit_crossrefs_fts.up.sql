-- Migration 003 UP: Rules audit, rectifications, cross-references, and FTS5 tables
PRAGMA foreign_keys = ON;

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

CREATE INDEX idx_rules_issues_primary_mp ON rules_issues (primary_master_page);
CREATE INDEX idx_rules_issues_secondary_mp ON rules_issues (secondary_master_page);
CREATE INDEX idx_rules_issues_status_sev_cat_code ON rules_issues (status, severity, category, issue_code);
CREATE INDEX idx_rules_issues_entity ON rules_issues (affected_entity_type, affected_entity_slug);

CREATE INDEX idx_rectifications_issue_id ON rectifications (issue_id);
CREATE INDEX idx_rectifications_target_active_ed ON rectifications (target_table, target_slug, is_active, effective_edition);

CREATE INDEX idx_entity_crossrefs_from_rel ON entity_crossrefs (from_entity_type, from_entity_slug, relation_type);
CREATE INDEX idx_entity_crossrefs_to_rel ON entity_crossrefs (to_entity_type, to_entity_slug, relation_type);
CREATE INDEX idx_entity_crossrefs_evidence_mp ON entity_crossrefs (evidence_master_page);

INSERT INTO schema_migrations (version, description)
VALUES ('003', 'Rules audit issues, rectifications overlay, crossrefs, and FTS5 virtual tables');
