// Keep DOM order; random batches append to columns without CSS column rebalancing.
function layoutNames(){
 const gallery=document.getElementById('gallery');
 const random=isRandomBrowse();
 const active=sort==='name'||random;
 gallery.classList.toggle('name-layout',active);
 const cards=[...gallery.children];
 if(!active){gallery.style.height='';for(const card of cards){card.style.cssText='';}return;}
 const style=getComputedStyle(gallery),count=parseInt(style.columnCount)||1,gap=parseFloat(style.columnGap)||0;
 const width=(gallery.clientWidth-gap*(count-1))/count,heights=Array(count).fill(0);
 // Write widths together, then measure together: avoid a forced layout per card.
 cards.forEach(card=>{card.style.position='absolute';card.style.width=width+'px';});
 const sizes=cards.map(card=>card.offsetHeight+(parseFloat(getComputedStyle(card).marginBottom)||0));
 cards.forEach((card,index)=>{const column=random?heights.indexOf(Math.min(...heights)):index%count;card.style.left=column*(width+gap)+'px';card.style.top=heights[column]+'px';heights[column]+=sizes[index];});
 gallery.style.height=Math.max(0,...heights)+'px';
}
let nameLayoutFrame;
function scheduleNameLayout(){cancelAnimationFrame(nameLayoutFrame);nameLayoutFrame=requestAnimationFrame(layoutNames);}
let lastNameLayoutWidth=-1;
new ResizeObserver(entries=>{const width=entries[0].contentRect.width;if(width!==lastNameLayoutWidth){lastNameLayoutWidth=width;scheduleNameLayout();}}).observe(document.getElementById('gallery'));
document.getElementById('gallery').addEventListener('load',scheduleNameLayout,true);
new MutationObserver(scheduleNameLayout).observe(document.getElementById('gallery'),{childList:true,subtree:true,characterData:true});
