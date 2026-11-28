(() => {
 const button=document.getElementById('scrape-button');
 const badge=document.createElement('span');
 badge.id='scrape-badge';badge.hidden=true;badge.setAttribute('aria-hidden','true');
 button.append(badge);
 let timer,controller;
 function display(count){
  badge.textContent=String(count);badge.hidden=count===0;
  button.setAttribute('aria-label',count?`刮削，${count} 张待处理图片`:'刮削');
  button.title=count?`${count} 张待处理图片`:'刮削';
 }
 async function refresh(){
  clearTimeout(timer);controller?.abort();
  if(document.hidden)return;
  const current=new AbortController();controller=current;
  try{
   const data=await api('/api/scrape/pending',{signal:current.signal});
   if(controller===current)display(data.items.length);
  }catch(error){/* Keep the last known count during temporary network failures. */}
  finally{if(controller===current&&!document.hidden)timer=setTimeout(refresh,10000);}
 }
 window.refreshScrapeBadge=refresh;
 document.addEventListener('visibilitychange',refresh);
 refresh();
})();
