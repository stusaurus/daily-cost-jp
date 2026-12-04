"""Regression coverage for exact packs, money, and optional Yahoo failure."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import quote, urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from marketplace_comparison import ANCHOR, MAIN, NAV_MARKER, PRODUCTS, apply, comparison_rows, select
from marketplace_offers import package_quantity, price_unit, rakuten_offer, yahoo_offer
from marketplace_rakuten import exact_rakuten_row, refresh_exact
from yahoo_shopping import YahooShopping, YahooUnavailable, affiliate_config

PRODUCT = PRODUCTS["laundry"][0]
TITLE = f"アタックZERO 部屋干し つめかえ 2000g×3袋 {PRODUCT.jan}"
CREDENTIAL = "https://ck.jp.ap.valuecommerce.com/servlet/referral?sid=100&pid=200&vc_url="
YAHOO_ITEM = "teststore_attack-3"
YAHOO_URL = CREDENTIAL + quote("https://store.shopping.yahoo.co.jp/teststore/attack-3.html", safe="")
RAKUTEN_ITEM = "examplestore:10000001"
RAKUTEN_URL = "https://hb.afl.rakuten.co.jp/hgc/path/?" + urlencode({
    "pc": "https://item.rakuten.co.jp/examplestore/attack-3/",
    "m": "http://m.rakuten.co.jp/examplestore/i/10000001/",
})
NOW = datetime(2026, 11, 25, 6, tzinfo=timezone.utc)


def rakuten(**fields):
    return {"category_id": "laundry", "quality_version": 1, "name": TITLE, "price": 7200,
            "sale_quantity_label": "2000g×3個", "postage": "送料込み",
            "url": RAKUTEN_URL, "item_code": RAKUTEN_ITEM, "shop": '楽天 <店>'} | fields


def yahoo(**fields):
    return {"janCode": PRODUCT.jan, "name": TITLE, "price": 6900, "priceLabel": {"taxable": True},
            "inStock": True, "condition": "new", "code": YAHOO_ITEM, "url": YAHOO_URL,
            "seller": {"name": "Yahoo! 店"}, "shipping": {"code": 2}} | fields


class MockYahoo(YahooShopping):
    def __init__(self, hits=None, fails=False):
        super().__init__("private-app-id", CREDENTIAL)
        self.hits = [yahoo()] if hits is None else hits
        self.fails = fails

    def search(self, *, jan, shipping=None, results=50):
        if self.fails:
            raise YahooUnavailable("http_503")
        return self.hits if jan == PRODUCT.jan else []


class MarketplaceTest(unittest.TestCase):
    def test_laundry_product_index_links_to_exact_pack_without_new_ads(self):
        from bs4 import BeautifulSoup
        from marketplace_comparison import render
        from marketplace_offers import Offer
        r = Offer("rakuten", "r", "R店", 7200, 0, RAKUTEN_URL)
        y = Offer("yahoo", "y", "Y店", 6900, 0, YAHOO_URL)
        unknown = Offer("yahoo", "y2", "Y店", 6900, None, YAHOO_URL)
        groups = [(PRODUCT, 3, (r, y)), (PRODUCT, 6, (r, unknown)),
                  (PRODUCT, 1, (r, Offer("yahoo", "y3", "Y店", 7200, 0, YAHOO_URL)))]
        doc = BeautifulSoup(render("laundry", groups, NOW, NOW), "html.parser")
        index = doc.select_one(".marketplace-product-index")
        self.assertIn("3件", index.summary.get_text())
        links = index.select("a")
        self.assertEqual(len(links), 3)
        for link, card in zip(links, doc.select(".marketplace-product")):
            self.assertEqual(link["href"], "#" + card.h3["id"])
            self.assertIn(card.h3.get_text(), link.get_text())
            self.assertNotIn("target", link.attrs)
        self.assertIn("差額 ¥300", links[0].get_text())
        self.assertIn("送料が未確定", links[1].get_text())
        self.assertNotIn("が安い", links[1].get_text())
        self.assertIn("購入総額は同じ", links[2].get_text())
        self.assertEqual(len(doc.select("a.marketplace-buy")), 6)
        self.assertNotIn("marketplace-product-index", render("laundry", groups[:1], NOW, NOW))
        self.assertNotIn("marketplace-product-index", render("dish", groups, NOW, NOW))

    def test_checks_jan_and_does_not_convert_mass_to_volume(self):
        self.assertEqual(package_quantity("laundry", TITLE, PRODUCT), 3)
        self.assertEqual(package_quantity("laundry", TITLE.replace("2000g", "2kg"), PRODUCT), 3)
        rejected = [
            TITLE.replace("2000g", "2000ml"), TITLE.replace("2000g", "2300g"),
            TITLE.replace("部屋干し", "ドラム式専用"), TITLE + " ドラム式専用",
            TITLE + " サイズが選べる", TITLE + " ×2セット", TITLE + " + 1袋",
            TITLE.replace("2000g×3袋", "2000g まとめ買い"), TITLE + " 1ケース",
        ]
        for title in rejected:
            with self.subTest(title=title):
                self.assertIsNone(package_quantity("laundry", title, PRODUCT))
        self.assertIsNone(rakuten_offer("laundry", rakuten(name=TITLE.replace(PRODUCT.jan, "")), PRODUCT))
        self.assertIsNone(rakuten_offer("laundry", rakuten(sale_quantity_label="2000g×2個"), PRODUCT))
        self.assertIsNone(rakuten_offer("laundry", rakuten(item_code="examplestore:10000009"), PRODUCT))

    def test_softener_requires_the_same_pack_and_volume(self):
        product = PRODUCTS["softener"][0]
        name = f"P&G さらさ 柔軟剤 つめかえ用 1350ml×6袋 {product.jan}"
        self.assertEqual(package_quantity("softener", name, product), 6)
        self.assertIsNone(package_quantity("softener", name.replace("1350ml", "1350g"), product))
        self.assertIsNone(package_quantity("softener", name + "×2箱", product))
        self.assertIsNone(package_quantity("softener", name.replace("柔軟剤", "洗濯洗剤"), product))

    def test_dish_refill_requires_the_orange_variant_and_exact_capacity(self):
        product = PRODUCTS["dish"][0]
        title = f"キュキュット 食器用洗剤 オレンジの香り 詰替え用 1380mL×2個 {product.jan}"
        self.assertEqual(package_quantity("dish", title, product), 2)
        self.assertIsNone(package_quantity("dish", title.replace("1380mL", "770mL"), product))
        self.assertIsNone(package_quantity("dish", title.replace("オレンジ", "マスカット"), product))
        self.assertIsNone(package_quantity("dish", title + " マスカットも選べる", product))
        self.assertIsNone(package_quantity("dish", title + " 本体同梱", product))

    def test_toilet_refill_rejects_other_fragrances_and_body_bottle(self):
        product = PRODUCTS["toilet-cleaner"][0]
        title = f"トイレマジックリン 消臭・洗浄スプレー エレガントローズの香り つめかえ用 300mL {product.jan}"
        self.assertEqual(package_quantity("toilet-cleaner", title, product), 1)
        self.assertEqual(package_quantity("toilet-cleaner", title + "×2袋", product), 2)
        self.assertIsNone(package_quantity("toilet-cleaner", title + " 本体（別容量）", product))
        self.assertIsNone(package_quantity("toilet-cleaner", title.replace("ローズ", "シトラス"), product))

    def test_tissue_abbreviated_outer_pack_is_not_silently_a_single_pack(self):
        from marketplace_offers import Product
        profile = Product("4971633004184", "エルモア ティシュー 200組 5箱", 5, "箱", (), "", tissue_pairs=200)
        title = "エルモア ティッシュペーパー 200組 5箱 12P 58147 ボックスティッシュ ティシュー ペーパー コストコ 箱 日用品 衛生"
        self.assertIsNone(package_quantity("tissue", title, profile))
        for suffix in ("5箱12P", "５箱 １２Ｐ", "5箱×12P", "5箱 12p"):
            self.assertIsNone(package_quantity("tissue", f"エルモア ティシュー 200組 {suffix}", profile))
        self.assertEqual(package_quantity("tissue", "エルモア ティシュー 200組 5箱", profile), 1)
        self.assertEqual(package_quantity("tissue", "エルモア ティシュー 200組 5箱×12パック", profile), 12)
        self.assertEqual(package_quantity("tissue", "エルモア ティシュー 200組 5箱 P5倍", profile), 1)

    def test_counted_packs_require_total_length_and_matching_sheet_count(self):
        roll = PRODUCTS["toilet-paper"][0]
        title = "スコッティ フラワーパック 3倍長持ち トイレットペーパー ダブル 75m×12ロール"
        self.assertEqual(package_quantity("toilet-paper", title, roll), 1)
        self.assertIsNone(package_quantity("toilet-paper", title.replace("75m", "50m"), roll))
        self.assertIsNone(package_quantity("toilet-paper", title.replace("ダブル", "シングル"), roll))
        self.assertIsNone(package_quantity("toilet-paper", title.replace("ダブル", ""), roll))
        self.assertIsNone(package_quantity("toilet-paper", title + "×2個×3箱", roll))
        self.assertEqual(price_unit("toilet-paper", roll), (10, 75, "10m"))
        tissue = PRODUCTS["tissue"][0]
        title = "スコッティ ティッシュ 200組 400枚 5箱×12パック 計60箱"
        self.assertEqual(package_quantity("tissue", title, tissue), 12)
        self.assertIsNone(package_quantity("tissue", title.replace("60箱", "48箱"), tissue))
        self.assertIsNone(package_quantity("tissue", title.replace("400枚", "320枚"), tissue))
        self.assertEqual(price_unit("tissue", tissue), (100, 200, "100組"))
        self.assertEqual(price_unit("water", PRODUCTS["water"][0]), (1000, 1, "1L"))

    def test_bottles_inside_cases_and_kitchen_roll_dimensions(self):
        water = PRODUCTS["water"][0]
        title = "温泉水99 天然水 1.9Lペットボトル×2箱（12本）"
        self.assertEqual(package_quantity("water", title, water), 12)
        self.assertEqual(package_quantity("water", title.replace("×2箱（12本）", "×12本"), water), 12)
        self.assertIsNone(package_quantity("water", title.replace("12本", "24本"), water))
        crystal = PRODUCTS["water"][1]
        title = "クリスタルガイザー エコボトル 正規輸入品 500ml×48本"
        self.assertEqual(package_quantity("water", title, crystal), 48)
        self.assertIsNone(package_quantity("water", title.replace("正規輸入品", "並行輸入"), crystal))
        body = PRODUCTS["body-soap"][0]
        title = "花王 ビオレu ボディウォッシュ 業務用 10L"
        self.assertEqual(package_quantity("body-soap", title, body), 1)
        self.assertIsNone(package_quantity("body-soap", title + " 泡タイプ", body))
        kitchen = PRODUCTS["kitchen-paper"][0]
        title = "花王 シェフ キッチンペーパー たっぷり吸収 M 100枚×2ロール×6袋"
        self.assertEqual(package_quantity("kitchen-paper", title, kitchen), 6)
        self.assertEqual(price_unit("kitchen-paper", kitchen), (1, 1, "1枚"))
        self.assertIsNone(package_quantity("kitchen-paper", title.replace("100枚×2", "50枚×4"), kitchen))
        self.assertIsNone(package_quantity("kitchen-paper", title + "×2ケース", kitchen))

    def test_verified_merchant_record_requires_matching_urls_and_independent_quantity(self):
        tissue = PRODUCTS["tissue"][0]
        pc = "https://item.rakuten.co.jp/kyoto23/10001789/"
        mobile = "http://m.rakuten.co.jp/kyoto23/i/10001789/"
        url = "https://hb.afl.rakuten.co.jp/hgc/path/?" + urlencode({"pc": pc, "m": mobile})
        row = rakuten(category_id="tissue", item_code="kyoto23:10001789", url=url,
                      sale_quantity_label="5箱×12パック",
                      name="スコッティ ティッシュ 200組 400枚 5箱×12パック")
        self.assertEqual(rakuten_offer("tissue", row, tissue)[0], 12)
        self.assertIsNone(rakuten_offer("tissue", row | {"url": url.replace("10001789%2F", "10001788%2F", 1)}, tissue))
        self.assertIsNone(rakuten_offer("tissue", row | {"name": row["name"] + " 4901301440815"}, tissue))
        self.assertIsNone(rakuten_offer("tissue", row | {"sale_quantity_label": "5箱×6パック"}, tissue))

    def test_exact_lookup_does_not_admit_separate_shipping_or_unavailable_products(self):
        profile = PRODUCTS["coffee"][0]
        code, item_path = profile.rakuten_evidence[0]
        shop, item_id = code.split(":")
        link = "https://hb.afl.rakuten.co.jp/hgc/test/?" + urlencode({
            "pc": "https://item.rakuten.co.jp" + item_path + "/",
            "m": f"http://m.rakuten.co.jp/{shop}/i/{item_id}/",
        })
        title = "UCC 職人の珈琲 深いコクのスペシャルブレンド 粉 280g×6個"
        item = {"itemName": title, "itemCode": code, "itemPrice": 5472, "postageFlag": 0, "availability": 1,
                "affiliateUrl": link, "shopName": "楽天のテスト店舗", "itemCaption": "レギュラーコーヒー（粉）"}
        row = exact_rakuten_row("coffee", code, item, profile)
        self.assertEqual(rakuten_offer("coffee", row, profile)[0], 6)
        self.assertAlmostEqual(row["unit_price"], 5472 / 16.8)
        for changes in ({"postageFlag": 1}, {"availability": 0}, {"itemCode": "other:10000000"},
                        {"itemCaption": "沖縄への送料は別途料金です"}, {"itemCaption": "個人宅届け不可"},
                        {"itemCaption": "法人（会社・企業）様限定"}, {"itemName": title + " 挽き方が選べる"},
                        {"itemName": title.replace("280g", "240g")}, {"itemName": title + "×2ケース"}):
            self.assertIsNone(exact_rakuten_row("coffee", code, item | changes, profile))
        fresh, status = refresh_exact("coffee", [profile], fetch=lambda _: [{"Item": item}])
        self.assertEqual((fresh, status), ([row], "ok"))
        from validate_product_quality import valid_exact_marketplace_link
        coverage = {"coffee": {"status": "available", "rakuten_exact_sources": [
            {"item_code": code, "name": title, "price": 5472, "url_sha256": sha256(link.encode()).hexdigest()}
        ]}}
        attrs = {"data-category-id": "coffee", "data-marketplace": "rakuten", "target": "_blank",
                 "class": "marketplace-buy", "rel": "sponsored nofollow noopener", "href": link,
                 "data-marketplace-item": code}
        self.assertTrue(valid_exact_marketplace_link(attrs, "categories/coffee/index.html", coverage))
        self.assertFalse(valid_exact_marketplace_link(attrs, "index.html", coverage))
        self.assertFalse(valid_exact_marketplace_link(attrs | {"href": link + "&other=1"},
                                                      "categories/coffee/index.html", coverage))
        # A listing that fails the exact refresh cannot fall back to the broad-category price.
        self.assertEqual(comparison_rows("coffee", [row], [profile], exact_refresh=lambda *_: ([], "http_503")),
                         ([], [], "http_503"))

    def test_mask_rejects_variants_and_different_quantities(self):
        profile = PRODUCTS["mask"][0]
        title = "フィッティ 7DAYSマスク EXプラス ホワイト ふつう 60枚入"
        self.assertEqual(package_quantity("mask", title, profile), 1)
        self.assertEqual(package_quantity("mask", title + "×2箱", profile), 2)
        for variant in ("小さめも選択可", "子ども用", "ピンク", "大きめ", "×2箱×2ケース"):
            self.assertIsNone(package_quantity("mask", title + " " + variant, profile))
        self.assertIsNone(package_quantity("mask", title.replace("60枚", "40枚"), profile))
        self.assertEqual(price_unit("mask", profile), (1, 1, "1枚"))

    def test_yahoo_description_restrictions_are_not_household_offers(self):
        client = MockYahoo()
        for field in ("headLine", "description"):
            for value in ("個人宅届け不可", "法人（会社・企業）様限定"):
                reasons = __import__("collections").Counter()
                self.assertIsNone(yahoo_offer("laundry", yahoo(**{field: value}), PRODUCT,
                                              client.affiliate_link, rejection_reasons=reasons))
                self.assertEqual(reasons["yahoo_restricted_purchase"], 1)
        self.assertIsNotNone(yahoo_offer("laundry", yahoo(description="業務用・個人宅配送可"),
                                         PRODUCT, client.affiliate_link))

    def test_yahoo_item_and_affiliate_identity(self):
        client = MockYahoo()
        for data in (yahoo(janCode="4901301466235"), yahoo(inStock=False), yahoo(condition="used"),
                     yahoo(priceLabel=None), yahoo(priceLabel={"taxable": False}), yahoo(price=True),
                     yahoo(url=YAHOO_URL.replace("sid=100", "sid=300")),
                     yahoo(url=YAHOO_URL.replace("attack-3.html", "attack-4.html")),
                     yahoo(url=YAHOO_URL.replace("store.shopping.yahoo.co.jp", "store.shopping.yahoo.co.jp.evil.test")),
                     yahoo(url=YAHOO_URL.replace("https%3A", "http%3A")),
                     yahoo(url=YAHOO_URL + "&vc_url=overwritten"),
                     yahoo(url=YAHOO_URL + "&unexpected=private-app-id")):
            self.assertIsNone(yahoo_offer("laundry", data, PRODUCT, client.affiliate_link))
        self.assertIsNotNone(yahoo_offer("laundry", yahoo(), PRODUCT, client.affiliate_link))
        self.assertEqual(affiliate_config(quote(CREDENTIAL, safe=""))[0], CREDENTIAL)
        self.assertEqual(affiliate_config(CREDENTIAL.removesuffix("&vc_url="))[0], CREDENTIAL)
        with self.assertRaisesRegex(YahooUnavailable, "^affiliate_config_format$"):
            affiliate_config("200")

    def test_yahoo_offer_diagnostics_preserve_results_and_report_specific_gates(self):
        from collections import Counter
        client = MockYahoo()
        cases = [
            (yahoo(), {}),
            (yahoo(inStock=False), {"yahoo_stock_unconfirmed": 1}),
            (yahoo(condition="used"), {"yahoo_new_condition_unconfirmed": 1}),
            (yahoo(price=True, priceLabel=None), {"yahoo_price_unconfirmed": 1, "yahoo_tax_inclusion_unconfirmed": 1}),
            (yahoo(seller=None), {"yahoo_shop_unconfirmed": 1}),
            (yahoo(url=YAHOO_URL.replace("sid=100", "sid=300")), {"yahoo_affiliate_link_unconfirmed": 1}),
            (yahoo(shipping={"code": 3}), {"yahoo_free_shipping_unconfirmed": 1}),
            (yahoo(description="北海道・沖縄・離島は別途送料が必要です。"), {"yahoo_conditional_shipping_text": 1}),
            (yahoo(shipping=None, description="北海道・沖縄・離島は別途送料が必要です。"),
             {"yahoo_free_shipping_unconfirmed": 1, "yahoo_conditional_shipping_text": 1}),
        ]
        for hit, expected in cases:
            with self.subTest(expected=expected):
                reasons = Counter()
                normal = yahoo_offer("laundry", hit, PRODUCT, client.affiliate_link)
                observed = yahoo_offer("laundry", hit, PRODUCT, client.affiliate_link, rejection_reasons=reasons)
                self.assertEqual(observed, normal)
                self.assertEqual(dict(reasons), expected)

    def test_rank_by_confirmed_total_without_commission(self):
        uncertain = yahoo(price=3000, affiliateRate=100, shipping={"code": 3})
        regional = yahoo(price=3200, description="北海道・沖縄・離島は別途送料が必要です。")
        for result in (uncertain, regional, yahoo(shipping=None), yahoo(shipping={"code": 1})):
            with self.subTest(result=result["shipping"]):
                self.assertIsNone(yahoo_offer("laundry", result, PRODUCT, MockYahoo().affiliate_link)[1].total)
        groups, _ = select("laundry", [rakuten()], MockYahoo([uncertain, regional, yahoo(affiliateRate=0)]))
        self.assertEqual(groups[0][2][1].price, 6900)
        self.assertEqual(groups[0][2][1].total, 6900)
        groups, _ = select("laundry", [rakuten()], MockYahoo([yahoo(name=TITLE.replace("3袋", "6袋"))]))
        self.assertEqual(groups, [])

    def test_build_keeps_catalog_and_legacy_html_on_outage(self):
        original = ("<html><head></head><body>" + MAIN + ANCHOR
                    + '<h2>楽天の比較</h2></section></main><footer>既存フッター</footer></body></html>')
        landing = "<html><head></head><body>" + MAIN + "</main></body></html>"
        with TemporaryDirectory() as directory:
            site = Path(directory)
            page = site / "categories/laundry/index.html"
            page.parent.mkdir(parents=True)
            page.write_text(original)
            home = site / "index.html"
            directory_page = site / "categories/index.html"
            for entry in (home, directory_page):
                entry.write_text(landing)
            data = site / "data.json"
            data.write_text(json.dumps({"updated_at": NOW.isoformat(),
                                        "categories": {
                                            "laundry": {"name": "洗濯洗剤", "items": [rakuten()]},
                                            "dish": {"name": "食器用洗剤", "items": []},
                                        }}))
            before = data.read_bytes()
            for client, now, expected in (
                (MockYahoo(fails=True), NOW, "http_503"),
                (MockYahoo(hits=[]), NOW, "no_comparable_pair"),
                (MockYahoo(), NOW + timedelta(hours=25), "rakuten_catalog_not_fresh"),
            ):
                self.assertEqual(apply(site, client=client, now=now)["status"], expected)
                self.assertEqual(page.read_text(), original)
                self.assertEqual(home.read_text(), landing)
                self.assertEqual(directory_page.read_text(), landing)
            result = apply(site, client=MockYahoo(), now=NOW)
            self.assertEqual(result["categories"]["laundry"]["comparable"], 1)
            published = json.loads((site / "marketplace-coverage.json").read_text())
            self.assertEqual(set(published["categories"]), {"laundry", "dish"})
            self.assertEqual(published["categories"]["laundry"]["yahoo_results"], 1)
            self.assertEqual(published["categories"]["dish"]["status"], "no_rakuten_match")
            rendered = page.read_text()
            self.assertIn("Yahoo!ショッピングが安い（差額 ¥300）", rendered)
            self.assertIn("¥115.0 / 100g", rendered)
            self.assertIn("楽天 &lt;店&gt;", rendered)
            self.assertIn("Webサービス by Yahoo! JAPAN", rendered.split("<footer>", 1)[1])
            self.assertNotIn("private-app-id", rendered)
            self.assertEqual(data.read_bytes(), before)
            self.assertIn('href="#marketplace-comparison" data-marketplace-entry="category"', rendered)
            entry_pages = {}
            for path, entry_point in ((home, "home"), (directory_page, "directory")):
                text = path.read_text()
                entry_pages[path] = text
                self.assertEqual(text.count(NAV_MARKER), 1)
                self.assertIn(f'href="/daily-cost-jp/categories/laundry/#marketplace-comparison" '
                              f'data-marketplace-entry="{entry_point}"', text)
                self.assertNotIn("/categories/dish/", text)
            apply(site, client=MockYahoo(), now=NOW)
            self.assertEqual(page.read_text(), rendered)
            for path, text in entry_pages.items():
                self.assertEqual(path.read_text(), text)


if __name__ == "__main__":
    unittest.main()
