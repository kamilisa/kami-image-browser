(()=>{
let busy=false;
document.addEventListener('keydown',async event=>{
 if(!['ArrowLeft','ArrowRight'].includes(event.key)||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey)return;
 const viewer=document.getElementById('viewer');
 if(!viewer.open||!selectedPhoto||[...document.querySelectorAll('dialog[open]')].some(d=>d!==viewer))return;
 if(event.target.closest('input,textarea,select,[contenteditable]:not([contenteditable="false"])'))return;
 event.preventDefault();if(busy)return;busy=true;
 const row=selectedPhoto;
 try{
 const args=new URLSearchParams({sort:'name',q:query,search_type:document.getElementById('search-type').value,adjacent:row.id,direction:event.key==='ArrowLeft'?'previous':'next'});
 const data=browseMode==='folders'?await post('/api/images/folders?'+args,{folders:selectedFolders,excluded_folders:excludedFolders,exact_folders:folderSelectionExact}):await api('/api/images?'+args);
 if(!viewer.open||selectedPhoto!==row)return;
 if(!data.item){document.getElementById('preview-message').textContent=event.key==='ArrowLeft'?'已是名称顺序中的第一张':'已是名称顺序中的最后一张';return;}
 await leaveFullscreen();if(!viewer.open||selectedPhoto!==row)return;preview(data.item);
 }catch(e){if(viewer.open&&selectedPhoto===row)document.getElementById('preview-message').textContent=e.message;}finally{busy=false;}
});
})();
