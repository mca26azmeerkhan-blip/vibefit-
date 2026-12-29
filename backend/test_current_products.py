import unittest
from unittest.mock import Mock
from pathlib import Path

from engine import (
    VibeFitEngine,
    explicit_style_vibe,
    requested_anchor_slot,
    requested_specific_accessory_types,
    requested_types_by_slot,
)
from schemas import ParsedIntent, RecommendRequest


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

    def test_automatic_accessories_are_gender_appropriate(self):
        engine = object.__new__(VibeFitEngine)
        men = ParsedIntent(
            raw_query="casual look", gender="Men", occasion="casual", venue="general",
            style_vibe="minimal", formality_target=2, allowed_usages=["casual"], budget_inr=4000,
        )
        women = men.model_copy(update={"gender": "Women"})
        men_accessories = engine._accessory_types_for_context(men, False)
        women_accessories = engine._accessory_types_for_context(women, False)
        self.assertNotIn("Handbags", men_accessories)
        self.assertNotIn("Earrings", men_accessories)
        self.assertIn("Handbags", women_accessories)
        self.assertIn("Earrings", women_accessories)

    def test_gen_z_prompt_maps_to_streetwear(self):
        self.assertEqual(explicit_style_vibe("Gen Z streetwear for college"), "streetwear")

    def test_prompt_distinguishes_a_dress_from_a_jumpsuit_and_short_sleeves_from_shorts(self):
        self.assertEqual(requested_types_by_slot("a dress for Holi"), {"onepiece": {"Dresses"}})
        self.assertEqual(requested_types_by_slot("a jumpsuit for dinner"), {"onepiece": {"Jumpsuit"}})
        self.assertEqual(requested_types_by_slot("short sleeve shirt for beach"), {"top": {"Shirts"}})
        self.assertEqual(
            requested_types_by_slot("linen shirt, jacket and jeans for a night out"),
            {"top": {"Shirts"}, "outerwear": {"Jackets"}, "bottom": {"Jeans"}},
        )

    def test_generic_top_and_first_named_product_are_parsed_as_the_anchor(self):
        self.assertIn("Tops", requested_types_by_slot("show me a top")['top'])
        self.assertEqual(
            requested_types_by_slot("show me a t-shirt"),
            {"top": {"Tshirts"}},
        )
        self.assertEqual(requested_anchor_slot("give me jeans"), "bottom")
        self.assertEqual(requested_anchor_slot("jeans with a white shirt"), "bottom")
        self.assertEqual(requested_anchor_slot("a shirt with jeans"), "top")

    def test_product_only_prompts_do_not_inherit_a_false_model_occasion(self):
        engine = object.__new__(VibeFitEngine)
        engine.nlp_bundle = {
            "vectorizer": Mock(),
            "models": {"occasion": Mock(), "style": Mock()},
        }
        engine.nlp_bundle["vectorizer"].transform.return_value = "vector"
        engine.nlp_bundle["models"]["occasion"].predict.return_value = ["sports"]
        engine.nlp_bundle["models"]["style"].predict.return_value = ["sporty"]

        intent = engine.parse_intent("show me jeans", gender_override="Men")

        self.assertEqual(intent.occasion, "casual")
        self.assertEqual(intent.style_vibe, "minimal")

    def test_recommend_request_defaults_to_auto_accessories_and_accepts_anchor(self):
        request = RecommendRequest(query="a campus outfit", gender="Men", build_around="top")
        self.assertEqual(request.accessory_mode, "auto")
        self.assertEqual(request.build_around, "top")
        with self.assertRaises(ValueError):
            RecommendRequest(query="a campus outfit", accessory_mode="required")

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


@unittest.skipUnless(
    (Path(__file__).parent / "new_products" / "products.csv").is_file(),
    "local current product feed is not present in a clean checkout",
)
class CurrentCollectionPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        backend_dir = Path(__file__).parent
        cls.engine = VibeFitEngine(backend_dir / "vibefit_bundle", backend_dir / "images")

    def test_current_men_and_women_requests_return_complete_budgeted_core_looks(self):
        for gender in ("Men", "Women"):
            with self.subTest(gender=gender):
                intent, outfits = self.engine.recommend(
                    "I need a polished outfit for a date night at a hotel",
                    "http://localhost:8000",
                    gender_override=gender,
                    budget_override=4000,
                    n_outfits=3,
                )
                self.assertTrue(outfits)
                for outfit in outfits:
                    slots = {item.slot for item in outfit.items}
                    # A full look can use a one-piece anchor, which correctly
                    # replaces separate top and bottom slots.
                    self.assertIn("footwear", slots)
                    self.assertTrue(
                        {"top", "bottom"}.issubset(slots) or "onepiece" in slots
                    )
                    self.assertLessEqual(outfit.total_inr, intent.budget_inr)
                    for item in outfit.items:
                        self.assertEqual(
                            item.is_older_catalogue,
                            item.id not in self.engine.current_item_ids,
                        )
                    self.assertLessEqual(sum(item.slot == "accessory" for item in outfit.items), 2)

    def test_start_with_reorders_the_anchor_but_keeps_a_complete_look(self):
        for anchor in ("top", "bottom"):
            with self.subTest(anchor=anchor):
                _, outfits = self.engine.recommend(
                    "streetwear for college",
                    "http://localhost:8000",
                    gender_override="Men",
                    budget_override=5000,
                    n_outfits=1,
                    build_around=anchor,
                )
                self.assertTrue(outfits)
                self.assertEqual(outfits[0].items[0].slot, anchor)
                self.assertTrue({"top", "bottom", "footwear"}.issubset(
                    {item.slot for item in outfits[0].items}
                ))

    def test_prompt_requested_jeans_is_the_first_real_product_for_both_genders(self):
        for gender in ("Men", "Women"):
            with self.subTest(gender=gender):
                _, outfits = self.engine.recommend(
                    "show me jeans",
                    "http://localhost:8000",
                    gender_override=gender,
                    budget_override=5000,
                    n_outfits=1,
                )
                self.assertTrue(outfits)
                self.assertEqual(outfits[0].items[0].slot, "bottom")
                self.assertEqual(outfits[0].items[0].article_type, "Jeans")
                self.assertTrue({"top", "bottom", "footwear"}.issubset(
                    {item.slot for item in outfits[0].items}
                ))

    def test_prompt_requested_top_is_first_and_gets_gender_appropriate_complements(self):
        for gender in ("Men", "Women"):
            with self.subTest(gender=gender):
                _, outfits = self.engine.recommend(
                    "show me a top",
                    "http://localhost:8000",
                    gender_override=gender,
                    budget_override=5000,
                    n_outfits=1,
                )
                self.assertTrue(outfits)
                self.assertEqual(outfits[0].items[0].slot, "top")
                self.assertTrue({"top", "bottom", "footwear"}.issubset(
                    {item.slot for item in outfits[0].items}
                ))
                if gender == "Men":
                    self.assertFalse(any(
                        item.article_type in {"Handbags", "Clutches", "Earrings", "Bangle", "Ring"}
                        for item in outfits[0].items
                    ))

    def test_selected_top_overrides_auto_onepiece_and_gets_matching_complements(self):
        for gender in ("Men", "Women"):
            with self.subTest(gender=gender):
                _, outfits = self.engine.recommend(
                    "I need a polished outfit for a date night at a hotel",
                    "http://localhost:8000",
                    gender_override=gender,
                    budget_override=5000,
                    n_outfits=1,
                    build_around="top",
                )
                self.assertTrue(outfits)
                self.assertEqual(outfits[0].items[0].slot, "top")
                self.assertTrue({"top", "bottom", "footwear"}.issubset(
                    {item.slot for item in outfits[0].items}
                ))
                self.assertFalse(any(item.slot == "onepiece" for item in outfits[0].items))

    def test_include_accessories_never_drops_the_core_look_when_none_fit(self):
        intent, outfits = self.engine.recommend(
            "I need a polished outfit for a date night at a hotel",
            "http://localhost:8000",
            gender_override="Men",
            budget_override=4000,
            n_outfits=3,
            accessory_mode="include",
        )
        self.assertEqual(intent.accessory_mode, "include")
        self.assertTrue(outfits)
        self.assertTrue({"top", "bottom", "footwear"}.issubset(
            {item.slot for item in outfits[0].items}
        ))

    def test_explicit_jacket_request_uses_a_real_legacy_match_when_current_has_none(self):
        _, outfits = self.engine.recommend(
            "jacket and jeans for a night out",
            "http://localhost:8000",
            gender_override="Men",
            budget_override=5000,
            n_outfits=1,
        )
        self.assertTrue(outfits)
        self.assertEqual(outfits[0].items[0].article_type, "Jackets")
        self.assertTrue(outfits[0].items[0].is_requested)
        self.assertTrue(
            all(item.article_type != "Blazers" for item in outfits[0].items)
        )


if __name__ == "__main__":
    unittest.main()
