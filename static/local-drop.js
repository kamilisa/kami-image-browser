(()=>{
const maxBytes=32*1024*1024,maxFiles=20;
const overlay=document.createElement('div');overlay.id='local-drop-overlay';overlay.setAttribute('popover','manual');overlay.setAttribute('aria-hidden','true');
overlay.textContent='松开以加入刮削队列';document.body.append(overlay);
const notice=document.createElement('section');notice.id='local-drop-notice';notice.setAttribute('popover','manual');notice.setAttribute('aria-label','本地图片导入');
const status=document.createElement('p');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
const failures=document.createElement('ul');
const dismiss=document.createElement('button');dismiss.type='button';dismiss.className='secondary';dismiss.textContent='关闭';dismiss.onclick=()=>notice.hidePopover();
notice.append(status,failures,dismiss);document.body.append(notice);
let internal=false,depth=0,busy=false;
function warnBeforeLeaving(event){event.preventDefault();event.returnValue='';}
const filesDrag=event=>!internal&&event.dataTransfer&&[...event.dataTransfer.types].includes('Files');
function reset(){depth=0;overlay.hidePopover();}
function report(text){status.textContent=text;if(!notice.matches(':popover-open'))notice.showPopover();}
document.addEventListener('dragstart',()=>{internal=true;reset();},true);
document.addEventListener('dragend',()=>{internal=false;reset();},true);
window.addEventListener('blur',()=>{internal=false;reset();});
window.addEventListener('dragenter',event=>{if(!filesDrag(event))return;event.preventDefault();depth++;if(!busy&&!overlay.matches(':popover-open'))overlay.showPopover();},true);
window.addEventListener('dragover',event=>{if(!filesDrag(event))return;event.preventDefault();event.dataTransfer.dropEffect=busy?'none':'copy';},true);
window.addEventListener('dragleave',event=>{if(!filesDrag(event))return;depth=Math.max(0,depth-1);if(!depth||event.clientX<=0||event.clientY<=0||event.clientX>=innerWidth||event.clientY>=innerHeight)reset();},true);
window.addEventListener('drop',async event=>{
 if(!filesDrag(event)){reset();internal=false;return;}
 event.preventDefault();event.stopPropagation();reset();
 if(busy){report('当前一批图片仍在上传，请完成后再拖入。');return;}
 if(!account){report('登录信息尚未就绪，请稍后再试。');return;}
 // Read the File objects synchronously: drag data is protected after this event.
 const items=[...event.dataTransfer.items].filter(item=>item.kind==='file');
 const files=items.length?items.map(item=>item.webkitGetAsEntry?.()?.isDirectory?null:item.getAsFile()):[...event.dataTransfer.files];
 failures.replaceChildren();let failed=0,saved=0;
 function failure(name,message){failed++;const li=document.createElement('li');li.textContent=`${name}：${message}`;failures.append(li);}
 const accepted=[];
 for(const file of files){
  if(!file){failure('文件夹','请拖入图片文件，不支持直接拖入文件夹');continue;}
  if(!/\.(jpe?g|png|webp|gif|bmp|tiff?)$/i.test(file.name)&&!/^image\/(jpeg|png|webp|gif|bmp|tiff)$/i.test(file.type)){failure(file.name,'不支持此格式，请使用 JPG、PNG、WebP、GIF、BMP 或 TIFF');continue;}
  if(!file.size||file.size>maxBytes){failure(file.name,'文件为空或超过 32 MB');continue;}
  if(accepted.length>=maxFiles){failure(file.name,'每批最多 20 张，请分批拖入');continue;}
  accepted.push(file);
 }
 if(!files.length){report('未读取到图片文件，请从电脑文件夹拖入图片。');return;}
 busy=true;dismiss.disabled=true;window.addEventListener('beforeunload',warnBeforeLeaving);
 try{
  for(const [index,file] of accepted.entries()){
   report(`正在上传 ${index+1}/${accepted.length}：${file.name}`);
   const form=new FormData();form.append('image',file,file.name);
   try{const result=await api('/api/scrape/upload',{method:'POST',body:form,signal:AbortSignal.timeout(120000)},false);if(!result||typeof result.token!=='string'||!/^[0-9a-f]{32}$/.test(result.token))throw new SyntaxError('Invalid upload response');saved++;}
   catch(error){
    const uncertain=error.name==='TimeoutError'||error.name==='AbortError'||error instanceof TypeError||error instanceof SyntaxError||error.status>=500;
    failure(file.name,uncertain?'连接中断或响应异常，图片可能已入队，请先检查刮削队列再决定是否重试':error.message);
    if(uncertain||error.status===401||error.status===403){
     for(const remaining of accepted.slice(index+1))failure(remaining.name,'本批上传已暂停，此文件尚未发送；恢复网络或登录后可重新拖入');
     break;
    }
   }
  }
  report(`已加入刮削队列 ${saved} 张${failed?`，未完成 ${failed} 项`:''}。${saved?'点击页头“刮削”继续处理。':''}`);
 }finally{busy=false;dismiss.disabled=false;window.removeEventListener('beforeunload',warnBeforeLeaving);window.refreshScrapeBadge?.(false);}
},true);
})();
