const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const p=await b.newPage();let revision='old',calls=[];
 await p.route('**/api/preferences',r=>r.fulfill({json:{auto_load:false}}));
 await p.route('**/api/images**',r=>{const offset=Number(new URL(r.request().url()).searchParams.get('offset'));calls.push(offset);return r.fulfill({json:{revision,items:[{id:revision+offset,name:'test',path:'test',width:100,height:100,size:100,version:'1',tags:[]}],total:100,remaining:99}});});
 await p.route('**/api/image/*/thumb*',r=>r.fulfill({status:404}));
 await p.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');await p.locator('[name=username]').fill('admin');await p.locator('[name=password]').fill('admin');await p.locator('#login-form button').click();await p.locator('#warning-confirm').click();await p.locator('#settings-close').click();
 await p.evaluate(()=>{setBrowseMode('normal');});await p.waitForFunction(()=>!loading);const before=await p.locator('#gallery .card').count();revision='new';await p.evaluate(()=>load());
 assert.equal(await p.locator('#gallery .card').count(),before);assert.equal(await p.evaluate(()=>galleryNeedsReload),true);
 await p.locator('#more').click();await p.waitForFunction(()=>!loading&&!galleryNeedsReload);assert.equal(calls.at(-1),0);assert.equal(await p.locator('[data-image-id=new0]').count(),1);assert.equal(await p.locator('[data-image-id=old0]').count(),0);
 // Random mode handles mutation through exclusion IDs rather than offset paging.
 await p.evaluate(()=>{setBrowseMode('random');});await p.waitForFunction(()=>!loading);revision='third';await p.evaluate(()=>load());assert.equal(await p.evaluate(()=>galleryNeedsReload),false);assert.equal(await p.evaluate(()=>randomIds.size),2);
 console.log('PASS sorted catalog revision isolation, explicit reset and random mutation continuation');
}finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
