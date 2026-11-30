const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const context=await browser.newContext({isMobile:true,hasTouch:true,deviceScaleFactor:3,viewport:{width:360,height:800},userAgent:'Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'});
 const p=await context.newPage();await p.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');await p.locator('[name=username]').fill('admin');await p.locator('[name=password]').fill('admin');await p.locator('#login-form button').click();await p.locator('#warning-confirm').click();await p.locator('#settings-close').click();
 await p.route('**/api/image/android-*/*',r=>r.fulfill({json:{tags:[],popular:[]}}));
 await p.waitForFunction(()=>typeof virtualGallery!=='undefined'&&!loading);
 for(const width of [320,360,375,390,412]){
  await p.setViewportSize({width,height:800});
  await p.evaluate(()=>{virtualGallery.reset();virtualGallery.append(Array.from({length:30},(_,i)=>({id:'android-'+i,name:'test.jpg',path:'album/test.jpg',version:'1',width:400,height:400+i%3*100,size:1000,tags:[]})));});
  await p.waitForFunction(()=>new Set([...document.querySelectorAll('#gallery .card')].map(e=>e.style.left)).size===2);
  const result=await p.evaluate(()=>({viewport:innerWidth,columns:getComputedStyle(document.getElementById('gallery')).columnCount,overflow:document.documentElement.scrollWidth>innerWidth}));
  assert.equal(result.viewport,width);assert.equal(result.columns,'2');assert(!result.overflow);
  await p.evaluate(()=>preview({...selectedPhoto,id:'android-0',path:'album/test.jpg',name:'test.jpg',version:'1',width:400,height:400,size:1000,source:'https://example.org/'}));
  const gap=await p.evaluate(()=>document.getElementById('preview-source').getBoundingClientRect().left-document.getElementById('preview-folder').getBoundingClientRect().right);
  assert(Math.abs(gap-8)<1);await p.locator('#close').click();
 }
 console.log('PASS Android mobile context: two masonry columns and compact detail links at 320/360/375/390/412px');
}finally{await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
