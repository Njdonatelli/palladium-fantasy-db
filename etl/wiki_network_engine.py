"""Palladium Fantasy Wiki Network Engine — auto-linking, subject-groups, first-link paths,
lore inconsistency auditing, and automatic change-driven link amendment.

Design principles:
  - Strict lore accuracy: NEVER mutates verbatim lore, book_pages, raw_excerpt, or entity fields.
  - Zero-hallucination provenance: every edge and inconsistency cites real entities and M-XXXX pages.
  - Automatic amendment: listens to SQLite wiki_change_logs triggers + content hashes to
    automatically amend links, first-link paths, subject-groups, and inconsistency reviews
    whenever any entity is added, renamed, edited, or deleted.

Usage:
  python etl/wiki_network_engine.py --rebuild
  python etl/wiki_network_engine.py --reconcile
  python etl/wiki_network_engine.py --rebuild --export-static
  python etl/wiki_network_engine.py --watch --interval 2.0
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import sqlite3
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
STAGING_DIR = PROJECT_ROOT / "data" / "staging"
PUBLIC_DATA_DIR = PROJECT_ROOT / "web" / "public" / "data"

ENTITY_TABLES: tuple[str, ...] = (
    "occs",
    "races",
    "creatures",
    "spells",
    "psionics",
    "skills",
    "items",
    "deities",
    "locations",
    "rules",
)

# Curated Palladium Fantasy subject-groups (all 10 domain tables weave across these 8 themes)
SUBJECT_GROUPS: tuple[dict[str, Any], ...] = (
    {
        "slug": "core-mechanics",
        "name": "Core Mechanics & Combat",
        "description": "Combat resolution, armor rating (A.R.), attributes, saving throws, skills, Men of Arms O.C.C.s, and martial gear.",
        "color_hex": "#155e63",
        "hub_entity_type": "rules",
        "hub_entity_slug": "combat-sequence-5-step-melee-resolution",
        "sort_order": 1,
    },
    {
        "slug": "arcane-magic",
        "name": "Arcane Magic & Spellcraft",
        "description": "P.P.E., Ley Lines, Invocation, Elemental, Warlock, Diabolist, Summoner, Alchemy, and enchanted artifacts.",
        "color_hex": "#6d28d9",
        "hub_entity_type": "rules",
        "hub_entity_slug": "how-magic-works-p-p-e-sources",
        "sort_order": 2,
    },
    {
        "slug": "dark-arts-and-undead",
        "name": "Dark Arts, Fiends & Old Ones",
        "description": "Old Ones, Demon & Deevil Lords, Necromancy, Blood Magic, Witchery, Undead, Alien Intelligences, and Rune Weapons.",
        "color_hex": "#991b1b",
        "hub_entity_type": "deities",
        "hub_entity_slug": "old-ones-overview-pantheon-b06",
        "sort_order": 3,
    },
    {
        "slug": "psionics-and-mind",
        "name": "Psionics & Mind Powers",
        "description": "I.S.P., Healing, Physical, Sensitive, and Super Psionics, Psychic O.C.C.s, and Crystal Magic.",
        "color_hex": "#0369a1",
        "hub_entity_type": "rules",
        "hub_entity_slug": "determining-psionics-random-psionics-table",
        "sort_order": 4,
    },
    {
        "slug": "pantheons-and-faith",
        "name": "Pantheons, Clergy & Faith",
        "description": "Gods of Light, Northern Gods, Pantheon of Rurga, Jungle Gods, Priests, Paladins, Druids, and divine prayers.",
        "color_hex": "#b45309",
        "hub_entity_type": "deities",
        "hub_entity_slug": "ra-b04",
        "sort_order": 5,
    },
    {
        "slug": "peoples-and-cultures",
        "name": "Peoples, Races & Professions",
        "description": "Playable Races, R.C.C.s, Scholars, Rogues, Seafarers, languages, and cultural crafts across the Palladium World.",
        "color_hex": "#1d6644",
        "hub_entity_type": "races",
        "hub_entity_slug": "human",
        "sort_order": 6,
    },
    {
        "slug": "bestiary-and-wilds",
        "name": "Bestiary, Dragons & Faeries",
        "description": "Monsters, Dragons, Faerie Folk, Elementals, Animals, wilderness lore, and natural herbs & poisons.",
        "color_hex": "#4d7c0f",
        "hub_entity_type": "creatures",
        "hub_entity_slug": "great-horned-dragon-b04",
        "sort_order": 7,
    },
    {
        "slug": "palladium-world-atlas",
        "name": "Palladium World Gazetteer",
        "description": "Empires, kingdoms, cities, fortresses, islands, dungeons, and landmarks across the Palladium World.",
        "color_hex": "#9a3412",
        "hub_entity_type": "locations",
        "hub_entity_slug": "the-western-empire-b01",
        "sort_order": 8,
    },
)

# Common English / short words that MUST NOT trigger free-prose auto-links (structured fields only)
PROSE_STOP_TERMS: frozenset[str] = frozenset(
    {
        "age", "air", "art", "axe", "bat", "bear", "belt", "bite", "blood", "boar",
        "boat", "bone", "book", "boot", "boots", "bow", "cape", "cart", "castle",
        "cat", "cave", "chain", "charm", "city", "claw", "cloak", "club", "coat",
        "coin", "cold", "cook", "crow", "cure", "curse", "dagger", "dance", "dark",
        "daze", "dead", "death", "deer", "demon", "desert", "dig", "dog", "door",
        "dragon", "drum", "duck", "dust", "dwarf", "earth", "elf", "evil", "eye",
        "fear", "fire", "fish", "flame", "flesh", "fly", "fog", "food", "foot",
        "forest", "fort", "fox", "frog", "frost", "gate", "gem", "ghost", "giant",
        "gloves", "gnome", "goat", "god", "gods", "gold", "good", "grass", "grave",
        "guard", "hail", "hair", "hall", "hand", "harp", "hat", "hawk", "heal",
        "heart", "heat", "helm", "herb", "hill", "hood", "horn", "horse", "house",
        "human", "hunt", "ice", "imp", "imps", "ink", "iron", "island", "jade",
        "jinn", "jump", "keep", "key", "king", "kingdom", "knife", "knight", "lake",
        "lamp", "lance", "land", "leaf", "life", "light", "lion", "lizard", "lock",
        "lord", "lute", "lynx", "mace", "mage", "magic", "map", "mask", "maul",
        "meat", "mime", "mind", "mist", "monk", "moon", "mountain", "mule", "mute",
        "name", "neck", "net", "night", "north", "oak", "ogre", "oil", "orc",
        "owl", "ox", "pack", "pain", "palm", "path", "pearl", "pike", "pit",
        "plague", "plain", "plains", "plant", "plate", "poison", "pond", "port",
        "potion", "power", "priest", "prince", "quail", "queen", "rage", "rags",
        "rain", "ram", "ranger", "rat", "raven", "read", "red", "ring", "river",
        "road", "robe", "rock", "rod", "rope", "rose", "ruby", "ruin", "ruins",
        "rune", "rust", "sack", "saddle", "sage", "sail", "salt", "sand", "scale",
        "scroll", "sea", "seal", "seed", "sense", "sew", "shadow", "shark", "sheep",
        "shield", "ship", "shoe", "shoes", "shop", "silk", "silver", "sing", "skin",
        "skull", "sky", "sleep", "sling", "smoke", "snake", "snow", "soldier",
        "song", "soul", "south", "spear", "spell", "spider", "spirit", "staff",
        "star", "steel", "stone", "storm", "straw", "sun", "swim", "sword", "table",
        "tail", "tent", "thief", "thorn", "tiger", "time", "toad", "tomb", "torch",
        "tower", "town", "trap", "tree", "troll", "truth", "turkey", "vampire",
        "veil", "venom", "village", "vine", "voice", "wagon", "wall", "wand",
        "war", "ward", "water", "wave", "wax", "web", "well", "west", "whale",
        "wheel", "whip", "wind", "wine", "wing", "wings", "witch", "wizard",
        "wolf", "wolfen", "wood", "wool", "word", "worm", "wraith", "zombie",
        "kingdom", "city", "region", "mountain", "river", "island", "forest",
        "the", "and", "for", "with", "from", "that", "this", "none", "other",
        "basic", "expert", "martial", "arts", "general", "special", "common",
        "lesser", "greater", "minor", "major", "ancient", "royal", "imperial",
        "abilities", "penalties", "attributes", "bonuses", "requirements",
        "description", "equipment", "notes", "standard", "weapons", "armor",
        "skills", "spells", "psionics", "nightvision", "darkness", "track",
        "empathy", "telepathy", "literacy", "exorcism", "combat", "damage",
        "healing", "physical", "sensitive", "super", "alignment", "experience",
        # Single-word common English terms that collide with Palladium spell/location/creature titles in prose
        "adventures", "teleportation", "beasts", "possession", "climb", "escape",
        "spoil", "noble", "sickness", "blind", "locate", "calling", "concealment",
        "merchant", "chameleon", "tongues", "meditation",
    }
)

ENTITY_SINGULAR_LABELS: dict[str, str] = {
    "occs": "O.C.C.",
    "races": "RACE",
    "creatures": "CREATURE",
    "spells": "SPELL",
    "psionics": "PSIONIC",
    "skills": "SKILL",
    "items": "ITEM",
    "deities": "DEITY",
    "locations": "LOCATION",
    "rules": "RULE",
}

# Canonical parent_region -> anchor location slug lookup (resolved dynamically if slug exists)
PARENT_REGION_ANCHORS: dict[str, tuple[str, ...]] = {
    "the western empire": ("the-western-empire-b01",),
    "western empire": ("the-western-empire-b01",),
    "the wolfen empire": ("the-wolfen-empire-b22",),
    "wolfen empire": ("the-wolfen-empire-b22",),
    "timiro kingdom": ("timiro-kingdom-b01", "timiro-kingdom-b06"),
    "the timiro kingdom": ("timiro-kingdom-b01", "timiro-kingdom-b06"),
    "the eastern territory": ("the-eastern-territory-b01", "the-eastern-territory-b17"),
    "eastern territory": ("the-eastern-territory-b01", "the-eastern-territory-b17"),
    "yin-sloth jungles": ("the-yin-sloth-jungles-b01", "key-places-in-the-yin-sloth-jungles-b13"),
    "the yin-sloth jungles": ("the-yin-sloth-jungles-b01",),
    "baalgor wastelands": ("baalgor-wastelands-b01", "baalgor-wasteland-b15"),
    "northern hinterlands": ("northern-hinterlands-overview-b19",),
    "land of the damned": ("the-land-of-the-damned-b01", "the-land-of-the-damned-b20"),
    "mount nimro": ("mount-nimro-b01", "mount-nimro-b16"),
    "library of bletherad": ("the-city-of-bletherad-b18", "bletherad-the-northern-port-b18"),
    "island at the edge of the world": ("the-island-at-the-edge-of-the-world-b12",),
    "high seas & islands": ("bizantium-kingdom-b08", "amoria-b09"),
    "the palladium world": ("the-western-empire-b01",),
}

# Domain priority when disambiguating free-prose mentions
DOMAIN_PRIORITY: dict[str, int] = {
    "locations": 10,
    "deities": 9,
    "occs": 8,
    "races": 7,
    "rules": 6,
    "creatures": 5,
    "spells": 4,
    "psionics": 3,
    "items": 2,
    "skills": 1,
}

# Relation priority when choosing canonical First-Link (explicit lore over taxonomy)
EXPLICIT_RELATIONS: frozenset[str] = frozenset(
    {"grants_skill", "grants_spell", "grants_psionic", "allowed_race", "inhabits", "worships", "wields", "references"}
)


@dataclass
class EntityRecord:
    entity_type: str
    slug: str
    name: str
    category: str
    book_code: str
    edition: str
    master_page: int
    master_ref: str
    megaverse_leak_flag: int
    fields: dict[str, Any]
    content_hash: str


@dataclass
class EdgeCandidate:
    from_type: str
    from_slug: str
    to_type: str
    to_slug: str
    relation: str
    evidence_master_page: int | None
    note: str
    field_rank: int  # lower = earlier/stronger for First-Link selection
    char_pos: int    # earliest char offset in field
    matched_field: str
    matched_term: str
    is_structural: bool = False


def normalize_name_key(name: str) -> str:
    """Normalize an entity name for cross-edition / alias matching."""
    s = name.strip().lower()
    s = re.sub(r"\s*\((?:1e|2e|1st edition|2nd edition|overview|revised|optional|npc|n\.p\.c\.|pc)\)\s*$", "", s)
    s = re.sub(r"\s+(?:o\.c\.c\.|r\.c\.c\.|n\.p\.c\.|p\.c\.c\.|occ|rcc|npc)\.?$", "", s)
    s = re.sub(r"^the\s+", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def compute_content_hash(entity_type: str, row: dict[str, Any]) -> str:
    """Deterministic content digest of an entity's link-relevant columns."""
    h = hashlib.sha256()
    h.update(entity_type.encode("utf-8"))
    for k in sorted(row.keys()):
        if k in ("id", "created_at"):
            continue
        v = row[k]
        h.update(b"\x1f")
        h.update(k.encode("utf-8"))
        h.update(b"=")
        h.update(("" if v is None else str(v)).encode("utf-8"))
    return h.hexdigest()[:20]


def load_all_entities(conn: sqlite3.Connection) -> dict[tuple[str, str], EntityRecord]:
    """Load all structured entities across the 10 domain tables with provenance metadata."""
    cat_cols = {
        "occs": "category",
        "races": "race_type",
        "creatures": "creature_type",
        "spells": "tradition",
        "psionics": "category",
        "skills": "category",
        "items": "item_type",
        "deities": "pantheon",
        "locations": "location_type",
        "rules": "rule_category",
    }
    entities: dict[tuple[str, str], EntityRecord] = {}
    for tbl in ENTITY_TABLES:
        cur = conn.execute(
            f"""
            SELECT e.*, bp.book_code, bp.master_ref, s.edition
            FROM {tbl} e
            JOIN book_pages bp ON bp.master_page = e.master_page
            JOIN sources s ON s.book_code = bp.book_code
            ORDER BY e.id ASC
            """
        )
        cols = [d[0] for d in cur.description]
        cat_col = cat_cols[tbl]
        for raw_tuple in cur.fetchall():
            row = dict(zip(cols, raw_tuple))
            slug = str(row["slug"])
            name = str(row["name"])
            rec = EntityRecord(
                entity_type=tbl,
                slug=slug,
                name=name,
                category=str(row.get(cat_col) or "other"),
                book_code=str(row["book_code"]),
                edition=str(row["edition"]),
                master_page=int(row["master_page"]),
                master_ref=str(row["master_ref"]),
                megaverse_leak_flag=int(row.get("megaverse_leak_flag") or 0),
                fields=row,
                content_hash=compute_content_hash(tbl, row),
            )
            entities[(tbl, slug)] = rec
    return entities


def classify_entity_groups(
    ent: EntityRecord,
) -> list[tuple[str, int, str, float]]:
    """Assign primary + optional secondary Palladium Fantasy subject-groups to an entity.

    Returns list of (group_slug, is_primary, subcluster, confidence).
    """
    t = ent.entity_type
    cat = ent.category.lower()
    name_low = ent.name.lower()
    text_low = " ".join(
        str(ent.fields.get(k) or "")
        for k in ("summary", "description", "domains", "pantheon", "parent_region", "powers_properties")
    ).lower()

    groups: list[tuple[str, int, str, float]] = []

    if t == "rules":
        if cat in ("magic",):
            groups.append(("arcane-magic", 1, "Magic Rules", 1.0))
            if "blood" in name_low or "sacrifice" in name_low:
                groups.append(("dark-arts-and-undead", 0, "Blood Magic", 0.9))
        elif cat in ("psionics",):
            groups.append(("psionics-and-mind", 1, "Psionic Rules", 1.0))
        elif cat in ("alignment",):
            groups.append(("pantheons-and-faith", 1, "Alignment & Ethos", 0.95))
            groups.append(("core-mechanics", 0, "Core Rules", 0.9))
        else:
            groups.append(("core-mechanics", 1, cat.replace("_", " ").title(), 1.0))

    elif t == "occs":
        if cat == "men_of_arms":
            groups.append(("core-mechanics", 1, "Men of Arms", 1.0))
            if "palladin" in name_low or "paladin" in name_low:
                groups.append(("pantheons-and-faith", 0, "Holy Warriors", 0.9))
            elif "undead" in name_low:
                groups.append(("dark-arts-and-undead", 0, "Undead Hunters", 0.9))
            elif "ranger" in name_low:
                groups.append(("bestiary-and-wilds", 0, "Wilderness Scouts", 0.85))
        elif cat == "men_of_magic":
            if any(k in name_low for k in ("necromancer", "witch", "diabolist", "summoner", "blood")):
                groups.append(("arcane-magic", 1, "Forbidden / Pact Magic", 1.0))
                groups.append(("dark-arts-and-undead", 0, "Dark Practitioners", 0.9))
            else:
                groups.append(("arcane-magic", 1, "Men of Magic", 1.0))
        elif cat == "clergy":
            groups.append(("pantheons-and-faith", 1, "Clergy & Priests", 1.0))
            if "darkness" in name_low or "evil" in name_low:
                groups.append(("dark-arts-and-undead", 0, "Dark Clergy", 0.95))
            elif "druid" in name_low or "shaman" in name_low:
                groups.append(("bestiary-and-wilds", 0, "Nature Faiths", 0.85))
        elif cat == "psychic":
            groups.append(("psionics-and-mind", 1, "Psychic O.C.C.s", 1.0))
        elif cat == "npc_villain":
            groups.append(("dark-arts-and-undead", 1, "Villains & Dark Lords", 1.0))
        else:
            groups.append(("peoples-and-cultures", 1, "Optional Professions", 1.0))
            if any(k in name_low for k in ("pirate", "sailor", "mariner", "sea")):
                groups.append(("palladium-world-atlas", 0, "High Seas & Trade", 0.85))

    elif t == "races":
        if cat == "fae":
            groups.append(("bestiary-and-wilds", 1, "Faerie Folk", 1.0))
            groups.append(("peoples-and-cultures", 0, "Playable Races", 0.9))
        elif any(k in name_low for k in ("oneiromancer", "mind", "psychic", "psionic")):
            groups.append(("peoples-and-cultures", 1, "Psychic Races", 1.0))
            groups.append(("psionics-and-mind", 0, "Psionic Bloodlines", 0.9))
        else:
            groups.append(("peoples-and-cultures", 1, cat.replace("_", " ").upper(), 1.0))

    elif t == "creatures":
        if cat in ("demon", "deevil", "undead", "alien_intelligence"):
            groups.append(("dark-arts-and-undead", 1, cat.replace("_", " ").title(), 1.0))
            groups.append(("bestiary-and-wilds", 0, "Bestiary", 0.85))
        elif cat == "elemental":
            groups.append(("bestiary-and-wilds", 1, "Elementals", 1.0))
            groups.append(("arcane-magic", 0, "Elemental Summoning", 0.85))
        elif cat == "construct":
            groups.append(("arcane-magic", 1, "Constructs & Golems", 1.0))
            groups.append(("bestiary-and-wilds", 0, "Bestiary", 0.85))
        else:
            groups.append(("bestiary-and-wilds", 1, cat.replace("_", " ").title(), 1.0))

    elif t == "spells":
        if cat in ("necromancy", "blood", "witchery"):
            groups.append(("dark-arts-and-undead", 1, cat.replace("_", " ").title(), 1.0))
            groups.append(("arcane-magic", 0, "Spellcraft", 0.9))
        elif cat == "priest":
            groups.append(("pantheons-and-faith", 1, "Priest Prayers", 1.0))
            groups.append(("arcane-magic", 0, "Divine Magic", 0.85))
        elif cat == "crystal":
            groups.append(("psionics-and-mind", 1, "Crystal Magic", 1.0))
            groups.append(("arcane-magic", 0, "Spellcraft", 0.9))
        elif cat == "faerie":
            groups.append(("bestiary-and-wilds", 1, "Faerie Magic", 1.0))
            groups.append(("arcane-magic", 0, "Spellcraft", 0.85))
        else:
            groups.append(("arcane-magic", 1, cat.replace("_", " ").title(), 1.0))

    elif t == "psionics":
        groups.append(("psionics-and-mind", 1, f"{cat.title()} Psionics", 1.0))

    elif t == "skills":
        if cat in ("weapon_proficiency", "hand_to_hand", "military", "physical"):
            groups.append(("core-mechanics", 1, cat.replace("_", " ").title(), 1.0))
        elif cat in ("wilderness", "horsemanship"):
            groups.append(("bestiary-and-wilds", 1, cat.replace("_", " ").title(), 1.0))
            groups.append(("core-mechanics", 0, "Skills", 0.8))
        else:
            groups.append(("peoples-and-cultures", 1, cat.replace("_", " ").title(), 1.0))
            groups.append(("core-mechanics", 0, "Skills", 0.8))

    elif t == "items":
        if cat == "rune_weapon":
            groups.append(("dark-arts-and-undead", 1, "Rune Weapons", 1.0))
            groups.append(("arcane-magic", 0, "Enchanted Relics", 0.9))
        elif cat in ("magic_item", "potion"):
            groups.append(("arcane-magic", 1, cat.replace("_", " ").title(), 1.0))
        elif cat == "crystal_item":
            groups.append(("psionics-and-mind", 1, "Crystal Items", 1.0))
            groups.append(("arcane-magic", 0, "Crystal Craft", 0.85))
        elif cat == "herb_poison":
            groups.append(("bestiary-and-wilds", 1, "Herbs & Poisons", 1.0))
        elif cat in ("weapon", "armor", "shield"):
            groups.append(("core-mechanics", 1, f"Arms & {cat.title()}", 1.0))
        elif cat == "vehicle_ship":
            groups.append(("palladium-world-atlas", 1, "Ships & Transport", 1.0))
            groups.append(("peoples-and-cultures", 0, "Trade & Seafaring", 0.8))
        else:
            groups.append(("peoples-and-cultures", 1, "Equipment & Trade", 1.0))

    elif t == "deities":
        rank = str(ent.fields.get("deity_rank") or "").lower()
        pantheon = str(ent.fields.get("pantheon") or "Other")
        if rank in ("old_one", "demon_lord", "deevil_lord") or any(
            k in pantheon.lower() for k in ("darkness", "death", "hades", "dyval", "old ones", "taut")
        ):
            groups.append(("dark-arts-and-undead", 1, pantheon, 1.0))
            groups.append(("pantheons-and-faith", 0, "Dark Pantheons", 0.9))
        else:
            groups.append(("pantheons-and-faith", 1, pantheon, 1.0))

    elif t == "locations":
        region = str(ent.fields.get("parent_region") or "The Palladium World").strip()
        groups.append(("palladium-world-atlas", 1, region, 1.0))
        if any(k in text_low for k in ("old ones", "land of the damned", "undead", "hades", "dyval")):
            groups.append(("dark-arts-and-undead", 0, "Cursed Realms", 0.8))

    return groups or [("core-mechanics", 1, "General", 0.5)]


def build_alias_maps(
    entities: dict[tuple[str, str], EntityRecord],
) -> tuple[
    dict[str, list[EntityRecord]],
    dict[str, dict[str, list[EntityRecord]]],
    dict[str, list[EntityRecord]],
]:
    """Build surface-form lookup tables:
      1. global_prose_aliases: high-precision surface terms safe for free-prose matching
      2. typed_aliases: per-table aliases (allows short exact terms in typed structured fields)
      3. base_name_index: normalized base name -> entities (for edition counterparts & duplicates)
    """
    global_prose: dict[str, list[EntityRecord]] = collections.defaultdict(list)
    typed: dict[str, dict[str, list[EntityRecord]]] = {
        t: collections.defaultdict(list) for t in ENTITY_TABLES
    }
    base_name_index: dict[str, list[EntityRecord]] = collections.defaultdict(list)

    for ent in entities.values():
        norm_base = normalize_name_key(ent.name)
        if norm_base:
            base_name_index[norm_base].append(ent)

        # Build candidate aliases for this entity
        raw_forms: set[str] = {ent.name.strip()}
        # Strip O.C.C. / R.C.C. / parenthetical edition tags
        stripped = re.sub(
            r"\s*\((?:1e|2e|1st edition|2nd edition|overview|revised|optional|npc|n\.p\.c\.|pc)\)\s*$",
            "",
            ent.name.strip(),
            flags=re.IGNORECASE,
        )
        stripped = re.sub(
            r"\s+(?:o\.c\.c\.|r\.c\.c\.|n\.p\.c\.|p\.c\.c\.)$",
            "",
            stripped,
            flags=re.IGNORECASE,
        ).strip()
        if stripped:
            raw_forms.add(stripped)

        # For deities like "Horus, The Great Sphinx" or "Set, Lord of Darkness", add first clause if >= 4 chars
        if ent.entity_type == "deities" and "," in stripped:
            first_part = stripped.split(",", 1)[0].strip()
            if len(first_part) >= 4:
                raw_forms.add(first_part)

        # For locations starting with "The ", add unprefixed form
        if ent.entity_type == "locations" and stripped.lower().startswith("the "):
            no_the = stripped[4:].strip()
            if len(no_the) >= 5:
                raw_forms.add(no_the)

        # For skills like "Hand to Hand: Basic", also allow "Hand to Hand Basic"; for "W.P. Sword", allow "WP Sword"
        if ent.entity_type == "skills":
            if stripped.startswith("W.P. "):
                raw_forms.add("WP " + stripped[5:])
                raw_forms.add("W.P." + stripped[4:])
            if ":" in stripped:
                raw_forms.add(stripped.replace(":", ""))
            if "/" in stripped:
                for sub in stripped.split("/"):
                    sub_s = sub.strip()
                    if len(sub_s) >= 4:
                        raw_forms.add(sub_s)

        for form in raw_forms:
            low = re.sub(r"\s+", " ", form).strip().lower()
            if not low or len(low) < 2:
                continue
            typed[ent.entity_type][low].append(ent)

            # Free-prose eligibility: must be >= 5 chars (or multi-word >= 5 chars), not a stopword,
            # and not a noisy generic phrase like "Kingdom" or "City of..."
            if (
                len(low) >= 5
                and low not in PROSE_STOP_TERMS
                and not low.startswith("key places in")
                and not low.startswith("cities of note")
                and not low.startswith("an empire with")
                and not re.match(r"^[a-z0-9]{1,4}$", low)
                and "?" not in low
                and "see " not in low
            ):
                # Avoid single generic words for items/skills/animals in free prose unless proper-noun-like
                is_single_word = " " not in low and "-" not in low
                if is_single_word and ent.entity_type in ("items", "skills") and len(low) < 9:
                    continue
                if is_single_word and ent.entity_type == "creatures" and ent.category == "animal" and len(low) < 8:
                    continue
                global_prose[low].append(ent)

    return global_prose, typed, base_name_index


def choose_best_target(
    candidates: list[EntityRecord],
    source: EntityRecord,
    preferred_types: tuple[str, ...] | None = None,
) -> EntityRecord | None:
    """Disambiguate candidate target entities cleanly for a given source entity."""
    filtered = [
        c for c in candidates
        if not (c.entity_type == source.entity_type and c.slug == source.slug)
    ]
    if not filtered:
        return None

    def score(c: EntityRecord) -> tuple[int, int, int, int, str]:
        type_match = 0
        if preferred_types:
            type_match = 100 - preferred_types.index(c.entity_type) if c.entity_type in preferred_types else 0
        else:
            type_match = DOMAIN_PRIORITY.get(c.entity_type, 0)
        # Prefer same edition, then 2e canonical, then Core B01, then shorter canonical slug
        ed_score = 3 if c.edition == source.edition else (2 if c.edition == "2e" else 1)
        core_score = 2 if c.book_code == "B01" else (1 if c.book_code == source.book_code else 0)
        clean_score = 1 if c.megaverse_leak_flag == 0 else 0
        return (type_match, clean_score, ed_score, core_score, -len(c.slug))

    filtered.sort(key=score, reverse=True)
    return filtered[0]


def compile_term_regex(terms: list[str]) -> re.Pattern[str] | None:
    """Compile a longest-first word-boundary regex for fast multi-term scanning."""
    if not terms:
        return None
    # Sort longest first so "Greater Demon" beats "Demon", "Fire Ball" beats "Fire"
    ordered = sorted(set(terms), key=lambda s: (-len(s), s))
    pattern = r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(t) for t in ordered) + r")(?![A-Za-z0-9])"
    return re.compile(pattern, re.IGNORECASE)


def extract_wiki_links(
    conn: sqlite3.Connection,
    entities: dict[tuple[str, str], EntityRecord],
) -> tuple[list[EdgeCandidate], dict[tuple[str, str], list[EdgeCandidate]]]:
    """Extract high-precision, evidence-backed wiki links across all 2,355 entities."""
    global_prose, typed_aliases, base_name_index = build_alias_maps(entities)

    # Compile domain-specific regexes once (super fast: ~0.4s across all 2,355 entities!)
    prose_rx = compile_term_regex(list(global_prose.keys()))
    typed_rxs: dict[str, re.Pattern[str] | None] = {
        tbl: compile_term_regex(
            [k for k in typed_aliases[tbl].keys() if len(k) >= 3 and k not in ("the", "and", "all", "any", "one", "two", "see")]
        )
        for tbl in ("skills", "races", "occs", "spells", "psionics", "locations", "deities", "items")
    }

    # Build pantheon leaders for deities
    pantheon_leaders: dict[str, EntityRecord] = {}
    rank_weight = {
        "old_one": 9, "greater_god": 8, "demon_lord": 7, "deevil_lord": 7,
        "elemental_lord": 6, "lesser_god": 5, "demigod": 4, "spirit_totem": 3, "other": 1,
    }
    by_pantheon: dict[str, list[EntityRecord]] = collections.defaultdict(list)
    for ent in entities.values():
        if ent.entity_type == "deities":
            by_pantheon[ent.category].append(ent)
    for pan, members in by_pantheon.items():
        members.sort(
            key=lambda e: (
                rank_weight.get(str(e.fields.get("deity_rank") or "other"), 0),
                1 if "overview" in e.name.lower() else 0,
                -e.master_page,
            ),
            reverse=True,
        )
        if members:
            pantheon_leaders[pan] = members[0]

    # Resolve canonical hub entities for structural fallback anchors
    def resolve_anchor(etype: str, candidates: tuple[str, ...]) -> EntityRecord | None:
        for sl in candidates:
            if (etype, sl) in entities:
                return entities[(etype, sl)]
        return None

    rule_magic = resolve_anchor("rules", ("how-magic-works-p-p-e-sources",))
    rule_blood = resolve_anchor("rules", ("blood-sacrifice-to-acquire-p-p-e-mysteries-of-magic",))
    rule_psionics = resolve_anchor("rules", ("determining-psionics-random-psionics-table", "psychic-combat-saving-throws-against-psionics"))
    rule_skills = resolve_anchor("rules", ("skills-skill-selection-skill-bonuses",))
    rule_h2h = resolve_anchor("rules", ("hand-to-hand-combat-progression",))
    rule_armor = resolve_anchor("rules", ("body-armor-armor-rating-a-r-superior-armor",))
    rule_combat = resolve_anchor("rules", ("combat-sequence-5-step-melee-resolution",))
    rule_xp = resolve_anchor("rules", ("experience-point-tables-by-o-c-c",))

    all_edges: list[EdgeCandidate] = []
    edges_by_source: dict[tuple[str, str], list[EdgeCandidate]] = collections.defaultdict(list)
    seen_keys: set[tuple[str, str, str, str, str]] = set()

    def add_edge(
        src: EntityRecord,
        dst: EntityRecord,
        relation: str,
        note: str,
        field_rank: int,
        char_pos: int,
        matched_field: str,
        matched_term: str,
        is_structural: bool = False,
    ) -> None:
        if src.entity_type == dst.entity_type and src.slug == dst.slug:
            return
        key = (src.entity_type, src.slug, dst.entity_type, dst.slug, relation)
        if key in seen_keys:
            return
        seen_keys.add(key)
        ec = EdgeCandidate(
            from_type=src.entity_type,
            from_slug=src.slug,
            to_type=dst.entity_type,
            to_slug=dst.slug,
            relation=relation,
            evidence_master_page=src.master_page,
            note=note,
            field_rank=field_rank,
            char_pos=char_pos,
            matched_field=matched_field,
            matched_term=matched_term,
            is_structural=is_structural,
        )
        all_edges.append(ec)
        edges_by_source[(src.entity_type, src.slug)].append(ec)

    # 1. Edition counterparts (2e <-> 1e/1e_revised sharing normalized base name)
    for norm_name, group in base_name_index.items():
        if len(group) < 2:
            continue
        by_type: dict[str, list[EntityRecord]] = collections.defaultdict(list)
        for e in group:
            by_type[e.entity_type].append(e)
        for etype, members in by_type.items():
            ed_2e = [m for m in members if m.edition == "2e"]
            ed_1e = [m for m in members if m.edition != "2e"]
            for m2 in ed_2e:
                for m1 in ed_1e:
                    add_edge(
                        m2, m1, "edition_counterpart",
                        f"2nd Edition counterpart to {m1.book_code} ({m1.edition}) entry",
                        field_rank=80, char_pos=0, matched_field="name", matched_term=m1.name,
                        is_structural=True,
                    )

    # Helper to scan a typed field against one target table's alias regex
    def scan_typed_field(
        src: EntityRecord,
        field_name: str,
        target_table: str,
        relation: str,
        field_rank: int,
        max_links: int = 12,
        skip_short_common: bool = False,
    ) -> None:
        raw_val = src.fields.get(field_name)
        if not raw_val:
            return
        text = str(raw_val)
        rx = typed_rxs.get(target_table)
        if not rx:
            return
        count = 0
        seen_targets: set[str] = set()
        for m in rx.finditer(text):
            term_low = re.sub(r"\s+", " ", m.group(0)).strip().lower()
            if skip_short_common and (len(term_low) < 4 or term_low in PROSE_STOP_TERMS):
                continue
            cands = typed_aliases[target_table].get(term_low)
            if not cands:
                continue
            dst = choose_best_target(cands, src, preferred_types=(target_table,))
            if not dst or dst.slug in seen_targets:
                continue
            seen_targets.add(dst.slug)
            add_edge(
                src, dst, relation,
                f"Matched '{m.group(0)}' in {field_name}",
                field_rank=field_rank, char_pos=m.start(),
                matched_field=field_name, matched_term=m.group(0),
            )
            count += 1
            if count >= max_links:
                break

    # 2. Domain-specific structured field extraction
    for ent in entities.values():
        t = ent.entity_type
        if t == "occs":
            scan_typed_field(ent, "hand_to_hand", "skills", "grants_skill", field_rank=18, max_links=4)
            scan_typed_field(ent, "occ_skills_json", "skills", "grants_skill", field_rank=16, max_links=16)
            scan_typed_field(ent, "racial_restrictions", "races", "allowed_race", field_rank=12, max_links=10)
            scan_typed_field(ent, "special_abilities_json", "spells", "grants_spell", field_rank=14, max_links=10, skip_short_common=True)
            scan_typed_field(ent, "special_abilities_json", "psionics", "grants_psionic", field_rank=14, max_links=8, skip_short_common=True)
            scan_typed_field(ent, "starting_equipment", "items", "wields", field_rank=19, max_links=8)
            if ent.category == "clergy":
                scan_typed_field(ent, "summary", "deities", "worships", field_rank=3, max_links=6, skip_short_common=True)
                scan_typed_field(ent, "name", "deities", "worships", field_rank=1, max_links=3, skip_short_common=True)
            if rule_xp:
                add_edge(
                    ent, rule_xp, "references",
                    "O.C.C. advancement governed by Experience Point Tables",
                    field_rank=90, char_pos=0, matched_field="xp_table_ref", matched_term="Experience Point Tables",
                    is_structural=True,
                )

        elif t == "races":
            scan_typed_field(ent, "allowed_occs_note", "occs", "allowed_race", field_rank=12, max_links=10, skip_short_common=True)
            scan_typed_field(ent, "natural_abilities_json", "psionics", "grants_psionic", field_rank=14, max_links=6, skip_short_common=True)
            scan_typed_field(ent, "natural_abilities_json", "spells", "grants_spell", field_rank=14, max_links=6, skip_short_common=True)

        elif t == "creatures":
            scan_typed_field(ent, "habitat", "locations", "inhabits", field_rank=12, max_links=6, skip_short_common=True)
            scan_typed_field(ent, "magic_psionics_summary", "spells", "grants_spell", field_rank=14, max_links=8, skip_short_common=True)
            scan_typed_field(ent, "magic_psionics_summary", "psionics", "grants_psionic", field_rank=14, max_links=8, skip_short_common=True)

        elif t == "deities":
            scan_typed_field(ent, "priest_powers", "spells", "grants_spell", field_rank=14, max_links=8, skip_short_common=True)
            scan_typed_field(ent, "priest_powers", "psionics", "grants_psionic", field_rank=14, max_links=6, skip_short_common=True)
            scan_typed_field(ent, "summary", "locations", "references", field_rank=4, max_links=6, skip_short_common=True)
            leader = pantheon_leaders.get(ent.category)
            if leader and leader.slug != ent.slug:
                add_edge(
                    ent, leader, "references",
                    f"Member of {ent.category} pantheon",
                    field_rank=70, char_pos=0, matched_field="pantheon", matched_term=ent.category,
                    is_structural=True,
                )

        elif t == "locations":
            # Parent region anchor
            pr = str(ent.fields.get("parent_region") or "").strip()
            if pr:
                anchor_slugs = PARENT_REGION_ANCHORS.get(pr.lower(), ())
                anchor = resolve_anchor("locations", anchor_slugs)
                if anchor and anchor.slug != ent.slug:
                    add_edge(
                        ent, anchor, "references",
                        f"Located within parent region '{pr}'",
                        field_rank=5, char_pos=0, matched_field="parent_region", matched_term=pr,
                    )
            scan_typed_field(ent, "major_races", "races", "inhabits", field_rank=12, max_links=10)
            scan_typed_field(ent, "summary", "deities", "worships", field_rank=6, max_links=4, skip_short_common=True)

        elif t == "items":
            scan_typed_field(ent, "powers_properties", "spells", "grants_spell", field_rank=4, max_links=8, skip_short_common=True)
            scan_typed_field(ent, "powers_properties", "psionics", "grants_psionic", field_rank=4, max_links=6, skip_short_common=True)
            if ent.category in ("armor", "shield") and rule_armor:
                add_edge(
                    ent, rule_armor, "references",
                    "Armor Rating & S.D.C. governed by Body Armor rules",
                    field_rank=85, char_pos=0, matched_field="item_type", matched_term=ent.category,
                    is_structural=True,
                )
            elif ent.category == "weapon" and rule_combat:
                add_edge(
                    ent, rule_combat, "references",
                    "Weapon strike & damage resolved via Combat Sequence",
                    field_rank=85, char_pos=0, matched_field="item_type", matched_term="weapon",
                    is_structural=True,
                )
            elif ent.category in ("magic_item", "rune_weapon", "potion", "crystal_item") and rule_magic:
                add_edge(
                    ent, rule_magic, "references",
                    "Enchanted item powered by P.P.E. / magic mechanics",
                    field_rank=85, char_pos=0, matched_field="item_type", matched_term=ent.category,
                    is_structural=True,
                )

        elif t == "spells":
            anchor_rule = rule_blood if ent.category == "blood" and rule_blood else rule_magic
            if anchor_rule:
                add_edge(
                    ent, anchor_rule, "references",
                    f"{ent.category.replace('_', ' ').title()} spell governed by Core Magic & P.P.E. rules",
                    field_rank=85, char_pos=0, matched_field="tradition", matched_term=ent.category,
                    is_structural=True,
                )

        elif t == "psionics":
            if rule_psionics:
                add_edge(
                    ent, rule_psionics, "references",
                    f"{ent.category.title()} psionic power governed by Psionics & I.S.P. rules",
                    field_rank=85, char_pos=0, matched_field="category", matched_term=ent.category,
                    is_structural=True,
                )

        elif t == "skills":
            anchor_rule = rule_h2h if ent.category == "hand_to_hand" and rule_h2h else rule_skills
            if anchor_rule:
                add_edge(
                    ent, anchor_rule, "references",
                    f"{ent.category.replace('_', ' ').title()} skill governed by Core Skill rules",
                    field_rank=85, char_pos=0, matched_field="category", matched_term=ent.category,
                    is_structural=True,
                )

    # 3. Free-prose high-precision wiki-link extraction (captures first-link lore paths!)
    prose_fields_by_table: dict[str, tuple[str, ...]] = {
        "occs": ("summary", "occ_related_skills_note", "special_abilities_json"),
        "races": ("summary", "disposition", "natural_abilities_json"),
        "creatures": ("summary", "habitat", "vulnerabilities", "magic_psionics_summary"),
        "spells": ("description", "limitations"),
        "psionics": ("description",),
        "skills": ("description", "prerequisites"),
        "items": ("powers_properties", "description"),
        "deities": ("summary", "domains", "priest_powers", "holy_symbols"),
        "locations": ("summary", "economy_trade", "military_notes", "government_ruler"),
        "rules": ("summary", "body_text"),
    }

    if prose_rx:
        for ent in entities.values():
            fields_to_scan = prose_fields_by_table.get(ent.entity_type, ("summary", "description"))
            prose_links_added = 0
            seen_prose_targets: set[tuple[str, str]] = set()
            for f_idx, fname in enumerate(fields_to_scan):
                raw_text = ent.fields.get(fname)
                if not raw_text:
                    continue
                text = str(raw_text)
                for m in prose_rx.finditer(text):
                    term_low = re.sub(r"\s+", " ", m.group(0)).strip().lower()
                    cands = global_prose.get(term_low)
                    if not cands:
                        continue
                    dst = choose_best_target(cands, ent)
                    if not dst:
                        continue
                    # Avoid trivial self-edition duplicate as prose first-link
                    if (
                        dst.entity_type == ent.entity_type
                        and normalize_name_key(dst.name) == normalize_name_key(ent.name)
                    ):
                        continue
                    tkey = (dst.entity_type, dst.slug)
                    if tkey in seen_prose_targets:
                        continue
                    seen_prose_targets.add(tkey)
                    # Determine natural relation type
                    rel = "references"
                    if ent.entity_type == "creatures" and dst.entity_type == "locations" and fname == "habitat":
                        rel = "inhabits"
                    elif ent.entity_type in ("races", "locations") and dst.entity_type == "deities":
                        rel = "worships"
                    elif ent.entity_type == "items" and dst.entity_type == "spells":
                        rel = "grants_spell"
                    add_edge(
                        ent, dst, rel,
                        f"First-mention wiki link '{m.group(0)}' in {fname}",
                        field_rank=1 + f_idx, char_pos=m.start(),
                        matched_field=fname, matched_term=m.group(0),
                    )
                    prose_links_added += 1
                    if prose_links_added >= 14:
                        break
                if prose_links_added >= 14:
                    break

    return all_edges, edges_by_source


def compute_first_link_paths(
    entities: dict[tuple[str, str], EntityRecord],
    edges_by_source: dict[tuple[str, str], list[EdgeCandidate]],
    primary_group_map: dict[tuple[str, str], str],
    group_hubs: dict[str, tuple[str, str]],
) -> dict[tuple[str, str], dict[str, Any]]:
    """Compute canonical First-Link and full First-Link Path (A -> B -> C -> Hub/Cycle) per entity."""
    # Step 1: Select canonical first outgoing link for every entity
    first_choice: dict[tuple[str, str], EdgeCandidate | None] = {}
    for key, ent in entities.items():
        cands = edges_by_source.get(key, [])
        if not cands:
            first_choice[key] = None
            continue
        # Sort: explicit lore links before structural fallbacks, then field_rank, then earliest char_pos
        ordered = sorted(
            cands,
            key=lambda e: (
                1 if e.is_structural else 0,
                1 if e.relation == "edition_counterpart" else 0,
                e.field_rank,
                e.char_pos,
                e.to_type,
                e.to_slug,
            ),
        )
        first_choice[key] = ordered[0]

    # Step 2: Follow first-link chains with cycle detection
    results: dict[tuple[str, str], dict[str, Any]] = {}
    max_depth = 18

    for key, ent in entities.items():
        fc = first_choice.get(key)
        path_nodes: list[dict[str, str]] = [
            {
                "type": ent.entity_type,
                "slug": ent.slug,
                "name": ent.name,
                "group": primary_group_map.get(key, "core-mechanics"),
            }
        ]
        visited: set[tuple[str, str]] = {key}
        cycle_detected = 0
        cur_key = key
        steps = 0

        while steps < max_depth:
            nxt_edge = first_choice.get(cur_key)
            if not nxt_edge:
                break
            nxt_key = (nxt_edge.to_type, nxt_edge.to_slug)
            if nxt_key not in entities:
                break
            nxt_ent = entities[nxt_key]
            path_nodes.append(
                {
                    "type": nxt_ent.entity_type,
                    "slug": nxt_ent.slug,
                    "name": nxt_ent.name,
                    "group": primary_group_map.get(nxt_key, "core-mechanics"),
                    "relation": nxt_edge.relation,
                }
            )
            steps += 1
            if nxt_key in visited:
                cycle_detected = 1
                break
            visited.add(nxt_key)
            cur_key = nxt_key
            # Stop cleanly once we reach a canonical subject-group hub (so hubs act as attractors on 1+ hops)
            if nxt_key in group_hubs.values() and steps >= 1:
                break

        terminal = path_nodes[-1]
        results[key] = {
            "entity_type": ent.entity_type,
            "entity_slug": ent.slug,
            "first_target_type": fc.to_type if fc else None,
            "first_target_slug": fc.to_slug if fc else None,
            "first_relation": fc.relation if fc else None,
            "matched_field": fc.matched_field if fc else None,
            "matched_term": fc.matched_term if fc else None,
            "path_json": json.dumps(path_nodes, ensure_ascii=False),
            "path_length": max(0, len(path_nodes) - 1),
            "terminal_type": terminal["type"] if len(path_nodes) > 1 else None,
            "terminal_slug": terminal["slug"] if len(path_nodes) > 1 else None,
            "cycle_detected": cycle_detected,
            "content_hash": ent.content_hash,
        }

    return results


def _parse_first_int(val: Any) -> int | None:
    if val is None:
        return None
    m = re.search(r"\d+", str(val))
    return int(m.group(0)) if m else None


def _alignment_polarity(val: Any) -> str | None:
    if not val:
        return None
    s = str(val).lower()
    has_good = any(k in s for k in ("principled", "scrupulous", "good"))
    has_evil = any(k in s for k in ("diabolic", "miscreant", "aberrant", "evil"))
    if has_good and not has_evil:
        return "good"
    if has_evil and not has_good:
        return "evil"
    return None


def audit_wiki_inconsistencies(
    conn: sqlite3.Connection,
    entities: dict[tuple[str, str], EntityRecord],
    edges_by_source: dict[tuple[str, str], list[EdgeCandidate]],
) -> list[dict[str, Any]]:
    """Detect glaring lore, edition, duplicate, collision, leak, and dangling-reference
    inconsistencies for human review WITHOUT modifying RAW lore.
    """
    findings: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str, str, str, str]] = set()

    # Load existing PF-ISS-* codes mapped to affected entities so we cross-reference cleanly
    issue_by_entity: dict[tuple[str, str], str] = {}
    for code, etype, eslug in conn.execute(
        "SELECT issue_code, affected_entity_type, affected_entity_slug FROM rules_issues "
        "WHERE affected_entity_type IS NOT NULL AND affected_entity_slug IS NOT NULL"
    ).fetchall():
        issue_by_entity[(str(etype), str(eslug))] = str(code)
    for code, etype, eslug in conn.execute(
        "SELECT ri.issue_code, r.target_table, r.target_slug FROM rectifications r "
        "JOIN rules_issues ri ON ri.id = r.issue_id"
    ).fetchall():
        issue_by_entity.setdefault((str(etype), str(eslug)), str(code))

    def add_finding(
        kind: str,
        severity: str,
        title: str,
        a: EntityRecord,
        b: EntityRecord | None,
        verbatim_a: str | None,
        verbatim_b: str | None,
        summary: str,
        review_note: str,
    ) -> None:
        pkey = (
            kind,
            a.entity_type,
            a.slug,
            b.entity_type if b else "",
            b.slug if b else "",
        )
        rev_key = (
            kind,
            b.entity_type if b else "",
            b.slug if b else "",
            a.entity_type,
            a.slug,
        )
        if pkey in seen_pairs or rev_key in seen_pairs:
            return
        seen_pairs.add(pkey)
        rel_issue = issue_by_entity.get((a.entity_type, a.slug)) or (
            issue_by_entity.get((b.entity_type, b.slug)) if b else None
        )
        findings.append(
            {
                "kind": kind,
                "severity": severity,
                "status": "linked_issue" if rel_issue else "needs_review",
                "title": title,
                "entity_a_type": a.entity_type,
                "entity_a_slug": a.slug,
                "entity_b_type": b.entity_type if b else None,
                "entity_b_slug": b.slug if b else None,
                "evidence_a_master_page": a.master_page,
                "evidence_b_master_page": b.master_page if b else None,
                "verbatim_a": (verbatim_a or "")[:320] or None,
                "verbatim_b": (verbatim_b or "")[:320] or None,
                "summary": summary,
                "review_note": review_note,
                "related_issue_code": rel_issue,
            }
        )

    # 1. Duplicate / OCR-split entities in the SAME table & SAME book (or identical normalized name + same edition)
    by_tbl_book_norm: dict[tuple[str, str, str], list[EntityRecord]] = collections.defaultdict(list)
    for ent in entities.values():
        norm = normalize_name_key(ent.name)
        if norm:
            by_tbl_book_norm[(ent.entity_type, ent.book_code, norm)].append(ent)

    for (tbl, bk, norm), group in by_tbl_book_norm.items():
        if len(group) >= 2:
            group.sort(key=lambda e: e.master_page)
            a = group[0]
            singular = ENTITY_SINGULAR_LABELS.get(tbl, tbl.upper())
            for b in group[1:]:
                # Ignore spells deliberately appearing in two distinct traditions (e.g. Invocation vs Elemental Fire)
                if tbl == "spells" and a.category != b.category:
                    continue
                add_finding(
                    kind="duplicate_entity",
                    severity="high",
                    title=f"Duplicate {singular} entry in {bk}: {a.name} ({a.slug} vs {b.slug})",
                    a=a, b=b,
                    verbatim_a=f"{a.name} [{a.book_code} {a.master_ref}] slug={a.slug}",
                    verbatim_b=f"{b.name} [{b.book_code} {b.master_ref}] slug={b.slug}",
                    summary=(
                        f"Both '{a.slug}' ({a.master_ref}) and '{b.slug}' ({b.master_ref}) appear under the same "
                        f"normalized name '{a.name}' in {bk} ({tbl}). Likely an OCR-variant duplicate or double extraction."
                    ),
                    review_note="Review verbatim book pages and confirm whether one slug should be merged or annotated as an alternate printing.",
                )

    # 1b. Near-duplicate OCR typos on adjacent pages in the same book (e.g., Mount Nimro vs Mount Nimrod, Adtaodan vs Adraodan)
    by_tbl_book: dict[tuple[str, str], list[EntityRecord]] = collections.defaultdict(list)
    for ent in entities.values():
        by_tbl_book[(ent.entity_type, ent.book_code)].append(ent)

    def is_ocr_near_duplicate(s1: str, s2: str) -> bool:
        """True if two strings differ by 1 interior/spacing OCR character (never different numbers or word-initial letters like Call/Ball)."""
        if abs(len(s1) - len(s2)) > 1 or s1 == s2:
            return False
        if re.findall(r"\d+", s1) != re.findall(r"\d+", s2):
            return False
        # Spacing-only difference (e.g., "hammer head shark" vs "hammerhead shark")
        if s1.replace(" ", "") == s2.replace(" ", ""):
            return True
        if len(s1) == len(s2):
            diff_positions = [idx for idx, (c1, c2) in enumerate(zip(s1, s2)) if c1 != c2]
            if len(diff_positions) != 1:
                return False
            pos = diff_positions[0]
            # Exclude differing first letters of words (e.g. Call Lightning vs Ball Lightning, Fort Mirr vs Fort Tirr)
            if pos == 0 or s1[pos - 1] == " ":
                return False
            return True
        short, long_ = (s1, s2) if len(s1) < len(s2) else (s2, s1)
        i = j = diffs = 0
        diff_pos = -1
        while i < len(short) and j < len(long_):
            if short[i] != long_[j]:
                diffs += 1
                diff_pos = j
                if diffs > 1:
                    return False
                j += 1
            else:
                i += 1
                j += 1
        if diff_pos == 0 or (diff_pos > 0 and long_[diff_pos - 1] == " "):
            return False
        return True

    for (tbl, bk), group in by_tbl_book.items():
        if len(group) < 2:
            continue
        for i in range(len(group)):
            a = group[i]
            na = normalize_name_key(a.name)
            if len(na) < 7:
                continue
            for j in range(i + 1, len(group)):
                b = group[j]
                if abs(a.master_page - b.master_page) > 4:
                    continue
                nb = normalize_name_key(b.name)
                if len(nb) < 7 or na == nb:
                    continue
                if is_ocr_near_duplicate(na, nb):
                    add_finding(
                        kind="duplicate_entity",
                        severity="high",
                        title=f"Near-duplicate / OCR typo in {bk}: '{a.name}' vs '{b.name}'",
                        a=a, b=b,
                        verbatim_a=f"{a.name} [{a.book_code} {a.master_ref}]",
                        verbatim_b=f"{b.name} [{b.book_code} {b.master_ref}]",
                        summary=(
                            f"'{a.name}' ({a.master_ref}) and '{b.name}' ({b.master_ref}) differ by 1 OCR character/space "
                            f"within 4 pages of {bk} ({tbl}), indicating a probable OCR spelling split."
                        ),
                        review_note="Inspect the verbatim source page to verify canonical Palladium spelling; preserve RAW quote while merging/linking.",
                    )

    # 2. Cross-type collisions on the SAME book + nearby page (e.g., Winged Serpent Men in creatures AND locations)
    by_book_norm: dict[tuple[str, str], list[EntityRecord]] = collections.defaultdict(list)
    for ent in entities.values():
        norm = normalize_name_key(ent.name)
        if norm and len(norm) >= 5:
            by_book_norm[(ent.book_code, norm)].append(ent)

    for (bk, norm), group in by_book_norm.items():
        types = {e.entity_type for e in group}
        if len(types) < 2:
            continue
        # Legitimate cross-type pairs: races+skills (Language: Wolfen), spells+psionics (See Aura), creatures+races (Dragonmen)
        legit_pairs = {
            frozenset({"races", "skills"}),
            frozenset({"spells", "psionics"}),
            frozenset({"creatures", "races"}),
            frozenset({"creatures", "items"}),
        }
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                if a.entity_type == b.entity_type:
                    continue
                if frozenset({a.entity_type, b.entity_type}) in legit_pairs:
                    continue
                if abs(a.master_page - b.master_page) <= 3:
                    add_finding(
                        kind="cross_type_collision",
                        severity="high",
                        title=f"Cross-domain classification conflict in {bk}: '{a.name}' ({a.entity_type} vs {b.entity_type})",
                        a=a, b=b,
                        verbatim_a=f"{a.entity_type}: {a.name} [{a.book_code} {a.master_ref}]",
                        verbatim_b=f"{b.entity_type}: {b.name} [{b.book_code} {b.master_ref}]",
                        summary=(
                            f"'{a.name}' appears on {a.master_ref}/{b.master_ref} in {bk} under BOTH "
                            f"'{a.entity_type}' and '{b.entity_type}'."
                        ),
                        review_note="Verify which domain classification matches the book heading and reclassify or cross-link cleanly.",
                    )

    # 3. Cross-book / Cross-edition Stat & Alignment Contradictions
    by_type_norm: dict[tuple[str, str], list[EntityRecord]] = collections.defaultdict(list)
    for ent in entities.values():
        norm = normalize_name_key(ent.name)
        if norm and len(norm) >= 4:
            by_type_norm[(ent.entity_type, norm)].append(ent)

    for (tbl, norm), group in by_type_norm.items():
        if len(group) < 2:
            continue
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                if a.book_code == b.book_code and a.category == b.category:
                    continue

                if tbl == "spells" and a.category == b.category:
                    lvl_a, lvl_b = _parse_first_int(a.fields.get("spell_level")), _parse_first_int(b.fields.get("spell_level"))
                    ppe_a, ppe_b = _parse_first_int(a.fields.get("ppe_cost_min")), _parse_first_int(b.fields.get("ppe_cost_min"))
                    if lvl_a is not None and lvl_b is not None and abs(lvl_a - lvl_b) >= 2:
                        add_finding(
                            kind="stat_contradiction",
                            severity="high",
                            title=f"Spell Level contradiction: {a.name} (Lvl {lvl_a} in {a.book_code} vs Lvl {lvl_b} in {b.book_code})",
                            a=a, b=b,
                            verbatim_a=f"Level {lvl_a}, P.P.E.: {a.fields.get('ppe_cost')} [{a.book_code} {a.master_ref}]",
                            verbatim_b=f"Level {lvl_b}, P.P.E.: {b.fields.get('ppe_cost')} [{b.book_code} {b.master_ref}]",
                            summary=f"Spell '{a.name}' ({a.category}) is listed as Level {lvl_a} in {a.book_code} ({a.edition}) but Level {lvl_b} in {b.book_code} ({b.edition}).",
                            review_note="Keep both RAW printings verbatim; clarify 2e Main Book precedence for play.",
                        )
                    elif ppe_a and ppe_b and abs(ppe_a - ppe_b) >= 10 and max(ppe_a, ppe_b) / min(ppe_a, ppe_b) >= 1.75:
                        add_finding(
                            kind="stat_contradiction",
                            severity="medium",
                            title=f"Spell P.P.E. cost divergence: {a.name} ({ppe_a} vs {ppe_b} P.P.E.)",
                            a=a, b=b,
                            verbatim_a=f"P.P.E.: {a.fields.get('ppe_cost')} [{a.book_code} {a.master_ref}]",
                            verbatim_b=f"P.P.E.: {b.fields.get('ppe_cost')} [{b.book_code} {b.master_ref}]",
                            summary=f"Spell '{a.name}' costs {ppe_a} P.P.E. in {a.book_code} vs {ppe_b} P.P.E. in {b.book_code}.",
                            review_note="Verify whether this reflects 1e->2e rebalancing or an errata discrepancy.",
                        )

                elif tbl in ("creatures", "races", "deities"):
                    ar_a = _parse_first_int(a.fields.get("natural_ar"))
                    ar_b = _parse_first_int(b.fields.get("natural_ar"))
                    if ar_a is not None and ar_b is not None and ar_a != ar_b:
                        sev = "high" if abs(ar_a - ar_b) >= 3 else "medium"
                        add_finding(
                            kind="stat_contradiction",
                            severity=sev,
                            title=f"Natural A.R. contradiction: {a.name} (A.R. {ar_a} in {a.book_code} vs A.R. {ar_b} in {b.book_code})",
                            a=a, b=b,
                            verbatim_a=f"Natural A.R.: {a.fields.get('natural_ar')} [{a.book_code} {a.master_ref}]",
                            verbatim_b=f"Natural A.R.: {b.fields.get('natural_ar')} [{b.book_code} {b.master_ref}]",
                            summary=f"'{a.name}' has Natural A.R. {ar_a} in {a.book_code} ({a.edition}) vs Natural A.R. {ar_b} in {b.book_code} ({b.edition}).",
                            review_note="Review combat A.R. drift between sourcebooks; do not silently alter RAW printed values.",
                        )
                    pol_a = _alignment_polarity(a.fields.get("alignment") or a.fields.get("alignment_tendency"))
                    pol_b = _alignment_polarity(b.fields.get("alignment") or b.fields.get("alignment_tendency"))
                    if pol_a and pol_b and pol_a != pol_b:
                        add_finding(
                            kind="alignment_conflict",
                            severity="high",
                            title=f"Alignment polarity conflict: {a.name} ({pol_a} vs {pol_b})",
                            a=a, b=b,
                            verbatim_a=f"Alignment: {a.fields.get('alignment') or a.fields.get('alignment_tendency')} [{a.book_code} {a.master_ref}]",
                            verbatim_b=f"Alignment: {b.fields.get('alignment') or b.fields.get('alignment_tendency')} [{b.book_code} {b.master_ref}]",
                            summary=f"'{a.name}' is classified {pol_a.upper()} in {a.book_code} but {pol_b.upper()} in {b.book_code}.",
                            review_note="Confirm canonical Palladium Fantasy lore alignment across printings.",
                        )

                elif tbl == "occs" and a.edition != b.edition:
                    h2h_a = str(a.fields.get("hand_to_hand") or "").strip()
                    h2h_b = str(b.fields.get("hand_to_hand") or "").strip()
                    if h2h_a and h2h_b and h2h_a.lower() != h2h_b.lower():
                        add_finding(
                            kind="edition_drift",
                            severity="medium",
                            title=f"1e/2e O.C.C. Hand-to-Hand drift: {a.name} ({a.book_code} vs {b.book_code})",
                            a=a, b=b,
                            verbatim_a=f"{a.edition}: {h2h_a} [{a.book_code} {a.master_ref}]",
                            verbatim_b=f"{b.edition}: {h2h_b} [{b.book_code} {b.master_ref}]",
                            summary=f"O.C.C. '{a.name}' lists '{h2h_a}' in {a.book_code} ({a.edition}) vs '{h2h_b}' in {b.book_code} ({b.edition}).",
                            review_note="Preserve both RAW printings; 2nd Edition takes precedence for 2e campaigns.",
                        )

                elif tbl == "items":
                    ar_a = _parse_first_int(a.fields.get("armor_rating"))
                    ar_b = _parse_first_int(b.fields.get("armor_rating"))
                    if ar_a is not None and ar_b is not None and abs(ar_a - ar_b) >= 2:
                        add_finding(
                            kind="stat_contradiction",
                            severity="medium",
                            title=f"Armor Rating contradiction: {a.name} (A.R. {ar_a} vs {ar_b})",
                            a=a, b=b,
                            verbatim_a=f"A.R. {ar_a}, S.D.C. {a.fields.get('sdc')} [{a.book_code} {a.master_ref}]",
                            verbatim_b=f"A.R. {ar_b}, S.D.C. {b.fields.get('sdc')} [{b.book_code} {b.master_ref}]",
                            summary=f"Item '{a.name}' has A.R. {ar_a} in {a.book_code} vs A.R. {ar_b} in {b.book_code}.",
                            review_note="Compare 1e vs 2e armor tables and verify canonical 2e ruling.",
                        )

    # 4. Explicit inline "(see X)" references whose target does NOT exist in the wiki
    all_norm_names = {normalize_name_key(e.name) for e in entities.values()}
    see_rx = re.compile(r"\(\s*see\s+([^()]{3,60})\)", re.IGNORECASE)
    for ent in entities.values():
        m = see_rx.search(ent.name)
        if m:
            ref_target = m.group(1).strip()
            ref_norm = normalize_name_key(ref_target)
            if ref_norm and ref_norm not in all_norm_names:
                add_finding(
                    kind="dangling_reference",
                    severity="medium",
                    title=f"Unresolved '(see {ref_target})' pointer in {ent.name}",
                    a=ent, b=None,
                    verbatim_a=f"{ent.name} [{ent.book_code} {ent.master_ref}]",
                    verbatim_b=None,
                    summary=f"Entry '{ent.name}' explicitly directs readers to '(see {ref_target})', but no entity matching '{ref_target}' exists in the compendium yet.",
                    review_note="Extract the referenced entry from the sourcebook or map it as an alias so wiki links resolve cleanly.",
                )

    # 5. Direct entity-level Megaverse / Rifts / M.D.C. contamination (only when the entity's own text carries crossover terms)
    leak_term_rx = re.compile(
        r"\b(?:M\.?D\.?C\.?|Mega[- ]Damage|Rifts\b|Coalition States|Glitter Boy|Ley Line Walker|Nightbane|Phase World|Splicers|Heroes Unlimited|Robotech)\b",
        re.IGNORECASE,
    )
    for ent in entities.values():
        if ent.megaverse_leak_flag == 1:
            own_text = " ".join(
                str(ent.fields.get(k) or "")
                for k in ("name", "summary", "description", "damage_summary", "powers_properties", "raw_excerpt")
            )
            hits = sorted(set(m.group(0) for m in leak_term_rx.finditer(own_text)))
            if hits:
                add_finding(
                    kind="megaverse_leak",
                    severity="high",
                    title=f"Megaverse / Rifts crossover term in {ent.name} ({ent.book_code}): {', '.join(hits[:3])}",
                    a=ent, b=None,
                    verbatim_a=f"{ent.entity_type}/{ent.slug} [{ent.book_code} {ent.master_ref}] terms: {', '.join(hits[:5])}",
                    verbatim_b=None,
                    summary=f"'{ent.name}' ({ent.entity_type}) directly mentions Megaverse/non-Fantasy term(s) [{', '.join(hits[:5])}] on {ent.book_code} {ent.master_ref}.",
                    review_note="Strictly separate Palladium Fantasy S.D.C. canon from Rifts/Megaverse crossover rules; keep verbatim text quarantined.",
                )

    # Sort deterministically by severity then kind then title, and assign WIKI-INC-XXX codes
    sev_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    findings.sort(
        key=lambda f: (
            sev_order.get(f["severity"], 9),
            f["kind"],
            f["entity_a_type"],
            f["entity_a_slug"],
            f["entity_b_slug"] or "",
        )
    )
    for idx, f in enumerate(findings, start=1):
        f["inconsistency_code"] = f"WIKI-INC-{idx:03d}"

    return findings


def _ensure_wiki_tables_exist(conn: sqlite3.Connection) -> bool:
    """Return True if Migration 005 tables exist in this database."""
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='wiki_subject_groups'"
    ).fetchone()
    return row is not None


def _reanchor_rules_issues_crossrefs(
    conn: sqlite3.Connection,
    entities: dict[tuple[str, str], EntityRecord],
) -> int:
    """Ensure every rules_issues row and rectification links into entity_crossrefs cleanly."""
    added = 0
    for code, etype, eslug, mp, sev in conn.execute(
        "SELECT issue_code, affected_entity_type, affected_entity_slug, primary_master_page, severity "
        "FROM rules_issues"
    ).fetchall():
        if etype in ENTITY_TABLES and eslug and (etype, eslug) in entities:
            conn.execute(
                """
                INSERT OR IGNORE INTO entity_crossrefs (
                    from_entity_type, from_entity_slug,
                    to_entity_type, to_entity_slug,
                    relation_type, evidence_master_page, note
                ) VALUES ('rules_issues', ?, ?, ?, 'contradicts', ?, ?)
                """,
                (code, etype, eslug, mp, f"Rules audit issue ({sev}) affecting {etype}/{eslug}"),
            )
            added += 1
    for code, ttbl, tslug, mp in conn.execute(
        """
        SELECT ri.issue_code, r.target_table, r.target_slug, ri.primary_master_page
        FROM rectifications r
        JOIN rules_issues ri ON ri.id = r.issue_id
        WHERE r.is_active = 1
        """
    ).fetchall():
        if ttbl in ENTITY_TABLES and tslug and (ttbl, tslug) in entities:
            conn.execute(
                """
                INSERT OR IGNORE INTO entity_crossrefs (
                    from_entity_type, from_entity_slug,
                    to_entity_type, to_entity_slug,
                    relation_type, evidence_master_page, note
                ) VALUES ('rules_issues', ?, ?, ?, 'references', ?, ?)
                """,
                (code, ttbl, tslug, mp, f"Active rectification overlay for {ttbl}/{tslug}"),
            )
            added += 1
    return added


def sync_wiki_network(
    conn: sqlite3.Connection,
    force: bool = True,
) -> dict[str, Any]:
    """Build or incrementally reconcile the entire Wiki Network inside SQLite.

    When force=False, checks wiki_change_logs (pending triggers) + entity content hashes
    and returns immediately if the wiki graph is already up to date.
    """
    if not _ensure_wiki_tables_exist(conn):
        return {"skipped": True, "reason": "wiki tables not migrated"}

    entities = load_all_entities(conn)
    pending_rows = conn.execute(
        "SELECT id, entity_type, action, old_slug, new_slug, old_name, new_name "
        "FROM wiki_change_logs WHERE processed = 0 ORDER BY id ASC"
    ).fetchall()

    # Compare content hashes to catch edits made outside trigger scope (e.g., staging reload)
    existing_hashes = {
        (str(r[0]), str(r[1])): str(r[2])
        for r in conn.execute("SELECT entity_type, entity_slug, content_hash FROM wiki_first_links").fetchall()
    }
    hash_diffs = 0
    if len(existing_hashes) != len(entities):
        hash_diffs = abs(len(existing_hashes) - len(entities)) + 1
    else:
        for k, ent in entities.items():
            if existing_hashes.get(k) != ent.content_hash:
                hash_diffs += 1

    snap = conn.execute(
        "SELECT version_hash, node_count, edge_count, inconsistency_count, last_rebuilt_at "
        "FROM wiki_graph_snapshots WHERE meta_key = 'current'"
    ).fetchone()

    if not force and not pending_rows and hash_diffs == 0 and snap is not None:
        return {
            "amended": False,
            "pending_changes_processed": 0,
            "hash_diffs": 0,
            "version_hash": snap[0],
            "node_count": snap[1],
            "edge_count": snap[2],
            "inconsistency_count": snap[3],
            "last_rebuilt_at": snap[4],
        }

    # 1. Classify subject-groups for all entities
    primary_group_map: dict[tuple[str, str], str] = {}
    group_memberships: list[tuple[str, str, str, int, str, float]] = []
    group_counts: dict[str, int] = collections.Counter()

    for key, ent in entities.items():
        assignments = classify_entity_groups(ent)
        for gslug, is_prim, subcluster, conf in assignments:
            group_memberships.append((ent.entity_type, ent.slug, gslug, is_prim, subcluster, conf))
            if is_prim:
                primary_group_map[key] = gslug
                group_counts[gslug] += 1

    # Resolve dynamic group hubs (fallback to first entity in group on small test DBs)
    resolved_hubs: dict[str, tuple[str, str]] = {}
    for g in SUBJECT_GROUPS:
        ht, hs = g["hub_entity_type"], g["hub_entity_slug"]
        if ht and hs and (ht, hs) in entities:
            resolved_hubs[g["slug"]] = (ht, hs)
        else:
            # Find any entity in this primary group
            for key, pgrp in primary_group_map.items():
                if pgrp == g["slug"]:
                    resolved_hubs[g["slug"]] = key
                    break

    # 2. Extract all lore-accurate wiki edges
    edges, edges_by_source = extract_wiki_links(conn, entities)

    # 3. Connect any still-isolated entities to their subject-group hub (structural fallback only)
    for key, ent in entities.items():
        if not edges_by_source.get(key):
            pgrp = primary_group_map.get(key, "core-mechanics")
            hub_key = resolved_hubs.get(pgrp)
            if hub_key and hub_key != key and hub_key in entities:
                hub_ent = entities[hub_key]
                ec = EdgeCandidate(
                    from_type=ent.entity_type,
                    from_slug=ent.slug,
                    to_type=hub_ent.entity_type,
                    to_slug=hub_ent.slug,
                    relation="references",
                    evidence_master_page=ent.master_page,
                    note=f"Subject-group hub anchor ({pgrp})",
                    field_rank=95,
                    char_pos=0,
                    matched_field="subject_group",
                    matched_term=pgrp,
                    is_structural=True,
                )
                edges.append(ec)
                edges_by_source[key].append(ec)

    # 4. Compute First-Link Paths across the entire wiki
    first_links = compute_first_link_paths(entities, edges_by_source, primary_group_map, resolved_hubs)

    # 5. Audit glaring inconsistencies (strictly non-destructive!)
    inconsistencies = audit_wiki_inconsistencies(conn, entities, edges_by_source)

    # 6. Compute deterministic graph version hash (changes iff wiki graph changes!)
    vh = hashlib.sha256()
    for k in sorted(entities.keys()):
        vh.update(f"N:{k[0]}:{k[1]}:{entities[k].content_hash}\n".encode("utf-8"))
    for e in sorted(edges, key=lambda x: (x.from_type, x.from_slug, x.to_type, x.to_slug, x.relation)):
        vh.update(f"E:{e.from_type}:{e.from_slug}->{e.to_type}:{e.to_slug}:{e.relation}\n".encode("utf-8"))
    for inc in inconsistencies:
        vh.update(f"I:{inc['inconsistency_code']}:{inc['kind']}:{inc['entity_a_slug']}\n".encode("utf-8"))
    version_hash = vh.hexdigest()[:16]
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # 7. Atomically write Layer 4 tables + refreshed auto-generated entity_crossrefs
    with conn:
        # Preserve curated rules_issues crossrefs; replace entity-to-entity auto crossrefs cleanly
        conn.execute(
            "DELETE FROM entity_crossrefs WHERE from_entity_type != 'rules_issues' AND to_entity_type != 'rules_issues';"
        )
        conn.executemany(
            """
            INSERT OR IGNORE INTO entity_crossrefs (
                from_entity_type, from_entity_slug,
                to_entity_type, to_entity_slug,
                relation_type, evidence_master_page, note
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    e.from_type,
                    e.from_slug,
                    e.to_type,
                    e.to_slug,
                    e.relation,
                    e.evidence_master_page,
                    e.note,
                )
                for e in edges
            ],
        )
        issues_reanchored = _reanchor_rules_issues_crossrefs(conn, entities)

        # Upsert subject groups
        conn.execute("DELETE FROM wiki_entity_groups;")
        conn.execute("DELETE FROM wiki_subject_groups;")
        conn.executemany(
            """
            INSERT INTO wiki_subject_groups (
                slug, name, description, color_hex, hub_entity_type, hub_entity_slug, sort_order
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    g["slug"],
                    g["name"],
                    g["description"],
                    g["color_hex"],
                    resolved_hubs[g["slug"]][0] if g["slug"] in resolved_hubs else None,
                    resolved_hubs[g["slug"]][1] if g["slug"] in resolved_hubs else None,
                    g["sort_order"],
                )
                for g in SUBJECT_GROUPS
            ],
        )
        conn.executemany(
            """
            INSERT OR IGNORE INTO wiki_entity_groups (
                entity_type, entity_slug, group_slug, is_primary, subcluster, confidence
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            group_memberships,
        )

        # Replace first links
        conn.execute("DELETE FROM wiki_first_links;")
        conn.executemany(
            """
            INSERT INTO wiki_first_links (
                entity_type, entity_slug, first_target_type, first_target_slug,
                first_relation, matched_field, matched_term, path_json, path_length,
                terminal_type, terminal_slug, cycle_detected, content_hash, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    fl["entity_type"],
                    fl["entity_slug"],
                    fl["first_target_type"],
                    fl["first_target_slug"],
                    fl["first_relation"],
                    fl["matched_field"],
                    fl["matched_term"],
                    fl["path_json"],
                    fl["path_length"],
                    fl["terminal_type"],
                    fl["terminal_slug"],
                    fl["cycle_detected"],
                    fl["content_hash"],
                    now_iso,
                )
                for fl in first_links.values()
            ],
        )

        # Replace wiki inconsistencies
        conn.execute("DELETE FROM wiki_inconsistencies;")
        conn.executemany(
            """
            INSERT INTO wiki_inconsistencies (
                inconsistency_code, kind, severity, status, title,
                entity_a_type, entity_a_slug, entity_b_type, entity_b_slug,
                evidence_a_master_page, evidence_b_master_page,
                verbatim_a, verbatim_b, summary, review_note, related_issue_code
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    inc["inconsistency_code"],
                    inc["kind"],
                    inc["severity"],
                    inc["status"],
                    inc["title"],
                    inc["entity_a_type"],
                    inc["entity_a_slug"],
                    inc["entity_b_type"],
                    inc["entity_b_slug"],
                    inc["evidence_a_master_page"],
                    inc["evidence_b_master_page"],
                    inc["verbatim_a"],
                    inc["verbatim_b"],
                    inc["summary"],
                    inc["review_note"],
                    inc["related_issue_code"],
                )
                for inc in inconsistencies
            ],
        )

        # Mark change log entries processed
        if pending_rows:
            max_id = max(int(r[0]) for r in pending_rows)
            conn.execute("UPDATE wiki_change_logs SET processed = 1 WHERE id <= ?", (max_id,))

        entity_edges_db = int(
            conn.execute(
                "SELECT COUNT(*) FROM entity_crossrefs "
                "WHERE from_entity_type != 'rules_issues' AND to_entity_type != 'rules_issues'"
            ).fetchone()[0]
        )
        conn.execute(
            """
            INSERT INTO wiki_graph_snapshots (
                meta_key, version_hash, node_count, edge_count, inconsistency_count, last_rebuilt_at
            ) VALUES ('current', ?, ?, ?, ?, ?)
            ON CONFLICT(meta_key) DO UPDATE SET
                version_hash = excluded.version_hash,
                node_count = excluded.node_count,
                edge_count = excluded.edge_count,
                inconsistency_count = excluded.inconsistency_count,
                last_rebuilt_at = excluded.last_rebuilt_at
            """,
            (version_hash, len(entities), entity_edges_db, len(inconsistencies), now_iso),
        )

    rel_breakdown = collections.Counter(e.relation for e in edges)
    inc_breakdown = collections.Counter(i["kind"] for i in inconsistencies)
    explicit_first_links = sum(1 for fl in first_links.values() if fl["first_target_slug"])

    return {
        "amended": True,
        "pending_changes_processed": len(pending_rows),
        "hash_diffs": hash_diffs,
        "version_hash": version_hash,
        "last_rebuilt_at": now_iso,
        "node_count": len(entities),
        "edge_count": entity_edges_db,
        "auto_edges": len(edges),
        "issues_reanchored": issues_reanchored,
        "first_links_computed": explicit_first_links,
        "inconsistency_count": len(inconsistencies),
        "subject_group_counts": dict(group_counts),
        "edges_by_relation": dict(rel_breakdown),
        "inconsistencies_by_kind": dict(inc_breakdown),
    }


def build_wiki_network_payload(conn: sqlite3.Connection) -> dict[str, Any]:
    """Serialize the complete Wiki Network JSON payload (shared by API and static bundle)."""
    entities = load_all_entities(conn)

    # Load subject groups
    groups_rows = conn.execute(
        "SELECT slug, name, description, color_hex, hub_entity_type, hub_entity_slug, sort_order "
        "FROM wiki_subject_groups ORDER BY sort_order ASC"
    ).fetchall()
    subject_groups = [
        {
            "slug": r[0],
            "name": r[1],
            "description": r[2],
            "color_hex": r[3],
            "hub_entity_type": r[4],
            "hub_entity_slug": r[5],
            "sort_order": int(r[6]),
        }
        for r in groups_rows
    ]

    # Entity -> primary + secondary groups
    primary_grp: dict[tuple[str, str], tuple[str, str | None]] = {}
    secondary_grps: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    for et, es, gs, is_p, sub in conn.execute(
        "SELECT entity_type, entity_slug, group_slug, is_primary, subcluster FROM wiki_entity_groups"
    ).fetchall():
        if int(is_p) == 1:
            primary_grp[(et, es)] = (gs, sub)
        else:
            secondary_grps[(et, es)].append(gs)

    # First links
    first_links_map: dict[tuple[str, str], dict[str, Any]] = {}
    for et, es, ft, fs, frel, mfield, mterm, pjson, plen, ttype, tslug, cyc in conn.execute(
        "SELECT entity_type, entity_slug, first_target_type, first_target_slug, first_relation, "
        "matched_field, matched_term, path_json, path_length, terminal_type, terminal_slug, cycle_detected "
        "FROM wiki_first_links"
    ).fetchall():
        first_links_map[(et, es)] = {
            "target_type": ft,
            "target_slug": fs,
            "relation": frel,
            "matched_field": mfield,
            "matched_term": mterm,
            "path": json.loads(pjson) if pjson else [],
            "path_length": int(plen),
            "terminal_type": ttype,
            "terminal_slug": tslug,
            "cycle_detected": bool(cyc),
        }

    # Inconsistencies
    inc_rows = conn.execute(
        """
        SELECT wi.inconsistency_code, wi.kind, wi.severity, wi.status, wi.title,
               wi.entity_a_type, wi.entity_a_slug, wi.entity_b_type, wi.entity_b_slug,
               wi.evidence_a_master_page, bp1.master_ref, bp1.book_code,
               wi.evidence_b_master_page, bp2.master_ref, bp2.book_code,
               wi.verbatim_a, wi.verbatim_b, wi.summary, wi.review_note, wi.related_issue_code
        FROM wiki_inconsistencies wi
        LEFT JOIN book_pages bp1 ON bp1.master_page = wi.evidence_a_master_page
        LEFT JOIN book_pages bp2 ON bp2.master_page = wi.evidence_b_master_page
        ORDER BY wi.id ASC
        """
    ).fetchall()
    inconsistencies: list[dict[str, Any]] = []
    inc_count_by_node: dict[tuple[str, str], int] = collections.Counter()
    for r in inc_rows:
        inconsistencies.append(
            {
                "inconsistency_code": r[0],
                "kind": r[1],
                "severity": r[2],
                "status": r[3],
                "title": r[4],
                "entity_a_type": r[5],
                "entity_a_slug": r[6],
                "entity_b_type": r[7],
                "entity_b_slug": r[8],
                "evidence_a_master_page": r[9],
                "evidence_a_master_ref": r[10],
                "evidence_a_book_code": r[11],
                "evidence_b_master_page": r[12],
                "evidence_b_master_ref": r[13],
                "evidence_b_book_code": r[14],
                "verbatim_a": r[15],
                "verbatim_b": r[16],
                "summary": r[17],
                "review_note": r[18],
                "related_issue_code": r[19],
            }
        )
        inc_count_by_node[(r[5], r[6])] += 1
        if r[7] and r[8]:
            inc_count_by_node[(r[7], r[8])] += 1

    # Edges (entity-to-entity only for graph topology)
    edge_rows = conn.execute(
        """
        SELECT from_entity_type, from_entity_slug, to_entity_type, to_entity_slug,
               relation_type, evidence_master_page, note
        FROM entity_crossrefs
        WHERE from_entity_type != 'rules_issues' AND to_entity_type != 'rules_issues'
        ORDER BY id ASC
        """
    ).fetchall()

    degree_in: dict[tuple[str, str], int] = collections.Counter()
    degree_out: dict[tuple[str, str], int] = collections.Counter()
    edges_out: list[dict[str, Any]] = []
    for ft, fs, tt, ts, rel, ev_mp, note in edge_rows:
        if (ft, fs) not in entities or (tt, ts) not in entities:
            continue
        fl = first_links_map.get((ft, fs))
        is_first = bool(
            fl
            and fl["target_type"] == tt
            and fl["target_slug"] == ts
            and (fl.get("relation") is None or fl["relation"] == rel)
        )
        edges_out.append(
            {
                "source": f"{ft}:{fs}",
                "target": f"{tt}:{ts}",
                "relation": rel,
                "is_first_link": is_first,
                "evidence_master_page": ev_mp,
            }
        )
        degree_out[(ft, fs)] += 1
        degree_in[(tt, ts)] += 1

    nodes_out: list[dict[str, Any]] = []
    for key, ent in entities.items():
        pg, sub = primary_grp.get(key, ("core-mechanics", None))
        fl = first_links_map.get(key)
        nodes_out.append(
            {
                "id": f"{ent.entity_type}:{ent.slug}",
                "entity_type": ent.entity_type,
                "slug": ent.slug,
                "name": ent.name,
                "category": ent.category,
                "book_code": ent.book_code,
                "edition": ent.edition,
                "master_page": ent.master_page,
                "master_ref": ent.master_ref,
                "megaverse_leak_flag": ent.megaverse_leak_flag,
                "group": pg,
                "secondary_groups": secondary_grps.get(key, []),
                "subcluster": sub,
                "degree": degree_in[key] + degree_out[key],
                "in_degree": degree_in[key],
                "out_degree": degree_out[key],
                "inconsistency_count": inc_count_by_node.get(key, 0),
                "first_link": (
                    f"{fl['target_type']}:{fl['target_slug']}"
                    if fl and fl.get("target_type") and fl.get("target_slug")
                    else None
                ),
                "first_link_path_len": fl["path_length"] if fl else 0,
                "first_link_cycle": fl["cycle_detected"] if fl else False,
            }
        )

    snap = conn.execute(
        "SELECT version_hash, node_count, edge_count, inconsistency_count, last_rebuilt_at "
        "FROM wiki_graph_snapshots WHERE meta_key = 'current'"
    ).fetchone()
    pending_count = int(
        conn.execute("SELECT COUNT(*) FROM wiki_change_logs WHERE processed = 0").fetchone()[0]
    )

    return {
        "meta": {
            "version_hash": snap[0] if snap else "",
            "node_count": len(nodes_out),
            "edge_count": len(edges_out),
            "inconsistency_count": len(inconsistencies),
            "pending_changes": pending_count,
            "last_rebuilt_at": snap[4] if snap else "",
        },
        "subject_groups": subject_groups,
        "nodes": nodes_out,
        "edges": edges_out,
        "inconsistencies": inconsistencies,
    }


def export_wiki_network_json(
    conn: sqlite3.Connection,
    out_dir: Path = PUBLIC_DATA_DIR,
) -> Path:
    """Write compact wiki_network.json for static GitHub Pages parity."""
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = build_wiki_network_payload(conn)
    out_path = out_dir / "wiki_network.json"
    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    return out_path


def _snapshot_staging_mtimes(staging_dir: Path) -> dict[str, float]:
    """Capture current mtimes of all staging JSON files safely."""
    mtimes: dict[str, float] = {}
    if not staging_dir.exists():
        return mtimes
    for sp in staging_dir.glob("*.json"):
        try:
            mtimes[sp.name] = sp.stat().st_mtime
        except OSError:
            continue
    return mtimes


def watch_step(
    db_path: Path,
    staging_dir: Path,
    last_staging_mtimes: dict[str, float],
    export_static: bool = True,
    out_dir: Path = PUBLIC_DATA_DIR,
) -> dict[str, Any]:
    """Run one watch/reconcile cycle across staging JSONs and SQLite change logs."""
    etl_dir = str(Path(__file__).resolve().parent)
    if etl_dir not in sys.path:
        sys.path.insert(0, etl_dir)

    current_mtimes = _snapshot_staging_mtimes(staging_dir)
    staging_changed = current_mtimes != last_staging_mtimes
    if staging_changed:
        last_staging_mtimes.clear()
        last_staging_mtimes.update(current_mtimes)
        from load_staging_to_sqlite import load_all  # noqa: E402

        load_res = load_all(db_path=db_path, staging_dir=staging_dir, strict=False)
        wiki_res = dict(load_res.get("wiki_network") or {})
        wiki_res["trigger"] = "staging"
        if export_static:
            conn_exp = sqlite3.connect(str(db_path), timeout=30.0)
            try:
                export_wiki_network_json(conn_exp, out_dir=out_dir)
            finally:
                conn_exp.close()
        return wiki_res

    conn = sqlite3.connect(str(db_path), timeout=30.0)
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        res = sync_wiki_network(conn, force=False)
        res["trigger"] = "sqlite" if res.get("amended") else "noop"
        if res.get("amended") and export_static:
            export_wiki_network_json(conn, out_dir=out_dir)
        return res
    finally:
        conn.close()


def watch_and_auto_amend(
    db_path: Path = DB_PATH,
    staging_dir: Path = STAGING_DIR,
    interval: float = 2.0,
    export_static: bool = True,
    out_dir: Path = PUBLIC_DATA_DIR,
) -> None:
    """Watch SQLite wiki_change_logs + staging JSON mtimes and auto-amend links on any change."""
    print(f"[wiki-watch] Monitoring {db_path} and {staging_dir} every {interval:.1f}s (Ctrl+C to stop)...")
    last_staging_mtimes = _snapshot_staging_mtimes(staging_dir)

    try:
        while True:
            try:
                res = watch_step(
                    db_path=db_path,
                    staging_dir=staging_dir,
                    last_staging_mtimes=last_staging_mtimes,
                    export_static=export_static,
                    out_dir=out_dir,
                )
                if res.get("amended"):
                    src_label = "Reloaded staging & auto-amended" if res.get("trigger") == "staging" else "Auto-amended"
                    print(
                        f"[wiki-watch] {src_label} wiki graph -> v{res.get('version_hash', '')} "
                        f"({res.get('node_count', 0)} nodes, {res.get('edge_count', 0)} edges, "
                        f"{res.get('inconsistency_count', 0)} inconsistencies, "
                        f"processed={res.get('pending_changes_processed', 0)})",
                        flush=True,
                    )
            except Exception as exc:  # noqa: BLE001
                print(f"[wiki-watch] Reconcile cycle skipped due to error: {exc}", flush=True)
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n[wiki-watch] Stopped cleanly.")


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Build, reconcile, and auto-amend the Palladium Fantasy Wiki Network."
    )
    ap.add_argument("--db", type=Path, default=DB_PATH)
    ap.add_argument("--rebuild", action="store_true", help="Force full deterministic rebuild")
    ap.add_argument("--reconcile", action="store_true", help="Only amend if changes are pending")
    ap.add_argument("--export-static", action="store_true", help="Also write web/public/data/wiki_network.json")
    ap.add_argument("--watch", action="store_true", help="Continuously watch & auto-amend on changes")
    ap.add_argument("--interval", type=float, default=2.0, help="Watch poll interval in seconds")
    args = ap.parse_args()

    if args.watch:
        watch_and_auto_amend(db_path=args.db, interval=args.interval, export_static=True)
        return 0

    conn = sqlite3.connect(str(args.db))
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        force = args.rebuild or not args.reconcile
        summary = sync_wiki_network(conn, force=force)
        if args.export_static:
            out_p = export_wiki_network_json(conn)
            summary["exported_static_path"] = str(out_p)
            summary["exported_static_kb"] = round(out_p.stat().st_size / 1024, 1)
        print(json.dumps(summary, indent=2))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
