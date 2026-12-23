"""The move to the new address must not lose, mix or invent measurements."""
import datetime as dt
import re
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import measurement_address as address
import search_affiliate_joint_report as joint
import step6_effects as effects
import step7_google_monthly as monthly
from report_daily_clicks import aggregate

DAILY = "https://choice-kurashi.com/daily-cost-jp/"
FORMER = "https://stusaurus.github.io/daily-cost-jp/"


class AddressTests(unittest.TestCase):
    def test_new_address_uses_the_shared_property_and_a_one_site_filter(self):
        self.assertEqual(address.gsc_property(DAILY), "sc-domain:choice-kurashi.com")
        body = address.scoped({"type": "web"}, DAILY)
        rule = body["dimensionFilterGroups"][0]["filters"][0]
        self.assertTrue(re.search(rule["expression"], DAILY + "products/"))
        for other in ("https://choice-kurashi.com/baby-cost-jp/", "https://choice-kurashi.com/",
                      "https://choice-kurashi.com/daily-cost-jp-other/", FORMER,
                      "https://choice-kurashiXcom/daily-cost-jp/"):
            self.assertIsNone(re.search(rule["expression"], other))

    def test_former_property_and_exact_page_filters_are_unchanged(self):
        self.assertEqual(address.gsc_property(FORMER), FORMER)
        self.assertEqual(address.scoped({"type": "web"}, FORMER), {"type": "web"})
        exact = {"dimensionFilterGroups": [{"filters": [{"expression": DAILY}]}]}
        self.assertEqual(address.scoped(exact, DAILY), exact)

    def test_clicks_before_and_after_the_move_are_both_production(self):
        rows = [{"eventName": "affiliate_click", "pageLocation": site, "operator_test": "0",
                 "eventCount": "2"} for site in (DAILY, FORMER, "https://choice-kurashi.com/food-cost-jp/")]
        counts = aggregate(rows)
        self.assertEqual(counts["production_non_operator"], 4)
        self.assertEqual(counts["other_site"], 2)

    def test_joint_report_and_browser_audit_name_the_same_site(self):
        source = (SCRIPTS / "ga4_live_cta_audit.cjs").read_text(encoding="utf-8")
        self.assertIn("const SITE = '" + joint.GSC_SITE + "';", source)

    def test_seo_effect_never_compares_across_the_move(self):
        def pair(*days):
            return {"before": list(days[:2]), "after": list(days[2:])}
        self.assertEqual(effects.address_for(pair("2026-10-01", "2026-10-07", "2026-10-09", "2026-10-15")), FORMER)
        self.assertEqual(effects.address_for(pair("2027-01-01", "2027-01-07", "2027-01-09", "2027-01-15")), DAILY)
        self.assertIsNone(effects.address_for(pair("2026-12-10", "2026-12-16", "2026-12-18", "2026-12-24")))


class MonthlySearchTests(unittest.TestCase):
    def fetch(self, start, end, metrics, status=200):
        """metrics: property -> (clicks, impressions, position) or None."""
        calls = []

        class Session:
            def __init__(self, credentials):
                pass

            def post(self, url, json, timeout):
                prop = next(p for p in metrics if monthly.quote(p, safe="") in url)
                calls.append((prop, json))
                value = metrics[prop]
                rows = []
                if value and json.get("dimensions"):
                    rows = [{"keys": [start.isoformat()]}]
                elif value:
                    c, i, p = value
                    rows = [{"clicks": c, "impressions": i, "ctr": c / i if i else 0, "position": p}]
                return types.SimpleNamespace(status_code=status, json=lambda: {"rows": rows})

        google = types.ModuleType("google")
        auth = types.ModuleType("google.auth")
        auth.default = lambda scopes: (None, None)
        requests = types.ModuleType("google.auth.transport.requests")
        requests.AuthorizedSession = Session
        google.auth = auth
        modules = {"google": google, "google.auth": auth,
                   "google.auth.transport": types.ModuleType("google.auth.transport"),
                   "google.auth.transport.requests": requests}

        class Clock(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2027, 2, 10, tzinfo=tz)

        with patch.dict(sys.modules, modules), patch.object(monthly.dt, "datetime", Clock):
            return monthly.fetch_gsc(start, end), calls

    def test_month_before_the_move_reads_only_the_former_address(self):
        result, calls = self.fetch(dt.date(2026, 11, 1), dt.date(2026, 11, 30), {FORMER: (2, 100, 20)})
        self.assertEqual({p for p, _ in calls}, {FORMER})
        self.assertEqual(result["metrics"], {"clicks": 2, "impressions": 100, "ctr": 0.02, "position": 20})

    def test_month_of_the_move_adds_both_addresses(self):
        prop = address.GSC_DOMAIN_PROPERTY
        result, calls = self.fetch(dt.date(2026, 12, 1), dt.date(2026, 12, 31),
                                   {FORMER: (2, 100, 20), prop: (1, 300, 10)})
        self.assertEqual(result["metrics"], {"clicks": 3, "impressions": 400, "ctr": 0.0075, "position": 12.5})
        self.assertTrue(all("dimensionFilterGroups" in b for p, b in calls if p == prop))

    def test_zero_exposure_row_and_missing_rows_stay_unknown(self):
        prop = address.GSC_DOMAIN_PROPERTY
        result, _ = self.fetch(dt.date(2026, 12, 1), dt.date(2026, 12, 31), {FORMER: None, prop: (0, 0, 0)})
        self.assertEqual((result["status"], result["metrics"]), ("NO_ROWS", None))

    def test_failed_address_never_becomes_a_partial_total(self):
        with self.assertRaises(ValueError):
            self.fetch(dt.date(2026, 12, 1), dt.date(2026, 12, 31),
                       {FORMER: (2, 100, 20), address.GSC_DOMAIN_PROPERTY: (1, 300, 10)}, status=403)


if __name__ == "__main__":
    unittest.main()
