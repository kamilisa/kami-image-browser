const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});
 try{
  const p=await browser.newPage(),base=process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544',errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  await p.request.post(base+'/api/login',{data:{username:'admin',password:'admin'}});
  await p.goto(base);await p.locator('#warning-confirm').click();await p.locator('#settings-close').click();
  const png=[...await p.screenshot()];
  await p.evaluate(()=>{const data=new DataTransfer();data.items.add(new File(['x'],'file.png',{type:'image/png'}));window.dispatchEvent(new DragEvent('dragenter',{dataTransfer:data,cancelable:true}));});
  assert(await p.locator('#local-drop-overlay').isVisible());
  await p.evaluate(()=>window.dispatchEvent(new Event('blur')));assert.equal(await p.locator('#local-drop-overlay').isVisible(),false);
  await p.evaluate(bytes=>{
   const data=new DataTransfer();data.items.add(new File([new Uint8Array(bytes)],'one.png',{type:'image/png'}));data.items.add(new File([new Uint8Array(bytes)],'two.png',{type:''}));data.items.add(new File(['text'],'note.txt',{type:'text/plain'}));data.items.add(new File(['broken'],'broken.png',{type:'image/png'}));data.items.add(new File([new Uint8Array(32*1024*1024+1)],'large.png',{type:'image/png'}));
   window.dispatchEvent(new DragEvent('drop',{dataTransfer:data,cancelable:true,bubbles:true}));
  },png);
  await p.waitForFunction(()=>document.querySelector('#local-drop-notice p').textContent.includes('已加入刮削队列 2 张'));
  assert.match(await p.locator('#local-drop-notice p').innerText(),/未完成 3 项/);
  assert.equal(await p.locator('#local-drop-notice li').count(),3);
  await p.waitForFunction(()=>document.getElementById('scrape-badge').textContent==='2');
  assert.equal((await (await p.request.get(base+'/api/scrape/pending')).json()).items.length,2);
  assert.equal(p.url(),base+'/');
  await p.locator('#local-drop-notice button').click();assert.equal(await p.locator('#local-drop-notice').isVisible(),false);
  // Internal drags and web URL payloads must not submit any new files.
  await p.evaluate(()=>{const data=new DataTransfer();data.items.add(new File(['broken'],'inside.png',{type:'image/png'}));document.body.dispatchEvent(new DragEvent('dragstart',{bubbles:true,dataTransfer:data}));window.dispatchEvent(new DragEvent('drop',{dataTransfer:data,cancelable:true}));document.body.dispatchEvent(new DragEvent('dragend',{bubbles:true}));const link=new DataTransfer();link.setData('text/uri-list','https://example.org/image.png');window.dispatchEvent(new DragEvent('drop',{dataTransfer:link,cancelable:true}));});
  assert.equal(await p.locator('#local-drop-notice').isVisible(),false);
  await p.locator('#scrape-button').click();await p.waitForFunction(()=>!document.getElementById('scrape-close').disabled);
  assert.equal(await p.locator('#scrape-pending article').count(),2);
  // Dropping while a modal is open must show feedback above it without replacing review state.
  const step=await p.locator('#scrape-review-step').isVisible();
  await p.evaluate(()=>{const data=new DataTransfer();data.items.add(new File(['text'],'invalid.txt'));window.dispatchEvent(new DragEvent('dragenter',{dataTransfer:data,cancelable:true}));});
  assert(await p.locator('#local-drop-overlay').isVisible());
  await p.evaluate(()=>{const data=new DataTransfer();data.items.add(new File(['text'],'invalid.txt'));window.dispatchEvent(new DragEvent('drop',{dataTransfer:data,cancelable:true}));});
  assert(await p.locator('#local-drop-notice').isVisible());assert.equal(await p.locator('#scrape-review-step').isVisible(),step);
  await p.setViewportSize({width:360,height:800});assert(await p.locator('#local-drop-notice').evaluate(e=>e.getBoundingClientRect().right<=innerWidth&&e.getBoundingClientRect().left>=0));
  let uploads=0;await p.route('**/api/scrape/upload',async route=>{uploads++;await new Promise(resolve=>setTimeout(resolve,400));await route.continue();});
  await p.evaluate(bytes=>{const drop=()=>{const data=new DataTransfer();data.items.add(new File([new Uint8Array(bytes)],'busy.png',{type:'image/png'}));window.dispatchEvent(new DragEvent('drop',{dataTransfer:data,cancelable:true}));};drop();drop();},png);
  await p.waitForFunction(()=>document.querySelector('#local-drop-notice p').textContent.includes('已加入刮削队列 1 张'));
  assert.equal(uploads,1);assert.equal((await (await p.request.get(base+'/api/scrape/pending')).json()).items.length,3);
  assert.deepEqual(errors,[]);console.log('PASS local multi-file drop, actual queue uploads, format/size/decode rejection, badge, internal/URL exclusion, modal feedback and mobile layout');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
