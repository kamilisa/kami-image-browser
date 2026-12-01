(()=>{
const more=document.getElementById('more'),toggle=document.getElementById('auto-load-toggle'),note=document.getElementById('auto-load-message');
let enabled=false,queued=false,paused=false,automaticPages=0;
const automaticPageLimit=3;
function check(){if(queued)return;queued=true;requestAnimationFrame(()=>{queued=false;if(!enabled||paused||automaticPages>=automaticPageLimit||document.hidden||loading||more.hidden||more.disabled||document.querySelector('dialog[open]'))return;const rect=more.getBoundingClientRect();if(rect.top<innerHeight+240&&rect.bottom>0){automaticPages++;load(false,true);}});}
function resume(){paused=false;automaticPages=0;}
window.galleryAutoLoad={check,resume,completed(progress){paused=!progress;if(progress)check();}};
function userScroll(event){
 if(!event.isTrusted||document.querySelector('dialog[open]'))return;
 if(event.type==='keydown'&&(!['ArrowDown','ArrowUp','PageDown','PageUp','Home','End',' '].includes(event.key)||event.target.closest('input,textarea,select,[contenteditable]')))return;
 // Native/programmatic scroll events are deliberately not counted as user intent.
 automaticPages=0;check();
}
for(const type of ['wheel','touchmove','keydown','pointerdown'])window.addEventListener(type,userScroll,{passive:true});
new IntersectionObserver(check,{rootMargin:'0px 0px 240px 0px'}).observe(more);
document.addEventListener('close',check,true);
window.addEventListener('resize',check);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)check();});
async function sync(){try{const data=await api('/api/preferences');enabled=data.auto_load;toggle.checked=enabled;toggle.disabled=false;check();}catch(e){note.textContent='无法读取浏览设置：'+e.message;}}
toggle.onchange=async()=>{const value=toggle.checked;toggle.disabled=true;try{const data=await post('/api/preferences',{auto_load:value});enabled=data.auto_load;toggle.checked=enabled;if(enabled)resume();note.textContent='已保存';check();}catch(e){toggle.checked=enabled;note.textContent=e.message;}finally{toggle.disabled=false;}};
sync();
})();
