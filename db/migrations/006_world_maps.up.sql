-- Migration 006: Layer 5 — Palladium World Cartographic Atlas & PCRS-1 Coordinate System
-- Normalized 3NF/BCNF tables anchoring every map across B01..B27 to book_pages and locations.

PRAGMA foreign_keys = ON;

-- ============================================================================
-- LAYER 5: WORLD ATLAS, REGIONS & AGGREGATED MAPS (PCRS-1 COORDINATE SYSTEM)
-- ============================================================================

CREATE TABLE world_regions (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    region_kind TEXT NOT NULL,
    parent_slug TEXT,
    min_x_mi REAL NOT NULL,
    min_y_mi REAL NOT NULL,
    max_x_mi REAL NOT NULL,
    max_y_mi REAL NOT NULL,
    center_x_mi REAL NOT NULL,
    center_y_mi REAL NOT NULL,
    biome TEXT NOT NULL,
    scale_note TEXT,
    summary TEXT NOT NULL,
    polygon_json TEXT NOT NULL,
    color_hex TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (parent_slug) REFERENCES world_regions(slug) ON DELETE SET NULL,
    CHECK (region_kind IN ('continent_region', 'kingdom_empire', 'wilderness', 'island_group', 'sea_ocean', 'mountain_range', 'polar_ice', 'extradimensional')),
    CHECK (max_x_mi >= min_x_mi AND max_y_mi >= min_y_mi),
    CHECK (center_x_mi >= min_x_mi AND center_x_mi <= max_x_mi),
    CHECK (center_y_mi >= min_y_mi AND center_y_mi <= max_y_mi),
    CHECK (color_hex GLOB '#[0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f]'),
    CHECK (sort_order >= 0)
);

CREATE TABLE world_maps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    book_code TEXT NOT NULL,
    master_page INTEGER NOT NULL,
    master_ref TEXT NOT NULL,
    src_pdf_page INTEGER NOT NULL,
    printed_page INTEGER,
    edition TEXT NOT NULL,
    scale_tier TEXT NOT NULL,
    map_style TEXT NOT NULL,
    printed_scale_text TEXT,
    is_color INTEGER NOT NULL DEFAULT 0,
    is_landscape INTEGER NOT NULL DEFAULT 0,
    region_slug TEXT NOT NULL,
    min_x_mi REAL NOT NULL,
    min_y_mi REAL NOT NULL,
    max_x_mi REAL NOT NULL,
    max_y_mi REAL NOT NULL,
    center_x_mi REAL NOT NULL,
    center_y_mi REAL NOT NULL,
    coord_confidence TEXT NOT NULL,
    quad_code TEXT NOT NULL,
    notes TEXT,
    raw_excerpt TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (book_code) REFERENCES sources(book_code) ON DELETE RESTRICT,
    FOREIGN KEY (master_page) REFERENCES book_pages(master_page) ON DELETE RESTRICT,
    FOREIGN KEY (region_slug) REFERENCES world_regions(slug) ON DELETE RESTRICT,
    UNIQUE (master_page, slug),
    CHECK (master_ref GLOB 'M-[0-9][0-9][0-9][0-9]'),
    CHECK (src_pdf_page >= 1),
    CHECK (printed_page IS NULL OR printed_page >= 1),
    CHECK (edition IN ('2e', '1e', '1e_revised')),
    CHECK (scale_tier IN ('world', 'regional', 'local_area', 'city_town', 'dungeon_interior', 'extradimensional')),
    CHECK (map_style IN ('overland', 'city_plan', 'floor_plan', 'nautical', 'topographic', 'demographic', 'planar')),
    CHECK (is_color IN (0, 1)),
    CHECK (is_landscape IN (0, 1)),
    CHECK (max_x_mi >= min_x_mi AND max_y_mi >= min_y_mi),
    CHECK (center_x_mi >= min_x_mi AND center_x_mi <= max_x_mi),
    CHECK (center_y_mi >= min_y_mi AND center_y_mi <= max_y_mi),
    CHECK (coord_confidence IN ('exact_printed', 'region_anchored', 'estimated_lore', 'planar_nonspatial'))
);

CREATE TABLE world_map_locations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    map_slug TEXT NOT NULL,
    location_slug TEXT NOT NULL,
    match_kind TEXT NOT NULL DEFAULT 'depicted',
    FOREIGN KEY (map_slug) REFERENCES world_maps(slug) ON DELETE CASCADE,
    FOREIGN KEY (location_slug) REFERENCES locations(slug) ON DELETE CASCADE,
    UNIQUE (map_slug, location_slug),
    CHECK (match_kind IN ('primary_subject', 'depicted', 'region_contains'))
);

CREATE INDEX idx_world_regions_parent_sort ON world_regions (parent_slug, sort_order);
CREATE INDEX idx_world_maps_spatial_bbox ON world_maps (scale_tier, min_x_mi, max_x_mi, min_y_mi, max_y_mi);
CREATE INDEX idx_world_maps_region_tier ON world_maps (region_slug, scale_tier, title);
CREATE INDEX idx_world_maps_book_mp ON world_maps (book_code, master_page);
CREATE INDEX idx_world_maps_master_page ON world_maps (master_page);
CREATE INDEX idx_world_map_locations_map ON world_map_locations (map_slug, match_kind);
CREATE INDEX idx_world_map_locations_loc ON world_map_locations (location_slug);

INSERT OR IGNORE INTO schema_migrations (version, description)
VALUES ('006_world_maps', 'Layer 5: World regions, aggregated cartographic atlas (PCRS-1), and map-location links');
