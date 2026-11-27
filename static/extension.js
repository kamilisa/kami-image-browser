(()=>{
const panel=document.getElementById('extension-panel');
panel.innerHTML='<h3>掌中世界 · Chrome 刮削扩展</h3><p>下载 ZIP 后解压，在 chrome://extensions 打开开发者模式，选择“加载已解压的扩展程序”。升级时替换文件后点击扩展的重新加载。</p><a class="download-button" href="/api/extension/package">下载扩展 ZIP</a><p>打开扩展设置，填写本站地址和下面生成的配对令牌。点击“保存并测试连接”，然后在网页图片上右键“保存至掌中世界”。</p><p>扩展通过浏览器下载图片，再上传到 NAS；不上传网站 Cookie。发送成功后，到首页“刮削”中确认查重结果并选择保存目录。</p><p>每个账号有独立队列，最多 20 张，保留 7 天。重新生成令牌会使旧令牌失效。</p><div class="actions"><button id="extension-pair">生成 / 重置配对令牌</button><button id="extension-revoke" class="secondary">撤销配对</button></div><label>当前站点地址<input id="extension-address" readonly></label><label>新令牌（仅显示一次）<input id="extension-token" readonly type="password"></label><button id="extension-copy" class="secondary">显示 / 隐藏令牌</button><p id="extension-message" role="status"></p>';
document.getElementById('extension-address').value=location.origin;
const token=document.getElementById('extension-token'),message=document.getElementById('extension-message');
document.getElementById('extension-copy').onclick=()=>{token.type=token.type==='password'?'text':'password';};
for(const [id,url] of [['extension-pair','token'],['extension-revoke','revoke']])document.getElementById(id).onclick=async()=>{try{const data=await post('/api/extension/'+url,{});token.value=data.token||'';message.textContent=data.token?'已生成，请复制到扩展设置中保存。':'配对已撤销。';}catch(e){message.textContent=e.message;}};
})();
