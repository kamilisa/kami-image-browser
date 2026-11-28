(()=>{
const panel=document.getElementById('backup-panel');
panel.innerHTML='<h3>标签数据备份</h3><p>导出图片与标签、来源的关系为 JSON。包含相对路径、图片标识、标签、来源 URL 和原页面地址，不包含原图、缩略图、查重指纹、账号或密码。</p><p>迁移时保持 /photos 内的相对路径一致。导入会合并标签并恢复来源，不删除已有标签或已有来源；未入库图片的标签关联会保留，扫描后生效。来源会在匹配到现有图片索引时更新。已离开索引的图片以稳定标识保留标签关联。</p><a class="download-button" href="/api/backup/tags" download="gallery-tags.json">导出 JSON</a><form id="backup-import-form"><label>选择备份文件（最多 32 MB）<input id="backup-file" type="file" accept=".json,application/json" required></label><button type="submit">合并导入 JSON</button></form><p id="backup-message" role="status" aria-live="polite"></p>';
const form=document.getElementById('backup-import-form'),message=document.getElementById('backup-message');
form.style.marginTop='20px';
form.onsubmit=async event=>{
event.preventDefault();const file=document.getElementById('backup-file').files[0];if(!file)return;
const button=form.querySelector('button');button.disabled=true;message.textContent='正在导入…';
try{
if(file.size>32*1024*1024)throw new Error('文件不能超过 32 MB');
const text=await file.text();try{JSON.parse(text);}catch{throw new Error('文件不是有效的 JSON');}
const result=await api('/api/backup/tags',{method:'POST',headers:{'Content-Type':'application/json'},body:text});
message.textContent=`导入完成：${result.images} 张图片，新增 ${result.added} 个标签关联${result.updated?`，恢复 ${result.updated} 个来源`:''}；${result.pending} 张图片尚未入库${result.pending_paths?.length?'：'+result.pending_paths.join('、'):''}，扫描相同相对路径后生效。`;
load(true);
}catch(error){message.textContent=error.message;}finally{button.disabled=false;}
};
})();
