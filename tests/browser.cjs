const {chromium}=require('F:/Docker/Setup/browser-check/node_modules/playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try {
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://127.0.0.1:16544');
  await page.getByRole('button',{name:'扫描图片',exact:true}).click();
  await page.waitForFunction(()=>document.querySelectorAll('.card').length===12);
  await page.locator('.card').first().click();
  await page.waitForFunction(()=>document.querySelector('#large').naturalWidth>0);
  await page.getByRole('button',{name:'关闭预览'}).click();
  await page.locator('#search').fill('test-01');
  await page.waitForFunction(()=>document.querySelectorAll('.card').length===1);
  await page.locator('#search').fill('');
  await page.waitForFunction(()=>document.querySelectorAll('.card').length===12);
  await page.screenshot({path:'F:/Docker/Projects/image-browser/tests/desktop.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.screenshot({path:'F:/Docker/Projects/image-browser/tests/mobile.png',fullPage:true});
  assert.deepEqual(errors,[]);
  console.log('PASS: scan, waterfall, preview, search, mobile width, no JS errors');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
