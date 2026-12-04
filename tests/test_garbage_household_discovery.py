"""Reserve household discovery within the existing marketplace request budget."""
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from marketplace_seeds import extend_pool, needs_retail_search, retail_query

CATEGORY = 'garbage-bag-45l'
JANS = ['4580287290388', '4580287290081', '4580287313001', '4580287320153']


class HouseholdDiscoveryTest(unittest.TestCase):
    def test_household_search_not_disabled_by_bulk_pair_count(self):
        self.assertTrue(needs_retail_search(CATEGORY, False))
        self.assertTrue(needs_retail_search(CATEGORY, True))
        self.assertFalse(needs_retail_search('tissue', False))
        self.assertTrue(needs_retail_search('tissue', True))
        self.assertFalse(needs_retail_search('mask', True))
        queries = {retail_query(CATEGORY, day) for day in range(4)}
        self.assertEqual(len(queries), 4)
        for amount in (10, 30, 50, 100):
            self.assertTrue(any(f'{amount}枚' in q for q in queries))

    def exercise(self, protected, use_retail=True):
        calls, retail_calls = [], []
        rows = [{'productCode': jan, 'productName': '45L ポリ袋',
                 'salesItemCount': 1, 'reviewCount': 1} for jan in JANS]
        def quality(category, items, report):
            report[category] = {'reasons': {}}
            return []
        def listings(jan):
            calls.append(jan)
            return []
        def retail(query):
            retail_calls.append(query)
            return []
        with patch('marketplace_seeds.filter_items', side_effect=quality):
            result = extend_pool({}, {CATEGORY: []}, directory=lambda config, page: rows,
                                 listings=listings, normalize_item=lambda raw, config: {},
                                 categories={CATEGORY: {'name': '45L ゴミ袋', 'keyword': '45L'}},
                                 pause=lambda seconds: None, per_category=4,
                                 previous={CATEGORY: protected}, coverage={CATEGORY: 5},
                                 day=739954, retail=retail if use_retail else None)
        return calls, retail_calls, result

    def test_replace_one_speculative_lookup_preserving_previous_matches(self):
        prior = set(JANS[:2])
        normal, _, baseline = self.exercise(prior, False)
        calls, retail, stats = self.exercise(prior)
        self.assertEqual(len(retail), 1)
        self.assertTrue(prior.issubset(calls))
        self.assertEqual(len(calls) + len(retail), len(normal))
        self.assertEqual(stats['item_searches'], baseline['item_searches'])
        self.assertEqual(stats['product_searches'], baseline['product_searches'])

    def test_all_protected_skips_retail_without_extra_request(self):
        calls, retail, stats = self.exercise(set(JANS))
        self.assertEqual(set(calls), set(JANS))
        self.assertEqual(retail, [])
        self.assertEqual(stats['item_searches'], len(JANS))


if __name__ == '__main__':
    unittest.main()
