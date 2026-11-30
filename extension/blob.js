// This self-contained function runs only in the frame where the user clicked.
export async function readPageBlob(source){
 const limit=32*1024*1024;
 try{
  const url=new URL(source);
  if(url.protocol!=='blob:'||url.origin!==location.origin||
     ![...document.images].some(image=>(image.currentSrc||image.src)===source)){
   return {error:'无法读取这张临时图片，请在原网页显示的图片上重新右键发送。'};
  }
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),25000);
  let response,chunks=[],size=0;
  try{
   response=await fetch(source,{signal:controller.signal});
   if(!response.ok||!response.body)throw new Error('unavailable');
   if(Number(response.headers.get('content-length'))>limit)return {error:'图片超过 32 MB'};
   const reader=response.body.getReader();
   while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;
    if(size>limit){await reader.cancel();return {error:'图片超过 32 MB'};}chunks.push(value);
   }
  }finally{clearTimeout(timer);}
  if(!size)return {error:'临时图片为空，请重新生成后重试。'};
  const blob=new Blob(chunks,{type:'application/octet-stream'});
  const encoded=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=reject;reader.readAsDataURL(blob);});
  return {base64:encoded,size,type:response.headers.get('content-type')||'application/octet-stream'};
 }catch{return {error:'临时图片已失效或无法读取，请保持原网页打开，在图片上重新右键发送。'};}
}

export async function imageFromPageBlob(info,tab){
 if(!Number.isInteger(tab?.id)||tab.id<0)throw new Error('无法定位图片所在页面，请在原网页图片上右键发送。');
 let results;
 try{results=await chrome.scripting.executeScript({target:{tabId:tab.id,frameIds:[info.frameId??0]},func:readPageBlob,args:[info.srcUrl],world:'ISOLATED'});}
 catch{throw new Error('无法读取图片所在页面，请允许扩展访问该站点，刷新原网页后重试。');}
 const result=results?.[0]?.result;
 if(result?.error)throw new Error(result.error);
 if(!result||!Number.isInteger(result.size)||result.size<=0||result.size>32*1024*1024||
    typeof result.base64!=='string'||result.base64.length>Math.ceil(32*1024*1024/3)*4)throw new Error('临时图片读取结果无效或超过 32 MB');
 let bytes;
 try{bytes=Uint8Array.from(atob(result.base64),character=>character.charCodeAt(0));}
 catch{throw new Error('临时图片读取结果无效');}
 if(bytes.length!==result.size)throw new Error('临时图片读取不完整，请重试。');
 const type=typeof result.type==='string'?result.type.split(';')[0].toLowerCase():'';
 const suffix={'image/png':'.png','image/jpeg':'.jpg','image/webp':'.webp','image/gif':'.gif','image/bmp':'.bmp','image/tiff':'.tif'}[type]||'';
 return {blob:new Blob([bytes],{type:type||'application/octet-stream'}),name:'image'+suffix};
}
