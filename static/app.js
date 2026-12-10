const $ = id => document.getElementById(id);
// Tag colors v1: keep palette order and name hashing stable across releases.
const tagColorPaletteV1=Object.freeze([
 ['#e8efff','#24489a','#23365b','#bfd2ff'],
 ['#e3f3ff','#155580','#193b50','#b4e0ff'],
 ['#dff5f7','#155e68','#173e44','#a8e8ee'],
 ['#e1f5ed','#175d45','#1c3c31','#ace5cc'],
 ['#eef5dc','#465d1b','#333e20','#d5e8a7'],
 ['#fff5d6','#755315','#47391b','#ffe1a0'],
 ['#ffecd9','#884515','#4b3020','#ffd0a6'],
 ['#ffe7e4','#91382d','#4b2929','#ffc4ba'],
 ['#fce5ef','#8c335b','#46283b','#ffc1dc'],
 ['#f4e7fc','#713894','#3d2c50','#e4c4ff'],
 ['#ece9ff','#51409b','#312e52','#d1c8ff'],
 ['#e6eef5','#3b536d','#293642','#c2d7ea']
].map(Object.freeze));
const tagColorCache=new Map();
function colorTag(element,name){
 const key=name.trim().normalize('NFC');
 let colors=tagColorCache.get(key);
 if(!colors){let hash=2166136261;for(const character of key){hash=Math.imul(hash^character.codePointAt(0),16777619)>>>0;}colors=tagColorPaletteV1[hash%tagColorPaletteV1.length];tagColorCache.set(key,colors);}
 for(const [index,property] of ['--tag-bg-light','--tag-fg-light','--tag-bg-dark','--tag-fg-dark'].entries())element.style.setProperty(property,colors[index]);
}
let offset=0, query='', loading=false, generation=0, timer, wasRunning=false, browseMode='random', sort='date', randomIds=new Set();
let account;
const cardCaptions=new Map();
let listController=null,pollBusy=false;
async function refreshTitle(){const site=await api('/api/site');document.title=site.title+' · 图片浏览';const brand=document.querySelector('.brand');brand.firstChild.textContent='◈ '+site.title+' ';const motto=brand.querySelector('span');motto.textContent=site.motto;motto.hidden=!site.motto;if(document.activeElement!==$('site-title'))$('site-title').value=site.title;if(document.activeElement!==$('site-motto'))$('site-motto').value=site.motto;}
let selectedFolders=[],excludedFolders=[],folderSelectionExact=false;
function isRandomBrowse(){return browseMode==='random'||(browseMode==='folders'&&sort==='random');}
const searchType=document.createElement('select');searchType.id='search-type';searchType.setAttribute('aria-label','搜索类型');searchType.innerHTML='<option value="tags">标签</option><option value="name">文件名</option>';$('search').before(searchType);searchType.onchange=()=>{clearTimeout(debounce);query=$('search').value;$('search').placeholder=searchType.value==='tags'?'标签用逗号分隔，同时匹配…':'搜索文件名或文件夹…';load(true);};
let selectedPhoto;
const tagPanel=document.createElement('section');tagPanel.id='tag-panel';tagPanel.innerHTML='<div id="photo-tags" class="tag-list"></div><form id="tag-form"><label class="sr-only" for="tag-input">添加标签</label><input id="tag-input" maxlength="40" placeholder="添加标签，按 Enter 确认" required><button>＋ 添加</button></form><p id="tag-message" role="status"></p>';$('viewer').querySelector('.viewer-foot').after(tagPanel);
const tagEditor=document.createElement('div');tagEditor.id='tag-editor';$('tag-form').before(tagEditor);tagEditor.append($('tag-form'));
const commonTags=document.createElement('div');commonTags.id='common-tags';commonTags.setAttribute('aria-label','常用标签');tagEditor.append(commonTags);
function renderPopularTags(row,values=row.popular||[]){row.popular=values;commonTags.replaceChildren();const label=document.createElement('span');label.textContent='常用标签';commonTags.append(label);if(!values.length){const empty=document.createElement('small');empty.textContent='暂无标签';commonTags.append(empty);}for(const item of values){const button=document.createElement('button');button.type='button';button.className='tag-pill';button.textContent=item.tag;colorTag(button,item.tag);button.dataset.added=String((row.tags||[]).includes(item.tag));button.title=item.count+' 张图片使用';button.disabled=tagBusy||(row.tags||[]).includes(item.tag);button.onclick=()=>editTag(row,item.tag,'add',false);commonTags.append(button);}}
function pill(text){const chip=document.createElement('span');chip.className='tag-pill';chip.textContent=text;colorTag(chip,text);return chip;}
function renderCardTags(cap,row){cap.replaceChildren();if(row.tags?.length){cap.classList.add('tag-list');for(const tag of row.tags){const chip=document.createElement('button');chip.type='button';chip.className='tag-pill tag-search';chip.textContent=tag;colorTag(chip,tag);chip.setAttribute('aria-label','搜索标签 '+tag);chip.onclick=event=>{event.stopPropagation();searchType.value='tags';$('search').placeholder='标签用逗号分隔，同时匹配…';setBrowseMode('normal',tag);window.scrollTo({top:0,behavior:'smooth'});};cap.append(chip);}}else{cap.classList.remove('tag-list');const detail=document.createElement('small');detail.textContent=`${row.width} × ${row.height}`;cap.append(detail);}}
function syncCardTags(row){const caption=cardCaptions.get(row.id);if(caption)renderCardTags(caption,row);window.virtualGallery?.update(row);}
let tagReadGeneration=0;
function showTags(row){if(selectedPhoto!==row)return;renderPopularTags(row);$('photo-tags').replaceChildren();for(const tag of row.tags||[]){const chip=pill(tag);const remove=document.createElement('button');remove.type='button';remove.textContent='×';remove.setAttribute('aria-label','移除标签 '+tag);remove.onclick=()=>editTag(row,tag,'remove');chip.append(remove);$('photo-tags').append(chip);}syncCardTags(row);}
async function openTags(row){const ticket=++tagReadGeneration;$('tag-input').value='';$('tag-message').textContent='';showTags(row);try{const result=await api(`/api/image/${row.id}/tags`);if(selectedPhoto!==row||ticket!==tagReadGeneration)return;row.tags=result.tags;row.popular=result.popular||[];showTags(row);}catch(e){if(selectedPhoto===row&&ticket===tagReadGeneration)$('tag-message').textContent=e.message;}}
let tagBusy=false;
async function editTag(row,tag,action,clearInput=true){if(tagBusy)return;tagBusy=true;if(selectedPhoto===row)renderPopularTags(row);tagReadGeneration++;const catalogGeneration=generation,inputAtSubmit=$('tag-input').value;$('tag-form').querySelector('button').disabled=true;try{const result=await post(`/api/image/${row.id}/tags`,{tag,action});row.tags=result.tags;row.popular=result.popular||[];if(catalogGeneration===generation)syncCardTags(row);if(selectedPhoto===row){$('tag-message').textContent='已保存';if(clearInput&&action==='add'&&$('tag-input').value===inputAtSubmit)$('tag-input').value='';showTags(row);}}catch(e){if(selectedPhoto===row)$('tag-message').textContent=e.message;}finally{tagBusy=false;$('tag-form').querySelector('button').disabled=false;if(selectedPhoto)renderPopularTags(selectedPhoto);}}
$('tag-form').onsubmit=event=>{event.preventDefault();if(selectedPhoto)editTag(selectedPhoto,$('tag-input').value,'add');};
const folderLink=document.createElement('span');folderLink.id='preview-folder';folderLink.setAttribute('role','navigation');folderLink.setAttribute('aria-label','图片所在目录');$('details').after(folderLink);
async function browsePreviewFolder(folder){if(!selectedPhoto)return;try{await leaveFullscreen();}catch(e){fullscreenStyle(false);}clearTimeout(debounce);query='';$('search').value='';selectedFolders=[folder];excludedFolders=[];folderSelectionExact=false;window.recordFolderVisits?.([folder]);$('viewer').close();setBrowseMode('folders');window.scrollTo({top:0,behavior:'instant'});}
function renderPreviewFolder(folder){
 folderLink.replaceChildren();folderLink.title=folder?'/'+folder:'/photos（根目录）';
 function separator(){const span=document.createElement('span');span.className='folder-separator';span.textContent='/';folderLink.append(span);}
 function segment(name,path){const link=document.createElement('a');link.href='#gallery';link.textContent=name;link.title='按目录浏览：'+(path||'/photos')+'（包含子目录）';link.setAttribute('aria-label',link.title);link.onclick=event=>{event.preventDefault();browsePreviewFolder(path);};folderLink.append(link);}
 separator();
 if(!folder)segment('photos（根目录）','');
 else{const parts=folder.split('/');parts.forEach((part,index)=>{if(index)separator();segment(part,parts.slice(0,index+1).join('/'));});}
 folderLink.scrollLeft=0;
}
let pendingAction=null;
async function api(url, options={},redirectUnauthorized=true){options.headers={...options.headers,...(account?{'X-CSRF-Token':account.csrf}:{})};const response=await fetch(url,options);if(response.status===401&&redirectUnauthorized){location.replace('/login');throw new Error('请重新登录');}if(!response.ok){const data=await response.json().catch(()=>({}));const error=new Error(data.error||`请求失败 (${response.status})`);error.status=response.status;throw error;}return response.json();}
function message(text){$('status').textContent=text;}
function preview(row){selectedPhoto=row;openTags(row);const folder=row.path.includes('/')?row.path.slice(0,row.path.lastIndexOf('/')):'';renderPreviewFolder(folder);let sourceLink=document.getElementById('preview-source');if(!sourceLink){sourceLink=document.createElement('a');sourceLink.id='preview-source';sourceLink.target='_blank';sourceLink.rel='noopener noreferrer';folderLink.after(sourceLink);}sourceLink.hidden=!row.source;if(row.source){sourceLink.textContent='来源';sourceLink.href=row.source;sourceLink.title=row.source;}$('delete-photo').hidden=!account?.admin;$('preview-message').textContent='';$('title').textContent=row.path;$('details').textContent=`${row.width} × ${row.height} · ${(row.size/1024/1024).toFixed(2)} MB`;$('large').src=`/api/image/${row.id}/preview?v=${row.version}`;$('large').alt=row.name;$('original').href=`/api/image/${row.id}/original`;$('viewer').showModal();}
function createGalleryCard(row,loadImage=true){const card=document.createElement('article');card.className='card';const previewButton=document.createElement('button');previewButton.className='card-preview';previewButton.type='button';previewButton.setAttribute('aria-label',`预览 ${row.name}`);const img=document.createElement('img');if(loadImage)img.src=`/api/image/${row.id}/thumb?v=${row.version}`;img.alt=row.name;img.loading='lazy';img.decoding='async';img.width=row.width;img.height=row.height;img.style.aspectRatio=`${row.width} / ${row.height}`;img.onerror=()=>{img.alt='图片无法读取，请重新扫描';};const cap=document.createElement('div');cap.className='caption';renderCardTags(cap,row);card.dataset.imageId=row.id;previewButton.append(img);previewButton.onclick=()=>preview(row);card.append(previewButton,cap);return card;}
let galleryRevision=null,galleryNeedsReload=false;
function validateGalleryPage(data,random){
  if(!data||!Array.isArray(data.items)||data.items.length>100||!Number.isSafeInteger(data.total)||data.total<0||data.items.length>data.total||
     (data.revision!==undefined&&(typeof data.revision!=='string'||!data.revision))||
     (random&&(!Number.isSafeInteger(data.remaining)||data.remaining<0||data.remaining>data.total)))throw new Error('无效图库响应');
  for(const row of data.items){
    if(!row||typeof row.id!=='string'||!row.id||typeof row.name!=='string'||typeof row.path!=='string'||
       !Number.isFinite(row.width)||row.width<=0||!Number.isFinite(row.height)||row.height<=0||
       !Number.isFinite(row.size)||row.size<0||typeof row.version!=='string'||
       (row.tags!==undefined&&(!Array.isArray(row.tags)||row.tags.some(tag=>typeof tag!=='string'))))throw new Error('无效图片记录');
  }
}
async function load(reset=false,automatic=false){
  if(!window.virtualGallery)await new Promise(resolve=>window.addEventListener('gallery-layout-ready',resolve,{once:true}));
  if(!automatic&&galleryNeedsReload)reset=true;
  if(reset){listController?.abort();generation++;offset=0;loading=false;galleryRevision=null;galleryNeedsReload=false;randomIds.clear();cardCaptions.clear();window.virtualGallery.reset();$('more').hidden=false;}
  if(loading)return;if(!automatic)window.galleryAutoLoad?.resume();loading=true;let progressed=false,timedOut=false;const ticket=generation;listController=new AbortController();const requestController=listController,signal=requestController.signal;const requestTimeout=setTimeout(()=>{timedOut=true;requestController.abort();},30000);$('more').disabled=true;
  try{const args=`offset=${offset}&limit=50&q=${encodeURIComponent(query)}&sort=${sort}&search_type=${searchType.value}`;const data=browseMode==='random'?await post(`/api/images/random?${args}`,{exclude:[...randomIds]},{signal}):browseMode==='folders'?await post(`/api/images/folders?${args}`,{folders:selectedFolders,excluded_folders:excludedFolders,exact_folders:folderSelectionExact,exclude:[...randomIds]},{signal}):await api(`/api/images?${args}`,{signal});if(ticket!==generation)return;
    if(signal.aborted)return;
    validateGalleryPage(data,isRandomBrowse());
    if(!isRandomBrowse()&&offset>0&&galleryRevision&&data.revision&&galleryRevision!==data.revision){
      galleryNeedsReload=true;message('图库已发生变化，已暂停续页；请点击“加载更多”重新载入，避免漏图。');return;
    }
    galleryRevision=data.revision||null;
    $('count').textContent=data.total;
    progressed=window.virtualGallery.append(data.items)>0;
    offset+=data.items.length;if(isRandomBrowse())data.items.forEach(row=>randomIds.add(row.id));$('more').hidden=isRandomBrowse()?data.remaining===0:offset>=data.total;$('empty').hidden=data.total!==0;
    if(!progressed&&!$('more').hidden)message('本轮未加载到新图片，已暂停自动加载；可点击“加载更多”重试。');
  }catch(error){if(ticket===generation&&(timedOut||error.name!=='AbortError'))message(timedOut?'图片列表请求超时，已暂停自动加载，请点击“加载更多”重试。':'图片列表加载失败，已暂停自动加载，请点击“加载更多”重试。');}finally{clearTimeout(requestTimeout);if(ticket===generation){loading=false;$('more').disabled=false;window.galleryAutoLoad?.completed(progressed);}}
}
async function poll(){
  clearTimeout(timer);
  if(document.hidden||pollBusy)return;
  pollBusy=true;
  try{const state=await api('/api/status');$('scan').disabled=state.running;$('scan').textContent=state.running?'正在扫描…':'扫描图片';
    if(state.running){message(`正在扫描：已发现 ${state.found} 张 · 复用 ${state.reused} · 新增 ${state.added} · 更新 ${state.updated}…`);wasRunning=true;}
    else {message(state.error || (state.scanned?`共 ${state.total} 张图片 · 耗时 ${state.elapsed_seconds ?? 0} 秒 · 本次新增 ${state.added} · 更新 ${state.updated} · 复用 ${state.reused} · 移出索引 ${state.removed}${state.skipped?` · 跳过 ${state.skipped} 项无法读取的文件或目录`:''}`:'尚未扫描。点击“扫描图片”开始。'));if(wasRunning){wasRunning=false;await load(true);}}
    if(!document.hidden)timer=setTimeout(poll,state.running?800:15000);
  }catch(error){message('连接中断，正在尝试重新连接…');if(!document.hidden)timer=setTimeout(poll,3000);}finally{pollBusy=false;}
}
document.addEventListener('visibilitychange',()=>{clearTimeout(timer);if(!document.hidden)poll();});
$('scan').onclick=async()=>{$('scan').disabled=true;try{await api('/api/scan',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});wasRunning=true;await poll();}catch(error){message('无法开始扫描，请稍后重试。');$('scan').disabled=false;}};
let debounce;$('search').oninput=()=>{clearTimeout(debounce);debounce=setTimeout(()=>{query=$('search').value;load(true);},250);};
$('more').onclick=()=>load();$('close').onclick=()=>$('viewer').close();$('viewer').addEventListener('click',event=>{if(event.target===$('viewer'))$('viewer').close();});$('viewer').addEventListener('close',()=>{$('large').removeAttribute('src');});
const post=(url,data,options={})=>api(url,{...options,method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
function confirmAction(title,text,action){$('confirm-title').textContent=title;$('confirm-text').textContent=text;$('confirm-error').textContent='';pendingAction=action;$('confirm-delete').showModal();}
$('confirm-cancel').onclick=()=>$('confirm-delete').close();
$('confirm-yes').onclick=async()=>{const button=$('confirm-yes');button.disabled=true;try{await pendingAction();$('confirm-delete').close();}catch(error){$('confirm-error').textContent=error.message;}finally{button.disabled=false;}};
$('delete-photo').onclick=async()=>{const row=selectedPhoto;if(!row)return;await leaveFullscreen();confirmAction('移入回收站',`将“${row.name}”移入图片目录内的回收站？可以恢复。`,async()=>{await post(`/api/image/${row.id}/trash`,{});$('viewer').close();await load(true);});};
const trashButton=document.createElement('button');trashButton.textContent='回收站';trashButton.id='trash-button';trashButton.type='button';$('user-management').append(trashButton);
async function loadTrash(){const data=await api('/api/trash');$('trash-items').replaceChildren();$('trash-message').textContent=`${data.items.length} 张图片`;for(const row of data.items){const card=document.createElement('article');card.className='trash-card';const img=document.createElement('img');img.src=`/api/trash/${row.trash_id}/preview`;img.alt=row.name;img.loading='lazy';const label=document.createElement('p');label.textContent=row.path;const restore=document.createElement('button');restore.textContent='恢复';restore.onclick=async()=>{restore.disabled=true;try{await post(`/api/trash/${row.trash_id}/restore`,{});await loadTrash();$('trash-message').textContent='已恢复，请重新扫描图库。';}catch(e){$('trash-message').textContent=e.message;}finally{restore.disabled=false;}};const purge=document.createElement('button');purge.className='danger';purge.textContent='永久删除';purge.onclick=async()=>{purge.disabled=true;restore.disabled=true;try{await post(`/api/trash/${row.trash_id}/purge`,{confirm:row.trash_id});await loadTrash();}catch(e){$('trash-message').textContent=e.message;}finally{purge.disabled=false;restore.disabled=false;}};card.append(img,label,restore,purge);$('trash-items').append(card);}}
trashButton.onclick=async()=>{try{await loadTrash();$('trash-view').showModal();}catch(e){$('settings-message').textContent=e.message;}};
$('trash-close').onclick=()=>$('trash-view').close();
function fullscreenStyle(enabled){$('viewer').classList.toggle('immersive',enabled);$('fullscreen').textContent=enabled?'⛶ 退出全屏':'⛶ 全屏';$('fullscreen').setAttribute('aria-label',enabled?'退出全屏':'全屏预览');window.galleryZoom?.(enabled,selectedPhoto);}
async function leaveFullscreen(){if(document.fullscreenElement)await document.exitFullscreen();fullscreenStyle(false);}
$('fullscreen').onclick=async()=>{
 if($('viewer').classList.contains('immersive')){await leaveFullscreen();return;}
 fullscreenStyle(true);
 try{
  // Dialog elements cannot request native fullscreen; use the document root
  // while the modal viewer stays above the page in the browser's top layer.
  if(!document.documentElement.requestFullscreen)throw new Error('Fullscreen unavailable');
  await document.documentElement.requestFullscreen({navigationUI:'hide'});
 }catch(e){if($('viewer').open&&$('viewer').classList.contains('immersive'))$('preview-message').textContent='浏览器未允许原生全屏，已使用页面内全屏；电脑端可按 F11 隐藏浏览器工具栏。';}
};
$('large').addEventListener('click',event=>{if(!$('viewer').classList.contains('immersive')){event.stopPropagation();$('fullscreen').click();}});
document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement)fullscreenStyle(false);});
$('viewer').addEventListener('cancel',event=>{if($('viewer').classList.contains('immersive')){event.preventDefault();leaveFullscreen();}});
$('viewer').addEventListener('close',()=>{leaveFullscreen();selectedPhoto=null;});
function setBrowseMode(mode,search=''){clearTimeout(debounce);query=search;document.getElementById('search').value=search;browseMode=mode;$('folder-random-option').hidden=mode!=='folders';$('folder-random-option').disabled=mode!=='folders';if(mode!=='folders'&&sort==='random'){sort='date';$('sort').value=sort;}for(const key of ['normal','random','folders']){const button=$(key+'-mode');button.classList.toggle('active',mode===key);button.setAttribute('aria-pressed',mode===key);}$('sort').hidden=mode==='random';$('folder-summary').hidden=mode!=='folders';$('folder-summary').textContent=selectedFolders.map(f=>f||'/photos（全部）').join('、')+(excludedFolders.length?' · 排除：'+excludedFolders.map(f=>f||'/photos').join('、'):'');load(true);}
const folderButton=document.createElement('button');folderButton.id='folders-mode';folderButton.className='mode';folderButton.type='button';folderButton.textContent='按目录';$('random-mode').after(folderButton);
const folderSummary=document.createElement('p');folderSummary.id='folder-summary';folderSummary.hidden=true;$('status').before(folderSummary);
$('normal-mode').onclick=()=>setBrowseMode('normal');$('random-mode').onclick=()=>setBrowseMode('random');$('sort').onchange=()=>{sort=$('sort').value;load(true);};
async function refreshAccount(){account=await api('/api/me');$('account-label').textContent=`${account.username} · ${account.admin?'管理员':'普通用户（增量扫描）'}`;$('admin-settings').hidden=!account.admin;$('user-management').hidden=!account.admin;$('scan-mode').value=account.scan_mode;$('scan-workers').value=account.scan_workers;$('cpu-info').textContent=`检测到可用 CPU 额度：${account.cpu_capacity}；下次扫描使用 ${account.effective_workers} 个线程。`;}
async function listUsers(){const data=await api('/api/users');$('users').replaceChildren();for(const user of data.users){const li=document.createElement('li');li.textContent=`${user.username} · ${user.admin?'管理员':'普通用户'}`;$('users').append(li);}}
$('settings-button').onclick=async()=>{try{await refreshAccount();if(account.admin)await listUsers();$('settings-message').textContent='';window.settingsTabs.open();$('settings').showModal();}catch(e){message(e.message);}};
$('settings-close').onclick=()=>$('settings').close();
$('settings').addEventListener('close',()=>{$('password-form').reset();$('user-form').reset();$('user-form').hidden=true;});
function handleForm(id,action){$(id).onsubmit=async event=>{event.preventDefault();const form=event.currentTarget;const button=form.querySelector('button');button.disabled=true;try{await action(Object.fromEntries(new FormData(form)));}catch(error){$('settings-message').textContent=error.message;}finally{button.disabled=false;}};}
handleForm('mode-form',async data=>{await post('/api/settings',data);await refreshAccount();$('settings-message').textContent='扫描模式已保存，下次扫描生效。';});
handleForm('password-form',async data=>{if(data.new_password!==data.confirmation)throw new Error('两次输入的新密码不一致');await post('/api/password',data);$('password-form').reset();await refreshAccount();$('settings-message').textContent='密码已修改，其他登录会话已失效。';});
$('add-user').onclick=()=>{$('user-form').hidden=!$('user-form').hidden;};
handleForm('user-form',async data=>{await post('/api/users',data);$('user-form').reset();$('user-form').hidden=true;await listUsers();$('settings-message').textContent='用户已创建。';});
$('logout').onclick=async()=>{try{await post('/api/logout',{});location.replace('/login');}catch(e){$('settings-message').textContent=e.message;}};
$('warning-confirm').onclick=()=>{$('default-warning').close();if(account.admin)$('settings-button').click();};
const titleForm=document.createElement('form');titleForm.id='title-form';titleForm.innerHTML='<h3>网站外观</h3><label>网站标题<input id="site-title" name="title" required maxlength="60"></label><label>格言（留空隐藏）<input id="site-motto" name="motto" maxlength="160"></label><button>保存标题与格言</button>';$('admin-settings').prepend(titleForm);
handleForm('title-form',async data=>{await post('/api/site',data);await refreshTitle();$('settings-message').textContent='网站标题与格言已保存。';});
async function boot(){try{await refreshAccount();await refreshTitle();await load(true);poll();if(account.default_password){$('warning-note').textContent=account.admin?'请在设置中修改你的密码。':'请提醒管理员登录后修改默认密码。';$('default-warning').showModal();}}catch(error){message(error.message);}}
boot();
