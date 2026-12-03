'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {selectPurchaseSets,freshGroups}=require('../scripts/replenishment_purchase_sets.js');
const j="4562345603538";
const group=(pack,price,other=price)=>({category:"garbage-bag-45l",jan:j,unit:"枚",unitAmount:10,pack,quantity:pack*10,title:"45L 半透明 0.015mm",anchor:`compare-${j}-${pack}`,offers:[{marketplace:"rakuten",price,shipping:0,total:price},{marketplace:"yahoo",price:other,shipping:0,total:other}]});
const groups=[group(1,350,400),group(3,700,650),group(100,7500)];
const options={jan:j,needed:24,maxCount:50};
test('one verified same-JAN sale set: minimum total within necessary quantity and storage limit',()=>{
 assert.equal(selectPurchaseSets(groups,options).length,2);
 assert.equal(selectPurchaseSets(groups,options)[0].total,650);
 assert.equal(selectPurchaseSets(groups,options)[0].surplus,6);
 assert.deepEqual(selectPurchaseSets(groups,{...options,maxCount:29}),[]);
 assert.deepEqual(selectPurchaseSets(groups,{...options,needed:0}),[]);
 assert.deepEqual(selectPurchaseSets(groups,{...options,jan:'4580287290388'}),[]);
 assert.deepEqual(selectPurchaseSets([group(100,7500)],{jan:j,needed:30,maxCount:100}),[]);
 assert.deepEqual(selectPurchaseSets([...groups,group(3,1)],options),[]);
 assert.deepEqual(selectPurchaseSets([{...group(3,700),unit:'袋'}],options),[]);
 assert.deepEqual(selectPurchaseSets([{...group(3,700),quantity:29}],options),[]);
 assert.deepEqual(selectPurchaseSets([{...group(3,700),anchor:'external'}],options),[]);
 assert.equal(selectPurchaseSets([{...group(3,700),offers:[{marketplace:'rakuten',price:700,shipping:null,total:null},{marketplace:'yahoo',price:650,shipping:0,total:650}]}],options).length,1);
 assert.equal(selectPurchaseSets([{...group(3,700),offers:[{marketplace:'rakuten',price:700,shipping:100,total:700},{marketplace:'yahoo',price:650,shipping:0,total:650}]}],options).length,1);
 assert.deepEqual(selectPurchaseSets([{...group(3,700),offers:[{marketplace:'rakuten',price:700,shipping:0,total:700},{marketplace:'rakuten',price:650,shipping:0,total:650}]}],options),[]);
});

test('snapshot freshness is checked on use, not only at build time',()=>{
 const now=Date.parse('2026-12-03T09:00:00Z');
 const base={"version":1,"category":"garbage-bag-45l","status":"available","rakutenUpdatedAt":"2026-12-03T09:00:00+00:00","yahooUpdatedAt":"2026-12-03T09:00:00Z","groups":[{"jan":"4562345603538"}]};
 assert.equal(freshGroups(base,now).length,1);
 assert.equal(freshGroups(base,now+86400000).length,1);
 assert.deepEqual(freshGroups(base,now+86400001),[]);
 assert.deepEqual(freshGroups(base,now-300001),[]);
 assert.deepEqual(freshGroups({...base,yahooUpdatedAt:'2026-12-03T09:00:00'},now),[]);
 assert.deepEqual(freshGroups({...base,status:'unavailable'},now),[]);
 assert.deepEqual(freshGroups({...base,category:'mask'},now),[]);
 assert.deepEqual(freshGroups({...base,groups:{}},now),[]);
 assert.deepEqual(freshGroups({...base,rakutenUpdatedAt:'bad'},now),[]);
});
