import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as Row
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from replenishment_marketplace import snapshot

NOW = datetime(2026, 12, 3, 9, tzinfo=timezone.utc)
JAN = '4562345603538'


def group(pack=3, unit='枚', jan=JAN, shipping=0, duplicate_market=False):
    return (Row(jan=jan, unit=unit, amount=10, label='45L 半透明 0.015mm',
                label_includes_quantity=False), pack,
            (Row(marketplace='rakuten', price=700, shipping=0, total=700, url='private'),
             Row(marketplace='rakuten' if duplicate_market else 'yahoo', price=650,
                 shipping=shipping, total=None if shipping is None else 650 + shipping)))


class SnapshotTest(unittest.TestCase):
    def run_snapshot(self, groups, r=NOW, y=NOW):
        return snapshot(groups, r, y, NOW)

    def test_exact_quantity_and_prices(self):
        row = self.run_snapshot([group()])['groups'][0]
        self.assertEqual(row['quantity'], 30)
        self.assertEqual(row['anchor'], 'compare-' + JAN + '-3')
        self.assertEqual(row['title'], '45L 半透明 0.015mm 10枚 × 3パック')
        self.assertEqual(row['offers'][1]['total'], 650)
        self.assertNotIn('url', row['offers'][0])

    def test_freshness(self):
        for t in (None, NOW.replace(tzinfo=None), NOW-timedelta(hours=25), NOW+timedelta(minutes=6)):
            self.assertEqual(self.run_snapshot([group()], r=t)['groups'], [])
            self.assertEqual(self.run_snapshot([group()], y=t)['groups'], [])
        self.assertEqual(self.run_snapshot([group()], r=NOW-timedelta(hours=24))['status'], 'available')

    def test_invalid_group(self):
        for g in (group(pack=0), group(pack=True), group(unit='袋'), group(jan='4562345603539'),
                  group(duplicate_market=True), group(shipping=-1)):
            self.assertEqual(self.run_snapshot([g])['groups'], [])
        self.assertEqual(self.run_snapshot([group(), group()])['groups'], [])
        self.assertEqual(self.run_snapshot([group(), group(unit='袋')])['groups'], [])

    def test_unknown_shipping(self):
        row = self.run_snapshot([group(shipping=None)])['groups'][0]
        self.assertIsNone(row['offers'][1]['shipping'])
        self.assertIsNone(row['offers'][1]['total'])

    def test_no_data(self):
        self.assertEqual(self.run_snapshot([])['status'], 'unavailable')
        self.assertEqual(self.run_snapshot([])['groups'], [])


if __name__ == '__main__':
    unittest.main()
