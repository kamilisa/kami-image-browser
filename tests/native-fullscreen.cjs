const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});
 try{
  const page=await browser.newPage(),base=process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544';
  await page.request.post(base+'/api/login',{data:{username:'admin',password:'admin'}});
  await page.addInitScript(()=>{
   const native=Element.prototype.requestFullscreen;
   Element.prototype.requestFullscreen=function(options){window.fullscreenRequest={tag:this.tagName,options};return native.call(this,options);};
  });
  const row={id:'fullscreen1',name:'fullscreen.jpg',path:'fullscreen.jpg',width:400,height:600,size:100,version:'1',tags:[]};
  await page.route('**/api/images/random?*',r=>r.fulfill({json:{items:[row],total:1,remaining:0}}));
  await page.route('**/api/image/fullscreen1/tags',r=>r.fulfill({json:{tags:[],popular:[]}}));
  await page.route('**/api/image/fullscreen1/*',r=>r.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="600"><rect width="400" height="600" fill="#527a89"/></svg>'}));
  await page.goto(base);await page.locator('#warning-confirm').click();await page.locator('#settings-close').click();await page.locator('.card-preview').first().click();
  for(const trigger of ['#fullscreen','#large']){
   await page.locator(trigger).click();
   await page.waitForFunction(()=>document.fullscreenElement===document.documentElement);
   assert.deepEqual(await page.evaluate(()=>window.fullscreenRequest),{tag:'HTML',options:{navigationUI:'hide'}});
   assert(await page.locator('#viewer').isVisible());assert(await page.locator('#zoom-controls').isVisible());
   assert.equal(await page.locator('#viewer .viewer-foot>.actions').isVisible(),false);
   await page.locator('#zoom-in').click();await page.waitForFunction(()=>document.getElementById('zoom-value').textContent==='125%');
   await page.locator('#fullscreen').click();
   await page.waitForFunction(()=>!document.fullscreenElement&&!document.getElementById('viewer').classList.contains('immersive'));
  }
  await page.locator('#fullscreen').click();await page.waitForFunction(()=>!!document.fullscreenElement);
  // The browser's own exit event must restore the ordinary dialog too.
  await page.evaluate(()=>document.exitFullscreen());
  await page.waitForFunction(()=>!document.getElementById('viewer').classList.contains('immersive'));
  assert(await page.locator('#viewer .viewer-foot>.actions').isVisible());
  await page.evaluate(()=>{document.documentElement.requestFullscreen=()=>Promise.reject(new Error('Denied'));});
  await page.locator('#fullscreen').click();await page.waitForFunction(()=>document.getElementById('preview-message').textContent.includes('未允许原生全屏'));
  assert.equal(await page.evaluate(()=>document.fullscreenElement),null);assert(await page.locator('#zoom-controls').isVisible());
  await page.locator('#fullscreen').click();assert(await page.locator('#viewer .viewer-foot>.actions').isVisible());
  console.log('PASS native fullscreen from button/image, hidden navigation request, zoom, exit synchronization and denied fallback');
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
