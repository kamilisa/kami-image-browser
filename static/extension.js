(()=>{
const panel=document.getElementById('extension-panel');
panel.innerHTML='<h3>掌中世界 · Chrome 刮削扩展</h3><p>下载 ZIP 后解压，在 chrome://extensions 打开开发者模式，选择“加载已解压的扩展程序”。升级时替换文件后点击扩展的重新加载。</p><a class="download-button" href="/api/extension/package">下载扩展 ZIP</a><p>打开扩展设置，填写本站地址和配对令牌。点击“保存并测试连接”，然后在网页图片上右键“保存至掌中世界”。</p><p>扩展通过浏览器下载图片，再上传到 NAS；不上传网站 Cookie。发送成功后，到首页“刮削”中确认查重结果并选择保存目录。每个账号有独立队列，最多 20 张，保留 7 天。</p><p>每台电脑可单独配对，新增设备不会使其他设备的令牌失效。新令牌仅在生成时显示，请立即保存到对应设备的扩展设置中。遗失后可撤销该设备并重新生成。</p><label>当前站点地址<input id="extension-address" readonly></label><label>设备名称<input id="extension-name" maxlength="60" placeholder="例如：办公电脑、笔记本"></label><button id="extension-pair">新增设备令牌</button><div id="extension-new-token" hidden><label>新令牌（仅显示一次）<input id="extension-token" readonly type="password" autocomplete="off"></label><div class="actions"><button id="extension-show" class="secondary">显示令牌</button><button id="extension-copy" class="secondary">复制令牌</button></div></div><p id="extension-message" role="status"></p><h4>已配对的设备</h4><p>撤销只影响所选设备，其他设备继续可用。同名设备仍有各自独立的令牌。</p><button id="extension-refresh" class="secondary">刷新设备列表</button><div id="extension-devices" aria-live="polite"></div>';
document.getElementById('extension-address').value=location.origin;
const token=document.getElementById('extension-token'),message=document.getElementById('extension-message');
const list=document.getElementById('extension-devices'),pair=document.getElementById('extension-pair');
let newId=null,requestGeneration=0;
document.getElementById('extension-show').onclick=event=>{
 token.type=token.type==='password'?'text':'password';
 event.target.textContent=token.type==='password'?'显示令牌':'隐藏令牌';
};
document.getElementById('extension-copy').onclick=async()=>{
 try{await navigator.clipboard.writeText(token.value);message.textContent='令牌已复制，请保存到对应设备的扩展设置中。';}
 catch{token.type='text';document.getElementById('extension-show').textContent='隐藏令牌';token.select();message.textContent='无法自动复制，请手动复制选中的令牌。';}
};
async function load(){
 const generation=++requestGeneration;
 const response=await fetch('/api/extension/tokens',{cache:'no-store'});
 const data=await response.json();
 if(generation!==requestGeneration)return;
 if(!response.ok)throw new Error(data.error||'设备列表加载失败');
 list.replaceChildren();
 if(!data.items.length){list.textContent='尚未生成设备令牌。';return;}
 for(const device of data.items){
  const row=document.createElement('div');row.className='panel';
  const name=document.createElement('strong');name.textContent=device.name;
  const date=document.createElement('p');date.textContent=device.created_at?'创建于 '+new Date(device.created_at*1000).toLocaleString():'从旧版本保留的配对，创建时间未知';
  const revoke=document.createElement('button');revoke.className='secondary';revoke.textContent='撤销此设备';revoke.setAttribute('aria-label','撤销设备：'+device.name);
  revoke.onclick=async()=>{
   revoke.disabled=true;
   try{await post('/api/extension/revoke',{id:device.id});if(newId===device.id){token.value='';newId=null;document.getElementById('extension-new-token').hidden=true;}message.textContent='已撤销设备“'+device.name+'”，其他设备不受影响。';await load();}
   catch(error){message.textContent=error.message;revoke.disabled=false;}
  };
  row.append(name,date,revoke);list.append(row);
 }
}
const refresh=()=>load().catch(error=>{message.textContent=error.message;});
document.getElementById('extension-refresh').onclick=refresh;
document.getElementById('settings-tab-extension').addEventListener('click',refresh);
pair.onclick=async()=>{
 const name=document.getElementById('extension-name').value.trim();
 if(!name){message.textContent='请填写设备名称。';return;}
 pair.disabled=true;
 try{
  const data=await post('/api/extension/token',{name});token.value=data.token;token.type='password';newId=data.id;
  document.getElementById('extension-show').textContent='显示令牌';document.getElementById('extension-new-token').hidden=false;
  message.textContent='已为“'+data.name+'”生成令牌，请立即复制到该设备的扩展设置中。其他设备不受影响。';await load();
 }catch(error){message.textContent=error.message;}
 finally{pair.disabled=false;}
};
})();
