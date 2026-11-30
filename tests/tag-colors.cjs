// Disposable test container only. Verifies rendered colors, not just palette constants.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
function luminance(rgb){return rgb.match(/[\d.]+/g).slice(0,3).map(v=>{v=Number(v)/255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;}).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);}
function contrast(a,b){const x=luminance(a),y=luminance(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);}
(async()=>{const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const page=await browser.newPage();await page.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');
 await page.locator('[name=username]').fill('admin');await page.locator('[name=password]').fill('admin');await page.locator('#login-form button').click();await page.locator('#warning-confirm').click();await page.locator('#settings-close').click();
 const original=await page.evaluate(()=>{
  const box=document.createElement('div');box.id='color-fixtures';document.body.append(box);
  const samples=new Map();for(let i=0;i<1000&&samples.size<12;i++){const name='Tag '+i,chip=pill(name);const key=chip.style.getPropertyValue('--tag-bg-light');if(!samples.has(key)){samples.set(key,name);box.append(chip);}}
  const names=[...samples.values()];const row={id:'color-test',name:'test',path:'test',version:'1',width:100,height:100,size:1,tags:names,popular:names.map(tag=>({tag,count:1}))};selectedPhoto=row;showTags(row);box.append(createGalleryCard(row,false));document.getElementById('viewer').showModal();
  return {names,colors:names.map(name=>pill(name).getAttribute('style'))};
 });
 assert.equal(original.names.length,12);
 let minimum=100;
 for(const theme of ['light','dark']){
  await page.evaluate(theme=>document.documentElement.dataset.theme=theme,theme);
  await page.waitForTimeout(250); // Let the existing button color transition finish.
  for(const state of ['normal','hover']){
   if(state==='hover')await page.locator('#common-tags button').first().hover();
   const chips=await page.evaluate(()=>[...document.querySelectorAll('#photo-tags .tag-pill,#common-tags button,#color-fixtures .tag-search')].map(el=>{const s=getComputedStyle(el);return {fg:s.color,bg:s.backgroundColor,opacity:s.opacity,tag:el.textContent.replace('×','')};}));
   assert.equal(chips.length,36);
   for(const chip of chips){const ratio=contrast(chip.fg,chip.bg);minimum=Math.min(minimum,ratio);assert(ratio>=4.5,JSON.stringify({theme,state,chip,ratio}));assert.equal(chip.opacity,'1');}
   for(let i=0;i<12;i++){assert.equal(chips[i].bg,chips[i+12].bg);assert.equal(chips[i].fg,chips[i+24].fg);}
  }
 }
 await page.reload();
 assert.deepEqual(await page.evaluate(names=>names.map(name=>pill(name).getAttribute('style')),original.names),original.colors);
 assert.equal(await page.evaluate(()=>pill('é').getAttribute('style')===pill('e\u0301').getAttribute('style')),true);
 console.log('PASS 12 stable colors across card/detail/popular tags, reload, NFC, themes, hover and disabled; minimum contrast='+minimum.toFixed(2)+':1');
}finally{await browser.close();}})().catch(error=>{console.error(error);process.exitCode=1;});
