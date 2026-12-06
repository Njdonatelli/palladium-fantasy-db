# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

React 19 + TypeScript + Vite (specified by project coordinator brief for `web/`, served statically from `web/dist/` by the local Node.js `127.0.0.1:4173` API server).

## Users

- **Primary user (inferred from brief):** Tabletop RPG Game Masters (GMs), players, and Palladium Fantasy rules archivists running or prepping sessions across 1st Edition and 2nd Edition sourcebooks.
- **Usage situation (inferred from brief):** Live tabletop/VTT lookup during active sessions, character generation, encounter prep, and rules-contradiction auditing across 23 compiled Palladium Fantasy sourcebooks (4,426 master pages).
- **Primary jobs:**
  - Find any O.C.C., R.C.C., monster, spell, psionic power, skill, item, deity, location, or core mechanic in under 5 seconds via global search or faceted tables.
  - Switch cleanly between 2nd Edition, 1st Edition, and All editions without mixing incompatible stat blocks.
  - Inspect exact verbatim sourcebook text (`M-XXXX` Master Compendium page citations) and audit or toggle structured RAW vs. Rectified rules patches.
  - Roll Palladium 3D6 characters with authentic exceptional-attribute bonuses and compute exact Skill % progression with RAW vs. Rectified caps.

## Product Purpose

Provide a fast, zero-hallucination, locally hosted 5e.tools-caliber compendium and rules-audit workbench dedicated exclusively to **Palladium Fantasy RPG** (23 sourcebooks, 4,426 pages, 3,801 TOC entries), grounded in verbatim PDF citations (`M-XXXX`) with Megaverse/Rifts leakage quarantined and edition contradictions explicitly tracked and patchable.

## Positioning

Unlike generic SRD wikis or 5e red-parchment clones, every entity and rule in the Palladium Fantasy Compendium is traceable to an exact Master Compendium page (`M-XXXX`), supports a live **RAW vs. Rectified** rules-overlay engine that shows field-level diffs against verbatim sourcebook quotes, and actively quarantines Rifts/M.D.C./Megaverse leakage out of Palladium Fantasy play.

## Operating Context

- Runs locally against `http://127.0.0.1:4173/api/v1/*` backed by SQLite + FTS5 (`data/palladium_fantasy.db`).
- Used at both desktop monitors (1440×900+ split-pane table + inspector during prep/GMing) and narrow mobile screens (390×844 phone lookup at the gaming table).
- Frequent workflows: `Ctrl+K` omnibar jump, clicking `M-XXXX` badges to verify exact printed phrasing, toggling `2e / 1e / All` and `RAW / Rectified`, rolling 3D6 attributes, and auditing `PF-ISS-XXX` rules issues.

## Capabilities and Constraints

- **12 dedicated views:** Dashboard, O.C.C.s, R.C.C.s, Bestiary, Spells, Psionics, Skills, Items, Deities, Gazetteer, Core Rules + Calculators, Rules Issues & Rectification Console.
- **Global controls:** Omnibar (`Ctrl+K`), Edition Switcher (`2e` / `1e` / `All`), Engine Toggle (`RAW` / `Rectified`), Megaverse Quarantine filter, Clickable `M-XXXX` Verbatim Page Drawer.
- **Interactive tools:** Palladium 3D6 Attribute Roller (with natural 16–18 exceptional `+1D6` bonus roll and full Palladium 2e attribute bonus table) and Palladium Skill % Calculator (Base + Per-Level × (Level−1) + O.C.C. + I.Q. bonuses, RAW vs. Rectified 98% cap, d100 roll test).
- **Zero-hallucination rule:** Never fabricate stats, quotes, or rules. Render `null`/missing database fields explicitly as `—` (unrecorded in source) rather than guessing values.
- **Offline-first local deployment:** Self-hosted fonts and zero runtime external CDN dependencies.

## Brand Commitments

- **Aesthetic mandate (explicitly specified in brief):** Archival Codex / Cartographer's Workbench (Surface Mode: **Operate + Read**). Explicitly refuses generic Tailwind blue/indigo SaaS styling and 5e red-parchment clones.
- **Terminology:** Preserve authentic Palladium Fantasy abbreviations (`O.C.C.`, `R.C.C.`, `I.Q.`, `M.E.`, `M.A.`, `P.S.`, `P.P.`, `P.E.`, `P.B.`, `Spd`, `H.P.`, `S.D.C.`, `A.R.`, `P.P.E.`, `I.S.P.`, `M.D.C.`, `M-XXXX`, `PF-ISS-XXX`).

## Evidence on Hand

- 23 source PDFs (`B01`–`B23`) compiled into `Palladium_Fantasy_RPG_Master_Compendium.pdf` (4,460 total master pages; 4,426 indexed pages + dividers; 3,801 TOC entries).
- Live SQLite database (`data/palladium_fantasy.db`) populated by ETL workers and exposed via `server/http_server.ts` on `127.0.0.1:4173`.
- No custom book artwork or creature illustrations are bundled; visual richness comes from cartographic typography, tabular ledgers, archival hairline geometry, and authentic structured stat blocks.

## Product Principles

1. **Citation Before Paraphrase:** Every stat block, rule, and rectification links directly to its verbatim `M-XXXX` page in one click.
2. **Operational Speed Over Ornament:** Dense tables, split-pane inspection, keyboard shortcuts, and instant filtering serve tabletop play without decorative friction.
3. **Transparent Rules Provenance:** Switching between `RAW` and `Rectified` clearly distinguishes original printed text from structured community/auditor patches.
4. **Honest Gaps:** Unknown or missing fields remain visibly unrecorded (`—`) rather than smoothed over with invented data.
5. **Dual-Device Ergonomics:** Full split-pane workbench on desktop; clean drawer-based single-column ledger on 390px mobile without horizontal overflow.

## Accessibility & Inclusion

- Minimum WCAG 2.2 AA contrast (≥4.5:1 body/secondary text, ≥3:1 large text and UI controls).
- Full keyboard navigation across navigation rail, data tables, `Ctrl+K` omnibar, and slide-over page drawer (`Escape` closes overlays, visible focus rings throughout).
- Tabular numerals (`font-variant-numeric: tabular-nums`) on all stat blocks, page indices, and calculators for rapid scanning.
