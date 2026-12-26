import json
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from pydantic import ValidationError

from schemas import TrendsResponse
from trends import TrendFeed, build_store_search_links, load_trend_feed


class TrendFeedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.feed_path = Path(__file__).parent / "trends.json"
        cls.feed = load_trend_feed(cls.feed_path)

    def test_curated_feed_has_required_fields_and_update_date(self):
        source = json.loads(self.feed_path.read_text(encoding="utf-8"))
        self.assertEqual(self.feed.last_updated.isoformat(), "2026-12-27")
        self.assertGreaterEqual(len(self.feed.trends), 5)
        self.assertEqual(len({trend.id for trend in self.feed.trends}), len(self.feed.trends))
        for trend in self.feed.trends:
            self.assertTrue(trend.name)
            self.assertIn(trend.gender, {"Men", "Women", "All"})
            self.assertTrue(trend.search_words)
            self.assertTrue(trend.occasion)
            self.assertLessEqual(trend.date_added, self.feed.last_updated)
            self.assertEqual(set(trend.store_links), {"Amazon", "Flipkart", "Myntra"})
        for item in source["trends"]:
            self.assertFalse({"price", "image", "image_url", "product_url"} & set(item))

    def test_each_store_url_is_a_search_for_the_curated_words(self):
        query = "oversized graphic tee & relaxed jeans"
        links = build_store_search_links([query])
        expected_hosts = {
            "Amazon": "www.amazon.in",
            "Flipkart": "www.flipkart.com",
            "Myntra": "www.myntra.com",
        }
        for store, url in links.items():
            parsed = urlparse(url)
            self.assertEqual(parsed.scheme, "https")
            self.assertEqual(parsed.netloc, expected_hosts[store])
            decoded = " ".join(
                value
                for values in parse_qs(parsed.query).values()
                for value in values
            )
            self.assertIn(query, decoded)

    def test_feed_rejects_duplicate_ids_and_future_added_dates(self):
        base = {
            "last_updated": "2026-12-27",
            "trends": [
                {
                    "id": "same-id",
                    "name": "Trend One",
                    "gender": "All",
                    "search_words": ["style query"],
                    "occasion": "casual",
                    "date_added": "2026-12-27",
                    "source_name": "Style report",
                    "source_url": "https://example.com/report",
                },
                {
                    "id": "same-id",
                    "name": "Trend Two",
                    "gender": "Women",
                    "search_words": ["another query"],
                    "occasion": "party",
                    "date_added": "2026-12-28",
                    "source_name": "Style report",
                    "source_url": "https://example.com/report",
                },
            ],
        }
        with self.assertRaises(ValidationError):
            TrendFeed.model_validate(base)

    def test_gender_is_required_and_constrained(self):
        data = json.loads(self.feed_path.read_text(encoding="utf-8"))
        data["trends"][0]["gender"] = "Anyone"
        with self.assertRaises(ValidationError):
            TrendFeed.model_validate(data)

    def test_feed_matches_api_response_schema(self):
        response = TrendsResponse.model_validate(self.feed.model_dump())
        self.assertEqual(response.last_updated, self.feed.last_updated)
        self.assertEqual(
            response.trends[0].store_links["Amazon"],
            self.feed.trends[0].store_links["Amazon"],
        )


if __name__ == "__main__":
    unittest.main()
