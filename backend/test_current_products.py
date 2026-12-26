import unittest
from unittest.mock import Mock

from engine import VibeFitEngine, explicit_style_vibe, requested_specific_accessory_types, requested_types_by_slot
from schemas import ParsedIntent


class CurrentProductStylingTests(unittest.TestCase):
    def test_prompt_extracts_multiple_garments_and_accessories(self):
        requested = requested_types_by_slot(
            "Gen Z beach night: linen shirt, baggy jeans, sneakers, watch and sunglasses"
        )
        self.assertEqual(requested["top"], {"Shirts"})
        self.assertEqual(requested["bottom"], {"Jeans"})
        self.assertEqual(requested["footwear"], {"Casual Shoes", "Sports Shoes"})
        self.assertEqual(requested["accessory"], {"Watches", "Sunglasses"})

    def test_generic_accessories_are_not_misread_as_every_named_accessory(self):
        self.assertEqual(requested_specific_accessory_types("add accessories"), set())
        self.assertEqual(
            requested_specific_accessory_types("add a watch and a cap"),
            {"Watches", "Caps"},
        )

    def test_gen_z_prompt_maps_to_streetwear(self):
        self.assertEqual(explicit_style_vibe("Gen Z streetwear for college"), "streetwear")

    def test_prompt_distinguishes_a_dress_from_a_jumpsuit_and_short_sleeves_from_shorts(self):
        self.assertEqual(requested_types_by_slot("a dress for Holi"), {"onepiece": {"Dresses"}})
        self.assertEqual(requested_types_by_slot("a jumpsuit for dinner"), {"onepiece": {"Jumpsuit"}})
        self.assertEqual(requested_types_by_slot("short sleeve shirt for beach"), {"top": {"Shirts"}})

    def test_legacy_catalogue_alone_never_produces_a_current_recommendation(self):
        engine = object.__new__(VibeFitEngine)
        engine.current_catalogue_error = None
        engine.current_item_ids = set()
        engine.cat_df = [{"catalogue_source": "legacy"}]
        intent = ParsedIntent(
            raw_query="beach outfit",
            gender="Women",
            occasion="casual",
            venue="beach",
            style_vibe="streetwear",
            formality_target=2,
            allowed_usages=["casual"],
            budget_inr=4000,
        )
        engine.parse_intent = Mock(return_value=intent)

        actual_intent, outfits = engine.recommend("beach outfit", "http://localhost")

        self.assertEqual(actual_intent, intent)
        self.assertEqual(outfits, [])


if __name__ == "__main__":
    unittest.main()
