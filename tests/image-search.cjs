// Synthetic images and intercepted external uploads; no gallery images leave the test.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const context=await b.newContext(),page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');await page.locator('[name=username]').fill('admin');await page.locator('[name=password]').fill('admin');await page.locator('#login-form button').click();await page.locator('#warning-confirm').click();await page.locator('#settings-close').click();
 const thumbnail=Buffer.from(await page.evaluate(()=>{const c=document.createElement('canvas');c.width=480;c.height=320;c.getContext('2d').fillRect(0,0,480,320);return c.toDataURL('image/jpeg').split(',')[1];}),'base64');
 await page.route('**/api/image/search-fixture/thumb*',r=>r.fulfill({contentType:'image/jpeg',body:thumbnail}));
 const received=[];
 for(const host of ['lens.google.com','saucenao.com','iqdb.org'])await context.route('https://'+host+'/**',async r=>{received.push(r.request());await r.fulfill({contentType:'text/html',body:'<h1>Search test received</h1>'});});
 await page.evaluate(()=>{selectedPhoto={id:'search-fixture',version:'v1',name:'private-file.jpg'};document.getElementById('viewer').showModal();});
 assert.equal(await page.locator('#original').evaluate(el=>el.nextElementSibling.id),'image-search-button');
 for(const engine of ['google','saucenao','iqdb']){
  await page.locator('#image-search-button').click();
  for(const width of [1280,390]){await page.setViewportSize({width,height:900});assert.equal(await page.locator('#image-search-dialog').evaluate(el=>el.scrollWidth>el.clientWidth),false);}
  const popupPromise=page.waitForEvent('popup');await page.locator('[data-engine='+engine+']').click();const popup=await popupPromise;
  await popup.getByText('Search test received').waitFor();
  const request=received.at(-1),body=request.postDataBuffer();
  assert.equal(request.method(),'POST');assert.match(request.headers()['content-type'],/multipart\/form-data/);
  assert(body.includes(Buffer.from('filename="image-search.jpg"')));assert(body.includes(Buffer.from('Content-Type: image/jpeg')));
  assert(body.includes(thumbnail)); // Reuse the existing thumbnail bytes without canvas conversion.
  assert(!body.includes(Buffer.from('private-file'))&&!body.includes(Buffer.from('127.0.0.1'))&&!body.includes(Buffer.from('gallery_session')));
  assert.equal(request.headers().referer,undefined);assert.equal(await popup.evaluate(()=>window.opener),null);
  const expected=engine==='google'?'encoded_image':'file';assert(body.includes(Buffer.from('name="'+expected+'"')));
  assert.equal(await page.locator('#image-search-download').isVisible(),true);
  await popup.close();await page.locator('#image-search-close').click();
 }
 // A read failure must not submit a search or leave an empty tab behind.
 await page.unroute('**/api/image/search-fixture/thumb*');await page.route('**/api/image/search-fixture/thumb*',r=>r.fulfill({status:404}));
 await page.locator('#image-search-button').click();const failure=page.waitForEvent('popup');await page.locator('[data-engine=google]').click();const popup=await failure;await popup.waitForEvent('close');assert.equal(received.length,3);
 // Popup blocking should leave a visible error and no network upload.
 await page.evaluate(()=>{window.savedOpen=window.open;window.open=()=>null;});
 await page.locator('[data-engine=google]').click();assert.equal(received.length,3);
 assert(await page.locator('#image-search-status').innerText());
 await page.evaluate(()=>{window.open=window.savedOpen;});
 // Close the chooser while the thumbnail is loading: do not upload afterwards.
 await page.unroute('**/api/image/search-fixture/thumb*');
 await page.route('**/api/image/search-fixture/thumb*',async r=>{await new Promise(resolve=>setTimeout(resolve,200));try{await r.fulfill({contentType:'image/jpeg',body:thumbnail});}catch{}});
 const cancelled=page.waitForEvent('popup');await page.locator('[data-engine=google]').click();const cancelledTab=await cancelled;await page.locator('#image-search-close').click();await cancelledTab.waitForEvent('close');assert.equal(received.length,3);assert.deepEqual(errors,[]);
 console.log('PASS engine chooser, 3 multipart JPEG uploads, no private URL/name/referrer/opener, mobile layout and fetch failure');
}finally{await b.close();}})().catch(error=>{console.error(error);process.exitCode=1;});
