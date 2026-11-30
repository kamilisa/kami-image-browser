// Run against the disposable test container on port 16544.
process.env.PLAYWRIGHT_BROWSERS_PATH='F:/Docker/Setup/playwright-browsers';
const {chromium}=require('F:/Docker/Setup/browser-check/node_modules/playwright');
const assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs');
(async()=>{
 const bytes=fs.readFileSync('demo-images/test-01.jpg');
 const server=http.createServer((req,res)=>{res.setHeader('Content-Type','image/jpeg');res.end(bytes);});
 await new Promise(resolve=>server.listen(16545,'127.0.0.1',resolve));
 const extension=process.cwd()+'/extension';
 const context=await chromium.launchPersistentContext('F:/Docker/Setup/extension-test-profile',{channel:'chromium',headless:true,args:[`--disable-extensions-except=${extension}`,`--load-extension=${extension}`]});
 try{
 const worker=context.serviceWorkers()[0]||await context.waitForEvent('serviceworker');
 const id=new URL(worker.url()).host;
 const page=await context.newPage();let errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:16544');
 if(new URL(page.url()).pathname==='/login'){
 await page.locator('[name=username]').fill('admin');await page.locator('[name=password]').fill('admin');await page.locator('form button').click();}
 await page.locator('#warning-confirm').click();
 await page.locator('#settings-tab-extension').click();await page.locator('#extension-name').fill('浏览器扩展回归设备');await page.locator('#extension-pair').click();
 await page.waitForFunction(()=>document.querySelector('#extension-token').value.length>20);
 const token=await page.locator('#extension-token').inputValue();
 const waiting=page.waitForEvent('download');await page.locator('a[href="/api/extension/package"]').click();assert((await waiting).suggestedFilename().endsWith('.zip'));
 const options=await context.newPage();await options.goto(`chrome-extension://${id}/options.html`);
 await options.locator('#endpoint').fill('http://127.0.0.1:16544');await options.locator('#token').fill(token);await options.locator('#save').click();
 await options.waitForFunction(()=>document.querySelector('#message').textContent.includes('admin'));
 // Exercise the exact registered context-menu handler in the loaded extension.
 await options.evaluate(async()=>{const module=await import('./background.js');await module.saveImage({menuItemId:'save-gallery',srcUrl:'http://127.0.0.1:16545/picture.jpg',pageUrl:'http://127.0.0.1:16545/'},{});});
 const result=await worker.evaluate(()=>chrome.storage.local.get('lastResult'));assert(result.lastResult.includes('picture.jpg'),result.lastResult);
 await page.locator('#settings-close').click();await page.locator('#scrape-button').click();
 await page.locator('#scrape-save-step').waitFor({state:'visible'});await page.locator('#scrape-save').click();
 await page.waitForFunction(()=>document.querySelectorAll('.card').length===1);
 await page.locator('#scrape-close').click();await page.locator('.card-preview').first().click();
 assert(await page.locator('#preview-source').isVisible());assert.equal(await page.locator('#preview-source').getAttribute('href'),'http://127.0.0.1:16545/');await page.locator('#close').click();
 // Send the same image again and require explicit duplicate handling.
 await options.evaluate(async()=>{const module=await import('./background.js');await module.saveImage({menuItemId:'save-gallery',srcUrl:'http://127.0.0.1:16545/picture.jpg',pageUrl:'http://127.0.0.1:16545/'},{});});
 await page.locator('#scrape-button').click();await page.locator('#scrape-duplicates button[data-choice=skip]').first().click();await page.locator('#scrape-review-confirm').click();
 assert.deepEqual(errors,[]);
 const rules=await worker.evaluate(()=>chrome.declarativeNetRequest.getDynamicRules());assert.equal(rules.length,1);
 console.log('PASS loaded extension, package download, pairing, browser image fetch, NAS upload, queue, save, duplicate skip, referrer rule');
 }finally{await context.close();await new Promise(resolve=>server.close(resolve));}
})().catch(e=>{console.error(e);process.exit(1);});
