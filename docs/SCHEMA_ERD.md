# Palladium Fantasy Database ERD

```mermaid
erDiagram
    SOURCES {
        TEXT book_code "PK"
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
    BOOK_PAGES {
        INTEGER master_page "PK"
        TEXT master_ref "NOT NULL UNIQUE"
        TEXT book_code "NOT NULL"
        INTEGER src_pdf_page
        INTEGER printed_page
        INTEGER is_divider "NOT NULL"
        INTEGER char_count "NOT NULL"
        TEXT raw_text "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TEXT megaverse_leak_terms
        TEXT legacy_raw_text
        TEXT reocr_text
        TEXT reocr_engine
        REAL reocr_confidence
        TEXT reocr_updated_at
    }
    TOC_ENTRIES {
        INTEGER id "PK"
        TEXT book_code "NOT NULL"
        INTEGER master_page "NOT NULL"
        TEXT title "NOT NULL"
        INTEGER level "NOT NULL"
        INTEGER src_pdf_page "NOT NULL"
        INTEGER printed_page
        INTEGER sort_order "NOT NULL"
    }
    SCHEMA_MIGRATIONS {
        TEXT version "PK"
        TEXT description "NOT NULL"
        TIMESTAMP applied_at "NOT NULL"
    }
    OCCS {
        INTEGER id "PK"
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
        INTEGER master_page "NOT NULL"
        INTEGER master_page_end
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    RACES {
        INTEGER id "PK"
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
        INTEGER master_page "NOT NULL"
        INTEGER master_page_end
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    CREATURES {
        INTEGER id "PK"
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
        INTEGER master_page "NOT NULL"
        INTEGER master_page_end
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    SPELLS {
        INTEGER id "PK"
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
        INTEGER master_page "NOT NULL"
        INTEGER master_page_end
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    PSIONICS {
        INTEGER id "PK"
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
        INTEGER master_page "NOT NULL"
        INTEGER master_page_end
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    SKILLS {
        INTEGER id "PK"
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
        INTEGER master_page "NOT NULL"
        INTEGER master_page_end
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    ITEMS {
        INTEGER id "PK"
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
        INTEGER master_page "NOT NULL"
        INTEGER master_page_end
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    DEITIES {
        INTEGER id "PK"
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
        INTEGER master_page "NOT NULL"
        INTEGER master_page_end
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    LOCATIONS {
        INTEGER id "PK"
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
        INTEGER master_page "NOT NULL"
        INTEGER master_page_end
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    RULES {
        INTEGER id "PK"
        TEXT slug "NOT NULL UNIQUE"
        TEXT name "NOT NULL"
        TEXT rule_category "NOT NULL"
        TEXT summary
        TEXT mechanics_json
        TEXT body_text
        INTEGER master_page "NOT NULL"
        INTEGER master_page_end
        TEXT raw_excerpt "NOT NULL"
        INTEGER megaverse_leak_flag "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    RULES_ISSUES {
        INTEGER id "PK"
        TEXT issue_code "NOT NULL UNIQUE"
        TEXT title "NOT NULL"
        TEXT category "NOT NULL"
        TEXT severity "NOT NULL"
        TEXT status "NOT NULL"
        TEXT affected_entity_type
        TEXT affected_entity_slug
        INTEGER primary_master_page "NOT NULL"
        INTEGER secondary_master_page
        TEXT raw_quote_primary "NOT NULL"
        TEXT raw_quote_secondary
        TEXT analysis "NOT NULL"
        TEXT recommended_ruling "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    RECTIFICATIONS {
        INTEGER id "PK"
        TEXT slug "NOT NULL UNIQUE"
        INTEGER issue_id "NOT NULL"
        TEXT target_table "NOT NULL"
        TEXT target_slug "NOT NULL"
        TEXT patch_mode "NOT NULL"
        TEXT rectified_patch_json "NOT NULL"
        TEXT rationale "NOT NULL"
        TEXT effective_edition "NOT NULL"
        INTEGER is_active "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    ENTITY_CROSSREFS {
        INTEGER id "PK"
        TEXT from_entity_type "NOT NULL"
        TEXT from_entity_slug "NOT NULL"
        TEXT to_entity_type "NOT NULL"
        TEXT to_entity_slug "NOT NULL"
        TEXT relation_type "NOT NULL"
        INTEGER evidence_master_page
        TEXT note
    }
    WIKI_SUBJECT_GROUPS {
        TEXT slug "PK"
        TEXT name "NOT NULL UNIQUE"
        TEXT description "NOT NULL"
        TEXT color_hex "NOT NULL"
        TEXT hub_entity_type
        TEXT hub_entity_slug
        INTEGER sort_order "NOT NULL"
    }
    WIKI_ENTITY_GROUPS {
        INTEGER id "PK"
        TEXT entity_type "NOT NULL"
        TEXT entity_slug "NOT NULL"
        TEXT group_slug "NOT NULL"
        INTEGER is_primary "NOT NULL"
        TEXT subcluster
        REAL confidence "NOT NULL"
    }
    WIKI_FIRST_LINKS {
        INTEGER id "PK"
        TEXT entity_type "NOT NULL"
        TEXT entity_slug "NOT NULL"
        TEXT first_target_type
        TEXT first_target_slug
        TEXT first_relation
        TEXT matched_field
        TEXT matched_term
        TEXT path_json "NOT NULL"
        INTEGER path_length "NOT NULL"
        TEXT terminal_type
        TEXT terminal_slug
        INTEGER cycle_detected "NOT NULL"
        TEXT content_hash "NOT NULL"
        TIMESTAMP updated_at "NOT NULL"
    }
    WIKI_INCONSISTENCIES {
        INTEGER id "PK"
        TEXT inconsistency_code "NOT NULL UNIQUE"
        TEXT kind "NOT NULL"
        TEXT severity "NOT NULL"
        TEXT status "NOT NULL"
        TEXT title "NOT NULL"
        TEXT entity_a_type "NOT NULL"
        TEXT entity_a_slug "NOT NULL"
        TEXT entity_b_type
        TEXT entity_b_slug
        INTEGER evidence_a_master_page
        INTEGER evidence_b_master_page
        TEXT verbatim_a
        TEXT verbatim_b
        TEXT summary "NOT NULL"
        TEXT review_note "NOT NULL"
        TEXT related_issue_code
        TIMESTAMP created_at "NOT NULL"
    }
    WIKI_CHANGE_LOGS {
        INTEGER id "PK"
        TEXT entity_type "NOT NULL"
        TEXT action "NOT NULL"
        TEXT old_slug
        TEXT new_slug
        TEXT old_name
        TEXT new_name
        INTEGER processed "NOT NULL"
        TIMESTAMP changed_at "NOT NULL"
    }
    WIKI_GRAPH_SNAPSHOTS {
        TEXT meta_key "PK"
        TEXT version_hash "NOT NULL"
        INTEGER node_count "NOT NULL"
        INTEGER edge_count "NOT NULL"
        INTEGER inconsistency_count "NOT NULL"
        TIMESTAMP last_rebuilt_at "NOT NULL"
    }
    WORLD_REGIONS {
        TEXT slug "PK"
        TEXT name "NOT NULL UNIQUE"
        TEXT region_kind "NOT NULL"
        TEXT parent_slug
        REAL min_x_mi "NOT NULL"
        REAL min_y_mi "NOT NULL"
        REAL max_x_mi "NOT NULL"
        REAL max_y_mi "NOT NULL"
        REAL center_x_mi "NOT NULL"
        REAL center_y_mi "NOT NULL"
        TEXT biome "NOT NULL"
        TEXT scale_note
        TEXT summary "NOT NULL"
        TEXT polygon_json "NOT NULL"
        TEXT color_hex "NOT NULL"
        INTEGER sort_order "NOT NULL"
    }
    WORLD_MAPS {
        INTEGER id "PK"
        TEXT slug "NOT NULL UNIQUE"
        TEXT title "NOT NULL"
        TEXT book_code "NOT NULL"
        INTEGER master_page "NOT NULL"
        TEXT master_ref "NOT NULL"
        INTEGER src_pdf_page "NOT NULL"
        INTEGER printed_page
        TEXT edition "NOT NULL"
        TEXT scale_tier "NOT NULL"
        TEXT map_style "NOT NULL"
        TEXT printed_scale_text
        INTEGER is_color "NOT NULL"
        INTEGER is_landscape "NOT NULL"
        TEXT region_slug "NOT NULL"
        REAL min_x_mi "NOT NULL"
        REAL min_y_mi "NOT NULL"
        REAL max_x_mi "NOT NULL"
        REAL max_y_mi "NOT NULL"
        REAL center_x_mi "NOT NULL"
        REAL center_y_mi "NOT NULL"
        TEXT coord_confidence "NOT NULL"
        TEXT quad_code "NOT NULL"
        TEXT notes
        TEXT raw_excerpt "NOT NULL"
        TIMESTAMP created_at "NOT NULL"
    }
    WORLD_MAP_LOCATIONS {
        INTEGER id "PK"
        TEXT map_slug "NOT NULL"
        TEXT location_slug "NOT NULL"
        TEXT match_kind "NOT NULL"
    }
```
