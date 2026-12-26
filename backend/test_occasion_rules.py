import unittest
from pathlib import Path

import occasion_rules
from engine import VibeFitEngine, extract_color
from schemas import SwapRequest


class OccasionRulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        backend_dir = Path(__file__).parent
        cls.engine = VibeFitEngine(
            backend_dir / "vibefit_bundle",
            backend_dir / "images",
        )

    def recommend(self, query, gender="Women", budget=4000, n_outfits=1):
        return self.engine.recommend(
            query=query,
            base_url="http://localhost:8000",
            gender_override=gender,
            budget_override=budget,
            n_outfits=n_outfits,
        )

    def test_occasion_rules_return_complete_budgeted_outfits(self):
        cases = [
            ("funeral", "Women", "funeral"),
            ("Christian funeral", "Women", "funeral_christian"),
            ("haldi", "Men", "haldi"),
            ("mehendi", "Women", "mehendi"),
            ("gurdwara", "Men", "gurdwara_mosque"),
            ("convocation", "Women", "convocation"),
            ("court", "Men", "court"),
            ("hospital visit", "Women", "hospital"),
        ]
        for query, gender, expected_venue in cases:
            with self.subTest(query=query):
                intent, outfits = self.recommend(query, gender)
                self.assertEqual(intent.venue, expected_venue)
                self.assertTrue(outfits)
                outfit = outfits[0]
                self.assertLessEqual(outfit.total_inr, intent.budget_inr)
                self.assertIn("footwear", {item.slot for item in outfit.items})
                rule = occasion_rules.RULES[expected_venue]
                for item in outfit.items:
                    if item.slot == "footwear":
                        allowed_colors = rule.get("footwear_colors")
                    elif item.slot == "bottom" and rule.get("support_colors"):
                        allowed_colors = rule["support_colors"]
                    else:
                        allowed_colors = rule.get("colors")
                    if allowed_colors:
                        self.assertIn(item.base_color, allowed_colors)
                    if "patterns" in rule and item.slot != "footwear":
                        self.assertIn(item.pattern, rule["patterns"])

    def test_haldi_men_uses_kurta_neutral_bottom_and_sandals_under_budget(self):
        intent, outfits = self.recommend("Haldi outfit", "Men")
        self.assertTrue(outfits)
        outfit = outfits[0]
        items_by_slot = {item.slot: item for item in outfit.items}
        self.assertEqual(items_by_slot["top"].article_type, "Kurtas")
        self.assertIn(items_by_slot["top"].base_color, {"Yellow", "Mustard", "Orange"})
        self.assertIn(items_by_slot["bottom"].base_color, {"White", "Off White", "Cream", "Beige", "Grey"})
        self.assertEqual(items_by_slot["footwear"].article_type, "Sandals")
        self.assertLessEqual(outfit.total_inr, intent.budget_inr)

    def test_occasion_rules_work_without_compatibility_model(self):
        compatibility_model = self.engine.compat_model
        self.engine.compat_model = None
        try:
            _, outfits = self.recommend("Haldi", "Men")
        finally:
            self.engine.compat_model = compatibility_model
        self.assertTrue(outfits)
        self.assertEqual(outfits[0].items[0].article_type, "Kurtas")

    def test_color_exclusions_and_vague_queries(self):
        self.assertEqual(extract_color("no black, preferably blue"), "Blue")
        intent, outfits = self.recommend("funeral, no black")
        self.assertTrue(outfits)
        self.assertNotIn("Black", {item.base_color for item in outfits[0].items})
        self.assertEqual(occasion_rules.detect("Christian funeral"), "funeral_christian")
        self.assertEqual(occasion_rules.detect("barbecue"), "barbecue")
        self.assertEqual(self.engine.parse_intent("manicure appointment").gender, "Women")
        self.assertEqual(self.recommend("something nice")[1], [])

    def test_barbecue_is_casual_not_ethnic(self):
        intent, outfits = self.recommend("barbecue")
        self.assertEqual(intent.venue, "barbecue")
        self.assertTrue(outfits)
        self.assertNotIn(
            "Sarees",
            {item.article_type for item in outfits[0].items},
        )
        self.assertIn("footwear", {item.slot for item in outfits[0].items})

    def test_holi_returns_two_colorful_outfits_under_budget(self):
        for gender in ("Women", "Men"):
            with self.subTest(gender=gender):
                intent, outfits = self.recommend(
                    "I need 2 outfits for Holi",
                    gender=gender,
                    budget=2000,
                    n_outfits=2,
                )
                self.assertEqual(intent.venue, "holi")
                self.assertEqual(len(outfits), 2)
                self.assertTrue(all(outfit.total_inr <= 2000 for outfit in outfits))
                self.assertTrue(
                    all(
                        {"top", "bottom", "footwear"}
                        <= {item.slot for item in outfit.items}
                        for outfit in outfits
                    )
                )
                rule = occasion_rules.RULES["holi"]
                for outfit in outfits:
                    for item in outfit.items:
                        allowed_colors = (
                            rule["footwear_colors"]
                            if item.slot == "footwear"
                            else rule["colors"]
                        )
                        self.assertIn(item.base_color, allowed_colors)
                outfit_item_ids = [
                    {item.id for item in outfit.items} for outfit in outfits
                ]
                self.assertNotEqual(outfit_item_ids[0], outfit_item_ids[1])

    def test_holi_schema_and_swaps_keep_the_occasion_palette(self):
        intent, outfits = self.recommend(
            "Holi outfit", gender="Women", budget=2000, n_outfits=1
        )
        outfit = outfits[0]
        top = next(item for item in outfit.items if item.slot == "top")
        request = SwapRequest(
            gender="Women",
            occasion=intent.occasion,
            venue=intent.venue,
            formality_target=intent.formality_target,
            budget_inr=intent.budget_inr,
            allowed_usages=intent.allowed_usages,
            outfit_item_ids=[item.id for item in outfit.items],
            slot_to_swap="top",
            item_id_to_swap=top.id,
        )
        _, _, candidates = self.engine.swap_item(
            gender=request.gender,
            occasion=request.occasion,
            venue=request.venue,
            allowed_usages=request.allowed_usages,
            formality_target=request.formality_target,
            budget_inr=request.budget_inr,
            outfit_item_ids=request.outfit_item_ids,
            slot_to_swap=request.slot_to_swap,
            exclude_ids=request.exclude_ids,
            top_k=request.top_k,
            base_url="http://localhost:8000",
            item_id_to_swap=request.item_id_to_swap,
        )
        self.assertTrue(candidates)
        self.assertTrue(
            all(
                candidate.item.base_color in occasion_rules.RULES["holi"]["colors"]
                for candidate in candidates
            )
        )

    def test_dinner_look_includes_shoes_and_not_a_wallet(self):
        _, outfits = self.recommend("dinner")
        self.assertTrue(outfits)
        self.assertIn("footwear", {item.slot for item in outfits[0].items})
        self.assertNotIn(
            "Wallets",
            {item.article_type for item in outfits[0].items},
        )

    def test_funeral_swaps_keep_the_occasion_palette(self):
        _, outfits = self.recommend("funeral")
        outfit = outfits[0]
        item = next(item for item in outfit.items if item.slot == "onepiece")
        _, _, candidates = self.engine.swap_item(
            gender="Women",
            occasion="ethnic",
            venue="funeral",
            allowed_usages=["casual", "smart_casual", "formal", "ethnic", "party"],
            formality_target=3,
            budget_inr=4000,
            outfit_item_ids=[product.id for product in outfit.items],
            slot_to_swap=item.slot,
            exclude_ids=[item.id],
            top_k=3,
            base_url="http://localhost:8000",
            item_id_to_swap=item.id,
        )
        self.assertTrue(candidates)
        self.assertTrue(
            all(
                candidate.item.base_color in occasion_rules.RULES["funeral"]["colors"]
                for candidate in candidates
            )
        )


if __name__ == "__main__":
    unittest.main()
