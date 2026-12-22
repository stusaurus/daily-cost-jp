"""Runtime entry point for the 2026-07-01 Rakuten Ichiba API response shape."""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

import build_site as core
from sale_quantity import purchase_summary
from product_quality import (category_is_suitable, filter_items, safer_parse_measure_quantity,
                             safer_parse_count_quantity)
from pathlib import Path
from candidate_acquisition import acquire
from rakuten_request import fetch_json
from product_display import clean_display_name

ACQUISITION_REPORT = {}
MARKETPLACE_EVIDENCE = {}



# Rakuten Ichiba Item Search API output semantics (2026-07-01):
# postageFlag=0 means postage included, postageFlag=1 means postage not included.
_original_normalize_item = core.normalize_item


def normalize_item_with_correct_postage(raw, category):
    normalized = _original_normalize_item(raw, category)
    source = raw.get("Item", raw) if isinstance(raw, dict) else {}
    normalized['item_code'] = str(source.get('itemCode') or '')
    postage_flag = source.get("postageFlag")
    if postage_flag in (0, "0"):
        normalized["postage"] = "送料込み"
    elif postage_flag in (1, "1"):
        normalized["postage"] = "送料別"
    else:
        normalized["postage"] = "送料は商品ページで確認"
    from marketplace_discovery import source_evidence
    key = (category["id"], normalized["item_code"], normalized["name"], normalized["price"], normalized["url"])
    proof = source_evidence(source, normalized)
    if proof:
        MARKETPLACE_EVIDENCE[key] = proof
    else:
        MARKETPLACE_EVIDENCE.pop(key, None)
    return normalized


core.normalize_item = normalize_item_with_correct_postage


def fetch_page(category, page):
    params = {
        "applicationId": core.APP_ID,
        "keyword": category["keyword"],
        "NGKeyword": "ふるさと納税",
        "hits": 30,
        "page": page,
        "formatVersion": 2,
        "format": "json",
        "hasReviewFlag": 1,
        "imageFlag": 1,
        "sort": "-reviewCount",
    }
    if core.AFFILIATE_ID:
        params["affiliateId"] = core.AFFILIATE_ID
    if (category.get('id')=='tissue' and category.get('_household') is True and
        category.get('_household_purpose')=='everyday' and category.get('_household_query_index')==0 and
        not category.get('_household_require_reviews')):
        # Reviews are not quantity/shipping evidence. Keep every safety gate,
        # and compare the old review-only request only in the unpublished CI.
        params['hasReviewFlag'] = 0
    if category.get('_supplementary'):
        # Input flag means included-only. Still verify the response's flag in
        # normalize_item_with_correct_postage and the shared quality gate.
        params['postageFlag'] = 1
    if category.get('_household'):
        # Independent purpose pool favors payment total, not review-led bulk.
        params['sort'] = '+itemPrice'

    return fetch_search_items(params)


def fetch_search_items(params):
    url = core.API_URL + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(
        url,
        headers={
            "accessKey": core.ACCESS_KEY,
            "Origin": "https://stusaurus.github.io",
            "Referer": "https://stusaurus.github.io/daily-cost-jp/",
            "User-Agent": "daily-cost-jp/0.8",
        },
    )
    payload = fetch_json(request)
    return payload.get("Items") or payload.get("items") or []


def fetch_exact_marketplace_item(code):
    return fetch_search_items({
        "applicationId": core.APP_ID,
        "affiliateId": core.AFFILIATE_ID,
        "itemCode": code,
        "availability": 1,
        "hits": 1,
        "formatVersion": 2,
        "format": "json",
        "elements": "itemName,itemCode,itemPrice,affiliateUrl,shopName,postageFlag,availability,itemCaption",
    })


def fetch_category(category):
    items, report = acquire(category, fetch_page, core.normalize_item,
                            _original_choose_ranked_items, time.sleep)
    ACQUISITION_REPORT[category['id']] = report
    return items


core.parse_measure_quantity = safer_parse_measure_quantity
core.parse_count_quantity = safer_parse_count_quantity

_original_choose_ranked_items = core.choose_ranked_items


def choose_ranked_shipping_included(items):
    shipping_included = [item for item in items if item.get("postage") == "送料込み"]
    return _original_choose_ranked_items(shipping_included)


def render_product_card_clean(item, rank, metric):
    name = core.html.escape(clean_display_name(item["name"]))
    shop = core.html.escape(item["shop"])
    url = core.html.escape(item["url"], quote=True)
    image = core.html.escape(item["image"], quote=True)
    metric_label = core.METRIC_LABELS[metric]
    review = (
        f"★ {item['review_average']:.2f}（{item['review_count']:,}件）"
        if item["review_count"] > 0
        else "レビュー情報なし"
    )
    point = (
        f"ポイント {item['point_rate']}倍"
        if item["point_rate"] > 1
        else "通常ポイント"
    )
    image_html = (
        f'<img src="{image}" alt="" loading="lazy">'
        if image
        else '<div class="image-placeholder">画像なし</div>'
    )

    return f"""
    <article class="product-card">
      <div class="rank-badge">{rank}</div>
      <div class="product-image">{image_html}</div>
      <div class="product-body">
        <h3>{name}</h3>
        <div class="unit-price">{core.yen(item["unit_price"])} <span>/ {metric_label}</span></div>
        <div class="purchase-summary">{core.html.escape(purchase_summary(item))}</div>
        <div class="meta-grid">
          <span>{core.html.escape(review)}</span>
          <span>{core.html.escape(point)}</span>
        </div>
        <p class="shop">{shop}</p>
        <a class="buy-button" href="{url}" target="_blank" rel="nofollow sponsored noopener">楽天市場で確認する</a>
      </div>
    </article>
    """


def render_top_picks(category_snapshots):
    cards = []
    for category, metric, ranked in category_snapshots:
        if not ranked or not metric:
            continue
        item = ranked[0]
        label = core.METRIC_LABELS[metric]
        cards.append(f"""
        <a class="top-pick" href="#{core.html.escape(category['id'])}">
          <span class="top-pick-category">{category['emoji']} {core.html.escape(category['name'])}</span>
          <strong>{core.yen(item['unit_price'])}</strong>
          <span class="top-pick-unit">/ {label}</span>
          <small>送料込みの1位を見る →</small>
        </a>
        """)
    if not cards:
        return ""
    return f"""
    <section class="top-picks" aria-label="今日のコスパ1位">
      <div class="top-picks-heading">
        <span>今日のコスパ1位</span>
        <small>送料込み商品から比較</small>
      </div>
      <div class="top-picks-grid">{''.join(cards)}</div>
    </section>
    """


core.choose_ranked_items = choose_ranked_shipping_included
core.render_product_card = render_product_card_clean
core.fetch_category = fetch_category

EXTRA_CSS = r"""
    .purchase-summary { margin-top: 2px; color: #343434; font-size: 13px; font-weight: 800; }
    header { padding: 22px 0 18px; }
    h1 { margin: 10px 0 6px; }
    .lead { font-size: 14px; }
    .updated { margin-top: 8px; }
    main { padding-top: 14px; }
    .top-picks { margin: 0 0 18px; }
    .top-picks-heading {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 12px;
      margin-bottom: 10px;
    }
    .top-picks-heading > span { font-size: 20px; font-weight: 800; }
    .top-picks-heading small { color: var(--muted); font-size: 11px; }
    .top-picks-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 9px; }
    .top-pick {
      text-decoration: none;
      background: #fff;
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 12px;
      min-width: 0;
      box-shadow: 0 2px 10px rgba(0,0,0,.025);
    }
    .top-pick-category {
      display: block;
      font-size: 12px;
      font-weight: 700;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      margin-bottom: 4px;
    }
    .top-pick strong { color: var(--accent); font-size: 20px; line-height: 1.2; }
    .top-pick-unit { color: var(--muted); font-size: 10px; font-weight: 600; }
    .top-pick small { display: block; color: var(--muted); font-size: 10px; margin-top: 5px; }
    details.info-box { padding: 0; overflow: hidden; }
    details.info-box summary { cursor: pointer; padding: 13px 15px; font-weight: 700; color: var(--text); }
    details.info-box .info-detail { padding: 0 15px 14px; }
    .shipping-chip { color: #176b3a; font-weight: 700; }
    @media (min-width: 760px) {
      .top-picks-grid { grid-template-columns: repeat(3, 1fr); }
    }
"""

IMPROVED_HEAD = core.HTML_HEAD.replace("  </style>", EXTRA_CSS + "\n  </style>")


def stable_published_ranking(category_id, ranked):
    """Enforce that the final <=12 offers still pass the shared quality gate.

    Outlier checks depend on the candidate pool; an already-filtered large pool
    can yield a new isolated outlier after ranking chooses its small subset.
    Remove such candidates, never relax thresholds or silently reinstate them.
    """
    while True:
        verified = filter_items(category_id, ranked)
        if len(verified) == len(ranked):
            return verified
        ranked = verified


def build_site_improved():
    ACQUISITION_REPORT.clear()
    MARKETPLACE_EVIDENCE.clear()
    discovery_pool = {}
    core.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    updated_at = datetime.now(ZoneInfo("Asia/Tokyo"))
    category_results = []
    category_snapshots = []
    serializable = {}
    successful_categories = 0
    quality_report = {}

    for index, category in enumerate(core.CATEGORIES):
        error = None
        items = []
        try:
            items = core.fetch_category(category)
            successful_categories += 1
            print(f"{category['name']}: {len(items)} items")
        except Exception as exc:
            error = str(exc)
            print(f"{category['name']}: fetch failed: {exc}", file=sys.stderr)

        items = filter_items(category["id"], items, quality_report)
        # Existing top-12 and its downstream checkout/purpose selectors are
        # unaffected. Single/double 10m comparisons are a canonical parallel
        # view built from the *full* strictly validated acquisition pool.
        discovery_pool[category["id"]] = [
            {**row, **proof} for row in items if (proof := MARKETPLACE_EVIDENCE.get(
                (category["id"], row.get("item_code"), row.get("name"), row.get("price"), row.get("url"))))
        ]
        metric, ranked = core.choose_ranked_items(items)
        original_count = len(ranked)
        ranked = stable_published_ranking(category["id"], ranked)
        if len(ranked) != original_count:
            print(f"{category['id']}: removed {original_count - len(ranked)} post-ranking safety outlier(s)")
        if not ranked:
            metric = None
        quality_report[category['id']]['acquisition'] = ACQUISITION_REPORT.get(category['id'], {})
        quality_report[category['id']]['published'] = len(ranked)
        quality_report[category['id']]['published_products'] = [
            {key: p.get(key) for key in ('name', 'price', 'unit_price', 'metric', 'url', 'evidence')}
            for p in ranked]
        serializable[category["id"]] = {
            "name": category["name"],
            "metric": metric,
            "items": ranked,
            "error": error,
        }
        if category["id"] == "toilet-paper":
            from toilet_ply_supply import build_toilet_ply_groups, supply_diagnostics
            grouped = build_toilet_ply_groups(items)
            diagnostics = supply_diagnostics(
                grouped, ACQUISITION_REPORT.get(category["id"], {})
            )
            serializable[category["id"]]["toilet_ply_groups"] = grouped
            serializable[category["id"]]["toilet_ply_supply"] = diagnostics
            quality_report[category["id"]]["toilet_ply_counts"] = {
                family: len(rows) for family, rows in grouped.items()
            }
            quality_report[category["id"]]["toilet_ply_status"] = {
                family: evidence["state"]
                for family, evidence in diagnostics["families"].items()
            }
        if category['id'] in ('tissue', 'toilet-paper', 'laundry') and not error:
            from step5_household_candidates import acquire_household, attach
            pool, household_report = acquire_household(category, ranked, fetch_page,
                                                       core.normalize_item, time.sleep)
            attach(serializable[category['id']], pool, household_report)
            quality_report[category['id']]['household_acquisition'] = household_report
        if category["id"] == "tissue":
            # A separately validated small-pack alternative MUST NOT change
            # the established bulk unit-price ranking or its top-12 order.
            from tissue_buying_quantity import small_offer_snapshot
            snapshot = small_offer_snapshot(items)
            serializable[category["id"]]["small_pack_offer"] = snapshot["offer"]
            serializable[category["id"]]["small_pack_boxes"] = snapshot["boxes"]
            quality_report[category["id"]]["small_pack_status"] = snapshot["status"]
        category_snapshots.append((category, metric, ranked))
        category_results.append(core.render_category(category, ranked, error=error))

        if index < len(core.CATEGORIES) - 1:
            time.sleep(1.15)

    if successful_categories == 0:
        print("All Rakuten API requests failed; refusing to deploy an empty site.", file=sys.stderr)
        sys.exit(1)

    Path("quality-report.json").write_text(json.dumps(quality_report, ensure_ascii=False, indent=2), encoding="utf-8")

    nav = "".join(
        f'<a href="#{core.html.escape(category["id"])}">{category["emoji"]} {core.html.escape(category["name"])}</a>'
        for category in core.CATEGORIES
    )
    top_picks = render_top_picks(category_snapshots)

    body = f"""
<header>
  <div class="container">
    <span class="eyebrow">毎朝自動更新</span>
    <h1>日用品コスパ比較</h1>
    <p class="lead">楽天市場の日用品を「1個あたり・100gあたり・1Lあたり」で比較。送料込み商品の中から安い順に表示します。</p>
    <p class="updated">最終更新：{updated_at.strftime("%Y年%m月%d日 %H:%M")}（日本時間）</p>
  </div>
</header>
<div class="nav-wrap">
  <nav class="container">{nav}</nav>
</div>
<main class="container">
  {top_picks}
  <details class="info-box">
    <summary>比較方法・注意点</summary>
    <div class="info-detail">
      商品名から数量を高い確度で判定できる商品のみ掲載し、同じ単位に換算しています。ランキングは送料込み商品の商品価格を基準にしています。
      クーポン・一部ポイント還元は単価に含めていません。購入前に楽天市場の商品ページで最新の価格・送料・内容量をご確認ください。
    </div>
  </details>
  {"".join(category_results)}
</main>
<footer>
  <div class="container">
    <p><strong>広告について</strong><br>当サイトは楽天アフィリエイトを利用しています。掲載リンクを経由した購入により、運営者に報酬が発生する場合があります。</p>
    <p>商品情報・価格・レビュー等は取得時点の情報です。当サイトは楽天市場の商品を独自に単価換算して表示するもので、楽天グループ株式会社が運営するサイトではありません。</p>
    <p>© {updated_at.year} 日用品コスパ比較</p>
  </div>
</footer>
</body>
</html>
"""
    (core.OUTPUT_DIR / "index.html").write_text(IMPROVED_HEAD + body, encoding="utf-8")

    public_data = {
        "updated_at": updated_at.isoformat(),
        "source": "Rakuten Ichiba API",
        "ranking_basis": "shipping_included_unit_price",
        "categories": serializable,
    }
    # Only the current build reads this intermediate. Never deploy raw API descriptions.
    (core.OUTPUT_DIR.parent / "marketplace-discovery-input.json").write_text(json.dumps({
        "updated_at": public_data["updated_at"], "categories": discovery_pool,
    }, ensure_ascii=False), encoding="utf-8")
    (core.OUTPUT_DIR / "data.json").write_text(
        json.dumps(public_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (core.OUTPUT_DIR / "robots.txt").write_text(
        "User-agent: *\nAllow: /\nSitemap: " + core.SITE_URL + "sitemap.xml\n",
        encoding="utf-8",
    )
    (core.OUTPUT_DIR / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f'<url><loc>{core.SITE_URL}</loc><lastmod>{updated_at.date().isoformat()}</lastmod></url>'
        f'</urlset>\n',
        encoding="utf-8",
    )

    print(f"Built {core.OUTPUT_DIR / 'index.html'}")


core.build_site = build_site_improved

if __name__ == "__main__":
    core.build_site()
