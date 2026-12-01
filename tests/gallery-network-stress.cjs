const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const p=await b.newPage({viewport:{width:1280,height:900}});
 // Accelerate only the list request deadline, preserving real network/event ordering.
 await p.addInitScript(()=>{const original=window.setTimeout;window.setTimeout=(fn,delay,...args)=>original(fn,delay===30000?150:delay,...args);});
 let preference=false,mode='exhausted',calls=0,inflight=0,peak=0;
 await p.route('**/api/preferences',r=>{if(r.request().method()==='POST')preference=r.request().postDataJSON().auto_load;return r.fulfill({json:{auto_load:preference}});});
 await p.route('**/api/images**',async r=>{calls++;inflight++;peak=Math.max(peak,inflight);const current=mode;try{
  await new Promise(resolve=>setTimeout(resolve,current==='hang'?500:50));
  const row={id:'stress',name:'test',path:'test',width:2000,height:1,version:'1',size:100,tags:[]};
  await r.fulfill(current==='error'?{status:503,json:{error:'fixture'}}:{json:{items:current==='empty'?[]:[row],total:100,remaining:current==='exhausted'?0:99}});
 }catch{}finally{inflight--;}});
 await p.route('**/api/image/*/thumb*',r=>r.fulfill({status:404}));
 await p.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');await p.locator('[name=username]').fill('admin');await p.locator('[name=password]').fill('admin');await p.locator('#login-form button').click();await p.locator('#warning-confirm').click();await p.locator('#settings-close').click();await p.waitForFunction(()=>!loading);
 // Trigger checks and clicks while a request is running: only one list fetch starts.
 mode='empty';peak=0;const before=calls;
 await p.evaluate(async()=>{const request=load(true);for(let i=0;i<100;i++){load();galleryAutoLoad.check();}await request;});
 assert.equal(calls-before,1);assert.equal(peak,1);
 // Disabled automatic loading must not send requests even at the bottom.
 let stopped=calls;await p.evaluate(()=>{galleryAutoLoad.resume();for(let i=0;i<10;i++){galleryAutoLoad.check();dispatchEvent(new Event('resize'));}});await p.waitForTimeout(200);assert.equal(calls,stopped);
 // A request that does not answer releases UI and pauses retries at its deadline.
 mode='hang';await p.evaluate(()=>load(true));assert.equal(await p.evaluate(()=>loading),false);assert.equal(await p.locator('#more').isDisabled(),false);
 assert.match(await p.locator('#status').innerText(),/超时/);stopped=calls;
 await p.evaluate(()=>galleryAutoLoad.check());await p.waitForTimeout(550);assert.equal(calls,stopped);
 // Manual retry succeeds; an old delayed response cannot replace it.
 mode='exhausted';await p.locator('#more').click();await p.waitForFunction(()=>!loading&&document.getElementById('more').hidden);
 assert.equal(await p.locator('#gallery .card').count(),1);
 // Re-enabling automatic load explicitly resumes a paused failed query.
 mode='error';await p.evaluate(()=>load(true));await p.waitForTimeout(150);mode='exhausted';
 await p.evaluate(async()=>{const toggle=document.getElementById('auto-load-toggle');toggle.checked=true;await toggle.onchange();});
 await p.waitForFunction(()=>document.getElementById('more').hidden&&!loading);
 assert.equal(await p.locator('#gallery .card').count(),1);
 console.log('PASS no concurrent list fetches, auto-off gate, timeout unlock, stale timeout response and toggle recovery');
}finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
