# Palladium Fantasy RPG Compendium — Entity Relationship Diagram

**Database Engine:** SQLite 3.50+ (`PRAGMA foreign_keys = ON`, WAL mode)  
**Normalization:** 3NF / BCNF (all 10 domain entity tables anchor directly to `book_pages.master_page`, which anchors to `sources.book_code` — zero transitive provenance dependencies)  
**Schema Analyzer Verification:** 17 relational tables + 2 FTS5 virtual tables (`book_pages_fts`, `entities_fts`), 268 columns, 27 foreign keys, 44 indexes, **0 normalization / data-type / constraint / naming issues** (`docs/schema_analysis.json`).

## Complete Entity-Relationship Diagram

```mermaid
erDiagram
    BOOK_PAGES {
        INTEGER master_page "PK NOT NULL UNIQUE"
        TEXT master_ref "NOT NULL UNIQUE"
        TEXT book_code "FK NOT NULL"
        INTEGER src_pdf_page
        INTEGER printed_page
        INTEGER is_divider "NOT NULL"
        INTEGER char_count "NOT NULL"
        TEXT raw_text "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TEXT megaverse_leak_terms
    }
    CREATURES {
        INTEGER id "PK NOT NULL UNIQUE"
        TEXT slug "NOT NULL UNIQUE"
        TEXT name "NOT NULL"
        TEXT creature_type "NOT NULL"
        TEXT alignment
        TEXT attributes_json
        TEXT hit_points
        TEXT sdc
        TEXT natural_ar
        TEXT ppe
        TEXT isp
        TEXT horror_factor
        TEXT attacks_per_melee
        TEXT damage_summary
        TEXT bonuses_summary
        TEXT magic_psionics_summary
        TEXT habitat
        TEXT size_length
        TEXT vulnerabilities
        TEXT summary
        INTEGER master_page "FK NOT NULL"
        INTEGER master_page_end "FK"
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    DEITIES {
        INTEGER id "PK NOT NULL UNIQUE"
        TEXT slug "NOT NULL UNIQUE"
        TEXT name "NOT NULL"
        TEXT pantheon "NOT NULL"
        TEXT deity_rank "NOT NULL"
        TEXT alignment
        TEXT domains
        TEXT attributes_json
        TEXT hit_points
        TEXT sdc
        TEXT natural_ar
        TEXT ppe
        TEXT isp
        TEXT horror_factor
        TEXT holy_symbols
        TEXT priest_powers
        TEXT summary
        INTEGER master_page "FK NOT NULL"
        INTEGER master_page_end "FK"
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    ENTITY_CROSSREFS {
        INTEGER id "PK NOT NULL UNIQUE"
        TEXT from_entity_type "NOT NULL"
        TEXT from_entity_slug "NOT NULL"
        TEXT to_entity_type "NOT NULL"
        TEXT to_entity_slug "NOT NULL"
        TEXT relation_type "NOT NULL"
        INTEGER evidence_master_page "FK"
        TEXT note
    }
    ITEMS {
        INTEGER id "PK NOT NULL UNIQUE"
        TEXT slug "NOT NULL UNIQUE"
        TEXT name "NOT NULL"
        TEXT item_type "NOT NULL"
        TEXT subtype
        TEXT damage
        INTEGER armor_rating
        TEXT sdc
        TEXT weight
        TEXT item_range
        TEXT cost_text
        REAL cost_gold
        TEXT alignment
        TEXT powers_properties
        TEXT description
        INTEGER master_page "FK NOT NULL"
        INTEGER master_page_end "FK"
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    LOCATIONS {
        INTEGER id "PK NOT NULL UNIQUE"
        TEXT slug "NOT NULL UNIQUE"
        TEXT name "NOT NULL"
        TEXT location_type "NOT NULL"
        TEXT parent_region
        TEXT population
        TEXT government_ruler
        TEXT alignment_tendency
        TEXT major_races
        TEXT economy_trade
        TEXT military_notes
        TEXT summary
        INTEGER master_page "FK NOT NULL"
        INTEGER master_page_end "FK"
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    OCCS {
        INTEGER id "PK NOT NULL UNIQUE"
        TEXT slug "NOT NULL UNIQUE"
        TEXT name "NOT NULL"
        TEXT category "NOT NULL"
        TEXT alignment_restriction
        TEXT attribute_requirements
        TEXT racial_restrictions
        TEXT base_sdc
        TEXT base_ppe
        TEXT base_isp
        TEXT hand_to_hand
        TEXT occ_skills_json
        TEXT occ_related_skills_note
        TEXT secondary_skills_note
        TEXT special_abilities_json
        TEXT starting_equipment
        TEXT starting_money
        TEXT xp_table_ref
        INTEGER is_npc_only "NOT NULL"
        TEXT summary
        INTEGER master_page "FK NOT NULL"
        INTEGER master_page_end "FK"
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    PSIONICS {
        INTEGER id "PK NOT NULL UNIQUE"
        TEXT slug "NOT NULL UNIQUE"
        TEXT name "NOT NULL"
        TEXT category "NOT NULL"
        TEXT isp_cost
        INTEGER isp_cost_min
        TEXT power_range
        TEXT duration
        TEXT saving_throw
        TEXT length_of_trance
        TEXT base_chance_of_success
        TEXT description
        INTEGER master_page "FK NOT NULL"
        INTEGER master_page_end "FK"
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    RACES {
        INTEGER id "PK NOT NULL UNIQUE"
        TEXT slug "NOT NULL UNIQUE"
        TEXT name "NOT NULL"
        TEXT race_type "NOT NULL"
        TEXT alignment_tendency
        TEXT attributes_json
        TEXT hit_points_formula
        TEXT sdc_formula
        TEXT ppe_formula
        TEXT isp_formula
        INTEGER natural_ar
        INTEGER horror_factor
        TEXT size_height
        TEXT weight
        TEXT lifespan
        TEXT disposition
        TEXT natural_abilities_json
        TEXT allowed_occs_note
        TEXT summary
        INTEGER master_page "FK NOT NULL"
        INTEGER master_page_end "FK"
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    RECTIFICATIONS {
        INTEGER id "PK NOT NULL UNIQUE"
        TEXT slug "NOT NULL UNIQUE"
        INTEGER issue_id "FK NOT NULL"
        TEXT target_table "NOT NULL"
        TEXT target_slug "NOT NULL"
        TEXT patch_mode "NOT NULL"
        TEXT rectified_patch_json "NOT NULL"
        TEXT rationale "NOT NULL"
        TEXT effective_edition "NOT NULL"
        INTEGER is_active "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    RULES {
        INTEGER id "PK NOT NULL UNIQUE"
        TEXT slug "NOT NULL UNIQUE"
        TEXT name "NOT NULL"
        TEXT rule_category "NOT NULL"
        TEXT summary
        TEXT mechanics_json
        TEXT body_text
        INTEGER master_page "FK NOT NULL"
        INTEGER master_page_end "FK"
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    RULES_ISSUES {
        INTEGER id "PK NOT NULL UNIQUE"
        TEXT issue_code "NOT NULL UNIQUE"
        TEXT title "NOT NULL"
        TEXT category "NOT NULL"
        TEXT severity "NOT NULL"
        TEXT status "NOT NULL"
        TEXT affected_entity_type
        TEXT affected_entity_slug
        INTEGER primary_master_page "FK NOT NULL"
        INTEGER secondary_master_page "FK"
        TEXT raw_quote_primary "NOT NULL"
        TEXT raw_quote_secondary
        TEXT analysis "NOT NULL"
        TEXT recommended_ruling "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    SCHEMA_MIGRATIONS {
        TEXT version "PK NOT NULL UNIQUE"
        TEXT description "NOT NULL"
        TIMESTAMP applied_at "NOT NULL"
    }
    SKILLS {
        INTEGER id "PK NOT NULL UNIQUE"
        TEXT slug "NOT NULL UNIQUE"
        TEXT name "NOT NULL"
        TEXT category "NOT NULL"
        INTEGER base_pct
        INTEGER per_level_pct
        TEXT max_pct_note
        INTEGER is_wp "NOT NULL"
        TEXT prerequisites
        TEXT attribute_bonuses
        TEXT description
        INTEGER master_page "FK NOT NULL"
        INTEGER master_page_end "FK"
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    SOURCES {
        TEXT book_code "PK NOT NULL UNIQUE"
        TEXT part "NOT NULL"
        TEXT title "NOT NULL"
        TEXT short_title "NOT NULL"
        TEXT edition "NOT NULL"
        TEXT edition_label "NOT NULL"
        TEXT filename "NOT NULL UNIQUE"
        TEXT notes
        INTEGER page_count "NOT NULL"
        INTEGER page_offset "NOT NULL"
        REAL text_coverage_pct "NOT NULL"
        INTEGER divider_master_page "NOT NULL UNIQUE"
        INTEGER content_start_master_page "NOT NULL UNIQUE"
        INTEGER end_master_page "NOT NULL UNIQUE"
        INTEGER is_core "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    SPELLS {
        INTEGER id "PK NOT NULL UNIQUE"
        TEXT slug "NOT NULL UNIQUE"
        TEXT name "NOT NULL"
        TEXT tradition "NOT NULL"
        INTEGER spell_level
        TEXT ppe_cost
        INTEGER ppe_cost_min
        TEXT spell_range
        TEXT duration
        TEXT saving_throw
        TEXT casting_time
        TEXT damage_effect
        TEXT limitations
        TEXT description
        INTEGER master_page "FK NOT NULL"
        INTEGER master_page_end "FK"
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    TOC_ENTRIES {
        INTEGER id "PK NOT NULL UNIQUE"
        TEXT book_code "FK NOT NULL"
        INTEGER master_page "FK NOT NULL"
        TEXT title "NOT NULL"
        INTEGER level "NOT NULL"
        INTEGER src_pdf_page "NOT NULL"
        INTEGER printed_page
        INTEGER sort_order "NOT NULL"
    }
    BOOK_PAGES ||--o{ CREATURES : has
    BOOK_PAGES ||--o{ DEITIES : has
    BOOK_PAGES ||--o{ ENTITY_CROSSREFS : has
    BOOK_PAGES ||--o{ ITEMS : has
    BOOK_PAGES ||--o{ LOCATIONS : has
    BOOK_PAGES ||--o{ OCCS : has
    BOOK_PAGES ||--o{ PSIONICS : has
    BOOK_PAGES ||--o{ RACES : has
    BOOK_PAGES ||--o{ RULES : has
    BOOK_PAGES ||--o{ RULES_ISSUES : has
    BOOK_PAGES ||--o{ SKILLS : has
    BOOK_PAGES ||--o{ SPELLS : has
    BOOK_PAGES ||--o{ TOC_ENTRIES : has
    RULES_ISSUES ||--o{ RECTIFICATIONS : has
    SOURCES ||--o{ BOOK_PAGES : has
    SOURCES ||--o{ TOC_ENTRIES : has
```

## Full-Text Search Virtual Tables (FTS5)

| Virtual Table | Backed By / Populated By | Tokenizer | Purpose |
| --- | --- | --- | --- |
| `book_pages_fts` | External content on `book_pages` (`rowid = master_page`) with `AI/AD/AU` triggers | `porter unicode61` | Sub-millisecond verbatim full-text search across all 4,426 master pages (`M-0035`..`M-4460`) |
| `entities_fts` | Populated by `etl/load_staging_to_sqlite.py` across all 10 domain entity tables | `porter unicode61` | Global Omnibar (`Ctrl+K`) BM25-ranked search across O.C.C.s, Races, Creatures, Spells, Psionics, Skills, Items, Deities, Locations, and Rules |

## BCNF Provenance Chain

Every domain entity record references `book_pages(master_page)` (`ON DELETE RESTRICT`) and optionally `master_page_end` (`ON DELETE SET NULL`). Book metadata (`book_code`, `edition`, `short_title`) and page coordinates (`master_ref`, `src_pdf_page`, `printed_page`) are resolved via primary-key joins to `book_pages` and `sources`, making citation drift between an entity and its source page structurally impossible.
