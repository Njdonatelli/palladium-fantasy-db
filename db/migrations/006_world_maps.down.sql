-- Rollback Migration 006: Layer 5 — Palladium World Cartographic Atlas

PRAGMA foreign_keys = ON;

DROP INDEX IF EXISTS idx_world_map_locations_loc;
DROP INDEX IF EXISTS idx_world_map_locations_map;
DROP INDEX IF EXISTS idx_world_maps_master_page;
DROP INDEX IF EXISTS idx_world_maps_book_mp;
DROP INDEX IF EXISTS idx_world_maps_region_tier;
DROP INDEX IF EXISTS idx_world_maps_spatial_bbox;
DROP INDEX IF EXISTS idx_world_regions_parent_sort;

DROP TABLE IF EXISTS world_map_locations;
DROP TABLE IF EXISTS world_maps;
DROP TABLE IF EXISTS world_regions;

DELETE FROM schema_migrations WHERE version = '006_world_maps';
