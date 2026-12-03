'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {dayNumber,estimate,purchaseNeed,decode,encode}=require('../scripts/replenishment_model.js');
function runTests(assert) {
  const entry={category:"tissue",stock:5,weeklyUse:2,leadDays:3,observedDate:"2026-12-02"};
  const first=estimate(entry,"2026-12-02");
  assert(first.estimatedRemaining===5 && first.daysUntilEmpty===17 && first.daysUntilOrder===14 && first.unit==="箱");
  const later=estimate(entry,"2026-12-16");
  assert(later.estimatedRemaining===1 && later.status==="check-replenishment"&&later.daysUntilOrder===0);
  assert(estimate(entry,"2026-12-20").status==="check-stock");
  assert(estimate({...entry,stock:0},"2026-12-02").estimatedRemaining===0);
  assert(estimate({...entry,category:"toilet-paper",stock:12,weeklyUse:4},"2026-12-09").estimatedRemaining===8);
  assert(estimate({...entry,category:"toilet-paper"},"2026-12-02").unit==="ロール");
  assert(estimate(entry,"2026-12-01")===null);
  assert(estimate({...entry,weeklyUse:0},"2026-12-02")===null);
  assert(estimate({...entry,stock:-1},"2026-12-02")===null);
  assert(estimate({...entry,stock:1.5},"2026-12-02")===null);
  assert(estimate({...entry,leadDays:61},"2026-12-02")===null);
  assert(estimate({...entry,category:"unknown"},"2026-12-02")===null);
  assert(estimate({...entry,observedDate:"2026-02-30"},"2026-12-02")===null);
  assert(estimate(entry,"2026-13-01")===null);
  assert(dayNumber("2028-02-29")!==null && dayNumber("2026-02-29")===null);
  assert(estimate({...entry,observedDate:"2026-12-31"},"2027-01-01").daysSinceCheck===1);
  assert(decode("broken").length===0);
  assert(decode('{"version":2,"entries":[]}').length===0);
  assert(decode(encode([entry,entry,{...entry,category:"unknown"}])).length===1);
  assert(decode(encode([{...entry,url:"https://example.invalid",price:123}]))[0].url===undefined);
  assert(decode(encode([{...entry,weeklyUse:"2"}])).length===0);
}
test('replenishment estimate boundaries and sanitized local data',()=>runTests(assert.ok));
test('additional count-based categories preserve units and old saved entries',()=>{
 const old={category:'tissue',stock:5,weeklyUse:2,leadDays:3,observedDate:'2026-12-02'};
 const entries=['garbage-bag-45l','mask','floor-sheet','toothbrush'].map(category=>({...old,category,stock:14,weeklyUse:7}));
 const restored=decode(encode([old,...entries]));
 assert.equal(restored.length,5);
 assert.deepEqual(restored.map(e=>estimate(e,'2026-12-09').unit),['箱','枚','枚','枚','本']);
 for(const entry of restored.slice(1))assert.equal(estimate(entry,'2026-12-09').estimatedRemaining,7);
 assert.equal(estimate({...old,category:'garbage-bag-20l'},'2026-12-02'),null);
 assert.equal(estimate({...old,category:'laundry'},'2026-12-02'),null);
});


test('purchase quantity requires fresh stock and respects selected period',()=>{
 const fixture={"category":"tissue","stock":2,"weeklyUse":4,"leadDays":3,"observedDate":"2026-12-03"};
 assert.equal(purchaseNeed(fixture,'2026-12-03',14).needed,6);
 assert.equal(purchaseNeed(fixture,'2026-12-03',7).needed,2);
 assert.equal(purchaseNeed(fixture,'2026-12-03',30).needed,16);
 assert.equal(purchaseNeed({...fixture,stock:20},'2026-12-03',14).needed,0);
 assert.equal(purchaseNeed({...fixture,stock:0,weeklyUse:0.5},'2026-12-03',7).needed,1);
 assert.equal(purchaseNeed(fixture,'2026-12-04',14),null);
 assert.equal(purchaseNeed(fixture,'2026-12-02',14),null);
 assert.equal(purchaseNeed(fixture,'2026-12-03',0),null);
 assert.equal(purchaseNeed(fixture,'2026-12-03','14'),null);
 assert.equal(purchaseNeed({...fixture,category:'toothbrush'},'2026-12-03',14).unit,'本');
 assert.equal(purchaseNeed({...fixture,category:'garbage-bag-45l'},'2026-12-03',14).unit,'枚');
 assert.equal(purchaseNeed({...fixture,weeklyUse:0},'2026-12-03',14),null);
});
