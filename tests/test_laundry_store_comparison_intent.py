"""Regression checks for query-intent guidance without invented store rankings."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import improve_purchase_pages as pages


class StoreComparisonIntentTests(unittest.TestCase):
    def test_laundry_explains_how_to_compare_without_store_rank(self):
        with patch.object(pages, "filter_items", return_value=[]):
            result = pages.price_answer("laundry", {"items": []})
        self.assertIn("store-comparison-method", result)
        self.assertIn("店頭では税込価格", result)
        self.assertIn("店頭価格や在庫は取得していません", result)
        self.assertIn("店舗別の最安順位は表示できません", result)
        self.assertNotIn("実店舗ランキング1位", result)
        self.assertNotIn("このページは楽天の取得済み商品を比較しています", result)
        self.assertIn("楽天の単価ランキング：", result)
        self.assertIn("楽天・Yahoo!の送料込み比較：", result)
        self.assertIn("同じ容量・販売個数で両モールの送料込み価格を確認できた商品だけ", result)
        self.assertIn("掲載がある場合", result)
        self.assertIn("店頭価格の手入力比較：", result)
        self.assertIn('href="#laundry">楽天の単価ランキング', result)
        self.assertIn('href="../../products/">商品名から楽天・Yahoo!の比較候補', result)
        self.assertIn('href="../../#exact-store-compare"', result)

    def test_seo_guide_distinguishes_ranking_marketplace_and_manual_store(self):
        from improve_category_seo import seo_section
        for unit in ("100g", "100ml"):
            result = seo_section("laundry", "洗濯洗剤", "洗濯洗剤", unit)
            self.assertIn(f"<strong>{unit}あたり</strong>", result)
            self.assertIn("楽天・Yahoo!の横断比較", result)
            self.assertIn("ご自身で入力した税込価格", result)
            self.assertIn("店頭価格や在庫の自動取得はしていません", result)
        self.assertNotIn("楽天・Yahoo!の横断比較", seo_section("tissue", "ティッシュ", "ティッシュ", "100組"))

    def test_toilet_paper_scope_and_ten_metre_formula(self):
        from improve_category_seo import seo_section
        with patch.object(pages, "filter_items", return_value=[]):
            result = pages.price_answer("toilet-paper", {"items": []})
        for label in ("楽天の単価ランキング：", "楽天・Yahoo!の送料込み比較：", "店頭価格の手入力比較："):
            self.assertIn(label, result)
        self.assertIn("支払総額 ÷（1ロールの長さ × ロール数）× 10", result)
        self.assertIn("計算例（実売価格ではありません）", result)
        self.assertIn("店頭価格や在庫は取得していません", result)
        self.assertIn('href="../../products/">商品名から楽天・Yahoo!の比較候補', result)
        seo = seo_section("toilet-paper", "トイレットペーパー", "トイレットペーパー", "シングル・ダブル別の10m")
        self.assertIn("重ね数・1ロールの長さ・販売個数が一致", seo)
        self.assertIn("商品名を指定して楽天・Yahoo!の比較候補を検索", seo)

    def test_other_categories_do_not_get_laundry_guidance(self):
        with patch.object(pages, "filter_items", return_value=[]):
            result = pages.price_answer("tissue", {"items": []})
        self.assertNotIn("store-comparison-method", result)


if __name__ == "__main__":
    unittest.main()
