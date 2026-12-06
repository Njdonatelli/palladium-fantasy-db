**→ Verdict:** Audited all **23 Palladium Fantasy RPG sourcebooks (`B01`–`B23`, `4,426` master pages `M-0035`–`M-4460`)** plus **198 Stage 2 leak logs**, logging **32 zero-hallucination rules contradictions (`PF-ISS-001`–`PF-ISS-032`)** and **33 active rectifications** in `data/palladium_fantasy.db`.

---

## Plain-Language TLDR

**→ Takeaway:** Palladium Fantasy's 23 books span 1983–2017 printings that mix two incompatible rules editions (1st vs. 2nd Edition), copy-pasted sci-fi *Rifts* text, and a mis-scanned *Nightbane* table of contents inside *Mount Nimro* (`B16`).

**1 → RAW Mode** preserves the exact printed book text and numbers, warts and all, anchored to clickable `M-XXXX` pages.

**2 → Rectified Mode** overlays **33 non-destructive JSON patches** so 1st Edition NPCs get 2nd Edition S.D.C./P.P.E., conflicting spells and Armor Ratings follow one consistent ruling, and metric typos are fixed.

**3 → Megaverse Quarantine** flags **403 cross-system pages** (including `B16` `M-3068`–`M-3069` *Nightlands* scans and *Rifts* M.D.C. stat blocks) so pure fantasy campaigns can hide sci-fi bleed with one toggle.

```mermaid
flowchart TD
    SRC["23 Source PDFs (B01-B23 · M-0035..M-4460)"] --> ING["Verbatim SQLite Corpus (book_pages + 10 Entity Tables)"]
    ING --> AUD["Zero-Hallucination Rules Audit (32 PF-ISS-XXX Issues)"]
    AUD --> RAW["RAW Engine Mode (Unmodified Printed Text)"]
    AUD --> RECT["Rectified Engine Mode (33 Overlay Patches + raw_snapshot)"]
    AUD --> QUAR["Megaverse Quarantine (403 Flagged Pages · hide_leaks=1)"]
```

---

## Corpus & Severity Ledger

**→ Takeaway:** Every single issue in `rules_issues` is programmatically verified at load time as an exact character-level substring of `book_pages.raw_text`.

| Metric | Count |
| :--- | ---: |
| Audited Sourcebooks (`B01`–`B23`) | **23** |
| Master Pages Indexed (`M-0035`–`M-4460`) | **4,426** |
| Quarantined Megaverse / Anomaly Pages | **403** |
| Verified `PF-ISS-XXX` Contradictions | **32** |
| Active `rectifications` Overlays | **33** |

**Severity Breakdown**
- **Critical (`7`):** `PF-ISS-001`, `PF-ISS-002`, `PF-ISS-006`, `PF-ISS-011`, `PF-ISS-024`, `PF-ISS-025`, `PF-ISS-028`
- **High (`12`):** `PF-ISS-003`, `PF-ISS-004`, `PF-ISS-007`, `PF-ISS-008`, `PF-ISS-012`, `PF-ISS-013`, `PF-ISS-014`, `PF-ISS-017`, `PF-ISS-020`, `PF-ISS-021`, `PF-ISS-026`, `PF-ISS-030`
- **Medium (`12`):** `PF-ISS-005`, `PF-ISS-009`, `PF-ISS-010`, `PF-ISS-015`, `PF-ISS-016`, `PF-ISS-018`, `PF-ISS-019`, `PF-ISS-022`, `PF-ISS-023`, `PF-ISS-027`, `PF-ISS-029`, `PF-ISS-031`
- **Low (`1`):** `PF-ISS-032`

---

## 1. 1st vs. 2nd Edition Engine Drift (`PF-ISS-001`–`PF-ISS-005`)

**→ Takeaway:** Seven 1st Edition / 1e-Revised books (`B05`, `B07`, `B09`, `B10`, `B11`, `B12`, `B13`) lack personal S.D.C. and P.P.E. pools—and even the 2nd Edition Main Book (`B01` `M-0306`) left an unedited 1983 paragraph claiming living creatures have no S.D.C.

**PF-ISS-001 — 1st Ed Daily Spell Slots vs. 2nd Ed P.P.E. Pool (`critical` · `rectified`)**
- **Citations:** `B01` `M-0050` vs. `B05` `M-1215` · Target: `rules/how-magic-works-p-p-e-sources`
- **Verbatim Evidence:** `"A practitioner of magic draws on his P.P.E. to cast spells and perform magic."` (`M-0050`) vs. `"Number of spells per day: 6"` (`M-1215`).
- **Rectified Ruling:** Replace 1e daily spell caps on imported NPCs (`B05`, `B07`, `B09`–`B13`) with 2e O.C.C. base P.P.E. + per-level P.P.E. progression and standard per-spell P.P.E. costs.

**PF-ISS-002 — Unedited 1e Holdover in B01 Armor Chapter: 'S.D.C. Refers Only to Inanimate Objects' (`critical` · `rectified`)**
- **Citations:** `B01` `M-0079` vs. `B01` `M-0306` · Target: `rules/body-armor-armor-rating-a-r-superior-armor`
- **Verbatim Evidence:** `"deduct damage first from the physical S.D.C. of the body, and when that's reduced to zero, deduct damage from S.D.C. and hit points"` (`M-0079`) vs. `"S.D.C. points are identical to hit points except they refer to inanimate objects, not living creatures."` (`M-0306`).
- **Rectified Ruling:** Penetrating worn A.R. in 2e depletes the defender's personal physical S.D.C. before Hit Points; treat `M-0306`'s inanimate-only sentence as a 1983 1e reprint artifact.

**PF-ISS-003 — Old Ones Monk O.C.C. Rewrite (`high` · `rectified`)**
- **Citations:** `B06` `M-1285` vs. `B07` `M-1510` · Target: `occs/monk-scholar-o-c-c-b06`
- **Verbatim Evidence:** `"Permanent P.P.E. Base: 2D6 plus P.E. attribute number and ID4 per level of experience... A Monk Scholar is not a practitioner of magic and shuns the use of it."` (`M-1285`) vs. `"Magic Combat Bnd Evasive Combat."` (`M-1510`).
- **Rectified Ruling:** Split 1e Timiro Monks into `B01` Warrior Monk (`M-0109`) for martial artists and `B06` Monk Scholar (`M-1285`) with spiritual non-casting P.P.E. (`2D6 + P.E. + 1D4/lvl`).

**PF-ISS-004 — Changing / Dual O.C.C.s Prohibited in B01 vs. Detailed in B08 High Seas 2e (`high` · `rectified`)**
- **Citations:** `B01` `M-0058` vs. `B08` `M-1730` · Target: `rules/multiple-character-classes-changing-o-c-c`
- **Verbatim Evidence:** `"Multiple or split O.C.c.s are not an option at this point."` (`M-0058`) vs. `"can dlllw on bonuses acquired from both O.CC.s. However, the player only uses the higher of the IWO when a bonus is repeated."` (`M-1730`).
- **Rectified Ruling:** Permit O.C.C. switching under `B08` `M-1730` rules (freeze original class; use only the higher of overlapping skill/combat bonuses).

**PF-ISS-005 — 1e Monster Flat Hit Point Ranges vs. 2e Racial P.E. + Level + S.D.C. Scaling (`medium` · `rectified`)**
- **Citations:** `B03` `M-0805` vs. `B11` `M-2265` · Target: `creatures/giant-algor-frost-giant-b03`
- **Verbatim Evidence:** `"Hit Points: P.E.+I D6 per level of experience."` (`M-0805`) vs. `"A Typical Frost Giant Warrior ... Hit Points: 30 to 50"` (`M-2265`).
- **Rectified Ruling:** Add `B03` 2e species base S.D.C. (`60 + O.C.C./physical skill S.D.C.` for Algor Giants) to 1e encounter stat blocks.

---

## 2. Combat, Armor Rating (A.R.), & Action Economy (`PF-ISS-006`–`PF-ISS-010`)

**→ Takeaway:** Core `B01` combat pages disagree on whether rolling equal to A.R. hits armor, permanently penalize self-repaired armor, and print conflicting Long Bow rules two pages apart.

**PF-ISS-006 — Armor Rating Tie Boundary Contradiction (`critical` · `rectified`)**
- **Citations:** `B01` `M-0079` vs. `B01` `M-0306` · Target: `rules/combat-sequence-5-step-melee-resolution`
- **Verbatim Evidence:** `"Studded leather armor has an A.R. of 1 3 ... A roll of 5 - 1 3 would strike, unless parried, but would only inflict damage to the body armor"` (`M-0079`) vs. `"Die rolls under the AR. strike the protective armor, damaging ONLY the armor (not the character). AR. always wins ties."` (`M-0306`).
- **Rectified Ruling:** `1–4` misses; `5` through `A.R.` inclusive damages worn armor S.D.C. (or bounces off Natural A.R. for `0` damage per `M-0080`); `A.R. + 1` or higher penetrates to the wearer's personal S.D.C./H.P.

**PF-ISS-007 — Damaged Armor Penalty (`-4 A.R.`) Exceeds Self-Repair Recovery (`+2 A.R.`) (`high` · `rectified`)**
- **Citations:** `B01` `M-0307` vs. `B01` `M-0306` · Target: `items/chain-mail-full-b01`
- **Verbatim Evidence:** `"When armor is reduced to half its original S.D.C. the AR. is reduced by two points. When the armor is reduced to one third its original S.D.C. the A.R. is reduced by two more points."` (`M-0307`).
- **Rectified Ruling:** Field self-repair to full S.D.C. leaves a `-1 A.R.` field-patch penalty until professionally refitted (`M-0307`); restores canonical `A.R. 14` / `S.D.C. 44` on `chain-mail-full-b01`.

**PF-ISS-008 — Long Bow Exclusivity (`M-0095`) vs. Unrestricted Bow Firing (`M-0097`) (`high` · `rectified`)**
- **Citations:** `B01` `M-0095` vs. `B01` `M-0097` · Target: `skills/w-p-archery`
- **Verbatim Evidence:** `"The long bow is exclusive to the Long Bowman and Ranger O.c.c.s. Skilled archers who are not long bowmen can use the weapon but find it awkward, all bonuses to strike are at half"` (`M-0095`) vs. `"bows, can be thrown or fired by anybody without penalty at the typical effective range"` (`M-0097`).
- **Rectified Ruling:** Specific overrides general: non-Long-Bowman/non-Ranger archers fire Long Bows at normal H2H attack count and half strike bonus (`M-0095`); Long Bowmen use `M-0119` rate of fire.

**PF-ISS-009 — W.P. Paired Weapons Action Multiplication vs. Lost Automatic Parry (`medium` · `rectified`)**
- **Citations:** `B01` `M-0082` vs. `B01` `M-0096` · Target: `skills/w-p-paired-weapons`
- **Verbatim Evidence:** `"a twin, simultaneous strike with both weapons means losing the automatic parry"` (`M-0082`) vs. `"perform two actions for every one melee action/attack."` (`M-0096`).
- **Rectified Ruling:** Paired Weapons never doubles offensive attacks per round; each melee action grants either simultaneous strike + off-hand parry OR a single-roll twin strike that forfeits automatic parry until next action.

**PF-ISS-010 — Untrained 1-Attack Rule vs. Non-Combat Spellcaster Action Count (`medium` · `rectified`)**
- **Citations:** `B01` `M-0081` vs. `B01` `M-0083` · Target: `rules/no-hand-to-hand-combat-skill-rules`
- **Verbatim Evidence:** `"Characters without combat training only have one attack per melee round and have no automatic chance to parry"` (`M-0081`) vs. `"Hand to Hand: Basic Level 1 Starts with two attacks per melee round."` (`M-0083`).
- **Rectified Ruling:** Untrained characters get `1` physical action/melee (no auto-parry), while untrained spellcasters still cast at their magic rate when taking no physical weapon actions.

---

## 3. Magic, P.P.E. Costs, & Saving Throws (`PF-ISS-011`–`PF-ISS-016`)

**→ Takeaway:** *Mysteries of Magic* (`B23`) overhauls `B01`'s 2-spells-per-melee rule and Priest spell learning, while `B01` itself prints identical elemental/invocation spells with up to **10× P.P.E.** and **8-level** disparities.

**PF-ISS-011 — Spellcasting Speed: Fixed 2 Spells/Melee (`B01`) vs. Attack-Fraction Scaling (`B23`) (`critical` · `rectified`)**
- **Citations:** `B01` `M-0220` vs. `B23` `M-4417` · Target: `rules/magic-saving-throws-canceling-learning-spells`
- **Verbatim Evidence:** `"Two low level spells, levels 1 -8, can be cast per melee round ( 1 5 seconds)."` (`M-0220`) vs. `"First and Second Level spells can be completed quickly and take only about four seconds, and use up one melee attack to complete. Third through Eighth Level spells take 6-7 seconds to cast one spell and use up half the Wizard's attacks"` (`M-4417`).
- **Rectified Ruling:** Adopt `B23` `M-4417` in Rectified mode: Levels `1–2` = `1` melee action; Levels `3–8` = half of melee actions (max `2`/round); Levels `9–10` = `1` full melee; Levels `11–15` = `2` full melees.

**PF-ISS-012 — Priest Spellcasting: B23 'Cannot Learn New Spells' vs. B01 Priest Spell Strength (`high` · `rectified`)**
- **Citations:** `B01` `M-0103` vs. `B23` `M-4405` · Target: `occs/evangelist-priest-o-c-c-b23`
- **Verbatim Evidence:** `"Spell Strength: Starts at 12 and is + 1 at levels six and 12."` (`M-0103`) vs. `"A Priest is NOT a practitioner of magic. He does not understand how magic works, cannot learn new spells"` (`M-4405`).
- **Rectified Ruling:** Priests cast deity-granted spells via P.P.E. and `B01` Spell Strength (`12` base, `+1` at L6/L12) but cannot buy or transcribe arcane spells from guilds or scrolls.

**PF-ISS-013 — Cloud of Steam Triple-Tradition Level & P.P.E. Contradiction (`high` · `rectified`)**
- **Citations:** `B01` `M-0257` vs. `B01` `M-0272` (and `M-0274`) · Target: `spells/cloud-of-steam-elemental-fire`
- **Verbatim Evidence:** `"Cloud of Steam ... P.P.E.: Four"` (`M-0257`, Air Lvl 1) vs. `"Level Four: Fire Cloud of Steam ... P.P.E.: Ten Except for the higher P.P.E., this power is identical to the first level air warlock magic"` (`M-0272`).
- **Rectified Ruling:** Normalize Fire Cloud of Steam to **Level 2 / 6 P.P.E.** instead of Level 4 / 10 P.P.E.

**PF-ISS-014 — Call Lightning Dodge Contradiction (`high` · `rectified`)**
- **Citations:** `B01` `M-0234` vs. `B01` `M-0258` · Target: `spells/call-lightning-elemental-air`
- **Verbatim Evidence:** `"Saving Throw: None; it always hits unless one's opponent rolls a natural 20 or a modified 24 or higher to dodge! P.P.E.: Fifteen"` (`M-0234`, Wizard Lvl 6) vs. `"Range: 1 50 feet (46.7 m) +50 feet ( 1 5.25 m) per level ... Saving Throw: None P.P.E.: Ten"` (`M-0258`, Air Lvl 3).
- **Rectified Ruling:** Apply the `M-0234` dodge threshold (`natural 20` or `modified 24+` if aware) to Air Call Lightning and fix `46.7 m` -> `45.7 m`.

**PF-ISS-015 — Calm Storms 10× P.P.E. & 8-Level Disparity (`medium` · `rectified`)**
- **Citations:** `B01` `M-0248` vs. `B01` `M-0259` · Target: `spells/calm-storms-invocation`
- **Verbatim Evidence:** `"Calm Storms ... P.P.E.: Two Hundred"` (`M-0248`, Wizard Lvl 12) vs. `"Calm Storms ... P.P.E.: Twenty"` (`M-0259`, Air Lvl 4).
- **Rectified Ruling:** Lower Wizard Calm Storms invocation cost to **80 P.P.E.** (retaining `200 P.P.E.` for permanent weather-clearing rituals).

**PF-ISS-016 — Water to Wine Level 9 / 40 P.P.E. vs. Level 1 / 5 P.P.E. (`medium` · `rectified`)**
- **Citations:** `B01` `M-0245` vs. `B01` `M-0275` · Target: `spells/water-to-wine-invocation`
- **Verbatim Evidence:** `"Water to Wine ... P.P.E.: Forty"` (`M-0245`, Wizard Lvl 9) vs. `"Water to Wine ... P.P.E.: Five"` (`M-0275`, Water Lvl 1).
- **Rectified Ruling:** Rebalance Wizard Water to Wine to **Level 4 / 15 P.P.E.** and clear its false page-level Rifts flag from adjacent *Mystic Portal*.

---

## 4. Skill % Caps & Attribute Breakpoints (`PF-ISS-017`–`PF-ISS-019`)

**→ Takeaway:** The global **98% skill cap** collides with `98%` base Native Tongue + I.Q. bonuses and `100%` 1e NPC sheets, while `P.S. 16` splits damage bonus (`16+`) from `20×` carry capacity (`17+`).

**PF-ISS-017 — 98% Maximum Skill Cap vs. Native Tongue Overflow & 1e 100% Skills (`high` · `rectified`)**
- **Citations:** `B01` `M-0058` vs. `B05` `M-1215` · Target: `skills/language`
- **Verbatim Evidence:** `"Maximum skill level is limited to 98%, because there is always a margin for error"` (`M-0058`) vs. `"Speak Southern, Eastern, & Goblin 100%"` (`M-1215`).
- **Rectified Ruling:** Hard-cap all effective skill percentages (including Native Tongue `98%` + I.Q. bonus and 1e `100%` skills) at **98%** (`99–00` always fails).

**PF-ISS-018 — Secondary Skills Category Restriction Ambiguity (`medium` · `rectified`)**
- **Citations:** `B01` `M-0058` vs. `B01` `M-0173` · Target: `rules/skills-skill-selection-skill-bonuses`
- **Verbatim Evidence:** `"select four secondary skills from the previous list at level one ... skills are limited (any, only, none)"` (`M-0173`).
- **Rectified Ruling:** Secondary Skills receive I.Q. one-time bonus only (never parenthetical O.C.C. bonuses) and must still obey the O.C.C.'s category limits.

**PF-ISS-019 — Exceptional P.S. Breakpoint Split: Damage at `16+` vs. `20×` Carry at `17+` (`medium` · `rectified`)**
- **Citations:** `B01` `M-0052` vs. `B01` `M-0053` · Target: `rules/physical-strength-carrying-throwing-objects`
- **Verbatim Evidence:** `"Nonnal characters, with a P.S. of 3 to 16, can carry 10 times their P.S. in pounds ... Strong characters, with a P.S. of 17 or higher, can carry 20 times their P.S. in pounds."` (`M-0053`).
- **Rectified Ruling:** Enforce exact three-tier carry math (`P.S. 3–16 = 10×`, mortal `P.S. 17+ = 20×`, supernatural `P.S. 18+ = 50×`), avoiding off-by-one `20×` carry at `P.S. 16`.

---

## 5. Race & O.C.C. Eligibility Drift (`PF-ISS-020`–`PF-ISS-023`)

**→ Takeaway:** Racial magic bans, Imperial academies, persecution lore, and Minotaur demographics shift markedly between `B01`/`B03` and regional World Books (`B06`, `B12`, `B15`, `B22`).

**PF-ISS-020 — Dwarf Anti-Magic Ban vs. 'Magic Weapons' Favorite Weapons (`high` · `rectified`)**
- **Citations:** `B01` `M-0329` vs. `B01` `M-0330` · Target: `races/dwarf`
- **Verbatim Evidence:** `"O.C.C.s Available to Dwarves: Any O.c.c. except magic."` (`M-0329`) vs. `"Favorite Weapons: ... magic weapons."` (`M-0330`).
- **Rectified Ruling:** Dwarves are barred from Men of Magic O.C.C.s and shun soul-drinking Rune Weapons, but wield non-Rune alchemical/holy weapons; populates verbatim `M-0329` H.P./S.D.C./P.P.E.

**PF-ISS-021 — Wolfen Rare Tribal Magic (`B01`) vs. State Shadowfall Arcane Academy (`B22`) (`high` · `rectified`)**
- **Citations:** `B01` `M-0347` vs. `B22` `M-4242` · Target: `races/wolfen`
- **Verbatim Evidence:** `"even less occasional practitioner of magic."` (`M-0347`) vs. `"ShadowfaJl has a unified school of arcane study. where students may learn the ways of becoming a Wizard, Warlock.. or Diabolist."` (`M-4242`).
- **Rectified Ruling:** Permit full Arcane/Psionic O.C.C.s for Wolfen (with 6-year Imperial service for Shadowfall graduates) and populate verbatim `M-0347` stats.

**PF-ISS-022 — Changeling Benign Playability (`B01`) vs. Sight-On-Kill Genocide (`B12`) (`medium` · `rectified`)**
- **Citations:** `B01` `M-0345` vs. `B12` `M-2315` · Target: `races/changeling`
- **Verbatim Evidence:** `"Playing a changeling is not much different than playing a human"` (`M-0345`) vs. `"hated. feared and frequently slain on sight by virtually all of the monal races"` (`M-2315`).
- **Rectified Ruling:** Seamless social play holds only while disguised (`M-0345`); exposure triggers `B12` persecution; restores verbatim `M-0345` H.P./S.D.C./P.P.E.

**PF-ISS-023 — Minotaur R.C.C. Reprints & Stat Drift Across `B03`, `B06`, and `B15` (`medium` · `rectified`)**
- **Citations:** `B06` `M-1281` vs. `B15` `M-2895` · Target: `races/minotaur-r-c-c-b06`
- **Verbatim Evidence:** `"93% of all Minotaurs are fighters"` (`M-1281`) vs. `"Almost always (94% of the lime) a Minotaur will select a man at anns O.C.C."` (`M-2895`).
- **Rectified Ruling:** Consolidate `2D4x10` S.D.C., `Natural A.R. 12`, `Horror Factor 14`, and `B15`'s explicit `94%` martial / `6%` caster breakdown.

---

## 6. Megaverse & Sci-Fi Leakage (`PF-ISS-024`–`PF-ISS-027`)

**→ Takeaway:** Unedited *Rifts* / modern boilerplate leaks hover cycles, laser rifles, `W.P. Modem Weapons`, refrigeration, Splugorth employers, canned vegetables, and **contradictory 100:1 vs. 1:1 M.D.C. conversion rules** into Palladium Fantasy books.

**PF-ISS-024 — Rifts / Modern Sci-Fi Boilerplate in B01 Core Skills & Clergy (`critical` · `quarantined`)**
- **Citations:** `B01` `M-0086` & `B01` `M-0102` · Target: `rules/skill-modifiers-alien-technology-penalty-40`
- **Verbatim Evidence:** `"ultra-modem items like an automobile, hover cycle, computer, laser rifle, etc."` (`M-0086`) and `"in a mega-damage world, M.D.C. is restored to half"` (`M-0102`).
- **Rectified Ruling:** Quarantine `skill-modifiers-alien-technology-penalty-40` under `hide_leaks=1` and scope the `-40%` unfamiliar device penalty strictly to ancient/alchemical mechanisms.

**PF-ISS-025 — Contradictory M.D.C.-to-S.D.C. Conversion Formulas: `100:1` (`B03`) vs. `1:1` (`B18`) (`critical` · `rectified`)**
- **Citations:** `B03` `M-0807` vs. `B18` `M-3529` · Target: `creatures/giant-cyclops-lords-of-lightning-b03`
- **Verbatim Evidence:** `"every 100 S.D.C. equals one M.D.C."` (`M-0807`) vs. `"just change M.D./M.D.C. to S.D.C."` (`M-3529`).
- **Rectified Ruling:** Never multiply creature S.D.C. by `100` in fantasy play (`Cyclops = 50 + O.C.C./skill S.D.C.`); convert imported Megaverse spell damage dice `1:1` (`1D6 M.D.` -> `1D6 S.D.C.`).

**PF-ISS-026 — Rifts Vibro-Blades & Splugorth in B03 Bestiary + TMNT/Mechanoids in B09 (`high` · `quarantined`)**
- **Citations:** `B03` `M-0763` & `B09` `M-1963` · Target: `creatures/dragon-wolf-b03`
- **Verbatim Evidence:** `"vibro-blades and laser weapons. None are currently known to exist on Rifts Earth. They are most likely to find the Splugorth to be attractive employers."` (`M-0763`).
- **Rectified Ruling:** Quarantine Rifts/Splugorth conversion text on `dragon-wolf-b03` when `hide_leaks=1` is enabled.

**PF-ISS-027 — Tin-Canned Food Anachronism & Column-Shifted Gold Price on B01 M-0310 (`medium` · `quarantined`)**
- **Citations:** `B01` `M-0310` vs. `B01` `M-0097` · Target: `items/canned-vegetables-b01`
- **Verbatim Evidence:** `"Salted fish 6 gold Canned vegetables 3 gold Canned fruit 4 gold"` (`M-0310`).
- **Rectified Ruling:** Rectify `canned-vegetables-b01` to **Jarred / Pickled Vegetables** at **3 gold** (fixing the column-shifted `6 gold` ETL value) and flag `megaverse_leak_flag=1`.

---

## 7. Source PDF Anomalies & B16 Mount Nimro (`PF-ISS-028`–`PF-ISS-029`)

**→ Takeaway:** Source PDF pages 5–6 of *Mount Nimro* (`B16` `M-3068`–`M-3069`) are mis-scanned *Nightbane: Survival in the Nightlands* TOC pages, while 57 genuine interior pages spell the volcano **Mount Nimrod**.

**PF-ISS-028 — B16 Source Pages 5–6 Contain Mis-Scanned *Nightbane: Nightlands* TOC (`critical` · `quarantined`)**
- **Citations:** `B16` `M-3068` & `B16` `M-3069` · Target: `book_pages/M-3069`
- **Verbatim Evidence:** `"Survival in the Nightlands ... The Nightlands Before the Ba'al"` (`M-3068`) and `"Atlantis Foundation: Richard Henessy 104"` (`M-3069`).
- **Rectified Ruling:** Set `megaverse_leak_flag=1` on `M-3069` (joining `M-3068`) and exclude `B16` source PDF pages 5–6 from entity extraction.

**PF-ISS-029 — B16 Toponym Split: 'Mount Nimro' (Cover/Title) vs. 'Mount Nimrod' (57 Interior Pages) (`medium` · `rectified`)**
- **Citations:** `B16` `M-3067` vs. `B16` `M-3143` · Target: `locations/mount-nimrod-b16`
- **Verbatim Evidence:** `"Mount Nimro™ — Kingdom of Giants"` (`M-3067`) vs. `"Mount Nimrod is the oldest existing volcano in the known world."` (`M-3143`).
- **Rectified Ruling:** Standardize canonical display name to **Mount Nimro** while preserving interior **Mount Nimrod** searchability.

---

## 8. Stat & Table Contradictions (`PF-ISS-030`–`PF-ISS-032`)

**→ Takeaway:** Core `B01` tables print 10×–50× metric decimal errors (`30 ft = .19 m`, `300 ft = 9.41 m`, `80 ft = 2.44 m`, `20 ft = 9 m`) and cross-elemental spell surcharges.

**PF-ISS-030 — B01 Projectile & Spell Metric Conversion Typos (`high` · `rectified`)**
- **Citations:** `B01` `M-0097` & `B01` `M-0271` · Targets: `skills/w-p-targeting-missile-weapons`, `spells/extinguish-fire-elemental-fire`
- **Verbatim Evidence:** `"Blow-gun: 30 ft ( . 1 9 m)"`, `"Javelin: 300 ft (9.4 1 m)"`, `"Sling or Slingshot: 80 ft (2.44 m)"` (`M-0097`) and `"Affects a 20 foot (9 m) radius"` (`M-0271`).
- **Rectified Ruling:** Treat English feet as authoritative (`30 ft = 9.1 m`, `300 ft = 91.4 m`, `80 ft = 24.4 m`, `20 ft = 6.1 m`).

**PF-ISS-031 — Wall of Ice & Snow Storm Cross-Elemental `+10 P.P.E.` / `+1 Level` Tax (`medium` · `rectified`)**
- **Citations:** `B01` `M-0273` vs. `B01` `M-0277` · Target: `spells/wall-of-ice-elemental-fire`
- **Verbatim Evidence:** `"Wall of Ice ... P.P.E.: Thirty"` (`M-0273`, Fire Lvl 5) vs. `"Wall of Ice ... P.P.E.: Twenty"` (`M-0277`, Water Lvl 4).
- **Rectified Ruling:** Retain and explicitly annotate the `+10 P.P.E.` / `+1 Level` opposing-element surcharge on Fire Warlock ice spells.

**PF-ISS-032 — Dowsing Earth (`100 ft/lvl`, `90%`) vs. Water (`200 ft/lvl`, `98%`) Specialization (`low` · `documented_raw`)**
- **Citations:** `B01` `M-0263` vs. `B01` `M-0275` · Target: `spells/dowsing-elemental-earth`
- **Verbatim Evidence:** `"sensing range is 1 00 feet (30.5 m) per level ... 90% efficiency."` (`M-0263`) vs. `"sensing range is 200 feet (61 m) per level ... 98% efficiency."` (`M-0275`).
- **Rectified Ruling:** Preserve both as intentional elemental specialization (`note_only` cross-reference).
