import {originalImage,creatorFromPost} from './extract.js';
chrome.runtime.onInstalled.addListener(async()=>{
 await chrome.contextMenus.removeAll();
 chrome.contextMenus.create({id:'save-gallery',title:'保存至掌中世界',contexts:['image']});
 await chrome.declarativeNetRequest.updateDynamicRules({removeRuleIds:[1],addRules:[{id:1,priority:1,action:{type:'modifyHeaders',requestHeaders:[{header:'Referer',operation:'set',value:'https://www.pixiv.net/'}]},condition:{requestDomains:['i.pximg.net'],initiatorDomains:[chrome.runtime.id],resourceTypes:['xmlhttprequest']}}]});
});
chrome.action.onClicked.addListener(()=>chrome.runtime.openOptionsPage());
async function notice(message,error=false){
 await chrome.storage.local.set({lastResult:message});
 await chrome.action.setBadgeText({text:error?'!':'OK'});
 await chrome.action.setBadgeBackgroundColor({color:error?'#b54040':'#29734e'});
 await chrome.notifications.create({type:'basic',iconUrl:'icon.png',title:'掌中世界',message});
}
export async function saveImage(info,tab){
 if(info.menuItemId!=='save-gallery'||!info.srcUrl)return;
 try{
 const {endpoint,token}=await chrome.storage.local.get(['endpoint','token']);
 if(!endpoint||!token){await chrome.runtime.openOptionsPage();throw new Error('请先配置 NAS 地址和配对令牌');}
 await chrome.action.setBadgeText({text:'…'});
 let page=info.pageUrl||tab?.url||'',source='',url=originalImage(info.srcUrl);
 if(['x.com','twitter.com','www.x.com','www.twitter.com'].includes(new URL(page).hostname)){
 try{const results=await chrome.scripting.executeScript({target:{tabId:tab.id,frameIds:[info.frameId||0]},func:(src)=>{
 const img=[...document.images].find(i=>i.currentSrc===src||i.src===src);
 const article=img?.closest('article');
 return article?.querySelector('a[href*="/status/"] time')?.closest('a')?.href||'';
 },args:[info.srcUrl]});if(results[0]?.result)page=results[0].result;}catch{}
 source=creatorFromPost(page);
 }
 if(new URL(info.srcUrl).hostname.endsWith('.pximg.net')){
 const artwork=new URL(info.srcUrl).pathname.match(/\/(\d+)_p(\d+)/);
 if(artwork){
 const id=artwork[1],index=Number(artwork[2]);
 const response=await fetch('https://www.pixiv.net/ajax/illust/'+id,{credentials:'include',signal:AbortSignal.timeout(20000)});
 const data=await response.json();
 if(!response.ok||data.error||!/^\d+$/.test(String(data.body?.userId)))throw new Error('Pixiv 作品信息读取失败，请在浏览器登录并打开作品页');
 source='https://www.pixiv.net/users/'+data.body.userId;page='https://www.pixiv.net/artworks/'+id;
 const pagesResponse=await fetch('https://www.pixiv.net/ajax/illust/'+id+'/pages',{credentials:'include',signal:AbortSignal.timeout(20000)});
 const pages=await pagesResponse.json();
 if(!pagesResponse.ok||pages.error||!pages.body?.[index]?.urls?.original)throw new Error('未找到这张图片的 Pixiv 原图');
 url=pages.body[index].urls.original;
 if(new URL(url).hostname!=='i.pximg.net')throw new Error('Pixiv 原图地址无效');
 }}
 const response=await fetch(url,{credentials:'include',signal:AbortSignal.timeout(25000)});
 if(!response.ok)throw new Error('图片获取失败 HTTP '+response.status);
 if(Number(response.headers.get('content-length'))>32*1024*1024)throw new Error('图片超过 32 MB');
 const reader=response.body.getReader(),chunks=[];let size=0;
 while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>32*1024*1024){await reader.cancel();throw new Error('图片超过 32 MB');}chunks.push(value);}
 const form=new FormData();form.append('image',new Blob(chunks,{type:response.headers.get('content-type')||'application/octet-stream'}),new URL(url).pathname.split('/').pop()||'image');form.append('source',source);form.append('page_url',page);
 const uploaded=await fetch(endpoint+'/api/extension/upload',{method:'POST',credentials:'omit',redirect:'error',headers:{Authorization:'Bearer '+token},body:form,signal:AbortSignal.timeout(120000)});
 const data=await uploaded.json().catch(()=>({}));
 if(!uploaded.ok)throw new Error(data.error||'NAS 上传失败 HTTP '+uploaded.status);
 await notice('已发送：'+data.name+'。请在掌中世界的“刮削”中确认并选择目录。');
 }catch(error){await notice(error.message||'发送失败，请检查浏览器和 NAS 网络',true);}
}
chrome.contextMenus.onClicked.addListener(saveImage);
