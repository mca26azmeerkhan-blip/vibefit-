import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

BACKEND = Path(__file__).parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from build_look import BuildLookService
from engine import VibeFitEngine, requested_items_from_prompt
from main import engine as api_engine, recommend as recommend_endpoint, swap as swap_endpoint
from schemas import BuildLookParseRequest, RecommendRequest, SwapRequest


class RequestUnderstandingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = VibeFitEngine(BACKEND / "vibefit_bundle", BACKEND / "images")
        cls.build_look = BuildLookService(cls.engine, "http://localhost:8000")

    def test_four_requested_item_prompts_keep_type_and_colour_per_item(self):
        cases = [
            ("shirt with a pants of blue colour", "Men", {"top": ("Shirts", None), "bottom": ("Trousers", "Blue")}),
            ("shirt with a pants of bule colour", "Men", {"top": ("Shirts", None), "bottom": ("Trousers", "Blue")}),
            ("need a skirt with black shoes", "Women", {"bottom": ("Skirts", None), "footwear": ("Casual Shoes", "Black")}),
            ("white shirt with blue pants", "Men", {"top": ("Shirts", "White"), "bottom": ("Trousers", "Blue")}),
        ]
        for query, gender, expected in cases:
            with self.subTest(query=query, gender=gender):
                intent, outfits = self.engine.recommend(
                    query, "http://localhost:8000", gender_override=gender,
                    budget_override=10000, n_outfits=1,
                )
                self.assertTrue(outfits)
                chosen = {item.slot: item for item in outfits[0].items}
                for slot, (article_type, colour) in expected.items():
                    self.assertEqual(chosen[slot].article_type, article_type)
                    if colour:
                        self.assertEqual(chosen[slot].base_color, colour)
                    self.assertTrue(chosen[slot].is_requested)
                self.assertLessEqual(outfits[0].total_inr, intent.budget_inr)
                self.assertIn(chosen[next(iter(expected))].article_type.lower(), outfits[0].styling_tip.lower())

    def test_blak_trowser_and_hinglish_shaadi_are_normalized(self):
        intent = self.engine.parse_intent(
            "need blak shoes with a trowser for shaadi", gender_override="Men"
        )
        requested = {item.slot: item for item in intent.requested_items}
        self.assertEqual(requested["footwear"].color, "Black")
        self.assertEqual(requested["bottom"].article_types, ["Trousers"])
        self.assertEqual(intent.venue, "wedding_hall")

    def test_white_shirt_blue_pants_is_exact_for_men_and_women(self):
        for gender in ("Men", "Women"):
            with self.subTest(gender=gender):
                _, outfits = self.engine.recommend(
                    "white shirt with blue pants", "http://localhost:8000",
                    gender_override=gender, budget_override=10000, n_outfits=1,
                )
                self.assertTrue(outfits)
                requested = {item.slot: item for item in outfits[0].items if item.is_requested}
                self.assertEqual((requested["top"].article_type, requested["top"].base_color), ("Shirts", "White"))
                self.assertEqual((requested["bottom"].article_type, requested["bottom"].base_color), ("Trousers", "Blue"))

    def test_build_look_pairings_keep_each_requested_colour_hard(self):
        intent = self.build_look.parse(BuildLookParseRequest(
            query="women black skirt with white top for party",
            gender="Women", budget_inr=10000,
        )).intent
        skirt_options = self.build_look.products(intent, "bottom", ["Skirts"], []).options
        self.assertTrue(skirt_options)
        self.assertTrue(all(option.item.base_color == "Black" for option in skirt_options))
        self.assertTrue(skirt_options[0].item.is_requested)
        pairings = self.build_look.pairings(intent, skirt_options[0].item.id, [skirt_options[0].item.id])
        top_options = next(category.options for category in pairings.categories if category.slot == "top")
        self.assertTrue(top_options)
        self.assertTrue(all(option.item.base_color == "White" for option in top_options))

    def test_missing_requested_colour_asks_instead_of_substituting(self):
        intent = self.build_look.parse(BuildLookParseRequest(
            query="purple trousers for men", gender="Men", budget_inr=10000,
        )).intent
        response = self.build_look.products(intent, "bottom", ["Trousers"], [])
        self.assertEqual(response.options, [])
        self.assertIn("purple trousers", response.message.lower())
        self.assertTrue(response.clarification_question)

        api_response = recommend_endpoint(
            RecommendRequest(query="purple trousers for men", gender="Men", budget_inr=10000, n_outfits=1),
            SimpleNamespace(base_url="http://localhost:8000/"),
        )
        self.assertEqual(api_response.outfits, [])
        self.assertIn("purple trousers", api_response.clarification_question.lower())

    def test_api_asks_gender_when_prompt_does_not_identify_it(self):
        response = recommend_endpoint(
            RecommendRequest(query="a shirt for office", budget_inr=5000, n_outfits=1),
            SimpleNamespace(base_url="http://localhost:8000/"),
        )
        self.assertIsNone(response.intent.gender)
        self.assertEqual(response.outfits, [])
        self.assertEqual(response.clarification_question, "Are you shopping for Men or Women?")

    def test_swap_keeps_requested_black_footwear_for_women(self):
        intent, outfits = self.engine.recommend(
            "need a skirt with black shoes", "http://localhost:8000",
            gender_override="Women", budget_override=10000, n_outfits=1,
        )
        self.assertTrue(outfits)
        shoe = next(item for item in outfits[0].items if item.slot == "footwear")
        _, _, candidates = self.engine.swap_item(
            gender=intent.gender, occasion=intent.occasion, venue=intent.venue,
            allowed_usages=intent.allowed_usages, formality_target=intent.formality_target,
            budget_inr=intent.budget_inr, outfit_item_ids=[item.id for item in outfits[0].items],
            slot_to_swap="footwear", exclude_ids=[shoe.id], top_k=5,
            base_url="http://localhost:8000", item_id_to_swap=shoe.id,
            requested_items=intent.requested_items,
        )
        self.assertTrue(candidates)
        self.assertTrue(all(candidate.item.base_color == "Black" for candidate in candidates))

    def test_men_and_women_swaps_keep_requested_blue_trousers(self):
        for gender in ("Men", "Women"):
            with self.subTest(gender=gender):
                intent, outfits = self.engine.recommend(
                    "white shirt with blue pants", "http://localhost:8000",
                    gender_override=gender, budget_override=10000, n_outfits=1,
                )
                outfit = outfits[0]
                trousers = next(item for item in outfit.items if item.slot == "bottom")
                _, _, candidates = self.engine.swap_item(
                    gender=intent.gender, occasion=intent.occasion, venue=intent.venue,
                    allowed_usages=intent.allowed_usages, formality_target=intent.formality_target,
                    budget_inr=intent.budget_inr, outfit_item_ids=[item.id for item in outfit.items],
                    slot_to_swap="bottom", exclude_ids=[], top_k=5,
                    base_url="http://localhost:8000", item_id_to_swap=trousers.id,
                    requested_items=intent.requested_items,
                )
                self.assertTrue(all(
                    candidate.item.article_type == "Trousers"
                    and candidate.item.base_color == "Blue"
                    for candidate in candidates
                ))
                if gender == "Men":
                    self.assertTrue(candidates)

    def test_swap_reports_when_no_exact_colour_alternative_exists(self):
        intent, outfits = api_engine.recommend(
            "white shirt with blue pants", "http://localhost:8000",
            gender_override="Women", budget_override=10000, n_outfits=1,
        )
        self.assertTrue(outfits)
        response = swap_endpoint(
            SwapRequest(
                gender="Women", occasion=intent.occasion, venue=intent.venue,
                formality_target=intent.formality_target, budget_inr=intent.budget_inr,
                allowed_usages=intent.allowed_usages,
                outfit_item_ids=[item.id for item in outfits[0].items],
                slot_to_swap="bottom",
                item_id_to_swap=next(item.id for item in outfits[0].items if item.slot == "bottom"),
                requested_items=intent.requested_items,
            ),
            SimpleNamespace(base_url="http://localhost:8000/"),
        )
        if not response.candidates:
            self.assertIn("change its colour", response.clarification_question)
        else:
            self.assertTrue(all(item.item.base_color == "Blue" for item in response.candidates))

    def test_shirt_looks_exclude_clogs_slides_and_unasked_special_jewellery(self):
        _, outfits = self.engine.recommend(
            "a shirt for an office day", "http://localhost:8000",
            gender_override="Men", budget_override=10000, n_outfits=1,
        )
        self.assertTrue(outfits)
        names = [item.name.lower() for item in outfits[0].items]
        footwear = next(item for item in outfits[0].items if item.slot == "footwear")
        self.assertIsNone(re.search(r"\b(?:clogs?|slides?)\b", footwear.name.lower()))
        self.assertFalse(any(re.search(r"\b(?:mangalsutra|anklet)\b", name) for name in names))

    def test_owned_shirt_is_yours_and_does_not_cost_or_count_as_requested(self):
        _, outfits = self.engine.recommend(
            "i have blue shirt, what can I wear with it",
            "http://localhost:8000", gender_override="Men",
            budget_override=10000, n_outfits=1,
        )
        self.assertTrue(outfits)
        owned = next(item for item in outfits[0].items if item.article_type == "Shirts")
        self.assertTrue(getattr(owned, "is_owned", False), "I have must identify a wardrobe item")
        self.assertFalse(owned.is_requested)
        self.assertEqual(owned.price_inr, 0)
        self.assertEqual(outfits[0].total_inr, sum(item.price_inr for item in outfits[0].items))

        _, typo_outfits = self.engine.recommend(
            "i have bule shirt tell me the things i can wear with it",
            "http://localhost:8000", gender_override="Men",
            budget_override=10000, n_outfits=1,
        )
        typo_owned = next(item for item in typo_outfits[0].items if item.article_type == "Shirts")
        self.assertTrue(typo_owned.is_owned)
        self.assertEqual(typo_owned.base_color, "Blue")
        self.assertFalse(typo_owned.is_requested)
        self.assertEqual(typo_owned.price_inr, 0)

    def test_owned_jeans_are_not_priced_and_the_suggested_top_is_not_requested(self):
        _, outfits = self.engine.recommend(
            "i have blue jeans what top to wear",
            "http://localhost:8000", gender_override="Women",
            budget_override=10000, n_outfits=1,
        )
        self.assertTrue(outfits)
        jeans = next(item for item in outfits[0].items if item.article_type == "Jeans")
        top = next(item for item in outfits[0].items if item.slot == "top")
        self.assertTrue(getattr(jeans, "is_owned", False))
        self.assertEqual(jeans.price_inr, 0)
        self.assertFalse(top.is_requested, "a suggested top must not be tagged as user-requested")

    def test_owned_black_skirt_is_not_priced_and_gets_appropriate_pairings(self):
        intent, outfits = self.engine.recommend(
            "i have a black skirt, what goes with it",
            "http://localhost:8000", gender_override="Women",
            budget_override=10000, n_outfits=1,
        )
        self.assertTrue(outfits)
        skirt = next(item for item in outfits[0].items if item.article_type == "Skirts")
        self.assertTrue(skirt.is_owned)
        self.assertEqual(skirt.base_color, "Black")
        self.assertEqual(skirt.price_inr, 0)
        self.assertFalse(skirt.is_requested)
        self.assertTrue(any(item.slot == "top" for item in outfits[0].items))
        self.assertLessEqual(outfits[0].total_inr, intent.budget_inr)

    def test_without_skirt_blocks_it_from_looks_pairings_and_swaps(self):
        _, outfits = self.engine.recommend(
            "pink top without skirt", "http://localhost:8000",
            gender_override="Women", budget_override=10000, n_outfits=1,
        )
        self.assertTrue(outfits)
        self.assertTrue(all(item.article_type != "Skirts" for item in outfits[0].items))
        parsed = self.build_look.parse(BuildLookParseRequest(
            query="pink top without skirt", gender="Women", budget_inr=10000,
        )).intent
        tops = self.build_look.products(parsed, "top", ["Tops"], []).options
        self.assertTrue(tops)
        pairs = self.build_look.pairings(parsed, tops[0].item.id, [tops[0].item.id])
        self.assertTrue(all(
            option.item.article_type != "Skirts"
            for category in pairs.categories for option in category.options
        ))
        intent, outfits = self.engine.recommend(
            "pink top without skirt", "http://localhost:8000",
            gender_override="Women", budget_override=10000, n_outfits=1,
        )
        current_bottom = next(item for item in outfits[0].items if item.slot == "bottom")
        swapped = swap_endpoint(
            SwapRequest(
                gender="Women", occasion=intent.occasion, venue=intent.venue,
                formality_target=intent.formality_target, budget_inr=10000,
                allowed_usages=intent.allowed_usages,
                outfit_item_ids=[item.id for item in outfits[0].items],
                slot_to_swap="bottom", item_id_to_swap=current_bottom.id,
                requested_items=intent.requested_items,
                excluded_article_types=["Skirts"],
            ),
            SimpleNamespace(base_url="http://localhost:8000/"),
        )
        self.assertTrue(all(candidate.item.article_type != "Skirts" for candidate in swapped.candidates))

    def test_gender_semantics_block_kurtis_for_men_even_when_catalogue_says_women(self):
        _, outfits = self.engine.recommend(
            "kurta for shaadi", "http://localhost:8000",
            gender_override="Men", budget_override=10000, n_outfits=1,
        )
        self.assertTrue(all(
            item.gender in {"Men", "Unisex"} and item.article_type != "Kurtis"
            for outfit in outfits for item in outfit.items
        ))
        _, women_outfits = self.engine.recommend(
            "kurti for shaadi", "http://localhost:8000",
            gender_override="Women", budget_override=10000, n_outfits=1,
        )
        self.assertTrue(all(
            item.gender in {"Women", "Unisex"}
            for outfit in women_outfits for item in outfit.items
        ))

    def test_gender_guard_rejects_wrongly_labelled_gendered_catalogue_rows(self):
        import pandas as pd

        men_bad = pd.DataFrame([{
            "gender": "Men", "articleType": "Kurtis", "slot": "top",
            "productDisplayName": "Kurti incorrectly labelled Men",
        }])
        women_bad = pd.DataFrame([{
            "gender": "Women", "articleType": "Sherwani", "slot": "outerwear",
            "productDisplayName": "Sherwani incorrectly labelled Women",
        }])
        self.assertTrue(self.engine._gender_catalogue_frame(men_bad, "Men").empty)
        self.assertTrue(self.engine._gender_catalogue_frame(women_bad, "Women").empty)

    def test_hinglish_colour_words_are_exact_per_item(self):
        expected = {"kala": "Black", "neela": "Blue", "safed": "White", "lal": "Red", "hara": "Green", "peela": "Yellow"}
        for word, color in expected.items():
            with self.subTest(word=word):
                items = requested_items_from_prompt(f"mujhe {word} kurta chahiye")
                self.assertTrue(items)
                self.assertEqual(items[0].color, color)

    def test_hinglish_black_kurta_does_not_infer_a_sports_occasion(self):
        response = recommend_endpoint(
            RecommendRequest(
                query="mujhe kala kurta chahiye", gender="Men",
                budget_inr=10000, n_outfits=1,
            ),
            SimpleNamespace(base_url="http://localhost:8000/"),
        )
        self.assertEqual(response.intent.occasion, "casual")
        if response.outfits:
            kurta = next(item for item in response.outfits[0].items if item.slot == "top")
            self.assertEqual(kurta.article_type, "Kurtas")
            self.assertEqual(kurta.base_color, "Black")
        else:
            self.assertIn("no black kurta", (response.clarification_question or "").lower())

    def test_item_price_band_filters_each_requested_product_and_reports_nearest(self):
        parsed = self.build_look.parse(BuildLookParseRequest(
            query="women skirt between 500 and 1000", gender="Women", budget_inr=5000,
        )).intent
        skirt = next(item for item in parsed.requested_items if item.slot == "bottom")
        self.assertEqual(getattr(skirt, "min_price_inr", None), 500)
        self.assertEqual(getattr(skirt, "max_price_inr", None), 1000)
        self.assertEqual(parsed.budget_inr, 5000, "item range must not replace the outfit budget")
        response = self.build_look.products(parsed, "bottom", ["Skirts"], [])
        self.assertTrue(response.options)
        self.assertTrue(all(500 <= option.item.price_inr <= 1000 for option in response.options))

        no_match = self.build_look.parse(BuildLookParseRequest(
            query="women skirt between 501 and 502", gender="Women", budget_inr=5000,
        )).intent
        nearest = self.build_look.products(no_match, "bottom", ["Skirts"], [])
        self.assertFalse(nearest.options)
        self.assertIn("nearest", (nearest.message or "").lower())
        self.assertRegex(nearest.message or "", r"\d")

        api_response = recommend_endpoint(
            RecommendRequest(query="women skirt between 500 and 1000", gender="Women", budget_inr=5000, n_outfits=1),
            SimpleNamespace(base_url="http://localhost:8000/"),
        )
        self.assertTrue(api_response.outfits)
        api_skirt = next(item for item in api_response.outfits[0].items if item.slot == "bottom")
        self.assertEqual(api_skirt.article_type, "Skirts")
        self.assertTrue(500 <= api_skirt.price_inr <= 1000)

    def test_vague_request_asks_for_occasion_but_item_request_only_asks_gender(self):
        try:
            response = recommend_endpoint(
                RecommendRequest(query="something nice", gender="Men", budget_inr=5000, n_outfits=1),
                SimpleNamespace(base_url="http://localhost:8000/"),
            )
        except Exception as exc:
            self.fail(f"vague request should return an occasion question, got {exc}")
        self.assertTrue(response.clarification_question)
        self.assertIn("occasion", response.clarification_question.lower())
        item_without_gender = recommend_endpoint(
            RecommendRequest(query="blue shirt", budget_inr=5000, n_outfits=1),
            SimpleNamespace(base_url="http://localhost:8000/"),
        )
        self.assertEqual(
            item_without_gender.clarification_question,
            "Are you shopping for Men or Women?",
        )
        build_vague = self.build_look.parse(BuildLookParseRequest(
            query="something nice", budget_inr=5000,
        ))
        self.assertEqual(build_vague.clarification_question, "What occasion are you dressing for?")


if __name__ == "__main__":
    unittest.main()
