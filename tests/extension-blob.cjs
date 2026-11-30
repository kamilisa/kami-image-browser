// Real loaded extension, isolated test server and disposable gallery only.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
(async()=>{
 const base=process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544';
 let imageBytes=Buffer.alloc(0);
 const server=http.createServer((req,res)=>{if(req.url==='/image.png'){res.setHeader('Content-Type','image/png');res.end(imageBytes);return;}res.setHeader('Content-Type','text/html');res.end('<!doctype html><meta charset="utf-8"><img id="picture"><iframe src="/frame" id="frame"></iframe>'.replace(req.url==='/frame'?'<iframe src="/frame" id="frame"></iframe>':'NO_MATCH',''));});
 await new Promise(resolve=>server.listen(16545,'127.0.0.1',resolve));
 const extension=path.resolve('extension'),profile=fs.mkdtempSync(path.join(os.tmpdir(),'gallery-blob-test-'));
 let context;
 try{
  context=await chromium.launchPersistentContext(profile,{channel:process.env.BROWSER_CHANNEL||'chromium',headless:true,args:[`--disable-extensions-except=${extension}`,`--load-extension=${extension}`]});
  const worker=context.serviceWorkers()[0]||await context.waitForEvent('serviceworker');
  const popup=await context.newPage();const extensionId=new URL(worker.url()).host;await popup.goto('chrome-extension://'+extensionId+'/options.html');
  const gallery=await context.newPage();await gallery.goto(base);await gallery.locator('[name=username]').fill('admin');await gallery.locator('[name=password]').fill('admin');await gallery.locator('#login-form button').click();await gallery.locator('#warning-confirm').click();
  const csrf=(await (await gallery.request.get(base+'/api/me')).json()).csrf;
  const token=(await (await gallery.request.post(base+'/api/extension/token',{data:{name:'Blob regression'},headers:{'X-CSRF-Token':csrf}})).json()).token;
  await worker.evaluate(async({endpoint,token})=>chrome.storage.local.set({endpoint,token}),{endpoint:base,token});
  const page=await context.newPage();await page.goto('http://127.0.0.1:16545/');
  async function fixture(frame,size=0){return frame.evaluate(async size=>{const c=document.createElement('canvas');c.width=32;c.height=24;c.getContext('2d').fillRect(0,0,32,24);const blob=size?new Blob([new Uint8Array(size)],{type:'image/png'}):await new Promise(resolve=>c.toBlob(resolve,'image/png'));const url=URL.createObjectURL(blob);document.getElementById('picture').src=url;return {url,bytes:size?[]:Array.from(new Uint8Array(await blob.arrayBuffer()))};},size);}
  const own=await fixture(page);imageBytes=Buffer.from(own.bytes);
  const tabId=await worker.evaluate(async()=>{const tabs=await chrome.tabs.query({});return tabs.find(tab=>tab.url==='http://127.0.0.1:16545/').id;});
  async function send(url,frameId=0){return popup.evaluate(async({url,frameId,tabId})=>{const {saveImage}=await import('./background.js');await saveImage({menuItemId:'save-gallery',srcUrl:url,pageUrl:'http://127.0.0.1:16545/',frameId},{id:tabId,url:'http://127.0.0.1:16545/'});return chrome.storage.local.get('lastResult');},{url,frameId,tabId});}
  async function pending(){return (await (await gallery.request.get(base+'/api/scrape/pending')).json()).items;}
  assert((await send(own.url)).lastResult.startsWith('\u5df2\u53d1\u9001'));
  let rows=await pending();assert.equal(rows.length,1);assert.equal(rows[0].width,32);assert.equal(rows[0].height,24);
  const saved=await gallery.request.post(base+'/api/scrape/save',{data:{token:rows[0].token,folder:''},headers:{'X-CSRF-Token':csrf}});
  assert.equal(saved.status(),200);const item=(await saved.json()).item;
  assert.equal(item.source,'http://127.0.0.1:16545/');assert.deepEqual(await (await gallery.request.get(base+'/api/image/'+item.id+'/original')).body(),imageBytes);
  // The clicked iframe, not the top-level page, owns this blob.
  const frame=page.frames().find(f=>f.url().endsWith('/frame'));assert(frame);
  const child=await fixture(frame);
  const frameId=await worker.evaluate(async tabId=>{const frames=await chrome.scripting.executeScript({target:{tabId,allFrames:true},func:()=>location.href});return frames.find(f=>f.result.endsWith('/frame')).frameId;},tabId);
  assert((await send(child.url,frameId)).lastResult.startsWith('\u5df2\u53d1\u9001'));assert.equal((await pending()).length,1);
  await frame.evaluate(url=>URL.revokeObjectURL(url),child.url);
  assert(!(await send(child.url,frameId)).lastResult.startsWith('\u5df2\u53d1\u9001'));assert.equal((await pending()).length,1);
  const oversized=await fixture(page,33*1024*1024);assert((await send(oversized.url)).lastResult.includes('32 MB'));assert.equal((await pending()).length,1);
  const svg=await page.evaluate(()=>{const url=URL.createObjectURL(new Blob(['<svg xmlns="http://www.w3.org/2000/svg"/>'],{type:'image/svg+xml'}));document.getElementById('picture').src=url;return url;});
  assert(!(await send(svg)).lastResult.startsWith('\u5df2\u53d1\u9001'));assert.equal((await pending()).length,1);
  // Existing HTTP path still works.
  assert((await send('http://127.0.0.1:16545/image.png')).lastResult.startsWith('\u5df2\u53d1\u9001'));assert.equal((await pending()).length,2);
  assert.equal(await popup.evaluate(async()=>{const image=new Image();image.src='icon-128.png';await image.decode();return image.naturalWidth;}),128);
  console.log('PASS loaded extension: exact blob bytes, source, iframe, revoked/oversize/unsupported rejection, HTTP regression and icon');
 }finally{if(context)await context.close();await new Promise(resolve=>server.close(resolve));}
})().catch(error=>{console.error(error);process.exitCode=1;});
