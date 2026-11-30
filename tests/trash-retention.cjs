// Disposable test container only; changes its global trash retention setting.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const page=await browser.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');
 await page.locator('[name=username]').fill('admin');await page.locator('[name=password]').fill('admin');await page.locator('#login-form button').click();await page.locator('#warning-confirm').click();
 await page.locator('#settings-tab-trash').click();
 await page.waitForFunction(()=>!document.getElementById('trash-retention-days').disabled);
 const input=page.locator('#trash-retention-days');assert.equal(await input.inputValue(),'90');
 await input.fill('30');await page.locator('#trash-retention-save').click();
 await page.waitForFunction(()=>document.getElementById('trash-retention-message').textContent.includes('30'));
 await page.reload();await page.locator('#warning-confirm').click();await page.locator('#settings-tab-trash').click();await page.waitForFunction(()=>!document.getElementById('trash-retention-days').disabled);assert.equal(await input.inputValue(),'30');
 for(const width of [1280,390]){await page.setViewportSize({width,height:900});await input.focus();assert.equal(await page.locator('#settings').evaluate(el=>el.scrollWidth>el.clientWidth),false);}
 await input.fill('0');assert.equal(await input.evaluate(el=>el.checkValidity()),false);
 assert.deepEqual(errors,[]);console.log('PASS default 90 days, save, persistence, validation, desktop/mobile layout');
}finally{await browser.close();}})().catch(error=>{console.error(error);process.exitCode=1;});
