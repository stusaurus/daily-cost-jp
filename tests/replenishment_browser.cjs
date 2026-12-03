'use strict';
const assert = require('node:assert/strict');
const {chromium,webkit} = require('playwright');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const root=path.resolve(__dirname,'..','qa-replenishment-site');
const allowed=new Set(['/tools/replenishment/index.html','/assets/replenishment_model.js','/assets/replenishment_purchase_sets.js']);
const server=http.createServer((req,res)=>{
  const url=new URL(req.url,'http://localhost');
  if(url.pathname==='/assets/replenishment-marketplace.json'){
    const jan='4562345603538',now=new Date().toISOString();
    res.setHeader('Content-Type','application/json; charset=utf-8');
    return res.end(JSON.stringify({version:1,category:'garbage-bag-45l',status:'available',rakutenUpdatedAt:now,yahooUpdatedAt:now,groups:[{category:'garbage-bag-45l',jan,unit:'枚',unitAmount:10,pack:3,quantity:30,title:'TEST 45L 30枚',anchor:'compare-'+jan+'-3',offers:[{marketplace:'rakuten',price:700,shipping:0,total:700},{marketplace:'yahoo',price:650,shipping:0,total:650}]}]}));
  }
  if(!allowed.has(url.pathname)){res.writeHead(404);return res.end();}
  res.setHeader('Content-Type',url.pathname.endsWith('.js')?'application/javascript; charset=utf-8':'text/html; charset=utf-8');
  res.end(fs.readFileSync(path.join(root,url.pathname.slice(1))));
});
const KEY='daily_cost_replenishment_v1';
async function add(page,category,stock,weekly,lead){
  await page.locator('#edit-'+category).click();
  await page.locator('#stock').fill(String(stock));
  await page.locator('#weekly').fill(String(weekly));
  await page.locator('#lead').fill(String(lead));
  await page.locator('#observed').fill(await page.locator('#observed').getAttribute('max'));
  await page.getByRole('button',{name:'在庫を保存'}).click();
}
async function run(){
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const base='http://127.0.0.1:'+server.address().port, url=base+'/tools/replenishment/index.html';
  fs.mkdirSync('qa-replenishment',{recursive:true});
  try{
    for(const type of [chromium,webkit]){
      const browser=await type.launch();
      try{
        for(const width of [320,390,1440]){
          const page=await browser.newPage({viewport:{width,height:900},timezoneId:'Asia/Tokyo'});
          const errors=[],external=[];
          page.on('pageerror',e=>errors.push(e.message));
          page.on('dialog',d=>d.accept());
          await page.route('**/*',route=>{if(!route.request().url().startsWith(base+'/')){external.push(route.request().url());return route.abort();}return route.continue();});
          const card=id=>page.locator('article[data-category="'+id+'"]');
          await page.goto(url);
          assert.equal(await page.locator('meta[name="robots"]').getAttribute('content'),'noindex,nofollow');
          assert.equal(await page.locator('#stock-shelf article').count(),2);
          assert.equal(await page.locator('#add-options button').count(),4);
          await add(page,'garbage-bag-45l',14,7,3);
          assert.match(await card('garbage-bag-45l').innerText(),/約 14 枚/);
          assert.equal(await page.locator('#add-options button').count(),3);
          assert.equal(await card('garbage-bag-45l').locator('a').getAttribute('href'),'https://stusaurus.github.io/daily-cost-jp/categories/garbage-bag-45l/');
          await card('garbage-bag-45l').getByRole('button',{name:'登録を削除'}).click();
          assert.equal(await page.locator('#add-options button').count(),4);
          assert(await page.locator('#edit-garbage-bag-45l').evaluate(el=>document.activeElement===el));
          await add(page,'garbage-bag-45l',0,12,3);
          await page.locator('#set-panel').waitFor({state:'visible'});
          await page.locator('#set-jan option[value="4562345603538"]').waitFor({state:'attached'});
          await page.locator('#set-jan').selectOption('4562345603538');
          assert.match(await page.locator('#spec-full').innerText(),/TEST 45L 30枚/);
          assert.match(await page.locator('#spec-full').innerText(),/JAN 4562345603538/);
          assert(await page.locator('#spec-full').evaluate(el=>el.scrollWidth<=el.clientWidth+1));
          await page.locator('#set-max').fill('50');
          await page.locator('#set-form button').click();
          assert.equal(await page.locator('#set-results article').count(),2);
          assert.match(await page.locator('#set-results article').first().innerText(),/650円/);
          assert.match(await page.locator('#set-results article').first().innerText(),/6枚/);
          assert.match(await page.locator('#set-results a').first().getAttribute('href'),/#compare-4562345603538-3$/);
          await page.screenshot({path:'qa-replenishment/'+type.name()+'-'+width+'-sets.png',fullPage:true});
          await page.locator('#set-max').fill('25');
          await page.locator('#set-form button').click();
          assert.equal(await page.locator('#set-results article').count(),0);
          assert.match(await page.locator('#set-status').innerText(),/条件に合う販売セットは見つかりません/);
          await page.locator('#set-max').fill('23');
          await page.locator('#set-form button').click();
          assert.match(await page.locator('#set-status').innerText(),/購入上限は不足枚数以上/);
          assert.equal(await page.locator('#set-results article').count(),0);
          await card('garbage-bag-45l').getByRole('button',{name:'登録を削除'}).click();
          assert.equal(await page.locator('#set-panel').isVisible(),false);
          await add(page,'tissue',5,2,3);
          await add(page,'toilet-paper',2,4,3);
          assert.match(await card('tissue').innerText(),/補充の目安まで 14日/);
          assert.match(await card('toilet-paper').innerText(),/補充を検討する時期/);
          assert.equal(await page.locator('#stock-shelf article').first().getAttribute('data-category'),'toilet-paper');
          assert.equal(await page.locator('#due-list li').count(),1);
          assert.match(await page.locator('#due-list').innerText(),/トイレットペーパー/);
          assert.match(await page.locator('#due-list').innerText(),/14日分の不足目安：6ロール/);
          assert.equal(await page.locator('#due-list a').getAttribute('href'),'https://stusaurus.github.io/daily-cost-jp/categories/toilet-paper/');
          await page.locator('#purchase-days').selectOption('7');
          assert.match(await page.locator('#due-list').innerText(),/7日分の不足目安：2ロール/);
          await page.locator('#purchase-days').selectOption('14');
          assert.match(await card('tissue').innerText(),/確認時の在庫に対する推定残量の割合/);
          assert.equal(await page.evaluate(key=>JSON.parse(localStorage.getItem(key)).entries.length,KEY),2);
          await page.reload();
          assert.match(await card('tissue').innerText(),/約 5/);
          assert.match(await card('toilet-paper').innerText(),/約 2/);
          assert.equal(await card('tissue').locator('a').getAttribute('href'),'https://stusaurus.github.io/daily-cost-jp/categories/tissue/');
          await page.screenshot({path:'qa-replenishment/'+type.name()+'-'+width+'-saved.png',fullPage:true});
          await page.locator('#edit-tissue').click();
          await page.locator('#stock').fill('3');
          await card('toilet-paper').getByRole('button',{name:'登録を削除'}).click();
          assert(await page.locator('#editor').isVisible());
          assert.equal(await page.locator('#stock').inputValue(),'3');
          await page.getByRole('button',{name:'在庫を保存'}).click();
          assert.match(await card('tissue').innerText(),/約 3/);
          await page.reload();
          assert.match(await card('tissue').innerText(),/約 3/);
          assert.match(await card('toilet-paper').innerText(),/まだ登録していません/);
          await page.locator('#edit-tissue').focus();
          await page.locator('#edit-tissue').press('Enter');
          assert(await page.locator('#editor').isVisible());
          await page.locator('#weekly').fill('0');
          assert.equal(await page.locator('#entry-form').evaluate(form=>form.checkValidity()),false);
          await page.locator('#weekly').fill('2');
          await page.screenshot({path:'qa-replenishment/'+type.name()+'-'+width+'-editor.png',fullPage:true});
          await page.locator('#cancel').click();
          assert.equal(await page.locator('#editor').isVisible(),false);
          assert(await page.locator('#edit-tissue').evaluate(el=>document.activeElement===el));
          assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
          assert(await page.locator('button:visible,a.action:visible').evaluateAll(els=>els.every(e=>e.getBoundingClientRect().height>=44)));
          await page.locator('#edit-tissue').click();
          const yesterday=await page.evaluate(()=>{const d=new Date();d.setDate(d.getDate()-30);return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');});
          await page.locator('#observed').fill(yesterday);
          await page.getByRole('button',{name:'在庫を保存'}).click();
          assert.match(await page.locator('#due-list').innerText(),/ティッシュ/);
          assert.match(await page.locator('#due-list').innerText(),/今日の在庫を確認すると不足量がわかります/);
          assert.equal(await page.locator('#due-list a').count(),0);
          await page.locator('#due-list button').click();
          assert.equal(await page.locator('#stock').inputValue(),'');
          assert.equal(await page.locator('#observed').inputValue(),await page.locator('#observed').getAttribute('max'));
          await page.locator('#cancel').click();
          assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
          await page.close();
          console.log(JSON.stringify({browser:type.name(),width,status:'PASS'}));
        }
        const page=await browser.newPage({timezoneId:'Asia/Tokyo'});
        await page.addInitScript(()=>{Storage.prototype.setItem=function(){throw new Error('storage disabled');};});
        await page.goto(url);
        await add(page,'tissue',5,2,3);
        assert.match(await page.locator('#notice').innerText(),/保存できません/);
        assert.match(await page.locator('article[data-category="tissue"]').innerText(),/約 5/);
        await page.close();
        console.log(JSON.stringify({browser:type.name(),storageFailure:'PASS'}));
      }finally{await browser.close();}
    }
  }finally{await new Promise(resolve=>server.close(resolve));}
}
run().catch(error=>{console.error(error);process.exitCode=1;});
