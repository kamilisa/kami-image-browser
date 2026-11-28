// Run against a disposable clean container at 127.0.0.1:16544 (admin/admin).
// Each script gets a fresh browser context; the extension scenario runs last.
const {spawnSync}=require('node:child_process');
const scripts=['extension-extract.cjs','extension-page-source.cjs','system-tag-draft.cjs','system-duplicates-race.cjs','tag-request-race.cjs','move-request-race.cjs','virtual-gallery-reference.cjs','virtual-gallery-flow.cjs','virtual-gallery.cjs','system-network-hud.cjs','extension-browser.cjs'];
const results=[];
for(const script of scripts){
 const start=Date.now();
 const result=spawnSync(process.execPath,['tests/'+script],{encoding:'utf8',timeout:120000});
 process.stdout.write(result.stdout||'');process.stderr.write(result.stderr||'');
 results.push({script,passed:result.status===0,elapsedMs:Date.now()-start,error:result.error?.message});
}
console.log(JSON.stringify(results,null,2));
if(results.some(result=>!result.passed))process.exitCode=1;
