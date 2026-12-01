(()=>{
let draft=new Set(),nodes=new Map(),generation=0;const collapsed=new Set();
const shortcuts=document.createElement('section');shortcuts.id='frequent-folders';shortcuts.setAttribute('aria-label','常用目录');$('folder-tree').before(shortcuts);
function record(paths,scope='recursive'){if(!paths.length)return;post('/api/preferences/folders',{entries:paths.slice(0,256).map(path=>({path,scope}))}).catch(()=>{});}
window.recordFolderVisits=record;
function renderShortcuts(items){
 shortcuts.replaceChildren();const title=document.createElement('h3');title.textContent='常用目录';shortcuts.append(title);
 const list=document.createElement('div');list.className='frequent-folder-list';shortcuts.append(list);
 for(const item of items.filter(item=>nodes.has(item.path)).slice(0,4)){
  const scope=item.scope==='direct'?'direct':'recursive';
  const button=document.createElement('button');button.type='button';button.className='secondary';button.title=button.textContent=(item.path||'/photos')+(scope==='direct'?'（仅本层）':'（含子目录）');
  button.onclick=()=>{selectedFolders=[item.path];excludedFolders=[];folderSelectionExact=scope==='direct';record([item.path],scope);$('folder-dialog').close();setBrowseMode('folders');window.scrollTo({top:0,behavior:'instant'});};list.append(button);
 }
 if(!list.children.length){const empty=document.createElement('small');empty.textContent='访问目录后，会在这里显示常用入口。';list.append(empty);}
}
const inside=(path,parent)=>parent===''||path===parent||path.startsWith(parent+'/');
function descendants(path){const result=[],stack=[nodes.get(path)];while(stack.length){const node=stack.pop();if(!node)continue;result.push(node.path);stack.push(...node.children);}return result;}
function updateParents(path){
 sync();
 while(path){path=path.includes('/')?path.slice(0,path.lastIndexOf('/')):'';const node=nodes.get(path);if(!node)break;
  if(node.children.every(child=>child.selected===child.total))draft.add(path);
  node.selected=(draft.has(path)?1:0)+node.children.reduce((sum,child)=>sum+child.selected,0);
  // Clearing descendants must not clear a previously selected parent's own
  // images, even when it has only one child. Its aggregate state is mixed.
 }
}
function sync(){
 const ordered=[...nodes.values()].sort((a,b)=>b.path.split('/').length-a.path.split('/').length||b.path.length-a.path.length);
 for(const node of ordered){node.total=1+node.children.reduce((sum,child)=>sum+child.total,0);node.selected=(draft.has(node.path)?1:0)+node.children.reduce((sum,child)=>sum+child.selected,0);node.input.checked=node.selected===node.total;node.input.indeterminate=node.selected>0&&node.selected<node.total;node.input.setAttribute('aria-label',(node.path||'/photos')+'：'+(node.input.indeterminate?'部分选中':node.input.checked?'已选':'未选'));}
}
function recordSelection(){
 // A shortcut must reproduce the whole selection, never silently broaden it.
 for(const path of draft){const node=nodes.get(path);if(node.input.checked&&node.total===draft.size){record([path]);return;}}
 if(draft.size===1)record([...draft],'direct');
}
folderButton.onclick=async()=>{
 const ticket=++generation,dialog=$('folder-dialog');dialog.showModal();shortcuts.replaceChildren();$('folder-tree').replaceChildren();$('folder-error').textContent='正在读取目录…';$('folder-confirm').disabled=true;
 try{
  const data=await api('/api/folders',{signal:AbortSignal.timeout(15000)});if(!dialog.open||ticket!==generation)return;
  if(!data||!Array.isArray(data.folders)||!data.folders.some(row=>row?.path===''))throw new Error('目录列表无效，请关闭后重试。');
  const paths=new Set();
  for(const row of data.folders){if(!row||typeof row.path!=='string'||paths.has(row.path)||!Number.isSafeInteger(row.count)||row.count<0||(row.path&&row.path.split('/').some(part=>!part||part==='.'||part==='..'||part.startsWith('@')||part==='.gallery-trash'))||row.path.includes('\\'))throw new Error('目录列表无效，请关闭后重试。');paths.add(row.path);}
  for(const path of paths){const parent=path.includes('/')?path.slice(0,path.lastIndexOf('/')):'';if(path&&!paths.has(parent))throw new Error('目录层级不完整，请关闭后重试。');}
  nodes=new Map(data.folders.map(row=>[row.path,{...row,children:[]}]));
  draft=new Set([...nodes.keys()].filter(path=>(folderSelectionExact?selectedFolders.includes(path):selectedFolders.some(parent=>inside(path,parent)))&&!excludedFolders.some(parent=>inside(path,parent))));
  for(const node of nodes.values())if(node.path){const parent=node.path.includes('/')?node.path.slice(0,node.path.lastIndexOf('/')):'';nodes.get(parent)?.children.push(node);}
  function render(node){
   const container=document.createElement('div');container.className='directory-node';
   const line=document.createElement('div');line.className='directory-line';
   const expand=document.createElement('button');expand.type='button';expand.className='directory-expand';
   const children=document.createElement('div');children.className='directory-children';
   function updateExpand(){children.hidden=collapsed.has(node.path);expand.textContent=children.hidden?'▸':'▾';expand.setAttribute('aria-expanded',String(!children.hidden));expand.setAttribute('aria-label',(children.hidden?'展开 ':'收起 ')+(node.path||'/photos'));}
   if(node.children.length){updateExpand();expand.onclick=()=>{collapsed.has(node.path)?collapsed.delete(node.path):collapsed.add(node.path);updateExpand();};}
   else{expand.disabled=true;expand.setAttribute('aria-hidden','true');}
   const label=document.createElement('label');label.className='folder-row';label.title=node.path||'/photos';
   const input=document.createElement('input');input.type='checkbox';input.value=node.path;node.input=input;
   input.onchange=()=>{const checked=input.checked;for(const path of descendants(node.path)){if(checked)draft.add(path);else draft.delete(path);}updateParents(node.path);sync();};
   const text=document.createElement('span');text.textContent=`${node.path?node.path.split('/').pop():'/photos（全部图片）'} (${node.count})`;
   label.append(input,text);line.append(expand,label);container.append(line,children);
   node.container=container;node.childContainer=children;return container;
  }
  for(const node of nodes.values())render(node);
  for(const node of nodes.values())for(const child of node.children)node.childContainer.append(child.container);
  $('folder-tree').append(nodes.get('').container);sync();
  $('folder-error').textContent=data.partial?'部分目录无法读取，列表可能不完整。':'';$('folder-confirm').disabled=false;
  api('/api/preferences/folders',{signal:AbortSignal.timeout(15000)}).then(data=>{if(ticket===generation&&dialog.open)renderShortcuts(data.items);}).catch(()=>{if(ticket===generation&&dialog.open)renderShortcuts([]);});
 }catch(error){if(ticket===generation&&dialog.open)$('folder-error').textContent=error.name==='TimeoutError'?'读取目录超时，请关闭后重试。':error.message;}
};
$('folder-cancel').onclick=()=>$('folder-dialog').close();
$('folder-confirm').onclick=()=>{if($('folder-confirm').disabled)return;if(!draft.size){$('folder-error').textContent='请至少勾选一个目录。';return;}selectedFolders=[...draft];excludedFolders=[];folderSelectionExact=true;recordSelection();$('folder-dialog').close();setBrowseMode('folders');};
})();
