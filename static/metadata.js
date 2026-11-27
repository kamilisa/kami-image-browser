(()=>{
const dialog=document.createElement('dialog');dialog.id='metadata-dialog';dialog.className='settings metadata-dialog';dialog.innerHTML='<div class="viewer-head"><h2>图片元数据</h2><button id="metadata-close" aria-label="关闭元数据">✕</button></div><div id="metadata-body"><p id="metadata-name"></p><p id="metadata-status" role="status"></p><div id="metadata-fields"></div></div>';document.body.append(dialog);
let generation=0;
document.getElementById('metadata-close').onclick=()=>dialog.close();
dialog.addEventListener('close',()=>generation++);
document.getElementById('metadata-button').onclick=async()=>{
 if(!selectedPhoto)return;
 const row=selectedPhoto,ticket=++generation;
 const status=document.getElementById('metadata-status'),fields=document.getElementById('metadata-fields');
 document.getElementById('metadata-name').textContent=row.path;fields.replaceChildren();status.textContent='正在读取原图元数据…';dialog.showModal();document.getElementById('metadata-body').scrollTop=0;
 try{const data=await api(`/api/image/${row.id}/metadata`);if(ticket!==generation)return;
 status.textContent=data.fields.length?(data.truncated?'部分内容过长，已截断显示。':''): '这张图片没有可显示的文本元数据或 EXIF 信息。';
 for(const field of data.fields){const section=document.createElement('details');section.open=true;const title=document.createElement('summary');title.textContent=field.name;const value=document.createElement('pre');value.textContent=field.value;section.append(title,value);fields.append(section);}
 }catch(e){if(ticket===generation)status.textContent=e.message;}
};
})();
