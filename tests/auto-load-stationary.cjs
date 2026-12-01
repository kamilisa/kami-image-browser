const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const width=Number(process.env.TEST_WIDTH||1280);
 const page=await browser.newPage({viewport:{width,height:900},isMobile:width<700,hasTouch:width<700});
 const rows=Array.from({length:3000},(_,i)=>({id:'auto'+i,name:i+'.jpg',path:i+'.jpg',width:600,height:400+i%9*50,size:1000,version:'1',tags:[]}));
 let requests=0;const traces=[];
 await page.route('**/api/preferences',r=>r.fulfill({json:{auto_load:true}}));
 await page.route('**/api/images/**',async r=>{requests++;const excluded=new Set(r.request().postDataJSON().exclude||[]);const available=rows.filter(row=>!excluded.has(row.id));await new Promise(resolve=>setTimeout(resolve,80));await r.fulfill({json:{items:available.slice(0,50),total:rows.length,remaining:Math.max(0,available.length-50)}});});
 await page.route('**/api/image/*/thumb*',r=>r.fulfill({status:404}));
 await page.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');await page.locator('[name=username]').fill('admin');await page.locator('[name=password]').fill('admin');await page.locator('#login-form button').click();await page.locator('#warning-confirm').click();await page.locator('#settings-close').click();
 await page.waitForFunction(()=>!loading&&document.querySelectorAll('#gallery .card').length>0);
 for(let round=0;round<5;round++){
  const before=requests;
  await page.mouse.wheel(0,1); // New user intent permits the next automatic batch.
  const stoppedAt=await page.evaluate(()=>{window.scrollTo(0,document.documentElement.scrollHeight);return scrollY;});
  await page.waitForTimeout(1200);
  const after=await page.evaluate(()=>({y:scrollY,height:document.documentElement.scrollHeight,more:document.getElementById('more').getBoundingClientRect().top}));
  traces.push({round,requests:requests-before,...after});
  assert.equal(requests-before,1,JSON.stringify(traces));
  assert(Math.abs(after.y-stoppedAt)<2,JSON.stringify({stoppedAt,after}));
 }
 console.log('PASS stationary viewport does not follow append or chain-load: '+JSON.stringify(traces));
}finally{await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
