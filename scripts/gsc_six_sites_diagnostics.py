#!/usr/bin/env python3
"""Read-only six-site GSC keyword, date and index-snapshot diagnostics.

No SEO edits, indexing requests, publishing, or affiliate actions. Missing data
and Search Console's anonymized query omissions are never recoded as zero.
"""
import datetime as dt
import html
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.request import Request, urlopen
from urllib.parse import quote, urlsplit, urljoin
from html.parser import HTMLParser

from scripts import gsc_six_sites as base
from scripts.gsc_six_sites_scorecard import scorecard_markdown

# Food homepage exceeded 2 MB with product history. Never parse a truncated page.
MAX_PUBLIC_HTML_BYTES = 3_000_000
INDEX_ENDPOINT = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"
OUTPUT = Path("audit-results")
ROW_LIMIT = 1000


def sitemap_evidence(session, site):
    """One list and one get, exact configured property; never submit or retry."""
    if site not in dict(base.SITES).values():
        raise ValueError("unconfigured sitemap property")
    target = site + "sitemap.xml"
    endpoint = base.ROOT + "/sites/" + quote(base.address.gsc_property(site), safe="") + "/sitemaps"
    fields = ("path", "isPending", "lastSubmitted", "lastDownloaded", "type", "errors", "warnings")

    def safe_row(row):
        if not isinstance(row, dict) or row.get("path") != target:
            raise ValueError("unexpected sitemap")
        result = {key: row.get(key) for key in fields}
        # Missing API fields stay null. They are never defaulted to false/zero.
        result["contents"] = [{"type": c.get("type"), "submitted": c.get("submitted")}
                              for c in row.get("contents", []) if isinstance(c, dict)]
        result["contents_reported"] = "contents" in row
        return result

    result = {"status": "OBSERVED", "read_only": True, "list": None, "get": None}
    for method, url in (("list", endpoint), ("get", endpoint + "/" + quote(target, safe=""))):
        try:
            response = session.get(url, timeout=30)
            if response.status_code != 200:
                result[method] = {"status": "UNAVAILABLE", "http_status": response.status_code}
                result["status"] = "PARTIAL"
                continue
            payload = response.json()
            if method == "list":
                rows = payload.get("sitemap", [])
                if not isinstance(rows, list) or len(rows) > 100:
                    raise ValueError("invalid sitemap list")
                matching = [safe_row(row) for row in rows if isinstance(row, dict) and row.get("path") == target]
                result[method] = {"status": "OBSERVED" if matching else "NO_MATCHING_REGISTRATION", "rows": matching}
            else:
                result[method] = {"status": "OBSERVED", "row": safe_row(payload)}
        except Exception:
            result[method] = {"status": "UNAVAILABLE", "reason": "INVALID_OR_FAILED_RESPONSE"}
            result["status"] = "PARTIAL"
    row = (result.get("get") or {}).get("row", {})
    if row.get("isPending") is True:
        state = "PENDING"
    elif row.get("errors") is not None and str(row["errors"]).isdigit() and int(row["errors"]) > 0:
        state = "REPORTED_ERRORS"
    elif (row.get("isPending") is False and row.get("lastDownloaded")
          and row.get("type") in ("sitemap", "rssFeed", "atomFeed") and str(row.get("errors")) == "0"
          and row.get("contents_reported")):
        state = "DOWNLOADED_AND_PROCESSED"
    else:
        state = "PROCESSING_NOT_CONFIRMED"
    result["processing_state"] = state
    return result
TARGET_PATHS = {
    "日用品": ("/categories/laundry/", "/categories/tissue/", "/categories/toilet-paper/", "/tools/laundry-cost-per-wash/"),
    "ベビー用品": ("/", "/diapers/pants/m/", "/guides/toddler-meals/"),
    "ペット用品": ("/", "/categories/pet-sheets/", "/categories/cat-litter/", "/categories/dog-food/",
             "/categories/pet-sheets/regular/", "/categories/pet-sheets/wide/", "/categories/pet-sheets/super-wide/",
             "/categories/cat-litter/paper/", "/categories/cat-litter/okara/", "/categories/cat-litter/wood/", "/categories/cat-litter/mineral/"),
    "食品": ("/", "/categories/rice/", "/categories/pack-rice/", "/guides/pack-rice-24-servings-cost/",
           "/guides/family-meal-delivery-budget/", "/guides/water-server-vs-bottled-water/"),
    "ボードゲーム": ("/", "/scenes/two-player/", "/scenes/children/", "/games/ito/", "/games/codenames-duet/"),
    "SOTOJITAKU": ("/", "/camp/", "/car-stay/", "/fishing/"),
}


def cleaned(value, max_length=180):
    """Show only bounded, single-line API text (never format an API response as HTML)."""
    if not isinstance(value, str):
        return None
    value = " ".join(value.split())
    return value[:max_length]


def analytics_rows(payload, dimension, *, property_url=None):
    """Rows are a non-exhaustive sample of reported queries/dates, never totals."""
    if not isinstance(payload, dict) or not isinstance(payload.get("rows", []), list):
        raise ValueError("invalid analytics payload")
    dimensions = ("query", "page") if dimension == "query_page" else (dimension,)
    if dimensions not in (("query",), ("date",), ("page",), ("query", "page")):
        raise ValueError("unsupported dimensions")
    rows = payload.get("rows", [])
    if len(rows) > ROW_LIMIT:
        raise ValueError("unexpected row count")
    parsed = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("keys"), list) or len(row["keys"]) != len(dimensions):
            raise ValueError("invalid analytics key")
        key = row["keys"][0]
        if not isinstance(key, str) or not key:
            raise ValueError("empty analytics key")
        if dimension == "date":
            try:
                parsed_date = dt.date.fromisoformat(key)
            except ValueError as error:
                raise ValueError("invalid date dimension") from error
            if parsed_date.isoformat() != key:
                raise ValueError("invalid date format")
        if dimension == "page":
            if not property_url or base.safe_page(key, property_url) is None:
                raise ValueError("page outside exact property")
            if any(part in (".", "..") for part in urlsplit(key).path.split("/")):
                raise ValueError("ambiguous page path")
        item = {"key": cleaned(key) if dimension in ("query", "query_page") else key,
                **base.safe_metrics(row)}
        if dimension == "page":
            item["path"] = base.safe_page(key, property_url)
        if dimension == "query_page":
            page = row["keys"][1]
            if not property_url or not isinstance(page, str) or base.safe_page(page, property_url) is None:
                raise ValueError("page outside exact property")
            if any(part in (".", "..") for part in urlsplit(page).path.split("/")):
                raise ValueError("ambiguous page path")
            item["page"] = page
            item["path"] = base.safe_page(page, property_url)
        parsed.append(item)
    parsed.sort(key=(lambda r: r["key"]) if dimension == "date"
                else (lambda r: (-r["impressions"], -r["clicks"], r["key"])))
    return {
        "status": "NO_ROWS" if not rows else "TOP_ROWS_LIMIT_POSSIBLE" if len(rows) == ROW_LIMIT else "OBSERVED_ROWS",
        "rows_returned": len(rows),
        "rows": parsed,
        "note": "Reported grouped rows are not exhaustive; anonymized queries and low-volume rows can be missing.",
    }


class PublicPage(HTMLParser):
    """Bounded, non-executing HTML evidence; never infer search intent from text alone."""
    def __init__(self, page_url=None):
        super().__init__()
        self.page_url = page_url
        self.canonicals = []
        self.robots = []
        self.title = None
        self.h1 = []
        self.internal_links = []
        self._tag = None
        self._parts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "link" and attrs.get("rel", "").lower() == "canonical":
            self.canonicals.append(cleaned(attrs.get("href"), 350))
        if tag == "meta" and attrs.get("name", "").lower() == "robots":
            self.robots.append(cleaned(attrs.get("content")))
        if tag in ("title", "h1"):
            self._tag, self._parts = tag, []
        if tag == "a" and self.page_url and isinstance(attrs.get("href"), str):
            href = attrs["href"]
            if href.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
                return
            dest = urlsplit(urljoin(self.page_url, href))
            source = urlsplit(self.page_url)
            configured_prefix = next(
                (urlsplit(root).path for _, root in base.SITES
                 if self.page_url.startswith(root)), None)
            if (configured_prefix is not None and dest.scheme == "https"
                    and dest.netloc == source.netloc
                    and dest.path.startswith(configured_prefix)
                    and dest.path not in self.internal_links
                    and len(self.internal_links) < 30):
                self.internal_links.append(dest.path)

    def handle_data(self, data):
        if self._tag and sum(map(len, self._parts)) < 500:
            self._parts.append(data[:500])

    def handle_endtag(self, tag):
        if tag != self._tag:
            return
        value = cleaned("".join(self._parts), 180)
        if tag == "title" and self.title is None:
            self.title = value
        if tag == "h1" and len(self.h1) < 3 and value:
            self.h1.append(value)
        self._tag, self._parts = None, []


def public_state(url):
    """Anonymous public HTTP check, separate from the Google authorized session.

    This is neither Google's live test nor evidence of Google index coverage.
    Do not spend URL Inspection quota on dead, redirected or non-HTML targets.
    """
    try:
        with urlopen(Request(url, headers={"User-Agent": "DailyCost-SearchDiagnostics/1.0"}), timeout=20) as response:
            status, final = response.status, response.url
            content_type = response.headers.get("Content-Type", "")
            raw = response.read(MAX_PUBLIC_HTML_BYTES + 1)
            if status != 200 or final != url or "text/html" not in content_type:
                return {"status": "INVALID_PUBLIC_TARGET", "http_status": status,
                        "final_url": cleaned(final, 350)}
            if len(raw) > MAX_PUBLIC_HTML_BYTES:
                return {"status": "PUBLIC_HTML_TOO_LARGE", "http_status": status}
            parser = PublicPage(url)
            parser.feed(raw.decode("utf-8", errors="replace"))
            return {"status": "PUBLIC_HTML", "http_status": status,
                    "canonical": parser.canonicals, "robots": parser.robots,
                    "title": parser.title, "h1": parser.h1,
                    "internal_link_paths": parser.internal_links,
                    "x_robots_tag": cleaned(response.headers.get("X-Robots-Tag"))}
    except Exception as error:
        status = getattr(error, "code", None)
        return {"status": "INVALID_PUBLIC_TARGET" if status in (404, 410) else "PUBLIC_CHECK_UNAVAILABLE",
                "http_status": status if isinstance(status, int) else None}


def inspect_url(session, site, path):
    if not path.startswith("/") or path.startswith("//") or any(x in path for x in ("?", "#", "\\", "\n", "\r")):
        raise ValueError("non-canonical target path")
    url = site + path.lstrip("/")
    response = session.post(INDEX_ENDPOINT, json={"inspectionUrl": url, "siteUrl": base.address.gsc_property(site)}, timeout=45)
    if response.status_code != 200:
        return {"path": path, "status": "UNAVAILABLE", "reason": "INSPECTION_HTTP_" + str(response.status_code)}
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("inspectionResult"), dict):
        return {"path": path, "status": "UNAVAILABLE", "reason": "INVALID_INSPECTION_RESPONSE"}
    result = payload["inspectionResult"].get("indexStatusResult")
    if not isinstance(result, dict):
        return {"path": path, "status": "UNAVAILABLE", "reason": "INDEX_STATUS_MISSING"}
    if not result.get("verdict") and not result.get("coverageState"):
        return {"path": path, "status": "UNAVAILABLE", "reason": "INDEX_VERDICT_MISSING"}
    canonical = cleaned(result.get("googleCanonical"), 350)
    user_canonical = cleaned(result.get("userCanonical"), 350)
    return {
        "path": path,
        "status": "OBSERVED_SNAPSHOT",
        "verdict": cleaned(result.get("verdict")),
        "coverage_state": cleaned(result.get("coverageState")),
        "indexing_state": cleaned(result.get("indexingState")),
        "robots_txt_state": cleaned(result.get("robotsTxtState")),
        "page_fetch_state": cleaned(result.get("pageFetchState")),
        "last_crawl_time": cleaned(result.get("lastCrawlTime")),
        "google_canonical": canonical,
        "user_canonical": user_canonical,
    }


def site_diagnostics(session, name, site, windows, permissions):
    result = {"name": name, "property": site, "status": "NOT_CONNECTED", "analytics": {}, "inspection": []}
    if permissions is None:
        result["reason"] = "PROPERTY_LIST_UNAVAILABLE"
        return result
    if permissions.get(base.address.gsc_property(site)) not in base.AUTHORIZED_LEVELS:
        result["reason"] = "PROPERTY_ACCESS_MISSING"
        return result
    errors = []
    requests = (
        ("queries_28d", windows["last_28"], "query"),
        ("queries_7d", windows["last_7"], "query"),
        ("daily_28d", windows["last_28"], "date"),
        ("query_pages_28d", windows["last_28"], "query_page"),
        ("queries_prior_28d", windows["prior_28"], "query"),
        ("queries_prior_7d", windows["prior_7"], "query"),
        ("query_pages_7d", windows["last_7"], "query_page"),
        ("query_pages_prior_28d", windows["prior_28"], "query_page"),
        ("query_pages_prior_7d", windows["prior_7"], "query_page"),
        ("pages_28d", windows["last_28"], "page"),
        ("pages_7d", windows["last_7"], "page"),
        ("pages_prior_28d", windows["prior_28"], "page"),
        ("pages_prior_7d", windows["prior_7"], "page"),
    )
    for label, period, dimension in requests:
        try:
            dimensions = ["query", "page"] if dimension == "query_page" else [dimension]
            response = base.query(session, site, period, dimensions)
            result["analytics"][label] = analytics_rows(response, dimension, property_url=site)
        except Exception as error:
            code = str(error)
            reason = code if code.startswith("SEARCH_ANALYTICS_HTTP_") and code.rsplit("_", 1)[-1].isdigit() else "QUERY_FAILED_OR_INVALID_RESPONSE"
            result["analytics"][label] = {"status": "UNAVAILABLE", "rows": [], "reason": reason}
            errors.append(label)
    for path in TARGET_PATHS[name]:
        try:
            public = public_state(site + path.lstrip("/"))
            if public["status"] == "PUBLIC_HTML":
                inspected = inspect_url(session, site, path)
            else:
                inspected = {"path": path, "status": "UNAVAILABLE", "reason": public["status"]}
            inspected["public"] = public
        except Exception:
            inspected = {"path": path, "status": "UNAVAILABLE", "reason": "INSPECTION_FAILED"}
        result["inspection"].append(inspected)
        if inspected["status"] != "OBSERVED_SNAPSHOT":
            errors.append(path)
    result["status"] = "PARTIAL" if errors else "OBSERVED"
    if errors:
        result["unavailable_parts"] = errors
    return result


def make_report(today, session=None, permissions=None, auth_problem=None, include_sitemaps=False):
    windows = base.date_windows(today)
    sites = []
    for name, site in base.SITES:
        if auth_problem:
            sites.append({"name": name, "property": site, "status": "NOT_CONNECTED", "reason": auth_problem,
                          "analytics": {}, "inspection": []})
        else:
            item = site_diagnostics(session, name, site, windows, permissions)
            if include_sitemaps and permissions and permissions.get(base.address.gsc_property(site)) in base.AUTHORIZED_LEVELS:
                item["sitemaps"] = sitemap_evidence(session, site)
            sites.append(item)
    passed = sum(s["status"] == "OBSERVED" for s in sites)
    return {
        "source": "Google Search Console Search Analytics + URL Inspection APIs (read-only)",
        "as_of_pacific": today.isoformat(),
        "date_windows": windows,
        "status": "READY" if passed == 6 else "UNAVAILABLE" if all(s["status"] == "NOT_CONNECTED" for s in sites) else "PARTIAL",
        "sites": sites,
        "limitations": [
            "Query-level and page-level rows are not comprehensive; anonymized searches may be omitted.",
            "NO_ROWS is not proof of zero searches or zero impressions.",
            "URL Inspection describes Google's indexed snapshot, not a live URL test.",
            "Missing Google index evidence is not proof that a page is unindexed.",
            "No indexing requests, product changes, purchases, or SEO publications were made.",
        ],
    }


def markdown(report):
    lines = [
        "# 6サイト・検索キーワードとインデックス診断（読み取り専用）", "",
        "- 状態：**" + report["status"] + "**",
        "- 基準日（太平洋時間）：" + report["as_of_pacific"],
        "- 直近28日：" + "〜".join(report["date_windows"]["last_28"]),
        "- 直近7日：" + "〜".join(report["date_windows"]["last_7"]), "",
    ]
    lines.extend([scorecard_markdown(report), ""])
    for site in report["sites"]:
        lines.extend(["## " + site["name"], "", "- 診断：" + site["status"]])
        if "sitemaps" in site:
            lines.extend(["", "### サイトマップ公式API（登録状態とページ登録は別）", "",
                          "```json", json.dumps(site["sitemaps"], ensure_ascii=False, indent=2), "```"])
        if "reason" in site:
            lines.append("- 理由：" + site["reason"])
        lines.extend(["", "### 比較内訳の取得状態（未返却は0ではありません）", "",
                      "| 内訳 | 状態 | 返却行数 |", "|---|---|---:|"])
        for label, part in site["analytics"].items():
            lines.append("| " + label + " | " + part.get("status", "UNAVAILABLE") + " | "
                         + str(part.get("rows_returned", "不明")) + " |")
        for label, title in (("queries_28d", "28日間"), ("queries_7d", "7日間")):
            data = site["analytics"].get(label, {})
            status = data.get("status", "UNAVAILABLE")
            lines.extend(["", "### 検索キーワード（" + title + "、最大上位15件）", "", "状態：" + status])
            if status in ("UNAVAILABLE", "NO_ROWS"):
                lines.append("該当する検索語を確認できません。検索表示0回とは判定しません。")
                continue
            lines.extend(["", "| 検索キーワード | 表示 | クリック | 順位 |", "|---|---:|---:|---:|"])
            for row in data["rows"][:15]:
                key = html.escape(row["key"], quote=False).replace("|", "\\|")
                lines.append("| " + key + " | " + str(row["impressions"]) + " | " +
                             str(row["clicks"]) + " | " + str(row["position"] or "不明") + " |")
        pairs = site["analytics"].get("query_pages_28d", {})
        lines.extend(["", "### 検索語 × 表示ページ（28日・最大上位30行）", "",
                      "状態：" + pairs.get("status", "UNAVAILABLE"),
                      "匿名化・省略のある内訳です。サイト合計や検索語単独の数値に加算しません。"])
        lines.extend(["", "| 検索語 | 表示ページ | 表示 | クリック | CTR | 順位 |",
                      "|---|---|---:|---:|---:|---:|"])
        for row in pairs.get("rows", [])[:30]:
            vals = [row["key"], row["path"], str(row["impressions"]), str(row["clicks"]),
                    str(round(row["ctr"] * 100, 2)) + "%", str(row["position"] or "不明")]
            lines.append("| " + " | ".join(html.escape(v, quote=False).replace("|", "\\|") for v in vals) + " |")
        daily = site["analytics"].get("daily_28d", {})
        lines.extend(["", "### 日別検索表示（直近28日）", "", "状態：" + daily.get("status", "UNAVAILABLE")])
        if daily.get("status") not in ("UNAVAILABLE", "NO_ROWS"):
            lines.extend(["", "| 日付（太平洋時間） | 表示 | クリック |", "|---|---:|---:|"])
            for row in daily.get("rows", []):
                lines.append("| " + row["key"] + " | " + str(row["impressions"]) + " | " + str(row["clicks"]) + " |")
        lines.extend(["", "### 主要URLのGoogle登録スナップショット", "",
                      "| 対象パス | 検査状態 | 判定 | カバレッジ | 最終クロール |",
                      "|---|---|---|---|---|"])
        for item in site["inspection"]:
            vals = [item["path"], item["status"], item.get("verdict") or "不明",
                    item.get("coverage_state") or "不明", item.get("last_crawl_time") or "不明"]
            lines.append("| " + " | ".join(html.escape(v, quote=False).replace("|", "\\|") for v in vals) + " |")
        lines.extend(["", "### 公開HTMLの検索意図照合用証拠（自動判定なし）", "",
                      "title・H1・内部リンクは公開ページから取得した観測値です。検索順位・適合性の証明ではありません。",
                      "| ページ | title | H1（最大3件） | 内部リンク数（最大30件） |",
                      "|---|---|---|---:|"])
        for item in site["inspection"]:
            public = item.get("public") or {}
            if not isinstance(public, dict) or public.get("status") != "PUBLIC_HTML":
                values = [item.get("path", "不明"), "取得不可", "取得不可", "不明"]
            else:
                title = public.get("title")
                headings = public.get("h1")
                links = public.get("internal_link_paths")
                values = [
                    item.get("path", "不明"),
                    title if isinstance(title, str) and title else "未検出",
                    "／".join(x for x in headings[:3] if isinstance(x, str)) if isinstance(headings, list) and headings else "未検出",
                    str(len(links)) + "件（上限あり）" if isinstance(links, list) else "未取得",
                ]
            lines.append("| " + " | ".join(
                html.escape(str(v), quote=False).replace("|", "\\|").replace("\\n", " ")
                for v in values) + " |")
        for item in site["inspection"]:
            lines.extend(["", "対象：" + html.escape(item["path"], quote=False)])
            detail = {"公開HTTP": item.get("public", {}).get("status", "UNAVAILABLE"),
                      "API失敗理由": item.get("reason"),
                      "Google canonical": item.get("google_canonical"),
                      "指定canonical": item.get("user_canonical"),
                      "indexingState": item.get("indexing_state"),
                      "robotsTxtState": item.get("robots_txt_state"),
                      "pageFetchState": item.get("page_fetch_state")}
            for label, value in detail.items():
                lines.append("- " + label + "：" + html.escape(cleaned(value, 350) or "不明", quote=False).replace("|", "\\|"))
        lines.append("")
    lines.extend(["", "※検索キーワードとページの内訳は匿名化等で欠落します。集計値と足し合わせないでください。",
                  "※インデックス検査はGoogleが保存する状態であり、ライブページ検査ではありません。",
                  "※未取得と実際の0件を混同せず、API失敗時はUNAVAILABLEとします。",
                  "※サイトや商品データ、検索設定への書き込みはありません。", ""])
    return "\n".join(lines)


def main():
    today = dt.datetime.now(ZoneInfo("America/Los_Angeles")).date()
    if not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        report = make_report(today, auth_problem="GOOGLE_CREDENTIALS_MISSING")
    else:
        try:
            import google.auth
            from google.auth.transport.requests import AuthorizedSession
            credentials, _ = google.auth.default(scopes=[base.SCOPE])
            session = AuthorizedSession(credentials)
            response = session.get(base.ROOT + "/sites", timeout=30)
            if response.status_code != 200:
                report = make_report(today, auth_problem="PROPERTY_LIST_HTTP_" + str(response.status_code))
            else:
                data = response.json()
                if not isinstance(data, dict) or not isinstance(data.get("siteEntry", []), list):
                    raise ValueError("invalid permission list")
                permissions = {item["siteUrl"]: item["permissionLevel"]
                               for item in data.get("siteEntry", []) if isinstance(item, dict)
                               and isinstance(item.get("siteUrl"), str)
                               and isinstance(item.get("permissionLevel"), str)}
                report = make_report(today, session, permissions,
                                     include_sitemaps=os.environ.get("GSC_INCLUDE_SITEMAPS") == "true")
        except Exception:
            report = make_report(today, auth_problem="AUTH_OR_PROPERTY_LIST_FAILED")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "gsc-six-sites-diagnostics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUTPUT / "gsc-six-sites-diagnostics.md").write_text(markdown(report), encoding="utf-8")
    print("Six-site GSC discovery diagnostics: " + report["status"])
    if report["status"] != "READY":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
