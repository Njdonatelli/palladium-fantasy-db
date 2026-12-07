"""Unit tests for palladium_lexicon, publishing_normalizer v2, lexical restoration,
and visual-page classification."""

from __future__ import annotations

import importlib
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "etl"))

import palladium_lexicon as lex  # noqa: E402
import publishing_normalizer as pn  # noqa: E402

mod_recover = importlib.import_module("06_recover_recitation_pages")
mod_visual = importlib.import_module("07_scan_visual_pages")
mod_lexical = importlib.import_module("08_lexical_audit_and_remediate")


class TestLexicalAndVisual(unittest.TestCase):
    def test_palladium_lexicon_distinguishes_canon_from_ocr_garble(self) -> None:
        for term in ("Wolfen", "Deevils", "Bizantium", "Timiro", "Baalgor", "non-Wolfen", "Wolfen's", "tezcat-style", "bipennis"):
            self.assertTrue(lex.is_canon_term(term), f"Expected canon term: {term}")
        for bad in ("infonnation", "calapulls", "absemminded", "KoboIds", "WtsterD", "expenence"):
            self.assertFalse(lex.is_canon_term(bad), f"OCR error must NOT be in canon lexicon: {bad}")

    def test_publishing_normalizer_v2_fixes_wave3_defects(self) -> None:
        self.assertEqual(
            pn.normalize_publishing_text("spoken lan- 196 guages and de- 73 ciding"),
            "spoken languages and deciding",
        )
        self.assertEqual(
            pn.normalize_publishing_text("selects repre· sentatives to the AIgor Mountains."),
            "selects representatives to the Algor Mountains.",
        )
        self.assertEqual(
            pn.normalize_publishing_text("© 1982 KEVIN SIEMBIEDA Blue-black scales."),
            "Blue-black scales.",
        )
        self.assertEqual(
            pn.normalize_publishing_text(
                "20411.10 damage to the fronl seclion of lIlO'Vessel. Two calapulls and founeen arbalests."
            ),
            "2D4x10 damage to the front section of the vessel. Two catapults and fourteen arbalests.",
        )
        self.assertEqual(
            pn.normalize_publishing_text("WtsterD Empire Coloma", field_kind="name"),
            "Western Empire Colonies",
        )
        self.assertEqual(
            pn.normalize_publishing_text("Algor Mountain Collective (KoboIds)", field_kind="name"),
            "Algor Mountain Collective (Kobolds)",
        )
        # Wave-4 adversarial fixes: broken spaced dice, split hundreds/thousands, middots, names
        self.assertEqual(
            pn.normalize_publishing_text("I D4x 1 000+6D6x l O", field_kind="stat"),
            "1D4x1000+6D6x10",
        )
        self.assertEqual(
            pn.normalize_publishing_text("Range: 1 00 feet (30.5 m), Damage: SD6"),
            "Range: 100 feet (30.5 m), Damage: 5D6",
        )
        self.assertEqual(
            pn.normalize_publishing_text("1bc: time required. Waler to Wine, Wink·Out, Breathe Wilhout Air."),
            "The time required. Water to Wine, Wink-Out, Breathe Without Air.",
        )
        self.assertEqual(
            pn.normalize_publishing_text("Gwthasi Tor. City Key", field_kind="name"),
            "Gurthasi Tor, City Key",
        )
        self.assertEqual(
            pn.normalize_publishing_text("The Creat Northnn Wilderness", field_kind="name"),
            "The Great Northern Wilderness",
        )
        self.assertEqual(
            pn.normalize_publishing_text("Mimio Kingdom", field_kind="name"),
            "Nimro Kingdom",
        )
        # Round-2 adversarial fixes: context-broken digits, split x100, capitalized OCR, ligatures
        self.assertEqual(
            pn.normalize_publishing_text("3D6x1 00", field_kind="stat"),
            "3D6x100",
        )
        self.assertEqual(
            pn.normalize_publishing_text(
                "Sninx Throw: Not applicable 10 those who want the blessing. +I on initiative. confer the blessing 00"
            ),
            "Saving Throw: Not applicable to those who want the blessing. +1 on initiative. confer the blessing on",
        )
        self.assertEqual(
            pn.normalize_publishing_text(
                "1bc: dream can take place in art imaginary place, such IS the: character's home. shamans usc chants 10 focus"
            ),
            "The dream can take place in an imaginary place, such as the character's home. shamans use chants to focus",
        )
        self.assertEqual(
            pn.normalize_publishing_text("draw art entire suit and metamorphosis: 151 animal"),
            "draw an entire suit and metamorphosis: animal",
        )
        self.assertEqual(
            pn.normalize_publishing_text(
                "Anarchisl O,C.C. & Le\\'el: 101h. Westem Em- Pire. Forclaw strikes. See MonSTers & Animals."
            ),
            "Anarchist O.C.C. & Level: 10th. Western Empire. Foreclaw strikes. See Monsters & Animals.",
        )
        self.assertEqual(
            pn.normalize_publishing_text("Quarian Oneiromancer R.C.C.", field_kind="name"),
            "Quorian Oneiromancer R.C.C.",
        )
        self.assertEqual(
            pn.normalize_publishing_text("Minotaur Mutant; Kbirojan R.C.C.", field_kind="name"),
            "Minotaur Mutant: Kkairojan R.C.C.",
        )
        self.assertEqual(
            pn.normalize_publishing_text("Sandwynn (dragon sub-species)", field_kind="name"),
            "Sandwyrm (dragon sub-species)",
        )
        self.assertEqual(
            pn.normalize_publishing_text("Island of Ruins: Malcontems", field_kind="name"),
            "Island of Ruins: Malcontents",
        )

    def test_clean_non_gemini_page_text_fixes_winrt_typos_and_preserves_compounds(self) -> None:
        raw = (
            "The southem wildemess and northem govemment tumed supematural.\n"
            "Damage is 2D6xlO and costs re-\nduced fees, while players may re-\nroll."
        )
        cleaned = mod_recover.clean_non_gemini_page_text(raw)
        self.assertIn("southern wilderness and northern government turned supernatural.", cleaned)
        self.assertIn("2D6x10", cleaned)
        self.assertIn("reduced fees", cleaned)
        self.assertIn("re-roll", cleaned)

    def test_restore_field_strips_trailing_next_spell_bleeds_and_short_cuts(self) -> None:
        page = (
            "This enchantment makes the person temporarily impervious to poisons, deadly toxins and poison gases.\n"
            "192 Invisibility: Simple\n"
            "Range: Self.\n"
            "S.D.C. damage is increased to 8D6 at a ley line nexus; P.P.E. cost is still only five despite the increased damage capability."
        )
        self.assertEqual(
            mod_lexical.restore_field_from_page(
                "This enchantment makes the person temporarily impervious to poisons, deadly toxins and poison gases. 192 Invisibility: Simple",
                page,
            ),
            "This enchantment makes the person temporarily impervious to poisons, deadly toxins and poison gases.",
        )
        self.assertEqual(
            mod_lexical.restore_field_from_page(
                "S.D.C. damage is increased to 8D6 at a ley line nexus; P.P.E. cost is still only five despite the increased da",
                page,
            ),
            "S.D.C. damage is increased to 8D6 at a ley line nexus; P.P.E. cost is still only five despite the increased damage capability.",
        )
        # Multiline pipe tables must NEVER be flattened into single-line prose
        pipe_tbl = "ATTRIBUTE BONUS CHART\n| 16 | 17 | 18\nI.Q. | +2% | +3% | +4%\nSpd."
        self.assertEqual(
            mod_lexical.restore_field_from_page(pipe_tbl, pipe_tbl),
            pipe_tbl,
        )

    def test_restore_field_from_page_repairs_truncations_and_clipped_starts(self) -> None:
        page_text = (
            "Introduction to Giants. Consequently, most giants have retreated into the "
            "Northern Mountains where they hunt elk. Does not affect bionic or cybernetic "
            "optics of any kind."
        )
        # Clipped start + truncated end
        restored_start = mod_lexical.restore_field_from_page(
            "quently, most giants have retreated into the Northern Mountains…",
            page_text,
        )
        self.assertTrue(restored_start.startswith("Consequently, most giants"))
        self.assertTrue(restored_start.endswith("hunt elk."))

        # Mid-word cutoff (lowercase AND capitalized)
        restored_mid = mod_lexical.restore_field_from_page(
            "Does not affect bionic or cyberneti",
            page_text,
        )
        self.assertEqual(restored_mid, "Does not affect bionic or cybernetic optics of any kind.")

        cap_page = (
            "Roll percentile: 1-50: Remembered in full detail, word for word; "
            "51-80: Details are forgotten, but the full essence of the ideas are clear."
        )
        restored_cap = mod_lexical.restore_field_from_page(
            "Roll percentile: 1-50: Remembered in full detail, word for word; 51-80: Detai",
            cap_page,
        )
        self.assertTrue(restored_cap.startswith("Roll percentile:"))
        self.assertTrue(restored_cap.endswith("ideas are clear."))

        short_clip_page = "Armor fails when the body is then open to attack. Example: Chain mail protects."
        restored_short = mod_lexical.restore_field_from_page(
            "dy is then open to attack. Example: Chain mail protects.",
            short_clip_page,
        )
        self.assertTrue(restored_short.startswith("Armor fails when the body is then open to attack."))

    def test_clean_toc_title_fixes_verified_garble(self) -> None:
        self.assertEqual(mod_lexical.clean_toc_title("E qUlpment"), "Equipment")
        self.assertEqual(mod_lexical.clean_toc_title("History ofllle Bulgor Wastelands"), "History of the Baalgor Wastelands")
        self.assertEqual(mod_lexical.clean_toc_title("JugglerlKnife-Thrower a.c.c"), "Juggler/Knife-Thrower O.C.C.")
        self.assertEqual(mod_lexical.clean_toc_title('Tbe Nortbcl"D lliate:rlaads'), "The Northern Hinterlands")

    def test_visual_page_classifier_edge_cases(self) -> None:
        base_metrics = {
            "ink_ratio": 0.14,
            "heavy_art_blocks": 8,
            "is_color": False,
            "is_landscape": False,
            "populated_blocks": 20,
            "row_diff": 0.02,
        }
        # Front cover
        vtype, _ = mod_visual.classify_visual_page(
            src_pdf_page=1, page_count=200, raw_text="Palladium Fantasy", toc_titles=[], metrics=base_metrics
        )
        self.assertEqual(vtype, "front_cover")

        # TOC listing maps must NOT be classified as a map
        vtype, _ = mod_visual.classify_visual_page(
            src_pdf_page=4,
            page_count=200,
            raw_text="Table of Contents\nMap of the Known World ....... 287\nCharacter Creation ....... 12",
            toc_titles=["Contents"],
            metrics=base_metrics,
        )
        self.assertIsNone(vtype)

        # True map page
        vtype, _ = mod_visual.classify_visual_page(
            src_pdf_page=120,
            page_count=200,
            raw_text="Map of the Known World\nScale in Miles 0 100 200",
            toc_titles=["Map of the Known World"],
            metrics=base_metrics,
        )
        self.assertEqual(vtype, "map")

        # Back-of-book glossy color Robotech ad insert (even WITHOUT "available from Palladium") -> ad_catalog, NOT color_plate
        color_metrics = dict(base_metrics, is_color=True)
        vtype, _ = mod_visual.classify_visual_page(
            src_pdf_page=196,
            page_count=200,
            raw_text="ROBOTECH® Role-Playing Game and Sourcebooks • Giant transformable robots",
            toc_titles=[],
            metrics=color_metrics,
        )
        self.assertEqual(vtype, "ad_catalog")

        # OCR-corrupted Robotech ad with Cat. No. -> ad_catalog
        vtype, _ = mod_visual.classify_visual_page(
            src_pdf_page=197,
            page_count=200,
            raw_text="O_ ROBOTäCH Main Boxed Game — Cat. No. 55100 — A fast-paced strategy battle game",
            toc_titles=[],
            metrics=color_metrics,
        )
        self.assertEqual(vtype, "ad_catalog")

        # Dense numeric Experience Table -> diagram_chart, NOT full_page_art
        vtype, _ = mod_visual.classify_visual_page(
            src_pdf_page=195,
            page_count=200,
            raw_text="Experience Tables\nAssassin & Diabolist 1 0,000-2,180 2 2,181-4,360 3 4,361-8,720",
            toc_titles=["Experience Tables"],
            metrics=base_metrics,
        )
        self.assertEqual(vtype, "diagram_chart")

        # Half-page map with TOC="Map" and scale bar alongside prose -> map
        long_prose = " ".join(["mountain"] * 500)
        vtype, _ = mod_visual.classify_visual_page(
            src_pdf_page=32,
            page_count=200,
            raw_text=f"Important Sites in the Old Kingdom Mountains\n0 40 80 120 160 KM\n0 25 50 75 100 Miles\n{long_prose}",
            toc_titles=["Map"],
            metrics=dict(base_metrics, heavy_art_blocks=2),
        )
        self.assertEqual(vtype, "map")

        # Standard dense prose page -> None
        prose = " ".join(["adventure"] * 450)
        vtype, _ = mod_visual.classify_visual_page(
            src_pdf_page=55,
            page_count=200,
            raw_text=prose,
            toc_titles=["Chapter 2"],
            metrics=dict(base_metrics, heavy_art_blocks=1),
        )
        self.assertIsNone(vtype)

    def test_round3_adversarial_fixes_parens_abbrevs_bleeds_and_horror_factor(self) -> None:
        # 1. horror_factor and natural_ar are NOT enum-locked (they hold rich prose/stats)
        self.assertNotIn("horror_factor", pn.ENUM_LOCKED_COLS)
        self.assertNotIn("natural_ar", pn.ENUM_LOCKED_COLS)

        # 2. Newly discovered OCR-garbled display names
        self.assertEqual(pn.normalize_publishing_text("Forbidden (sle (Lemaria)", field_kind="name"), "Forbidden Isle (Lemaria)")
        self.assertEqual(pn.normalize_publishing_text("The Way (0 (he Valley", field_kind="name"), "The Way to the Valley")
        self.assertEqual(pn.normalize_publishing_text("Sandy. Desert", field_kind="name"), "Sandy Desert")
        self.assertEqual(pn.normalize_publishing_text("Sulanok ( city)", field_kind="name"), "Sulanok (City)")
        self.assertEqual(pn.normalize_publishing_text("Titan Ruins 141", field_kind="name"), "Titan Ruins")

        # 3. Unclosed parenthesis + trailing page number bleed + abbreviation cuts restored cleanly
        page = (
            "All he will know is that something life threatening will happen within the next 60 seconds (4 melee rounds). "
            "For the cost of an extra 25 P.P.E., the divining spell can locate a specific grave. "
            "Duration: One blast per one melee round (per person if an area affect). "
            "Note: These magic powers are innate to the creature. "
            "This magic ability enables the character to sense or feel the presence of magic."
        )
        # Trailing page-number + unclosed paren
        self.assertEqual(
            mod_lexical.restore_field_from_page(
                "All he will know is that something life threatening will happen within the next 60 seconds (4 171",
                page,
            ),
            "All he will know is that something life threatening will happen within the next 60 seconds (4 melee rounds).",
        )
        # Mid-abbreviation cut ("25 P.")
        self.assertEqual(
            mod_lexical.restore_field_from_page(
                "For the cost of an extra 25 P.",
                page,
            ),
            "For the cost of an extra 25 P.P.E., the divining spell can locate a specific grave.",
        )
        # Mid-field "... |" truncation
        self.assertEqual(
            mod_lexical.restore_field_from_page(
                "Note: These magic... | Psionics: Standard",
                page,
            ),
            "Note: These magic powers are innate to the creature. | Psionics: Standard",
        )
        # Lowercase-start prose clip ("magic ability enables...")
        self.assertEqual(
            mod_lexical.restore_field_from_page(
                "magic ability enables the character to sense or feel the presence of magic.",
                page,
                field_kind="prose",
            ),
            "This magic ability enables the character to sense or feel the presence of magic.",
        )
        # Multiline body_text with earlier pipe table still restores trailing prose line
        tbl_prose = (
            "Armor | Cost\nPlate | 1600\n\nDamaged Armor\n"
            "The most obvious result of damage is the reduction of S.D."
        )
        tbl_page = "The most obvious result of damage is the reduction of S.D.C., but the armor's A.R. is also affected."
        restored_tbl = mod_lexical.restore_field_from_page(tbl_prose, tbl_page)
        self.assertIn("Plate | 1600", restored_tbl)
        self.assertTrue(restored_tbl.endswith("S.D.C., but the armor's A.R. is also affected."))

        # 4. Round-3 TOC fixes & WinRT book_pages cleanup
        self.assertEqual(mod_lexical.clean_toc_title("The LoDe Wiatn"), "The Long Winter")
        self.assertEqual(mod_lexical.clean_toc_title("Tr1Ivel OIl Riding Animals"), "Travel on Riding Animals")
        self.assertEqual(mod_lexical.clean_toc_title("A.cleat Secrets &: Lost Treasures"), "Ancient Secrets & Lost Treasures")
        self.assertEqual(mod_lexical.clean_toc_title("OfT"), "Worms of Taut")
        self.assertEqual(mod_lexical.clean_toc_title("Eep 'ers"), "Sleepwalkers")
        cleaned_pg = mod_recover.clean_non_gemini_page_text("In the moming, norrnal offcers met on behalfof the kingdorns.")
        self.assertEqual(cleaned_pg, "In the morning, normal officers met on behalf of the kingdoms.")


if __name__ == "__main__":
    unittest.main()
