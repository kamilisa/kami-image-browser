const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'F:/Docker/Setup/browser-check/node_modules/playwright');
const assert=require('node:assert/strict');
const base=process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544';
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:900},reducedMotion:'reduce'});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  // API responses can beat an uncached layout script on a slow connection.
  await page.route('**/static/name-layout.js',async r=>{await new Promise(resolve=>setTimeout(resolve,300));await r.continue();});
  const records=Array.from({length:1000},(_,i)=>({id:'fixture'+i,name:i+'.jpg',path:'demo/'+i+'.jpg',width:600,height:400+i%9*90,size:1000,version:'1',tags:[]}));
  const exclusions=[];let auto=false;
  await page.route('**/api/preferences',r=>{if(r.request().method()==='POST')auto=r.request().postDataJSON().auto_load;return r.fulfill({json:{auto_load:auto}});});
  await page.route('**/api/images/**',r=>{
   const body=r.request().postDataJSON();const exclude=body.exclude||[];exclusions.push([...exclude]);const available=records.filter(row=>!exclude.includes(row.id));
   return r.fulfill({json:{items:available.slice(0,50),remaining:Math.max(0,available.length-50),total:records.length}});
  });
  await page.route('**/api/image/fixture*/**',r=>{
   const parts=new URL(r.request().url()).pathname.split('/');const row=records.find(row=>row.id===parts[3]);
   if(parts[4]==='tags'){if(r.request().method()==='POST')row.tags=[r.request().postDataJSON().tag];return r.fulfill({json:{tags:row.tags}});}
   return r.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"><rect width="100" height="100" fill="#61919d"/></svg>'});
  });
  await page.request.post(base+'/api/login',{data:{username:'admin',password:'admin'}});
  await page.goto(base);await page.locator('#warning-confirm').click();await page.locator('#settings-close').click();
  await page.waitForFunction(()=>offset===50&&!loading);
  const original=await page.locator('#gallery .card').first().getAttribute('data-image-id');
  for(let i=0;i<9;i++)await page.evaluate(()=>load());
  assert.equal(exclusions[9].length,450);assert.equal(new Set(exclusions[9]).size,450);
  assert.equal(await page.evaluate(()=>randomIds.size),500);
  assert(await page.locator('#gallery .card').count()<100);
  await page.evaluate(()=>window.scrollTo({top:document.getElementById('gallery').offsetHeight*.7,behavior:'instant'}));
  await page.waitForFunction(()=>!document.querySelector('[data-image-id="fixture0"]'));
  await page.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}));
  await page.locator('[data-image-id="fixture0"]').waitFor();
  assert.equal(await page.locator('#gallery .card').first().getAttribute('data-image-id'),original);
  await page.locator('[data-image-id="fixture0"] .card-preview').click();
  await page.locator('#tag-input').fill('persisted');await page.locator('#tag-form button').click();
  await page.waitForFunction(()=>document.getElementById('photo-tags').textContent.includes('persisted'));
  await page.locator('#close').click();await page.locator('[data-image-id="fixture0"] .card-preview').blur();
  await page.evaluate(()=>window.scrollTo({top:document.getElementById('gallery').offsetHeight*.7,behavior:'instant'}));
  await page.waitForFunction(()=>!document.querySelector('[data-image-id="fixture0"]'));
  // Resize midway and verify the visible anchor retains its screen offset.
  const anchor=await page.evaluate(()=>[...document.querySelectorAll('#gallery .card')].map(c=>({id:c.dataset.imageId,y:c.getBoundingClientRect().y,bottom:c.getBoundingClientRect().bottom})).filter(c=>c.bottom>0&&c.y<innerHeight).sort((a,b)=>a.y-b.y)[0]);
  await page.setViewportSize({width:800,height:900});
  await page.waitForFunction(({id,y})=>{const c=document.querySelector(`[data-image-id="${id}"]`);return c&&Math.abs(c.getBoundingClientRect().y-y)<2;},anchor);
  await page.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}));
  await page.locator('[data-image-id="fixture0"]').waitFor();
  assert.match(await page.locator('[data-image-id="fixture0"] .caption').textContent(),/persisted/);
  // Enable the real automatic loader and scroll to the gallery end.
  await page.evaluate(async()=>{const toggle=document.getElementById('auto-load-toggle');toggle.checked=true;await toggle.onchange();window.scrollTo({top:document.body.scrollHeight,behavior:'instant'});});
  await page.waitForFunction(()=>offset>=550);
  assert.equal(new Set(exclusions.at(-1)).size,exclusions.at(-1).length);
  await page.evaluate(()=>{window.scrollTo({top:0,behavior:'instant'});setBrowseMode('random');});
  await page.waitForFunction(()=>offset===50&&!loading);
  assert.equal(exclusions.at(-1).length,0);assert.equal(await page.evaluate(()=>randomIds.size),50);
  assert.deepEqual(errors,[]);console.log('PASS: actual loader exclusions, remount, detail tags, resize anchor, automatic load and reset');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
