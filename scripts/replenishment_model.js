'use strict';
// Independent replenishment estimate; no catalog, pricing, network or storage side effects.
// Dates are local calendar dates supplied by the UI, not UTC timestamps from Date.now().
const CATEGORIES = Object.freeze({"tissue":{"label":"ティッシュ","unit":"箱"},"toilet-paper":{"label":"トイレットペーパー","unit":"ロール"},"garbage-bag-45l":{"label":"45Lゴミ袋","unit":"枚"},"mask":{"label":"不織布マスク","unit":"枚"},"floor-sheet":{"label":"フローリングシート","unit":"枚"},"toothbrush":{"label":"歯ブラシ","unit":"本"}});
function dayNumber(date) {
  if (typeof date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(date)) return null;
  const time=Date.parse(date+"T00:00:00Z");
  if (!Number.isFinite(time)||new Date(time).toISOString().slice(0,10)!==date) return null;
  return time/86400000;
}

function validEntry(entry) {
  if (!entry || typeof entry !== "object" || !Object.hasOwn(CATEGORIES,entry.category)) return false;
  return Number.isInteger(entry.stock)&&entry.stock>=0&&entry.stock<=1000
    && Number.isFinite(entry.weeklyUse)&&entry.weeklyUse>=0.01&&entry.weeklyUse<=1000
    && Number.isInteger(entry.leadDays)&&entry.leadDays>=0&&entry.leadDays<=60
    && dayNumber(entry.observedDate)!==null;
}

function estimate(entry,today) {
  if (!validEntry(entry)) return null;
  const now=dayNumber(today), observed=dayNumber(entry.observedDate);
  if(now===null||now<observed) return null;
  const elapsed=now-observed;
  const remaining=Math.max(0,entry.stock-entry.weeklyUse*elapsed/7);
  // Use total original stock and elapsed integer days: never accumulate rounding drift.
  const daysUntilEmpty=Math.max(0,Math.floor(entry.stock*7/entry.weeklyUse-elapsed+1e-9));
  const daysUntilOrder=Math.max(0,daysUntilEmpty-entry.leadDays);
  return {category:entry.category,unit:CATEGORIES[entry.category].unit,estimatedRemaining:remaining,
    daysUntilEmpty,daysUntilOrder,status:remaining<=0?"check-stock":daysUntilOrder===0?"check-replenishment":"enough",
    daysSinceCheck:elapsed};
}

function purchaseNeed(entry,today,days){
  if(!validEntry(entry)||dayNumber(today)===null||entry.observedDate!==today||![7,14,30].includes(days))return null;
  // Only a stock count confirmed today may drive a purchase quantity.
  // This is consumption from today, not a guaranteed delivery or pack-size recommendation.
  const needed=Math.max(0,Math.ceil(entry.weeklyUse*days/7-entry.stock-1e-9));
  return {needed,days,unit:CATEGORIES[entry.category].unit};
}

function decode(raw) {
  try {
    const data=JSON.parse(raw);
    if(!data || data.version!==1 || !Array.isArray(data.entries)) return [];
    const seen=new Set();
    return data.entries.filter(item=>{
      if(!validEntry(item)||seen.has(item.category)) return false;
      seen.add(item.category);return true;
    }).map(({category,stock,weeklyUse,leadDays,observedDate})=>({category,stock,weeklyUse,leadDays,observedDate}));
  } catch (_) { return []; }
}

function encode(entries) {
  return JSON.stringify({version:1,entries:decode(JSON.stringify({version:1,entries}))});
}
if (typeof module !== 'undefined' && module.exports) module.exports = {CATEGORIES,dayNumber,validEntry,estimate,purchaseNeed,decode,encode};
