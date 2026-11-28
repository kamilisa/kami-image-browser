(()=>{
const button=document.createElement('button');button.id='move-photo';button.textContent='移动到…';button.hidden=true;document.getElementById('original').after(button);
const originalPreview=preview;preview=row=>{originalPreview(row);button.hidden=!account?.admin;};
const dialog=document.createElement('dialog');dialog.className='settings';dialog.id='move-dialog';
dialog.innerHTML='<h2>移动图片</h2><p id="move-current"></p><label>目标目录<select id="move-folder"></select></label><p id="move-target"></p><p>标签、来源和入库时间将保留。目标有同名文件时不会覆盖。</p><div class="actions"><button id="move-cancel" class="secondary">取消</button><button id="move-confirm">确认移动</button></div><p id="move-message" role="status"></p>';
document.body.append(dialog);let row=null,busy=false;
const folder=document.getElementById('move-folder'),message=document.getElementById('move-message');
folder.onchange=()=>document.getElementById('move-target').textContent='移动后：/photos/'+(folder.value?folder.value+'/':'')+row.name;
document.getElementById('move-cancel').onclick=()=>{if(!busy)dialog.close();};
dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
let folderRequest=null;
function cancelFolderRequest(){folderRequest?.abort();folderRequest=null;button.disabled=false;}
document.getElementById('viewer').addEventListener('close',cancelFolderRequest);
button.onclick=async()=>{
 if(folderRequest||!selectedPhoto)return;
 const selected=selectedPhoto,controller=new AbortController();folderRequest=controller;button.disabled=true;
 const current=()=>folderRequest===controller&&document.getElementById('viewer').open&&selectedPhoto===selected;
 try{
  await leaveFullscreen();if(!current())return;
  const data=await api('/api/folders',{signal:controller.signal});if(!current())return;
  row=selected;folder.replaceChildren();
  for(const f of data.folders){const option=document.createElement('option');option.value=f.path;option.textContent=f.path?'/photos/'+f.path:'/photos（根目录）';folder.append(option);}
  folder.value=row.path.includes('/')?row.path.slice(0,row.path.lastIndexOf('/')):'';
  document.getElementById('move-current').textContent='当前位置：/photos/'+row.path;
  folder.onchange();message.textContent='';dialog.showModal();
 }catch(e){if(e.name!=='AbortError'&&current())document.getElementById('preview-message').textContent=e.message;}
 finally{if(folderRequest===controller){folderRequest=null;button.disabled=false;}}
};

document.getElementById('move-confirm').onclick=async()=>{if(busy)return;busy=true;for(const e of dialog.querySelectorAll('button,select'))e.disabled=true;try{const data=await post('/api/image/'+row.id+'/move',{folder:folder.value,version:row.version});dialog.close();document.getElementById('viewer').close();await load(true);preview(data.item);}catch(e){message.textContent=e.message;}finally{busy=false;for(const e of dialog.querySelectorAll('button,select'))e.disabled=false;}};
})();
