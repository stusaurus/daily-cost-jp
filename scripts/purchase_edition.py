"""Arrange verified offers for reading and buying. Keep the source links and figures."""
import hashlib
from functools import partial
import json
from pathlib import Path

from bs4 import BeautifulSoup

SITE = Path("site")
STYLE = Path(__file__).parent / "design/purchase-edition.css"


def disclosure(soup, label):
    details = soup.new_tag("details", attrs={"class": "edition-details"})
    summary = soup.new_tag("summary")
    summary.string = label
    details.append(summary)
    return details


def daily(soup):
    cards = soup.select(".deal-card")
    if not cards:
        return
    lead = soup.select_one("header .lead")
    if lead:
        lead.string = "同じ単位で比べた楽天市場の日用品。買う量と送料込み総額を確認できます。"
    # Preserve the existing save/compare anchor and controls.
    for section in soup.select("main > #purchase-tools, main > .method"):
        soup.main.append(section.extract())
    for card in cards:
        body = card.select_one(".deal-body")
        actions = body.select_one(".deal-actions")
        facts = disclosure(soup, "ショップと比較根拠")
        for node in body.select(".history-fact, .deal-details"):
            facts.append(node.extract())
        actions.insert_after(facts)
        heading = body.h2
        name = heading.get_text(strip=True)
        if len(name) > 42:
            full = disclosure(soup, "販売名・規格をすべて見る")
            paragraph = soup.new_tag("p")
            paragraph.string = name
            full.append(paragraph)
            heading.string = name[:41] + "…"
            heading.insert_after(full)


def category(soup):
    header = soup.select_one("header .container")
    if not header:
        return
    nav = soup.new_tag("nav", attrs={"class": "edition-jumps", "aria-label": "このカテゴリで比べる"})
    for selector, label in (("section.category-section[id]", "単価ランキング"),
                            ("#normalized-comparison", "単価比較表"),
                            ("#purchase-tools", "保存・比較リスト")):
        target = soup.select_one(selector)
        if target:
            link = soup.new_tag("a", href="#" + target["id"])
            link.string = label
            nav.append(link)
    if nav.contents:
        header.append(nav)
    for title in soup.select(".product-card h3[title]"):
        if title.get_text(strip=True) != title["title"]:
            info = disclosure(soup, "販売名・規格をすべて見る")
            paragraph = soup.new_tag("p")
            paragraph.string = title["title"]
            info.append(paragraph)
            title.insert_after(info)


def guide(soup, site):
    offer = soup.select_one("article.card")
    hero = soup.select_one(".hero")
    if offer and hero:
        offer.parent["id"] = "guide-offers"
        link = soup.new_tag("a", href="#guide-offers", attrs={"class": "edition-guide-link"})
        link.string = "掲載商品の単価・総額を見る ↓"
        hero.append(link)
        catalog = json.loads((site / "data.json").read_text(encoding="utf-8"))
        images = {item["url"]: item.get("image") for item in catalog["categories"].get("laundry", {}).get("items", [])}
        for card in soup.select("#guide-offers article.card"):
            buy = card.select_one("a.cta.primary[href]")
            photo = images.get(buy["href"]) if buy else None
            if photo and photo.startswith("https://"):
                card.insert(0, soup.new_tag("img", src=photo, alt="", width=104, height=104,
                                            loading="lazy", attrs={"class": "edition-photo"}))


def install_stylesheet(site):
    sheet = STYLE.read_bytes()
    asset = site / "assets" / STYLE.name
    asset.parent.mkdir(exist_ok=True, parents=True)
    asset.write_bytes(sheet)
    version = hashlib.sha256(sheet).hexdigest()[:12]
    return f"/daily-cost-jp/assets/{STYLE.name}?v={version}"


def build(site=SITE):
    stylesheet = install_stylesheet(site)
    pages = [(p, category) for p in (site / "categories").glob("*/index.html")]
    pages.extend([(site / "today/index.html", daily),
                  (site / "guides/attack-zero-price/index.html", partial(guide, site=site))])
    for path, arrange in pages:
        if not path.is_file():
            continue
        soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
        if soup.select_one("link[data-purchase-edition]"):
            continue
        arrange(soup)
        soup.head.append(soup.new_tag("link", rel="stylesheet", href=stylesheet,
                                      attrs={"data-purchase-edition": ""}))
        path.write_text(str(soup), encoding="utf-8")


if __name__ == "__main__":
    build()
