// Virtual masonry stores records and coordinates, not off-screen card nodes.
(() => {
 const gallery=document.getElementById('gallery');
 gallery.classList.add('name-layout');
 let entries=[],byId=new Map(),columns=[],heights=[],mounted=new Map();
 let width=0,count=0,gap=0,frame=0,lastWidth=-1,layoutOrigin=null;
 const measureBox=document.createElement('div');
 measureBox.className='gallery virtual-measure';
 measureBox.setAttribute('aria-hidden','true');measureBox.inert=true;
 document.body.append(measureBox);
 function geometry(){
  const style=getComputedStyle(gallery);
  count=parseInt(style.columnCount)||1;gap=parseFloat(style.columnGap)||0;
  width=(gallery.clientWidth-gap*(count-1))/count;
 }
 function measure(batch){
  // Bounded temporary DOM; measurement never requests thumbnails.
  for(let start=0;start<batch.length;start+=64){
   const part=batch.slice(start,start+64);
   const cards=part.map(entry=>{
    const card=createGalleryCard(entry.row,false);
    card.style.width=width+'px';measureBox.append(card);return card;
   });
   cards.forEach((card,i)=>{
    part[i].height=card.getBoundingClientRect().height;
    part[i].space=parseFloat(getComputedStyle(card).marginBottom)||0;
    part[i].layoutKey=JSON.stringify([part[i].row.width,part[i].row.height,part[i].row.tags||[]]);
   });
   measureBox.replaceChildren();
  }
 }
 function position(entry,index){
  const column=sort==='name'&&!isRandomBrowse()?index%count:heights.indexOf(Math.min(...heights));
  entry.column=column;entry.top=heights[column];entry.left=column*(width+gap);
  heights[column]+=entry.height+entry.space;columns[column].push(entry);
 }
 function height(){gallery.style.height=Math.max(0,...heights)+'px';}
 function anchor(){
  // Responsive toolbar/header reflow may already have changed the gallery's
  // document position before ResizeObserver runs. Use the last layout origin.
  const top=scrollY-(layoutOrigin??(gallery.getBoundingClientRect().top+scrollY));
  const visible=[...mounted.keys()].map(id=>byId.get(id)).filter(e=>e&&e.top+e.height>top&&e.top<top+innerHeight);
  visible.sort((a,b)=>a.top-b.top||a.left-b.left);
  return top>0&&visible.length?{entry:visible[0],offset:visible[0].top-top}:null;
 }
 function restore(saved){
  if(saved&&byId.has(saved.entry.row.id))window.scrollTo({top:gallery.getBoundingClientRect().top+scrollY+saved.entry.top-saved.offset,behavior:'instant'});
 }
 function rebuild(){
  const saved=anchor();geometry();
  columns=Array.from({length:count},()=>[]);heights=Array(count).fill(0);
  measure(entries);entries.forEach(position);height();restore(saved);layoutOrigin=gallery.getBoundingClientRect().top+scrollY;render();
 }
 function render(){
  if(!count)return;
  const top=-gallery.getBoundingClientRect().top;
  const lower=top-innerHeight,upper=top+innerHeight*2;
  const wanted=new Set();
  for(const column of columns){
   let lo=0,hi=column.length;
   while(lo<hi){const mid=(lo+hi)>>1;if(column[mid].top+column[mid].height<lower)lo=mid+1;else hi=mid;}
   for(let i=lo;i<column.length&&column[i].top<=upper;i++)wanted.add(column[i].row.id);
  }
  for(const [id,card] of mounted){
   if(!wanted.has(id)&&!card.contains(document.activeElement)){
    card.remove();mounted.delete(id);cardCaptions.delete(id);
   }
  }
  const fragment=document.createDocumentFragment();
  for(const id of wanted){
   const entry=byId.get(id);
   if(!mounted.has(id)){
    const card=createGalleryCard(entry.row);
    mounted.set(id,card);cardCaptions.set(id,card.querySelector('.caption'));fragment.append(card);
   }
  }
  gallery.append(fragment);
  const ordered=[...mounted.keys()].map(id=>byId.get(id)).sort((a,b)=>a.index-b.index);
  ordered.forEach((entry,i)=>{
   const card=mounted.get(entry.row.id);
   if(gallery.children[i]!==card)gallery.insertBefore(card,gallery.children[i]||null);
   card.style.position='absolute';card.style.width=width+'px';
   card.style.left=entry.left+'px';card.style.top=entry.top+'px';
  });
 }
 function schedule(){if(!frame)frame=requestAnimationFrame(()=>{frame=0;render();});}
 window.virtualGallery={
  reset(){
   entries=[];byId.clear();mounted.clear();cardCaptions.clear();gallery.replaceChildren();
   geometry();columns=Array.from({length:count},()=>[]);heights=Array(count).fill(0);height();layoutOrigin=gallery.getBoundingClientRect().top+scrollY;
  },
  append(rows){
   if(!count)geometry();
   if(!columns.length){columns=Array.from({length:count},()=>[]);heights=Array(count).fill(0);}
   const added=[];
   for(const row of rows)if(!byId.has(row.id)){
    const entry={row,index:entries.length};entries.push(entry);byId.set(row.id,entry);added.push(entry);
   }
   measure(added);added.forEach(entry=>position(entry,entry.index));height();render();
   return added.length;
  },
  update(row){
   const entry=byId.get(row.id);if(!entry)return;
   // Existing card callbacks retain this object; keep its identity stable.
   Object.assign(entry.row,row);
   if(entry.layoutKey===JSON.stringify([row.width,row.height,row.tags||[]]))return;
   const saved=anchor(),oldHeight=entry.height,oldSpace=entry.space;
   measure([entry]);
   if(entry.height===oldHeight&&entry.space===oldSpace)return;
   columns=Array.from({length:count},()=>[]);heights=Array(count).fill(0);
   entries.forEach(position);height();restore(saved);layoutOrigin=gallery.getBoundingClientRect().top+scrollY;render();
  }
 };
 addEventListener('scroll',schedule,{passive:true});
 addEventListener('resize',schedule,{passive:true});
 gallery.addEventListener('focusout',schedule);
 new ResizeObserver(()=>{
  if(gallery.clientWidth!==lastWidth){lastWidth=gallery.clientWidth;rebuild();}
 }).observe(gallery);
 document.fonts?.ready.then(()=>{if(entries.length)rebuild();});
 dispatchEvent(new Event('gallery-layout-ready'));
})();
