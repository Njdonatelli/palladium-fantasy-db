"""Populate rules_issues, rectifications, and issue cross-references in SQLite.

Enforces strict zero-hallucination provenance before committing any audit row:
  1. Every primary_master_page and secondary_master_page MUST exist in book_pages.
  2. Every raw_quote_primary and raw_quote_secondary MUST be an exact character-level
     substring of book_pages.raw_text on its cited master_page.
  3. Every rectification target_slug MUST resolve to an existing entity in target_table
     (with deterministic fallback resolution by master_page/name if slugs were re-generated).
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "palladium_fantasy.db"
STAGING_DIR = PROJECT_ROOT / "data" / "staging"

ALLOWED_CATEGORIES: frozenset[str] = frozenset(
    {
        "edition_drift",
        "combat_ar_action",
        "magic_ppe_saves",
        "skill_caps",
        "race_occ_eligibility",
        "megaverse_leak",
        "source_anomaly",
        "stat_contradiction",
        "other",
    }
)
ALLOWED_SEVERITIES: frozenset[str] = frozenset({"critical", "high", "medium", "low"})
ALLOWED_STATUSES: frozenset[str] = frozenset(
    {"open", "rectified", "documented_raw", "quarantined"}
)
ALLOWED_PATCH_MODES: frozenset[str] = frozenset(
    {"merge", "replace_field", "quarantine", "note_only"}
)
ALLOWED_TARGET_TABLES: frozenset[str] = frozenset(
    {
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
        "book_pages",
    }
)


@dataclass(frozen=True)
class RectificationSpec:
    slug: str
    target_table: str
    target_slug: str
    patch_mode: str
    patch: dict[str, Any]
    rationale: str
    effective_edition: str = "2e"
    fallback_master_page: int | None = None
    fallback_name_prefix: str | None = None


@dataclass(frozen=True)
class IssueSpec:
    issue_code: str
    title: str
    category: str
    severity: str
    status: str
    affected_entity_type: str | None
    affected_entity_slug: str | None
    primary_master_page: int
    secondary_master_page: int | None
    raw_quote_primary: str
    raw_quote_secondary: str | None
    analysis: str
    recommended_ruling: str
    rectifications: tuple[RectificationSpec, ...] = field(default_factory=tuple)


ISSUES_CATALOG: tuple[IssueSpec, ...] = (
    # =========================================================================
    # 1. 1e vs. 2e EDITION DRIFT (PF-ISS-001 .. PF-ISS-005)
    # =========================================================================
    IssueSpec(
        issue_code="PF-ISS-001",
        title="1st Edition Daily Spell Castings vs. 2nd Edition P.P.E. Pool",
        category="edition_drift",
        severity="critical",
        status="rectified",
        affected_entity_type="rules",
        affected_entity_slug="how-magic-works-p-p-e-sources",
        primary_master_page=50,
        secondary_master_page=1215,
        raw_quote_primary=(
            "A practitioner of \nmagic draws on his P.P.E. to cast spells and perform magic. Most types \n"
            "of magic only temporarily use P.P.E. points in a similar way as I.S.P."
        ),
        raw_quote_secondary=(
            "Shadow Walk (5th level) \nSorcerers Seal (6th level) \nNumber of spells per day: 6"
        ),
        analysis=(
            "1st Edition adventures and supplements (B05 Arms of Nargash-Tor, B07 Old Ones 1e, B09 High Seas 1e, "
            "B10/B11 Northern Wilderness) meter spellcasters by fixed daily spell slots ('Number of spells per day'), "
            "whereas 2nd Edition (B01, B23) powers all spellcasting from a numeric Potential Psychic Energy (P.P.E.) "
            "pool with per-spell P.P.E. costs."
        ),
        recommended_ruling=(
            "In 2e Rectified play, convert 1e NPC casters by assigning their 2e O.C.C. P.P.E. base + per-level P.P.E. "
            "progression and charging standard B01 P.P.E. costs per spell rather than capping daily castings."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-001-magic-ppe-conversion",
                target_table="rules",
                target_slug="how-magic-works-p-p-e-sources",
                patch_mode="merge",
                patch={
                    "summary": (
                        "2e magic draws from renewable P.P.E. pools (plus ley lines/nexuses); when running 1e "
                        "NPCs that list 'spells per day', convert to standard 2e O.C.C. P.P.E. pools."
                    ),
                    "mechanics_json": {
                        "engine_standard": "2e_ppe_pool",
                        "ed1_conversion": "Replace 1e 'Number of spells per day' with 2e O.C.C. base P.P.E. + level progression.",
                        "base_recovery_rate": "5 P.P.E. per hour of rest or 10 P.P.E. per hour of meditation",
                    },
                },
                rationale="Unifies 1e daily-slot NPCs with the 2e P.P.E. spellcasting economy.",
                effective_edition="2e",
                fallback_master_page=215,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-002",
        title="Unedited 1e Holdover in B01 Armor Chapter: 'S.D.C. Refers Only to Inanimate Objects'",
        category="edition_drift",
        severity="critical",
        status="rectified",
        affected_entity_type="rules",
        affected_entity_slug="body-armor-armor-rating-a-r-superior-armor",
        primary_master_page=79,
        secondary_master_page=306,
        raw_quote_primary=(
            "the attacker must roll 14 or higher to penetrate the armor and inflict \n"
            "damage directly to his foe's body (deduct damage first from the physi\xad\n"
            "cal S.D.C. of the body, and when that's reduced to zero, deduct damage \n"
            "from S.D.C. and hit points)."
        ),
        raw_quote_secondary=(
            "S.D.C. points are identical to hit points except they refer to inanimate \n"
            "objects, not living creatures."
        ),
        analysis=(
            "Inside the same 2nd Edition core rulebook (B01), the Combat chapter (M-0079) and Character Creation "
            "chapter (M-0054) give living characters personal physical S.D.C. that buffers Hit Points, whereas the "
            "Equipment Body Armor section (M-0306) retains verbatim 1983 1st Edition text stating that S.D.C. applies "
            "only to inanimate objects and that penetrating A.R. damages Hit Points directly."
        ),
        recommended_ruling=(
            "In 2e play, penetrating worn armor damages the defender's personal physical S.D.C. first and Hit Points "
            "only after personal S.D.C. reaches zero. Treat M-0306's inanimate-only sentence as a 1e reprint artifact."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-002-armor-sdc-layering",
                target_table="rules",
                target_slug="body-armor-armor-rating-a-r-superior-armor",
                patch_mode="merge",
                patch={
                    "summary": (
                        "Rectified 2e armor penetration: strikes exceeding worn A.R. deplete the wearer's "
                        "personal physical S.D.C. first, then Hit Points (superseding the 1e inanimate-only "
                        "holdover printed on M-0306)."
                    ),
                },
                rationale="Removes intra-book contradiction between B01 Combat (M-0079) and Equipment (M-0306).",
                effective_edition="2e",
                fallback_master_page=306,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-003",
        title="Old Ones Monk O.C.C. Rewrite: 1e Magic/Evasive Progression vs. 2e Non-Caster Monk Scholar",
        category="edition_drift",
        severity="high",
        status="rectified",
        affected_entity_type="occs",
        affected_entity_slug="monk-scholar-o-c-c-b06",
        primary_master_page=1285,
        secondary_master_page=1510,
        raw_quote_primary=(
            "Permanent P.P.E. Base: 2D6 plus P.E. attribute number and ID4 per \n"
            "level of experience. However, this mystic energy is a result of the char\xad\n"
            "acter's spiritualism and pursuit to understand magic. A Monk Scholar is \n"
            "not a practitioner of magic and shuns the use of it."
        ),
        raw_quote_secondary=(
            "O.c.c. Skills: Speak \nthree additional \nlanguages (+35%),  \nread \nand write native language (+50%), "
            "Magic Combat  \nBnd Evasive Combat."
        ),
        analysis=(
            "Between Old Ones 1st Edition (B07 M-1509..M-1510) and Old Ones 2nd Edition (B06 M-1285), the Timiro "
            "Monk was split into the core Warrior Monk (B01 M-0109) and the cloistered Monk Scholar (B06 M-1285) "
            "with a dedicated P.P.E. formula that cannot be spent on spells."
        ),
        recommended_ruling=(
            "Map 1e Old Ones combat-focused Monks to B01 Warrior Monk O.C.C. (M-0109) and scholarly/temple Monks "
            "to B06 Monk Scholar O.C.C. (M-1285); explicitly populate the B06 P.P.E. formula on Monk Scholar."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-003-monk-scholar-ppe",
                target_table="occs",
                target_slug="monk-scholar-o-c-c-b06",
                patch_mode="merge",
                patch={
                    "base_ppe": "2D6 + P.E. + 1D4/lvl (spiritual reserve; non-caster)",
                    "hand_to_hand": "Hand to Hand: Special Evasive Combat (Monk Scholar)",
                },
                rationale="Restores verbatim B06 M-1285 P.P.E. formula and distinguishes from B07 1e Monk.",
                effective_edition="2e",
                fallback_master_page=1285,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-004",
        title="Changing / Dual O.C.C.s Prohibited in B01 Core vs. Allowed with Bonus Stacking Rules in B08 High Seas",
        category="edition_drift",
        severity="high",
        status="rectified",
        affected_entity_type="rules",
        affected_entity_slug="multiple-character-classes-changing-o-c-c",
        primary_master_page=58,
        secondary_master_page=1730,
        raw_quote_primary=(
            "Multiple Character Classes \nMultiple or split O.C.c.s are not an option at this point. A future \n"
            "supplement may address the possibility of changing one's O.C.c., but a \n"
            "player can never change his race."
        ),
        raw_quote_secondary=(
            "O.C.C. bonuses such as pluses on inilialive, 10 strike, save vs magk\n"
            "or horror factor and so on, are accumulative in the sense thai the chanK:-\n"
            "ter can dlllw on bonuses acquired from both O.CC.s. However, the\n"
            "player only uses the higher of the IWO when a bonus is repeated."
        ),
        analysis=(
            "B01 Core (M-0058) flatly states multiple or split O.C.C.s are not an option, whereas B08 Adventures on "
            "the High Seas 2e (M-1730) provides full rules for changing O.C.C.s (freezing the first class and taking "
            "the higher of overlapping skill/combat bonuses)."
        ),
        recommended_ruling=(
            "Allow O.C.C. switching under the B08 M-1730 High Seas 2e rules once a character reaches at least 3rd "
            "level, freezing progression in the original O.C.C. and taking only the higher of duplicate bonuses."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-004-changing-occ",
                target_table="rules",
                target_slug="multiple-character-classes-changing-o-c-c",
                patch_mode="merge",
                patch={
                    "summary": (
                        "B01 M-0058 defers multi-classing, superseded by B08 High Seas 2e (M-1730): characters "
                        "may freeze their first O.C.C. to adopt a second O.C.C., using the higher of repeated bonuses."
                    ),
                },
                rationale="Reconciles B01 M-0058 placeholder prohibition with published B08 M-1730 2e rules.",
                effective_edition="2e",
                fallback_master_page=58,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-005",
        title="1e Monster Flat Hit Point Ranges (No S.D.C.) vs. 2e Racial P.E. + Level + S.D.C. Scaling",
        category="edition_drift",
        severity="medium",
        status="rectified",
        affected_entity_type="creatures",
        affected_entity_slug="giant-algor-frost-giant-b03",
        primary_master_page=805,
        secondary_master_page=2265,
        raw_quote_primary=(
            "4D6, P.E. \n4D6+1 , P.B. 3D6, Spd 2D6 \nHit Points: P.E.+I D6 per level of experience."
        ),
        raw_quote_secondary=(
            "A Typical Frost Giant Warrior \nAlignment: Any; but usually scrupulous, unprincipled, anarch\xad\n"
            "ist, or miscreant. \nHit Points: 30 to 50"
        ),
        analysis=(
            "In 1st Edition supplements such as B11 Further Northern Wilderness (M-2265), a 4th-8th level Frost "
            "Giant Warrior has only 30-50 Hit Points and zero S.D.C., whereas B03 Monsters & Animals 2e (M-0805..M-0806) "
            "gives Algor Frost Giants P.E. + 1D6/lvl Hit Points plus 60 base S.D.C. + O.C.C./physical skill S.D.C."
        ),
        recommended_ruling=(
            "When running 1e encounters (B05, B07, B09, B10, B11, B13) in 2e, add the B03 2e species base S.D.C. "
            "(e.g., 60 + O.C.C./skill S.D.C. for Algor Giants) so 1e foes are not fragile against 2e weapon damage."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-005-algor-giant-2e-sdc",
                target_table="creatures",
                target_slug="giant-algor-frost-giant-b03",
                patch_mode="merge",
                patch={
                    "hit_points": "P.E. + 1D6 per level of experience",
                    "sdc": "60 + O.C.C. and physical skill bonuses (Palladium S.D.C. standard)",
                },
                rationale="Applies pure 2e S.D.C. baseline without Rifts M.D.C. parenthetical or 1e flat H.P.",
                effective_edition="2e",
                fallback_master_page=805,
            ),
        ),
    ),

    # =========================================================================
    # 2. COMBAT, ARMOR RATING (A.R.), & ACTION ECONOMY (PF-ISS-006 .. PF-ISS-010)
    # =========================================================================
    IssueSpec(
        issue_code="PF-ISS-006",
        title="Armor Rating Tie Boundary Contradiction: 'Roll of 5-13 Strikes Armor' vs. 'Die Rolls Under A.R.'",
        category="combat_ar_action",
        severity="critical",
        status="rectified",
        affected_entity_type="rules",
        affected_entity_slug="combat-sequence-5-step-melee-resolution",
        primary_master_page=79,
        secondary_master_page=306,
        raw_quote_primary=(
            "Studded leather armor has an A.R. of 1 3 , this means \n"
            "the attacker must roll 14 or higher to penetrate the armor and inflict \n"
            "damage directly to his foe's body (deduct damage first from the physi\xad\n"
            "cal S.D.C. of the body, and when that's reduced to zero, deduct damage \n"
            "from S.D.C. and hit points). \n"
            "A roll of 5 - 1 3 would strike, unless parried, but would only inflict \n"
            "damage to the body armor"
        ),
        raw_quote_secondary=(
            "The attacker must roll higher than the defender's armor rating to \n"
            "penetrate the armor and inflict physical damage (hit points) to the de\xad\n"
            "fender. Die rolls under the AR. strike the protective armor, damaging \n"
            "ONLY the armor (not the character). AR. always wins ties."
        ),
        analysis=(
            "B01 M-0079 explicitly shows that for worn A.R. 13, modified rolls of 5 through 13 inclusive damage the "
            "armor's S.D.C. while 14+ penetrates to the wearer; B01 M-0306 says 'Die rolls under the AR. strike the "
            "protective armor' and then immediately adds 'AR. always wins ties', leaving rolls equal to worn A.R. "
            "ambiguous vs. Natural A.R. on M-0080 (where rolls equal to or below Natural A.R. deal zero damage)."
        ),
        recommended_ruling=(
            "Standardize A.R. resolution across three bands: (1) 1-4 misses outright; (2) 5 up to and including A.R. "
            "damages worn armor S.D.C. (or bounces off Natural A.R. for 0 damage); (3) strictly greater than A.R. "
            "(A.R. + 1 or higher) penetrates directly to the target's personal S.D.C./H.P."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-006-ar-resolution-bands",
                target_table="rules",
                target_slug="combat-sequence-5-step-melee-resolution",
                patch_mode="merge",
                patch={
                    "mechanics_json": {
                        "miss_range": "1-4",
                        "worn_armor_sdc_hit_range": "5 through A.R. (inclusive)",
                        "natural_ar_no_damage_range": "5 through Natural A.R. (inclusive)",
                        "penetrate_to_body_range": "A.R. + 1 or higher (strictly above A.R.)",
                    },
                },
                rationale="Makes worn A.R. tie handling (roll == A.R. hits armor S.D.C.) and Natural A.R. explicit.",
                effective_edition="all",
                fallback_master_page=79,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-007",
        title="Damaged Armor A.R. Penalty (-4 A.R.) Exceeds Maximum Self-Repair Recovery (+2/+3 A.R.)",
        category="combat_ar_action",
        severity="high",
        status="rectified",
        affected_entity_type="items",
        affected_entity_slug="chain-mail-full-b01",
        primary_master_page=307,
        secondary_master_page=306,
        raw_quote_primary=(
            "When armor is reduced to half its \noriginal S.D.C. the AR. is reduced by two points. When the armor is re\xad\n"
            "duced to one third its original S.D.C. the A.R. is reduced by two more \n"
            "points."
        ),
        raw_quote_secondary="Example: If a warrior is wearing chain mail (AR. 14, S.D.C. \n44)",
        analysis=(
            "On B01 M-0307, armor reduced to one-third S.D.C. loses 4 total A.R. points (-2 at 1/2 S.D.C. and -2 more "
            "at 1/3 S.D.C.), yet the Self Repair table on the exact same page states 'Restores 1 A.R. if brought back "
            "to half S.D.C. Restores 2 AR. if brought back to full S.D.C.', leaving field-repaired armor at 100% S.D.C. "
            "permanently 1-2 A.R. below its printed rating unless taken to a professional armorer."
        ),
        recommended_ruling=(
            "Treat the Self Repair cap as intentional field-patch degradation: field self-repair restores S.D.C. to "
            "full but leaves a -1 A.R. penalty until professionally refitted; also populate canonical A.R. 14 and "
            "44 S.D.C. on Chain Mail (full)."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-007-chain-mail-stats-and-repair",
                target_table="items",
                target_slug="chain-mail-full-b01",
                patch_mode="merge",
                patch={
                    "armor_rating": 14,
                    "sdc": "44",
                    "powers_properties": (
                        "A.R. drops -2 at <=50% S.D.C. and -4 at <=33% S.D.C.; field self-repair to full S.D.C. "
                        "leaves -1 A.R. until professionally repaired (B01 M-0307)."
                    ),
                },
                rationale="Supplies verbatim B01 M-0306 A.R. 14 / S.D.C. 44 stats and clarifies M-0307 repair math.",
                effective_edition="2e",
                fallback_master_page=306,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-008",
        title="Long Bow Usage Contradiction: 'Exclusive / Half Bonuses' on M-0095 vs. 'Fired by Anybody Without Penalty' on M-0097",
        category="combat_ar_action",
        severity="high",
        status="rectified",
        affected_entity_type="skills",
        affected_entity_slug="w-p-archery",
        primary_master_page=95,
        secondary_master_page=97,
        raw_quote_primary=(
            "Note: The \nlong bow is exclusive to the Long Bowman and Ranger O.c.c.s. \n"
            "Skilled archers who are not long bowmen can use the weapon but find it \n"
            "awkward, all bonuses to strike are at half, and the rate of fire is equal to \n"
            "the archer's normal hand to hand attacks per melee (no bonus shots \n"
            "from the W.P.)."
        ),
        raw_quote_secondary=(
            "Spears, javelins, slings, throwing knives/sticks/axes, and bows, can \n"
            "be thrown or fired by anybody without penalty at the typical effective \n"
            "range listed above."
        ),
        analysis=(
            "B01 M-0095 restricts full Long Bow proficiency to Long Bowman and Ranger O.C.C.s (halving strike bonuses "
            "and stripping W.P. rate-of-fire shots for other W.P. Archery users), whereas two pages later B01 M-0097 "
            "lists 'Bow, Long: 640 ft (195 m) - 2D6 damage' and states bows can be fired by anybody without penalty, "
            "while B01 M-0119 adds a separate Long Bowman O.C.C. rate-of-fire progression."
        ),
        recommended_ruling=(
            "Specific overrides general: anyone with W.P. Archery fires Short/Cross Bows at full W.P. progression, "
            "non-Long-Bowman/non-Ranger characters firing a Long Bow use H2H attacks at half strike bonus (M-0095), "
            "and Long Bowman O.C.C. uses its Superior Bowmanship table (M-0119)."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-008-wp-archery-longbow",
                target_table="skills",
                target_slug="w-p-archery",
                patch_mode="merge",
                patch={
                    "description": (
                        "Covers short bows and crossbows at full W.P. rate of fire. Long Bows require Long Bowman "
                        "or Ranger O.C.C. for full bonuses; other archers fire Long Bows at normal H2H attack count "
                        "and half strike bonus (M-0095 overrides general bow note on M-0097)."
                    ),
                },
                rationale="Resolves conflict between M-0095 Long Bow restriction and M-0097 general projectile rule.",
                effective_edition="2e",
                fallback_master_page=95,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-009",
        title="W.P. Paired Weapons Action Economy: Simultaneous Strike-and-Parry vs. Losing Automatic Parry on Twin Strike",
        category="combat_ar_action",
        severity="medium",
        status="rectified",
        affected_entity_type="skills",
        affected_entity_slug="w-p-paired-weapons",
        primary_master_page=82,
        secondary_master_page=96,
        raw_quote_primary=(
            "In other words, warriors skilled in \npaired weapons often can do two actions for every one of their "
            "melee at\xad\ntacks (i.e. strike and parry). However, a twin, simultaneous strike with \n"
            "both weapons means losing the automatic parry"
        ),
        raw_quote_secondary=(
            "1 . Strike and parry simultaneously. In other words, warriors skilled \n"
            "in paired weapons can often perform two actions for every one melee \n"
            "action/attack. \n"
            "2. Twin, simultaneous strikes against the same target. Both weapons \n"
            "hit, but is considered ONE melee attack/action, (roll only once to \n"
            "60 \nstrike)."
        ),
        analysis=(
            "Players frequently misread W.P. Paired Weapons item #1 ('perform two actions for every one melee "
            "action/attack') as doubling total offensive attacks per round, conflicting with item #2 (twin strike "
            "uses a single strike roll as one melee action) and M-0082's rule forfeiting automatic parry until the "
            "wielder's next action."
        ),
        recommended_ruling=(
            "W.P. Paired Weapons does NOT double melee actions per round. Each melee action permits either (a) one "
            "strike + simultaneous parry with the off-hand weapon, or (b) one twin strike (single d20 roll, both "
            "weapons deal damage) at the cost of losing automatic parry until the character's next melee action."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-009-paired-weapons-economy",
                target_table="skills",
                target_slug="w-p-paired-weapons",
                patch_mode="merge",
                patch={
                    "description": (
                        "Does not double attacks per melee. Each melee action allows either (1) strike + simultaneous "
                        "off-hand parry, (2) a single-roll twin strike hitting with both weapons while forfeiting "
                        "automatic parry until next action (M-0082), or (3) parrying two foes simultaneously."
                    ),
                },
                rationale="Clarifies that 'two actions per melee attack' refers to simultaneous strike+parry, not 2x attacks.",
                effective_edition="all",
                fallback_master_page=96,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-010",
        title="Untrained Combatant Attack Count: 1 Attack & No Auto-Parry vs. Scholar/Mage Optional Hand to Hand Cost",
        category="combat_ar_action",
        severity="medium",
        status="rectified",
        affected_entity_type="rules",
        affected_entity_slug="no-hand-to-hand-combat-skill-rules",
        primary_master_page=81,
        secondary_master_page=83,
        raw_quote_primary=(
            "Charac\xad\nters without combat training only have one attack per melee round and \n"
            "have no automatic chance to parry or special moves."
        ),
        raw_quote_secondary=(
            "Hand to Hand: Basic \nLevel \n1 Starts with two attacks per melee round. +2 to roll with punch/fall/im\xad\n"
            "pact, +2 to pull punch."
        ),
        analysis=(
            "Men of Magic and Psychics (e.g., Wizard M-0143, Summoner M-0173, Psychic Sensitive M-0193) do not "
            "receive Hand to Hand: Basic automatically and must purchase it with an O.C.C. Related skill, yet B01 "
            "M-0220 simultaneously grants Wizards two spells per melee round (levels 1-8) even with zero Hand to "
            "Hand training (1 physical attack/melee on M-0081..M-0082)."
        ),
        recommended_ruling=(
            "Keep physical melee actions separate from B01 M-0220 invocation rate when untrained: an untrained mage "
            "has 1 physical action/melee (no automatic parry; parrying consumes that 1 action) OR up to 2 spell "
            "castings (levels 1-8) in a dedicated spellcasting round unless B23 Mysteries of Magic timing is used."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-010-untrained-combat-vs-casting",
                target_table="rules",
                target_slug="no-hand-to-hand-combat-skill-rules",
                patch_mode="merge",
                patch={
                    "summary": (
                        "Characters without a Hand to Hand skill get 1 physical melee action/round and no automatic "
                        "parry (parrying costs 1 action); spellcasters without H2H still use the magic casting rate "
                        "when taking no physical weapon actions."
                    ),
                },
                rationale="Harmonizes 1-action untrained physical combat (M-0081..M-0082) with non-combat caster O.C.C.s.",
                effective_edition="2e",
                fallback_master_page=82,
            ),
        ),
    ),

    # =========================================================================
    # 3. MAGIC, P.P.E., & SAVING THROWS (PF-ISS-011 .. PF-ISS-016)
    # =========================================================================
    IssueSpec(
        issue_code="PF-ISS-011",
        title="Spellcasting Speed Contradiction: Fixed 2 Spells/Melee (Levels 1-8) in B01 vs. Attack-Fraction Scaling in B23",
        category="magic_ppe_saves",
        severity="critical",
        status="rectified",
        affected_entity_type="rules",
        affected_entity_slug="magic-saving-throws-canceling-learning-spells",
        primary_master_page=220,
        secondary_master_page=4417,
        raw_quote_primary=(
            "Two low level spells, levels 1 -8, can be cast per melee round ( 1 5 \n"
            "seconds). \n"
            "The higher levels of magic are more complex and require more time \n"
            "to perform. Only one spell per melee round ( 1 5 seconds) can be cast \n"
            "when spells from levels 9- 1 0 are used. Spells of level 1 1- 1 5 magnitude \n"
            "require two melee rounds (30 seconds) or longer"
        ),
        raw_quote_secondary=(
            "First and Second Level spells can be completed quickly and \n"
            "take only about four seconds, and use up one melee attack to \n"
            "complete. \n"
            "Third through Eighth Level spells take 6-7 seconds to cast \n"
            "one spell and use up half the Wizard's attacks that melee round. \n"
            "Ninth and Tenth Level spells take 12-15 seconds and use up \n"
            "all the attacks that melee round."
        ),
        analysis=(
            "B01 Core (M-0220) caps spellcasting at a flat 2 spells per melee round for all spells of Levels 1-8 "
            "regardless of the caster's melee attack count, whereas B23 Mysteries of Magic (M-4417) changes Level 1-2 "
            "spells to cost 1 melee attack each (enabling 4-6 castings per melee for trained casters) while keeping "
            "Levels 3-8 at half the caster's melee attacks."
        ),
        recommended_ruling=(
            "Adopt B23 Mysteries of Magic (M-4417) as the 2e Rectified standard: Level 1-2 spells cost 1 melee "
            "action (~4s), Level 3-8 spells cost half of the caster's melee actions (rounded up, max 2/round), "
            "Level 9-10 cost 1 full melee round, and Level 11-15 cost 2 full melee rounds."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-011-spellcasting-action-cost",
                target_table="rules",
                target_slug="magic-saving-throws-canceling-learning-spells",
                patch_mode="merge",
                patch={
                    "mechanics_json": {
                        "levels_1_2_cost": "1 melee attack/action (~4 sec)",
                        "levels_3_8_cost": "Half of caster's melee attacks for the round (~6-7 sec, max 2 spells/round)",
                        "levels_9_10_cost": "All attacks for 1 full melee round (12-15 sec)",
                        "levels_11_15_cost": "All attacks across 2 full melee rounds (26-30 sec)",
                        "base_spell_save": 12,
                        "ritual_magic_save": 16,
                    },
                },
                rationale="Integrates B23 M-4417 granular action-economy overhaul into core 2e magic resolution.",
                effective_edition="2e",
                fallback_master_page=220,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-012",
        title="Priest Spellcasting Contradiction: B23 'Cannot Learn New Spells' vs. B01 Priest Spell Strength & Prayer Magic",
        category="magic_ppe_saves",
        severity="high",
        status="rectified",
        affected_entity_type="occs",
        affected_entity_slug="evangelist-priest-o-c-c-b23",
        primary_master_page=103,
        secondary_master_page=4405,
        raw_quote_primary="Spell Strength: Starts at 12 and is + 1 at levels six and 12.",
        raw_quote_secondary=(
            "A Priest is NOT a practitioner of magic. He does not \n"
            "understand how magic works, cannot learn new spells, and his \n"
            "P.P.E. base is less than true Men of Magic."
        ),
        analysis=(
            "B01 Priests (M-0103, M-0106) gain P.P.E., Spell Strength progression, and deity-granted spell access, "
            "whereas B23 Mysteries of Magic (M-4404..M-4405) restricts Priests from studying/buying spells from "
            "magic guilds or scrolls, declaring a Priest is NOT a practitioner of magic and cannot learn new spells "
            "outside divine revelation."
        ),
        recommended_ruling=(
            "Clarify that Priests cast deity-granted spells using P.P.E. and their B01 Spell Strength (12, +1 at "
            "levels 6 and 12), but unlike Wizards cannot purchase or transcribe new invocations from guilds/scrolls."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-012-priest-divine-spell-rule",
                target_table="occs",
                target_slug="evangelist-priest-o-c-c-b23",
                patch_mode="merge",
                patch={
                    "summary": (
                        "Charismatic missionary clergy (B23 M-4405); casts only deity-bestowed spells using "
                        "Priest Spell Strength (12 base, +1 at L6/L12) and cannot learn arcane spells from scrolls/guilds."
                    ),
                },
                rationale="Reconciles B01 Priest spellcasting mechanics with B23 divine-only spell acquisition limits.",
                effective_edition="2e",
                fallback_master_page=4405,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-013",
        title="Cloud of Steam Triple-Tradition Contradiction: Air Lvl 1 (4 P.P.E.) vs. Water Lvl 1 (10 P.P.E.) vs. Fire Lvl 4 (10 P.P.E.)",
        category="magic_ppe_saves",
        severity="high",
        status="rectified",
        affected_entity_type="spells",
        affected_entity_slug="cloud-of-steam-elemental-fire",
        primary_master_page=257,
        secondary_master_page=272,
        raw_quote_primary=(
            "Cloud of Steam \nRange: 90 feet (27.4 m). \nDuration: Four melee rounds (one minute) per level of experience. \n"
            "Saving Throw: A successful save reduces damage by half. \nP.P.E.: Four"
        ),
        raw_quote_secondary=(
            "Level Four: Fire \nCloud of Steam \nRange: 90 feet (27.4 m). \n"
            "Duration: One minute (four melee rounds) per level of experience. \n"
            "Saving Throw: A successful save reduces damage by half. \nP.P.E.: Ten \n"
            "Except for the higher P.P.E., this power is identical to the first level \n"
            "air warlock magic of the same name."
        ),
        analysis=(
            "Within B01 Elemental Magic, the exact same 2D6/melee blinding Cloud of Steam spell is Level 1 for Air "
            "Warlocks at 4 P.P.E. (M-0257), Level 1 for Water Warlocks at 10 P.P.E. (M-0274), and Level 4 for Fire "
            "Warlocks at 10 P.P.E. (M-0272)—a 2.5x P.P.E. and 3-level penalty for identical text."
        ),
        recommended_ruling=(
            "Normalize Cloud of Steam in Rectified mode to Level 2 / 6 P.P.E. for Water and Fire Warlocks (keeping "
            "Air at Level 1 / 6 P.P.E.) so a multi-round 2D6 AoE blind is balanced across elemental traditions."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-013-cloud-of-steam-fire",
                target_table="spells",
                target_slug="cloud-of-steam-elemental-fire",
                patch_mode="merge",
                patch={
                    "spell_level": 2,
                    "ppe_cost": "Six (RAW: Ten at Level 4)",
                    "ppe_cost_min": 6,
                },
                rationale="Balances 3-level / 2.5x P.P.E. disparity against identical Air/Water Cloud of Steam.",
                effective_edition="2e",
                fallback_master_page=272,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-014",
        title="Call Lightning Dodge Contradiction: Wizard Level 6 Allows Dodge (20 / 24+) vs. Air Warlock Level 3 Unavoidable Hit",
        category="magic_ppe_saves",
        severity="high",
        status="rectified",
        affected_entity_type="spells",
        affected_entity_slug="call-lightning-elemental-air",
        primary_master_page=234,
        secondary_master_page=258,
        raw_quote_primary=(
            "Call Lightning \nRange: 300 feet (91 m) \nDuration: Instant \n"
            "Damage: I D6 S.D.C. per level of the spell caster. \n"
            "Saving Throw: None; it always hits unless one's opponent rolls a natu\xad\n"
            "ral 20 or a modified 24 or higher to dodge! \nP.P.E.: Fifteen"
        ),
        raw_quote_secondary=(
            "Call Lightning \nRange: 1 50 feet (46.7 m) +50 feet ( 1 5.25 m) per level of experience. \n"
            "Duration: Instant \nDamage: 1 D6 S.D.C. per level of experience. \nSaving Throw: None \nP.P.E.: Ten"
        ),
        analysis=(
            "Wizard Call Lightning (B01 M-0234) is a 6th-level spell costing 15 P.P.E. with a fixed 300 ft range and "
            "permits dodging on a natural 20 or modified 24+, whereas Air Warlock Call Lightning (B01 M-0258) is "
            "acquired at 3rd level for 10 P.P.E., scales past 300 ft by level 4, and omits the dodge clause."
        ),
        recommended_ruling=(
            "Apply the same emergency dodge rule (natural 20 or modified 24+ to dodge if aware of the caster) to "
            "Air Warlock Call Lightning and correct the metric conversion typo from '46.7 m' to '45.7 m'."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-014-call-lightning-air-dodge",
                target_table="spells",
                target_slug="call-lightning-elemental-air",
                patch_mode="merge",
                patch={
                    "spell_range": "150 feet (45.7 m) + 50 feet (15.25 m) per level of experience",
                    "saving_throw": "None; dodge only on natural 20 or modified 24+ if aware of attack (aligned with M-0234)",
                },
                rationale="Aligns identical lightning strike dodge mechanics with M-0234 and fixes 150 ft metric typo.",
                effective_edition="2e",
                fallback_master_page=258,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-015",
        title="Calm Storms 10x P.P.E. & 8-Level Disparity: Wizard Level 12 (200 P.P.E.) vs. Air Warlock Level 4 (20 P.P.E.)",
        category="magic_ppe_saves",
        severity="medium",
        status="rectified",
        affected_entity_type="spells",
        affected_entity_slug="calm-storms-invocation",
        primary_master_page=248,
        secondary_master_page=259,
        raw_quote_primary=(
            "Calm Storms \nRange: Immediate area around the mage, affecting one mile ( 1 .6 km) \n"
            "in diameter per level of experience. \nDuration: One hour per level of experience. \n"
            "Saving Throw: None \nP.P.E.: Two Hundred"
        ),
        raw_quote_secondary=(
            "Calm Storms \nRange: Immediate area around the warlock, affecting 1 000 foot (305 \n"
            "m) radius per level of experience. \nDuration: IS minutes per level of experience. \n"
            "Saving Throw: None \nP.P.E.: Twenty"
        ),
        analysis=(
            "Even accounting for an Air Warlock's elemental affinity, Wizard Calm Storms (M-0248, Level 12, 200 P.P.E.) "
            "costs 10x the P.P.E. of Air Warlock Calm Storms (M-0259, Level 4, 20 P.P.E.) and twice the P.P.E. of "
            "actually creating a destructive storm via Water Warlock Summon & Control Storm (M-0280, 100 P.P.E.)."
        ),
        recommended_ruling=(
            "In Rectified mode, reduce Wizard Calm Storms invocation cost from 200 P.P.E. to 80 P.P.E. (retaining "
            "200 P.P.E. only when cast as a permanent/complete weather-clearing ritual)."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-015-calm-storms-ppe",
                target_table="spells",
                target_slug="calm-storms-invocation",
                patch_mode="merge",
                patch={
                    "ppe_cost": "80 P.P.E. invocation / 200 P.P.E. ritual (RAW: Two Hundred)",
                    "ppe_cost_min": 80,
                },
                rationale="Brings Wizard weather-calming cost below destructive storm-creation spells.",
                effective_edition="2e",
                fallback_master_page=248,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-016",
        title="Water to Wine Level & Scaling Disparity: Wizard Level 9 (40 P.P.E.) vs. Water Warlock Level 1 (5 P.P.E.)",
        category="magic_ppe_saves",
        severity="medium",
        status="rectified",
        affected_entity_type="spells",
        affected_entity_slug="water-to-wine-invocation",
        primary_master_page=245,
        secondary_master_page=275,
        raw_quote_primary=(
            "Water to Wine \nRange: By touch or up to 1 2 feet (3.6 m) away. \nDuration: Instant/permanent \n"
            "Saving Throw: None \nP.P.E.: Forty \n"
            "A transformation spell that changes ordinary fresh water into wine, \n"
            "affecting ten gallons (37.9 liters) per level of the spell caster's experi\xad\nence."
        ),
        raw_quote_secondary=(
            "Water to Wine \nRange: By touch or up to 12 feet (3.6 m) away. \nDuration: Instant and permanent. \n"
            "Saving Throw: None \nP.P.E.: Five \n"
            "A transformation spell that enables the warlock to change up to \n"
            "thirty gallons ( 1 1 3.6 liters) of ordinary fresh water into wine."
        ),
        analysis=(
            "A 1st-level Water Warlock permanently converts 30 gallons of water into wine for 5 P.P.E. (M-0275), "
            "whereas a Wizard must reach 9th level (alongside Banishment and Metamorphosis: Superior) and spend "
            "40 P.P.E. (8x cost) for 10 gallons/level (M-0245), and M-0245 was also false-flagged for Rifts leakage "
            "only because Mystic Portal appears at the bottom of the same page."
        ),
        recommended_ruling=(
            "Reduce Wizard Water to Wine in Rectified mode to Level 4 / 15 P.P.E. and clear its page-level false "
            "Megaverse leak flag."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-016-water-to-wine-invocation",
                target_table="spells",
                target_slug="water-to-wine-invocation",
                patch_mode="merge",
                patch={
                    "spell_level": 4,
                    "ppe_cost": "15 P.P.E. (RAW: Forty at Level 9)",
                    "ppe_cost_min": 15,
                    "megaverse_leak_flag": 0,
                },
                rationale="Corrects extreme Level 9 / 40 P.P.E. placement and clears adjacent-spell page leak flag.",
                effective_edition="2e",
                fallback_master_page=245,
            ),
        ),
    ),

    # =========================================================================
    # 4. SKILL % CAPS & ATTRIBUTE THRESHOLDS (PF-ISS-017 .. PF-ISS-019)
    # =========================================================================
    IssueSpec(
        issue_code="PF-ISS-017",
        title="98% Maximum Skill Cap vs. Native Tongue 98% + I.Q. Bonus Overflow and 1e 100% NPC Skills",
        category="skill_caps",
        severity="high",
        status="rectified",
        affected_entity_type="skills",
        affected_entity_slug="language",
        primary_master_page=58,
        secondary_master_page=1215,
        raw_quote_primary=(
            "Maximum skill level is limited to 98%, because there is always a \n"
            "margin for error no matter how skilled or smart a person may be."
        ),
        raw_quote_secondary="Speak Southern, Eastern, & Goblin 100%",
        analysis=(
            "B01 M-0058 sets an absolute 98% skill ceiling across all skills, yet 1e supplements (e.g., B05 M-1215) "
            "print 100% language proficiency, and 2e O.C.C.s (e.g., Priest M-0103, Summoner M-0173) grant 'Native "
            "Tongue at 98%' while B01 M-0052 adds a one-time I.Q. bonus (+2% to +16%) to 'all the character's skill "
            "percentages', pushing Native Tongue and high-level rogue/scholar skills past 100%."
        ),
        recommended_ruling=(
            "Clamp all effective skill target percentages (including Native Tongue + I.Q. + O.C.C. + racial bonuses "
            "and imported 1e 100% NPC skills) at 98%; rolls of 99-00 on percentile dice always fail."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-017-language-98-cap",
                target_table="skills",
                target_slug="language",
                patch_mode="merge",
                patch={
                    "max_pct_note": "Hard-capped at 98% even with Native Tongue (98%), I.Q., or O.C.C. bonuses (rolls of 99-00 fail).",
                },
                rationale="Enforces B01 M-0058 98% ceiling over uncapped 1e 100% entries and I.Q. bonus overflow.",
                effective_edition="all",
                fallback_master_page=86,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-018",
        title="Secondary Skills Category Restriction Ambiguity: Open General List vs. O.C.C. 'Only/None' Limits",
        category="skill_caps",
        severity="medium",
        status="rectified",
        affected_entity_type="rules",
        affected_entity_slug="skills-skill-selection-skill-bonuses",
        primary_master_page=58,
        secondary_master_page=173,
        raw_quote_primary=(
            "Maximum skill level is limited to 98%, because there is always a \n"
            "margin for error no matter how skilled or smart a person may be."
        ),
        raw_quote_secondary=(
            "Secondary Skills: The character also gets to select four secondary \n"
            "skills from the previous list at level one, and two additional skills at \n"
            "levels three, six, nine, and twelve. These are additional areas of \n"
            "knowledge that do not get the advantage of the bonus listed in the \n"
            "parentheses. All secondary skills start at the base skill level. Also, \n"
            "skills are limited (any, only, none) as p"
        ),
        analysis=(
            "In 1st Edition (B07/B09), Elective and Secondary skills came from fixed tables, whereas in 2nd Edition "
            "(B01 M-0173 and other O.C.C. blocks), Secondary Skills must obey the O.C.C. Related category restrictions "
            "('any, only, none') without receiving parenthetical O.C.C. bonuses—a frequent error when players treat "
            "Secondary Skills as unrestricted hobby picks."
        ),
        recommended_ruling=(
            "Secondary Skills in 2e start at base level 1 percentage (+ I.Q. one-time bonus only, no O.C.C. category "
            "bonus) AND must still obey the O.C.C.'s category availability restrictions ('any', 'only', 'except')."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-018-secondary-skill-rules",
                target_table="rules",
                target_slug="skills-skill-selection-skill-bonuses",
                patch_mode="merge",
                patch={
                    "mechanics_json": {
                        "max_skill_cap_pct": 98,
                        "automatic_fail_rolls": "99-100",
                        "occ_related_skills": "Receive parenthetical O.C.C. bonus + I.Q. bonus; obey category limits",
                        "secondary_skills": "Base % + I.Q. bonus ONLY (no O.C.C. bonus); still obey O.C.C. category limits",
                    },
                },
                rationale="Codifies exact 2e distinction between O.C.C. Related and Secondary skill bonuses and limits.",
                effective_edition="2e",
                fallback_master_page=58,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-019",
        title="Exceptional P.S. Threshold Split: Damage Bonus Starts at P.S. 16 (M-0052) While 20x Carry Starts at P.S. 17 (M-0053)",
        category="skill_caps",
        severity="medium",
        status="rectified",
        affected_entity_type="rules",
        affected_entity_slug="physical-strength-carrying-throwing-objects",
        primary_master_page=52,
        secondary_master_page=53,
        raw_quote_primary=(
            "ATTRIBUTE BONUS CHART \n1 6 \n1 7 \n1 8 \n1 9 \n20"
        ),
        raw_quote_secondary=(
            "Nonnal characters, with a P.S. of 3 to 16, can carry 10 times their \n"
            "P.S. in pounds (P.S.x lO = total in pounds). For Example: A character \n"
            "with a P.S. of 9 can carry 90 pounds (40.5 kg). A character with a P.S. \n"
            "of 15 can carry 1 50 pounds (67.5 kg). \n"
            "Strong characters, with a P.S. of 17 or higher, can carry 20 times \n"
            "their P.S. in pounds."
        ),
        analysis=(
            "Every exceptional attribute bonus on B01's Attribute Bonus Chart (M-0052) activates at score 16 "
            "(including P.S. 16 = +1 Hand to Hand damage), yet on the very next page (M-0053) carrying capacity "
            "classifies P.S. 16 as 'Normal' (P.S. x 10 = 160 lbs) and jumps to 'Strong' (P.S. x 20 = 340 lbs) at P.S. 17, "
            "while Supernatural P.S. 50x carry starts at P.S. 18."
        ),
        recommended_ruling=(
            "Preserve the verbatim three-tier carry formula (P.S. 3-16 = 10x lbs; Mortal P.S. 17+ = 20x lbs; "
            "Supernatural P.S. 18+ = 50x lbs; Lift = 2x Carry) and highlight the P.S. 16/17/18 breakpoints explicitly "
            "in character calculators."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-019-ps-carry-thresholds",
                target_table="rules",
                target_slug="physical-strength-carrying-throwing-objects",
                patch_mode="merge",
                patch={
                    "mechanics_json": {
                        "damage_bonus_threshold": 16,
                        "normal_carry_lbs": "P.S. x 10 (P.S. 3 to 16)",
                        "strong_carry_lbs": "P.S. x 20 (mortal P.S. 17+)",
                        "supernatural_carry_lbs": "P.S. x 50 (supernatural P.S. 18+; P.S. <=17 uses P.S. x 10)",
                        "max_lift_lbs": "2 x Carry capacity",
                    },
                },
                rationale="Prevents off-by-one errors conflating the P.S. 16 damage threshold with the P.S. 17 carry jump.",
                effective_edition="2e",
                fallback_master_page=53,
            ),
        ),
    ),

    # =========================================================================
    # 5. RACE / O.C.C. ELIGIBILITY & LORE-MECHANICS CONFLICTS (PF-ISS-020 .. PF-ISS-023)
    # =========================================================================
    IssueSpec(
        issue_code="PF-ISS-020",
        title="Dwarf Anti-Magic Cultural Ban ('Any O.C.C. Except Magic') vs. 'Magic Weapons' Listed Under Favorite Weapons",
        category="race_occ_eligibility",
        severity="high",
        status="rectified",
        affected_entity_type="races",
        affected_entity_slug="dwarf",
        primary_master_page=329,
        secondary_master_page=330,
        raw_quote_primary=(
            "O.C.C.s Available to Dwarves: Any O.c.c. except magic. Most dwar\xad\n"
            "ves lean toward the men of arms, merchants and clergy."
        ),
        raw_quote_secondary=(
            "Favorite Weapons: Battle axes, throwing axes, throwing knives, picks, \n"
            "large swords (often worn on the back), and long handled war ham\xad\n"
            "mers, maces, hercules clubs, morning stars, and magic weapons."
        ),
        analysis=(
            "B01 M-0328..M-0329 establishes that Dwarves renounced all magic after the Elf-Dwarf War, hunt down "
            "Rune Magic and necromancy, and are barred from all Men of Magic O.C.C.s, yet M-0330 lists 'magic "
            "weapons' among Dwarves' favorite weapons (and ETL missed Dwarf H.P./S.D.C./P.P.E. on M-0329)."
        ),
        recommended_ruling=(
            "Dwarves cannot select Practitioner of Magic O.C.C.s and shun soul-drinking Rune Weapons, but gladly "
            "wield non-corrupt alchemical/holy enchanted weapons; also populate verbatim M-0329 Dwarf stats."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-020-dwarf-stats-and-magic-weapons",
                target_table="races",
                target_slug="dwarf",
                patch_mode="merge",
                patch={
                    "hit_points_formula": "P.E. + 1D6 per level of experience",
                    "sdc_formula": "15 plus bonuses from O.C.C.s and physical skills",
                    "ppe_formula": "3D6",
                    "allowed_occs_note": (
                        "Any O.C.C. except Men of Magic (may be Men of Arms, Clergy, Psychic, or Optional O.C.C.s; "
                        "wield non-Rune enchanted/holy weapons while shunning Rune Magic)."
                    ),
                },
                rationale="Restores verbatim M-0329 H.P./S.D.C./P.P.E. and clarifies non-Rune magic weapon usage.",
                effective_edition="2e",
                fallback_master_page=328,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-021",
        title="Wolfen Arcane Access Drift: 'Magic Is New / Rare' in B01 vs. State-Funded Shadowfall Arcane & Psionic Academies in B22",
        category="race_occ_eligibility",
        severity="high",
        status="rectified",
        affected_entity_type="races",
        affected_entity_slug="wolfen",
        primary_master_page=347,
        secondary_master_page=4242,
        raw_quote_primary=(
            "O.C.C.s Available to Wolfen: Any, without restriction, although most \n"
            "lean toward the men at arms, with the occasional clergy member and \n"
            "even less occasional practitioner of magic."
        ),
        raw_quote_secondary=(
            "Imperial Capital of ShadowfaJl has a unified school of ar-\n"
            "cane study. where students may learn the ways of becoming a\n"
            "Wizard, Warlock.. or Diabolist. Future courses of study hope to\n"
            "include more unusual forms of magic. such as Summoning,\n.2\n"
            "Conjuring, Protean Magic, Shadow Magic. Life Force Magic,\n"
            "and others. An affiliated school for psionic training has also\n"
            "been established, and is twning out Mind Mages."
        ),
        analysis=(
            "Early books portray Wolfen sorcerers as exceedingly rare tribal anomalies, whereas B22 Wolfen Empire "
            "(M-4242) establishes free-tuition Imperial academies in Shadowfall training Wizards, Warlocks, "
            "Diabolists, and Mind Mages in exchange for a 6-year Imperial Legion tour (and ETL missed M-0347 stats)."
        ),
        recommended_ruling=(
            "Permit all Magic and Psionic O.C.C.s/P.C.C.s for Imperial Wolfen characters (noting the 6-year Imperial "
            "service obligation if academy-trained per B22 M-4242) and populate verbatim M-0347 Wolfen stats."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-021-wolfen-stats-and-academies",
                target_table="races",
                target_slug="wolfen",
                patch_mode="merge",
                patch={
                    "hit_points_formula": "P.E. + 1D6 per level of experience",
                    "sdc_formula": "20 plus those gained from O.C.C.s and physical skills",
                    "ppe_formula": "3D6",
                    "horror_factor": 12,
                    "allowed_occs_note": (
                        "Any O.C.C. without restriction (B01 M-0347); Imperial Wizard/Warlock/Diabolist/Mind Mage "
                        "graduates of Shadowfall serve 6 years in the Empire (B22 M-4242)."
                    ),
                },
                rationale="Populates verbatim M-0347 stats and integrates B22 Shadowfall academy lore.",
                effective_edition="2e",
                fallback_master_page=345,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-022",
        title="Changeling Playability Contradiction: 'Not Much Different Than Playing a Human' (B01) vs. Universal Genocide on Sight (B12)",
        category="race_occ_eligibility",
        severity="medium",
        status="rectified",
        affected_entity_type="races",
        affected_entity_slug="changeling",
        primary_master_page=345,
        secondary_master_page=2315,
        raw_quote_primary=(
            "Playing a changeling is not \n"
            "much different than playing a human, elf or any other character. The \n"
            "only real difference is that changelings are very careful in choosing \n"
            "their friends and usually keep their true identities a secret for a long \n"
            "time."
        ),
        raw_quote_secondary=(
            "All changel-\nings are hated. feared and frequently slain on sight by virtually all of\n"
            "the monal races of the Palladium World"
        ),
        analysis=(
            "B01 M-0345 downplays Changeling social peril as barely different from playing a human or elf, whereas "
            "B12 Island at the Edge of the World (M-2315, M-2318) depicts active multi-racial genocide where "
            "humans, elves, dwarves, and Wolfen slay revealed Changelings on sight."
        ),
        recommended_ruling=(
            "Treat disguised Changelings as socially seamless per B01 M-0345, but apply B12 M-2315 lethal persecution "
            "if a Changeling's true form is exposed in settled lands; also restore verbatim M-0345 stats."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-022-changeling-stats-and-persecution",
                target_table="races",
                target_slug="changeling",
                patch_mode="merge",
                patch={
                    "hit_points_formula": "P.E. + 1D6 per level of experience",
                    "sdc_formula": "Only those gained from O.C.C.s and physical skills",
                    "ppe_formula": "5D6",
                    "disposition": (
                        "Secretive and cautious; seamless while disguised (B01 M-0345), but hunted on sight if "
                        "exposed due to Tristine Chronicles scapegoating (B12 M-2315)."
                    ),
                },
                rationale="Restores verbatim M-0345 H.P./S.D.C./P.P.E. and reconciles B01/B12 social treatment.",
                effective_edition="all",
                fallback_master_page=344,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-023",
        title="Minotaur R.C.C. Population & O.C.C. Split Drift Across B03, B06 Old Ones, and B15 Baalgor Wastelands",
        category="race_occ_eligibility",
        severity="medium",
        status="rectified",
        affected_entity_type="races",
        affected_entity_slug="minotaur-r-c-c-b06",
        primary_master_page=1281,
        secondary_master_page=2895,
        raw_quote_primary=(
            "Magic: Only by O.C.C.; very limited, 93% of all Minotaurs are fighters \n"
            "of one kind or another."
        ),
        raw_quote_secondary=(
            "Almost always (94% of the lime) a Mino-\n"
            "taur will select a man at anns O.C.C. Of these Minotaur war-\n"
            "riors, 40% will be mercenaries, and another 20% will be\n"
            "assassins."
        ),
        analysis=(
            "Minotaur R.C.C. is reprinted three times in 2e (B03 M-0841, B06 M-1280..M-1281, B15 M-2893..M-2895) "
            "with shifting fighter/caster percentages (93% vs. 94%), population claims (<8,000 vs. up to 160,000), "
            "and missing S.D.C./Natural A.R. fields on the extracted B03/B06/B15 records."
        ),
        recommended_ruling=(
            "Use B15 M-2895's complete breakdown (2D4x10 base S.D.C., Natural A.R. 12, Horror Factor 14, P.P.E. 2D6; "
            "94% Men of Arms, 6% Chaos Priest / Disciple of Old Ones / Necromancer / Wizard / Earth Warlock)."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-023-minotaur-b06-canonical",
                target_table="races",
                target_slug="minotaur-r-c-c-b06",
                patch_mode="merge",
                patch={
                    "sdc_formula": "2D4x10 plus those gained from O.C.C.s and physical skills",
                    "natural_ar": 12,
                    "horror_factor": 14,
                    "allowed_occs_note": (
                        "94% Men of Arms (mercenary, assassin, rare outcast knight/palladin); 6% Chaos Priest, "
                        "Disciple of the Old Ones, Necromancer, Wizard, or Earth Warlock (B06 M-1280 / B15 M-2895)."
                    ),
                },
                rationale="Consolidates verbatim Natural A.R. 12, Horror Factor 14, and 2D4x10 S.D.C. across 2e reprints.",
                effective_edition="2e",
                fallback_master_page=1280,
            ),
        ),
    ),

    # =========================================================================
    # 6. MEGAVERSE LEAKAGE (PF-ISS-024 .. PF-ISS-027)
    # =========================================================================
    IssueSpec(
        issue_code="PF-ISS-024",
        title="Rifts / Modern Sci-Fi Copy-Paste Leak in B01 Core Skills: 'W.P. Modem Weapons', Hover Cycle, Laser Rifle, & Refrigeration",
        category="megaverse_leak",
        severity="critical",
        status="quarantined",
        affected_entity_type="rules",
        affected_entity_slug="skill-modifiers-alien-technology-penalty-40",
        primary_master_page=86,
        secondary_master_page=102,
        raw_quote_primary=(
            "ultra-modem items like an automobile, hover cycle, computer, laser ri\xad\n"
            "fle, etc."
        ),
        raw_quote_secondary=(
            "Miraculous Healing (by touch or glance): Heal the crippled (re\xad\n"
            "turn to old statistics or average attributes), restore vision to the blind, \n"
            "give voice to the mute, hearing to the deaf, cure sickness and disease, \n"
            "automatically and instantly dispel possessing entities, automatically dis\xad\n"
            "pel magic curses and sickness, negate poison (even amounts as vast as a \n"
            "lake) and restore one character per level of experience to full health/hit \n"
            "points/S.D.C. (in a mega-damage world, M.D.C. is restored to half)."
        ),
        analysis=(
            "B01 Core (M-0085..M-0086) pastes Rifts/Heroes Unlimited text directly into Palladium Fantasy, listing "
            "'W.P. Modem Weapons' in the skill index (although no W.P. Modern Weapons description exists in B01!) "
            "and citing automobiles, hover cycles, computers, and laser rifles, while B01 M-0102..M-0103 cites "
            "'mega-damage world, M.D.C.' and 'refrigeration' for Priest Resurrection."
        ),
        recommended_ruling=(
            "Quarantine Rifts/sci-fi technology examples in pure Palladium Fantasy play: apply the -40% unfamiliar "
            "device modifier strictly to ancient Old Ones/alchemical mechanisms and ignore W.P. Modern Weapons and M.D.C. clauses."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-024-quarantine-alien-tech-rule",
                target_table="rules",
                target_slug="skill-modifiers-alien-technology-penalty-40",
                patch_mode="quarantine",
                patch={
                    "summary": (
                        "Quarantined Megaverse copy-paste: retain -20% to -40% penalty for ancient/forgotten magic "
                        "mechanisms only; ignore Rifts automobiles, hover cycles, laser rifles, and non-existent "
                        "W.P. Modern Weapons."
                    ),
                },
                rationale="Quarantines unedited Rifts/modern sci-fi boilerplate inside B01 M-0086.",
                effective_edition="2e",
                fallback_master_page=86,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-025",
        title="Contradictory M.D.C.-to-S.D.C. Conversion Ratios Across Books: 100:1 in B03/B15 vs. 1:1 Point-for-Point in B18",
        category="megaverse_leak",
        severity="critical",
        status="rectified",
        affected_entity_type="creatures",
        affected_entity_slug="giant-cyclops-lords-of-lightning-b03",
        primary_master_page=807,
        secondary_master_page=3529,
        raw_quote_primary=(
            "(3D6x 100 on Rifts® Earth, making the giant an equivalent \n"
            "mega-damage creature with limited M.D.; every 100 S.D.C. \n"
            "equals one M.D.C.)."
        ),
        raw_quote_secondary=(
            "Nearly all of\nthese spells can be used in a Palladium Fantasy® context (just\n"
            "change M.D./M.D.C. to S.D.C.)."
        ),
        analysis=(
            "B03 Monsters & Animals (M-0807) and B15 Baalgor Wastelands (M-2988) state the physical conversion ratio "
            "1 M.D.C. = 100 S.D.C. (giving a Cyclops 3D6x100 S.D.C. on Rifts Earth vs. 50 base S.D.C. on Palladium), "
            "whereas B18 Library of Bletherad (M-3529) instructs GMs importing Rifts Mystic Russia spells to convert "
            "M.D./M.D.C. 1-for-1 directly into S.D.C."
        ),
        recommended_ruling=(
            "Never multiply Palladium creature S.D.C. by 100 in S.D.C. fantasy play: use printed Palladium S.D.C. "
            "for creatures (50 + O.C.C./skill S.D.C. for Cyclops) and convert imported Megaverse spell dice 1:1 "
            "(1D6 M.D. -> 1D6 S.D.C.) per B18 M-3529."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-025-cyclops-sdc-only",
                target_table="creatures",
                target_slug="giant-cyclops-lords-of-lightning-b03",
                patch_mode="merge",
                patch={
                    "sdc": "50 + O.C.C. and physical skill bonuses (ignore Rifts 3D6x100 M.D.C. note)",
                },
                rationale="Strips Rifts M.D.C. inflation and preserves pure Palladium Fantasy S.D.C. scaling.",
                effective_edition="2e",
                fallback_master_page=807,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-026",
        title="Rifts Vibro-Blades, Laser Weapons & Splugorth Employers in B03 Bestiary + Heroes Unlimited / TMNT Note in B09",
        category="megaverse_leak",
        severity="high",
        status="quarantined",
        affected_entity_type="creatures",
        affected_entity_slug="dragon-wolf-b03",
        primary_master_page=763,
        secondary_master_page=1963,
        raw_quote_primary=(
            "vibro-blades \nand laser weapons. None are currently known to exist on Rifts \n"
            "Earth. They are most likely to find the Splugorth to be attractive \nemployers."
        ),
        raw_quote_secondary=(
            "Remember, unlike Heroes Unlimited, The Mechanoids \n"
            "or TMNT & Other Strangeness, hand to hand combat bonuses are not \n"
            "accumulative in the sense that they are added together as one's character \n"
            "grows in experience."
        ),
        analysis=(
            "B03 Monsters & Animals (M-0762..M-0763) embeds Rifts Conversion Book paragraphs citing vibro-blades, "
            "laser weapons, Rifts Earth, and Splugorth employers directly between Dwarvling and Dragon Wolf entries, "
            "while B09 High Seas 1e (M-1963) cross-references Heroes Unlimited, The Mechanoids, and TMNT."
        ),
        recommended_ruling=(
            "Quarantine Rifts/Splugorth/vibro-blade conversion notes when hide_leaks=1 is active; note however that "
            "B09 M-1963's combat rule warning ( verify whether H2H bonuses are cumulative vs. table-total in 1e ) "
            "was superseded in 2e B01 M-0083 where '+1/+2' level lines ARE cumulative."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-026-quarantine-dragon-wolf-splugorth",
                target_table="creatures",
                target_slug="dragon-wolf-b03",
                patch_mode="quarantine",
                patch={
                    "summary": (
                        "Cunning winged draconic predator of the Palladium World (quarantined adjacent Rifts "
                        "vibro-blade/Splugorth conversion paragraph on M-0763)."
                    ),
                },
                rationale="Flags Rifts/Splugorth crossover bleed on M-0763 for S.D.C. campaign quarantine.",
                effective_edition="2e",
                fallback_master_page=763,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-027",
        title="Industrial Tin-Canned Food Anachronism & Column-Shifted Prices in B01 Equipment List ('Canned vegetables / fruit')",
        category="megaverse_leak",
        severity="medium",
        status="quarantined",
        affected_entity_type="items",
        affected_entity_slug="canned-vegetables-b01",
        primary_master_page=310,
        secondary_master_page=97,
        raw_quote_primary=(
            "Smoked fish \n6 gold \nSalted fish \n6 gold \nCanned vegetables \n3 gold \n"
            "Canned fruit \n4 gold \nDried fruit \n2 gold"
        ),
        raw_quote_secondary="Carpentry: A fundamental knowledge of working with wood.",
        analysis=(
            "B01 M-0310 ('Edibles') lists 'Canned vegetables 3 gold' and 'Canned fruit 4 gold' (19th-century "
            "industrial canning leaked from modern/western Palladium price tables into a medieval fantasy setting), "
            "and multi-column PDF text layout caused ETL price pairing to shift '6 gold' onto Canned vegetables."
        ),
        recommended_ruling=(
            "Treat 'Canned' on M-0310 as pickled/jarred cellar preserves (3 gold vegetables, 4 gold fruit per 2 lbs) "
            "and quarantine industrial tin-can terminology."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-027-canned-vegetables-jarred",
                target_table="items",
                target_slug="canned-vegetables-b01",
                patch_mode="merge",
                patch={
                    "name": "Jarred / Pickled Vegetables (printed: Canned vegetables)",
                    "cost_text": "3 gold",
                    "cost_gold": 3.0,
                    "megaverse_leak_flag": 1,
                },
                rationale="Fixes column-shifted 3 gold price from M-0310 and quarantines modern 'canned' anachronism.",
                effective_edition="2e",
                fallback_master_page=310,
            ),
        ),
    ),

    # =========================================================================
    # 7. SOURCE ANOMALIES & B16 MOUNT NIMRO (PF-ISS-028 .. PF-ISS-029)
    # =========================================================================
    IssueSpec(
        issue_code="PF-ISS-028",
        title="B16 Mount Nimro Source PDF Anomaly: Mis-Scanned Nightbane 'Survival in the Nightlands' TOC on M-3068 & M-3069",
        category="source_anomaly",
        severity="critical",
        status="quarantined",
        affected_entity_type="book_pages",
        affected_entity_slug="M-3069",
        primary_master_page=3068,
        secondary_master_page=3069,
        raw_quote_primary=(
            "Survival in the Nightlands\nThe Nightlands \n10\nAncient Tales \n10\n"
            "The Nightlands Before the Ba'al \n10\nThe Coming of the Ba'al \n11"
        ),
        raw_quote_secondary=(
            "Quick Find\nAncient Reshaper, The Unknown \n56\nAtlantis Foundation \n104\n"
            "Atlantis Foundation: Richard Henessy \n104"
        ),
        analysis=(
            "Source PDF pages 5-6 of B16 (Mount Nimro, M-3068 and M-3069) are mis-scanned Table of Contents and "
            "Quick Find pages from Nightbane World Book 2: Nightlands (referencing Ba'al, King Moloch, Chicago, "
            "Colonel Hugh Forrest, and Atlantis Foundation). Because M-3069 lacked the literal keyword 'Nightbane', "
            "Stage 1 left M-3069 with megaverse_leak_flag=0 and Stage 2 extracted a bogus Nightlands TOC entry from it."
        ),
        recommended_ruling=(
            "Quarantine both M-3068 and M-3069 (megaverse_leak_flag=1) in book_pages, exclude source PDF pages 5-6 "
            "from all B16 entity extractors, and rely strictly on genuine Mount Nimro interior pages (M-3071..M-3225)."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-028-quarantine-b16-m3069",
                target_table="book_pages",
                target_slug="M-3069",
                patch_mode="quarantine",
                patch={
                    "megaverse_leak_flag": 1,
                    "megaverse_leak_terms": "Nightbane/Nightlands (mis-scanned source PDF p.6 Quick Find TOC)",
                },
                rationale="Marks mis-scanned Nightbane/Nightlands Quick Find page M-3069 as quarantined leak.",
                effective_edition="2e",
                fallback_master_page=3069,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-029",
        title="B16 Toponym Split: 'Mount Nimro' on Cover & Title Page vs. 'Mount Nimrod' Across 57 Interior Pages",
        category="source_anomaly",
        severity="medium",
        status="rectified",
        affected_entity_type="locations",
        affected_entity_slug="mount-nimrod-b16",
        primary_master_page=3067,
        secondary_master_page=3143,
        raw_quote_primary=(
            "Palladium Books® Presents: \nMount Nimro™ — Kingdom of Giants \n"
            "A sourcebook for the Palladium Fantasy RPG®, 2nd Edition"
        ),
        raw_quote_secondary=(
            "Mount Nimrod \nMount Nimrod is the oldest existing volcano in the known \nworld."
        ),
        analysis=(
            "While the trademarked book title on M-3067 (and B01 world maps) is 'Mount Nimro' (named after the "
            "Nimro Fire Giants), 57 interior pages of B16—including the main volcano gazetteer entry on M-3143 "
            "and 'The Nimrod Cache' on M-3155—spell the volcano 'Mount Nimrod', splitting gazetteer lookups."
        ),
        recommended_ruling=(
            "Treat 'Mount Nimro' as the canonical Palladium World toponym and alias 'Mount Nimrod' to it in "
            "Rectified mode so searches and cross-references resolve both spellings cleanly."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-029-mount-nimrod-canonical-name",
                target_table="locations",
                target_slug="mount-nimrod-b16",
                patch_mode="merge",
                patch={
                    "name": "Mount Nimro (printed interior variant: Mount Nimrod)",
                    "parent_region": "Mount Nimro / Southern Mountains",
                },
                rationale="Unifies 57-page interior 'Mount Nimrod' spelling with trademarked 'Mount Nimro' canon.",
                effective_edition="2e",
                fallback_master_page=3143,
            ),
        ),
    ),

    # =========================================================================
    # 8. STAT & TABLE CONTRADICTIONS (PF-ISS-030 .. PF-ISS-032)
    # =========================================================================
    IssueSpec(
        issue_code="PF-ISS-030",
        title="B01 Projectile & Spell Metric Conversion Errors: 30 ft = '.19 m', 300 ft = '9.41 m', 80 ft = '2.44 m', 20 ft = '9 m'",
        category="stat_contradiction",
        severity="high",
        status="rectified",
        affected_entity_type="skills",
        affected_entity_slug="w-p-targeting-missile-weapons",
        primary_master_page=97,
        secondary_master_page=271,
        raw_quote_primary=(
            "Blow-gun: 30 ft ( . 1 9 m) - 1 D4 damage \n"
            "Boomerangs: 60 ft ( 1 8 m) - I D6 damage \n"
            "Bow, Short: 340 ft ( 1 04 m) - 1 D6 damage \n"
            "Bow, Long: 640 ft ( 1 95 m) - 2D6 damage \n"
            "Cross Bow, Small (pistol size): 1 20 ft (36.5 m) - I D6 damage \n"
            "Cross Bow, Light (rifle size): 340 ft ( 1 04 m) - 2D4 damage \n"
            "Cross Bow, Large (rifle size): 600 ft ( 1 82 m) - 2D6 damage \n"
            "Dart: 30 ft (. 1 9 m) - One point of damage. \n"
            "Javelin: 300 ft (9.4 1 m) - normal javelin damage + I D4 \n"
            "Throwing Sticks and Knives: 40 ft ( 12.2 m) - I D6 damage \n"
            "Throwing Irons and Axes: 40 ft ( 1 2.2 m) - 2D4 damage \n"
            "Spear: 1 00 ft (30.5 m) - normal spear damage + I D6 \n"
            "Sling or Slingshot: 80 ft (2.44 m) - I D6 damage"
        ),
        raw_quote_secondary=(
            "Extinguish Fire \nRange: Affects a 20 foot (9 m) radius per each level of the warlock, \n"
            "and can be cast up to 60 feet ( 1 8.3 m) away per level of experience."
        ),
        analysis=(
            "B01 M-0097 contains four severe metric decimal/transposition typos in the core missile range table "
            "(30 ft printed as 0.19 m instead of 9.1 m; 300 ft printed as 9.41 m instead of 91.4 m; 80 ft printed "
            "as 2.44 m instead of 24.4 m—plus 'pistol size'/'rifle size' crossbow labels), and M-0271 prints "
            "20 feet as 9 m instead of 6.1 m."
        ),
        recommended_ruling=(
            "Treat English feet as authoritative across all Palladium range tables and use corrected metric values "
            "(Blowgun/Dart 9.1 m, Javelin 91.4 m, Sling 24.4 m, Extinguish Fire 6.1 m radius)."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-030-wp-targeting-metric-ranges",
                target_table="skills",
                target_slug="w-p-targeting-missile-weapons",
                patch_mode="merge",
                patch={
                    "description": (
                        "Thrown/slung missile proficiency (+1 strike at L1, 3, 5, 7, 10, 13; RoF = H2H attacks). "
                        "Rectified metric ranges: Blowgun/Dart 30 ft (9.1 m), Javelin 300 ft (91.4 m), "
                        "Sling 80 ft (24.4 m)."
                    ),
                },
                rationale="Fixes 10x-50x metric decimal errors printed on B01 M-0097 using feet as primary unit.",
                effective_edition="2e",
                fallback_master_page=97,
            ),
            RectificationSpec(
                slug="rect-pf-iss-030-extinguish-fire-metric",
                target_table="spells",
                target_slug="extinguish-fire-elemental-fire",
                patch_mode="merge",
                patch={
                    "spell_range": "20 foot (6.1 m) radius per level; cast up to 60 feet (18.3 m) per level",
                },
                rationale="Fixes printed '20 foot (9 m)' metric conversion typo on B01 M-0271.",
                effective_edition="2e",
                fallback_master_page=271,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-031",
        title="Wall of Ice & Snow Storm Elemental Tax: Identical Spells Cost +10 P.P.E. & +1 Level Outside Water Magic",
        category="stat_contradiction",
        severity="medium",
        status="rectified",
        affected_entity_type="spells",
        affected_entity_slug="wall-of-ice-elemental-fire",
        primary_master_page=273,
        secondary_master_page=277,
        raw_quote_primary=(
            "Wall of Ice \nRange: Can be cast 60 feet (1 8.3 m) away and affects/covers an 8x8x4 \n"
            "feet (2.4x2.4x 1 .2 m) area per level of experience. \n"
            "Duration: Four minutes per level of experience or until destroyed. \n"
            "Saving Throw: None \nP.P.E.: Thirty"
        ),
        raw_quote_secondary=(
            "Wall of Ice \nRange: Can be cast 60 feet ( 1 8.3 m) away and affects/covers an 8x8x4 \n"
            "foot (2.4x2.4x 1 .2 m) area per level of experience. \n"
            "Duration: Four minutes per level of experience or until destroyed. \n"
            "Saving Throw: None \nP.P.E.: Twenty"
        ),
        analysis=(
            "Word-for-word identical ice/cold spells carry an unexplained +1 spell level and +10 P.P.E. surcharge "
            "outside Water Elemental magic: Wall of Ice is Level 5 / 30 P.P.E. in Fire (M-0273) vs. Level 4 / 20 P.P.E. "
            "in Water (M-0277), and Snow Storm is Level 6 / 50 P.P.E. in Air (M-0262) vs. Level 5 / 40 P.P.E. in Water (M-0278)."
        ),
        recommended_ruling=(
            "Retain the +10 P.P.E. cross-elemental surcharge for Fire Warlocks casting ice magic as an intentional "
            "opposing-element tax, and explicitly document the cross-tradition cost rule on Wall of Ice."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-031-wall-of-ice-fire-note",
                target_table="spells",
                target_slug="wall-of-ice-elemental-fire",
                patch_mode="merge",
                patch={
                    "limitations": (
                        "Opposing-element surcharge: Level 5 / 30 P.P.E. for Fire Warlocks vs. Level 4 / 20 P.P.E. "
                        "for Water Warlocks (M-0277)."
                    ),
                },
                rationale="Documents intentional opposing-element P.P.E. surcharge across M-0273 and M-0277.",
                effective_edition="2e",
                fallback_master_page=273,
            ),
        ),
    ),
    IssueSpec(
        issue_code="PF-ISS-032",
        title="Dowsing Spell Efficiency & Range Split: Earth Warlock (100 ft/lvl, 90%) vs. Water Warlock (200 ft/lvl, 98%)",
        category="stat_contradiction",
        severity="low",
        status="documented_raw",
        affected_entity_type="spells",
        affected_entity_slug="dowsing-elemental-earth",
        primary_master_page=263,
        secondary_master_page=275,
        raw_quote_primary=(
            "Dowsing \nRange: Self; sensing range is 1 00 feet (30.5 m) per level of experience. \n"
            "Duration: Ten minutes per level of experience. \nSaving Throw: None \nP.P.E.: Two \n"
            "This is the magically induced ability to sense the location of water, \n"
            "whether it be a stream, pond, river, or underground; 90% efficiency."
        ),
        raw_quote_secondary=(
            "Dowsing \nRange: Self; sensing range is 200 feet (61 m) per level of experience. \n"
            "Duration: Ten minutes per level of experience. \nSaving Throw: None \nP.P.E.: Two \n"
            "This is the magically induced ability to sense the location of drink\xad\n"
            "able water whether it be a stream, pond, river, or underground water; \n98% efficiency."
        ),
        analysis=(
            "Both Earth and Water Warlocks cast Dowsing as a Level 1 / 2 P.P.E. spell, yet Earth Warlock Dowsing "
            "(M-0263) has half the sensing range (100 ft/lvl vs. 200 ft/lvl) and 90% vs. 98% efficiency compared "
            "to Water Warlock Dowsing (M-0275)."
        ),
        recommended_ruling=(
            "Keep both printed values as RAW elemental specialization (Water Warlocks excel at surface/aquifer "
            "sensing at 200 ft/lvl and 98%, while Earth Warlocks sense subterranean water through stone at 100 ft/lvl and 90%)."
        ),
        rectifications=(
            RectificationSpec(
                slug="rect-pf-iss-032-dowsing-earth-note",
                target_table="spells",
                target_slug="dowsing-elemental-earth",
                patch_mode="note_only",
                patch={
                    "limitations": "Earth tradition senses at 100 ft/lvl (90% max) vs. Water tradition 200 ft/lvl (98% max, M-0275).",
                },
                rationale="Preserves RAW elemental specialization while surfacing cross-tradition difference.",
                effective_edition="2e",
                fallback_master_page=263,
            ),
        ),
    ),
)


def verify_verbatim_quote(
    conn: sqlite3.Connection, master_page: int, quote: str, issue_code: str, label: str
) -> None:
    """Assert that master_page exists and quote is an exact verbatim substring of raw_text or legacy_raw_text."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(book_pages)").fetchall()}
    has_legacy = "legacy_raw_text" in cols
    if has_legacy:
        row = conn.execute(
            "SELECT master_ref, book_code, raw_text, legacy_raw_text FROM book_pages WHERE master_page = ?",
            (master_page,),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT master_ref, book_code, raw_text, NULL FROM book_pages WHERE master_page = ?",
            (master_page,),
        ).fetchone()
    if row is None:
        raise ValueError(f"{issue_code}: {label} master_page={master_page} does not exist in book_pages")
    raw_text = str(row[2] or "")
    legacy_text = str(row[3] or "")
    if quote not in raw_text and quote not in legacy_text:
        raise ValueError(
            f"{issue_code}: {label} quote is NOT an exact verbatim substring of "
            f"{row[1]} {row[0]} (master_page={master_page}): {quote[:80]!r}"
        )


def resolve_entity_slug(
    conn: sqlite3.Connection,
    table: str,
    preferred_slug: str,
    fallback_master_page: int | None = None,
    fallback_name_prefix: str | None = None,
) -> str:
    """Verify target_slug exists in target_table, with deterministic master_page fallback."""
    if table not in ALLOWED_TARGET_TABLES:
        raise ValueError(f"Disallowed target_table: {table!r}")

    if table == "book_pages":
        row = conn.execute(
            "SELECT master_ref FROM book_pages WHERE master_ref = ?", (preferred_slug,)
        ).fetchone()
        if row is not None:
            return str(row[0])
        if fallback_master_page is not None:
            mp_row = conn.execute(
                "SELECT master_ref FROM book_pages WHERE master_page = ?",
                (fallback_master_page,),
            ).fetchone()
            if mp_row is not None:
                return str(mp_row[0])
        raise ValueError(f"book_pages target {preferred_slug!r} not found")

    direct = conn.execute(
        f"SELECT slug FROM {table} WHERE slug = ?", (preferred_slug,)
    ).fetchone()
    if direct is not None:
        return str(direct[0])

    if fallback_master_page is not None:
        candidates = conn.execute(
            f"SELECT slug, name FROM {table} WHERE master_page = ? ORDER BY id ASC",
            (fallback_master_page,),
        ).fetchall()
        if len(candidates) == 1:
            return str(candidates[0][0])
        if fallback_name_prefix and candidates:
            prefix_low = fallback_name_prefix.lower()
            for slug_val, name_val in candidates:
                if str(name_val).lower().startswith(prefix_low):
                    return str(slug_val)

    raise ValueError(
        f"Target slug {preferred_slug!r} not found in table {table!r} "
        f"(fallback_master_page={fallback_master_page})"
    )


def count_staging_discovered_leaks(staging_dir: Path = STAGING_DIR) -> dict[str, int]:
    """Read Stage 2 discovered_issues_*.json counts for audit reporting."""
    counts: dict[str, int] = {}
    for filename in ("discovered_issues_core.json", "discovered_issues_world.json"):
        path = staging_dir / filename
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            counts[filename] = len(data) if isinstance(data, list) else 0
        else:
            counts[filename] = 0
    return counts


def apply_all_rectifications(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    """Validate and idempotently load all PF-ISS-XXX issues and rectifications into SQLite."""
    if not db_path.exists():
        raise FileNotFoundError(f"SQLite database not found at {db_path}")

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        # Pre-validate every spec before mutating the database
        resolved_specs: list[tuple[IssueSpec, str | None, list[tuple[RectificationSpec, str]]]] = []
        for spec in ISSUES_CATALOG:
            if spec.category not in ALLOWED_CATEGORIES:
                raise ValueError(f"{spec.issue_code}: invalid category {spec.category!r}")
            if spec.severity not in ALLOWED_SEVERITIES:
                raise ValueError(f"{spec.issue_code}: invalid severity {spec.severity!r}")
            if spec.status not in ALLOWED_STATUSES:
                raise ValueError(f"{spec.issue_code}: invalid status {spec.status!r}")

            verify_verbatim_quote(
                conn,
                spec.primary_master_page,
                spec.raw_quote_primary,
                spec.issue_code,
                "primary",
            )
            if spec.secondary_master_page is not None:
                if not spec.raw_quote_secondary:
                    raise ValueError(f"{spec.issue_code}: secondary_master_page set without raw_quote_secondary")
                verify_verbatim_quote(
                    conn,
                    spec.secondary_master_page,
                    spec.raw_quote_secondary,
                    spec.issue_code,
                    "secondary",
                )

            resolved_affected_slug = spec.affected_entity_slug
            if (
                spec.affected_entity_type
                and spec.affected_entity_slug
                and spec.affected_entity_type in ALLOWED_TARGET_TABLES
            ):
                fallback_mp = (
                    spec.rectifications[0].fallback_master_page
                    if spec.rectifications
                    else spec.primary_master_page
                )
                resolved_affected_slug = resolve_entity_slug(
                    conn,
                    spec.affected_entity_type,
                    spec.affected_entity_slug,
                    fallback_master_page=fallback_mp,
                )

            resolved_rects: list[tuple[RectificationSpec, str]] = []
            for rspec in spec.rectifications:
                if rspec.patch_mode not in ALLOWED_PATCH_MODES:
                    raise ValueError(f"{spec.issue_code}/{rspec.slug}: invalid patch_mode {rspec.patch_mode!r}")
                target_slug = resolve_entity_slug(
                    conn,
                    rspec.target_table,
                    rspec.target_slug,
                    fallback_master_page=rspec.fallback_master_page,
                    fallback_name_prefix=rspec.fallback_name_prefix,
                )
                resolved_rects.append((rspec, target_slug))

            resolved_specs.append((spec, resolved_affected_slug, resolved_rects))

        issues_loaded = 0
        rectifications_loaded = 0
        crossrefs_loaded = 0
        pages_quarantined = 0

        with conn:
            conn.execute(
                "DELETE FROM entity_crossrefs WHERE from_entity_type = 'rules_issues' OR to_entity_type = 'rules_issues';"
            )
            conn.execute("DELETE FROM rectifications;")
            conn.execute("DELETE FROM rules_issues;")

            for spec, affected_slug, resolved_rects in resolved_specs:
                cursor = conn.execute(
                    """
                    INSERT INTO rules_issues (
                        issue_code, title, category, severity, status,
                        affected_entity_type, affected_entity_slug,
                        primary_master_page, secondary_master_page,
                        raw_quote_primary, raw_quote_secondary,
                        analysis, recommended_ruling
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        spec.issue_code,
                        spec.title,
                        spec.category,
                        spec.severity,
                        spec.status,
                        spec.affected_entity_type,
                        affected_slug,
                        spec.primary_master_page,
                        spec.secondary_master_page,
                        spec.raw_quote_primary,
                        spec.raw_quote_secondary,
                        spec.analysis,
                        spec.recommended_ruling,
                    ),
                )
                issue_id = int(cursor.lastrowid)
                issues_loaded += 1

                for rspec, target_slug in resolved_rects:
                    conn.execute(
                        """
                        INSERT INTO rectifications (
                            slug, issue_id, target_table, target_slug,
                            patch_mode, rectified_patch_json, rationale,
                            effective_edition, is_active
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
                        """,
                        (
                            rspec.slug,
                            issue_id,
                            rspec.target_table,
                            target_slug,
                            rspec.patch_mode,
                            json.dumps(rspec.patch, ensure_ascii=False),
                            rspec.rationale,
                            rspec.effective_edition,
                        ),
                    )
                    rectifications_loaded += 1

                    if rspec.target_table != "book_pages":
                        rel_type = (
                            "contradicts"
                            if spec.category in ("combat_ar_action", "magic_ppe_saves", "stat_contradiction", "edition_drift")
                            else "references"
                        )
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO entity_crossrefs (
                                from_entity_type, from_entity_slug,
                                to_entity_type, to_entity_slug,
                                relation_type, evidence_master_page, note
                            ) VALUES ('rules_issues', ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                spec.issue_code,
                                rspec.target_table,
                                target_slug,
                                rel_type,
                                spec.primary_master_page,
                                spec.title,
                            ),
                        )
                        crossrefs_loaded += 1
                    else:
                        pages_quarantined += 1

        fk_errors = conn.execute("PRAGMA foreign_key_check;").fetchall()
        if fk_errors:
            raise RuntimeError(f"Foreign key violations after apply_rectifications: {fk_errors[:5]}")

        by_category = dict(
            conn.execute(
                "SELECT category, COUNT(*) FROM rules_issues GROUP BY category ORDER BY category"
            ).fetchall()
        )
        by_severity = dict(
            conn.execute(
                "SELECT severity, COUNT(*) FROM rules_issues GROUP BY severity ORDER BY severity"
            ).fetchall()
        )

        return {
            "db_path": str(db_path),
            "rules_issues_loaded": issues_loaded,
            "rectifications_loaded": rectifications_loaded,
            "issue_crossrefs_loaded": crossrefs_loaded,
            "book_pages_quarantined": pages_quarantined,
            "by_category": by_category,
            "by_severity": by_severity,
            "staging_discovered_leaks": count_staging_discovered_leaks(),
        }
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Populate verified Palladium Fantasy PF-ISS-XXX rules issues and rectifications."
    )
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    args = parser.parse_args()
    summary = apply_all_rectifications(db_path=args.db)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
