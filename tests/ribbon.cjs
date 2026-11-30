const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const p=await browser.newPage();await p.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');await p.locator('[name=username]').fill('admin');await p.locator('[name=password]').fill('admin');await p.locator('#login-form button').click();await p.locator('#warning-confirm').click();await p.locator('#settings-close').click();
 for(const width of [320,390,1280])for(const theme of ['light','dark']){
  await p.setViewportSize({width,height:900});await p.evaluate(t=>document.documentElement.dataset.theme=t,theme);
  const style=await p.locator('header').evaluate(el=>{const s=getComputedStyle(el,'::before');return {height:s.height,duration:s.animationDuration,name:s.animationName,pointer:s.pointerEvents,overflow:document.documentElement.scrollWidth>innerWidth};});
  assert.equal(style.height,'3px');assert.equal(style.duration,'20s');assert.equal(style.name,'gallery-ribbon-flow');assert.equal(style.pointer,'none');assert(!style.overflow);
 }
 const a=await p.locator('header').evaluate(el=>getComputedStyle(el,'::before').backgroundPosition);
 await p.waitForTimeout(200);
 const b=await p.locator('header').evaluate(el=>getComputedStyle(el,'::before').backgroundPosition);assert.notEqual(a,b);
 await p.emulateMedia({reducedMotion:'reduce'});assert.equal(await p.locator('header').evaluate(el=>getComputedStyle(el,'::before').animationName),'none');
 assert(await p.locator('#scan').isVisible());assert(await p.locator('#settings-button').isVisible());
 console.log('PASS ribbon dimensions, animation, themes, mobile overflow and reduced motion');
}finally{await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
