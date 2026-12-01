const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const p=await b.newPage({viewport:{width:1280,height:900}}),errors=[];p.on('pageerror',e=>errors.push(e.message));
 let result=null,calls=0,serial=0;
 const row=id=>({id,name:id+'.jpg',path:id+'.jpg',width:2000,height:1,size:100,version:'1',tags:[]});
 await p.route('**/api/preferences',r=>r.fulfill({json:{auto_load:true}}));
 await p.route('**/api/images**',r=>{calls++;return r.fulfill({json:result||{items:[row('new'+serial++)],total:10000,remaining:9999}});});
 await p.route('**/api/image/*/thumb*',r=>r.fulfill({status:404}));
 await p.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');await p.locator('[name=username]').fill('admin');await p.locator('[name=password]').fill('admin');await p.locator('#login-form button').click();await p.locator('#warning-confirm').click();await p.locator('#settings-close').click();
 // Even a pathological stream of valid tiny batches is bounded without user input.
 await p.waitForTimeout(500);let stopped=calls;await p.waitForTimeout(350);assert.equal(calls,stopped);assert(stopped<=4,'automatic runaway '+stopped);
 await p.mouse.wheel(0,1);await p.waitForTimeout(350);assert(calls>stopped);assert(calls-stopped<=3);stopped=calls;await p.waitForTimeout(200);assert.equal(calls,stopped);
 for(const bad of [null,{...row('bad'),height:0},{...row('bad'),width:NaN},{...row('bad'),tags:{}},{...row('bad'),size:-1}]){
  result={items:[row('good'),bad],total:100,remaining:50};
  await p.evaluate(()=>load(true));await p.waitForTimeout(80);
  assert.equal(await p.locator('#gallery .card').count(),0,'reject before partial append');assert.equal(await p.evaluate(()=>offset),0);assert.equal(await p.evaluate(()=>randomIds.size),0);
  const before=calls;await p.evaluate(()=>{for(let i=0;i<10;i++)galleryAutoLoad.check();});await p.waitForTimeout(80);assert.equal(calls,before);
 }
 for(const payload of [{items:[],total:-1,remaining:1},{items:[],total:1,remaining:-1},{items:Array.from({length:101},(_,i)=>row('big'+i)),total:101,remaining:1}]){
  result=payload;await p.evaluate(()=>load(true));assert.equal(await p.locator('#gallery .card').count(),0);assert.equal(await p.locator('#more').isDisabled(),false);
 }
 result={items:[row('recovered')],total:1,remaining:0};await p.locator('#more').click();await p.waitForFunction(()=>!loading&&document.getElementById('more').hidden);assert.equal(await p.locator('#gallery .card').count(),1);assert.deepEqual(errors,[]);
 console.log('PASS bounded automatic burst, trusted-input recovery, malformed page atomic rejection and manual recovery');
}finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
