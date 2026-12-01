const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const p=await b.newPage({viewport:{width:1280,height:900}}),errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.route('**/api/preferences',r=>r.fulfill({json:{auto_load:false}}));
 await p.route('**/api/image/resize*/thumb*',r=>r.fulfill({status:404}));
 await p.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');await p.locator('[name=username]').fill('admin');await p.locator('[name=password]').fill('admin');await p.locator('#login-form button').click();await p.locator('#warning-confirm').click();await p.locator('#settings-close').click();await p.waitForFunction(()=>!loading);
 await p.evaluate(()=>{virtualGallery.reset();virtualGallery.append(Array.from({length:2000},(_,i)=>({id:'resize'+i,name:i+'.jpg',path:i+'.jpg',width:600,height:200+i%7*150,size:1000,version:'1',tags:i%3?[]:['long tag text','second tag']})));});
 let maxNodes=0;
 for(const width of [360,800,1600,390,1280,320,900,700,701,1500,1499,360]){
  await p.evaluate(()=>scrollTo({top:document.getElementById('gallery').offsetHeight*.45,behavior:'instant'}));await p.waitForTimeout(50);
  const anchor=await p.evaluate(()=>[...document.querySelectorAll('#gallery .card')].map(e=>({id:e.dataset.imageId,top:e.getBoundingClientRect().top,bottom:e.getBoundingClientRect().bottom})).filter(e=>e.bottom>0&&e.top<innerHeight).sort((a,b)=>a.top-b.top)[0]);
  await p.setViewportSize({width,height:900});await p.waitForTimeout(100);
  const state=await p.evaluate(anchor=>{const cards=[...document.querySelectorAll('#gallery .card')],a=document.querySelector('[data-image-id="'+anchor.id+'"]');let overlap=false;for(const card of cards){const rect=card.getBoundingClientRect();for(const other of cards){if(card===other||card.style.left!==other.style.left)continue;const next=other.getBoundingClientRect();if(next.top>rect.top&&next.top<rect.bottom-1)overlap=true;}}return {mounted:cards.length,anchor:a?.getBoundingClientRect().top,overlap,visible:cards.some(e=>{const r=e.getBoundingClientRect();return r.bottom>0&&r.top<innerHeight;}),overflow:document.documentElement.scrollWidth>innerWidth};},anchor);
  assert(state.visible&&!state.overlap&&!state.overflow,JSON.stringify({width,state}));assert(Math.abs(state.anchor-anchor.top)<2,JSON.stringify({width,state,anchor}));maxNodes=Math.max(maxNodes,state.mounted);
 }
 assert(maxNodes<150);assert.deepEqual(errors,[]);console.log('PASS 12 rotations/breakpoint transitions with 2000 records, stable anchors, broken thumbnails and bounded DOM: '+maxNodes);
}finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
