(()=>{
const more=document.getElementById('more'),toggle=document.getElementById('auto-load-toggle'),note=document.getElementById('auto-load-message');
let enabled=false,queued=false;
function check(){if(queued)return;queued=true;requestAnimationFrame(()=>{queued=false;if(!enabled||loading||more.hidden||more.disabled||document.querySelector('dialog[open]'))return;const rect=more.getBoundingClientRect();if(rect.top<innerHeight+240&&rect.bottom>0)load();});}
window.galleryAutoLoad={check};
new IntersectionObserver(check,{rootMargin:'0px 0px 240px 0px'}).observe(more);
document.addEventListener('close',check,true);
window.addEventListener('resize',check);
async function sync(){try{const data=await api('/api/preferences');enabled=data.auto_load;toggle.checked=enabled;toggle.disabled=false;check();}catch(e){note.textContent='无法读取浏览设置：'+e.message;}}
toggle.onchange=async()=>{const value=toggle.checked;toggle.disabled=true;try{const data=await post('/api/preferences',{auto_load:value});enabled=data.auto_load;toggle.checked=enabled;note.textContent='已保存';check();}catch(e){toggle.checked=enabled;note.textContent=e.message;}finally{toggle.disabled=false;}};
sync();
})();
