-- Migration 003 DOWN: Roll back audit, rectifications, crossrefs, and FTS5 tables
PRAGMA foreign_keys = ON;

DROP INDEX IF EXISTS idx_entity_crossrefs_evidence_mp;
DROP INDEX IF EXISTS idx_entity_crossrefs_to_rel;
DROP INDEX IF EXISTS idx_entity_crossrefs_from_rel;
DROP INDEX IF EXISTS idx_rectifications_target_active_ed;
DROP INDEX IF EXISTS idx_rectifications_issue_id;
DROP INDEX IF EXISTS idx_rules_issues_entity;
DROP INDEX IF EXISTS idx_rules_issues_status_sev_cat_code;
DROP INDEX IF EXISTS idx_rules_issues_secondary_mp;
DROP INDEX IF EXISTS idx_rules_issues_primary_mp;

DROP TRIGGER IF EXISTS trg_book_pages_au;
DROP TRIGGER IF EXISTS trg_book_pages_ad;
DROP TRIGGER IF EXISTS trg_book_pages_ai;

DROP TABLE IF EXISTS entities_fts;
DROP TABLE IF EXISTS book_pages_fts;
DROP TABLE IF EXISTS entity_crossrefs;
DROP TABLE IF EXISTS rectifications;
DROP TABLE IF EXISTS rules_issues;

DELETE FROM schema_migrations WHERE version = '003';
