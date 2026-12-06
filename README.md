# Palladium Fantasy Compendium Database & Reference Workbench

A 5e.tools-style reference workbench and normalized SQLite database for the **Palladium Fantasy RPG** universe (1st & 2nd Edition across 23 books), featuring an explicit **RAW As-Written** vs **Rectified Engine** mode for 32 documented rules inconsistencies.

- **Live Web App (GitHub Pages):** https://njdonatelli.github.io/palladium-fantasy-db/
- **Corpus:** 23 Palladium Fantasy books (`B01`–`B23`), **2,324** structured entities (`O.C.C.s`, `R.C.C.s`, `Bestiary`, `Spells`, `Psionics`, `Skills`, `Items`, `Deities`, `Gazetteer`, `Core Rules`), **32** verbatim-cited `PF-ISS-XXX` rules issues, and **33** active rectifications.
- **Universe Isolation:** Strictly Palladium Fantasy; Rifts / M.D.C. / Megaverse cross-references are quarantined (`megaverse_leak_flag = 1`).

## Public Web vs Local Full-Text Mode

- **GitHub Pages (Static):** Serves the complete structured reference database (`web/public/data/`), `Ctrl+K` omnibar search, `2e`/`1e`/`All` edition switcher, `RAW` vs `Rectified` toggle, 3D6 Attribute Roller, Skill % Calculator, and `M-XXXX` citation metadata. Full verbatim book-page OCR text (`data/palladium_fantasy.db`) is omitted from the public repo to respect Palladium Books copyright.
- **Local Full-Text Server:** Run `npm start` (Node 22+ / 26+ with built-in `node:sqlite` + `FTS5`) and open `http://127.0.0.1:4173` for full 4,426-page verbatim `M-XXXX` page reading.
