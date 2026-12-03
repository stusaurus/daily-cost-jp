"""Export already matched marketplace groups for the replenishment pilot.

No network, merchant links, additional matching, or public build side effects.
The caller must supply groups selected for the current rendered category page.
"""
from datetime import datetime, timedelta
from collections import Counter
import re
import json

CATEGORY = 'garbage-bag-45l'


def fresh(value, now):
    return (isinstance(value, datetime) and value.tzinfo is not None
            and isinstance(now, datetime) and now.tzinfo is not None
            and -timedelta(minutes=5) <= now - value <= timedelta(hours=24))


def valid_jan13(value):
    return (isinstance(value, str) and re.fullmatch(r'[0-9]{13}', value)
            and sum(int(d) * (3 if i % 2 else 1)
                    for i, d in enumerate(reversed(value))) % 10 == 0)


def count(value):
    return type(value) is int and 0 < value <= 9007199254740991


def money(value):
    return type(value) is int and 0 <= value <= 9007199254740991


def snapshot(groups, rakuten_updated, yahoo_updated, now):
    empty = {'version': 1, 'category': CATEGORY, 'status': 'unavailable', 'groups': []}
    if not fresh(rakuten_updated, now) or not fresh(yahoo_updated, now):
        return empty
    result = []
    seen = Counter()
    for product, pack, offers in groups:
        if not valid_jan13(product.jan) or not count(pack):
            continue
        key = f'compare-{product.jan}-{pack}'
        seen[key] += 1
        if (product.unit != '枚' or not count(product.amount)
                or not count(product.amount * pack) or not product.label.strip()
                or len(offers) != 2 or {o.marketplace for o in offers} != {'rakuten', 'yahoo'}):
            continue
        prices = []
        for offer in offers:
            if not count(offer.price):
                break
            shipping, total = offer.shipping, offer.total
            if shipping is None:
                if total is not None:
                    break
            elif not money(shipping) or not money(total) or total != offer.price + shipping:
                break
            prices.append({'marketplace': offer.marketplace, 'price': offer.price,
                           'shipping': shipping, 'total': total})
        if len(prices) != 2 or not any(o['total'] is not None for o in prices):
            continue
        label = product.label
        if not product.label_includes_quantity:
            quantity = f'{product.amount:,}枚'
            if product.amount == 1:
                quantity = f'{pack:,}枚'
            elif pack > 1:
                quantity += f' × {pack}パック'
            label += ' ' + quantity
        result.append({'category': CATEGORY, 'jan': product.jan, 'unit': '枚',
                       'unitAmount': product.amount, 'pack': pack,
                       'quantity': product.amount * pack, 'title': label,
                       'specification': product.label,
                       'anchor': key, 'offers': prices})
    result = [row for row in result if seen[row['anchor']] == 1]
    return {**empty, 'status': 'available' if result else 'unavailable',
            'rakutenUpdatedAt': rakuten_updated.isoformat(),
            'yahooUpdatedAt': yahoo_updated.isoformat(), 'groups': result}


def write_snapshot(site, groups, rakuten_updated, yahoo_updated, now):
    """Export only groups with exactly one matching rendered anchor in this build."""
    from bs4 import BeautifulSoup
    payload = snapshot(groups, rakuten_updated, yahoo_updated, now)
    page = site / 'categories' / CATEGORY / 'index.html'
    if payload['groups'] and page.is_file():
        doc = BeautifulSoup(page.read_text(encoding='utf-8'), 'html.parser')
        verified = []
        for row in payload['groups']:
            matches = doc.find_all(id=row['anchor'])
            if len(matches) != 1 or matches[0].name != 'h3':
                continue
            heading = matches[0]
            card = heading.find_parent('article', class_='marketplace-product')
            if card is None or heading.get_text() != row['title']:
                continue
            if any(card.get(key) != str(value) for key, value in {
                'data-jan': row['jan'], 'data-pack': row['pack'],
                'data-unit-amount': row['unitAmount'], 'data-unit': row['unit']
            }.items()):
                continue
            verified.append(row)
        payload['groups'] = verified
    else:
        payload['groups'] = []
    payload['status'] = 'available' if payload['groups'] else 'unavailable'
    assets = site / 'assets'
    assets.mkdir(parents=True, exist_ok=True)
    target = assets / 'replenishment-marketplace.json'
    temp = target.with_suffix('.tmp')
    temp.write_text(json.dumps(payload, ensure_ascii=False) + '\n', encoding='utf-8')
    temp.replace(target)
    return payload
