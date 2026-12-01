const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});try{
 const p=await b.newPage();let submitted;
 await p.route('**/api/folders',r=>r.fulfill({json:{folders:['','a','a/b','a/b/c','a/d','z'].map(path=>({path,count:1}))}}));
 await p.route('**/api/images/folders?*',r=>{submitted=r.request().postDataJSON();return r.fulfill({json:{items:[],total:0,remaining:0}});});
 await p.goto(process.env.GALLERY_TEST_URL||'http://127.0.0.1:16544');await p.locator('[name=username]').fill('admin');await p.locator('[name=password]').fill('admin');await p.locator('#login-form button').click();await p.locator('#warning-confirm').click();await p.locator('#settings-close').click();
 const box=path=>p.locator('#folder-tree input[value="'+path+'"]');
 await p.locator('#folders-mode').click();await box('a').check();for(const path of ['a','a/b','a/b/c','a/d'])assert(await box(path).isChecked());assert.equal(await box('').evaluate(e=>e.indeterminate),true);
 await box('a/b').uncheck();for(const path of ['a/b','a/b/c'])assert.equal(await box(path).isChecked(),false);assert.equal(await box('a').evaluate(e=>e.indeterminate),true);assert(await box('a/d').isChecked());
 await p.locator('#folder-confirm').click();await p.waitForTimeout(100);assert.equal(submitted.exact_folders,true);assert.deepEqual(submitted.folders.sort(),['a','a/d']);assert.deepEqual(submitted.excluded_folders,[]);
 await p.locator('#folders-mode').click();await box('a').waitFor();assert.equal(await box('a').evaluate(e=>e.indeterminate),true);assert.equal(await box('a/b').isChecked(),false);
 await box('a').click();assert(await box('a/b/c').isChecked());await box('a').click();assert.equal(await box('a/d').isChecked(),false);await p.locator('#folder-confirm').click();assert(await p.locator('#folder-dialog').isVisible());
 await box('').check();assert.equal(await p.locator('#folder-tree input:checked').count(),6);await box('').uncheck();assert.equal(await p.locator('#folder-tree input:checked').count(),0);
 await box('a/b/c').check();await box('a/d').check();assert(await box('a').isChecked());
 await box('a/b').uncheck();await box('a/d').uncheck();assert.equal(await box('a').isChecked(),false);assert.equal(await box('a').evaluate(e=>e.indeterminate),true);
 await p.locator('#folder-cancel').click();assert.deepEqual(await p.evaluate(()=>selectedFolders.sort()),['a','a/d']);
 await p.setViewportSize({width:360,height:800});await p.locator('#folders-mode').click();await box('a').waitFor();assert.equal(await p.locator('#folder-dialog').evaluate(e=>e.scrollWidth>e.clientWidth),false);
 await box('').click();await box('').click(); // Clear all explicitly through root.
 await box('a/b').check();await box('a/b/c').uncheck();
 assert.equal(await box('a/b').evaluate(e=>e.indeterminate),true);assert.equal(await box('a/b/c').isChecked(),false);
 await p.locator('#folder-confirm').click();await p.waitForTimeout(100);assert.deepEqual(submitted.folders,['a/b']);
 await p.locator('#folders-mode').click();await box('a/b').waitFor();assert.equal(await box('a/b').evaluate(e=>e.indeterminate),true);assert.equal(await box('a/b/c').isChecked(),false);
 await box('a/b').click();assert(await box('a/b/c').isChecked());await box('a/b').click();assert.equal(await box('a/b').evaluate(e=>e.indeterminate),false);assert.equal(await box('a/b/c').isChecked(),false);
 console.log('PASS parent cascade, automatic mixed state, exact payload, reopening, root clear, cancel and mobile');
}finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
