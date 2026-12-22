const test=require("node:test");
const assert=require("node:assert/strict");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const url=pathToFileURL(path.join(__dirname,"..","cloudflare-api","src","safe-index.js")).href;
const env={RAKUTEN_APPLICATION_ID:"app",RAKUTEN_ACCESS_KEY:"key",RAKUTEN_AFFILIATE_ID:"aff"};
const call=async(origin,method="GET")=>{
  const worker=(await import(url+"?cors")).default;
  const headers=origin?{Origin:origin}:{};
  return worker.fetch(new Request("https://fake.worker.dev/health",{method,headers}),env);
};

for(const origin of ["https://choice-kurashi.com","https://stusaurus.github.io"]){
  test(`health and preflight allow ${origin}`,async()=>{
    const r=await call(origin);
    assert.equal(r.status,200);
    assert.equal(r.headers.get("access-control-allow-origin"),origin);
    assert.equal(r.headers.get("vary"),"Origin");
    const p=await call(origin,"OPTIONS");
    assert.equal(p.status,204);
    assert.equal(p.headers.get("access-control-allow-origin"),origin);
  });
}

test("other origins are refused and never echoed",async()=>{
  const r=await call("https://example.com");
  assert.equal(r.status,403);
  assert.equal(r.headers.get("access-control-allow-origin"),null);
  const p=await call("https://example.com","OPTIONS");
  assert.notEqual(p.headers.get("access-control-allow-origin"),"https://example.com");
});

test("Rakuten requests keep the registered former origin and referrer",async()=>{
  const fs=require("node:fs");
  const src=fs.readFileSync(path.join(__dirname,"..","cloudflare-api","src","safe-index.js"),"utf8");
  assert.match(src,/const ALLOWED_ORIGIN = "https:\/\/stusaurus\.github\.io";/);
  assert.match(src,/const SITE_URL = "https:\/\/stusaurus\.github\.io\/daily-cost-jp\/";/);
});
