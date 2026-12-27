import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from build_look import BuildLookService, prompt_gender
from engine import VibeFitEngine, requested_anchor_slot, requested_types_by_slot
from fastapi import HTTPException
from schemas import BuildLookParseRequest, CompleteBuildLookRequest


class BuildLookParserTests(unittest.TestCase):
    def test_missing_gender_is_the_only_parse_clarification(self):
        engine = object.__new__(VibeFitEngine)
        engine.current_catalogue_error = None
        engine.current_item_ids = {1}
        engine.cat_df = __import__("pandas").DataFrame([
            {"id": 1, "gender": "Men", "slot": "top", "articleType": "Shirts", "catalogue_source": "current"}
        ])
        engine.pairing_rules = {"gender_allowed_types": {"Men": {"top": ["Shirts"]}, "Women": {"top": ["Tops"]}}}
        engine._gender_current_frame = lambda gender, explicit_types_by_slot=None: engine.cat_df[engine.cat_df.gender.eq(gender)]
        engine._apply_gender_type_rules = lambda frame, gender, explicit_types_by_slot=None: frame
        engine.parse_intent = lambda *args, **kwargs: type("Parsed", (), {
            "occasion": "casual", "venue": "general", "style_vibe": "minimal",
            "formality_target": 2, "allowed_usages": ["casual"], "preferred_color": None,
            "excluded_colors": [], "budget_inr": 5000,
        })()
        response = BuildLookService(engine, "http://test").parse(BuildLookParseRequest(query="a black shirt for a party"))
        self.assertTrue(response.needs_gender)
        self.assertEqual(response.clarification_question, "Are you shopping for Men or Women?")
        self.assertEqual(response.intent.anchor_article_types, ["Shirts"])

    def test_whole_word_gender_detection_does_not_match_manicure(self):
        self.assertIsNone(prompt_gender("manicure for a party"))
        self.assertEqual(prompt_gender("a shirt for men"), "Men")
        self.assertEqual(prompt_gender("a saree for her"), "Women")

    def test_short_sleeve_shirt_is_not_parsed_as_shorts(self):
        self.assertEqual(requested_anchor_slot("short sleeve shirt for men"), "top")
        self.assertEqual(requested_types_by_slot("short sleeve shirt for men"), {"top": {"Shirts"}})

    def test_item_types_are_specific_where_the_prompt_is_specific(self):
        self.assertEqual(requested_types_by_slot("men's blazer"), {"outerwear": {"Blazers"}})
        self.assertEqual(requested_types_by_slot("women's handbag"), {"accessory": {"Handbags"}})
        self.assertEqual(requested_types_by_slot("women's heels"), {"footwear": {"Heels"}})
        self.assertEqual(requested_types_by_slot("men's dress shirt"), {"top": {"Shirts"}})


class BuildLookCatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        backend = Path(__file__).parent
        cls.engine = VibeFitEngine(backend / "vibefit_bundle", backend / "images")
        cls.service = BuildLookService(cls.engine, "http://localhost:8000")

    def parse(self, query, gender, budget=50000, excluded_colors=None):
        return self.service.parse(BuildLookParseRequest(
            query=query,
            gender=gender,
            budget_inr=budget,
            excluded_colors=excluded_colors or [],
        )).intent

    def test_shirt_pairs_with_bottom_outerwear_footwear_and_real_accessory_categories(self):
        intent = self.parse("men's shirt for college", "Men")
        products = self.service.products(intent, "top", [], [])
        self.assertTrue(products.options)
        anchor = products.options[0].item
        response = self.service.pairings(intent, anchor.id, [anchor.id])
        keys = {category.key for category in response.categories}
        self.assertIn("bottom", keys)
        self.assertIn("footwear", keys)
        self.assertIn("accessory:Caps", keys)
        self.assertNotIn("accessory:Earrings", keys)
        self.assertNotIn("accessory:Handbags", keys)

    def test_skirt_pairs_with_tops_but_saree_skips_top_and_bottom(self):
        skirt_intent = self.parse("women's skirt for a party", "Women")
        skirt = self.service.products(skirt_intent, "bottom", ["Skirts"], []).options[0].item
        skirt_pairs = self.service.pairings(skirt_intent, skirt.id, [skirt.id])
        self.assertIn("top", {c.key for c in skirt_pairs.categories})

        saree_intent = self.parse("women's saree for shaadi", "Women")
        saree = self.service.products(saree_intent, "onepiece", ["Sarees"], []).options[0].item
        saree_pairs = self.service.pairings(saree_intent, saree.id, [saree.id])
        slots = {c.slot for c in saree_pairs.categories}
        self.assertNotIn("top", slots)
        self.assertNotIn("bottom", slots)

    def test_explicit_gender_exception_shows_requested_skirt_for_men_only_as_anchor(self):
        intent = self.parse("men's skirt for a party", "Men")
        products = self.service.products(intent, "bottom", ["Skirts"], [])
        self.assertTrue(products.options)
        self.assertTrue(all(item.item.article_type == "Skirts" for item in products.options))
        pairs = self.service.pairings(intent, products.options[0].item.id, [products.options[0].item.id])
        self.assertNotIn("accessory:Earrings", {category.key for category in pairs.categories})

    def test_explicit_men_accessory_is_available_but_unasked_women_accessory_is_not(self):
        current = self.engine.cat_df[
            self.engine.cat_df["id"].astype(int).isin(self.engine.current_item_ids)
        ]
        if not current.articleType.eq("Earrings").any():
            self.skipTest("current catalogue has no earrings to verify explicit-item handling")
        intent = self.parse("men's blue shirt and earrings for a party", "Men")
        shirt = self.service.products(intent, "top", ["Shirts"], []).options[0].item
        pairs = self.service.pairings(intent, shirt.id, [shirt.id])
        earrings = next(category for category in pairs.categories if category.key == "accessory:Earrings")
        self.assertTrue(all(option.item.article_type == "Earrings" for option in earrings.options))

        no_earrings_intent = self.parse("men's blue shirt for a party", "Men")
        ordinary_shirt = self.service.products(no_earrings_intent, "top", ["Shirts"], []).options[0].item
        ordinary_pairs = self.service.pairings(no_earrings_intent, ordinary_shirt.id, [ordinary_shirt.id])
        self.assertNotIn("accessory:Earrings", {category.key for category in ordinary_pairs.categories})

        forged_intent = no_earrings_intent.model_copy(update={
            "explicit_types_by_slot": {"accessory": ["Earrings"]}
        })
        forged_pairs = self.service.pairings(forged_intent, ordinary_shirt.id, [ordinary_shirt.id])
        self.assertNotIn("accessory:Earrings", {category.key for category in forged_pairs.categories})

    def test_excluded_colour_is_hard_filtered(self):
        intent = self.parse("women's tops for a party, no black", "Women", excluded_colors=["Black"])
        result = self.service.products(intent, "top", [], [])
        self.assertTrue(result.options)
        self.assertNotIn("Black", {option.item.base_color for option in result.options})

    def test_saree_and_funeral_rules_keep_accessories_out(self):
        intent = self.parse("women's saree for funeral", "Women")
        saree_options = self.service.products(intent, "onepiece", ["Sarees"], [])
        self.assertTrue(saree_options.options)
        saree = saree_options.options[0].item
        pairs = self.service.pairings(intent, saree.id, [saree.id])
        self.assertFalse(any(category.slot == "accessory" for category in pairs.categories))

    def test_product_cards_mark_prices_estimated_and_links_as_searches(self):
        intent = self.parse("men's shirt for college", "Men")
        option = self.service.products(intent, "top", [], []).options[0]
        self.assertTrue(option.item.price_is_estimate)
        self.assertEqual(option.item.link_kind, "store_search")
        self.assertIn("google.com/search", option.item.buy_url)

    def test_womens_catalogue_types_are_not_reported_missing_from_the_active_subset(self):
        examples = [
            ("Tshirts", "top"), ("Heels", "footwear"), ("Flats", "footwear"),
            ("Watches", "accessory"), ("Sunglasses", "accessory"),
            ("Belts", "accessory"), ("Bangle", "accessory"),
        ]
        full = self.engine.cat_df[
            self.engine.cat_df["gender"].isin(["Women", "Unisex"])
        ]
        active = self.engine.cat_df[
            self.engine.cat_df["catalogue_source"].eq("current")
            & self.engine.cat_df["gender"].isin(["Women", "Unisex"])
        ]
        for article, slot in examples:
            with self.subTest(article=article):
                self.assertTrue(full["articleType"].eq(article).any())
                self.assertFalse(active["articleType"].eq(article).any())
                self.assertEqual(self.service._gaps("Women", {slot: {article}}), [])
                intent = self.parse(f"women's {article} for a party", "Women")
                response = self.service.products(intent, slot, [article], [])
                self.assertNotIn(self.service._article_label(article).title(), response.catalogue_gaps)
                if not response.options:
                    self.assertEqual(response.message, "No match for your occasion or budget.")

    def test_mens_catalogue_types_are_not_reported_missing_from_the_active_subset(self):
        examples = [
            ("Watches", "accessory"), ("Shorts", "bottom"), ("Jackets", "outerwear"),
            ("Belts", "accessory"), ("Kurtas", "top"), ("Sunglasses", "accessory"),
        ]
        full = self.engine.cat_df[
            self.engine.cat_df["gender"].isin(["Men", "Unisex"])
        ]
        active = self.engine.cat_df[
            self.engine.cat_df["catalogue_source"].eq("current")
            & self.engine.cat_df["gender"].isin(["Men", "Unisex"])
        ]
        for article, slot in examples:
            with self.subTest(article=article):
                self.assertTrue(full["articleType"].eq(article).any())
                self.assertFalse(active["articleType"].eq(article).any())
                self.assertEqual(self.service._gaps("Men", {slot: {article}}), [])
                intent = self.parse(f"men's {article} for college", "Men")
                response = self.service.products(intent, slot, [article], [])
                self.assertNotIn(self.service._article_label(article).title(), response.catalogue_gaps)
                if not response.options:
                    self.assertEqual(response.message, "No match for your occasion or budget.")

    def test_catalogue_gaps_are_scoped_to_the_requested_item_and_pairings(self):
        intent = self.parse("women's skirt for a party", "Women")
        self.assertEqual(self.service.parse(
            BuildLookParseRequest(query="women's outfit for a party", gender="Women")
        ).catalogue_gaps, [])
        skirt = self.service.products(intent, "bottom", ["Skirts"], []).options[0].item
        pairings = self.service.pairings(intent, skirt.id, [skirt.id])
        relevant_titles = {category.title for category in pairings.categories}
        self.assertTrue(set(pairings.catalogue_gaps).issubset(relevant_titles))
        self.assertNotIn("Watches", pairings.catalogue_gaps)
        self.assertNotIn("Jackets", pairings.catalogue_gaps)

    def test_six_older_catalogue_types_fall_back_after_active_collection_is_checked(self):
        examples = [
            ("Women", "Tshirts", "top", "T-shirt", "casual wear"),
            ("Women", "Heels", "footwear", "heels", "a party"),
            ("Women", "Watches", "accessory", "watch", "casual wear"),
            ("Men", "Watches", "accessory", "watch", "casual wear"),
            ("Men", "Shorts", "bottom", "shorts", "casual wear"),
            ("Men", "Kurtas", "top", "kurta", "shaadi"),
        ]
        for gender, article, slot, prompt_type, occasion in examples:
            with self.subTest(gender=gender, article=article):
                audience = self.engine.cat_df["gender"].isin([gender, "Unisex"])
                current_rows = self.engine.cat_df[
                    self.engine.cat_df["catalogue_source"].eq("current")
                    & audience
                    & self.engine.cat_df["articleType"].eq(article)
                ]
                self.assertTrue(current_rows.empty, f"{article} unexpectedly exists in active collection")
                intent = self.parse(f"{gender.lower()}'s {prompt_type} for {occasion}", gender)
                response = self.service.products(intent, slot, [article], [])
                self.assertTrue(response.options, response.message)
                self.assertTrue(all(option.item.article_type == article for option in response.options))
                self.assertTrue(all(option.item.is_older_catalogue for option in response.options))
                self.assertTrue(all(option.item.price_is_estimate for option in response.options))

    def test_matching_active_products_prevent_mixing_in_older_rows(self):
        intent = self.parse("men's shirt for college", "Men")
        response = self.service.products(intent, "top", ["Shirts"], [])
        self.assertTrue(response.options)
        self.assertTrue(all(not option.item.is_older_catalogue for option in response.options))

    def test_pairings_and_complete_look_use_older_accessory_fallback(self):
        intent = self.parse("men's shirt for college", "Men", budget=50000)
        shirt = self.service.products(intent, "top", ["Shirts"], []).options[0].item
        pairings = self.service.pairings(intent, shirt.id, [shirt.id])
        watch = next(category for category in pairings.categories if category.key == "accessory:Watches")
        self.assertTrue(watch.options)
        self.assertTrue(all(option.item.is_older_catalogue for option in watch.options))

        skipped = [category.key for category in pairings.categories if category.key != "accessory:Watches"]
        with patch.object(self.engine, "score_pair_batch", return_value=np.array([0.9], dtype=np.float32)):
            complete = self.service.complete(CompleteBuildLookRequest(
                intent=intent,
                anchor_id=shirt.id,
                selected_ids=[shirt.id],
                skip_categories=skipped,
                accessory_mode="include",
            ))
        added_watch = next(item for item in complete.added_items if item.article_type == "Watches")
        self.assertTrue(added_watch.is_older_catalogue)
        self.assertTrue(added_watch.price_is_estimate)

    def test_swap_uses_older_catalogue_when_active_bottoms_are_excluded(self):
        active_men = self.engine.cat_df[
            self.engine.cat_df["catalogue_source"].eq("current")
            & self.engine.cat_df["gender"].isin(["Men", "Unisex"])
        ]
        jeans_id = int(active_men[active_men["articleType"].eq("Jeans")].iloc[0].id)
        shirt_id = int(active_men[active_men["articleType"].eq("Shirts")].iloc[0].id)
        active_bottom_ids = [
            int(value) for value in active_men.loc[active_men["slot"].eq("bottom"), "id"]
        ]
        _, _, candidates = self.engine.swap_item(
            gender="Men", occasion="casual", venue="general",
            allowed_usages=["casual", "smart_casual", "formal", "sports"],
            formality_target=2, budget_inr=50000,
            outfit_item_ids=[jeans_id, shirt_id], slot_to_swap="bottom",
            exclude_ids=active_bottom_ids, top_k=5, base_url="http://localhost:8000",
        )
        self.assertTrue(candidates)
        self.assertTrue(all(candidate.item.is_older_catalogue for candidate in candidates))
        self.assertTrue(all(candidate.item.price_is_estimate for candidate in candidates))

    def test_pair_scores_consult_every_selected_item(self):
        intent = self.parse("men's shirt for college", "Men")
        current = self.engine.cat_df[self.engine.cat_df.id.isin(list(self.engine.current_item_ids))]
        candidate_idx = current.index[current.slot.eq("bottom")][0]
        first, second = current.index[current.slot.eq("top")][:2]
        seen = []

        def fake_score(anchor_idx, candidates):
            seen.append(anchor_idx)
            return [0.9 if anchor_idx == first else 0.3]

        with patch.object(self.engine, "score_pair_batch", side_effect=fake_score):
            score = self.service._score(candidate_idx, [first, second], intent, "bottom")
        self.assertIn(first, seen)
        self.assertIn(second, seen)
        self.assertLess(score, 0.8)

    def test_complete_keeps_existing_picks_and_respects_budget(self):
        intent = self.parse("men's shirt for college", "Men", budget=5000)
        anchor = self.service.products(intent, "top", [], []).options[0].item
        result = self.service.complete(CompleteBuildLookRequest(
            intent=intent, anchor_id=anchor.id, selected_ids=[anchor.id], accessory_mode="auto"
        ))
        selected_ids = {item.id for item in result.selected_items}
        self.assertIn(anchor.id, selected_ids)
        self.assertLessEqual(result.total_inr, intent.budget_inr)
        self.assertLessEqual(sum(item.slot == "accessory" for item in result.selected_items), 2)
        self.assertFalse(any(item.article_type in {"Skirts", "Dresses", "Sarees", "Heels", "Earrings", "Bangle"} for item in result.selected_items))

    def test_complete_respects_an_explicit_skip(self):
        intent = self.parse("men's shirt for college", "Men", budget=5000)
        anchor = self.service.products(intent, "top", [], []).options[0].item
        result = self.service.complete(CompleteBuildLookRequest(
            intent=intent, anchor_id=anchor.id, selected_ids=[anchor.id], skip_categories=["bottom"]
        ))
        self.assertNotIn("bottom", {item.slot for item in result.added_items})

    def test_accessory_modes_use_different_match_thresholds(self):
        intent = self.parse("men's shirt for college", "Men", budget=50000)
        anchor = self.service.products(intent, "top", ["Shirts"], []).options[0].item
        current = self.engine.cat_df[
            self.engine.cat_df["id"].astype(int).isin(self.engine.current_item_ids)
            & self.engine.cat_df["gender"].isin(["Men", "Unisex"])
            & self.engine.cat_df["slot"].eq("accessory")
            & self.engine.cat_df["articleType"].isin(self.service.rules["gender_allowed_types"]["Men"]["accessory"])
        ]
        if current.empty:
            self.skipTest("current catalogue has no eligible men's accessories")
        with patch.object(self.engine, "score_pair_batch", return_value=np.array([0.5])):
            automatic = self.service.complete(CompleteBuildLookRequest(
                intent=intent, anchor_id=anchor.id, selected_ids=[anchor.id], accessory_mode="auto"
            ))
            included = self.service.complete(CompleteBuildLookRequest(
                intent=intent, anchor_id=anchor.id, selected_ids=[anchor.id], accessory_mode="include"
            ))
        self.assertFalse(any(item.slot == "accessory" for item in automatic.added_items))
        self.assertTrue(any(item.slot == "accessory" for item in included.added_items))
        self.assertLessEqual(sum(item.slot == "accessory" for item in included.selected_items), 2)

    def test_swap_candidates_respect_the_same_men_item_allowlist(self):
        frame = self.engine.cat_df[
            self.engine.cat_df["id"].astype(int).isin(self.engine.current_item_ids)
            & self.engine.cat_df["gender"].isin(["Men", "Unisex"])
        ]
        shirt_id = int(frame[frame.articleType.eq("Shirts")].iloc[0].id)
        jeans_id = int(frame[frame.articleType.eq("Jeans")].iloc[0].id)
        shoe_id = int(frame[frame.articleType.eq("Sandals")].iloc[0].id)
        _, _, candidates = self.engine.swap_item(
            gender="Men", occasion="casual", venue="general",
            allowed_usages=["casual", "smart_casual", "formal", "sports"],
            formality_target=2, budget_inr=50000, outfit_item_ids=[shirt_id, jeans_id, shoe_id],
            slot_to_swap="bottom", exclude_ids=[], top_k=5, base_url="http://localhost:8000",
        )
        self.assertTrue(candidates)
        self.assertTrue(all(item.item.article_type in {"Jeans", "Trousers", "Shorts", "Churidar", "Track Pants"} for item in candidates))

    def test_more_than_two_accessories_are_rejected(self):
        intent = self.parse("women's dress for a party", "Women", budget=50000)
        accessory_frame = self.engine.cat_df[
            self.engine.cat_df["id"].astype(int).isin(self.engine.current_item_ids)
            & self.engine.cat_df["gender"].isin(["Women", "Unisex"])
            & self.engine.cat_df["slot"].eq("accessory")
        ]
        ids = [int(value) for value in accessory_frame.id.head(3)]
        if len(ids) < 3:
            self.skipTest("current catalogue does not have three women's accessories")
        with self.assertRaises(HTTPException):
            self.service.pairings(intent, ids[0], ids)

    def test_100_held_out_requests_cover_both_genders_and_parse(self):
        from evaluate_build_look import evaluate

        report = evaluate()
        self.assertEqual(report["cases"], 100)
        self.assertEqual(report["gender_balance"], {"Men": 50, "Women": 50})
        self.assertEqual(report["failures"], [])


if __name__ == "__main__":
    unittest.main()
