-- Migration 005 DOWN: Roll back Wiki Network Layer tables, indexes, and triggers
PRAGMA foreign_keys = ON;

DROP TRIGGER IF EXISTS trg_wiki_rules_ad;
DROP TRIGGER IF EXISTS trg_wiki_rules_au;
DROP TRIGGER IF EXISTS trg_wiki_rules_ai;
DROP TRIGGER IF EXISTS trg_wiki_locations_ad;
DROP TRIGGER IF EXISTS trg_wiki_locations_au;
DROP TRIGGER IF EXISTS trg_wiki_locations_ai;
DROP TRIGGER IF EXISTS trg_wiki_deities_ad;
DROP TRIGGER IF EXISTS trg_wiki_deities_au;
DROP TRIGGER IF EXISTS trg_wiki_deities_ai;
DROP TRIGGER IF EXISTS trg_wiki_items_ad;
DROP TRIGGER IF EXISTS trg_wiki_items_au;
DROP TRIGGER IF EXISTS trg_wiki_items_ai;
DROP TRIGGER IF EXISTS trg_wiki_skills_ad;
DROP TRIGGER IF EXISTS trg_wiki_skills_au;
DROP TRIGGER IF EXISTS trg_wiki_skills_ai;
DROP TRIGGER IF EXISTS trg_wiki_psionics_ad;
DROP TRIGGER IF EXISTS trg_wiki_psionics_au;
DROP TRIGGER IF EXISTS trg_wiki_psionics_ai;
DROP TRIGGER IF EXISTS trg_wiki_spells_ad;
DROP TRIGGER IF EXISTS trg_wiki_spells_au;
DROP TRIGGER IF EXISTS trg_wiki_spells_ai;
DROP TRIGGER IF EXISTS trg_wiki_creatures_ad;
DROP TRIGGER IF EXISTS trg_wiki_creatures_au;
DROP TRIGGER IF EXISTS trg_wiki_creatures_ai;
DROP TRIGGER IF EXISTS trg_wiki_races_ad;
DROP TRIGGER IF EXISTS trg_wiki_races_au;
DROP TRIGGER IF EXISTS trg_wiki_races_ai;
DROP TRIGGER IF EXISTS trg_wiki_occs_ad;
DROP TRIGGER IF EXISTS trg_wiki_occs_au;
DROP TRIGGER IF EXISTS trg_wiki_occs_ai;

DROP INDEX IF EXISTS idx_wiki_change_logs_pending;
DROP INDEX IF EXISTS idx_wiki_inconsistencies_ev_b;
DROP INDEX IF EXISTS idx_wiki_inconsistencies_ev_a;
DROP INDEX IF EXISTS idx_wiki_inconsistencies_entity_b;
DROP INDEX IF EXISTS idx_wiki_inconsistencies_entity_a;
DROP INDEX IF EXISTS idx_wiki_inconsistencies_sev_kind;
DROP INDEX IF EXISTS idx_wiki_first_links_terminal;
DROP INDEX IF EXISTS idx_wiki_first_links_target;
DROP INDEX IF EXISTS idx_wiki_entity_groups_entity;
DROP INDEX IF EXISTS idx_wiki_entity_groups_group_primary;

DROP TABLE IF EXISTS wiki_graph_snapshots;
DROP TABLE IF EXISTS wiki_change_logs;
DROP TABLE IF EXISTS wiki_inconsistencies;
DROP TABLE IF EXISTS wiki_first_links;
DROP TABLE IF EXISTS wiki_entity_groups;
DROP TABLE IF EXISTS wiki_subject_groups;

DELETE FROM schema_migrations WHERE version = '005';
