-- Migration 007: true-scale map footprints and numbered key labels placed on map plates.
-- Applied by etl/15_calibrate_maps_and_labels.py (idempotent).

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS world_map_labels (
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
CREATE INDEX IF NOT EXISTS idx_world_map_labels_map ON world_map_labels(map_slug, n);
CREATE INDEX IF NOT EXISTS idx_world_map_labels_entity ON world_map_labels(entity_type, entity_slug);

INSERT OR IGNORE INTO schema_migrations (version, description)
VALUES ('007_map_calibration_labels', 'True-scale map footprints (world_maps.footprint_source) and numbered plate labels linked to articles');
