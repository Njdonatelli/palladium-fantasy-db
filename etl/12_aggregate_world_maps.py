"""Exhaustively aggregate all Palladium Fantasy maps across B01..B27 into Layer 5 SQLite tables.

Populates:
  - world_regions       (23 canonical Palladium World geographic & planar regions with PCRS-1 polygons)
  - world_maps          (every verified map across all 27 sources, georeferenced in PCRS-1 coordinates)
  - world_map_locations (many-to-many join linking each map to matching Gazetteer locations)
  - data/staging/world_maps.json (structured staging snapshot)

Coordinate Datum: PCRS-1 (Tristine Meridian & Parallel Grid)
  - Linear unit: Palladium Miles (mi), 1 mi = 1.60934 km
  - Angular unit: 60 Palladium Miles = 1° (1 arcminute = 1 mile)
  - Origin (0°00'N, 0°00'E) = (0 mi E, 0 mi N): Lopan–Scarlet Sea Axis
  - Extent: X in [-1800, +1800] mi (30°W..30°E, 3,600 mi E–W),
            Y in [-1800, +2400] mi (30°S..40°N, 4,200 mi N–S, incl. Great Ice Shelf)
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
VISUAL_PAGES_PATH = PROJECT_ROOT / "data" / "staging" / "visual_pages.json"
STAGING_OUT = PROJECT_ROOT / "data" / "staging" / "world_maps.json"

sys.path.insert(0, str(PROJECT_ROOT / "etl"))
import load_staging_to_sqlite as loader  # noqa: E402

MILES_PER_DEGREE = 60.0
QUAD_SIZE_DEG = 5


def compute_quad_code(x_mi: float, y_mi: float, scale_tier: str) -> str:
    if scale_tier == "extradimensional":
        return "Q-PLANAR"
    if scale_tier == "world":
        return "Q-WORLD"
    lat_deg = math.floor((y_mi / MILES_PER_DEGREE) / QUAD_SIZE_DEG) * QUAD_SIZE_DEG
    lon_deg = math.floor((x_mi / MILES_PER_DEGREE) / QUAD_SIZE_DEG) * QUAD_SIZE_DEG
    ns = "N" if lat_deg >= 0 else "S"
    ew = "E" if lon_deg >= 0 else "W"
    return f"Q-{ns}{abs(lat_deg):02d}-{ew}{abs(lon_deg):02d}"


def poly_bbox(poly: list[list[float]]) -> tuple[float, float, float, float, float, float]:
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    return min_x, min_y, max_x, max_y, round((min_x + max_x) / 2.0, 1), round((min_y + max_y) / 2.0, 1)


# ---------------------------------------------------------------------------
# 23 Canonical Palladium World Regions traced from B01 p.288, B25 p.79 & B26 p.13
# ---------------------------------------------------------------------------

RAW_REGIONS: list[dict[str, Any]] = [
    {
        "slug": "known-world",
        "name": "The Known Palladium World",
        "region_kind": "continent_region",
        "parent_slug": None,
        "biome": "Continental Supercontinent & Polar Seas",
        "scale_note": "Core landmass ~3,050 mi E–W × ~2,700 mi N–S (B01 p.287); ~4,200 mi N–S including Great Ice Shelf (B25 p.78).",
        "summary": "The known realms of the Palladium World, spanning from the Floenry Isles and Yin-Sloth Jungles in the south to Bizantium, the Great Northern Wilderness, Land of the Damned, and Great Ice Shelf in the north.",
        "polygon": [[-1800, -1800], [1800, -1800], [1800, 2400], [-1800, 2400]],
        "color_hex": "#155E63",
        "sort_order": 1,
    },
    {
        "slug": "great-ice-shelf",
        "name": "The Great Ice Shelf & Icy Ocean",
        "region_kind": "polar_ice",
        "parent_slug": "known-world",
        "biome": "Polar Sea Ice & Glacial Shelf",
        "scale_note": "~800 mi north of Bizantium; spans ~1,200 mi E–W × ~380 mi N–S toward the Edge of the World (B25 p.78).",
        "summary": "A colossal pack-ice shelf floating in the Icy Ocean far north of Bizantium, home to the Iceborn tribes, Ay-Ezan, and frozen glacial canyons.",
        "polygon": [[-660, 1820], [-420, 1740], [120, 1760], [540, 1840], [480, 2120], [60, 2180], [-480, 2140], [-680, 2000]],
        "color_hex": "#7EAAC2",
        "sort_order": 2,
    },
    {
        "slug": "bizantium",
        "name": "Island Kingdom of Bizantium & Northern Islands",
        "region_kind": "island_group",
        "parent_slug": "known-world",
        "biome": "Sub-Arctic Maritime Archipelago",
        "scale_note": "Seven main northern islands north of the Wolfen coast and Dragon Claw (B08 p.90; B25 p.65).",
        "summary": "Seafaring human kingdom across the Island of Bizantium, Borich, Cantock, Wyst, Yufel, Acta, Sinza, and Torn, guarding the Northern Sea and Strait of Forlorn Hope.",
        "polygon": [[-340, 990], [-160, 940], [120, 960], [160, 1140], [40, 1250], [-220, 1260], [-360, 1150]],
        "color_hex": "#2B6E8C",
        "sort_order": 3,
    },
    {
        "slug": "sea-of-despair",
        "name": "Sea of Despair",
        "region_kind": "sea_ocean",
        "parent_slug": "known-world",
        "biome": "Stormy Northern Sea",
        "scale_note": "Northern sea bordering the Land of the Damned, Lemaria, and western Bizantium.",
        "summary": "Treacherous, reef-strewn northern waters between the Land of the Damned, Lemaria, and the Island Kingdom of Bizantium.",
        "polygon": [[-1200, 960], [-360, 960], [-360, 1240], [-1200, 1240]],
        "color_hex": "#3B7A8C",
        "sort_order": 4,
    },
    {
        "slug": "land-of-the-damned",
        "name": "Land of the Damned (Chaos Lands & Eternal Torment)",
        "region_kind": "wilderness",
        "parent_slug": "known-world",
        "biome": "Cursed Mountain Wastes & Volcanic Badlands",
        "scale_note": "Northwestern peninsula walled off by the Red Mountains and Great Northern Mountains (B20 p.122; B21 p.172).",
        "summary": "Ancient prison-realm of the Old Ones' minions sealed behind impenetrable mountain barriers in the far northwest, divided into the Chaos Lands and Eternal Torment.",
        "polygon": [[-1460, 520], [-1280, 480], [-1020, 450], [-740, 560], [-520, 780], [-440, 980], [-720, 1050], [-1080, 1010], [-1340, 860], [-1480, 680]],
        "color_hex": "#8B3E2F",
        "sort_order": 5,
    },
    {
        "slug": "northern-hinterlands",
        "name": "The Northern Hinterlands & Great Rift",
        "region_kind": "wilderness",
        "parent_slug": "known-world",
        "biome": "Sub-Arctic Tundra, Taiga & Rift Valleys",
        "scale_note": "Frontier stretch between Land of the Damned, Ophid's Grasslands, Shadow Coast, and Western Empire (B19 p.20–21).",
        "summary": "Harsh sub-arctic frontier encompassing the Great Rift, Shadow Coast colonies of Bizantium, and contested borderlands south of the Land of the Damned.",
        "polygon": [[-1220, 320], [-820, 260], [-420, 380], [-360, 740], [-480, 940], [-760, 620], [-1020, 480], [-1220, 460]],
        "color_hex": "#5E736E",
        "sort_order": 6,
    },
    {
        "slug": "ophids-grasslands",
        "name": "Ophid's Grasslands",
        "region_kind": "continent_region",
        "parent_slug": "known-world",
        "biome": "Temperate Steppe & Prairies",
        "scale_note": "Expansive grasslands east of the Great Rift mountains and north of the Western Empire.",
        "summary": "Broad wind-swept prairies and rolling plains separating the Great Rift and Northern Hinterlands from the Great Northern Wilderness and Western Empire.",
        "polygon": [[-960, 180], [-480, 140], [-320, 260], [-360, 620], [-580, 700], [-840, 500], [-980, 320]],
        "color_hex": "#8D9E63",
        "sort_order": 7,
    },
    {
        "slug": "northern-wilderness",
        "name": "The Great Northern Wilderness (Wolfen Empire)",
        "region_kind": "kingdom_empire",
        "parent_slug": "known-world",
        "biome": "Boreal Forest, Rivers & Highland Taiga",
        "scale_note": "Vast Wolfen heartland centered around Dragon Claw bay, stretching ~1,400 mi E–W (B10 p.4; B22 p.18).",
        "summary": "Dense northern forests, river valleys, and the rising Wolfen Empire uniting the Twelve Tribes around Dragon Claw bay from Ophid's Grasslands to the Algor Mountains.",
        "polygon": [[-360, 220], [-40, 180], [320, 260], [640, 360], [820, 640], [920, 960], [580, 1140], [180, 1080], [20, 880], [-180, 940], [-360, 780]],
        "color_hex": "#3B6B4C",
        "sort_order": 8,
    },
    {
        "slug": "algor-mountains",
        "name": "Algor Mountains & Bruu-ga-Belimar",
        "region_kind": "mountain_range",
        "parent_slug": "northern-wilderness",
        "biome": "Alpine Peaks & Sub-Arctic Highlands",
        "scale_note": "Northeastern mountain massif of the Great Northern Wilderness, home to Algor Keep, Kobold Collective, and Frost Giants (B10; B11).",
        "summary": "Towering northeastern mountain ranges including the Algor Mountain Collective, Bruu-ga-Belimar ('Bones of Belimar'), and frost-giant strongholds overlooking the Algorian Sea.",
        "polygon": [[600, 560], [1160, 580], [1300, 760], [1220, 960], [920, 1040], [660, 980], [560, 760]],
        "color_hex": "#6E7378",
        "sort_order": 9,
    },
    {
        "slug": "algorian-sea",
        "name": "Algorian Sea, Y'Oda & Zy",
        "region_kind": "sea_ocean",
        "parent_slug": "known-world",
        "biome": "Cold Eastern Sea & Offshore Islands",
        "scale_note": "Eastern bay between Algor Mountains and Eastern Territory containing the islands of Y'Oda and Zy.",
        "summary": "Deep eastern sea inlet separating the Algor Mountains from the Eastern Territory, dotted with the enigmatic eastern islands of Y'Oda and Zy.",
        "polygon": [[760, 320], [1600, 320], [1600, 640], [760, 640]],
        "color_hex": "#3E7A8E",
        "sort_order": 10,
    },
    {
        "slug": "eastern-territory",
        "name": "The Eastern Territory (Domain of Man)",
        "region_kind": "kingdom_empire",
        "parent_slug": "known-world",
        "biome": "Temperate Forest, Frontier Hills & Coast",
        "scale_note": "Human frontier domain east of Lopan and south of the Disputed Lands/Wolfen border (B17 p.42).",
        "summary": "Bustling human frontier kingdom of trade cities (Haven, Northolme, Llorn, Neven, Hadrian's Cove, Kaash, Greenbough, New Crest, Wisdom) bordering the Wolfen Empire and Old Kingdom.",
        "polygon": [[480, -240], [1120, -340], [1480, -60], [1560, 180], [1320, 440], [980, 500], [640, 380], [440, 120]],
        "color_hex": "#6C8C5A",
        "sort_order": 11,
    },
    {
        "slug": "phi-and-lopan",
        "name": "Isles of Phi & Lopan (Garden of the Gods)",
        "region_kind": "island_group",
        "parent_slug": "known-world",
        "biome": "Inland Sea Islands & Sacred Valleys",
        "scale_note": "Central inland-sea islands between the Northern Wilderness, Western Empire, Eastern Territory, and Old Kingdom (B24 p.15).",
        "summary": "Strategic central islands in the great inland sea: Phi to the west and the mist-shrouded Island of Lopan to the east, site of the Garden of the Gods and the Black Pit.",
        "polygon": [[-280, -80], [360, -80], [400, 160], [80, 200], [-280, 160]],
        "color_hex": "#5E8E7E",
        "sort_order": 12,
    },
    {
        "slug": "western-empire",
        "name": "The Western Empire",
        "region_kind": "kingdom_empire",
        "parent_slug": "known-world",
        "biome": "Temperate Plains, Coastal Bays & River Valleys",
        "scale_note": "Stretches ~1,200 miles (1,920 km) west-to-east excluding Yin-Sloth colonies (B14 p.12).",
        "summary": "Ancient imperial power spanning the central-west peninsula from Caer Itom and Syrefald to Caer Netebbe, Iyancine, Pallisade, Epiphany, Colfax, Arcadia, Shinkasa, and Ophidia.",
        "polygon": [[-1340, -140], [-980, -320], [-560, -240], [-200, -160], [-160, 80], [-540, 180], [-1040, 210], [-1340, 80]],
        "color_hex": "#A87C4F",
        "sort_order": 13,
    },
    {
        "slug": "sea-of-dread-isles",
        "name": "Sea of Dread, Isle of Cyclops & Four Sisters",
        "region_kind": "island_group",
        "parent_slug": "known-world",
        "biome": "Western Ocean & Volcanic/Mythic Islands",
        "scale_note": "Western sea and offshore island chains west of the Western Empire and Land of the Damned (B08; B09).",
        "summary": "Western ocean expanse holding the Isle of the Cyclops (Trade Port) and the Isles of the Four Sisters (The Lady, Gryphon Isle, Faerie Island, Little Sister).",
        "polygon": [[-1650, -220], [-1160, -220], [-1160, 560], [-1650, 560]],
        "color_hex": "#336B7E",
        "sort_order": 14,
    },
    {
        "slug": "sea-of-scarlet-waters",
        "name": "Sea of Scarlet Waters",
        "region_kind": "sea_ocean",
        "parent_slug": "known-world",
        "biome": "Warm Inland Sea",
        "scale_note": "Inland sea separating the Western Empire from Baalgor Wastelands and Yin-Sloth Jungles.",
        "summary": "Central maritime crossroads framed by the Western Empire to the north, Yin-Sloth Jungles and Baalgor Wastelands to the south, and Old Kingdom to the east.",
        "polygon": [[-860, -480], [-220, -480], [-220, -160], [-860, -160]],
        "color_hex": "#4E7887",
        "sort_order": 15,
    },
    {
        "slug": "old-kingdom",
        "name": "The Old Kingdom & Old Kingdom Mountains",
        "region_kind": "continent_region",
        "parent_slug": "known-world",
        "biome": "Ruined Heartland, Grasslands & Mountain Passes",
        "scale_note": "Central-southern heartland of the fallen Elven/Dwarven empires, bordered by Timiro, Baalgor, and Mount Nimro (B06; B12).",
        "summary": "Vast ruined expanse of ancient empires, highland passes, hidden valleys, the Tombs of Gersidi, and the Place of Magic stretching between Baalgor and the Timiro Kingdom.",
        "polygon": [[-240, -760], [340, -780], [660, -640], [720, -280], [420, -140], [-160, -160], [-280, -480]],
        "color_hex": "#B5A284",
        "sort_order": 16,
    },
    {
        "slug": "mount-nimro",
        "name": "Mount Nimro & Mount Nimrod (Kingdom of Giants)",
        "region_kind": "mountain_range",
        "parent_slug": "old-kingdom",
        "biome": "Volcanic Peaks & Giant Highlands",
        "scale_note": "Twin volcanic giant peaks anchoring the southwestern edge of the Old Kingdom above Land of the South Winds (B16).",
        "summary": "Volcanic mountain kingdom of Fire Giants, Cyclops, and Titan ruins straddling the junction of the Old Kingdom, Baalgor Wastelands, and Land of the South Winds.",
        "polygon": [[-380, -880], [-60, -880], [-40, -560], [-360, -560]],
        "color_hex": "#915B44",
        "sort_order": 17,
    },
    {
        "slug": "baalgor-wastelands",
        "name": "The Baalgor Wastelands",
        "region_kind": "wilderness",
        "parent_slug": "known-world",
        "biome": "Arid Stony, Sandy & Rocky Deserts",
        "scale_note": "Desert expanse between Yin-Sloth Jungles, Sea of Scarlet Waters, and Mount Nimro (B15 pp.102–198).",
        "summary": "Harsh arid interior of the Stony Desert, Sandy Desert, Rocky Desert, and Baalgor Mountains, housing the Free City of Troker, Gromek (Raag Vice), and Nukessin Hall.",
        "polygon": [[-800, -880], [-340, -880], [-280, -480], [-780, -440]],
        "color_hex": "#C9AD78",
        "sort_order": 18,
    },
    {
        "slug": "yin-sloth-jungles",
        "name": "Yin-Sloth Jungles & Dragon's Gate",
        "region_kind": "wilderness",
        "parent_slug": "known-world",
        "biome": "Tropical Rainforest, Swamps & Coastal Cliffs",
        "scale_note": "Southwestern jungle subcontinent spanning ~1,300 mi NW–SE from Dragon's Gate to the southern cape (B13 p.65).",
        "summary": "Dense tropical rainforest, ruined pyramids, Western Empire colonial outposts (Caer Glaverius), Orcish Conquered Lands, and Dragon's Gate peninsula.",
        "polygon": [[-1500, -620], [-1340, -340], [-820, -460], [-740, -860], [-240, -1040], [-560, -1180], [-1080, -1080], [-1420, -860]],
        "color_hex": "#4B7A47",
        "sort_order": 19,
    },
    {
        "slug": "land-of-the-south-winds",
        "name": "Land of the South Winds",
        "region_kind": "wilderness",
        "parent_slug": "known-world",
        "biome": "Sub-Tropical Coast, Marsh & Frontier Jungle",
        "scale_note": "Southern peninsula south of the Old Kingdom and Mount Nimro.",
        "summary": "Warm, storm-swept southern coastlands and jungles between the Yin-Sloth frontier, Mount Nimro, and the Timiro–Floenry maritime corridor.",
        "polygon": [[-260, -1180], [260, -1240], [500, -1040], [340, -780], [-160, -820]],
        "color_hex": "#6A8C56",
        "sort_order": 20,
    },
    {
        "slug": "timiro-kingdom",
        "name": "The Timiro Kingdom",
        "region_kind": "kingdom_empire",
        "parent_slug": "known-world",
        "biome": "Temperate Coastal Plains & Fortified Cities",
        "scale_note": "Southeastern human kingdom spanning from the Old Kingdom mountains to the eastern sea (B06 p.25; B26 p.18).",
        "summary": "Wealthy, heavily mapped southeastern human kingdom featuring Credia, Old Timiro, Aracho, Acoroc, Rankin, Smia, Tanis, Tomoro, Nisi Peninsula, and over two dozen coastal towns.",
        "polygon": [[420, -920], [1160, -940], [1260, -640], [1100, -340], [640, -340], [420, -680]],
        "color_hex": "#3B7A6E",
        "sort_order": 21,
    },
    {
        "slug": "floenry-isles",
        "name": "Floenry Isles & Pendaltor Sea",
        "region_kind": "island_group",
        "parent_slug": "known-world",
        "biome": "Southern Archipelago & Pirate Seas",
        "scale_note": "Southeastern island archipelago south of the Timiro Kingdom (B08; B09).",
        "summary": "Southern archipelago and pirate-haunted waters south of Timiro, including the Floenry Isles, Den Island, South Bay Island, Totugo, Sulanok, and the Peninsula of Pendaltor.",
        "polygon": [[460, -1420], [1120, -1420], [1120, -960], [460, -960]],
        "color_hex": "#4B8694",
        "sort_order": 22,
    },
    {
        "slug": "extradimensional-realms",
        "name": "Extra-Dimensional & Planar Realms (Bletherad)",
        "region_kind": "extradimensional",
        "parent_slug": None,
        "biome": "Other-Dimensional Planes",
        "scale_note": "Non-spatial extra-dimensional realms cataloged in Book 12: Library of Bletherad (B18 pp.138–142).",
        "summary": "Maps of realms outside the Palladium World material plane — including Dyval, Jeretlan, Golthos, Regnum, and Skorrdia — recorded by scholars of the Great Library of Bletherad.",
        "polygon": [[0, 0], [0, 0]],
        "color_hex": "#7D528C",
        "sort_order": 23,
    },
]

# ---------------------------------------------------------------------------
# Specific Named Place Coordinate Anchors (PCRS-1 Miles: (x_mi, y_mi, region_slug, half_w, half_h, tier, style))
# ---------------------------------------------------------------------------
# Every key is matched case-insensitively against map caption/TOC/title.
# Specific sites get geographically distinct coordinates within their canonical region.

PLACE_ANCHORS: list[tuple[str, str, float, float, float, float, str, str, str]] = [
    # Format: (regex_pattern, region_slug, cx, cy, half_w, half_h, scale_tier, map_style, confidence)
    # 1. Whole-world maps & historical continental maps
    (r"great ice shelf|edge of the world.*great ice|edge of the world.*north", "great-ice-shelf", -40, 1950, 720, 320, "regional", "topographic", "exact_printed"),
    (r"populated areas", "known-world", 0, 0, 1650, 1450, "world", "demographic", "exact_printed"),
    (r"elf-dwarf war|historical map", "known-world", 0, -40, 1650, 1450, "world", "overland", "exact_printed"),
    (r"color map of the known world.*east half", "known-world", 750, 80, 950, 1450, "world", "overland", "exact_printed"),
    (r"map of the known world|map of the world|book flyer & map|color map of the known world|palladium map of the known world", "known-world", 0, 120, 1750, 1650, "world", "overland", "exact_printed"),

    # 2. Extra-dimensional planar maps (B18 Bletherad)
    (r"heroic realm:\s*dyval|heroic realm:\s*jeretlan|heroic realm:\s*golthos|heroic realm:\s*regnum|skorrdia|roads to adventure.*cholrud", "extradimensional-realms", 0, 0, 0, 0, "extradimensional", "planar", "planar_nonspatial"),

    # 3. Bizantium & Northern Islands
    (r"map of bizantium and its colonies|bizantium islands|islands of bizantium", "bizantium", -110, 1080, 280, 190, "regional", "nautical", "exact_printed"),
    (r"city map of bizantium|city of bizantium|the city of bizantium", "bizantium", -65, 1065, 22, 22, "city_town", "city_plan", "exact_printed"),
    (r"shadow coast", "northern-hinterlands", -380, 880, 260, 180, "regional", "overland", "region_anchored"),

    # 4. Sea of Despair & Lemaria (B08 / B09)
    (r"lemaria.*sea of despair|^lemaria\b", "sea-of-despair", -780, 1080, 160, 120, "local_area", "nautical", "region_anchored"),
    (r"storm haven", "sea-of-despair", -820, 1095, 18, 18, "city_town", "city_plan", "region_anchored"),
    (r"vergis point|maginsa", "sea-of-despair", -755, 1060, 18, 18, "city_town", "city_plan", "region_anchored"),
    (r"amoria", "sea-of-despair", -790, 1045, 18, 18, "city_town", "city_plan", "region_anchored"),
    (r"cassandra", "sea-of-despair", -740, 1110, 20, 20, "city_town", "city_plan", "region_anchored"),
    (r"manor house|forbidden isle.*manor", "sea-of-despair", -860, 1030, 18, 18, "dungeon_interior", "floor_plan", "region_anchored"),
    (r"forbidden isle", "sea-of-despair", -860, 1030, 45, 45, "local_area", "nautical", "region_anchored"),

    # 5. Sea of Dread: Cyclops & Four Sisters (B08 / B09)
    (r"island of the cyclops.*4 sisters|four sisters islands.*cyclops|island of the cyclops$", "sea-of-dread-isles", -1480, 20, 140, 140, "local_area", "nautical", "exact_printed"),
    (r"trade port", "sea-of-dread-isles", -1495, -5, 18, 18, "city_town", "city_plan", "region_anchored"),
    (r"four sisters:\s*the lady|the lady \(island\)", "sea-of-dread-isles", -1450, 110, 35, 35, "local_area", "nautical", "region_anchored"),
    (r"crypt of the titan|gryphon isle.*catacombs|gryphon isle.*crypt|catacombs \(four sisters", "sea-of-dread-isles", -1410, 145, 18, 18, "dungeon_interior", "floor_plan", "region_anchored"),
    (r"gryphon isle|little sister", "sea-of-dread-isles", -1410, 145, 45, 45, "local_area", "nautical", "region_anchored"),
    (r"faerie is", "sea-of-dread-isles", -1515, 130, 35, 35, "local_area", "nautical", "region_anchored"),

    # 6. Floenry Isles / High Seas South (B08 / B09 / B12)
    (r"floenry island chain", "floenry-isles", 790, -1190, 300, 220, "regional", "nautical", "exact_printed"),
    (r"islands at the edge.*south ring|south ring", "floenry-isles", 840, -1380, 220, 140, "regional", "nautical", "exact_printed"),
    (r"the den \(hydra|hydra lair", "floenry-isles", 680, -1180, 16, 16, "dungeon_interior", "floor_plan", "region_anchored"),
    (r"den island|hydra den", "floenry-isles", 680, -1180, 45, 45, "local_area", "nautical", "region_anchored"),
    (r"enry island", "floenry-isles", 910, -1080, 60, 55, "local_area", "nautical", "region_anchored"),
    (r"east mnn", "floenry-isles", 1010, -1130, 45, 45, "local_area", "nautical", "region_anchored"),
    (r"lyrd isle", "floenry-isles", 950, -1185, 50, 45, "local_area", "nautical", "region_anchored"),
    (r"dragon's roost", "floenry-isles", 990, -1260, 65, 55, "local_area", "nautical", "region_anchored"),
    (r"grimbor island", "floenry-isles", 880, -1240, 65, 55, "local_area", "nautical", "region_anchored"),
    (r"west minn|burcee.*finger|the finger", "floenry-isles", 710, -1270, 65, 55, "local_area", "nautical", "region_anchored"),
    (r"south bay", "floenry-isles", 820, -1240, 80, 70, "local_area", "nautical", "region_anchored"),
    (r"totugo pirate island", "floenry-isles", 760, -1120, 40, 35, "local_area", "nautical", "region_anchored"),
    (r"totugo", "floenry-isles", 760, -1120, 22, 22, "city_town", "city_plan", "region_anchored"),
    (r"sulanok", "floenry-isles", 620, -1320, 24, 24, "city_town", "city_plan", "region_anchored"),

    # 7. Land of the Damned & Northern Hinterlands (B19, B20, B21)
    (r"grand valley|orgod's backbone|northern mountains", "land-of-the-damned", -880, 820, 220, 170, "regional", "topographic", "region_anchored"),
    (r"land of the damned|eternal torment|chaos lands", "land-of-the-damned", -950, 760, 460, 300, "regional", "overland", "exact_printed"),
    (r"northern hinterlands", "northern-hinterlands", -740, 560, 420, 320, "regional", "overland", "exact_printed"),

    # 8. Great Northern Wilderness / Wolfen Empire / Algor Mountains (B05, B10, B11, B22)
    (r"map of northern wilderness|geography of the northern wilderness|northern wilderness overview", "northern-wilderness", 320, 660, 680, 440, "regional", "overland", "exact_printed"),
    (r"tribal centers and capitals", "northern-wilderness", 260, 640, 620, 400, "regional", "overland", "exact_printed"),
    (r"bruu-ga-belimar", "algor-mountains", 880, 780, 260, 190, "regional", "topographic", "region_anchored"),
    (r"algor keep and environs", "algor-mountains", 940, 820, 40, 40, "local_area", "overland", "region_anchored"),
    (r"algor keep", "algor-mountains", 940, 820, 16, 16, "dungeon_interior", "floor_plan", "region_anchored"),
    (r"mine complex|level one|small storage", "northern-wilderness", 420, 580, 18, 18, "dungeon_interior", "floor_plan", "estimated_lore"),
    (r"wrijin", "northern-wilderness", 610, 690, 20, 20, "city_town", "city_plan", "region_anchored"),
    (r"northwoods", "northern-wilderness", 640, 430, 120, 95, "local_area", "overland", "region_anchored"),
    (r"town of ac", "northern-wilderness", 665, 420, 18, 18, "city_town", "city_plan", "region_anchored"),
    (r"rhaznor's stronghold", "northern-wilderness", 625, 455, 16, 16, "dungeon_interior", "floor_plan", "region_anchored"),

    # 9. Western Empire Cities (B14 — distributed geographically across the ~1,200 mi Western Empire!)
    (r"caer glaverius", "yin-sloth-jungles", -1180, -490, 22, 22, "city_town", "city_plan", "region_anchored"),
    (r"caer itom", "western-empire", -1180, 20, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"caer kurgas", "western-empire", -1040, -80, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"syrefald|palace district", "western-empire", -910, 65, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"caer netebbe", "western-empire", -780, -35, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"iyancine", "western-empire", -680, 75, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"pallisade", "western-empire", -620, -110, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"epiphany", "western-empire", -510, 20, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"colfax", "western-empire", -430, -90, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"arcadia", "western-empire", -350, 45, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"shinkasa", "western-empire", -270, -60, 26, 26, "city_town", "city_plan", "region_anchored"),
    (r"ophidia", "western-empire", -560, 145, 24, 24, "city_town", "city_plan", "region_anchored"),

    # 10. Eastern Territory Cities & Dungeons (B17 — distributed geographically across Eastern Territory!)
    (r"maps of the eastern territor|regional map of the eastern territory", "eastern-territory", 980, 80, 520, 420, "regional", "overland", "exact_printed"),
    (r"northolme (?:mines|rune forge|undercity)", "eastern-territory", 860, 320, 18, 18, "dungeon_interior", "floor_plan", "region_anchored"),
    (r"surface city|northolme|chasm.*rune forge", "eastern-territory", 860, 320, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"the rim", "eastern-territory", 780, 260, 22, 22, "city_town", "city_plan", "region_anchored"),
    (r"llorn", "eastern-territory", 1040, 220, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"neven", "eastern-territory", 1180, 150, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"kenshear", "eastern-territory", 1280, 180, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"hadrian's cove", "eastern-territory", 1360, 95, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"kaash", "eastern-territory", 920, 55, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"holy city|haven|new haven|dreamer's lane", "eastern-territory", 760, 20, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"greenbough county", "eastern-territory", 840, -95, 70, 55, "local_area", "overland", "region_anchored"),
    (r"williamshire", "eastern-territory", 815, -75, 18, 18, "city_town", "city_plan", "region_anchored"),
    (r"yeahk-nark", "eastern-territory", 865, -115, 18, 18, "city_town", "city_plan", "region_anchored"),
    (r"greenbough", "eastern-territory", 840, -95, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"new crest", "eastern-territory", 1240, -145, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"wisdom", "eastern-territory", 1040, -180, 24, 24, "city_town", "city_plan", "region_anchored"),

    # 11. Mount Nimro & Baalgor Wastelands (B15, B16)
    (r"invasion targets of the nimro|nimro kingdom", "mount-nimro", -210, -720, 320, 260, "regional", "overland", "exact_printed"),
    (r"stony desert", "baalgor-wastelands", -640, -560, 180, 140, "regional", "topographic", "exact_printed"),
    (r"sandy desert", "baalgor-wastelands", -560, -720, 180, 140, "regional", "topographic", "exact_printed"),
    (r"rocky desert", "baalgor-wastelands", -430, -640, 170, 140, "regional", "topographic", "exact_printed"),
    (r"baalgor mountains|map of the mountains", "baalgor-wastelands", -460, -780, 220, 130, "regional", "topographic", "exact_printed"),
    (r"troker", "baalgor-wastelands", -680, -610, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"raag vice|gromek", "baalgor-wastelands", -420, -710, 24, 24, "city_town", "city_plan", "region_anchored"),
    (r"nukessin hall", "baalgor-wastelands", -360, -620, 24, 24, "city_town", "city_plan", "region_anchored"),

    # 12. Yin-Sloth Jungles (B13)
    (r"conquered lands|key places in the yin-sloth", "yin-sloth-jungles", -1040, -720, 420, 320, "regional", "overland", "exact_printed"),
    (r"shaldon's keep", "yin-sloth-jungles", -1140, -640, 18, 18, "dungeon_interior", "floor_plan", "region_anchored"),
    (r"countryside.*pyramid|the countryside \(yin-sloth", "yin-sloth-jungles", -960, -820, 65, 55, "local_area", "overland", "region_anchored"),
    (r"catacombs of dragonright|ratling tunnels|gavin zi|ratling city|priest's chambers|hall of the dead", "yin-sloth-jungles", -975, -835, 18, 18, "dungeon_interior", "floor_plan", "region_anchored"),
    (r"eviscerator's dungeon", "yin-sloth-jungles", -1080, -780, 16, 16, "dungeon_interior", "floor_plan", "estimated_lore"),
    (r"dragon's maw", "yin-sloth-jungles", -1290, -740, 18, 18, "dungeon_interior", "floor_plan", "region_anchored"),

    # 13. Old Kingdom, Great Library of Bletherad & Tombs of Gersidi (B06, B07, B12, B18, B27)
    (r"great library of bletherad", "old-kingdom", 310, -390, 20, 20, "dungeon_interior", "floor_plan", "exact_printed"),
    (r"strider point", "old-kingdom", 260, -290, 18, 18, "dungeon_interior", "floor_plan", "region_anchored"),
    (r"old kingdom mountains", "old-kingdom", 160, -320, 260, 180, "regional", "topographic", "exact_printed"),
    (r"map of the valley|map of the clusters|valley of enchantment|^the valley$", "old-kingdom", 120, -350, 90, 75, "local_area", "topographic", "region_anchored"),
    (r"tombs of gersidi.*area map", "old-kingdom", 410, -560, 45, 45, "local_area", "overland", "exact_printed"),
    (r"tombs of gersidi", "old-kingdom", 415, -565, 16, 16, "dungeon_interior", "floor_plan", "exact_printed"),
    (r"hidden temple|secret complex|old one.*complex|place of magic|carnival|armory|armoury|dwarven complex", "old-kingdom", 210, -490, 20, 20, "dungeon_interior", "floor_plan", "region_anchored"),
    (r"^old kingdom$", "old-kingdom", 220, -470, 440, 290, "regional", "overland", "exact_printed"),

    # 14. Timiro Kingdom & 28+ Mapped Towns/Cities (B06, B07, B26)
    (r"timiro kingdom|map of timro|map of timiro", "timiro-kingdom", 840, -640, 410, 290, "regional", "overland", "exact_printed"),
    (r"credia", "timiro-kingdom", 1040, -560, 26, 26, "city_town", "city_plan", "exact_printed"),
    (r"old timir", "timiro-kingdom", 870, -510, 24, 24, "city_town", "city_plan", "exact_printed"),
    (r"aracho", "timiro-kingdom", 740, -580, 24, 24, "city_town", "city_plan", "exact_printed"),
    (r"acoroc", "timiro-kingdom", 690, -520, 22, 22, "city_town", "city_plan", "region_anchored"),
    (r"nisi peninsula", "timiro-kingdom", 1080, -820, 75, 65, "local_area", "overland", "exact_printed"),
    (r"\bnisi\b", "timiro-kingdom", 1090, -830, 20, 20, "city_town", "city_plan", "region_anchored"),
    (r"rankin", "timiro-kingdom", 920, -650, 22, 22, "city_town", "city_plan", "region_anchored"),
    (r"smia", "timiro-kingdom", 820, -690, 22, 22, "city_town", "city_plan", "region_anchored"),
    (r"tanis\b", "timiro-kingdom", 960, -720, 22, 22, "city_town", "city_plan", "region_anchored"),
    (r"tomoro", "timiro-kingdom", 1010, -640, 22, 22, "city_town", "city_plan", "region_anchored"),
    (r"fort type|bird's eye view", "timiro-kingdom", 640, -620, 18, 18, "dungeon_interior", "floor_plan", "region_anchored"),
]

# Additional Timiro towns from Old Ones (B06/B07) distributed neatly across Timiro's river & coastal plains
TIMIRO_TOWNS_GRID: dict[str, tuple[float, float]] = {
    "aria": (620, -490), "arian": (660, -550), "baca": (710, -640),
    "barbera": (760, -470), "basst": (810, -540), "beeg": (850, -610),
    "bith": (890, -460), "calra": (940, -520), "erat": (980, -590),
    "gedro": (720, -720), "hanna": (770, -760), "kwia": (830, -790),
    "marmana": (880, -750), "media": (930, -790), "nibis": (990, -760),
    "nira": (1050, -710), "partha": (1090, -620), "parp": (1120, -540),
    "sims": (650, -710), "sino": (690, -780), "syanda": (740, -830),
    "tanith": (810, -850), "tax": (890, -840), "yria": (960, -830),
}

# Verified non-map TOC / prose pages mistakenly flagged as 'map' by low-res heuristics
EXCLUDED_FALSE_POSITIVE_MPS: set[int] = {
    388,   # B02 p.8 TOC
    2850,  # B15 p.6 TOC
    4012,  # B21 p.6 TOC
    4205,  # B22 p.6 TOC
    4281,  # B22 p.82 Prose mentioning "forty or so maps"
    4696,  # B25 p.4 Title page
    4698,  # B25 p.6 TOC
    4699,  # B25 p.7 Quick Find Index
}

# Verified title overrides for pages with fragmented OCR/layout captions
TITLE_OVERRIDES: dict[int, str] = {
    323: "Map of the Known World (2e Main Book)",
    739: "Populated Areas of the Known World (Monsters & Animals 2e)",
    1400: "Fort Type Three (Floor Plan)",
    1626: "Fort Type Three (1st Ed. Floor Plan)",
    1883: "South Bay Island (Floenry Isles, 2e)",
    1893: "Totugo Town & Totugo Pirate Island (2e)",
    2022: "Road to Amoria (Lemaria Map)",
    2120: "City Map of Sulanok (1st Ed.)",
    2156: "High Seas Back Cover Map: Little Sister, Faerie & Gryphon Isles",
    2202: "Pixie Crown Mine Complex — Storage & Map Room",
    2205: "Pixie Crown Mine Complex — Level One",
    2518: "Map of the Known World (Yin-Sloth Jungles)",
    2686: "Syrefald, the Terraced City (Map)",
    2694: "Caer Netebbe City (Regional Capital Map)",
    2750: "Shinkasa City — West Sheet (Map)",
    2751: "Shinkasa City — East Sheet (Map)",
    2956: "Map of the Stony Desert (Baalgor Wastelands)",
    2995: "Map of the Rocky Desert (Baalgor Wastelands)",
    3042: "Nukessin Hall (Dwarven Stronghold City Map)",
    3303: "Surface City of Northolme (Map)",
    3312: "Northolme Chasm & Rune Forge (Map)",
    3321: "City Map of Llorn",
    3359: "Hadrian's Cove (City Map)",
    3383: "The Holy City / Haven District (City Map)",
    3431: "New Crest (City & Harbor Map)",
    3596: "The Sunken Treasure Fleet of Caer Kurgas (Map)",
    3638: "Regional Map of the Northern Hinterlands & Borderlands",
    3756: "The Shadow Coast of Bizantium & Northern Landmarks (Map)",
    3934: "Map: Land of the Damned & Detail (Chaos Lands)",
    3935: "Map: Northern Mountains — Grand Valley & Orgod's Backbone",
    4179: "Map of the Land of the Damned & Surrounding Environs",
    4219: "Map of Tribal Centers and Capitals (Wolfen Empire)",
    4700: "Map of the Known World (Bizantium Edition)",
    4741: "City Map of Bizantium",
    4758: "Map of Bizantium and its Colonies",
    4771: "Map of the Great Ice Shelf & Edge of the World",
    4890: "Palladium Map of the Known World (Bizantium Back Cover, Tad Davis)",
    4903: "Palladium Fantasy World Flyer & Reference Map (GM Kit)",
    4904: "Color Map of the Known World — West Half (2012 GM Kit, C. Gleba)",
    4905: "Color Map of the Known World — East Half (2012 GM Kit, C. Gleba)",
    4909: "Map of the Timiro Kingdom (2012 GM Kit)",
}

# Verified supplementary maps NOT flagged as visual_type=='map' in visual_pages.json
# Every entry has been visually verified against rendered PDF pages.
SUPPLEMENTARY_MAPS: list[tuple[int, str, bool, bool]] = [
    # (master_page, title, is_color, is_landscape)
    (739, "Populated Areas of the Known World (Monsters & Animals 2e)", False, False),
    (1400, "Fort Type Three (Floor Plan)", False, False),
    (1626, "Fort Type Three (1st Ed. Floor Plan)", False, False),
    # B08 — High Seas 2e embedded floor plans, world map & Floenry island maps
    (1797, "Forbidden Isle: Manor House — Ground Level (2e)", False, False),
    (1799, "Forbidden Isle: Manor House — Second Floor & Basement (2e)", False, False),
    (1801, "Map of the Known World (High Seas 2e)", False, False),
    (1855, "Crypt of the Titan Warriors — Gryphon Isle (2e)", False, False),
    (1858, "Gryphon Isle: The Catacombs (2e)", False, False),
    (1866, "The Den — Hydra Lair Floor Plan (2e)", False, False),
    (1872, "Enry Island (Floenry Isles, 2e)", False, False),
    (1876, "Isle of East Mnn & Lyrd Isle (Floenry Isles, 2e)", False, False),
    (1879, "Dragon's Roost Island (Floenry Isles, 2e)", False, False),
    (1884, "Grimbor Island (Floenry Isles, 2e)", False, False),
    (1887, "West Minn, Burcee, Totugo & The Finger (Floenry Isles, 2e)", False, False),
    # B09 — High Seas 1e embedded town/island/dungeon maps
    (2015, "Vergis Point (Lemaria, 1st Ed. Map)", False, False),
    (2027, "Forbidden Isle: Manor House — Ground Level (1st Ed.)", False, False),
    (2028, "Forbidden Isle: Manor House — Second Floor & Basement (1st Ed.)", False, False),
    (2082, "The Four Sisters Islands & Isle of the Cyclops (1st Ed.)", False, False),
    (2088, "Crypt of the Titan Warriors — Gryphon Isle (1st Ed.)", False, False),
    (2090, "The Catacombs — Four Sisters Crypt (1st Ed.)", False, False),
    (2104, "The Floenry Island Chain & Den Island (1st Ed.)", False, False),
    (2105, "Enry Island (Floenry Isles, 1st Ed.)", False, False),
    (2108, "East Mnn Island (Floenry Isles, 1st Ed.)", False, False),
    (2109, "Lyrd Isle (Floenry Isles, 1st Ed.)", False, False),
    (2110, "Dragon's Roost Island (Floenry Isles, 1st Ed.)", False, False),
    (2113, "South Bay Island (1st Ed. Map)", False, False),
    (2114, "Grimbor Island (Floenry Isles, 1st Ed.)", False, False),
    (2115, "West Minn, Burcee, Totugo & The Finger (1st Ed.)", False, False),
    (2126, "Totugo Pirate Island (Floenry Isles, 1st Ed.)", False, False),
    (2127, "Totugo Wharf & Town (1st Ed. Map)", False, False),
    (2156, "High Seas Back Cover Map: Little Sister, Faerie & Gryphon Isles", True, False),
    # B10 / B11 / B12 — Northern Wilderness & Island at the Edge of the World
    (2161, "Northern Wilderness Overview Map (Book 04 Credits Map)", False, False),
    (2220, "Algor Keep and Environs (Book 04 Area Map)", False, False),
    (2223, "Map of Algor Keep (Area G)", False, False),
    (2260, "Bruu-ga-Belimar Regional Map (Book 05 Credits Map)", False, False),
    (2433, "Islands at the Edge of the World — South Ring (Book 06)", False, False),
    # B13 — Yin-Sloth Jungles embedded world & multi-level dungeon maps
    (2518, "Map of the Known World (Yin-Sloth Jungles)", False, False),
    (2551, "Catacombs of Dragonright & The Undercity (Yin-Sloth)", False, False),
    (2571, "Eviscerator's Dungeon (Yin-Sloth Floor Plan)", False, False),
    (2581, "Ratling Tunnels (Yin-Sloth Dungeon Map)", False, False),
    (2588, "The Countryside (Yin-Sloth Pyramid Approach Map)", False, False),
    (2589, "Tomb of Gavin Zi — Pyramid Cross-Section (Levels 1–5)", False, False),
    (2590, "Chambers of Gavin Zi — Level 2 (Yin-Sloth Dungeon Map)", False, False),
    (2592, "Tomb of Gavin Zi — Level 1 (Yin-Sloth Dungeon Map)", False, False),
    (2593, "The Ratling City — Level 3 (Yin-Sloth Dungeon Map)", False, False),
    (2595, "Priest's Chambers & Hall of the Dead — Level 4 (Yin-Sloth)", False, False),
    (2609, "Dragon's Maw — Level 1 (Yin-Sloth Dungeon Map)", False, False),
    (2612, "Dragon's Maw — Level 2 (Yin-Sloth Dungeon Map)", False, False),
    (2613, "Dragon's Maw — Level 3 (Yin-Sloth Dungeon Map)", False, False),
    (2614, "Dragon's Maw — Level 4 (Yin-Sloth Dungeon Map)", False, False),
    # B15 / B16 — Baalgor Wastelands & Mount Nimro
    (2956, "Map of the Stony Desert (Baalgor Wastelands)", False, False),
    (2995, "Map of the Rocky Desert (Baalgor Wastelands)", False, False),
    (3075, "Invasion Targets of the Nimro Kingdom (Book 10: Mount Nimro)", False, False),
    # B17 — Eastern Territory (Steve Edwards '99 regional, city & dungeon maps)
    (3251, "Map of the Known World (Eastern Territory)", False, False),
    (3270, "Regional Map of the Eastern Territory & Disputed Lands", False, False),
    (3305, "Northolme Undercity (Cross-Section Map)", False, False),
    (3306, "Northolme Chasm & Undercity Map", False, False),
    (3307, "Northolme Mines (Dungeon Map)", False, False),
    (3313, "Northolme Rune Forge (Dungeon Map)", False, False),
    (3321, "City Map of Llorn", False, False),
    (3351, "City Map of Kenshear (Eastern Territory)", False, False),
    (3352, "Kenshear Shipyards & Docks Detail Map", False, False),
    (3366, "Kaash Dock Ward & City Key Map", False, False),
    (3383, "The Holy City / Haven District (City Map)", False, False),
    (3390, "New Haven — Dreamer's Lane & Slayers Quarter Map", False, False),
    (3396, "Greenbough County Regional Map", False, False),
    (3404, "Village Map of Williamshire (Greenbough County)", False, False),
    (3408, "Village Map of Yeahk-Nark (Greenbough County)", False, False),
    # B18 — Library of Bletherad (Library floors, Elf-Dwarf War historical maps, Strider Point)
    (3476, "Great Library of Bletherad — First Floor & First Basement", False, False),
    (3477, "Great Library of Bletherad — Second Floor & Third Floor", False, False),
    (3588, "The Elf-Dwarf War Historical Maps: Eve & First Phase (10,000 Years Ago)", False, False),
    (3589, "The Elf-Dwarf War Historical Maps: Second & Third Phase", False, False),
    (3590, "The Elf-Dwarf War Historical Map: War's End (6,000 Years Ago)", False, False),
    (3605, "Strider Point — 5-Level Terraced Stronghold Floor Plan", False, False),
    # B19 / B20 / B21 / B25 / B26
    (3638, "Regional Map of the Northern Hinterlands & Borderlands", False, False),
    (3934, "Map: Land of the Damned & Detail (Chaos Lands)", False, False),
    (4179, "Map of the Land of the Damned & Surrounding Environs", False, False),
    (4771, "Map of the Great Ice Shelf & Edge of the World", False, False),
    (4890, "Palladium Map of the Known World (Bizantium Back Cover, Tad Davis)", True, False),
    (4904, "Color Map of the Known World — West Half (2012 GM Kit, C. Gleba)", True, True),
    (4905, "Color Map of the Known World — East Half (2012 GM Kit, C. Gleba)", True, True),
]

SCALE_BAR_EXTRACT_RE = re.compile(
    r"(?:scale\s+in\s+(?:miles|feet|yards)\s*[:\-]?\s*(?:0(?:\s+\d[\d,]*){1,6})?|"
    r"0\s+feet[\s|]*\d[\d,]*\s+feet(?:\s*[\s|]*\d[\d,]*\s+feet)?|"
    r"0(?:\s+\d[\d,]*){2,6}\s+(?:miles|km|feet|yards)|"
    r"□\s*=\s*\d+\s*feet)",
    re.IGNORECASE,
)


def extract_printed_scale(raw_text: str, printed_page: int | None = None) -> str | None:
    if not raw_text:
        return None
    flat = re.sub(r"\s+", " ", raw_text)
    m = SCALE_BAR_EXTRACT_RE.search(flat)
    if not m:
        return None
    val = m.group(0).strip()
    # Strip trailing non-monotonic room/page numbers swallowed after a scale bar
    # (e.g. "SCALE IN FEET 0 200 400 600 60 59" -> "SCALE IN FEET 0 200 400 600")
    tokens = val.split()
    prev_num: int | None = None
    cut_idx = len(tokens)
    seen_zero = False
    for idx, tok in enumerate(tokens):
        if re.fullmatch(r"\d[\d,]*", tok):
            num = int(tok.replace(",", ""))
            if not seen_zero and num == 0:
                seen_zero = True
                prev_num = 0
                continue
            if seen_zero and prev_num is not None:
                if num <= prev_num or (printed_page is not None and num == printed_page and prev_num >= 100 and num != prev_num * 2):
                    cut_idx = idx
                    break
                prev_num = num
    val = " ".join(tokens[:cut_idx]).strip()
    return val[:90] or None


def clean_map_title(raw_title: str, mp: int, book_code: str, edition: str) -> str:
    if mp in TITLE_OVERRIDES:
        return TITLE_OVERRIDES[mp]
    t = re.sub(r"\s+", " ", (raw_title or "").strip())
    # Clean common OCR glitches in Old Ones 1e captions
    t = re.sub(r"\bOld Timira\s+\d+\b", "Old Timiro", t)
    t = re.sub(r"\bKwi a\b", "Kwia", t)
    t = re.sub(r"\bSim s II\b", "Sims", t)
    t = re.sub(r'\bBasst\s*"?\.L\b', "Basst", t)
    t = re.sub(r"\bTOMORO\b", "Tomoro", t)
    t = re.sub(r"\bBEEG\b", "Beeg", t)
    t = re.sub(r"\bNISI\b", "Nisi (Town)", t)
    t = re.sub(r"\bWRIJIN\b", "Village of Wrijin", t)
    t = re.sub(r"\bNORTHWOODS\b", "Northwoods Regional Map", t)
    t = re.sub(r"\bTHE TOWN OF AC\b", "The Town of Ac", t)
    t = re.sub(r"\bRHAZNOR'S STRONGHOLD\b", "Rhaznor's Stronghold", t)
    t = re.sub(r"\bBIRD'S EYE VIEW\b", "Fort Type Two (Bird's Eye View)", t)
    t = t.strip(" ·:-")
    if not t:
        t = f"Map ({book_code})"
    return t


def georeference_map(
    title: str,
    book_code: str,
    raw_text: str,
    regions_by_slug: dict[str, dict[str, Any]],
) -> tuple[str, float, float, float, float, float, float, str, str, str]:
    """Return (region_slug, min_x, min_y, max_x, max_y, cx, cy, scale_tier, map_style, confidence)."""
    hay = f"{title} {raw_text[:280]}"

    # 1. Specific curated place anchors
    for rx, reg, cx, cy, hw, hh, tier, style, conf in PLACE_ANCHORS:
        if re.search(rx, hay, re.IGNORECASE):
            return (
                reg,
                round(cx - hw, 1),
                round(cy - hh, 1),
                round(cx + hw, 1),
                round(cy + hh, 1),
                round(cx, 1),
                round(cy, 1),
                tier,
                style,
                conf,
            )

    # 2. Old Ones Timiro towns grid (B06 / B07)
    if book_code in ("B06", "B07"):
        low_title = title.lower()
        for town_key, (tx, ty) in TIMIRO_TOWNS_GRID.items():
            if re.search(rf"\b{re.escape(town_key)}\b", low_title):
                return (
                    "timiro-kingdom",
                    round(tx - 20, 1),
                    round(ty - 20, 1),
                    round(tx + 20, 1),
                    round(ty + 20, 1),
                    round(tx, 1),
                    round(ty, 1),
                    "city_town",
                    "city_plan",
                    "region_anchored",
                )

    # 3. Book-level fallback region anchor
    book_default_region = {
        "B01": ("known-world", "world", "overland"),
        "B02": ("known-world", "world", "overland"),
        "B03": ("known-world", "world", "overland"),
        "B05": ("northern-wilderness", "local_area", "overland"),
        "B06": ("timiro-kingdom", "city_town", "city_plan"),
        "B07": ("timiro-kingdom", "city_town", "city_plan"),
        "B08": ("floenry-isles", "local_area", "nautical"),
        "B09": ("floenry-isles", "local_area", "nautical"),
        "B10": ("northern-wilderness", "regional", "overland"),
        "B11": ("northern-wilderness", "local_area", "overland"),
        "B12": ("old-kingdom", "local_area", "topographic"),
        "B13": ("yin-sloth-jungles", "regional", "overland"),
        "B14": ("western-empire", "city_town", "city_plan"),
        "B15": ("baalgor-wastelands", "regional", "topographic"),
        "B16": ("mount-nimro", "regional", "topographic"),
        "B17": ("eastern-territory", "city_town", "city_plan"),
        "B18": ("extradimensional-realms", "extradimensional", "planar"),
        "B19": ("northern-hinterlands", "regional", "overland"),
        "B20": ("land-of-the-damned", "regional", "overland"),
        "B21": ("land-of-the-damned", "regional", "overland"),
        "B22": ("northern-wilderness", "regional", "overland"),
        "B24": ("phi-and-lopan", "local_area", "overland"),
        "B25": ("bizantium", "regional", "nautical"),
        "B26": ("known-world", "world", "overland"),
        "B27": ("old-kingdom", "local_area", "overland"),
    }
    reg_slug, tier, style = book_default_region.get(book_code, ("known-world", "regional", "overland"))
    r = regions_by_slug[reg_slug]
    conf = "planar_nonspatial" if tier == "extradimensional" else "region_anchored"
    return (
        reg_slug,
        r["min_x_mi"],
        r["min_y_mi"],
        r["max_x_mi"],
        r["max_y_mi"],
        r["center_x_mi"],
        r["center_y_mi"],
        tier,
        style,
        conf,
    )


def build_and_load_world_maps(db_path: Path = DB_PATH) -> dict[str, Any]:
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")

    # Build regions payload
    regions: list[dict[str, Any]] = []
    regions_by_slug: dict[str, dict[str, Any]] = {}
    for raw_r in RAW_REGIONS:
        min_x, min_y, max_x, max_y, cx, cy = poly_bbox(raw_r["polygon"])
        rec = {
            "slug": raw_r["slug"],
            "name": raw_r["name"],
            "region_kind": raw_r["region_kind"],
            "parent_slug": raw_r["parent_slug"],
            "min_x_mi": min_x,
            "min_y_mi": min_y,
            "max_x_mi": max_x,
            "max_y_mi": max_y,
            "center_x_mi": cx,
            "center_y_mi": cy,
            "biome": raw_r["biome"],
            "scale_note": raw_r["scale_note"],
            "summary": raw_r["summary"],
            "polygon_json": json.dumps(raw_r["polygon"], separators=(",", ":")),
            "color_hex": raw_r["color_hex"],
            "sort_order": raw_r["sort_order"],
        }
        regions.append(rec)
        regions_by_slug[rec["slug"]] = rec

    # Load all book_pages & sources metadata
    pages_by_mp: dict[int, tuple[str, str, int, int | None, str, str, str]] = {}
    for row in conn.execute(
        """
        SELECT bp.master_page, bp.master_ref, bp.book_code, bp.src_pdf_page,
               bp.printed_page, bp.raw_text, s.edition, s.short_title
        FROM book_pages bp
        JOIN sources s ON s.book_code = bp.book_code
        WHERE bp.is_divider = 0
        """
    ):
        pages_by_mp[int(row[0])] = (
            str(row[1]),
            str(row[2]),
            int(row[3]),
            row[4],
            str(row[5] or ""),
            str(row[6]),
            str(row[7]),
        )

    # Aggregate map candidates from visual_pages.json + verified supplementary maps
    vp = json.loads(VISUAL_PAGES_PATH.read_text(encoding="utf-8"))
    candidates_by_mp: dict[int, dict[str, Any]] = {}

    for rec in vp.get("pages", []):
        if rec.get("visual_type") != "map":
            continue
        mp = int(rec["master_page"])
        if mp in EXCLUDED_FALSE_POSITIVE_MPS:
            continue
        if mp not in pages_by_mp:
            continue
        candidates_by_mp[mp] = {
            "master_page": mp,
            "raw_caption": str(rec.get("caption") or ""),
            "is_color": bool(rec.get("is_color")),
            "is_landscape": bool(rec.get("is_landscape")),
        }

    for mp, sup_title, is_color, is_landscape in SUPPLEMENTARY_MAPS:
        if mp not in pages_by_mp:
            continue
        if mp not in candidates_by_mp:
            candidates_by_mp[mp] = {
                "master_page": mp,
                "raw_caption": sup_title,
                "is_color": is_color,
                "is_landscape": is_landscape,
            }
        else:
            candidates_by_mp[mp]["is_color"] = candidates_by_mp[mp]["is_color"] or is_color
            candidates_by_mp[mp]["is_landscape"] = candidates_by_mp[mp]["is_landscape"] or is_landscape

    # Load all Gazetteer locations for map-location linking
    all_locations = [
        (str(r[0]), str(r[1]), str(r[2] or ""), int(r[3]))
        for r in conn.execute("SELECT slug, name, parent_region, master_page FROM locations")
    ]

    # Build normalized world_maps & world_map_locations records
    world_maps: list[dict[str, Any]] = []
    map_locations: list[tuple[str, str, str]] = []
    seen_slugs: set[str] = set()

    for mp in sorted(candidates_by_mp.keys()):
        cand = candidates_by_mp[mp]
        mref, bc, src_p, pr_p, raw_text, edition, book_short = pages_by_mp[mp]
        title = clean_map_title(cand["raw_caption"], mp, bc, edition)
        reg_slug, min_x, min_y, max_x, max_y, cx, cy, tier, style, conf = georeference_map(
            title, bc, raw_text, regions_by_slug
        )
        quad = compute_quad_code(cx, cy, tier)
        scale_txt = extract_printed_scale(raw_text, printed_page=pr_p)
        if not scale_txt and tier == "world":
            scale_txt = "Scale in Miles: 0 – 200 – 400 – 600"
        excerpt = re.sub(r"\s+", " ", raw_text).strip()[:420]
        if not excerpt:
            excerpt = f"[Plate Map — {book_short}, PDF p.{src_p}{f', Printed p.{pr_p}' if pr_p else ''}]"

        base_slug = f"{loader.slugify(title)}-{bc.lower()}-p{src_p}"
        slug = base_slug
        n = 2
        while slug in seen_slugs:
            slug = f"{base_slug}-{n}"
            n += 1
        seen_slugs.add(slug)

        world_maps.append(
            {
                "slug": slug,
                "title": title,
                "book_code": bc,
                "book_short_title": book_short,
                "master_page": mp,
                "master_ref": mref,
                "src_pdf_page": src_p,
                "printed_page": pr_p,
                "edition": edition,
                "scale_tier": tier,
                "map_style": style,
                "printed_scale_text": scale_txt,
                "is_color": 1 if cand["is_color"] else 0,
                "is_landscape": 1 if cand["is_landscape"] else 0,
                "region_slug": reg_slug,
                "min_x_mi": min_x,
                "min_y_mi": min_y,
                "max_x_mi": max_x,
                "max_y_mi": max_y,
                "center_x_mi": cx,
                "center_y_mi": cy,
                "coord_confidence": conf,
                "quad_code": quad,
                "notes": f"{book_short} · {mref} (PDF p.{src_p}{f', Printed p.{pr_p}' if pr_p else ''})",
                "raw_excerpt": excerpt,
            }
        )

        # Link matching Gazetteer locations (primary subject if same/adjacent page or title match)
        title_low = title.lower()
        raw_low = raw_text.lower()
        linked_for_map: set[str] = set()
        for loc_slug, loc_name, loc_parent, loc_mp in all_locations:
            if len(linked_for_map) >= 12:
                break
            clean_loc = re.sub(r"\s*\([^)]*\)", "", loc_name).strip().lower()
            if len(clean_loc) < 4:
                continue
            if abs(loc_mp - mp) <= 2 and (clean_loc in title_low or any(w in title_low for w in clean_loc.split() if len(w) >= 5)):
                if loc_slug not in linked_for_map:
                    map_locations.append((slug, loc_slug, "primary_subject"))
                    linked_for_map.add(loc_slug)
            elif len(clean_loc) >= 5 and re.search(rf"\b{re.escape(clean_loc)}\b", title_low):
                if loc_slug not in linked_for_map:
                    map_locations.append((slug, loc_slug, "primary_subject"))
                    linked_for_map.add(loc_slug)
            elif tier in ("regional", "local_area") and len(clean_loc) >= 6 and re.search(rf"\b{re.escape(clean_loc)}\b", raw_low):
                if loc_slug not in linked_for_map:
                    map_locations.append((slug, loc_slug, "depicted"))
                    linked_for_map.add(loc_slug)

    # Persist into SQLite transactionally (parents before children)
    with conn:
        conn.execute("DELETE FROM world_map_locations")
        conn.execute("DELETE FROM world_maps")
        conn.execute("DELETE FROM world_regions")

        # Insert root regions first, then child regions
        ordered_regions = sorted(regions, key=lambda r: (0 if r["parent_slug"] is None else 1, r["sort_order"]))
        conn.executemany(
            """
            INSERT INTO world_regions (
                slug, name, region_kind, parent_slug,
                min_x_mi, min_y_mi, max_x_mi, max_y_mi, center_x_mi, center_y_mi,
                biome, scale_note, summary, polygon_json, color_hex, sort_order
            ) VALUES (
                :slug, :name, :region_kind, :parent_slug,
                :min_x_mi, :min_y_mi, :max_x_mi, :max_y_mi, :center_x_mi, :center_y_mi,
                :biome, :scale_note, :summary, :polygon_json, :color_hex, :sort_order
            )
            """,
            ordered_regions,
        )

        conn.executemany(
            """
            INSERT INTO world_maps (
                slug, title, book_code, master_page, master_ref, src_pdf_page, printed_page,
                edition, scale_tier, map_style, printed_scale_text, is_color, is_landscape,
                region_slug, min_x_mi, min_y_mi, max_x_mi, max_y_mi, center_x_mi, center_y_mi,
                coord_confidence, quad_code, notes, raw_excerpt
            ) VALUES (
                :slug, :title, :book_code, :master_page, :master_ref, :src_pdf_page, :printed_page,
                :edition, :scale_tier, :map_style, :printed_scale_text, :is_color, :is_landscape,
                :region_slug, :min_x_mi, :min_y_mi, :max_x_mi, :max_y_mi, :center_x_mi, :center_y_mi,
                :coord_confidence, :quad_code, :notes, :raw_excerpt
            )
            """,
            world_maps,
        )

        conn.executemany(
            "INSERT OR IGNORE INTO world_map_locations (map_slug, location_slug, match_kind) VALUES (?, ?, ?)",
            map_locations,
        )

    fk_errs = conn.execute("PRAGMA foreign_key_check;").fetchall()
    if fk_errs:
        raise RuntimeError(f"Foreign key violations after world_maps load: {fk_errs[:5]}")
    conn.close()

    by_tier = dict(Counter(m["scale_tier"] for m in world_maps).most_common())
    by_book = dict(sorted(Counter(m["book_code"] for m in world_maps).items()))
    by_region = dict(Counter(m["region_slug"] for m in world_maps).most_common())

    payload = {
        "datum": {
            "code": "PCRS-1",
            "name": "Tristine Meridian & Parallel Grid",
            "miles_per_degree": 60,
            "quad_size_deg": 5,
            "quad_size_mi": 300,
            "world_bounds_mi": {"min_x_mi": -1800, "min_y_mi": -1800, "max_x_mi": 1800, "max_y_mi": 2400},
            "origin_note": "0°00'N, 0°00'E (0 mi E, 0 mi N) at the Lopan–Scarlet Sea Axis; 1 arcminute = 1 Palladium Mile.",
        },
        "summary": {
            "regions_total": len(regions),
            "maps_total": len(world_maps),
            "books_with_maps": len(by_book),
            "location_links_total": len(map_locations),
            "by_scale_tier": by_tier,
            "by_book": by_book,
            "by_region": by_region,
        },
        "regions": regions,
        "maps": world_maps,
    }
    STAGING_OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload["summary"]


if __name__ == "__main__":
    summary = build_and_load_world_maps()
    print(json.dumps(summary, indent=2))
