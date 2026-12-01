const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');const assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const p=await b.newPage(),errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.addInitScript(()=>{const timeout=AbortSignal.timeout.bind(AbortSignal);AbortSignal.timeout=ms=>timeout(ms===15000?250:ms);});
 let rows=['','a','a/b','z'].map(path=>({path,count:0})),delay=0,requests=0;
 await p.route('**/api/folders',async r=>{requests++;const snapshot=rows,wait=delay;await new Promise(resolve=>setTimeout(resolve,wait));try{await r.fulfill({json:{folders:snapshot}});}catch{}});
 await p.route('**/api/preferences/folders',r=>r.fulfill({json:{items:[]}}));
 await p.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');await p.locator('[name=username]').fill('admin');await p.locator('[name=password]').fill('admin');await p.locator('#login-form button').click();await p.locator('#warning-confirm').click();await p.locator('#settings-close').click();
 const open=async()=>{await p.locator('#folders-mode').click();await p.waitForFunction(()=>!document.getElementById('folder-confirm').disabled);};
 // Rapid close/reopen: the older response must not overwrite the new tree.
 delay=180;await p.locator('#folders-mode').click();await p.waitForTimeout(30);await p.locator('#folder-cancel').click();rows=[{path:'',count:0},{path:'new',count:0}];delay=0;await open();await p.waitForTimeout(200);assert.equal(await p.locator('#folder-tree input[value=new]').count(),1);assert.equal(await p.locator('#folder-tree input[value=a]').count(),0);await p.locator('#folder-cancel').click();
 // Missing parent/duplicate rows are rejected before any selection can be confirmed.
 for(const invalid of [[{path:'',count:0},{path:'a/b',count:0}],[{path:'',count:0},{path:'',count:0}],[{path:'',count:0},{path:'../bad',count:1}]]){
  rows=invalid;await p.locator('#folders-mode').click();await p.waitForTimeout(100);assert(await p.locator('#folder-confirm').isDisabled());assert.equal(await p.locator('#folder-tree input').count(),0);await p.locator('#folder-cancel').click();
 }
 // Timeout must fail closed and a later retry must work.
 rows=[{path:'',count:0}];delay=600;await p.locator('#folders-mode').click();await p.waitForTimeout(350);assert(await p.locator('#folder-confirm').isDisabled());assert.match(await p.locator('#folder-error').innerText(),/超时/);await p.locator('#folder-cancel').click();delay=0;
 // Wide tree and shuffled rows; full selection should remain consistent.
 rows=[{path:'',count:0},...Array.from({length:1500},(_,i)=>({path:'dir'+i,count:0}))].reverse();await open();assert.equal(await p.locator('#folder-tree input').count(),1501);
 const elapsed=await p.evaluate(()=>{const start=performance.now();const input=document.querySelector('#folder-tree input[value=""]');input.click();return performance.now()-start;});assert.equal(await p.locator('#folder-tree input:checked').count(),1501);assert(elapsed<3000,'selection took '+elapsed+'ms');
 await p.locator('#folder-tree input[value="dir0"]').uncheck();assert.equal(await p.locator('#folder-tree input[value=""]').evaluate(e=>e.indeterminate),true);
 await p.locator('#folder-cancel').click();assert.deepEqual(errors,[]);console.log('PASS stale requests, invalid hierarchy, timeout recovery, shuffled 1501-node tree; select '+Math.round(elapsed)+'ms');
}finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
