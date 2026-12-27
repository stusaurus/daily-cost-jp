"""Compare checkout choices across the offers actually published on the page.

The purpose layer retains its own approval, freshness and pause gates. Merely
being present in the acquisition pool never makes an offer eligible here.
"""
import html
import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from bs4 import BeautifulSoup
from payment_insights import payment_insight
from comparison_units import comparison_unit, quantity_label, toilet_ply_length
from product_display import clean_display_name
from step4_recommendations import select_category

CSS='''.buying-decisions{margin:16px 0;padding:18px;border:1px solid #cfc7b9;border-radius:14px;background:#fff}.buying-decisions h2{font-size:21px;margin:0 0 8px}.buying-decisions p{font-size:14px;line-height:1.7}.buying-decisions table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:14px}.buying-decisions th,.buying-decisions td{padding:10px 5px;text-align:left;border-bottom:1px solid #ddd;overflow-wrap:anywhere}.buying-decisions th:first-child{width:22%}.decision-product,.decision-shop{display:block;line-height:1.6;margin-bottom:5px}.decision-shop{font-size:12px;color:#5f5650}.buying-decisions a{display:inline-flex;align-items:center;min-height:44px;color:#743425;font-weight:bold}.buying-decisions a:focus-visible{outline:3px solid #166f81}@media(max-width:400px){.buying-decisions{padding:12px}.buying-decisions table{font-size:12px}}'''


def published_purpose_offers(doc, category, cid):
    """Require the strict selector AND the exact rendered, approved offer.

    Reuse selection without widening its product/quantity/shipping criteria.
    No purpose section (disabled, stale or paused) means no extra choices.
    """
    section = doc.select_one(f'.step4-recommendations[data-step4-category="{cid}"]')
    if section is None:
        return []
    selected = select_category(cid, category)
    result = []
    choices = [(purpose, row) for purpose, row in selected['slots'].items() if row]
    if cid == 'laundry' and selected.get('everyday_value'):
        choices.append(('everyday-value', selected['everyday_value']))
    for purpose, row in choices:
        anchor = f'{cid}-purpose-{purpose}'
        card = section.select_one(f'[id="{anchor}"][data-purpose="{purpose}"]')
        link = card.select_one('a.buy-button') if card else None
        offer = row['offer']
        if (link is None or offer.get('postage') != '送料込み' or
                link.get('href') != offer['url'] or
                link.get('data-id') != row['spec_ref'] or
                link.get('data-category-id') != cid or
                link.get('data-purchase-purpose') != purpose):
            continue
        try:
            total = Decimal(str(offer['price']))
            value = Decimal(str(row['unit'][1]))
            if (Decimal(link.get('data-shipping-price', 'NaN')) != total or
                    not total.is_finite() or total <= 0 or
                    not value.is_finite() or value <= 0):
                continue
        except (InvalidOperation, ValueError, TypeError):
            continue
        result.append(('／' + row['unit'][0],
                       (total, value, anchor, quantity_label(offer)), offer))
    return result

def render(markup, category, cid):
    doc=BeautifulSoup(markup,'html.parser')
    groups={}
    details={}
    published_urls=set()
    offers={x.get('url'):x for x in category.get('items',[]) if isinstance(x,dict)}
    for card in doc.select(f'article.product-card[id^="{cid}-rank-"]'):
        link=card.select_one('a.buy-button');price=card.select_one('.lab-price-value');unit=card.select_one('.lab-price-unit');quantity=card.select_one('.purchase-summary')
        if not all([link,price,unit,quantity]):continue
        offer=offers.get(link.get('href'))
        if not offer or offer.get('postage')!='送料込み':continue
        # A box without its sheet count, or a roll without its length/ply,
        # cannot answer the normalized price question at this entry point.
        # Keep those offers in the source ranking; do not rank them here.
        if cid in ('tissue','toilet-paper'):
            normalized=comparison_unit(cid,offer)
            if not normalized or unit.get_text(' ',strip=True)!='／'+normalized[0]:continue
        try:
            total=Decimal(link['data-shipping-price']);value=Decimal(re.sub(r'[^0-9.]','',price.get_text()))
            if total!=Decimal(str(offer['price'])) or total<=0 or not total.is_finite() or value<=0 or not value.is_finite():continue
        except (KeyError,InvalidOperation):continue
        groups.setdefault(unit.get_text(' ',strip=True),[]).append((total,value,card['id'],quantity.get_text(' ',strip=True)))
        details[card['id']]=offer
        published_urls.add(offer['url'])
    purpose_count=0
    for unit,record,offer in published_purpose_offers(doc,category,cid):
        if offer['url'] in published_urls:
            continue
        groups.setdefault(unit,[]).append(record)
        details[record[2]]=offer
        published_urls.add(offer['url'])
        purpose_count+=1
    rows=[]
    insights=[]
    e=html.escape
    for unit,items in groups.items():
        finding=payment_insight([{'id':anchor,'unit_key':unit,'checkout_yen':total,'unit_yen':value,'shipping_verified':True} for total,value,anchor,qty in items])
        if finding:
            group_label = unit.removeprefix('／') + '：' if cid == 'toilet-paper' else ''
            insights.append('<p class="decision-insight" role="note"><strong>'+e(group_label + finding['title'])+'</strong>：今回の支払額は単価最安の候補の方が¥'+f"{finding['checkout_difference_yen']:,.0f}"+'高くなります。必要量・保管場所・商品の適合性を確認してください。</p>')
        for label,pick in [('支払総額を抑える',min(items,key=lambda x:(x[0],x[1],x[2]))),('単価を抑える',min(items,key=lambda x:(x[1],x[0],x[2])))]:
            total,value,anchor,qty=pick
            offer=details[anchor]
            name=clean_display_name(str(offer.get('name','')))
            short=name if len(name)<=36 else name[:36]+'…'
            product=(f'<span class="decision-product" title="{e(name,quote=True)}">{e(short)}</span>' if name else '')
            shop=(f'<span class="decision-shop">{e(str(offer["shop"]))}</span>' if offer.get('shop') else '')
            if cid == 'toilet-paper':
                label = unit.removeprefix('／').removesuffix('10m') + '・' + label
            rows.append(f'<tr data-decision-target="{e(anchor)}"><th scope="row">{label}</th><td>{product}{shop}{e(qty)}<br>¥{total:,.0f}</td><td><span class="decision-unit">¥{value:,.2f}{e(unit)}</span><br><a href="#{e(anchor)}">商品・条件を見る ↓</a></td></tr>')
    if not rows:return ''
    extra='<p><a href="/daily-cost-jp/tools/laundry-cost-per-wash/">濃縮度が違う洗剤は、ラベル使用量で1回費用を比較 →</a></p>' if cid=='laundry' else ''
    scope=('掲載ランキングと、表示中の「買う量から選ぶ」の商品を' if purpose_count else '掲載ランキングの商品を')
    return ('<section id="buying-decisions" class="buying-decisions" aria-labelledby="buying-decisions-title"><h2 id="buying-decisions-title">単価と支払総額、どちらを優先する？</h2>'
        '<p>'+scope+'、1セット購入時の金額と単価の2通りで比較。必要な量と保管場所も確認してください。</p><table><thead><tr><th>選ぶ基準</th><th>商品・販売数量・送料込価格</th><th>単価・商品詳細</th></tr></thead><tbody>'+''.join(rows)+'</tbody></table>'+''.join(insights)+
        '<p>同じ商品が両方に入る場合があります。異なる銘柄・数量の価格差は、同一商品の値引き額ではありません。重ね数・比較単位が違う商品同士は順位付けしません。</p>'+extra+'</section>')

ANSWER_CSS='''.paper-answer{margin:16px 0;padding:18px;border:1px solid #cfc7b9;border-radius:14px;background:#fff}.paper-answer h2{font-size:21px;line-height:1.5;margin:4px 0 8px}.paper-answer p{font-size:14px;line-height:1.7;margin:0}.paper-answer ul{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:12px;list-style:none;margin:14px 0;padding:0}.paper-answer li{min-width:0;display:flex;flex-direction:column;gap:8px;padding:16px;border:1px solid #ddd;border-radius:12px;overflow-wrap:anywhere}.paper-answer h3{font-size:16px;margin:0}.paper-answer strong{font-size:26px}.paper-answer li a{margin-top:auto;display:flex;align-items:center;justify-content:center;min-height:48px;padding:8px 14px;border-radius:8px;background:#743425;color:#fff;font-weight:bold;text-decoration:none}.paper-answer li a:focus-visible{outline:3px solid #166f81;outline-offset:3px}.paper-answer .paper-note{font-size:12px;color:#5f5650}'''


def toilet_paper_answer(markup, category, decisions):
    """Answer first: the cheapest length of each ply, taken from the verified rows only."""
    doc = BeautifulSoup(markup, 'html.parser')
    offers = {}
    for row in [*category.get('items', []), *category.get('purpose_candidates', []), category.get('small_pack_offer')]:
        if isinstance(row, dict) and row.get('url'):
            offers.setdefault((row['url'], str(row.get('price'))), row)
    e = html.escape
    cards = []
    lows = []
    for row in BeautifulSoup(decisions, 'html.parser').select('tbody tr'):
        if not row.th.get_text().endswith('単価を抑える'):
            continue
        card = doc.find(id=row['data-decision-target'])
        link = card.select_one('a.buy-button') if card else None
        offer = next((o for (url, _), o in offers.items() if link and url == link.get('href')
                      and Decimal(str(o['price'])) == Decimal(link.get('data-shipping-price', '-1'))), None)
        spec = toilet_ply_length(offer) if offer else None
        normalized = comparison_unit('toilet-paper', offer) if offer else None
        if not spec or not normalized:
            continue
        ply, length = spec
        rolls = round(float(offer['price']) / float(offer['unit_price']))
        base = 60 if ply == 'シングル' else 30
        name = clean_display_name(str(offer.get('name', '')))
        same_length = '' if length == base else f'<br>{base}m巻きなら約{length * rolls / base:,.0f}ロール分の長さ'
        lows.append((ply, normalized[1]))
        cards.append(
            f'<li><h3>{ply}</h3><p><strong>¥{normalized[1]:,.1f}</strong> / 10m</p>'
            f'<p>{length:g}m×{rolls}ロールで¥{float(offer["price"]):,.0f}（送料込み）{same_length}</p>'
            f'<p class="paper-note">{e(name[:60])}</p>'
            f'<a href="{e(offer["url"], quote=True)}" target="_blank" rel="nofollow sponsored noopener" '
            f'data-conversion-source="product_guide" data-category-id="toilet-paper" '
            f'data-id="{e(link.get("data-id", ""), quote=True)}" data-product-name="{e(name, quote=True)}" '
            f'data-shipping-price="{e(link["data-shipping-price"], quote=True)}">楽天で価格と在庫を見る</a></li>')
    if not cards:
        return ''
    heading = '、'.join(f'{ply}は10m¥{value:,.1f}' for ply, value in lows)
    return ('<section id="paper-answer" class="paper-answer" aria-labelledby="paper-answer-title">'
            '<p>PR・先に答え</p>'
            f'<h2 id="paper-answer-title">いま安いのは、{heading}から</h2>'
            '<p>1ロールの長さが違うので、値段は「10mあたり」で比べるのが確実です。ロール数だけでは比べられません。</p>'
            f'<ul>{"".join(cards)}</ul>'
            '<p class="paper-note">掲載中の、長さ・重ね数・送料込みを確認できた商品だけの比較です。'
            'シングルとダブルは同じ長さでも紙の量が違うため、分けて見てください。'
            '長巻きや芯なしは、お使いのホルダーに入るか先に確かめてください。肌ざわりは比べていません。'
            '価格・在庫・地域別の送料は楽天で確認してください。楽天アフィリエイト広告を利用しています。</p></section>')


def build(site=Path('site')):
    catalog=json.loads((site/'data.json').read_text())
    for cid in ('laundry','tissue','toilet-paper'):
        path=site/'categories'/cid/'index.html';raw=path.read_text()
        if 'id="buying-decisions"' in raw:continue
        block=render(raw,catalog['categories'].get(cid,{}),cid)
        main=re.search(r'<main\b[^>]*>',raw)
        if block and main:
            position = main.end()
            prefix = ''
            if cid == 'laundry':
                # Other generators (notably build_laundry_cost_page) may insert
                # sections before the navigation. Move only the existing,
                # unique direct-child nav with its verified in-page target.
                doc = BeautifulSoup(raw, 'html.parser')
                root = doc.find('main')
                navs = doc.select('#marketplace-navigation')
                targets = doc.select('#marketplace-comparison')
                matches = list(re.finditer(r'<nav\b(?=[^>]*\bid="marketplace-navigation")[^>]*>.*?</nav>', raw, re.S))
                if (len(navs) == len(targets) == len(matches) == 1 and root is not None
                        and navs[0].parent is root and targets[0].parent is root
                        and navs[0].select_one('a[href="#marketplace-comparison"][data-marketplace-entry="category"][data-category-id="laundry"]')):
                    nav = matches[0]
                    prefix = nav.group() + '\n'
                    raw = raw[:nav.start()] + raw[nav.end():]
            answer = toilet_paper_answer(raw, catalog['categories'].get(cid, {}), block) if cid == 'toilet-paper' else ''
            raw=raw[:position]+prefix+answer+block+raw[position:]
            raw=raw.replace('</head>','<style id="buying-decisions-css">'+CSS+(ANSWER_CSS if answer else '')+'</style></head>',1)
            path.write_text(raw)
if __name__=='__main__':build()
