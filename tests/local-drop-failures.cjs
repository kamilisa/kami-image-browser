const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');const assert=require('node:assert/strict');
(async()=>{const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const p=await browser.newPage(),base=process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544',errors=[];
 p.on('pageerror',e=>errors.push(e.message));await p.request.post(base+'/api/login',{data:{username:'admin',password:'admin'}});
 await p.addInitScript(()=>{const timeout=AbortSignal.timeout.bind(AbortSignal);AbortSignal.timeout=ms=>timeout(ms===120000?100:ms);});
 await p.goto(base);await p.locator('#warning-confirm').click();await p.locator('#settings-close').click();
 let mode='network',count=0;
 await p.route('**/api/scrape/upload',async route=>{count++;if(mode==='network')return route.abort('failed');if(mode==='timeout'){await new Promise(resolve=>setTimeout(resolve,300));return route.fulfill({json:{token:'late'}}).catch(()=>{});}return route.fulfill({status:Number(mode),json:{error:'登录或权限已失效'}});});
 const drop=()=>p.evaluate(()=>{const data=new DataTransfer();for(let i=0;i<3;i++)data.items.add(new File(['image'],`image${i}.png`,{type:'image/png'}));window.dispatchEvent(new DragEvent('drop',{dataTransfer:data,cancelable:true}));});
 for(mode of ['network','timeout','502','200','403','401']){
  count=0;
  if(mode==='401')await p.route('**/api/scrape/pending',r=>r.fulfill({status:401,json:{error:'请先登录'}}));
  await drop();await p.waitForFunction(()=>!document.querySelector('#local-drop-notice button').disabled);
  assert.equal(count,1);assert.equal(await p.locator('#local-drop-notice li').count(),3);
  const text=await p.locator('#local-drop-notice').innerText();assert.match(text,/尚未发送/);
  if(['network','timeout','502','200'].includes(mode))assert.match(text,/可能已入队/);
  assert.equal(p.url(),base+'/');
  assert.equal(await p.evaluate(()=>{const e=new Event('beforeunload',{cancelable:true});window.dispatchEvent(e);return e.defaultPrevented;}),false);
 }
 await p.unroute('**/api/scrape/upload');
 let release;const gate=new Promise(resolve=>{release=resolve;});
 await p.route('**/api/scrape/upload',async route=>{await gate;await route.fulfill({status:400,json:{error:'测试结束'}});});
 await drop();
 assert.equal(await p.evaluate(()=>{const e=new Event('beforeunload',{cancelable:true});window.dispatchEvent(e);return e.defaultPrevented;}),true);
 release();await p.waitForFunction(()=>!document.querySelector('#local-drop-notice button').disabled);
 assert.equal(await p.evaluate(()=>{const e=new Event('beforeunload',{cancelable:true});window.dispatchEvent(e);return e.defaultPrevented;}),false);
 assert.deepEqual(errors,[]);console.log('PASS offline/timeout ambiguity, auth failure batch stop, no redirect or retry, beforeunload guard and cleanup');
}finally{await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
