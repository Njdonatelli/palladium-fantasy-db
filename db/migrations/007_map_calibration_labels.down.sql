-- Rollback Migration 007. Footprint columns on world_maps are restored by re-running etl/12.
DROP INDEX IF EXISTS idx_world_map_labels_entity;
DROP INDEX IF EXISTS idx_world_map_labels_map;
DROP TABLE IF EXISTS world_map_labels;
DELETE FROM schema_migrations WHERE version = '007_map_calibration_labels';
