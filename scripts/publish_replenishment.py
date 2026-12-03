"""Publish the reviewed stock utility, not the QA preview or fixture data."""
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
PAGE = 'tools/replenishment/index.html'
URL = 'https://stusaurus.github.io/daily-cost-jp/tools/replenishment/'
ENTRY = 'replenishment-entry'
TARGETS = ('categories/index.html', 'categories/tissue/index.html',
           'categories/toilet-paper/index.html', 'categories/garbage-bag-45l/index.html')
LINK = ('<section id="replenishment-entry" class="comparison-tools" '
        'aria-labelledby="replenishment-entry-title">'
        '<h2 id="replenishment-entry-title">わが家のストック</h2>'
        '<p>手持ちの在庫から、補充時期と必要な購入量を確認できます。</p>'
        f'<a class="category-page-link" href="{URL}">在庫を確認する ↗</a></section>')


def apply(site=ROOT / 'site', root=ROOT):
    site, root = Path(site), Path(root)
    assets = site / 'assets'
    if not (assets / 'replenishment-marketplace.json').is_file():
        raise ValueError('Missing current marketplace snapshot')
    markup = (root / 'prototypes/replenishment/index.html').read_text(encoding='utf-8')
    old = '<meta name="robots" content="noindex,nofollow">'
    if markup.count(old) != 1:
        raise ValueError('Preview robots metadata changed')
    markup = markup.replace(old, '<meta name="robots" content="noindex,follow">'
        '<meta name="description" content="日用品の在庫と使用量から補充時期・必要購入量を計算する無料のストック管理ツール。登録情報はブラウザ内に保存します。">'
        f'<link rel="canonical" href="{URL}">', 1)
    markup = markup.replace('日用品コスパ比較・試作', '日用品コスパ比較', 1)
    markup = markup.replace('試作版。情報はこのブラウザに保存します。',
                            '試験公開版。入力した在庫情報はこのブラウザに保存します。', 1)
    for name in ('replenishment_model.js', 'replenishment_purchase_sets.js'):
        old = '../../scripts/' + name
        if markup.count(old) != 1:
            raise ValueError('Preview asset path changed')
        markup = markup.replace(old, '../../assets/' + name, 1)
    changes = {}
    for rel in TARGETS:
        path = site / rel
        text = path.read_text(encoding='utf-8')
        soup = BeautifulSoup(text, 'html.parser')
        if soup.find(id=ENTRY):
            continue
        if len(soup.select('main')) != 1 or text.count('</main>') != 1:
            raise ValueError('Replenishment entry template changed: ' + rel)
        changes[path] = text.replace('</main>', LINK + '</main>', 1)
    page = site / PAGE
    page.parent.mkdir(parents=True, exist_ok=True)
    for name in ('replenishment_model.js', 'replenishment_purchase_sets.js'):
        (assets / name).write_bytes((root / 'scripts' / name).read_bytes())
    page.write_text(markup, encoding='utf-8')
    for path, text in changes.items():
        path.write_text(text, encoding='utf-8')
    return page


if __name__ == '__main__':
    print('Replenishment pilot generated:', apply())
