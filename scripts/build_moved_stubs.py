#!/usr/bin/env python3
"""Build the small "this page has moved" copy served at the former address.

The real site is built for SITE_URL (the new address) and deployed to
Cloudflare. GitHub Pages cannot send HTTP 301s, so every former page is
replaced by a tiny page that points to the same path on the new address
with a canonical link, an immediate meta refresh, a script that keeps the
query string and fragment, and a plain link for people and crawlers.

The former 404 page sends any other path under the project to the same
path on the new address, so links to pages that are not in the current
build still land somewhere useful.

Fails closed (SystemExit) when a page cannot be mapped or a stub is
missing its canonical or refresh target.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
from pathlib import Path

# Set by main() / configure(); see --old, --new and --name.
OLD_SITE_URL = ""
SITE_URL = ""
SITE_NAME = ""
SITE_URL_RE = re.compile(r"https://[a-z0-9.-]+/[A-Za-z0-9._-]+/\Z")


def configure(old: str, new: str, name: str) -> None:
    global OLD_SITE_URL, SITE_URL, SITE_NAME
    for value in (old, new):
        if not SITE_URL_RE.match(value):
            raise SystemExit(f"site URL must look like https://host/name/: {value}")
    if old == new or old.split("/", 3)[3] != new.split("/", 3)[3]:
        raise SystemExit("old and new must differ only by host")
    OLD_SITE_URL, SITE_URL, SITE_NAME = old, new, name


def new_url_for(rel: str) -> str:
    """Map a built file path (relative to the site root) to its new URL."""
    rel = rel.replace("\\", "/")
    if rel == "index.html":
        return SITE_URL
    if rel.endswith("/index.html"):
        return SITE_URL + rel[: -len("index.html")]
    return SITE_URL + rel


def stub_page(target: str) -> str:
    t = html.escape(target, quote=True)
    js_target = json.dumps(target)
    return (
        "<!doctype html>\n"
        '<html lang="ja"><head><meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f"<title>ページは移転しました｜{SITE_NAME}</title>\n"
        f'<link rel="canonical" href="{t}">\n'
        f'<meta http-equiv="refresh" content="0; url={t}">\n'
        "<script>(function(){var u=new URL(" + js_target + ");"
        "u.search=location.search;u.hash=location.hash;location.replace(u.href)})();</script>\n"
        "</head><body>\n"
        f'<p>{SITE_NAME}は新しい住所に移転しました。<a href="{t}">新しいページを開く</a></p>\n'
        "</body></html>\n"
    )


def not_found_page() -> str:
    old_path = json.dumps("/" + OLD_SITE_URL.split("/", 3)[3])
    new_origin = json.dumps(SITE_URL.split("/", 3)[0] + "//" + SITE_URL.split("/", 3)[2])
    t = html.escape(SITE_URL, quote=True)
    return (
        "<!doctype html>\n"
        '<html lang="ja"><head><meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        '<meta name="robots" content="noindex,follow">\n'
        f"<title>ページは移転しました｜{SITE_NAME}</title>\n"
        "<script>(function(){var p=location.pathname;"
        "if(p.indexOf(" + old_path + ")!==0){return}"
        "location.replace(" + new_origin + "+p+location.search+location.hash)})();</script>\n"
        "</head><body>\n"
        f'<p>{SITE_NAME}は新しい住所に移転しました。<a href="{t}">新しいトップページを開く</a></p>\n'
        "</body></html>\n"
    )


def build(site: Path, out: Path) -> int:
    if not site.is_dir():
        raise SystemExit(f"missing built site: {site}")
    if not SITE_URL or not OLD_SITE_URL:
        raise SystemExit("configure() the old and new site URLs first")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    count = 0
    for page in sorted(site.rglob("*.html")):
        rel = page.relative_to(site).as_posix()
        if rel == "404.html":
            continue
        if re.fullmatch(r"google[0-9a-f]+\.html", rel):
            # Search Console ownership file for the former property: keep as is.
            shutil.copy2(page, out / rel)
            continue
        target = new_url_for(rel)
        if not target.startswith(SITE_URL):
            raise SystemExit(f"cannot map {rel}")
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        text = stub_page(target)
        if f'rel="canonical" href="{html.escape(target, quote=True)}"' not in text or "http-equiv=\"refresh\"" not in text:
            raise SystemExit(f"stub incomplete for {rel}")
        dest.write_text(text, encoding="utf-8")
        count += 1
    if count == 0:
        raise SystemExit("no pages found to stub")
    (out / "404.html").write_text(not_found_page(), encoding="utf-8")
    for sitemap in sorted(site.rglob("sitemap*.xml")):
        # Keep listing the former URLs so crawlers revisit them and see the move.
        dest = out / sitemap.relative_to(site)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(
            sitemap.read_text(encoding="utf-8").replace(SITE_URL, OLD_SITE_URL), encoding="utf-8"
        )
    return count


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--site", default="site", type=Path)
    ap.add_argument("--out", default="moved", type=Path)
    ap.add_argument("--old", required=True, help="former site URL, e.g. https://stusaurus.github.io/x/")
    ap.add_argument("--new", required=True, help="new site URL, e.g. https://choice-kurashi.com/x/")
    ap.add_argument("--name", required=True, help="site name shown on the moved pages")
    args = ap.parse_args()
    configure(args.old, args.new, args.name)
    n = build(args.site, args.out)
    print(f"moved stubs: {n} pages -> {SITE_URL}")


if __name__ == "__main__":
    main()
