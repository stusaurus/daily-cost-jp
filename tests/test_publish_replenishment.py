import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from bs4 import BeautifulSoup
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from publish_replenishment import apply, PAGE, URL, TARGETS, ROOT


class PublicationTest(unittest.TestCase):
    def test_only_expected_entries_and_live_snapshot(self):
        with TemporaryDirectory() as tmp:
            site = Path(tmp)
            assets = site / 'assets'
            assets.mkdir()
            snapshot = assets / 'replenishment-marketplace.json'
            snapshot.write_text('{"version":1,"status":"unavailable","groups":[]}')
            original = snapshot.read_bytes()
            for rel in (*TARGETS, 'index.html', 'categories/laundry/index.html'):
                page = site / rel
                page.parent.mkdir(parents=True, exist_ok=True)
                page.write_text('<main><h1>Original</h1></main>')
            self.assertEqual(apply(site), site / PAGE)
            doc = BeautifulSoup((site / PAGE).read_text(encoding='utf-8'), 'html.parser')
            self.assertEqual(doc.select_one('meta[name=robots]')['content'], 'noindex,follow')
            self.assertEqual(doc.select_one('link[rel=canonical]')['href'], URL)
            self.assertTrue(doc.select_one('meta[name=description]')['content'])
            self.assertEqual(snapshot.read_bytes(), original)
            self.assertEqual(len(doc.select('h1')), 1)
            for name in ('replenishment_model.js', 'replenishment_purchase_sets.js'):
                self.assertTrue(doc.find('script', src='../../assets/' + name))
                self.assertEqual((assets / name).read_bytes(), (ROOT / 'scripts' / name).read_bytes())
            apply(site)
            for rel in TARGETS:
                soup = BeautifulSoup((site / rel).read_text(), 'html.parser')
                self.assertEqual(len(soup.select('#replenishment-entry')), 1)
                self.assertEqual(soup.select_one('#replenishment-entry a')['href'], URL)
            for rel in ('index.html', 'categories/laundry/index.html'):
                self.assertEqual((site / rel).read_text(), '<main><h1>Original</h1></main>')
            snapshot.unlink()
            with self.assertRaises(ValueError):
                apply(site)


if __name__ == '__main__':
    unittest.main()
