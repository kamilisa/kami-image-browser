(()=>{
const dialog=document.createElement('dialog');dialog.className='settings scrape-dialog';dialog.id='scrape-dialog';
dialog.innerHTML='<div class="viewer-head"><h2>刮削图片</h2><button id="scrape-close" aria-label="关闭刮削">✕</button></div><section id="scrape-input-step"><p>将电脑上的图片拖入页面，或使用浏览器扩展右键“保存至掌中世界”，然后在此处理待入库图片。队列保留 7 天，关闭窗口不会丢弃。</p><div id="scrape-pending" class="scrape-pending"></div><button id="scrape-download">刷新待处理图片</button></section><section id="scrape-review-step" hidden><h3>下载查重</h3><p id="scrape-coverage"></p><p>左侧 A 为当前刮削图片，右侧 B 为重复候选。选择保留或丢弃后，点击下方确认；丢弃只清除 A 的本次下载，不删除图库图片。</p><div id="scrape-duplicates"></div><button id="scrape-review-confirm">确认并选择保存目录</button></section><section id="scrape-save-step" hidden><h3>选择保存位置</h3><p>图片将保存到所选目录，并立即加入图库。同名文件会自动编号。</p><section id="scrape-save-shortcuts" aria-label="常用保存路径"></section><div class="scrape-batch-tools"><label><input id="scrape-select-all" type="checkbox">全选</label><span id="scrape-selected-count" role="status"></span></div><div id="scrape-folders"></div><button id="scrape-save">保存</button></section><p id="scrape-progress" role="status" aria-live="polite"></p><ul id="scrape-results"></ul>';
document.body.append(dialog);
const discardButton=document.createElement('button');discardButton.id='scrape-discard';discardButton.className='secondary';discardButton.textContent='丢弃当前待处理图片';dialog.append(discardButton);

let busy=false,pending=[],checks=new Map(),confirmations={};
const destinations=new Map();
const selectedTags=new Map();
const selectedDestinations=new Set();
const el=id=>document.getElementById(id);
function setBusy(value){busy=value;if(!value)window.refreshScrapeBadge?.();for(const id of ['scrape-discard','scrape-close','scrape-download','scrape-save','scrape-review-confirm'])el(id).disabled=value;for(const input of dialog.querySelectorAll('textarea,input,select,.scrape-review-actions button,.scrape-tag-options button,#scrape-save-shortcuts button'))input.disabled=value;updateBatchSelection();}
function result(text){const li=document.createElement('li');li.textContent=text;el('scrape-results').append(li);}
function updateBatchSelection(){
 const total=pending.length,count=pending.filter(row=>selectedDestinations.has(row.token)).length;
 el('scrape-select-all').checked=total>0&&count===total;el('scrape-select-all').indeterminate=count>0&&count<total;el('scrape-select-all').disabled=busy||!total;
 el('scrape-selected-count').textContent=`已勾选 ${count} / ${total} 张（仅用于批量填入目录，保存仍处理全部图片）`;
 for(const button of el('scrape-save-shortcuts').querySelectorAll('button'))button.disabled=busy||!count;
}
el('scrape-select-all').onchange=()=>{
 if(busy)return;for(const row of pending)el('scrape-select-all').checked?selectedDestinations.add(row.token):selectedDestinations.delete(row.token);
 for(const input of el('scrape-folders').querySelectorAll('.scrape-destination-check'))input.checked=selectedDestinations.has(input.dataset.token);
 updateBatchSelection();
};
function renderSaveShortcuts(history,folders){
 const box=el('scrape-save-shortcuts');box.replaceChildren();
 const title=document.createElement('h4');title.textContent='常用保存路径';box.append(title);
 const list=document.createElement('div');list.className='scrape-save-paths';box.append(list);
 const valid=new Set(folders.map(folder=>folder.path));
 for(const item of (history?.items||[]).filter(item=>valid.has(item.path)).slice(0,4)){
  const button=document.createElement('button');button.type='button';button.className='secondary';button.textContent=item.path?'/photos/'+item.path:'/photos（根目录）';button.title=button.textContent;
  button.onclick=()=>{if(busy)return;let count=0;for(const select of el('scrape-folders').querySelectorAll('select')){
   if(!selectedDestinations.has(select.dataset.token))continue;
   if(![...select.options].some(option=>option.value===item.path))continue;
   select.value=item.path;destinations.set(select.dataset.token,item.path);count++;
  }el('scrape-progress').textContent=`已为 ${count} 张勾选图片填入保存目录：${button.textContent}`;};list.append(button);
 }
 if(!list.children.length){const hint=document.createElement('small');hint.textContent=history?'保存图片后，这里会显示经常使用的路径。':'常用保存路径暂时无法读取，仍可逐张选择目录。';list.append(hint);}
}
function renderPending(){const box=el('scrape-pending');box.replaceChildren();for(const row of pending){const card=document.createElement('article');card.className='scrape-pending-card';const image=document.createElement('img');image.src='/api/scrape/'+row.token+'/preview';image.alt=row.name;image.loading='lazy';const label=document.createElement('div');label.textContent=row.name+' · '+row.width+' × '+row.height;card.append(image,label);box.append(card);}}function step(name){for(const key of ['input','review','save'])el(`scrape-${key}-step`).hidden=key!==name;}
async function folders(){
const activeTokens=new Set(pending.map(row=>row.token));
for(const token of selectedDestinations)if(!activeTokens.has(token))selectedDestinations.delete(token);
for(const choices of [destinations,selectedTags])for(const token of choices.keys())if(!activeTokens.has(token))choices.delete(token);
const [data,popular,history]=await Promise.all([api('/api/folders'),api('/api/tags/popular'),api('/api/preferences/save-folders',{signal:AbortSignal.timeout(15000)}).catch(()=>null)]);el('scrape-folders').replaceChildren();
renderSaveShortcuts(history,data.folders);
for(const row of pending){
 const card=document.createElement('article');card.className='scrape-destination';
 const checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.className='scrape-destination-check';checkbox.dataset.token=row.token;checkbox.checked=selectedDestinations.has(row.token);checkbox.disabled=busy;checkbox.setAttribute('aria-label','批量选择 '+row.name);checkbox.onchange=()=>{checkbox.checked?selectedDestinations.add(row.token):selectedDestinations.delete(row.token);updateBatchSelection();};
 const img=document.createElement('img');img.src='/api/scrape/'+row.token+'/preview';img.alt=row.name;
 const controls=document.createElement('div');controls.className='scrape-destination-controls';
 const label=document.createElement('label');const title=document.createElement('span');title.textContent=row.name+' · '+row.width+' × '+row.height;
 const select=document.createElement('select');select.dataset.token=row.token;select.setAttribute('aria-label',row.name+' 保存目录');
 for(const folder of data.folders){const option=document.createElement('option');option.value=folder.path;option.textContent='/photos'+(folder.path?'/'+folder.path:'（根目录）');select.append(option);}
 select.value=destinations.get(row.token)||'';if(select.selectedIndex<0)select.value='';destinations.set(row.token,select.value);select.onchange=()=>destinations.set(row.token,select.value);
 const tags=selectedTags.get(row.token)||new Set();selectedTags.set(row.token,tags);
 const options=document.createElement('div');options.className='scrape-tag-options';options.setAttribute('role','group');options.setAttribute('aria-label',row.name+' 常用标签');
 const heading=document.createElement('span');heading.textContent='常用标签';options.append(heading);
 const values=[...new Set([...popular.items.map(item=>item.tag),...tags])];
 if(!values.length){const empty=document.createElement('small');empty.textContent='暂无常用标签';options.append(empty);}
 for(const tag of values){const button=document.createElement('button');button.type='button';button.className='tag-pill';button.textContent=tag;colorTag(button,tag);button.setAttribute('aria-pressed',String(tags.has(tag)));button.disabled=busy;
  button.onclick=()=>{if(busy)return;if(tags.has(tag))tags.delete(tag);else tags.add(tag);button.setAttribute('aria-pressed',String(tags.has(tag)));};options.append(button);}
 label.append(title,select);controls.append(label,options);card.append(checkbox,img,controls);el('scrape-folders').append(card);
}updateBatchSelection();step('save');}
function matchKey(match){return match.item?`${match.item.id}:${match.item.version}`:`pending:${match.pending_token}`;}
function renderReview(data){
 checks=new Map(data.results.map(r=>[r.token,r]));confirmations={};step('review');
 el('scrape-duplicates').replaceChildren();
 el('scrape-coverage').textContent=data.coverage.complete?`已与图库 ${data.coverage.total} 张图片及本批下载进行比对。`:`图库指纹尚未齐全（${data.coverage.indexed}/${data.coverage.total}），本次仅比对已建立指纹的图片及本批下载；其余由后台补查。`;
 function photo(src,name,caption){
  const card=document.createElement('article');card.className='duplicate-photo';
  const label=document.createElement('strong');label.textContent=caption;
  const image=document.createElement('img');image.src=src;image.alt=name;image.loading='lazy';
  const detail=document.createElement('p');detail.textContent=name;
  card.append(label,image,detail);return card;
 }
 for(const row of pending){
  const check=checks.get(row.token),group=document.createElement('section');
  group.dataset.token=row.token;group.className='scrape-review-group';
  const title=document.createElement('h4');title.textContent=row.name;group.append(title);
  if(check.matches.length){
   group.dataset.choice='';
   const description=document.createElement('p');description.textContent=`发现 ${check.matches.length} 个重复候选${check.limited?'（仅展示部分）':''}`;group.append(description);
   for(const match of check.matches){
    const pair=document.createElement('div');pair.className='duplicate-pair scrape-comparison';
    const own=photo(`/api/scrape/${row.token}/preview`,row.name,'A · 当前刮削图片');
    const candidate=photo(match.item?`/api/image/${match.item.id}/preview?v=${match.item.version}`:`/api/scrape/${match.pending_token}/preview`,match.item?match.item.path:`本批下载 · ${match.name}`,`B · ${match.kind==='exact'?'完全重复':'疑似重复'}`);
    if(match.item){const open=document.createElement('button');open.textContent='查看详情';open.className='secondary';open.onclick=()=>preview(match.item);candidate.append(open);}
    pair.append(own,candidate);group.append(pair);
   }
   const actions=document.createElement('div');actions.className='scrape-review-actions';actions.setAttribute('role','group');actions.setAttribute('aria-label',row.name+' 重复处理');
   const status=document.createElement('p');status.className='scrape-choice-status';status.setAttribute('role','status');status.textContent='请选择如何处理 A 图片';
   for(const [value,label] of [['keep','保留'],['skip','丢弃']]){
    const button=document.createElement('button');button.textContent=label;button.dataset.choice=value;button.setAttribute('aria-pressed','false');button.disabled=busy;
    button.onclick=()=>{if(busy)return;group.dataset.choice=value;for(const item of actions.children)item.setAttribute('aria-pressed',String(item===button));status.textContent=value==='keep'?'已选择保留 A，确认后选择保存目录。':'已选择丢弃 A，确认后移除本次下载。';};
    actions.append(button);
   }
   group.append(actions,status);
  }else{
   const own=photo(`/api/scrape/${row.token}/preview`,row.name,'当前刮削图片');
   const note=document.createElement('p');note.textContent='已比对范围内未发现重复。';group.append(own,note);
  }
  el('scrape-duplicates').append(group);
 }
}
async function review(){const data=await post('/api/scrape/check',{tokens:pending.map(r=>r.token)});if(data.coverage.complete&&data.results.every(r=>!r.matches.length)){checks=new Map(data.results.map(r=>[r.token,r]));confirmations={};await folders();}else renderReview(data);}
el('scrape-button').onclick=()=>{step('input');dialog.showModal();el('scrape-download').click();};
dialog.addEventListener('cancel',event=>{if(busy)event.preventDefault();});
el('scrape-close').onclick=()=>dialog.close();
discardButton.onclick=()=>{if(busy||!pending.length)return;confirmAction('丢弃待处理图片','只移除当前队列中的临时图片，不影响图库。',async()=>{await post('/api/scrape/discard',{tokens:pending.map(row=>row.token)});pending=[];window.refreshScrapeBadge?.();renderPending();step('input');el('scrape-progress').textContent='已丢弃当前待处理图片。';});};
dialog.addEventListener('close',()=>{pending=[];checks.clear();selectedDestinations.clear();});
el('scrape-download').onclick=async()=>{if(busy)return;setBusy(true);el('scrape-results').replaceChildren();try{pending=(await api('/api/scrape/pending')).items;renderPending();if(pending.length){await review();el('scrape-progress').textContent=`待处理 ${pending.length} 张图片`;}else{step('input');el('scrape-progress').textContent='暂无待处理图片，可拖入本地图片或使用浏览器扩展发送。';}}catch(e){el('scrape-progress').textContent=e.message;}finally{setBusy(false);}};
el('scrape-review-confirm').onclick=async()=>{if(busy)return;const skipped=[];for(const group of el('scrape-duplicates').children){const choice=group.dataset.choice;if(choice!==undefined&&!choice){el('scrape-progress').textContent='请为每张重复图片选择保留或丢弃。';return;}if(choice==='skip')skipped.push(group.dataset.token);}setBusy(true);try{if(skipped.length){await post('/api/scrape/discard',{tokens:skipped});pending=pending.filter(r=>!skipped.includes(r.token));}if(!pending.length){step('input');el('scrape-progress').textContent='已跳过全部下载，没有新增图片。';return;}const data=await post('/api/scrape/check',{tokens:pending.map(r=>r.token)});if(data.results.some(r=>r.matches.some(m=>!(checks.get(r.token)?.matches||[]).some(old=>matchKey(old)===matchKey(m))))){renderReview(data);el('scrape-progress').textContent='图库出现新的重复候选，请重新确认。';return;}confirmations=Object.fromEntries(data.results.map(r=>[r.token,r.signature]));await folders();el('scrape-progress').textContent='已确认，请选择保存目录。';}catch(e){el('scrape-progress').textContent=e.message;}finally{setBusy(false);}};
el('scrape-save').onclick=async()=>{if(busy)return;setBusy(true);let saved=0;const failed=[];try{const data={results:[]};const groups=new Map();for(const row of pending){const folder=destinations.get(row.token)||'';if(!groups.has(folder))groups.set(folder,[]);groups.get(folder).push(row.token);}for(const [folder,tokens] of groups){try{const batch=await post('/api/scrape/save-batch',{tokens,folder,confirmations,tags:Object.fromEntries(tokens.map(token=>[token,[...(selectedTags.get(token)||[])]]))});data.results.push(...batch.results);}catch(e){data.results.push(...tokens.map(token=>({token,error:e.message})));}}const outcomes=new Map(data.results.map(result=>[result.token,result]));let needsReview=false;for(const row of pending){const outcome=outcomes.get(row.token);if(outcome?.item){saved++;result(`已入库：${outcome.item.path}`);}else{failed.push(row);needsReview ||=!!outcome?.needs_confirmation;result(`保存失败：${row.name} — ${outcome?.error||'未返回保存结果，请重试'}`);}}pending=failed;if(saved){sort='date';el('sort').value='date';setBrowseMode('normal');}if(needsReview)await review();else await folders();el('scrape-progress').textContent=pending.length?`已保存 ${saved} 张，另有 ${pending.length} 张未保存，请查看提示。`:`已保存 ${saved} 张，全部加入图库。`;}catch(e){el('scrape-progress').textContent=e.message;}finally{setBusy(false);el('scrape-save').disabled=!pending.length;}};
})();
