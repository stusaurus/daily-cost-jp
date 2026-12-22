import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_moved_stubs as moved  # noqa: E402

SLUG = "daily-cost-jp"
OLD = f"https://stusaurus.github.io/{SLUG}/"
NEW = f"https://choice-kurashi.com/{SLUG}/"


class MovedStubsTest(unittest.TestCase):
    def setUp(self):
        moved.configure(OLD, NEW, "テスト")

    def test_rejects_bad_pairs(self):
        with self.assertRaises(SystemExit):
            moved.configure(OLD, OLD, "x")
        with self.assertRaises(SystemExit):
            moved.configure(OLD, "https://choice-kurashi.com/other/", "x")
        with self.assertRaises(SystemExit):
            moved.configure(OLD, "http://choice-kurashi.com/" + SLUG + "/", "x")

    def test_stub_points_to_new_page(self):
        page = moved.stub_page(NEW + "categories/a/")
        self.assertIn(f'<link rel="canonical" href="{NEW}categories/a/">', page)
        self.assertIn(f'<meta http-equiv="refresh" content="0; url={NEW}categories/a/">', page)
        self.assertIn("location.search", page)
        self.assertNotIn("noindex", page)
        self.assertNotIn("stusaurus.github.io", page)

    def test_not_found_keeps_path(self):
        page = moved.not_found_page()
        self.assertIn(f'"/{SLUG}/"', page)
        self.assertIn('"https://choice-kurashi.com"+p+location.search+location.hash', page)
        self.assertIn("noindex", page)

    def test_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            site, out = Path(tmp, "site"), Path(tmp, "moved")
            (site / "categories" / "a").mkdir(parents=True)
            (site / "index.html").write_text("top", encoding="utf-8")
            (site / "404.html").write_text("404", encoding="utf-8")
            (site / "googlef35e71acece62b67.html").write_text("google-site-verification: x", encoding="utf-8")
            (site / "categories" / "a" / "index.html").write_text("a", encoding="utf-8")
            (site / "sitemap.xml").write_text(f"<urlset><url><loc>{NEW}categories/a/</loc></url></urlset>", encoding="utf-8")
            (site / "categories" / "sitemap.xml").write_text(f"<urlset><url><loc>{NEW}categories/</loc></url></urlset>", encoding="utf-8")
            self.assertEqual(moved.build(site, out), 2)
            self.assertIn(f"<loc>{OLD}categories/</loc>", (out / "categories/sitemap.xml").read_text(encoding="utf-8"))
            self.assertIn(f'href="{NEW}categories/a/"', (out / "categories/a/index.html").read_text(encoding="utf-8"))
            self.assertEqual((out / "googlef35e71acece62b67.html").read_text(encoding="utf-8"), "google-site-verification: x")
            self.assertIn(f"<loc>{OLD}categories/a/</loc>", (out / "sitemap.xml").read_text(encoding="utf-8"))

    def test_build_fails_closed_without_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "site").mkdir()
            with self.assertRaises(SystemExit):
                moved.build(Path(tmp, "site"), Path(tmp, "moved"))


if __name__ == "__main__":
    unittest.main()
