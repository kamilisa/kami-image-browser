// Run only against a disposable test container. Never target a real gallery.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const base=process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544';
(async()=>{
 const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});
 try{
  const page=await browser.newPage();const errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.goto(base);
  await page.locator('[name=username]').fill('admin');
  await page.locator('[name=password]').fill('admin');
  await page.getByRole('button',{name:'登录',exact:true}).click();
  await page.locator('#warning-confirm').click();
  await page.locator('#settings-tab-extension').click();
  await page.getByText('尚未生成设备令牌。',{exact:true}).waitFor();
  for(const name of ['A <电脑>','B 笔记本']){
   await page.locator('#extension-name').fill(name);
   await page.locator('#extension-pair').click();
   await page.locator('#extension-devices strong').filter({hasText:name}).waitFor();
  }
  assert.equal(await page.locator('#extension-devices strong').count(),2);
  const secret=await page.locator('#extension-token').inputValue();
  assert(secret.length>32);
  await page.locator('#extension-show').click();
  assert.equal(await page.locator('#extension-token').getAttribute('type'),'text');
  await page.locator('#extension-show').click();
  const ping=await page.request.get(base+'/api/extension/ping',{headers:{Authorization:'Bearer '+secret}});
  assert.equal(ping.status(),200);
  await page.getByRole('button',{name:'撤销设备：A <电脑>',exact:true}).click();
  await page.waitForFunction(()=>document.querySelectorAll('#extension-devices strong').length===1);
  assert.equal((await page.request.get(base+'/api/extension/ping',{headers:{Authorization:'Bearer '+secret}})).status(),200);
  await page.reload();await page.locator('#warning-confirm').click();await page.locator('#settings-tab-extension').click();
  await page.locator('#extension-devices strong').filter({hasText:'B 笔记本'}).waitFor();
  assert.equal(await page.locator('#extension-token').inputValue(),'');
  await page.getByRole('button',{name:'撤销设备：B 笔记本',exact:true}).click();
  await page.getByText('尚未生成设备令牌。',{exact:true}).waitFor();
  assert.equal((await page.request.get(base+'/api/extension/ping',{headers:{Authorization:'Bearer '+secret}})).status(),401);
  assert.deepEqual(errors,[]);
  console.log('PASS: named devices, list persistence, secret visibility, individual revocation and no browser errors');
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
