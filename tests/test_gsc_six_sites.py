import datetime as dt
import unittest

from scripts import gsc_six_sites as g


PROPERTY = "sc-domain:choice-kurashi.com"


class Response:
    def __init__(self, status=200, payload=None):
        self.status_code = status
        self.payload = payload if payload is not None else {}

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self):
        self.calls = []

    def post(self, url, json=None, timeout=None):
        self.calls.append((url, json, timeout))
        if json.get("dimensions") == ["page"]:
            return Response(payload={"rows": [{
                "keys": [g.SITES[0][1] + "categories/tissue/"],
                "clicks": 2, "impressions": 40, "ctr": 0.05, "position": 12,
            }]})
        return Response(payload={"rows": [{
            "clicks": 1, "impressions": 30, "ctr": 1 / 30, "position": 10,
        }]})


class SixSiteReportTests(unittest.TestCase):
    def test_exact_sites_are_configured(self):
        self.assertEqual(len(g.SITES), 6)
        self.assertEqual(len(set(url for _, url in g.SITES)), 6)

    def test_lagged_non_overlapping_windows(self):
        windows = g.date_windows(dt.date(2026, 10, 14))
        self.assertEqual(windows["last_7"], ["2026-10-05", "2026-10-11"])
        self.assertEqual(windows["prior_7"], ["2026-09-28", "2026-10-04"])
        self.assertEqual(windows["last_28"], ["2026-09-14", "2026-10-11"])
        self.assertEqual(windows["prior_28"], ["2026-08-17", "2026-09-13"])

    def test_no_rows_is_not_reported_as_zero(self):
        data = g.aggregate({})
        self.assertEqual(data["status"], "NO_ROWS")
        self.assertIsNone(data["metrics"])

    def test_explicit_zero_api_row_is_observed_with_undefined_rank(self):
        row = {'clicks': 0, 'impressions': 0, 'ctr': 0, 'position': 0}
        result = g.aggregate({'rows': [row]})
        self.assertEqual(result, {'status': 'OBSERVED', 'metrics': {
            'clicks': 0, 'impressions': 0, 'ctr': 0.0, 'position': None}})
        self.assertIsNone(g.aggregate({})['metrics'])
        for bad in ({**row, 'clicks': 1}, {**row, 'ctr': .5},
                    {**row, 'position': 2}, {**row, 'impressions': 1}):
            with self.assertRaises(ValueError):
                g.safe_metrics(bad)

    def test_explicit_zero_site_connects_but_missing_site_stays_unknown(self):
        class ZeroSession(FakeSession):
            def post(self, url, json=None, timeout=None):
                if json.get('dimensions'):
                    return Response(payload={'rows': []})
                return Response(payload={'rows': [{
                    'clicks': 0, 'impressions': 0, 'ctr': 0, 'position': 0}]})
        report = g.make_report(dt.date(2026, 10, 14), ZeroSession(),
                               {PROPERTY: 'siteRestrictedUser'})
        self.assertEqual(report['status'], 'READY')
        self.assertEqual(report['sites'][3]['status'], 'OBSERVED')
        self.assertEqual(report['sites'][3]['windows']['last_28']['metrics']['impressions'], 0)
        self.assertEqual(report['former_address_sites'][0]['windows'], {})
        rendered = g.markdown(report)
        self.assertIn('| 食品 | 0 | 0 | 0.0% | 不明 |', rendered)
        self.assertIn('| 日用品 | 直近28日 | 0 / 0 | 不明 |', rendered)

    def test_invalid_metrics_rejected(self):
        for item in (
            {"clicks": 2, "impressions": 1, "ctr": .5, "position": 5},
            {"clicks": 1, "impressions": 10, "ctr": -1, "position": 5},
            {"clicks": 0, "impressions": 10, "ctr": 0, "position": "8"},
            {"clicks": 0, "impressions": 10, "ctr": 0, "position": float('nan')},
            {"clicks": 0, "impressions": 10, "ctr": 0, "position": float('inf')},
        ):
            with self.assertRaises(ValueError):
                g.safe_metrics(item)

    def test_strict_prefix_blocks_other_sites(self):
        site = g.SITES[0][1]
        self.assertIsNone(g.safe_page("https://choice-kurashi.com/baby-cost-jp/", site))
        self.assertIsNone(g.safe_page("https://choice-kurashi.com/daily-cost-jp-other/", site))
        self.assertIsNone(g.safe_page("http://choice-kurashi.com/daily-cost-jp/", site))
        self.assertEqual(g.safe_page(site + "categories/tissue/", site), "/categories/tissue/")

    def test_missing_permission_does_not_trigger_api_query(self):
        session = FakeSession()
        report = g.make_report(dt.date(2026, 10, 14), session, {})
        self.assertEqual(report["status"], "UNAVAILABLE")
        self.assertEqual(len(session.calls), 0)
        self.assertEqual(report["sites"][0]["reason"], "PROPERTY_ACCESS_MISSING")
        self.assertIn("不明", g.markdown(report))
        self.assertNotIn("| 日用品 | 0 |", g.markdown(report))

    def test_former_address_is_compared_but_never_counts_as_the_new_one(self):
        session = FakeSession()
        former = g.FORMER_SITES[0][1]
        self.assertEqual(former, "https://stusaurus.github.io/daily-cost-jp/")
        report = g.make_report(dt.date(2026, 10, 14), session, {former: "siteRestrictedUser"})
        self.assertEqual(report["status"], "UNAVAILABLE")
        self.assertEqual({s["status"] for s in report["sites"]}, {"NOT_CONNECTED"})
        self.assertEqual(report["former_address_sites"][0]["status"], "OBSERVED")
        self.assertEqual(report["former_address_sites"][1]["status"], "NOT_CONNECTED")
        self.assertEqual(len(session.calls), 6)
        self.assertTrue(all("dimensionFilterGroups" not in call[1] for call in session.calls))
        self.assertIn("| 日用品 | 直近28日 | 不明 | 30 / 1 |", g.markdown(report))

    def test_shared_property_queries_are_limited_to_one_site(self):
        session = FakeSession()
        g.analyze_site(session, "日用品", g.SITES[0][1], g.date_windows(dt.date(2026, 10, 14)),
                       {PROPERTY: "siteRestrictedUser"})
        self.assertEqual(len(session.calls), 6)
        for url, body, _ in session.calls:
            self.assertIn("/sites/sc-domain%3Achoice-kurashi.com/", url)
            self.assertEqual(body["dataState"], "final")
            rule = body["dimensionFilterGroups"][0]["filters"][0]
            self.assertEqual(rule["expression"], r"^https://choice-kurashi\.com/daily-cost-jp/")

    def test_page_comparison_preserves_missing_rows(self):
        now = [{"path": "/categories/laundry/", "impressions": 72, "clicks": 0},
               {"path": "/categories/tissue/", "impressions": 18, "clicks": 0}]
        prior = [{"path": "/categories/laundry/", "impressions": 130, "clicks": 2},
                 {"path": "/categories/toilet-paper/", "impressions": 94, "clicks": 1}]
        pairs = {row["path"]: row for row in g.compare_page_windows(now, prior)}
        self.assertEqual(pairs["/categories/laundry/"]["change_impressions"], -58)
        self.assertEqual(pairs["/categories/laundry/"]["change_clicks"], -2)
        self.assertIsNone(pairs["/categories/tissue/"]["change_impressions"])
        self.assertEqual(pairs["/categories/tissue/"]["status"], "PAGE_ROW_NOT_RETURNED")
        self.assertIsNone(pairs["/categories/toilet-paper/"]["last_28"])

    def test_page_window_report_handles_two_independent_periods(self):
        class PeriodSession(FakeSession):
            def post(self, url, json=None, timeout=None):
                if json.get("dimensions") == ["page"]:
                    old = json["startDate"] == "2026-08-17"
                    return Response(payload={"rows": [{
                        "keys": [g.SITES[0][1] + "categories/laundry/"],
                        "clicks": 2 if old else 0,
                        "impressions": 130 if old else 72,
                        "ctr": 2 / 130 if old else 0,
                        "position": 13 if old else 11,
                    }]})
                return super().post(url, json=json, timeout=timeout)
        site = g.SITES[0][1]
        result = g.analyze_site(
            PeriodSession(), "日用品", site,
            g.date_windows(dt.date(2026, 10, 14)),
            {PROPERTY: "siteRestrictedUser"})
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["page_changes_28d"][0]["change_impressions"], -58)
        self.assertEqual(result["page_changes_28d"][0]["change_clicks"], -2)

    def test_prior_page_api_failure_does_not_break_current_gsc_report(self):
        class PriorUnavailable(FakeSession):
            def post(self, url, json=None, timeout=None):
                if json.get("dimensions") == ["page"] and json["startDate"] == "2026-08-17":
                    return Response(status=429)
                return super().post(url, json=json, timeout=timeout)
        site = g.SITES[0][1]
        result = g.analyze_site(PriorUnavailable(), "日用品", site,
                                g.date_windows(dt.date(2026, 10, 14)),
                                {PROPERTY: "siteRestrictedUser"})
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["prior_page_coverage"]["status"], "UNAVAILABLE")
        self.assertEqual(result["page_changes_28d"], [])
        self.assertEqual(result["top_pages"][0]["path"], "/categories/tissue/")

    def test_weekly_decline_flagged_with_sufficient_sample(self):
        earlier = {"impressions": 100}
        later = {"impressions": 30}
        self.assertEqual(g.change(later, earlier)["status"], "OBSERVED_DECLINE")
        self.assertEqual(g.change(later, None)["status"], "UNKNOWN")
        self.assertEqual(g.change({"impressions": 2}, {"impressions": 4})["status"], "LOW_SAMPLE")

    def test_markdown_contains_both_comparison_windows_and_status(self):
        session = FakeSession()
        report = g.make_report(dt.date(2026, 10, 14), session,
                               {PROPERTY: "siteRestrictedUser"})
        rendered = g.markdown(report)
        self.assertEqual(report['data_timezone'], 'America/Los_Angeles')
        self.assertIn('| 日用品 | 7日 | 30 / 1 | 30 / 1 | 0 (0.0%) | 0 | OBSERVE |', rendered)
        self.assertIn('| 日用品 | 28日 |', rendered)
        self.assertIn('前28日：2026-08-17〜2026-09-13', rendered)
        self.assertIn('ページ別の独立した前後28日比較', rendered)
        self.assertIn('OBSERVED_IN_BOTH', rendered)

    def test_invalid_metrics_diagnostics_are_aggregate_only_and_fail_closed(self):
        class InvalidSession(FakeSession):
            def post(self, url, json=None, timeout=None):
                return Response(payload={'rows': [{
                    'clicks': 0, 'impressions': 1, 'ctr': 0, 'position': 0,
                    'private_query': 'must never escape',
                }]})
        site = g.SITES[3][1]
        result = g.analyze_site(InvalidSession(), '食品', site,
                               g.date_windows(dt.date(2026, 10, 14)),
                               {PROPERTY: 'siteRestrictedUser'})
        self.assertEqual(result['status'], 'NOT_CONNECTED')
        self.assertEqual(result['reason'], 'INVALID_API_RESPONSE')
        self.assertEqual(result['diagnostic'], {'stage': 'last_7', 'metrics': {
            'clicks': 0, 'impressions': 1, 'ctr': 0, 'position': 0}})
        self.assertEqual(result['windows'], {})
        self.assertNotIn('private_query', str(result))
        self.assertNotIn('must never escape', str(result))


if __name__ == "__main__":
    unittest.main()
