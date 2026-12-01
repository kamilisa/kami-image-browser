const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const base=process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544';
(async()=>{
 const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:900},reducedMotion:'reduce'});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/api/image/v*/**',r=>r.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"><rect width="100" height="100" fill="#61919d"/></svg>'}));
  await page.request.post(base+'/api/login',{data:{username:'admin',password:'admin'}});
  await page.goto(base);await page.locator('#warning-confirm').click();await page.locator('#settings-close').click();
  for(const width of [390,1280,1600]){
   await page.setViewportSize({width,height:900});
   for(const [mode,order] of [['normal','date'],['normal','size'],['normal','name'],['random','date'],['folders','date'],['folders','size'],['folders','name'],['folders','random']]){
    const result=await page.evaluate(async({mode,order})=>{
     const wait=()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
     window.scrollTo({top:0,behavior:'instant'});browseMode=mode;sort=order;virtualGallery.reset();
     const rows=Array.from({length:2000},(_,i)=>({id:'v'+i,name:i+'.jpg',path:i+'.jpg',width:600,height:300+i%9*110,size:1000,version:'1',tags:i%3?[]:['tag','a longer tag '+i,'another tag']}));
     virtualGallery.append(rows.slice(0,50));await wait();
     const positions=()=>[...document.querySelectorAll('#gallery .card')].map(c=>({id:c.dataset.imageId,left:c.style.left,top:c.style.top}));
     const before=positions();
     for(let i=50;i<rows.length;i+=50)virtualGallery.append(rows.slice(i,i+50));
     await wait();const after=positions();
     if(JSON.stringify(before)!==JSON.stringify(after))throw Error('append moved original cards');
     let maxNodes=0;
     const gallery=document.getElementById('gallery');
     const total=gallery.offsetHeight;
     for(const ratio of [.2,.5,.9]){
      window.scrollTo({top:gallery.offsetTop+total*ratio,behavior:'instant'});await wait();
      const cards=[...gallery.children];maxNodes=Math.max(maxNodes,cards.length);
      for(const card of cards){const y=parseFloat(card.style.top);const next=cards.filter(c=>c.style.left===card.style.left&&parseFloat(c.style.top)>y).sort((a,b)=>parseFloat(a.style.top)-parseFloat(b.style.top))[0];if(next&&y+card.getBoundingClientRect().height>parseFloat(next.style.top)+1)throw Error('card overlap');}
      if(!cards.length)throw Error('blank viewport');
     }
     window.scrollTo({top:0,behavior:'instant'});await wait();
     if(JSON.stringify(before)!==JSON.stringify(positions()))throw Error('return changed cards');
     if(sort==='name'&&!isRandomBrowse()){
      const n=parseInt(getComputedStyle(gallery).columnCount);const first=positions().slice(0,n);
      if(first.some(p=>p.top!==first[0].top))throw Error('name order broken');
     }
     const row=rows[0];row.tags=['new tag'];virtualGallery.update(row);
     window.scrollTo({top:total*.5,behavior:'instant'});await wait();window.scrollTo({top:0,behavior:'instant'});await wait();
     if(!gallery.querySelector('[data-image-id="v0"] .caption').textContent.includes('new tag'))throw Error('lost updated tag');
     return {maxNodes,captionRefs:cardCaptions.size,total};
    },{mode,order});
    assert(result.maxNodes<150,JSON.stringify(result));assert(result.captionRefs<150);
    console.log(width,mode,order,JSON.stringify(result));
   }
  }
  assert.deepEqual(errors,[]);if(process.env.GALLERY_SCREENSHOT)await page.screenshot({path:process.env.GALLERY_SCREENSHOT});
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
