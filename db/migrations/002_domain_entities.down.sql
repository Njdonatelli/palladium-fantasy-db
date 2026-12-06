-- Migration 002 DOWN: Roll back domain entity tables
PRAGMA foreign_keys = ON;

DROP INDEX IF EXISTS idx_rules_category_name;
DROP INDEX IF EXISTS idx_rules_master_page_end;
DROP INDEX IF EXISTS idx_rules_master_page;
DROP INDEX IF EXISTS idx_locations_type_region_name;
DROP INDEX IF EXISTS idx_locations_master_page_end;
DROP INDEX IF EXISTS idx_locations_master_page;
DROP INDEX IF EXISTS idx_deities_pantheon_rank_name;
DROP INDEX IF EXISTS idx_deities_master_page_end;
DROP INDEX IF EXISTS idx_deities_master_page;
DROP INDEX IF EXISTS idx_items_type_sub_cost_name;
DROP INDEX IF EXISTS idx_items_master_page_end;
DROP INDEX IF EXISTS idx_items_master_page;
DROP INDEX IF EXISTS idx_skills_cat_wp_name;
DROP INDEX IF EXISTS idx_skills_master_page_end;
DROP INDEX IF EXISTS idx_skills_master_page;
DROP INDEX IF EXISTS idx_psionics_cat_isp_name;
DROP INDEX IF EXISTS idx_psionics_master_page_end;
DROP INDEX IF EXISTS idx_psionics_master_page;
DROP INDEX IF EXISTS idx_spells_trad_lvl_ppe_name;
DROP INDEX IF EXISTS idx_spells_master_page_end;
DROP INDEX IF EXISTS idx_spells_master_page;
DROP INDEX IF EXISTS idx_creatures_type_leak_name;
DROP INDEX IF EXISTS idx_creatures_master_page_end;
DROP INDEX IF EXISTS idx_creatures_master_page;
DROP INDEX IF EXISTS idx_races_type_leak_name;
DROP INDEX IF EXISTS idx_races_master_page_end;
DROP INDEX IF EXISTS idx_races_master_page;
DROP INDEX IF EXISTS idx_occs_cat_npc_leak_name;
DROP INDEX IF EXISTS idx_occs_master_page_end;
DROP INDEX IF EXISTS idx_occs_master_page;

DROP TABLE IF EXISTS rules;
DROP TABLE IF EXISTS locations;
DROP TABLE IF EXISTS deities;
DROP TABLE IF EXISTS items;
DROP TABLE IF EXISTS skills;
DROP TABLE IF EXISTS psionics;
DROP TABLE IF EXISTS spells;
DROP TABLE IF EXISTS creatures;
DROP TABLE IF EXISTS races;
DROP TABLE IF EXISTS occs;

DELETE FROM schema_migrations WHERE version = '002';
