(()=>{
const root=document.documentElement,system=matchMedia('(prefers-color-scheme: dark)');
let saved;try{saved=localStorage.getItem('gallery-theme');}catch(e){}
if(!['light','dark'].includes(saved))saved=null;
function apply(mode){root.dataset.theme=mode;const button=document.getElementById('theme-toggle');if(button){const dark=mode==='dark';button.textContent=dark?'☀':'☾';button.title=dark?'切换日间模式':'切换夜间模式';button.setAttribute('aria-label',button.title);button.setAttribute('aria-pressed',String(dark));}}
apply(saved||(system.matches?'dark':'light'));
system.addEventListener('change',()=>{if(!saved)apply(system.matches?'dark':'light');});
addEventListener('storage',event=>{if(event.key==='gallery-theme'){saved=['light','dark'].includes(event.newValue)?event.newValue:null;apply(saved||(system.matches?'dark':'light'));}});
document.addEventListener('DOMContentLoaded',()=>{apply(root.dataset.theme);document.getElementById('theme-toggle')?.addEventListener('click',()=>{saved=root.dataset.theme==='dark'?'light':'dark';try{localStorage.setItem('gallery-theme',saved);}catch(e){}apply(saved);});});
})();
