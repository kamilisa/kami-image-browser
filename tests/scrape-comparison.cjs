// Disposable test site only. Mock the review responses to exercise UI decisions.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const page=await browser.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const base=process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544';
 await page.goto(base);await page.locator('[name=username]').fill('admin');await page.locator('[name=password]').fill('admin');await page.locator('#login-form button').click();await page.locator('#warning-confirm').click();await page.locator('#settings-close').click();
 const row={token:'test-a',name:'A-image.png',width:800,height:1200};
 let pending=[row],discarded=[];
 const match={kind:'exact',item:{id:'existing',version:'1',path:'B-existing.png',name:'B-existing.png',width:800,height:1200},};
 await page.route('**/api/scrape/pending',r=>r.fulfill({json:{items:pending}}));
 await page.route('**/api/scrape/check',r=>r.fulfill({json:{coverage:{complete:true,total:1,indexed:1},results:pending.map(row=>({token:row.token,matches:[match,{kind:'similar',pending_token:'other',name:'C-pending.png'}],signature:'confirmed'}))}}));
 await page.route('**/api/scrape/discard',r=>{const tokens=r.request().postDataJSON().tokens;discarded.push(...tokens);pending=pending.filter(p=>!tokens.includes(p.token));return r.fulfill({json:{ok:true}});});
 await page.route(/\/api\/(?:scrape\/.+\/preview|image\/.+\/preview).*$/,r=>r.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="800" height="1200"><rect width="800" height="1200" fill="#a4bae6"/></svg>'}));
 await page.locator('#scrape-button').click();await page.locator('.scrape-review-actions button').first().waitFor();
 await page.locator('#scrape-review-confirm').click();assert.match(await page.locator('#scrape-progress').innerText(),/选择保留或丢弃/);
 for(const width of [1280,390]){
  await page.setViewportSize({width,height:900});
  const geometry=await page.locator('.scrape-comparison').first().evaluate(el=>{const [a,b]=[...el.children].map(e=>e.getBoundingClientRect());const actions=el.parentElement.querySelector('.scrape-review-actions').getBoundingClientRect(),group=el.parentElement.getBoundingClientRect();return {aligned:Math.abs(a.top-b.top)<1,apart:a.right<=b.left,center:Math.abs((actions.left+actions.right-group.left-group.right)/2)<1,overflow:document.querySelector('#scrape-dialog').scrollWidth>document.querySelector('#scrape-dialog').clientWidth};});
  assert(geometry.aligned&&geometry.apart&&geometry.center&&!geometry.overflow);
 }
 await page.locator('button[data-choice=keep]').click();assert.equal(await page.locator('button[data-choice=keep]').getAttribute('aria-pressed'),'true');
 await page.locator('#scrape-review-confirm').click();await page.locator('#scrape-save-step').waitFor({state:'visible'});assert.deepEqual(discarded,[]);
 await page.locator('#scrape-close').click();await page.locator('#scrape-button').click();await page.locator('button[data-choice=skip]').click();await page.locator('#scrape-review-confirm').click();await page.locator('#scrape-input-step').waitFor({state:'visible'});assert.deepEqual(discarded,['test-a']);assert.deepEqual(errors,[]);
 console.log('PASS side-by-side multiple candidates, centered actions, desktop/mobile, required choice, keep and discard');
}finally{await browser.close();}})().catch(error=>{console.error(error);process.exitCode=1;});
