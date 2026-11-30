// Disposable test site only. Mock partial failures to test selection retention.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const p=await b.newPage(),errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');await p.locator('[name=username]').fill('admin');await p.locator('[name=password]').fill('admin');await p.locator('#login-form button').click();await p.locator('#warning-confirm').click();await p.locator('#settings-close').click();
 const rows=[{token:'a',name:'A.png',width:100,height:100},{token:'b',name:'B.png',width:100,height:100}];
 await p.route('**/api/scrape/pending',r=>r.fulfill({json:{items:rows}}));
 await p.route('**/api/scrape/check',r=>r.fulfill({json:{coverage:{complete:true,total:0,indexed:0},results:rows.map(row=>({token:row.token,matches:[],signature:'ok'}))}}));
 await p.route('**/api/tags/popular',r=>r.fulfill({json:{items:[{tag:'Landscape',count:2},{tag:'Portrait',count:1}]}}));
 await p.route('**/api/folders',r=>r.fulfill({json:{folders:[{path:''},{path:'album'}]}}));
 await p.route('**/api/scrape/*/preview',r=>r.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"/>'}));
 let first=true;const requests=[];
 await p.route('**/api/scrape/save-batch',async r=>{const body=r.request().postDataJSON();requests.push(body);await new Promise(resolve=>setTimeout(resolve,100));const results=body.tokens.map(token=>first&&token==='b'?{token,error:'test failure'}:{token,item:{path:body.folder+'/'+token+'.png'}});first=false;await r.fulfill({json:{results}});});
 await p.locator('#scrape-button').click();await p.locator('#scrape-save-step').waitFor({state:'visible'});
 const a=p.locator('.scrape-destination').nth(0),bb=p.locator('.scrape-destination').nth(1);
 await a.locator('select').selectOption('album');await bb.locator('select').selectOption('album');
 await a.locator('.tag-pill').nth(0).click();await a.locator('.tag-pill').nth(1).click();await a.locator('.tag-pill').nth(1).click();await bb.locator('.tag-pill').nth(1).click();
 assert.equal(await a.locator('[aria-pressed=true]').count(),1);
 for(const width of [1280,390]){await p.setViewportSize({width,height:900});assert.equal(await p.locator('#scrape-dialog').evaluate(e=>e.scrollWidth>e.clientWidth),false);const pos=await a.evaluate(e=>{const select=e.querySelector('select').getBoundingClientRect(),tags=e.querySelector('.scrape-tag-options').getBoundingClientRect();return tags.top>=select.bottom;});assert(pos);}
 await p.locator('#scrape-save').click();await p.waitForFunction(()=>document.querySelectorAll('.scrape-destination').length===1);
 assert.deepEqual(requests[0].tags,{a:['Landscape'],b:['Portrait']});
 const retry=p.locator('.scrape-destination');assert.equal(await retry.locator('select').inputValue(),'album');assert.equal(await retry.locator('[aria-pressed=true]').innerText(),'Portrait');
 await p.locator('#scrape-save').click();await p.waitForFunction(()=>document.querySelectorAll('.scrape-destination').length===0);
 assert.deepEqual(requests[1].tags,{b:['Portrait']});assert.deepEqual(errors,[]);
 console.log('PASS per-image multi-select, deselect, payload, partial failure retry and desktop/mobile layout');
}finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
