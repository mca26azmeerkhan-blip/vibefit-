import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

BACKEND = Path(__file__).parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from build_look import BuildLookService
from engine import VibeFitEngine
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


if __name__ == "__main__":
    unittest.main()
