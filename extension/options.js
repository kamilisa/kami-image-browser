const input=document.querySelector('#endpoint'),tokenInput=document.querySelector('#token'),message=document.querySelector('#message');
chrome.storage.local.get(['endpoint','token','lastResult'],x=>{input.value=x.endpoint||'';tokenInput.value=x.token||'';document.querySelector('#last-result').textContent=x.lastResult||'暂无';});
document.querySelector('#save').onclick=async()=>{
 try{const url=new URL(input.value.trim());
 if(!['http:','https:'].includes(url.protocol)||url.username||url.password||url.pathname!=='/'||url.search||url.hash)throw new Error('请输入站点根地址，例如 http://nas:6544');
 const endpoint=url.origin,token=tokenInput.value.trim();if(!token)throw new Error('请填写配对令牌');
 message.textContent='正在测试连接…';
 const response=await fetch(endpoint+'/api/extension/ping',{headers:{Authorization:'Bearer '+token},credentials:'omit',redirect:'error',signal:AbortSignal.timeout(15000)});
 const data=await response.json();if(!response.ok)throw new Error(data.error||'连接失败');
 await chrome.storage.local.set({endpoint,token});message.textContent='已保存，连接成功：'+data.username;
 }catch(e){message.textContent=e.message;}
};
