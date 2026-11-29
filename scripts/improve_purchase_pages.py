"""Focused buying guidance, honest CTAs and final technical SEO safeguards."""
from __future__ import annotations

import html
import json
import re
import statistics
import xml.etree.ElementTree as ET
from pathlib import Path

from sale_quantity import ambiguous_quantity, normalize, purchase_summary
from product_quality import filter_items
from product_display import clean_display_name

SITE = Path('site')
BASE = 'https://stusaurus.github.io/daily-cost-jp/'
PRIORITY = {
    'laundry': ('洗濯洗剤', 'laundry-detergent-cost-per-use'),
    'toilet-paper': ('トイレットペーパー', 'toilet-paper-price-per-meter'),
    'tissue': ('ティッシュ', 'tissue-price-per-box'),
}

STYLE = '''<style id="purchase-ux">
.product-card{grid-template-columns:92px minmax(0,1fr)}
.product-body,.card>div,.home-rank-name{min-width:0;overflow-wrap:anywhere}
.grid>.card{grid-template-columns:88px minmax(0,1fr)}
.buy-button,.product-result-link,.exact-rakuten,.actions a{min-height:44px;font-size:14px;line-height:1.5}
.purchase-note{font-size:12px;line-height:1.6;color:#626262;margin:6px 0 0}
.purchase-answer{padding:16px;border:1px solid #dfcdbf;border-radius:14px;background:#fffaf6;margin:14px 0}
.purchase-answer h2{font-size:20px;line-height:1.4;margin:0 0 8px}
.purchase-answer p,.purchase-answer li{font-size:14px;line-height:1.8;margin:8px 0}
.purchase-answer strong{color:#9d281f}.purchase-answer .answer-price{font-size:21px}
.purchase-links{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
.purchase-links a{padding:10px 12px;min-height:44px;border:1px solid #d8d1cb;border-radius:10px;text-decoration:none;background:#fff;font-size:14px;font-weight:700}
.category-seo-guide p,.category-seo-guide li,.category-seo-faq p,.category-seo-faq summary{font-size:14px}
@media(min-width:760px){.product-card{grid-template-columns:110px minmax(0,1fr)}}
.tissue-size-guide{margin:14px 0;padding:16px;border:1px solid #ddd1c4;border-radius:16px;background:#fff;scroll-margin-top:10px}
.tissue-size-guide h2{font-size:20px;line-height:1.4;margin:2px 0 8px}
.tissue-size-guide p{font-size:14px;line-height:1.7;margin:7px 0}
.tissue-size-cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-top:12px}
.tissue-size-card{min-width:0;padding:13px;border:1px solid #e8e4df;border-radius:12px;background:#faf9f7;overflow-wrap:anywhere}
.tissue-size-card h3{font-size:16px;line-height:1.4;margin:0 0 5px}
.tissue-size-card .tissue-size-price{font-size:18px;font-weight:800;color:#9d281f}
.tissue-size-card .size-link{min-height:44px;margin-top:9px;padding:10px 12px;display:flex;align-items:center;justify-content:center;text-align:center;border-radius:10px;background:#252525;color:#fff;text-decoration:none;font-size:14px;font-weight:750}
.tissue-size-card .size-link.secondary{background:#fff;color:#252525;border:1px solid #b8b2ab}
@media(max-width:600px){.tissue-size-cards{grid-template-columns:1fr}.tissue-size-guide{padding:14px}}
@media(max-width:380px){.product-card{grid-template-columns:72px minmax(0,1fr);gap:10px;padding:12px}.product-image{width:72px;height:72px}.grid>.card{grid-template-columns:68px minmax(0,1fr);gap:10px}.card .img,.card .pic{width:68px;height:68px}}
</style>'''


def esc(value):
    return html.escape(str(value), quote=True)


def money(value):
    return f'¥{value:,.2f}'.rstrip('0').rstrip('.')


def unit_details(category_id, item):
    """Supplemental, comparable unit from explicit title evidence only."""
    from comparison_units import comparison_unit
    return comparison_unit(category_id, item) if category_id in ('tissue', 'toilet-paper') else None


def tissue_size_guide(data):
    """Verified small-pack offer plus honest bulk comparison navigation.

    The 1–10-box offer is kept separate from the existing top-12 unit-price
    ranking. Do not claim this is the cheapest item in the entire market.
    """
    from tissue_buying_quantity import safe_box_count
    from comparison_units import comparison_unit
    small = data.get("small_pack_offer")
    if not small:
        # STEP5 already obtains strictly verified household packs separately.
        # Reuse its selection, rather than claiming no small pack exists merely
        # because the older dedicated supplement returned none. Never touch rank.
        from step4_recommendations import select_category
        choice = select_category('tissue', data).get('slots', {}).get('small')
        small = choice['offer'] if choice else None
    count = safe_box_count(small) if small else None
    if count is not None and small.get("postage") == "送料込み":
        unit = comparison_unit("tissue", small)
        normalized = (
            f'<p>参考：{money(unit[1])}円／100組</p>'
            if unit and unit[0] == "100組" else
            '<p>100組単価は商品名だけでは確定できません</p>'
        )
        label = clean_display_name(small["name"])
        small_block = (
            '<p>箱数と送料を確認できた10箱以下の比較候補です。</p>'
            f'<p class="tissue-size-price">{count}箱・支払総額 {money(small["price"])}（送料込み）</p>'
            f'{normalized}'
            f'<p>{esc(label)} ・ {esc(small.get("shop", ""))}</p>'
            f'<a class="size-link" href="{esc(small["url"])}" target="_blank" '
            'rel="nofollow sponsored noopener" data-conversion-source="category" '
            'data-category-id="tissue" '
            'data-purchase-purpose="small" '
            f'data-id="{esc(small.get("item_code", ""))}" '
            f'data-product-name="{esc(label)}" '
            f'data-shipping-price="{small["price"]}" '
            f'data-unit-price-label="{esc(money(small["unit_price"]) + "／1箱")}" '
            '>楽天でこの商品の価格・数量を確認</a>'
        )
    else:
        # A search is NOT presented as a verified merchant offer or price.
        small_block = (
            '<p>今回の取得分には、箱数と送料を確認できた10箱以下の候補がありません。</p>'
            '<p>個別に探す場合も、送料や購入する個数を確認してから判断してください。</p>'
            '<a class="size-link" data-conversion-source="product_search" '
            'href="../../products/?q=%E3%83%86%E3%82%A3%E3%83%83%E3%82%B7%E3%83%A5%205%E7%AE%B1%20200%E7%B5%84">'
            '5箱・200組の候補を商品検索で探す</a>'
        )
    return (
        '<section class="tissue-size-guide" id="tissue-buy-size" aria-labelledby="tissue-buy-size-title">'
        '<p>CHOOSE HOW MANY</p><h2 id="tissue-buy-size-title">欲しい箱数から選ぶ</h2>'
        '<p>100組あたりの単価が安くても、60箱まとめ買いでは支払総額が大きくなります。'
        '必要な量と置き場所も確認してください。</p>'
        '<div class="tissue-size-cards">'
        '<div class="tissue-size-card"><h3>まずは少量で買いたい</h3>' + small_block + '</div>'
        '<div class="tissue-size-card"><h3>まとめ買いで単価を抑えたい</h3>'
        '<p>まとめ買いも100組あたりの単価で比較。価格だけでなく総箱数を確認できます。</p>'
        '<a class="size-link secondary" href="#tissue">今日の送料込み単価ランキングを見る</a>'
        '</div></div>'
        '<p class="purchase-note">選択された商品は取得時点の楽天候補です。'
        '10箱以下の候補がない場合は価格を推測しません。サイト全体の最安値は保証しません。</p>'
        '</section>'
    )


def price_answer(category_id, data):
    name, guide = PRIORITY[category_id]
    items = filter_items(category_id, data.get('items', []))
    metric = {'100g': '100g', '100ml': '100ml', 'roll': '1ロール', 'box': '1箱', 'pack': '1パック'}.get(data.get('metric'), '同じ単位')
    from comparison_units import comparison_unit
    groups = {}
    for rank, item in enumerate(items, 1):
        unit = comparison_unit(category_id, item)
        if unit:
            groups.setdefault(unit[0], []).append((unit[1], rank, item))
    # This statistic is calculated from the ranking rows only.  The laundry
    # page also presents separately verified STEP4/STEP5 buying choices which
    # may have a lower unit price, so identify the scope explicitly.
    ranking_scope = ('下の「今日の安い順ランキング」内の' if category_id == 'laundry'
                     else '掲載候補の')
    parts = []
    for label, rows in groups.items():
        value, rank, item = min(rows, key=lambda row: row[0])
        median = statistics.median(row[0] for row in rows)
        parts.append(f'<div class="search-price-group{ " answer-pick" if not parts else "" }"><h3>{esc(label)}で比較</h3>'
                     f'<p><strong>{ranking_scope}最低単価 {money(value)}／{esc(label)}</strong><br>'
                     f'中央値 {money(median)}／{esc(label)}（{len(rows)}候補）</p>'
                     f'<p>この条件の掲載候補では、{money(median)}／{esc(label)}未満が中央値より安い目安です。'
                     '銘柄・素材・用途も確認してください。</p>'
                     f'<a href="#{category_id}-rank-{rank}" title="{esc(clean_display_name(item["name"]))}">'
                     f'{esc(clean_display_name(item["name"]))}の商品・数量を確認 ↓</a>'
                     f'<p>{esc(item.get("sale_quantity_label") or item.get("evidence", ""))} ・ '
                     f'支払総額 {money(item["price"])}（送料込み） ・ {esc(item.get("shop", ""))}</p>'
                     f'<a class="buy-button" data-conversion-source="category" data-category-id="{category_id}" '
                     f'data-id="{esc(item.get("item_code", ""))}" data-product-name="{esc(clean_display_name(item["name"]))}" '
                     f'data-shipping-price="{item["price"]}" data-unit-price-label="{esc(money(value)+"／"+label)}" '
                     f'href="{esc(item["url"])}" target="_blank" rel="nofollow sponsored noopener">'
                     '楽天でこの商品の価格・送料を確認</a></div>')
    overview = ''.join(parts) or '<p>同じ条件で比較できる候補がありません。商品検索で内容量と送料を確認してください。</p>'
    if category_id == 'laundry' and parts:
        overview += (
            '<p class="purchase-note">※上記の最低単価と中央値は下の「今日の安い順ランキング」に'
            '掲載する商品の集計です。ページ上部の「買う量から選ぶ」に表示される別候補は'
            '含めていません。</p>'
        )
    overview += '<p class="purchase-note">取得時点の掲載候補だけを集計しています。市場全体の最安値・相場ではありません。クーポン・ポイント還元は含みません。地域別送料、在庫、必要な量は購入前に確認してください。</p>'
    answers = {
        'laundry': ('洗濯洗剤はどこが安い？今日の比較価格', '同じ銘柄・タイプなら、店頭の税込価格を容量で割り、下の楽天送料込み単価と比べると買い先を選べます。濃縮度が違う洗剤同士は100g単価だけで決めず、1回使用量もそろえてください。'),
        'toilet-paper': ('トイレットペーパーはいくらなら安い？', '1ロールの長さが違うと、ロール単価の安さが逆転します。シングル同士・ダブル同士で「支払総額 ÷（1ロールの長さ × ロール数）× 10」で10m単価を比較してください。下の商品一覧は、商品名で確認できた重ね数別の10m単価ごとに安い順で表示します。'),
        'tissue': ('ティッシュはどこが安い？今日の値段比較', '同じ組数なら1箱単価で比較できます。200組と250組など組数が違う場合は「支払総額 ÷ 箱数 ÷ 1箱の組数 × 100」で100組単価を比較してください。400枚（200組）は200組として計算します。'),
    }
    heading, answer = answers[category_id]
    # Observed GSC query: 「洗濯洗剤 安い 店 ランキング」. The site ranks
    # comparable products, not stores. Make the distinction visible before CTA.
    store_comparison = (
        '<section class="store-comparison-method" aria-labelledby="store-comparison-title">'
        '<h3 id="store-comparison-title">安い店を選ぶには？ 商品の値段を同じ条件で比べる</h3>'
        '<ol><li>同じ洗剤の種類（液体・粉末など）と用途をそろえる。</li>'
        '<li>容量・販売個数をそろえ、店頭では税込価格を確認する。</li>'
        '<li>通販では送料込みの支払総額を確認し、必要なら1回あたりの使用量でも比較する。</li></ol>'
        '<p><strong>楽天の単価ランキング：</strong>取得済みの楽天商品を容量あたりの送料込み単価で比較します。</p>'
        '<p><strong>楽天・Yahoo!の送料込み比較：</strong>同一商品と確認でき、同じ容量・販売個数で両モールの送料込み価格を確認できた商品だけを比較します。'
        '掲載がある場合はページ内の「楽天市場とYahoo!ショッピングを比較する」から確認できます。</p>'
        '<p><strong>店頭価格の手入力比較：</strong>店頭で見た税込価格を入力し、楽天の同一商品と比較します。'
        '店頭価格や在庫は取得していません。店舗別の最安順位は表示できません。</p>'
        '</section>'
    ) if category_id == 'laundry' else ''
    if category_id == 'toilet-paper':
        store_comparison = (
            '<section class="store-comparison-method" aria-labelledby="toilet-comparison-title">'
            '<h3 id="toilet-comparison-title">同じ重ね数で、単価と支払総額を比べる</h3>'
            '<p><strong>楽天の単価ランキング：</strong>シングル同士・ダブル同士で10m単価を比較します。'
            '必要なロール数、1ロールの長さ、送料込み支払総額も確認してください。</p>'
            '<p><strong>楽天・Yahoo!の送料込み比較：</strong>同一商品・同じ重ね数・長さ・販売個数で、'
            '両モールの送料込み価格を確認できた候補のみを比較します。'
            '掲載がある場合はページ内の横断比較欄で確認できます。</p>'
            '<p><strong>店頭価格の手入力比較：</strong>店頭の税込価格を入力し、楽天の同一商品と比較します。'
            '店頭価格や在庫は取得していません。</p>'
            '<p>計算例（実売価格ではありません）：同じダブルで30m×12ロールが360円なら10mあたり10円、'
            '50m×12ロールが540円なら10mあたり9円です。後者の単価は低い一方、前者の支払総額は低くなります。</p>'
            '</section>'
        )
    extra = '<a data-conversion-source="product_guide" href="../../guides/attack-zero-price/">アタックZEROはどこが安い？</a>' if category_id == 'laundry' else ''
    quick_links = (
        '<nav class="purchase-links" aria-label="洗剤の比較方法を選ぶ">'
        '<a href="../../#exact-store-compare">店頭で見た洗剤の税込価格と楽天の同一商品を比較する</a>'
        '<a href="#laundry">楽天の単価ランキング・支払総額を見る ↓</a>'
        '<a href="../../products/">商品名から楽天・Yahoo!の比較候補を探す</a>'
        '<a href="../../tools/laundry-cost-per-wash/">1回の費用・必要購入量を計算する</a>'
        '</nav>'
        '<p class="purchase-note">店頭価格はご自身で入力します。'
        '同一商品と確認できない場合は比較結果を出しません。'
        '実店舗の最安順位を示す機能ではありません。</p>'
    ) if category_id == 'laundry' else ''
    if category_id in ('tissue', 'toilet-paper'):
        # An existing homepage tool compares a user-entered real store price
        # with a strictly matched Rakuten offer. Never imply we scan shops.
        quick_links = (
            f'<nav class="purchase-links" aria-label="{esc(name)}の買い先と単価を比較">'
            '<a href="../../#exact-store-compare">店頭で見た税込価格を入力して、楽天の同一商品と比べる</a>'
            f'<a href="#{category_id}">掲載商品の送料込み単価と支払総額を見る ↓</a>'
            + ('<a href="../../products/">商品名から楽天・Yahoo!の比較候補を探す</a>'
               if category_id == 'toilet-paper' else
               '<a href="../../products/">商品名から楽天の販売候補を探す</a>')
            + '</nav>'
            '<p class="purchase-note">店頭価格はご自身で入力します。'
            '同一商品と確認できない場合は比較結果を出しません。'
            '店舗別の最安順位を示す機能ではありません。</p>'
        )
    bottom_links = (f'<div class="purchase-links"><a href="#{category_id}">今日の商品・支払総額を見る ↓</a>'
                    f'<a data-conversion-source="price_guide" href="../../guides/{guide}/">同じ単位で計算する</a>{extra}</div>')
    if category_id == 'laundry':
        bottom_links = f'<div class="purchase-links"><a data-conversion-source="price_guide" href="../../guides/{guide}/">同じ単位で計算する</a>{extra}</div>'
    return f'''<section class="purchase-answer" id="buying-answer"><h2>{heading}</h2>{quick_links}{store_comparison}{overview}<details><summary>比較方法・店頭価格との比べ方</summary><p>{answer}</p>
<p><strong>どこで買う？</strong>店頭価格は自動収集していません。楽天候補と店頭の税込・送料込み総額を同じ内容量で比べ、必要な数量だけ買える方を選びましょう。</p></details>
{bottom_links}</section>'''


def enhance_priority(payload):
    for category_id, (name, guide) in PRIORITY.items():
        path = SITE / 'categories' / category_id / 'index.html'
        if not path.exists():
            continue
        markup = path.read_text(encoding='utf-8')
        # Replace the former 90%-of-mixed-median buy claim with qualified facts.
        markup = re.sub(r'<section class="buy-line-box">.*?</section>', '', markup, flags=re.S)
        markup = re.sub(r'<section class="purchase-answer" id="buying-answer">.*?</section>', '', markup, flags=re.S)
        category_data = payload.get('categories', {}).get(category_id, {})
        fragment = (tissue_size_guide(category_data) if category_id == 'tissue' else '') + price_answer(category_id, category_data)
        markup = markup.replace('<main class="container">', '<main class="container">' + fragment, 1)
        if category_id == 'laundry':
            q, a = 'アタックZEROはどこが安いですか？', '通常用・ドラム式用などタイプと容量、販売個数をそろえ、送料込み支払額を比較してください。複数個から選ぶ商品ページの最低価格を、大容量セットの価格として比較しないことが大切です。'
        elif category_id == 'toilet-paper':
            q, a = '1ロールが安ければお得ですか？', '長さの違うロールは、そのままでは比較できません。シングルとダブルを分けて、総メートル数あたりの価格を確認してください。'
        else:
            q, a = '200組と250組はどう値段比較しますか？', '送料込み総額を箱数と1箱の組数で割ると1組単価になります。1箱単価だけでなく100組あたりで比較すると、組数が違う商品も判断できます。'
        marker = f'<details data-purchase-faq><summary>{q}</summary><p>{a}</p></details>'
        if 'data-purchase-faq' not in markup:
            markup = markup.replace('<section class="category-seo-faq" id="category-faq">', '<section class="category-seo-faq" id="category-faq">' + marker, 1)
        demand_faq = {
            'laundry': ('安い店ランキングとして使えますか？', '掲載商品を送料込み単価順に比較する一覧です。店舗全体の安さを順位付けしたものではありません。同じタイプ・容量・販売個数の商品を選び、商品カードのショップ名と支払総額を確認してください。'),
            'tissue': ('ティッシュはどこで買うのが安いですか？', '同じ組数・箱数なら、店頭の税込価格と掲載商品の送料込み総額を比較できます。通販のまとめ買いは1箱単価が低くても支払総額が大きくなるため、保管場所と使う量も確認してください。'),
            'toilet-paper': ('トイレットペーパーの最安値を探す注意点は？', 'シングルとダブル、通常巻きと長巻きを分けて比べます。この一覧では用途や販売数量が曖昧な候補を除外していますが、全店舗を網羅した最安値ではありません。最新価格と配送先の送料を楽天で確認してください。'),
        }
        dq, da = demand_faq[category_id]
        if 'data-demand-faq' not in markup:
            markup = markup.replace('<section class="category-seo-faq" id="category-faq">', '<section class="category-seo-faq" id="category-faq"><details data-demand-faq><summary>' + dq + '</summary><p>' + da + '</p></details>', 1)
        path.write_text(markup, encoding='utf-8')


def build_attack_guide(payload):
    from add_search_landing_pages import STYLE as GUIDE_STYLE
    path = SITE / 'guides/attack-zero-price/index.html'
    path.parent.mkdir(parents=True, exist_ok=True)
    title = 'アタックZEROはどこが安い？詰め替えの単価・送料込み価格比較'
    desc = 'アタックゼロの通常用・ドラム式用、容量・個数の違いをそろえて価格比較。100g単価の計算と楽天の最新価格検索で、店頭とどちらで買うか判断できます。'
    rows = []
    for p in filter_items('laundry', payload.get('categories', {}).get('laundry', {}).get('items', [])):
        key = normalize(p.get('name', '')).lower().replace(' ', '')
        if ('アタックzero' in key or 'アタックゼロ' in key) and p.get('metric') == '100g' and not ambiguous_quantity(p['name']) and p.get('sale_quantity_label'):
            rows.append(p)
    cards = ''.join(f'<article class="card"><h3>{esc(clean_display_name(p["name"]))}</h3><p><strong>{money(p["unit_price"])}／100g</strong><br>{esc(purchase_summary(p))}<br>{esc(p.get("shop", ""))}</p><a class="cta primary" data-conversion-source="product_guide" href="{esc(p["url"])}" target="_blank" rel="nofollow sponsored noopener">楽天でこの商品の最新価格を見る</a><p class="purchase-note">価格・在庫・地域別送料は購入前に確認してください。</p></article>' for p in rows)
    if not cards:
        cards = '<p>今回のカテゴリ取得分には、タイプ・販売個数を確定できるアタックZEROの掲載候補がありません。推測の単価は掲載せず、下の商品検索から容量を指定して確認できます。</p>'
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'Article', 'headline': title, 'description': desc, 'url': BASE + 'guides/attack-zero-price/'},
        {'@type': 'BreadcrumbList', 'itemListElement': [
            {'@type':'ListItem','position':1,'name':'日用品コスパ比較','item':BASE},
            {'@type':'ListItem','position':2,'name':'洗濯洗剤','item':BASE+'categories/laundry/'},
            {'@type':'ListItem','position':3,'name':'アタックZEROの価格比較','item':BASE+'guides/attack-zero-price/'}]}]}
    inputs = ''.join(f'''<fieldset><legend>候補{label}</legend><label>送料込み支払総額（円）<input id="price{i}" type="number" min="0" inputmode="decimal" placeholder="例：3000"></label><label>1袋の容量（g）<input id="grams{i}" type="number" min="0" inputmode="decimal" placeholder="例：2100"></label><label>販売袋数<input id="packs{i}" type="number" min="1" step="1" inputmode="numeric" value="1"></label></fieldset>''' for i,label in [(1,'A：店頭など'),(2,'B：楽天など')])
    markup = f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} | 日用品コスパ比較</title><meta name="description" content="{desc}"><link rel="canonical" href="{BASE}guides/attack-zero-price/"><style>{GUIDE_STYLE}
.offer-calc{{display:grid;gap:14px}}fieldset{{min-width:0;border:1px solid #ddd;border-radius:12px;padding:12px}}label{{display:block;margin:8px 0}}input{{display:block;width:100%;font:inherit;min-height:44px;padding:8px}}.small{{font-size:13px;color:#626262}}@media(min-width:600px){{.offer-calc{{grid-template-columns:1fr 1fr}}}}</style><script type="application/ld+json">{json.dumps(schema,ensure_ascii=False)}</script></head><body><main class="wrap">
<a class="back" href="../../categories/laundry/">← 洗濯洗剤の単価比較</a>
<section class="hero"><div class="eyebrow">商品名から買い先を決める</div><h1>アタックZEROはどこが安い？</h1><p>同じタイプ・容量で、店頭の税込価格と楽天の送料込み総額を比べるのが確実です。まとめ買いは1袋の価格ではなく、<strong>100gあたりの単価と実際に払う総額</strong>を確認しましょう。</p><a class="cta primary" data-conversion-source="product_guide" href="../../products/?q=アタックZERO">アタックZEROの楽天価格を検索 →</a><p class="small">このサイト内で楽天の候補を検索します。実店舗の価格や全ショップの最安値は網羅していません。</p></section>
<section class="card"><h2>まずタイプ・容量・販売個数をそろえる</h2><ul><li>「通常用」「ドラム式専用」「部屋干し」など、ラベル上のタイプを確認。</li><li>本体と詰め替え、1袋と複数袋セットを分ける。</li><li>「1〜4個から選べる」の最低表示価格を4個セットの価格とみなさない。</li><li>送料・配送先・クーポン適用条件を確認。保有ポイントは商品価格から引かずに比べる。</li></ul></section>
<section class="card"><h2>2つの候補を100g単価で比較</h2><p>同じタイプ同士で入力してください。楽天側は購入する個数を選んだ後の送料込み総額を使います。</p><div class="formula">支払総額 ÷（1袋の容量 × 袋数）× 100</div><div class="offer-calc">{inputs}</div><p id="offer-comparison" class="result" aria-live="polite">2つの価格・容量を入力してください</p><p class="small">計算例：2100g×1袋が3000円なら約142.86円／100g、1400g×1袋が2100円なら150円／100g。前者は単価が低く、後者は一度の支払いが少なくなります。この数値は計算例で、現在の販売価格ではありません。</p></section>
<section class="card"><h2>今日のカテゴリデータで比較できる候補</h2><p class="small">データ取得：{esc(payload.get('updated_at', '取得日時はカテゴリページ参照'))}</p>{cards}<a class="cta primary" data-conversion-source="product_guide" href="../../products/?q=アタックZERO%202100g">2100gの楽天価格を検索 →</a><a class="cta secondary" data-conversion-source="product_guide" href="../../products/?q=アタックZERO%20ドラム式">ドラム式用の楽天価格を検索 →</a></section>
<section class="card"><h2>いくらなら買い？</h2><p>同じタイプの送料込み候補より単価が低く、使い切れる量なら購入候補です。大容量の単価が低くても、収納場所や当月の支払総額に合わなければ少量を選ぶ判断もできます。洗剤全体の100g最安値は、濃縮度が違うアタックZEROの買い目安にはそのまま使えません。</p><a class="cta secondary" href="../laundry-detergent-cost-per-use/">1回使用量までそろえて比較する</a><a class="cta secondary" href="../../categories/laundry/">他の洗濯洗剤の送料込み価格を見る</a></section>
<section class="card"><h2>よくある質問</h2><details><summary>楽天が必ず最安値ですか？</summary><p>いいえ。店頭価格や会員限定クーポンをすべて取得していないため、最安の店は断定できません。自分の購入条件で総額と単価を比べてください。</p></details><details><summary>旧パッケージでも比較できますか？</summary><p>同じブランド名でも容量や仕様が変わることがあります。商品名だけでなく、容量・用途・JANコードなどを確認してください。</p></details></section>
<p class="small">当サイトは楽天アフィリエイトを利用しています。価格・在庫・送料条件は変動します。</p></main>
<script>(()=>{{const ids=['price1','grams1','packs1','price2','grams2','packs2'];const fields=ids.map(id=>document.getElementById(id));function calc(){{const v=fields.map(x=>Number(x.value));const out=document.getElementById('offer-comparison');if(v.some(x=>!Number.isFinite(x)||x<=0)||!Number.isInteger(v[2])||!Number.isInteger(v[5])){{out.textContent='2つの価格・容量と整数の袋数を入力してください';return;}}const a=v[0]/(v[1]*v[2])*100,b=v[3]/(v[4]*v[5])*100;out.textContent='A：'+a.toFixed(2)+'円／100g ・ B：'+b.toFixed(2)+'円／100g。'+(Math.abs(a-b)<0.005?'単価は同じです。':(a<b?'A':'B')+'の単価が約'+Math.abs(a-b).toFixed(2)+'円低いです。');}}fields.forEach(x=>x.addEventListener('input',calc));}})();</script></body></html>'''
    path.write_text(markup, encoding='utf-8')


def finish_pages():
    urls = []
    for path in sorted(SITE.rglob('*.html')):
        markup = path.read_text(encoding='utf-8')
        markup = markup.replace('>楽天市場で確認する</a>', '>楽天で最新価格・送料を確認</a>')
        markup = markup.replace('>楽天市場で価格を見る</a>', '>楽天でこの商品の価格を見る</a>')
        if 'id="purchase-ux"' not in markup:
            markup = markup.replace('</head>', STYLE + '\n</head>', 1)
        markup = re.sub(r'(<a class="buy-button"[^>]*>.*?</a>)(?!<p class="purchase-note")', r'\1<p class="purchase-note">価格・在庫・地域別送料は楽天で最終確認</p>', markup)
        def image_size(match):
            tag = match.group(0)
            if not re.search(r'\bwidth=', tag): tag = tag[:-1] + ' width="128" height="128">'
            if 'decoding=' not in tag: tag = tag[:-1] + ' decoding="async">'
            return tag
        markup = re.sub(r'<img\b[^>]*>', image_size, markup)
        if path == SITE / 'index.html' and 'id="priority-categories"' not in markup:
            links = ''.join(f'<a href="categories/{key}/" data-conversion-source="category">{label}の値段比較</a>' for key,(label,_) in PRIORITY.items())
            block = f'<section id="priority-categories" aria-label="よく買う日用品を比較"><div class="purchase-links">{links}</div></section>'
            markup = markup.replace('<main class="container">', '<main class="container">' + block, 1)
        canonical = re.search(r'<link rel="canonical" href="([^"]+)"', markup)
        if canonical and canonical.group(1).startswith(BASE): urls.append(canonical.group(1))
        path.write_text(markup, encoding='utf-8')
    # Includes the pre-existing calculator guides omitted by their builder.
    ns = 'http://www.sitemaps.org/schemas/sitemap/0.9'
    ET.register_namespace('', ns)
    tree = ET.Element(f'{{{ns}}}urlset')
    for url in sorted(set(urls)):
        ET.SubElement(ET.SubElement(tree, f'{{{ns}}}url'), f'{{{ns}}}loc').text = url
    ET.ElementTree(tree).write(SITE / 'sitemap.xml', encoding='utf-8', xml_declaration=True)


def main():
    payload = json.loads((SITE / 'data.json').read_text(encoding='utf-8'))
    enhance_priority(payload)
    build_attack_guide(payload)
    finish_pages()
    print('Improved three priority categories, one product guide, CTAs and sitemap.')


if __name__ == '__main__':
    main()
