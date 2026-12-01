"""Protect fast purchase-entry paths independently of the full Rakuten build."""
import sys
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import polish_home_design as design
import sharpen_home_value_prop as value
import improve_seo as seo


class ConversionFirstHomeTests(unittest.TestCase):
    def test_fast_categories_are_direct_links_and_not_form_gates(self):
        block = design.START
        self.assertIn('aria-label="買う商品が決まっている方の近道"', block)
        for route in ("laundry", "tissue", "toilet-paper"):
            self.assertIn('href="categories/' + route + '/"', block)
        self.assertNotIn('<form', block)
        self.assertNotIn('login', block.lower())

    def test_main_purchase_paths_stay_available(self):
        block = design.START
        self.assertIn('href="products/"', block)
        self.assertIn('href="categories/"', block)
        self.assertIn('href="#buy-judge"', block)

    def test_home_metadata_matches_actual_marketplace_scope_and_is_idempotent(self):
        fixtures = (
            ('日用品コスパ比較 | 楽天市場の単価を自動計算',
             'トイレットペーパー、ティッシュ、洗剤、水、コーヒーなどの日用品を、楽天市場の商品情報から単価換算して比較します。'),
            ('楽天の日用品を送料込みで比較・商品名から最安値検索 | 日用品コスパ比較', '楽天市場の日用品を1ロール・1箱・100g・100ml・1Lなどの単価で比較。さらに欲しい商品名から、送料込みで確認できた購入候補の最安値をリアルタイム検索できます。'),
        )
        for title, description in fixtures:
            with self.subTest(title=title), TemporaryDirectory() as directory:
                home = Path(directory) / "index.html"
                home.write_text(f'<html><head><title>{title}</title><meta name="description" content="{description}"></head><body><a href="products/">商品検索</a></body></html>', encoding="utf-8")
                with patch.object(seo, "HOME", home):
                    seo.improve_home()
                    result = home.read_text(encoding="utf-8")
                    self.assertIn('<title>日用品の価格比較｜楽天・Yahoo!の送料込み総額と単価 | 日用品コスパ比較</title>', result)
                    self.assertIn('同一商品・同じ販売数量を確認できた候補', result)
                    self.assertNotIn('最安値検索', result)
                    self.assertNotIn('リアルタイム検索', result)
                    self.assertIn('<a href="products/">商品検索</a>', result)
                    seo.improve_home()
                    self.assertEqual(home.read_text(encoding="utf-8"), result)

    def test_value_proposition_distinguishes_unit_and_checkout(self):
        source = Path(value.__file__).read_text(encoding="utf-8")
        self.assertIn("数量・単価・支払額を分けて表示", source)
        self.assertIn("数量不明の商品は順位に入れない", source)


if __name__ == "__main__":
    unittest.main()
