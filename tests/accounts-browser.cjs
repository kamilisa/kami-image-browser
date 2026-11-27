const {chromium}=require('F:/Docker/Setup/browser-check/node_modules/playwright');
const assert=require('node:assert/strict');
(async()=>{const browser=await chromium.launch({channel:'chrome',headless:true});try{
 const page=await browser.newPage({viewport:{width:1440,height:1000}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 async function login(user,password){await page.locator('[name=username]').fill(user);await page.locator('[name=password]').fill(password);await page.getByRole('button',{name:'登录',exact:true}).click();await page.waitForURL('http://127.0.0.1:16544/');}
 await page.goto('http://127.0.0.1:16544');await page.waitForURL('**/login');await login('admin','admin');
 await page.locator('#default-warning').waitFor({state:'visible'});await page.reload();await page.locator('#default-warning').waitFor({state:'visible'});
 await page.locator('#warning-confirm').click();await page.locator('#settings').waitFor({state:'visible'});
 await page.locator('#scan-mode').selectOption('full');await page.locator('#scan-workers').selectOption('2');await page.getByRole('button',{name:'保存模式'}).click();await page.getByText('扫描模式已保存，下次扫描生效。').waitFor();assert((await page.locator('#cpu-info').textContent()).includes('2 个线程'));await page.locator('#scan-workers').selectOption('auto');await page.getByRole('button',{name:'保存模式'}).click();await page.waitForFunction(()=>document.querySelector('#cpu-info').textContent.includes('CPU'));
 await page.getByRole('button',{name:'添加用户',exact:true}).click();await page.locator('#user-form [name=username]').fill('reader');await page.locator('#user-form [name=password]').fill('readerpass');await page.getByRole('button',{name:'创建普通用户'}).click();await page.getByText('用户已创建。').waitFor();
 await page.locator('#password-form [name=current_password]').fill('admin');await page.locator('#password-form [name=new_password]').fill('adminnewpass');await page.locator('#password-form [name=confirmation]').fill('adminnewpass');await page.getByRole('button',{name:'修改密码',exact:true}).click();await page.getByText('密码已修改，其他登录会话已失效。').waitFor();
 await page.screenshot({path:'F:/Docker/Projects/image-browser/tests/settings.png'});
 await page.getByRole('button',{name:'退出登录'}).click();await page.waitForURL('**/login');await login('reader','readerpass');
 await page.getByRole('button',{name:'打开设置'}).click();assert(await page.locator('#user-management').isHidden());assert(await page.locator('#admin-settings').isHidden());
 await page.locator('#password-form [name=current_password]').fill('readerpass');await page.locator('#password-form [name=new_password]').fill('readernewpass');await page.locator('#password-form [name=confirmation]').fill('readernewpass');await page.getByRole('button',{name:'修改密码',exact:true}).click();await page.getByText('密码已修改，其他登录会话已失效。').waitFor();
 await page.getByRole('button',{name:'关闭设置'}).click();await page.getByRole('button',{name:'扫描图片',exact:true}).click();await page.waitForFunction(()=>document.querySelectorAll('.card').length===12);
 await page.reload();await page.locator('.card').first().waitFor();assert(await page.locator('#default-warning').isHidden());assert.deepEqual(errors,[]);
 console.log('PASS: login, warning on reload, admin settings, add user, both password changes, logout, reader scan and permissions');
 }finally{await browser.close();}})().catch(e=>{console.error(e);process.exit(1)});
