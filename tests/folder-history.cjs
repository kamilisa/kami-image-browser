const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');const assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const p=await b.newPage();let selected;const recorded=[];
 await p.route('**/api/folders',r=>r.fulfill({json:{folders:['','a','a/b','z'].map(path=>({path,count:1}))}}));
 await p.route('**/api/preferences/folders',r=>{if(r.request().method()==='POST')recorded.push(r.request().postDataJSON().entries);return r.fulfill({json:{items:[{path:'a',scope:'recursive',visits:3},{path:'a',scope:'direct',visits:2},{path:'missing',visits:2},{path:'z',visits:1}]}});});
 await p.route('**/api/images/folders?*',r=>{selected=r.request().postDataJSON();return r.fulfill({json:{items:[],total:0,remaining:0}});});
 await p.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');await p.locator('[name=username]').fill('admin');await p.locator('[name=password]').fill('admin');await p.locator('#login-form button').click();await p.locator('#warning-confirm').click();await p.locator('#settings-close').click();await p.locator('#folders-mode').click();
 await p.locator('.frequent-folder-list button').first().waitFor();assert.equal(await p.locator('.frequent-folder-list button').count(),3);
 assert.equal(await p.locator('.frequent-folder-list button').first().innerText(),'a（含子目录）');
 assert.equal(await p.locator('.frequent-folder-list button').nth(1).innerText(),'a（仅本层）');
 for(const width of [1280,360]){await p.setViewportSize({width,height:900});assert.equal(await p.locator('#folder-dialog').evaluate(el=>el.scrollWidth>el.clientWidth),false);assert(await p.locator('#frequent-folders').evaluate(el=>el.getBoundingClientRect().bottom<=document.getElementById('folder-tree').getBoundingClientRect().top));}
 await p.locator('.frequent-folder-list button').first().click();await p.waitForFunction(()=>!loading&&browseMode==='folders');assert.equal(await p.locator('#folder-dialog').isVisible(),false);assert.deepEqual(selected.folders,['a']);assert.equal(selected.exact_folders,false);assert.deepEqual(recorded.at(-1),[{path:'a',scope:'recursive'}]);
 const open=async()=>{await p.locator('#folders-mode').click();await p.locator('.frequent-folder-list button').first().waitFor();};
 const box=path=>p.locator('#folder-tree input[value="'+path+'"]');
 await open();await p.locator('.frequent-folder-list button').nth(1).click();await p.waitForFunction(()=>!loading&&browseMode==='folders');assert.equal(selected.exact_folders,true);assert.deepEqual(selected.folders,['a']);assert.deepEqual(recorded.at(-1),[{path:'a',scope:'direct'}]);
 await open();assert(await box('a').evaluate(el=>el.indeterminate));assert.equal(await box('a/b').isChecked(),false);
 await box('a').click();await box('a/b').uncheck();await p.locator('#folder-confirm').click();await p.waitForTimeout(100);assert.deepEqual(recorded.at(-1),[{path:'a',scope:'direct'}]);assert.deepEqual(selected.folders,['a']);
 await open();await box('a').click();await p.locator('#folder-confirm').click();await p.waitForTimeout(100);assert.deepEqual(recorded.at(-1),[{path:'a',scope:'recursive'}]);
 await open();await box('a/b').uncheck();await box('z').check();const before=recorded.length;await p.locator('#folder-confirm').click();await p.waitForTimeout(100);assert.equal(recorded.length,before);assert.deepEqual(selected.folders.sort(),['a','z']);
 console.log('PASS shortcut scope labels, recursive/direct restoration, parent-only recording, complex selection excluded and mobile layout');
}finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
