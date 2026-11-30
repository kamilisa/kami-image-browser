const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const p=await b.newPage();await p.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');await p.locator('[name=username]').fill('admin');await p.locator('[name=password]').fill('admin');await p.locator('#login-form button').click();await p.locator('#warning-confirm').click();await p.locator('#settings-close').click();
 await p.route('**/api/image/footer-fixture/**',r=>r.fulfill({json:{tags:[],popular:[]}}));
 for(const width of [320,390,600,700,1280])for(const path of ['album/photo.jpg','long-directory/'.repeat(12)+'photo.jpg','photo.jpg'])for(const source of ['https://example.org/original','']){
  await p.setViewportSize({width,height:900});await p.evaluate(({path,source})=>{const viewer=document.getElementById('viewer');if(viewer.open)viewer.close();preview({id:'footer-fixture',version:'1',path,name:'photo.jpg',source,width:800,height:1200,size:1000,tags:[]});},{path,source});
  const result=await p.evaluate(()=>{const folder=document.getElementById('preview-folder').getBoundingClientRect(),sourceEl=document.getElementById('preview-source'),s=sourceEl.getBoundingClientRect(),v=document.getElementById('viewer');return {gap:s.left-folder.right,sameRow:Math.abs(s.top-folder.top)<2,hidden:sourceEl.hidden,overflow:v.scrollWidth>v.clientWidth,inside:folder.left>=v.getBoundingClientRect().left&&folder.right<=v.getBoundingClientRect().right};});
  assert(!result.overflow&&result.inside,JSON.stringify({width,path,result}));
  if(width<=700&&source){assert(result.sameRow,JSON.stringify({width,path,result}));assert(Math.abs(result.gap-8)<1,JSON.stringify(result));}
  assert.equal(result.hidden,!source);
 }
 console.log('PASS compact 8px mobile link spacing, long/root paths, absent sources and desktop overflow checks');
}finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
