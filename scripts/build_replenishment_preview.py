"""Assemble a noindex QA preview outside the production site's output directory.

No product API requests. No deployment. Reuse a generated snapshot when provided.
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EMPTY = {'version': 1, 'category': 'garbage-bag-45l', 'status': 'unavailable', 'groups': []}


def build_preview(root=ROOT, output=None, snapshot_path=None):
    root = Path(root).resolve()
    output = Path(output or root / 'qa-replenishment-site').resolve()
    production = (root / 'site').resolve()
    if output == production or production in output.parents or output in production.parents:
        raise ValueError('QA preview must stay outside the production directory')
    if output == root or root not in output.parents:
        raise ValueError('QA preview output must be inside the repository')
    page = output / 'tools' / 'replenishment' / 'index.html'
    assets = output / 'assets'
    page.parent.mkdir(parents=True, exist_ok=True)
    assets.mkdir(parents=True, exist_ok=True)
    markup = (root / 'prototypes' / 'replenishment' / 'index.html').read_text(encoding='utf-8')
    if '<meta name="robots" content="noindex,nofollow">' not in markup:
        raise ValueError('Preview must be noindex')
    for name in ('replenishment_model.js', 'replenishment_purchase_sets.js'):
        old = '../../scripts/' + name
        if markup.count(old) != 1:
            raise ValueError('Unexpected preview script reference: ' + name)
        markup = markup.replace(old, '../../assets/' + name, 1)
        (assets / name).write_bytes((root / 'scripts' / name).read_bytes())
    snapshot = EMPTY
    if snapshot_path and Path(snapshot_path).is_file():
        try:
            data = json.loads(Path(snapshot_path).read_text(encoding='utf-8'))
            if (isinstance(data, dict) and data.get('version') == 1 and
                    data.get('category') == 'garbage-bag-45l' and isinstance(data.get('groups'), list)):
                snapshot = data
        except (OSError, ValueError):
            pass
    (assets / 'replenishment-marketplace.json').write_text(
        json.dumps(snapshot, ensure_ascii=False) + '\n', encoding='utf-8')
    page.write_text(markup, encoding='utf-8')
    return page


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--snapshot', type=Path)
    args = parser.parse_args()
    print(build_preview(snapshot_path=args.snapshot))
