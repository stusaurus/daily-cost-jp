import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_replenishment_preview import build_preview, ROOT


class PreviewTest(unittest.TestCase):
    def test_isolation_and_assets(self):
        with TemporaryDirectory(dir=ROOT) as tmp:
            out = Path(tmp) / 'preview'
            page = build_preview(output=out)
            self.assertEqual(page, out / 'tools/replenishment/index.html')
            text = page.read_text(encoding='utf-8')
            self.assertIn('noindex,nofollow', text)
            for name in ('replenishment_model.js', 'replenishment_purchase_sets.js'):
                self.assertIn('../../assets/' + name, text)
                self.assertEqual((out / 'assets' / name).read_bytes(), (ROOT / 'scripts' / name).read_bytes())
            data = out / 'assets/replenishment-marketplace.json'
            self.assertEqual(json.loads(data.read_text())['groups'], [])
            fixture = Path(tmp) / 'snapshot.json'
            fixture.write_text('{"version":1,"category":"garbage-bag-45l","status":"available","groups":[{"fixture":true}]}')
            build_preview(output=out, snapshot_path=fixture)
            self.assertEqual(json.loads(data.read_text())['groups'], [{'fixture': True}])
            fixture.write_text('broken JSON')
            build_preview(output=out, snapshot_path=fixture)
            self.assertEqual(json.loads(data.read_text())['groups'], [])
            for invalid in (ROOT / 'site', ROOT / 'site/tools', ROOT, ROOT.parent):
                with self.assertRaises(ValueError):
                    build_preview(output=invalid)


if __name__ == '__main__':
    unittest.main()
