const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const p=await b.newPage({viewport:{width:1280,height:900}});let mode='empty',calls=0,serial=0;
 const row=id=>({id,name:id+'.jpg',path:id+'.jpg',width:2000,height:1,size:100,version:'1',tags:[]});
 await p.route('**/api/preferences',r=>r.fulfill({json:{auto_load:true}}));
 await p.route('**/api/images**',async r=>{calls++;const current=mode;
  if(current==='error')return r.fulfill({status:500,json:{error:'fixture failure'}});
  if(current==='delay'){await new Promise(resolve=>setTimeout(resolve,300));try{await r.fulfill({json:{items:[row('stale')],total:1,remaining:0}});}catch{}return;}
  const items=current==='empty'?[]:current==='repeat'?[row('repeat')]:[row('fresh'+serial++)];
  await r.fulfill({json:{items,total:current==='exhausted'?1:10000,remaining:current==='exhausted'?0:9999}});
 });
 await p.route('**/api/image/*/thumb*',r=>r.fulfill({status:404}));
 await p.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');await p.locator('[name=username]').fill('admin');await p.locator('[name=password]').fill('admin');await p.locator('#login-form button').click();await p.locator('#warning-confirm').click();await p.locator('#settings-close').click();await p.waitForFunction(()=>!loading);
 async function poke(){await p.evaluate(()=>{for(let i=0;i<30;i++){galleryAutoLoad.check();dispatchEvent(new Event('resize'));}});await p.waitForTimeout(250);}
 for(const scenario of ['empty','repeat','error']){
  mode=scenario;await p.evaluate(()=>load(true));await p.waitForTimeout(300);const stopped=calls;await poke();await poke();assert.equal(calls,stopped,scenario+' must pause');assert.equal(await p.locator('#more').isDisabled(),false);
  if(scenario==='empty'){
   await p.evaluate(()=>{document.getElementById('settings').showModal();galleryAutoLoad.resume();});await poke();assert.equal(calls,stopped,'modal blocks automatic load');
   await p.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:true});document.getElementById('settings').close();});await poke();assert.equal(calls,stopped,'hidden page blocks automatic load');
   await p.evaluate(()=>{galleryAutoLoad.completed(false);delete document.hidden;});
  }
  mode='exhausted';await p.locator('#more').click();await p.waitForFunction(()=>!loading&&document.getElementById('more').hidden);const final=calls;await poke();assert.equal(calls,final,'exhaustion');
 }
 // A newer reset owns the UI even when an old response arrives late.
 mode='delay';await p.evaluate(()=>{load(true);});await p.waitForTimeout(50);mode='exhausted';await p.evaluate(()=>load(true));await p.waitForTimeout(400);
 assert.equal(await p.locator('[data-image-id=stale]').count(),0);assert.equal(await p.evaluate(()=>randomIds.size),1);assert.equal(await p.locator('#more').isDisabled(),false);
 // Failed reset after an exhausted result must still expose a manual retry.
 mode='error';await p.evaluate(()=>load(true));assert.equal(await p.locator('#more').isVisible(),true);assert.equal(await p.locator('#more').isDisabled(),false);
 console.log('PASS empty/duplicate/error automatic-load pause, manual recovery, exhaustion, stale responses and retry visibility');
}finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
