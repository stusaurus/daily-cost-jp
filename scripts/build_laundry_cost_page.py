"""Build one question-first buying guide, without modifying catalog or prices."""
from __future__ import annotations

import shutil
import re
import json
import math
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path



SITE = Path("site")
SITE_URL = "https://choice-kurashi.com/daily-cost-jp/"
DEST = "tools/laundry-cost-per-wash/"
SCRIPT = "/daily-cost-jp/assets/laundry-per-wash.js"

PAGE = r'''<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>洗濯洗剤は何セット買う？1回費用・必要購入量・支払総額を比較 | 日用品コスパ比較</title>
<meta name="description" content="月20回の洗濯なら、3か月分は1回10gの濃いタイプで600g、約31gのタイプで約1.9kg。使用量と月の洗濯回数から、1〜12か月分の必要セット数、購入支払額、使い残しを計算。1回単価が安くても買いすぎになるかを比較します。">
<meta name="robots" content="index,follow">
<link rel="canonical" href="https://choice-kurashi.com/daily-cost-jp/tools/laundry-cost-per-wash/">
<style>
:root{color-scheme:light;--bg:#f7f5f1;--ink:#242322;--muted:#625e5b;--accent:#b3261e;--line:#ded9d3;--card:#fff}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;color:var(--ink);background:var(--bg);font:16px/1.65 -apple-system,BlinkMacSystemFont,"Hiragino Kaku Gothic ProN","Noto Sans JP",sans-serif}
a{color:#81291f;text-underline-offset:3px}
a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid #166f81;outline-offset:3px}
.wrap{width:min(940px,calc(100% - 32px));margin:auto}
.skip{position:absolute;top:-100px;left:12px;background:#fff;padding:8px;z-index:5}
.skip:focus{top:8px}
.site-nav{background:#fff;border-bottom:1px solid var(--line)}
.site-nav .wrap{min-height:64px;display:flex;justify-content:space-between;align-items:center;gap:16px}
.site-nav a{font-weight:700;text-decoration:none}
.site-nav nav{display:flex;flex-wrap:wrap;gap:18px;font-size:13px}
.hero{padding:46px 0 32px;background:radial-gradient(circle at 90% 0%,#f4d8c6 0%,transparent 43%),#f2eee9}
.eyebrow{font-size:12px;font-weight:800;letter-spacing:.09em;color:#9b281e}
h1{font-size:clamp(30px,5vw,48px);line-height:1.27;margin:12px 0 18px;letter-spacing:-.04em}
.hero p{max-width:660px;color:#48433f;margin:0;font-size:16px}
.crumb{font-size:12px;color:var(--muted);margin-bottom:18px}
main{padding:30px 0 60px}
section{margin-bottom:28px}
.panel{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:24px}
h2{font-size:clamp(21px,3vw,27px);line-height:1.35;margin:0 0 12px}
h3{font-size:18px;margin:0 0 12px}
p{margin:8px 0 12px}
.answer .need{width:100%;border-collapse:collapse;margin:14px 0}.need caption{text-align:left;font-size:13px;color:var(--muted);padding-bottom:6px}.need th,.need td{border-bottom:1px solid var(--line);padding:10px 6px;text-align:left}.need thead th{font-size:13px;color:var(--muted)}.need td{font-weight:800;font-size:18px;color:#84251e}
.wash-offers{list-style:none;margin:14px 0;padding:0;display:grid;gap:10px}.wash-offers li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:6px 16px;align-items:center;border:1px solid var(--line);border-radius:12px;padding:14px}.wash-offers b{display:block;overflow-wrap:anywhere}.wash-offers .per{font-size:22px;font-weight:800;color:#84251e;white-space:nowrap}.wash-offers small{color:var(--muted)}.wash-offers a{grid-column:1/-1;display:block;text-align:center;background:var(--accent);color:#fff;border-radius:10px;padding:12px;font-weight:800;text-decoration:none}.pr{font-size:11px;border:1px solid currentColor;border-radius:4px;padding:1px 6px;margin-right:8px;vertical-align:middle}
.editor-note{font-size:13px;color:var(--muted)}
.calc-head{display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px}
.secondary{border:1px solid #c6b8ae;border-radius:9px;background:#fff;padding:8px 14px;color:#6b2c21;cursor:pointer;font-size:14px;font-weight:700}
.offer-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.pick-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.pick-card{min-width:0;border:1px solid var(--line);background:#fcfaf8;border-radius:12px;padding:13px}
.pick-card strong{display:block;font-size:14px;overflow-wrap:anywhere}
.pick-card p{font-size:13px}
.pick-actions{display:flex;flex-wrap:wrap;gap:6px}
.pick-actions button{min-height:44px;flex:1 1 100px}
.offer{background:#fcfaf8;padding:18px;border:1px solid var(--line);border-radius:14px}
.offer:nth-child(2){background:#f9fbfa}
.fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:13px}
.field{min-width:0}
.field label{display:block;font-size:13px;font-weight:700;margin-bottom:4px}
.field input,.field select{width:100%;min-height:46px;border:1px solid #b7b0a8;border-radius:9px;padding:8px 10px;background:white;font:inherit}
.field small{display:block;color:var(--muted);font-size:11px;margin-top:4px}
.wide{grid-column:1/-1}
.calc-actions{display:flex;align-items:end;flex-wrap:wrap;gap:12px;margin-top:18px}
.calc-actions .field{flex:1 1 180px;max-width:220px}
.primary{background:var(--accent);color:#fff;border:0;border-radius:11px;font:inherit;font-weight:800;padding:13px 20px;min-height:48px;cursor:pointer}
.results{border-left:5px solid var(--accent);background:#fffaf6}
.purchase-horizon{border-top:1px solid var(--line);margin-top:20px;padding-top:20px}
.purchase-horizon .purchase-note{font-size:13px;color:var(--muted)}
.purchase-horizon .result-item span{display:block;font-size:14px}
.purchase-horizon .verdict{font-size:18px}
.result-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:14px 0}
.result-item{background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px}
.result-item strong{font-size:clamp(24px,4vw,34px);display:block;color:#84251e}
.result-item small{color:var(--muted)}
.verdict{font-size:20px;font-weight:800}
.error{color:#a21e16;font-weight:700}
.hint{border:1px solid #ecd8ca;background:#fff8ef;padding:16px;border-radius:12px}
.steps{padding-left:1.3em}
.steps li{margin-bottom:8px}
footer{padding:28px 0;background:#2b2928;color:#e9e4e1;font-size:13px}
footer a{color:#fff}
@media(max-width:660px){.site-nav .wrap{align-items:flex-start;flex-direction:column;padding:12px 0}.hero{padding:30px 0}.panel{padding:17px}.offer-grid,.result-grid,.pick-grid{grid-template-columns:1fr}.offer{padding:14px}.calc-actions{display:block}.calc-actions .field{max-width:none;margin-bottom:12px}.primary{width:100%}}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
</style>
<script src="/daily-cost-jp/assets/laundry-per-wash.js" defer></script>
</head>
<body>
<a class="skip" href="#main">本文へ移動</a>
<header class="site-nav"><div class="wrap"><a href="/daily-cost-jp/">日用品コスパ比較</a><nav aria-label="主なページ"><a href="/daily-cost-jp/categories/laundry/">洗剤の価格比較</a><a href="/daily-cost-jp/categories/">カテゴリ一覧</a></nav></div></header>
<div class="hero"><div class="wrap">
<div class="crumb"><a href="/daily-cost-jp/">ホーム</a> ／ <a href="/daily-cost-jp/categories/laundry/">洗濯洗剤</a> ／ 1回の費用</div>
<div class="eyebrow">HOW MUCH PER WASH?</div>
<h1>洗濯洗剤は<br>何セット買うとお得？</h1>
<p>「単価は安いのに、まとめ買いで支払いが高い」。そんな買いすぎを防ぐため、<strong>洗濯回数から必要なセット数・支払額・余り</strong>まで計算します。洗剤A・Bをあなたの条件で比較できます。</p>
</div></div>
<main id="main" class="wrap">
<section class="panel answer" aria-labelledby="answer-title">
<div class="eyebrow">先に答え</div>
<h2 id="answer-title">月20回洗うなら、3か月分は濃いタイプで600g</h2>
<p>水30Lで1回に使う量は、<strong>アタックZEROとNANOX oneが10g</strong>、<strong>アタック抗菌EXが30mL（約31g）</strong>です。同じ回数を洗うのに、買う量は約3倍ちがいます。</p>
<table class="need"><caption>3か月分に必要な量（水30Lで洗う場合）</caption><thead><tr><th scope="col">月の洗濯</th><th scope="col">10gのタイプ</th><th scope="col">約31gのタイプ</th></tr></thead>
<tbody><tr><th scope="row">10回</th><td>300g</td><td>約0.9kg</td></tr><tr><th scope="row">20回</th><td>600g</td><td>約1.9kg</td></tr><tr><th scope="row">30回</th><td>900g</td><td>約2.8kg</td></tr></tbody></table>
<p>値段も「100gあたり」だけでは決まりません。10gのタイプは、<strong>100gあたりの値段が3倍までなら、1回分は同じか安くなります</strong>。</p>
<p class="editor-note">使用量は<a href="https://www.kao-kirei.com/ja/item/khg/attack/4901301417886/" rel="noopener">花王（アタックZERO）</a>、<a href="https://www.lion.co.jp/ja/products/295" rel="noopener">ライオン（NANOX one）</a>、<a href="https://www.kao.com/jp/qa/detail/34112/" rel="noopener">花王（アタック抗菌EX）</a>の案内による目安です（2026年12月26日確認）。抗菌EXの約31gは、花王の旧表示「25g（24mL）」の比率で重さに直した値です。水量や洗濯機、製品の時期で変わるため、手元の表示を優先してください。</p>
<p><a href="#calc-title">自分の洗濯回数と値段で計算する ↓</a></p>
</section>
<!-- wash cost offers -->
<!-- verified laundry presets -->
<section class="panel" aria-labelledby="calc-title">
<div class="calc-head"><div><div class="eyebrow">自分の条件で比べる</div><h2 id="calc-title">洗剤A・洗剤Bを比較</h2></div><button id="wash-sample" type="button" class="secondary">架空の入力例を試す</button></div>
<p class="editor-note">税込セット価格、送料、1個分の内容量とセット入り数、製品の表示にある1回使用量を入力。gとmLは換算せず、各製品の表示単位をそのまま使います。上の候補から選ぶ場合、販売中の1セットを「内容量×1個」として入力します。</p>
<p id="wash-picked-note" class="editor-note" role="status" aria-live="polite"></p>
<form id="wash-calc" novalidate>
<div class="offer-grid">
<fieldset class="offer"><legend><h3>洗剤A</h3></legend><div class="fields">
<div class="field"><label for="wash-a-price">セットの税込価格（円）</label><input id="wash-a-price" type="number" min="0.01" max="1000000000" step="any" inputmode="decimal" required placeholder="例：598"></div>
<div class="field"><label for="wash-a-order-shipping">複数セット注文の送料合計（確認できた場合）</label><input id="wash-a-order-shipping" type="number" min="0" step="1" placeholder="未確認なら空欄"><small>今回の必要セット数・配送先での注文全体の追加送料。送料無料を確認した場合は0。</small></div><div class="field"><label for="wash-a-shipping">1セット購入時の追加送料（円）</label><input id="wash-a-shipping" type="number" min="0" step="any" inputmode="decimal" placeholder="確認した送料（無料なら0）"><small>送料未確認なら計算できません。送料無料と確認した場合だけ0を入力してください。</small></div>
<div class="field"><label for="wash-a-content">1個の内容量</label><input id="wash-a-content" type="number" min="0.01" step="any" inputmode="decimal" required placeholder="例：1000"></div>
<div class="field"><label for="wash-a-packs">セット入り数</label><input id="wash-a-packs" type="number" min="1" max="100000" step="1" value="1" required></div>
<div class="field"><label for="wash-a-unit">使用量の単位</label><select id="wash-a-unit"><option value="mL">mL</option><option value="g">g</option><option value="個">個</option></select></div>
<div class="field"><label for="wash-a-dose">1回の使用量</label><input id="wash-a-dose" type="number" min="0.01" step="any" inputmode="decimal" required placeholder="ラベル表示量"></div>
</div></fieldset>
<fieldset class="offer"><legend><h3>洗剤B</h3></legend><div class="fields">
<div class="field"><label for="wash-b-price">セットの税込価格（円）</label><input id="wash-b-price" type="number" min="0.01" max="1000000000" step="any" inputmode="decimal" required placeholder="例：1880"></div>
<div class="field"><label for="wash-b-order-shipping">複数セット注文の送料合計（確認できた場合）</label><input id="wash-b-order-shipping" type="number" min="0" step="1" placeholder="未確認なら空欄"><small>今回の必要セット数・配送先での注文全体の追加送料。送料無料を確認した場合は0。</small></div><div class="field"><label for="wash-b-shipping">1セット購入時の追加送料（円）</label><input id="wash-b-shipping" type="number" min="0" step="any" inputmode="decimal" placeholder="確認した送料（無料なら0）"><small>送料未確認なら計算できません。送料無料と確認した場合だけ0を入力してください。</small></div>
<div class="field"><label for="wash-b-content">1個の内容量</label><input id="wash-b-content" type="number" min="0.01" step="any" inputmode="decimal" required placeholder="例：900"></div>
<div class="field"><label for="wash-b-packs">セット入り数</label><input id="wash-b-packs" type="number" min="1" max="100000" step="1" value="1" required></div>
<div class="field"><label for="wash-b-unit">使用量の単位</label><select id="wash-b-unit"><option value="mL">mL</option><option value="g">g</option><option value="個">個</option></select></div>
<div class="field"><label for="wash-b-dose">1回の使用量</label><input id="wash-b-dose" type="number" min="0.01" step="any" inputmode="decimal" required placeholder="ラベル表示量"></div>
</div></fieldset>
</div>
<div class="calc-actions"><div class="field"><label for="wash-monthly">月の洗濯回数（回）</label><input id="wash-monthly" type="number" min="1" max="1000" step="1" value="20" required></div>
<div class="field"><label for="wash-period">何か月分を買う？（1〜12か月）</label><input id="wash-period" type="number" min="1" max="12" step="1" value="3" required></div>
<button type="submit" class="primary">必要セット数と購入額を比較する</button><button type="reset" class="secondary">入力をクリア</button></div>
<p id="wash-example-note" class="editor-note" hidden>※これは計算を試すための架空の金額・使用量です。実売価格ではありません。</p>
<p id="wash-error" role="alert" class="error" aria-live="polite"></p>
</form>
</section>
<section class="panel results" id="wash-result" aria-live="polite" aria-labelledby="result-title" hidden>
<h2 id="result-title">あなたの条件での計算結果</h2>
<div class="verdict" id="wash-verdict"></div>
<div class="result-grid"><div class="result-item"><small>洗剤A／1回あたり</small><strong id="wash-a-cost"></strong><span id="wash-a-uses"></span></div><div class="result-item"><small>洗剤B／1回あたり</small><strong id="wash-b-cost"></strong><span id="wash-b-uses"></span></div></div>
<p>同じ洗濯回数で使うと、差額は<strong id="wash-month-diff"></strong>／月、<strong id="wash-year-diff"></strong>／年（概算）です。</p>
<p class="editor-note">※1回単価と月・年の差は、購入した洗剤を使い切る前提の理論値です。洗浄力・香り・使い勝手は別途確認してください。</p>
<div class="purchase-horizon"><h3>指定期間に必要な分だけ買った場合</h3><p>比較条件：<strong id="wash-purchase-count"></strong>。洗剤を使い切れるまでの単価と、今必要な分を買う支払額は別です。</p>
<div class="result-grid"><div class="result-item"><small>洗剤A／購入見積（注文送料の確認後）</small><strong id="wash-a-payment"></strong><span id="wash-a-sets"></span><span id="wash-a-unused"></span></div><div class="result-item"><small>洗剤B／購入見積（注文送料の確認後）</small><strong id="wash-b-payment"></strong><span id="wash-b-sets"></span><span id="wash-b-unused"></span></div></div>
<p class="verdict" id="wash-purchase-verdict"></p><p id="wash-purchase-tradeoff" class="hint"></p>
<p class="purchase-note">計算方法：必要量＝月の洗濯回数×月数×1回使用量。購入セット数は必要量÷セット総内容量を切り上げ、支払見積＝税込セット価格×必要セット数＋今回の注文全体の確認済み追加送料。複数セットの注文送料が未確認の場合、必要セット数と余りだけ表示し、支払額と安い方は判定しません。余りは購入総内容量から必要量を引いています。gとmLは換算しません。価格・送料は購入数・配送先・クーポン・在庫によって変わる場合があるため、最終額は販売店で確認してください。</p>
<p><a href="/daily-cost-jp/categories/laundry/" data-conversion-source="product_guide">洗濯洗剤の現在の購入候補を見る →</a></p></div>
</section>
<section class="panel" aria-labelledby="math-title">
<h2 id="math-title">計算の仕組み</h2>
<p>セット総内容量 ＝ 1個の内容量 × 入り数。使える回数 ＝ セット総内容量 ÷ 1回の使用量。期間の必要量は、洗濯回数×1回使用量で求めます。</p>
<p><strong>1回あたりの洗剤代 ＝（税込セット価格 ＋ 追加送料）÷ 使える回数</strong>。月額・年額の差は、この1回単価の差にご家庭の洗濯回数を掛けています。</p>
<p class="hint">濃縮タイプと通常タイプは、同じ100mLの価格だけでは比べられません。製品ラベルに記載された<strong>同じ水量・洗濯物量の標準使用量</strong>をそれぞれ入力してください。</p>
</section>
<section class="panel" aria-labelledby="mistakes-title">
<h2 id="mistakes-title">比較するときの3つの注意点</h2>
<ol class="steps"><li><strong>追加送料はセット全体へ加算。</strong>送料無料条件のために不要な商品を追加した費用は無視しないでください。</li>
<li><strong>単位は各製品の表示に合わせる。</strong>gとmLを勝手に同じ量とみなさず、洗剤ごとに内容量・使用量の単位を一致させます。</li>
<li><strong>差額だけで選ばない。</strong>仕上がり・用途・肌への適合性・保管場所・実際の洗濯条件は別途確認してください。</li></ol>
<div class="hint"><strong>商品価格も探したい場合</strong><p>楽天市場で送料込みの洗濯洗剤を比較できるページを用意しています。現在の掲載候補から商品を探し、確認できた価格・使用量をこの計算に入れてください。</p>
<a href="/daily-cost-jp/categories/laundry/">洗濯洗剤の送料込み商品を比較する →</a></div>
</section>
</main>
<footer><div class="wrap"><p>日用品コスパ比較／暮らしの価格研究所</p><p>この計算はブラウザ内で処理し、入力した価格・使用量は送信・保存しません。ページ閲覧のアクセス解析は別途実施しています。</p><p>当サイトは楽天アフィリエイトを利用しています。紹介先で購入すると運営者に報酬が発生する場合があります。楽天市場の公式サイトではありません。</p><a href="/daily-cost-jp/">トップページへ戻る</a></div></footer>
</body></html>
'''


def fresh_laundry_items(site: Path):
    """Return (updated_at, quality-checked items), or None when missing or stale."""
    # Import only during a build; PAGE-only browser tests do not need catalog dependencies.
    import sys
    script_dir = str(Path(__file__).resolve().parent)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    from product_quality import filter_items
    source = site / "data.json"
    if not source.is_file():
        return None
    try:
        catalog = json.loads(source.read_text(encoding="utf-8"))
        stamp = datetime.fromisoformat(catalog["updated_at"])
        if stamp.tzinfo is None:
            return None
        age = (datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds()
        if age < -3600 or age > 172800:
            return None
        items = filter_items("laundry", catalog["categories"]["laundry"]["items"])
    except (KeyError, ValueError, TypeError, OSError, json.JSONDecodeError):
        return None
    return stamp, items


# Grams per wash at 30 L of water, only where the maker publishes the figure.
# Kao states 30 mL for 抗菌EX; its earlier label gave 25 g = 24 mL, hence 31.25 g.
DOSES = (
    ("アタックZERO", r"アタック\s*(?:zero|ゼロ)", 10.0, "10g"),
    ("NANOX one", r"(?:nanox|ナノックス)\s*(?:one|ワン)", 10.0, "10g"),
    ("アタック抗菌EX", r"アタック\s*抗菌\s*ex", 31.25, "30mL（約31g）"),
)
# Variants whose published dose differs, or is not stated per 30 L.
OTHER_DOSE = re.compile(r"自動投入|ドラム|ラク干し|粉末|業務用|ボール|スティック", re.I)


def wash_cost_offers(site: Path) -> str:
    """List checked offers by cost per wash; never guess the dose of other brands."""
    catalog = fresh_laundry_items(site)
    if catalog is None:
        return ""
    stamp, items = catalog
    from product_quality import normalize, parsed_quantity
    from product_display import clean_display_name

    rows = {}
    for item in items:
        name = normalize(item["name"])
        lines = [line for line in DOSES if re.search(line[1], name, re.I)]
        quantity = parsed_quantity("laundry", item["name"])
        if len(lines) != 1 or OTHER_DOSE.search(name) or not quantity or quantity["metric"] != "100g":
            continue
        grams, price = quantity["quantity"] * 100, float(item["price"])
        _, _, dose, label = lines[0]
        rows.setdefault(item["url"], (price * dose / grams, price, grams, grams / dose, label, item))
    chosen = sorted(rows.values(), key=lambda row: (row[0], row[1]))[:4]
    if not chosen:
        return ""
    cards = "".join(
        f'<li><div><b>{escape(re.sub(r"[\s/]*[0-9]{13}[\s/]*$", "", clean_display_name(item["name"])))}</b>'
        f'<small>1回{label}・約{washes:,.0f}回分・{grams:,.0f}g・{price:,.0f}円（送料込み表示）</small></div>'
        f'<div class="per">約{cost:.1f}円<small>／1回</small></div>'
        f'<a data-conversion-source="product_guide" href="{escape(item["url"], quote=True)}" '
        f'target="_blank" rel="nofollow sponsored noopener">楽天で価格と在庫を見る</a></li>'
        for cost, price, grams, washes, label, item in chosen)
    updated = stamp.astimezone(timezone(timedelta(hours=9))).strftime("%Y年%m月%d日 %H:%M")
    return (
        '<section class="panel" id="wash-cost-offers" aria-labelledby="wash-offers-title">'
        '<h2 id="wash-offers-title"><span class="pr">PR</span>1回あたりの安い順</h2>'
        '<p>メーカーの使用量を確認できた銘柄だけを、水30Lで洗う場合の1回分の値段で並べています。</p>'
        f'<ul class="wash-offers">{cards}</ul>'
        f'<p class="editor-note">価格の取得：{updated}。楽天市場で確認できた候補だけで、市場全体の最安ではありません。'
        '安くても、支払額と使い切れる量を先に確かめてください。洗浄力や香りは比べていません。'
        '楽天アフィリエイト広告を利用しています。</p>'
        '<p><a href="/daily-cost-jp/categories/laundry/">ほかの洗濯洗剤も見る →</a></p></section>'
    )


def verified_picks(site: Path) -> str:
    """Only copy price and base quantity from published, revalidated offers.

    Dosage is never inferred from density, brand or package title.
    When the catalog is missing/stale/unsafe, the calculator stays manual.
    """
    catalog = fresh_laundry_items(site)
    if catalog is None:
        return ""
    stamp, items = catalog
    from product_quality import parsed_quantity

    candidates = []
    seen = set()
    for item in items:
        qty = parsed_quantity("laundry", item["name"])
        metric = item["metric"]
        if not qty or qty["metric"] != metric or metric not in ("100g", "100ml"):
            continue
        total = qty["quantity"] * 100
        price = float(item["price"])
        if not all(math.isfinite(value) and value > 0 for value in (total, price)):
            continue
        if total > 1000000000 or price > 1000000000:
            continue
        identity = item["url"]
        if identity in seen:
            continue
        seen.add(identity)
        candidates.append((total, price, "g" if metric == "100g" else "mL", item))

    if not candidates:
        return ""
    candidates.sort(key=lambda x: (x[0], x[1], x[3]["name"]))
    # Include different purchase sizes rather than three very similar top-ranked bundles.
    indexes = list(dict.fromkeys((0, (len(candidates) - 1) // 2, len(candidates) - 1)))
    chosen = [candidates[i] for i in indexes]
    cards = []
    for total, price, unit, item in chosen:
        title = escape(item["name"][:105])
        total_text = f"{total:g}"
        price_text = f"{price:g}"
        common = (f'data-pick-price="{price_text}" data-pick-total="{total_text}" '
                  f'data-pick-unit="{unit}" data-pick-name="{escape(item["name"][:75], quote=True)}"')
        cards.append(
            f'<article class="pick-card"><strong>{title}</strong>'
            f'<p>1販売セットの総量 {total_text}{unit}・掲載価格 ¥{price:,.0f}（送料込み表示）</p>'
            f'<div class="pick-actions">'
            f'<button type="button" class="secondary" data-pick-target="a" {common}>Aに入力</button>'
            f'<button type="button" class="secondary" data-pick-target="b" {common}>Bに入力</button>'
            f'</div></article>'
        )
    updated = escape(stamp.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    return (
        '<section class="panel" id="wash-verified-picks" aria-labelledby="verified-title">'
        '<h2 id="verified-title">検証済み掲載候補から選んで入力を省略</h2>'
        '<p>価格・送料込みの販売セット総量をA/Bに反映します。'
        '<strong>1回の使用量はメーカーのラベルで調べて入力してください。</strong>'
        '異なるタイプ・濃縮度は同じ水量・洗濯物量の標準使用量で比較してください。</p>'
        f'<div class="pick-grid">{"".join(cards)}</div>'
        f'<p class="editor-note">掲載データ更新：{updated}。楽天市場の取得候補だけで市場全体を網羅していません。'
        '販売条件・価格・在庫・配送先送料は購入直前に再確認してください。'
        '価格・容量を変えた場合の計算は、変更後の入力値に基づきます。</p></section>'
    )


def build(site: Path = SITE) -> None:
    category = site / "categories/laundry/index.html"
    if not category.is_file():
        raise RuntimeError("laundry category missing; do not publish orphan page")
    page = site / DEST / "index.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(PAGE.replace("<!-- wash cost offers -->", wash_cost_offers(site))
                    .replace("<!-- verified laundry presets -->", verified_picks(site)), encoding="utf-8")
    script = Path(__file__).resolve().parent / "assets/laundry-per-wash.js"
    assets = site / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(script, assets / "laundry-per-wash.js")

    raw = category.read_text(encoding="utf-8")
    if 'id="wash-cost-link"' not in raw:
        # Do not reserialize the source: STEP6 protects exact approved FAQ bytes.
        main = re.search(r"<main\b[^>]*>", raw, flags=re.IGNORECASE)
        if main is None:
            raise RuntimeError("category page main missing")
        link = (
            '<section id="wash-cost-link" style="padding:18px;margin:16px 0;border:1px solid #dcd3ca;'
            'border-radius:14px;background:#fff8f1">'
            '<h2 style="font-size:19px;margin:0 0 7px">洗剤は何セット買う？家庭の洗濯回数で比較</h2>'
            '<p>濃縮タイプやまとめ買いは使用量も含めて比べましょう。'
            '洗剤A・Bの必要セット数・支払総額・使い残しまで計算できます。</p>'
            '<a href="/daily-cost-jp/tools/laundry-cost-per-wash/">'
            '何セット買うとお得か計算する →</a></section>'
        )
        category.write_text(raw[:main.end()] + "\n" + link + "\n" + raw[main.end():],
                            encoding="utf-8")
    print("Built question-first laundry comparison with verified internal link.")


if __name__ == "__main__":
    build()
