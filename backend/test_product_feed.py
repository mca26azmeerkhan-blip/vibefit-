import unittest
from datetime import date

from new_products.fetch_current_india import (
    _candidate,
    _parse_price,
    classify_product,
    colour_from_text,
)


class ProductFeedParsingTests(unittest.TestCase):
    def test_store_colours_map_to_engine_labels_without_losing_multicolour(self):
        self.assertEqual(colour_from_text("Teal Blue"), "Teal")
        self.assertEqual(colour_from_text("Navy Blue"), "Navy Blue")
        self.assertEqual(colour_from_text("Black and White"), "Multi")
        self.assertEqual(colour_from_text("Gold-Plated"), "Gold")
        self.assertEqual(colour_from_text("unlabelled shade"), "")

    def test_store_product_types_map_to_existing_slots(self):
        self.assertEqual(
            classify_product("Snitch", {"title": "Oversized Graphic T-shirt", "product_type": "Tshirts"}),
            ("top", "Tshirts"),
        )
        self.assertEqual(
            classify_product("Libas", {"title": "Purple Floral Saree", "product_type": "Sarees"}),
            ("onepiece", "Sarees"),
        )
        self.assertEqual(
            classify_product("Campus", {"title": "Men Running Shoes", "product_type": "Running Shoes"}),
            ("footwear", "Sports Shoes"),
        )
        self.assertEqual(
            classify_product("Lavie", {"title": "Dark Tan Hobo Bag", "product_type": "Hobo Bag"}),
            ("accessory", "Handbags"),
        )
        self.assertEqual(
            classify_product(
                "Zouk",
                {"title": "Mughal Motif Chain Wallet", "product_type": "Backpacks", "tags": ["Backpacks"]},
            ),
            ("accessory", "Wallets"),
        )
        self.assertIsNone(
            classify_product("Littlebox", {"title": "Top and Wide Leg Pants Co-Ord Set", "product_type": "Coords"})
        )

    def test_price_parser_keeps_only_whole_rupee_amounts(self):
        self.assertEqual(_parse_price("1,499.00"), 1499)
        self.assertIsNone(_parse_price("0.00"))
        self.assertIsNone(_parse_price("1,499.50"))
        self.assertIsNone(_parse_price("contact store"))

    def test_candidate_requires_current_available_product_and_skips_children(self):
        product = {
            "id": 7,
            "title": "Oversized Green Sweatshirt",
            "product_type": "Sweatshirts",
            "published_at": date.today().isoformat() + "T10:00:00+05:30",
            "handle": "oversized-green-sweatshirt",
            "tags": ["Men", "Streetwear"],
            "options": [{"name": "Color", "values": ["Green"]}],
            "variants": [{
                "id": 9, "title": "Green / M", "option1": "Green", "price": "1499.00",
                "available": True, "position": 1,
            }],
            "images": [{"src": "https://cdn.example/item.jpg", "variant_ids": []}],
        }
        candidate = _candidate("Snitch", "https://shop.example", product, {"top": {"Sweatshirts"}})
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["colour"], "Green")
        self.assertEqual(candidate["gender"], "Men")
        self.assertEqual(candidate["slot"], "top")

        sold_out = {**product, "variants": [{**product["variants"][0], "available": False}]}
        self.assertIsNone(_candidate("Snitch", "https://shop.example", sold_out, {"top": {"Sweatshirts"}}))
        child = {**product, "title": "Boy's Green Sweatshirt"}
        self.assertIsNone(_candidate("Snitch", "https://shop.example", child, {"top": {"Sweatshirts"}}))


if __name__ == "__main__":
    unittest.main()
