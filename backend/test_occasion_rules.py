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
        # The production server deliberately hides legacy rows. These engine
        # rule tests use the checked-in catalogue as a local algorithm fixture
        # so occasion/color behavior remains covered without shipping it as a
        # current product feed.
        cls.engine.cat_df["catalogue_source"] = "current"
        cls.engine.current_item_ids = set(cls.engine.cat_df["id"].astype(int))
        cls.engine.current_catalogue_error = None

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

    def test_temple_and_gurdwara_looks_stay_accessory_free(self):
        for query, gender in (("temple puja", "Women"), ("gurdwara visit", "Men")):
            with self.subTest(query=query):
                _, outfits = self.engine.recommend(
                    query,
                    "http://localhost:8000",
                    gender_override=gender,
                    budget_override=5000,
                    n_outfits=1,
                    accessory_mode="include",
                )
                self.assertTrue(outfits)
                self.assertNotIn("accessory", {item.slot for item in outfits[0].items})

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
            # The cheapest different funeral one-piece plus the locked shoes
            # costs just over ₹4,000 in this estimated-price catalogue.
            budget_inr=4500,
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

    def test_explicit_dress_request_and_child_catalogue_cleanup(self):
        _, outfits = self.recommend(
            "I need a dress for Holi", gender="Women", budget=5000, n_outfits=2
        )
        self.assertTrue(outfits)
        for outfit in outfits:
            self.assertEqual(outfit.items[0].article_type, "Dresses")
            self.assertFalse(
                any("Tantra Unisex Printed" in item.name for item in outfit.items)
            )

    def test_office_recommendation_skips_revealing_or_party_garments(self):
        _, outfits = self.recommend(
            "minimalist office outfit", gender="Women", budget=6000, n_outfits=1
        )
        self.assertTrue(outfits)
        for item in outfits[0].items:
            if item.slot in {"top", "bottom", "onepiece"}:
                self.assertNotRegex(
                    item.name.lower(),
                    r"\b(?:halter|crop(?:ped)?|corset|bandeau|bralette|backless|tube|sequin|mini|micro)\b",
                )
            if item.slot in {"top", "onepiece"}:
                self.assertNotEqual(item.usage, "party")

    def test_explicit_streetwear_style_changes_slot_selection(self):
        intent, outfits = self.recommend(
            "Streetwear for college", gender="Women", budget=5000, n_outfits=1
        )
        self.assertEqual(intent.style_vibe, "streetwear")
        self.assertTrue(outfits)
        types = {item.article_type for item in outfits[0].items}
        self.assertIn("Jeans", types)
        self.assertTrue({"Casual Shoes", "Sports Shoes", "Boots"} & types)
        self.assertTrue({"Caps", "Backpacks", "Sunglasses"} & types)
        self.assertFalse({"Capris", "Belts", "Wallets"} & types)
        shoe = next(item for item in outfits[0].items if item.slot == "footwear")
        _, _, swap_candidates = self.engine.swap_item(
            gender=intent.gender,
            occasion=intent.occasion,
            venue=intent.venue,
            allowed_usages=intent.allowed_usages,
            formality_target=intent.formality_target,
            budget_inr=intent.budget_inr,
            outfit_item_ids=[item.id for item in outfits[0].items],
            slot_to_swap="footwear",
            exclude_ids=[shoe.id],
            top_k=5,
            base_url="http://localhost:8000",
            item_id_to_swap=shoe.id,
            style_vibe=intent.style_vibe,
        )
        self.assertTrue(swap_candidates)
        self.assertTrue(
            all(
                candidate.item.article_type in {"Casual Shoes", "Sports Shoes", "Boots"}
                for candidate in swap_candidates
            )
        )

    def test_swap_preserves_excluded_colors(self):
        intent, outfits = self.recommend(
            "Holi outfit without white and pink",
            gender="Women",
            budget=2000,
            n_outfits=1,
        )
        self.assertIn("White", intent.excluded_colors)
        self.assertIn("Pink", intent.excluded_colors)
        outfit = outfits[0]
        self.assertNotIn("White", {i.base_color for i in outfit.items})
        self.assertNotIn("Pink", {i.base_color for i in outfit.items})
        top = next(i for i in outfit.items if i.slot == "top")
        _, _, candidates = self.engine.swap_item(
            gender=intent.gender,
            occasion=intent.occasion,
            venue=intent.venue,
            allowed_usages=intent.allowed_usages,
            formality_target=intent.formality_target,
            budget_inr=intent.budget_inr,
            outfit_item_ids=[i.id for i in outfit.items],
            slot_to_swap="top",
            exclude_ids=[top.id],
            top_k=5,
            base_url="http://localhost:8000",
            item_id_to_swap=top.id,
            excluded_colors=intent.excluded_colors,
        )
        self.assertTrue(candidates)
        for cand in candidates:
            self.assertNotIn(cand.item.base_color, {"White", "Pink"})

    def test_reception_and_common_occasion_keywords_are_recognized(self):
        for term in (
            "reception", "cocktail", "prom", "farewell", "workwear",
            "presentation", "conference", "internship", "hangout", "movie night",
        ):
            self.assertTrue(
                occasion_rules.KNOWN.search(term),
                f"Expected KNOWN to match {term!r}",
            )
        intent, outfits = self.recommend("I need a dress for a reception", "Women", 4000, 2)
        self.assertEqual(intent.venue, "sangeet")
        self.assertTrue(outfits)

    def test_merged_zip_occasions_navratri_sangeet_picnic_dinner(self):
        # Navratri / Garba returns bright ethnic outfit
        intent, outfits = self.recommend("Garba outfit for Navratri", "Women", 4000, 1)
        self.assertEqual(intent.venue, "navratri")
        self.assertTrue(outfits)
        self.assertIn("footwear", {i.slot for i in outfits[0].items})

        # Picnic aliases to barbecue casual template
        intent, outfits = self.recommend("picnic outfit", "Men", 4000, 1)
        self.assertEqual(intent.venue, "barbecue")
        self.assertTrue(outfits)

        # Generic dinner uses custom template, while hotel dinner stays on hotel profile
        intent_d, outfits_d = self.recommend("dinner", "Women", 4000, 1)
        self.assertEqual(intent_d.venue, "dinner")
        self.assertTrue(outfits_d)
        self.assertIn("footwear", {i.slot for i in outfits_d[0].items})

        intent_h, outfits_h = self.recommend("hotel dinner", "Men", 4000, 1)
        self.assertEqual(intent_h.venue, "hotel")
        self.assertTrue(outfits_h)

    def test_quality_fixes_wedding_cafe_travel_scores_and_evening_diversity(self):
        # 1. Ethnic wedding wear: pure ethnic pieces, no belts/wallets/ties/western shirts
        _, wed_m = self.recommend("Traditional Indian festive look for a wedding", "Men", 5000, 1)
        self.assertTrue(wed_m)
        self.assertFalse({"Belts", "Wallets", "Ties", "Shirts"} & {i.article_type for i in wed_m[0].items})

        # 2. No leggings in cafe brunch; no shorts/wallets in travel or movie night
        _, cafe_w = self.recommend("brunch at a cafe", "Women", 4000, 1)
        self.assertNotIn("Leggings", {i.article_type for i in cafe_w[0].items})
        _, trav_w = self.recommend("comfortable airport travel outfit", "Women", 4000, 1)
        self.assertFalse({"Shorts", "Wallets"} & {i.article_type for i in trav_w[0].items})
        _, mov_m = self.recommend("movie night hangout", "Men", 3500, 1)
        self.assertFalse({"Shorts", "Wallets"} & {i.article_type for i in mov_m[0].items})

        # 3. Calibrated scores on Men's formal & ethnic looks (no misleading 40/100)
        for q, g, b in [
            ("court hearing outfit", "Men", 4500),
            ("Christian funeral", "Men", 4000),
            ("sangeet outfit for men", "Men", 5000),
            ("mosque prayer outfit", "Men", 4000),
        ]:
            _, res = self.recommend(q, g, b, 1)
            self.assertGreaterEqual(res[0].match_score, 70.0, f"Low score for {q!r}: {res[0].match_score}")

        # 4. Hotel, Restaurant, and Club don't all return the exact same Look #1
        _, hot_w = self.recommend("I need a dress for a date night at a hotel", "Women", 4000, 1)
        _, res_w = self.recommend("dinner at a restaurant", "Women", 4500, 1)
        _, clu_w = self.recommend("cocktail party look", "Women", 4500, 1)
        self.assertEqual(
            len({hot_w[0].items[0].id, res_w[0].items[0].id, clu_w[0].items[0].id}),
            3,
            "Expected distinct hero items across hotel, restaurant, and club!",
        )

    def test_image_source_env_switch(self):
        import os
        old_base = os.environ.get("SUPABASE_IMAGE_BASE_URL")
        old_mode = os.environ.get("IMAGE_SOURCE")
        try:
            os.environ["SUPABASE_IMAGE_BASE_URL"] = "https://example.supabase.co/storage/v1/object/public/vibefit-images"
            os.environ["IMAGE_SOURCE"] = "supabase"
            _, outfits = self.recommend("Holi outfit", "Women", 2000, 1)
            self.assertTrue(outfits[0].items[0].image_url.startswith("https://example.supabase.co/"))
            os.environ["IMAGE_SOURCE"] = "local"
            _, outfits_local = self.recommend("Holi outfit", "Women", 2000, 1)
            self.assertTrue(outfits_local[0].items[0].image_url.startswith("http://localhost:8000/api/image/"))
        finally:
            if old_base is None:
                os.environ.pop("SUPABASE_IMAGE_BASE_URL", None)
            else:
                os.environ["SUPABASE_IMAGE_BASE_URL"] = old_base
            if old_mode is None:
                os.environ.pop("IMAGE_SOURCE", None)
            else:
                os.environ["IMAGE_SOURCE"] = old_mode

    def test_multi_look_holi_sorted_by_best_match_score(self):
        _, outfits = self.recommend("I need 2 outfits for Holi", "Men", 2000, 2)
        self.assertEqual(len(outfits), 2)
        self.assertGreaterEqual(outfits[0].match_score, outfits[1].match_score)
        self.assertEqual([o.outfit_no for o in outfits], [1, 2])


if __name__ == "__main__":
    unittest.main()
