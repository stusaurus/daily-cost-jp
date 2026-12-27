import sys,unittest
import copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from buying_decision_summary import render
from bs4 import BeautifulSoup
from step4_recommendations import block, select_category
from test_step4_purchase_audit import offer
class SummaryTests(unittest.TestCase):
 def test_laundry_marketplace_entry_precedes_summary_only_when_available(self):
  import json,tempfile
  from buying_decision_summary import build
  nav='<nav id="marketplace-navigation"><a href="#marketplace-comparison" data-marketplace-entry="category" data-category-id="laundry">楽天・Yahoo!</a></nav>'
  target='<section id="marketplace-comparison"></section>'
  wash='<section id="wash-cost-link"><a href="/daily-cost-jp/tools/laundry-cost-per-wash/">洗濯1回の費用</a></section>'
  nav=nav.replace('<nav id=', '<nav aria-label="楽天・Yahoo!比較" id=')
  with tempfile.TemporaryDirectory() as d:
   site=Path(d); cats={}
   for cid in ('laundry','tissue','toilet-paper'):
    cats[cid]=self.category_with_purpose(cid)
    path=site/'categories'/cid/'index.html';path.parent.mkdir(parents=True)
    path.write_text('<head></head><main id="lab-content">\n'+wash+nav+target+self.ranking_markup(cid,cats[cid])+'</main>')
   (site/'data.json').write_text(json.dumps({'categories':cats}))
   path=site/'categories/laundry/index.html'
   original=path.read_text()
   build(site)
   output=path.read_text();doc=BeautifulSoup(output,'html.parser')
   self.assertEqual([n.get('id') for n in doc.select('main > *')][:3],['marketplace-navigation','buying-decisions','wash-cost-link'])
   self.assertIn(nav,output)
   self.assertEqual(len(doc.select('#marketplace-navigation')),1)
   self.assertIn(wash,output)
   self.assertIn(target,output)
   self.assertEqual(doc.select_one('.buy-button')['href'],cats['laundry']['items'][0]['url'])
   self.assertEqual(BeautifulSoup((site/'categories/tissue/index.html').read_text(),'html.parser').select_one('main > *')['id'],'buying-decisions')
   build(site);self.assertEqual(path.read_text(),output)
   path.write_text(original.replace(target,''))
   build(site);self.assertEqual(BeautifulSoup(path.read_text(),'html.parser').select_one('main > *')['id'],'buying-decisions')

 def test_toilet_tradeoffs_explicitly_label_each_ply(self):
  from comparison_units import comparison_unit, quantity_label
  cid='toilet-paper';items=[];cards=[]
  for ply,small,bulk in [('ダブル', (12, 75, 163), (96, 30, 42)), ('シングル', (12, 100, 100), (48, 150, 90))]:
   for qty,length,price_per_roll in (small,bulk):
    n=len(items)+1
    p=offer(cid,qty,'roll',unit_price=price_per_roll,suffix=str(n),title=f'トイレットペーパー {ply} {length}m {qty}ロール')
    items.append(p)
    unit,value=comparison_unit(cid,p)
    cards.append(f'<article class="product-card" id="{cid}-rank-{n}"><span class="lab-price-value">¥{value:.2f}</span><span class="lab-price-unit">／{unit}</span><p class="purchase-summary">{quantity_label(p)}</p><a class="buy-button" href="{p["url"]}" data-shipping-price="{p["price"]}"></a></article>')
  doc=BeautifulSoup(render(''.join(cards),{'items':items},cid),'html.parser')
  self.assertEqual([r.th.get_text() for r in doc.select('tbody tr')],['ダブル・支払総額を抑える','ダブル・単価を抑える','シングル・支払総額を抑える','シングル・単価を抑える'])
  notes=[n.get_text() for n in doc.select('.decision-insight')]
  self.assertEqual(len(notes),2)
  self.assertTrue(notes[0].startswith('ダブル10m：'))
  self.assertTrue(notes[1].startswith('シングル10m：'))
  self.assertIn('¥2,076',notes[0]);self.assertIn('¥3,120',notes[1])
  self.assertEqual([r['data-decision-target'] for r in doc.select('tbody tr')],[cid+'-rank-1',cid+'-rank-2',cid+'-rank-3',cid+'-rank-4'])

  from buying_decision_summary import toilet_paper_answer
  raw=''.join(cards);category={'items':items}
  answer=toilet_paper_answer(raw,category,render(raw,category,cid));page=BeautifulSoup(answer,'html.parser')
  self.assertEqual([h.get_text() for h in page.select('h3')],['ダブル','シングル'])
  self.assertEqual([a['href'] for a in page.select('li a')],[items[1]['url'],items[3]['url']])
  self.assertIn('48ロール',page.get_text());self.assertIn('約120ロール分',page.get_text());self.assertNotIn('約96ロール分',page.get_text())
  self.assertTrue(all(a['rel']==['nofollow','sponsored','noopener'] for a in page.select('li a')))
  self.assertIn('PR',page.get_text())
  self.assertEqual(toilet_paper_answer(raw,category,''),'')

 def test_tradeoff_preserves_quantity_and_links_and_rejects_unknown_shipping(self):
  def card(i,p,u):return f'<article class="product-card" id="laundry-rank-{i}"><span class="lab-price-value">¥{u}</span><span class="lab-price-unit">／100g</span><p class="purchase-summary">{i}袋</p><a class="buy-button" href="https://example.com/{i}" data-shipping-price="{p}"></a></article>'
  raw=card(1,500,50)+card(2,1000,25)+card(3,1,1)
  offers={'items':[{'url':f'https://example.com/{i}','price':p,'postage':post}for i,p,post in [(1,500,'送料込み'),(2,1000,'送料込み'),(3,1,'不明')]]}
  d=BeautifulSoup(render(raw,offers,'laundry'),'html.parser')
  self.assertEqual([r['data-decision-target']for r in d.select('tbody tr')],['laundry-rank-1','laundry-rank-2'])
  self.assertIn('単価最安と支払総額最安は違います',d.get_text());self.assertIn('¥500高くなります',d.get_text());
  self.assertIn('1袋',d.get_text());self.assertIn('2袋',d.get_text());self.assertIn('¥500',d.get_text());self.assertEqual(d.select_one('tbody a')['href'],'#laundry-rank-1')
  self.assertEqual(render(raw,{'items':[]},'laundry'),'')

 def category_with_purpose(self,cid='laundry'):
  if cid=='laundry':
   ranked=offer(cid,90,'100g',unit_price=90,suffix='bulk',title='洗濯洗剤 1500g×6袋')
   small=offer(cid,8.5,'100g',unit_price=105.52941176470588,suffix='small',title='洗濯洗剤 850g')
  elif cid=='tissue':
   ranked=offer(qty=60,unit_price=90,suffix='bulk',title='ボックスティッシュ 200組 5箱×12パック')
   small=offer(qty=5,unit_price=120,suffix='small',title='ボックスティッシュ 180組 5箱')
  else:
   ranked=offer(cid,48,'roll',unit_price=110,suffix='bulk',title='トイレットペーパー シングル 170m 48ロール')
   small=offer(cid,12,'roll',unit_price=95,suffix='small',title='トイレットペーパー シングル 50m 12ロール')
  small['shop']='小量のお店';ranked['shop']='まとめ買いのお店'
  return {'items':[ranked],'purpose_candidates':[small]}

 def ranking_markup(self,cid,category):
  from comparison_units import comparison_unit,quantity_label
  p=category['items'][0];unit,value=comparison_unit(cid,p)
  return (f'<article class="product-card" id="{cid}-rank-1">'
          f'<span class="lab-price-value">¥{value:.2f}</span><span class="lab-price-unit">／{unit}</span>'
          f'<p class="purchase-summary">{quantity_label(p)}</p>'
          f'<a class="buy-button" href="{p["url"]}" data-shipping-price="{p["price"]}"></a></article>')

 def test_already_published_small_offer_is_first_checkout_choice(self):
  for cid in ('laundry','tissue','toilet-paper'):
   with self.subTest(cid=cid):
    c=self.category_with_purpose(cid);before=copy.deepcopy(c)
    cards=self.ranking_markup(cid,c)+block(cid,select_category(cid,c),cid)
    d=BeautifulSoup(render(cards,c,cid),'html.parser')
    self.assertEqual([r['data-decision-target']for r in d.select('tbody tr')],
                     [cid+'-purpose-small',cid+'-rank-1'])
    first=d.select_one('tbody tr')
    self.assertIn('小量のお店',first.get_text());self.assertIn('洗濯洗剤 850g' if cid=='laundry' else '12ロール' if cid=='toilet-paper' else '5箱',first.get_text())
    self.assertEqual(first.select_one('a')['href'],'#'+cid+'-purpose-small')
    self.assertEqual(c,before,'comparison must never alter source data or selection')

 def test_pool_never_overrides_disabled_or_paused_purpose_layer(self):
  c=self.category_with_purpose()
  d=BeautifulSoup(render(self.ranking_markup('laundry',c),c,'laundry'),'html.parser')
  self.assertEqual({r['data-decision-target']for r in d.select('tbody tr')},{'laundry-rank-1'})
  self.assertNotIn('purpose-small',str(d));self.assertNotIn('¥897',d.get_text())

 def test_mismatched_rendered_url_spec_or_price_cannot_publish_pool_offer(self):
  c=self.category_with_purpose()
  for attr,value in [('href','https://item.rakuten.co.jp/shop/other/'),('data-id','wrong'),
                     ('data-shipping-price','1'),('data-purchase-purpose','bulk'),('data-category-id','tissue')]:
   with self.subTest(attribute=attr):
    cards=BeautifulSoup(block('laundry',select_category('laundry',c),'洗剤'),'html.parser')
    cards.select_one('[data-purpose="small"] .buy-button')[attr]=value
    d=BeautifulSoup(render(self.ranking_markup('laundry',c)+str(cards),c,'laundry'),'html.parser')
    self.assertNotIn('laundry-purpose-small',str(d))

 def test_unknown_shipping_and_mixed_unit_pool_do_not_enter_summary(self):
  for edit in ({'postage':'送料別'},{'metric':'100ml','name':'洗濯洗剤 850ml'}):
   c=self.category_with_purpose()
   cards=self.ranking_markup('laundry',c)+block('laundry',select_category('laundry',c),'洗剤')
   c['purpose_candidates'][0].update(edit)
   d=BeautifulSoup(render(cards,c,'laundry'),'html.parser')
   self.assertNotIn('laundry-purpose-small',str(d))

 def test_unselected_pool_offer_is_not_promoted_by_summary(self):
  c=self.category_with_purpose()
  cards=self.ranking_markup('laundry',c)+block('laundry',select_category('laundry',c),'洗剤')
  c['purpose_candidates'].append(offer('laundry',8,'100g',unit_price=100,suffix='new',title='洗濯洗剤 800g'))
  d=BeautifulSoup(render(cards,c,'laundry'),'html.parser')
  self.assertNotIn('laundry-purpose-small',str(d));self.assertNotIn('¥800',d.get_text())

 def test_tissue_and_paper_use_normalized_comparison_units(self):
  for cid,unit in [('tissue','100組'),('toilet-paper','シングル10m')]:
   c=self.category_with_purpose(cid)
   cards=self.ranking_markup(cid,c)+block(cid,select_category(cid,c),cid)
   d=BeautifulSoup(render(cards,c,cid),'html.parser')
   self.assertEqual(len(d.select('tbody tr')),2)
   self.assertTrue(all(unit in r.get_text()for r in d.select('tbody tr')))

 def test_purpose_repeated_in_ranking_is_one_offer(self):
  c=self.category_with_purpose();c['purpose_candidates']=[]
  raw=self.ranking_markup('laundry',c)+block('laundry',select_category('laundry',c),'洗剤')
  d=BeautifulSoup(render(raw,c,'laundry'),'html.parser')
  self.assertEqual(len(d.select('tbody tr')),2)
  self.assertEqual({r['data-decision-target']for r in d.select('tbody tr')},{'laundry-rank-1'})

 def test_unknown_sheet_count_or_roll_length_is_not_a_comparable_group(self):
  for cid,metric,name,unit in [('tissue','box','ボックスティッシュ 60箱','1箱'),
                              ('toilet-paper','roll','トイレットペーパー シングル 48ロール','1ロール')]:
   c=self.category_with_purpose(cid)
   unknown=offer(cid,60 if cid=='tissue' else 48,metric,unit_price=100,suffix='unknown',title=name)
   c['items'].append(unknown)
   raw=self.ranking_markup(cid,c)+(f'<article class="product-card" id="{cid}-rank-2">'
       f'<span class="lab-price-value">¥100</span><span class="lab-price-unit">／{unit}</span>'
       f'<p class="purchase-summary">数量確認</p><a class="buy-button" href="{unknown["url"]}" '
       f'data-shipping-price="{unknown["price"]}"></a></article>')
   d=BeautifulSoup(render(raw,c,cid),'html.parser')
   self.assertEqual(len(d.select('tbody tr')),2)
   self.assertNotIn(cid+'-rank-2',str(d))

 def test_display_unit_must_agree_with_source_specification(self):
  c=self.category_with_purpose('toilet-paper')
  raw=self.ranking_markup('toilet-paper',c).replace('シングル10m','ダブル10m')
  self.assertEqual(render(raw,c,'toilet-paper'),'')
