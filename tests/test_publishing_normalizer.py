"""Unit tests for etl/publishing_normalizer.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "etl"))

from publishing_normalizer import (  # noqa: E402
    normalize_entity_row,
    normalize_json_field,
    normalize_publishing_text,
)


class TestPublishingNormalizer(unittest.TestCase):
    def test_rejoins_hyphen_splits_and_preserves_compounds(self) -> None:
        self.assertEqual(
            normalize_publishing_text("Blinding everyone tempo- rarily for experi- ence."),
            "Blinding everyone temporarily for experience.",
        )
        self.assertEqual(
            normalize_publishing_text("A half- elf trained in hand- to-hand combat."),
            "A half-elf trained in hand-to-hand combat.",
        )

    def test_normalizes_palladium_abbreviations_and_dice(self) -> None:
        raw = "This O.c.c. starts with 2D4 x 10 S.d.c., 1 d 6 P.p.e., and ID6 damage (A.r. 1 6)."
        self.assertEqual(
            normalize_publishing_text(raw, field_kind="stat"),
            "This O.C.C. starts with 2D4x10 S.D.C., 1D6 P.P.E., and 1D6 damage (A.R. 16).",
        )
        # Fractions must never be mangled into two-digit numbers
        self.assertEqual(
            normalize_publishing_text("2 to 2 1/2 feet (0.6 to 0.75 m)", field_kind="stat"),
            "2 to 2 1/2 feet (0.6 to 0.75 m)",
        )

    def test_fixes_verified_ocr_misspellings_and_punctuation(self) -> None:
        raw = "O.c.c. Skills:ldentify plants ofthe forest wilh annor.The mage casts rnagic."
        self.assertEqual(
            normalize_publishing_text(raw),
            "O.C.C. Skills: Identify plants of the forest with armor. The mage casts magic.",
        )

    def test_cleans_dangling_ellipses_and_names(self) -> None:
        self.assertEqual(
            normalize_publishing_text(
                "Acid lizards are small green reptiles. They flee predators in the..."
            ),
            "Acid lizards are small green reptiles.",
        )
        self.assertEqual(
            normalize_publishing_text("Supernatural beings in the..."),
            "Supernatural beings…",
        )
        self.assertEqual(
            normalize_publishing_text("o gre I nvaSlOn", field_kind="name"),
            "Ogre Invasion",
        )
        self.assertEqual(
            normalize_publishing_text("lyancine City D i s t r i c t s", field_kind="name"),
            "Iyancine City Districts",
        )

    def test_never_modifies_verbatim_raw_excerpt(self) -> None:
        rec = {
            "id": 1,
            "slug": "test-spell",
            "name": "blinding flash",
            "summary": "Blinds victims tempo- rarily.",
            "raw_excerpt": "Blinds victims tempo-\nrarily wilh annor.",
            "occ_skills_json": '["ldentify plants", "W.p. Sword"]',
        }
        cleaned, changed = normalize_entity_row("spells", rec)
        self.assertGreaterEqual(changed, 2)
        self.assertEqual(cleaned["name"], "Blinding flash")
        self.assertEqual(cleaned["summary"], "Blinds victims temporarily.")
        self.assertEqual(cleaned["raw_excerpt"], rec["raw_excerpt"])
        self.assertEqual(
            normalize_json_field(rec["occ_skills_json"]),
            '["Identify plants", "W.P. Sword"]',
        )


if __name__ == "__main__":
    unittest.main()
