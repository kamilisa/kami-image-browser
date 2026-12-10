const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');const assert=require('node:assert/strict');
(async()=>{const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const page=await browser.newPage(),base=process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544',errors=[],visits=[];let selection;
 page.on('pageerror',e=>errors.push(e.message));
 await page.request.post(base+'/api/login',{data:{username:'admin',password:'admin'}});
 await page.route('**/api/image/breadcrumb/tags',r=>r.fulfill({json:{tags:[],popular:[]}}));
 await page.route('**/api/image/breadcrumb/*',r=>r.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="600"/>'}));
 await page.route('**/api/images/folders?*',r=>{selection=r.request().postDataJSON();return r.fulfill({json:{items:[],total:0,remaining:0}});});
 await page.route('**/api/preferences/folders',r=>{if(r.request().method()==='POST')visits.push(r.request().postDataJSON());return r.fulfill({json:{items:[]}});});
 await page.goto(base);await page.locator('#warning-confirm').click();await page.locator('#settings-close').click();
 const open=path=>page.evaluate(path=>preview({id:'breadcrumb',name:'photo.png',path,width:400,height:600,size:100,version:'1',tags:[],source:'https://example.org'}),path);
 for(const [index,path] of ['a','a/b','a/b/c'].entries()){
  await open('a/b/c/photo.png');assert.equal(await page.locator('#preview-folder').innerText(),'/a/b/c');
  assert.deepEqual(await page.locator('#preview-folder a').allTextContents(),['a','b','c']);
  await page.locator('#preview-folder .folder-separator').nth(1).click();assert(await page.locator('#viewer').isVisible());
  await page.locator('#search').fill('previous query');
  await page.locator('#preview-folder a').nth(index).click();await page.waitForFunction(()=>!loading&&browseMode==='folders');
  assert.deepEqual(selection.folders,[path]);assert.equal(selection.exact_folders,false);assert.deepEqual(selection.excluded_folders,[]);
  assert.deepEqual(visits.at(-1).entries,[{path,scope:'recursive'}]);assert.equal(await page.locator('#search').inputValue(),'');assert.equal(await page.locator('#viewer').isVisible(),false);
 }
 await open('root.png');assert.equal(await page.locator('#preview-folder').innerText(),'/photos（根目录）');await page.locator('#preview-folder a').click();await page.waitForFunction(()=>!loading);assert.deepEqual(selection.folders,['']);
 const unusual='中文 空格/#&<script>/目录';
 await open(unusual+'/photo.png');assert.deepEqual(await page.locator('#preview-folder a').allTextContents(),unusual.split('/'));assert.equal(await page.locator('#preview-folder script').count(),0);
 // Long paths must keep every segment reachable rather than ellipsizing links away.
 for(const width of [1440,700,390,320]){
  await page.setViewportSize({width,height:900});await page.evaluate(()=>renderPreviewFolder('very-long-folder-name/'.repeat(8)+'last'));
  assert.equal(await page.locator('#viewer').evaluate(e=>e.scrollWidth>e.clientWidth),false);
  await page.locator('#preview-folder a').last().focus();
  const visible=await page.locator('#preview-folder a').last().evaluate(e=>{const a=e.getBoundingClientRect(),b=e.parentElement.getBoundingClientRect();return a.left>=b.left&&a.right<=b.right;});assert(visible);
 }
 await page.locator('#close').click();await open('a/b/c/photo.png');await page.locator('#fullscreen').click();await page.waitForFunction(()=>!!document.fullscreenElement);
 assert.equal(await page.locator('#preview-folder').isVisible(),false);await page.locator('#fullscreen').click();assert(await page.locator('#preview-folder').isVisible());
 assert.deepEqual(errors,[]);console.log('PASS cumulative breadcrumb navigation, inert separators, recursive visit scope, root, escaping, long paths, keyboard/mobile and fullscreen');
}finally{await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
