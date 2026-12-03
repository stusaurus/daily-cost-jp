"""Fail a Pages deployment on broken internal destinations or tagging metadata."""
from __future__ import annotations
from collections import defaultdict
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote
import xml.etree.ElementTree as ET

BASE = 'https://stusaurus.github.io/daily-cost-jp/'


def has_one_ga4_config(text):
    prefix = "gtag('config', 'G-GFVSZ8YDQ5'"
    approved = (prefix + ")", prefix + ", window.dailyCostMeasurementContext())")
    return text.count(prefix) == 1 and sum(text.count(call) for call in approved) == 1


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.canonical, self.schema = [], [], []
        self.ids, self.meta = set(), {}
        self.h1, self.title = 0, ''
        self.in_title = self.in_schema = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('id'): self.ids.add(a['id'])
        if tag == 'a': self.links.append(a)
        if tag == 'link' and a.get('rel') == 'canonical': self.canonical.append(a.get('href'))
        if tag == 'meta': self.meta[a.get('name', a.get('property', ''))] = a.get('content', '')
        if tag == 'h1': self.h1 += 1
        if tag == 'title': self.in_title = True
        if tag == 'script' and a.get('type') == 'application/ld+json': self.in_schema = True

    def handle_endtag(self, tag):
        if tag == 'title': self.in_title = False
        if tag == 'script': self.in_schema = False

    def handle_data(self, data):
        if self.in_title: self.title += data
        if self.in_schema: self.schema.append(data)


def validate(root=Path('site')):
    pages, errors = {}, []
    titles, descriptions = defaultdict(list), defaultdict(list)
    for path in root.rglob('*.html'):
        text = path.read_text(encoding='utf-8')
        rel = path.relative_to(root).as_posix()
        if rel.startswith('google') and '/' not in rel:
            continue  # Ownership verification file is not an indexable content page.
        page = Page(); page.feed(text); pages[rel] = page
        expected = BASE + rel.removesuffix('index.html')
        if rel == '404.html':
            if 'noindex' not in page.meta.get('robots', '').lower(): errors.append(f'{rel}: 404 must be noindex')
        elif page.canonical != [expected]:
            errors.append(f'{rel}: canonical mismatch {page.canonical}')
        if page.h1 != 1: errors.append(f'{rel}: expected one H1')
        if not page.title or not page.meta.get('description'): errors.append(f'{rel}: missing title/description')
        if rel == 'tools/replenishment/index.html':
            if page.meta.get('robots') != 'noindex,follow': errors.append(f'{rel}: pilot must be noindex,follow')
        elif rel != '404.html' and 'noindex' in page.meta.get('robots', '').lower(): errors.append(f'{rel}: unexpectedly noindex')
        titles[page.title].append(rel); descriptions[page.meta.get('description')].append(rel)
        for schema in page.schema:
            try: json.loads(schema)
            except ValueError: errors.append(f'{rel}: invalid JSON-LD')
        if not has_one_ga4_config(text): errors.append(f'{rel}: missing/duplicate GA4 config')
        if 'data.operator_test = operator ?' not in text: errors.append(f'{rel}: missing explicit operator flag')
    rakuten = 0
    for rel, page in pages.items():
        for link in page.links:
            href = link.get('href', '')
            url = urlsplit(urljoin(BASE + rel, href))
            if url.hostname == 'stusaurus.github.io' and url.path.startswith('/daily-cost-jp/'):
                target = unquote(url.path.removeprefix('/daily-cost-jp/'))
                if not target or target.endswith('/'): target += 'index.html'
                if target not in pages: errors.append(f'{rel}: missing page {target}')
                elif url.fragment and unquote(url.fragment) not in pages[target].ids:
                    errors.append(f'{rel}: missing anchor {target}#{url.fragment}')
            elif url.hostname and (url.hostname == 'rakuten.co.jp' or url.hostname.endswith('.rakuten.co.jp')):
                rakuten += 1
                if '&amp;' in href: errors.append(f'{rel}: double-escaped Rakuten parameters')
                if url.scheme != 'https': errors.append(f'{rel}: insecure Rakuten link')
                if link.get('target') == '_blank' and 'noopener' not in link.get('rel', ''):
                    errors.append(f'{rel}: unsafe new tab')
    for kind, mapping in [('title', titles), ('description', descriptions)]:
        for group in mapping.values():
            if len(group) > 1: errors.append(f'duplicate {kind}: {group}')
    for cid in ('tissue','toilet-paper','laundry'):
        if f'categories/{cid}/index.html' not in pages: errors.append(f'priority category missing: {cid}')
    for required in ('today/index.html','categories/index.html','guides/tissue-price-per-box/index.html','guides/toilet-paper-price-per-meter/index.html','guides/laundry-detergent-cost-per-use/index.html'):
        if required not in pages: errors.append(f'important page missing: {required}')
    if (root / 'assets/purchase-tools.js').exists() and not (root / 'assets/comparison-catalog.json').exists():
        errors.append('Purchase tools catalog missing')
    sitemap = ET.parse(root / 'sitemap.xml')
    entries = [n.text for n in sitemap.iter() if n.tag.endswith('}loc')]
    actual = set(entries)
    if len(entries) != len(actual): errors.append('sitemap has duplicate URLs')
    robots = (root / 'robots.txt').read_text() if (root / 'robots.txt').exists() else ''
    if 'Sitemap: ' + BASE + 'sitemap.xml' not in robots.splitlines(): errors.append('robots sitemap declaration missing')
    expected = {p.canonical[0] for rel, p in pages.items() if rel not in ('404.html', 'tools/replenishment/index.html') and len(p.canonical) == 1}
    if actual != expected: errors.append('sitemap does not cover exactly the canonical pages')
    return errors, {'pages': len(pages), 'rakuten_links': rakuten, 'sitemap_urls': len(actual)}


if __name__ == '__main__':
    errors, stats = validate()
    print(json.dumps(stats))
    if errors: raise SystemExit('\n'.join(errors))
    print('Generated site checks passed.')
