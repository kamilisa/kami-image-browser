(()=>{
const trigger=document.createElement('button');trigger.id='image-search-button';trigger.type='button';trigger.textContent='以图搜图';
document.getElementById('original').after(trigger);
const engines=[
 {id:'google',name:'Google Lens',description:'综合识别、相似图片与网页',action:'https://lens.google.com/v3/upload',field:'encoded_image',home:'https://lens.google/',fields:[]},
 {id:'saucenao',name:'SauceNAO',description:'插画、动漫与作品来源',action:'https://saucenao.com/search.php',field:'file',home:'https://saucenao.com/',fields:[['db','999']]},
 {id:'iqdb',name:'IQDB',description:'动漫与插画图库相似搜索',action:'https://iqdb.org/',field:'file',home:'https://iqdb.org/',fields:[1,2,3,4,5,6,11,13].map(id=>['service[]',String(id)])}
];
const dialog=document.createElement('dialog');dialog.id='image-search-dialog';dialog.className='settings';
dialog.innerHTML='<div class="viewer-head"><h2>以图搜图</h2><button id="image-search-close" type="button" aria-label="关闭以图搜图">✕</button></div><p id="image-search-name"></p><p>选择引擎后，浏览器会将这张图片的已有缩略图上传到所选第三方服务，并在新标签页中搜索。不上传原图、NAS 地址、标签或账号令牌。</p><div id="image-search-engines"></div><p id="image-search-status" role="status" aria-live="polite"></p><a id="image-search-download" class="download-button" hidden download="image-search.jpg">下载搜图图片</a><p>如遇验证码、限流或自动上传失败，可下载搜图图片，在对应引擎页面手动上传。外部服务需要当前浏览器能够访问。</p>';
document.body.append(dialog);
const message=dialog.querySelector('#image-search-status'),download=dialog.querySelector('#image-search-download');
let photo=null,controller=null,objectURL=null,busy=false,session=0;
function release(){controller?.abort();controller=null;if(objectURL){URL.revokeObjectURL(objectURL);objectURL=null;}download.hidden=true;download.removeAttribute('href');}
function setBusy(value){busy=value;for(const button of dialog.querySelectorAll('[data-engine]'))button.disabled=value;}
async function prepare(row,signal){
 const response=await fetch(`/api/image/${encodeURIComponent(row.id)}/thumb?v=${encodeURIComponent(row.version)}`,{signal,cache:'default'});
 if(!response.ok)throw new Error(response.status===401?'登录已失效，请重新登录。':'无法读取图片，请刷新图库后重试。');
 const blob=await response.blob();
 if(!blob.size||blob.type.split(';')[0]!=='image/jpeg')throw new Error('无法读取有效的 JPEG 缩略图，请刷新图库后重试。');
 if(signal.aborted)throw new DOMException('Aborted','AbortError');
 return new File([blob],'image-search.jpg',{type:'image/jpeg'});
}
async function search(engine){
 if(busy||!photo)return;
 const ticket=session,row=photo;
 // Open during the click gesture to avoid popup blocking after image preparation.
 const tab=window.open('about:blank','_blank');
 if(!tab){message.textContent='新标签页被浏览器拦截，请允许本站弹出窗口后重试。';return;}
 tab.opener=null;
 tab.document.title='正在准备以图搜图';tab.document.body.textContent='正在准备图片，请稍候…';
 const referrer=tab.document.createElement('meta');referrer.name='referrer';referrer.content='no-referrer';tab.document.head.append(referrer);
 release();controller=new AbortController();const signal=controller.signal;
 setBusy(true);message.textContent='正在准备搜图图片…';
 try{
  const file=await prepare(row,signal);
  if(signal.aborted||ticket!==session||!dialog.open){tab.close();return;}
  objectURL=URL.createObjectURL(file);download.href=objectURL;download.hidden=false;
  if(tab.closed)throw new Error('搜索标签页已关闭，请重新选择引擎。');
  const doc=tab.document;doc.body.replaceChildren();
  const note=doc.createElement('p');note.textContent='正在提交至 '+engine.name+'。若没有跳转，请点击下方“开始搜索”。';
  const form=doc.createElement('form');form.method='POST';form.enctype='multipart/form-data';form.action=engine.action;
  const input=doc.createElement('input');input.type='file';input.name=engine.field;input.hidden=true;
  const transfer=new DataTransfer();transfer.items.add(file);input.files=transfer.files;form.append(input);
  for(const [name,value] of engine.fields){const hidden=doc.createElement('input');hidden.type='hidden';hidden.name=name;hidden.value=value;form.append(hidden);}
  const submit=doc.createElement('button');submit.type='submit';submit.textContent='开始搜索';form.append(submit);
  const home=doc.createElement('a');home.href=engine.home;home.rel='noreferrer';home.textContent='打开 '+engine.name+' 首页';
  doc.body.append(note,form,home);
  form.submit();message.textContent='已打开 '+engine.name+' 搜索标签页，请在那里查看上传进度和结果。';
 }catch(error){if(!tab.closed)tab.close();if(error.name!=='AbortError'&&ticket===session)message.textContent=error.message||'搜图准备失败，请稍后重试。';}
 finally{if(ticket===session)setBusy(false);}
}
for(const engine of engines){const button=document.createElement('button');button.type='button';button.dataset.engine=engine.id;const name=document.createElement('strong');name.textContent=engine.name;const detail=document.createElement('small');detail.textContent=engine.description;button.append(name,detail);button.onclick=()=>search(engine);dialog.querySelector('#image-search-engines').append(button);}
trigger.onclick=()=>{if(!selectedPhoto)return;session++;release();setBusy(false);photo={...selectedPhoto};dialog.querySelector('#image-search-name').textContent=photo.name;message.textContent='请选择搜索引擎。';dialog.showModal();};
dialog.querySelector('#image-search-close').onclick=()=>dialog.close();
dialog.addEventListener('close',()=>{session++;release();setBusy(false);photo=null;});
})();
