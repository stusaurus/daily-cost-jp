'use strict';
// Prototype: compare one existing sale set, never infer quantity or multiply shipping.
function selectPurchaseSets(groups, {jan, needed, maxCount} = {}) {
  // Only already verified, identical-specification groups from the marketplace
  // generator may enter this function. No multiple-order shipping estimates.
  if (!Array.isArray(groups)||typeof jan!=="string"||!/^\d{13}$/.test(jan)||
      !Number.isSafeInteger(needed)||needed<=0||
      !Number.isSafeInteger(maxCount)||maxCount<needed) return [];
  const candidates=[];
  const seen=new Map();
  for(const group of groups){
    if(!group||group.category!=="garbage-bag-45l"||group.jan!==jan||
      group.unit!=="枚"||!Number.isSafeInteger(group.quantity)||group.quantity<=0||
      !Number.isSafeInteger(group.pack)||group.pack<=0||
      !Number.isSafeInteger(group.unitAmount)||group.unitAmount<=0||
      group.quantity!==group.unitAmount*group.pack||
      group.anchor!==`compare-${jan}-${group.pack}`||
      typeof group.title!=="string"||!group.title.trim()||
      !Array.isArray(group.offers)||group.offers.length!==2)continue;
    // Duplicate source groups are ambiguous, even when one duplicate is outside
    // the requested quantity. Do not choose which one represents the listing.
    seen.set(group.anchor,(seen.get(group.anchor)||0)+1);
    if(group.quantity<needed||group.quantity>maxCount)continue;
    const markets=new Set(group.offers.map(o=>o?.marketplace));
    if(markets.size!==2||!markets.has("rakuten")||!markets.has("yahoo"))continue;
    for(const offer of group.offers){
      if(!offer||!Number.isSafeInteger(offer.price)||offer.price<=0||
        !Number.isSafeInteger(offer.shipping)||offer.shipping<0||
        !Number.isSafeInteger(offer.total)||offer.total!==offer.price+offer.shipping)continue;
      candidates.push({jan, title:group.title, quantity:group.quantity,
        surplus:group.quantity-needed, marketplace:offer.marketplace,total:offer.total,
        anchor:group.anchor});
    }
  }
  return candidates.filter(c=>seen.get(c.anchor)===1)
    .sort((a,b)=>a.total-b.total||a.surplus-b.surplus||a.marketplace.localeCompare(b.marketplace));
}
function freshGroups(snapshot,now=Date.now()){
  if(!snapshot||snapshot.version!==1||snapshot.category!=="garbage-bag-45l"||snapshot.status!=="available"||!Array.isArray(snapshot.groups)||!Number.isFinite(now))return [];
  for(const field of ["rakutenUpdatedAt","yahooUpdatedAt"]){
    const raw=snapshot[field];
    if(typeof raw!=="string"||!/(?:Z|[+-]\d{2}:\d{2})$/.test(raw))return [];
    const time=Date.parse(raw);
    if(!Number.isFinite(time)||now-time>86400000||now-time< -300000)return [];
  }
  return snapshot.groups;
}
if(typeof module!=='undefined'&&module.exports)module.exports={selectPurchaseSets,freshGroups};
