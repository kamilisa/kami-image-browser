(()=>{
const dialog=document.getElementById('settings');
const nav=document.createElement('div');nav.className='settings-tabs';nav.setAttribute('role','tablist');nav.setAttribute('aria-label','设置分类');
const body=document.createElement('div');body.className='settings-body';
document.getElementById('account-label').after(nav,body);
const appearance=document.createElement('section');appearance.append(document.getElementById('title-form'));
const password=document.getElementById('password-form').closest('section');password.append(document.getElementById('logout'));
const trash=document.createElement('section');const heading=document.createElement('h3');heading.textContent='回收站';const help=document.createElement('p');help.textContent='查看已删除图片，恢复到原位置，或确认后永久删除。';trash.append(heading,help,document.getElementById('trash-button'));
const retention=document.createElement('form');retention.innerHTML='<label>自动永久删除前保留的天数<input id="trash-retention-days" type="number" min="1" max="36500" step="1" value="90" required disabled></label><p>默认 90 天，从移入回收站时开始计算。服务器每天检查一次，启动时也会检查。此设置对整个图库生效；缩短天数后，已超期的项目会在下次检查时永久删除，无法恢复。</p><button id="trash-retention-save" disabled>保存保留天数</button><p id="trash-retention-message" role="status"></p>';
trash.append(retention);
const retentionInput=retention.querySelector('input'),retentionSave=retention.querySelector('button'),retentionMessage=retention.querySelector('[role=status]');
let retentionBusy=false;
async function loadRetention(){if(retentionBusy)return;retentionInput.disabled=true;retentionSave.disabled=true;try{const data=await api('/api/trash/settings');retentionInput.value=data.days;retentionInput.disabled=false;retentionSave.disabled=false;retentionMessage.textContent='';}catch(error){retentionMessage.textContent=error.message;}}
retention.onsubmit=async event=>{event.preventDefault();if(retentionBusy||!retention.reportValidity())return;retentionBusy=true;retentionSave.disabled=true;try{const data=await post('/api/trash/settings',{days:Number(retentionInput.value)});retentionMessage.textContent=`已保存：进入回收站超过 ${data.days} 天的项目将在下次检查时永久删除。`;}catch(error){retentionMessage.textContent=error.message;}finally{retentionBusy=false;retentionSave.disabled=false;}};
const browsing=document.createElement('section');browsing.innerHTML='<h3>浏览设置</h3><label class="auto-load-option"><input id="auto-load-toggle" type="checkbox" disabled> 滚动到底部自动加载图片</label><p>开启后，接近瀑布流底部时自动加载下一批图片。此选项仅影响你的账号。</p><p id="auto-load-message" role="status"></p>';
const duplicates=document.createElement('section');duplicates.id='duplicates-panel';
const backup=document.createElement('section');backup.id='backup-panel';
const extension=document.createElement('section');extension.id='extension-panel';
const entries=[['extension','浏览器扩展',extension,false],['backup','数据备份',backup,true],['account','账号密码',password,false],['browsing','浏览设置',browsing,false],['duplicates','图片查重',duplicates,false],['appearance','网站外观',appearance,true],['scan','扫描设置',document.getElementById('admin-settings'),true],['users','用户管理',document.getElementById('user-management'),true],['trash','回收站',trash,true]];
let active='account';
function select(id,focus=false){active=id;for(const entry of entries){const [key,,panel,admin,button]=entry;const allowed=!admin||account?.admin;button.hidden=!allowed;button.setAttribute('aria-selected',key===id);button.tabIndex=key===id?0:-1;panel.hidden=!allowed||key!==id;if(key===id&&focus)button.focus();}document.getElementById('settings-message').textContent='';body.scrollTop=0;if(id==='trash'&&account?.admin)loadRetention();}
for(const entry of entries){const [key,label,panel]=entry;const button=document.createElement('button');button.type='button';button.id='settings-tab-'+key;button.textContent=label;button.setAttribute('role','tab');panel.id=panel.id||'settings-panel-'+key;button.setAttribute('aria-controls',panel.id);panel.setAttribute('role','tabpanel');panel.setAttribute('aria-labelledby',button.id);panel.tabIndex=0;button.onclick=()=>select(key);entry.push(button);nav.append(button);body.append(panel);}
nav.addEventListener('keydown',event=>{if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;event.preventDefault();const visible=entries.filter(e=>!e[4].hidden);let i=visible.findIndex(e=>e[0]===active);i=event.key==='Home'?0:event.key==='End'?visible.length-1:(i+(event.key==='ArrowRight'?1:-1)+visible.length)%visible.length;select(visible[i][0],true);});
// Account refresh updates role flags; reapply tab visibility after it finishes.
const originalRefresh=refreshAccount;refreshAccount=async()=>{await originalRefresh();select(account?.admin?active:'account');};
window.settingsTabs={open:()=>select('account')};select('account');
})();
