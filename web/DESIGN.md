# Design System — Archival Codex / Cartographer's Workbench

## Surface Mode & Physical Scene

- **Mode:** **Operate + Read**
- **Physical scene:** A Game Master and rules archivist working at a sunlit oak drafting table, consulting bound Palladium Fantasy world-books beside hand-inked coastal charts and brass calipers during an active session.
- **Why light cool-linen ground:** Long tabletop reference sessions and dense tabular stat blocks read fastest on daylight-balanced archival rag paper (`#F4F5F2`) paired with iron-gall charcoal ink (`#1A201E`) and maritime Prussian teal-ink (`#155E63`). It deliberately rejects both warm-yellow 5e red-parchment nostalgia and dark-mode neon-indigo SaaS templates.

## Color Strategy — Restrained Archival Ink

| Token | Hex | Role | Contrast Notes |
|---|---|---|---|
| `--bg-canvas` | `#F4F5F2` | Primary workspace ground (archival rag paper) | Base surface |
| `--bg-rail` | `#EAECE6` | Navigation rail, top workbench bar, table headers | Tinted secondary neutral |
| `--bg-folio` | `#FFFFFF` | Elevated specimen sheet, detail inspector, inputs, drawers | Crisp reading plate |
| `--bg-hover` | `#E2E6DE` | Interactive row hover & subtle control fill | Quiet state shift |
| `--bg-selected` | `#DFECEC` | Selected table row & active nav plate | Tinted from Prussian accent |
| `--ink-primary` | `#1A201E` | Headings, stat values, primary prose | 15.2:1 on `#F4F5F2` |
| `--ink-secondary` | `#444F4B` | Subheadings, secondary metadata, prose captions | 7.6:1 on `#F4F5F2` |
| `--ink-muted` | `#5B6762` | Column headers, subtle metadata, placeholders | 5.2:1 on `#F4F5F2` |
| `--border-hairline` | `#D2D7CE` | Table rules, folio edges, divider strokes | Archival 1px rule |
| `--border-strong` | `#B0B8AA` | Input borders, interactive control edges, focus framing | Clear affordance |
| `--accent-prussian` | `#155E63` | Primary action, active selection, `M-XXXX` citations, links | 7.1:1 on `#FFFFFF` |
| `--accent-prussian-hover` | `#0E464A` | Hover/active primary button & citation hover | 9.8:1 on `#FFFFFF` |
| `--accent-prussian-tint` | `#E8F3F3` | Citation chip background, RAW badge tint | Border `#B2D3D5` |
| `--status-rectified` | `#8C4F0E` | Rectified mode indicator, patched field highlight | 6.1:1 on `#FDF6EC` |
| `--status-rectified-tint` | `#FDF6EC` | Rectified diff surface & badge fill | Border `#E2C194` |
| `--status-quarantine` | `#992626` | Megaverse leak quarantine, critical issue badge, errors | 6.8:1 on `#FBEFEF` |
| `--status-quarantine-tint` | `#FBEFEF` | Quarantine warning plate & error banner fill | Border `#E4B6B6` |
| `--status-verified` | `#1D6644` | Verified / clean status, passing roll indicator | 6.3:1 on `#ECF7F1` |
| `--status-verified-tint` | `#ECF7F1` | Verified pill fill | Border `#B3DBC6` |

## Typography

Self-hosted via `@fontsource` (zero runtime CDN dependency):

- **UI & Long-Form Body (`--font-sans`):** `Source Sans 3`, system-ui, sans-serif. Carries all UI controls, navigation, table rows, filters, and long-form reading copy (`65–75ch` measure for prose).
- **Codex Specimen Headings (`--font-display`):** `Bitter`, Georgia, serif. Reserved exclusively for page titles (`h1`), entity specimen titles (`h2`), and book folio headings—never used on buttons, table labels, or compact UI controls.
- **Data & Citations (`--font-mono`):** `JetBrains Mono`, ui-monospace, monospace. Used strictly for `M-XXXX` master page IDs, `PF-ISS-XXX` issue codes, book codes (`B01`–`B23`), dice notation (`3D6`, `1D100`), stat figures, and JSON patch diffs.

### Fixed Rem Type Scale (Operate + Read — no fluid `clamp`)

| Role | Size | Weight | Line Height | Tracking |
|---|---|---|---|---|
| Page Title (`h1`) | `1.5rem` (24px) | 600 | 1.25 | `-0.015em` |
| Specimen Title (`h2`) | `1.25rem` (20px) | 600 | 1.3 | `-0.01em` |
| Section Heading (`h3`) | `1rem` (16px) | 600 | 1.35 | `0` |
| Body / Prose | `0.9375rem` (15px) | 400 | 1.55 | `0` |
| Table / Control Text | `0.875rem` (14px) | 400–500 | 1.4 | `0` |
| Metadata / Badge | `0.75rem` (12px) | 600 | 1.3 | `0.02em` |

## Layout & Spatial Rhythm

- **App Shell (Desktop ≥1024px):**
  - Left Navigation Rail: fixed `236px` width (`--bg-rail`, right hairline `--border-hairline`), sticky with independent scroll.
  - Top Workbench Bar: `54px` height (`--bg-folio` / `--bg-rail` border bottom), housing Omnibar trigger (`Ctrl+K`), Edition Switcher (`2e | 1e | All`), Engine Toggle (`RAW | Rectified`), and Megaverse Quarantine toggle.
  - Main Workspace: Split-pane Master-Detail (`minmax(360px, 46%)` filterable table + `1fr` scrollable specimen folio) on all 9 compendium list views; structured multi-panel workbench on Dashboard, Core Rules + Calculators, and Rules Issues Console.
- **Responsive Mobile (`390×844`):**
  - Navigation rail collapses into a slide-over drawer triggered from the top bar.
  - Top controls wrap into a compact two-row workbench strip with zero horizontal overflow (`overflow-x: hidden` never hides data—controls wrap cleanly).
  - Master-Detail switches to full-width list view; selecting an entity opens a clean back-navigable detail sheet.
- **Verbatim Page Drawer:** Fixed right slide-over (`min(560px, 100vw)`) escaping all scroll containers (`position: fixed; z-index: 60`), keeping entity context visible on desktop.

## Component Vocabulary & Craft Guardrails

- **No kickers/eyebrows above headings.** Every heading carries its own weight; metadata sits inline beside or below it.
- **No left accent bars on rounded containers.** Status and rectification callouts use full `1px` borders, subtle tinted surfaces, and leading icons/badges.
- **No nested cards or identical icon-heading-text metric grids.** Information uses hairline archival ledgers, compact stat strips with `tabular-nums`, and clean key-value definition grids.
- **Icons:** `lucide-react` exclusively (`strokeWidth={1.75}`), zero emoji or Unicode icons.
- **States:** Every interactive view ships with skeleton loaders (not center spinners), informative empty states with reset actions, actionable error states with retry, and full hover/focus-visible/active/disabled styling.
- **Browser surfaces:** Custom `::selection` (`#CDE4E5` / `#1A201E`), `caret-color: #155E63`, accessible `2px solid #155E63` focus rings with `2px` offset, `text-underline-offset: 3px`, and subtle archival scrollbars.
- **Motion:** Functional state transitions only (`150ms–220ms` `cubic-bezier(0.22, 1, 0.36, 1)`), respecting `prefers-reduced-motion: reduce`.
