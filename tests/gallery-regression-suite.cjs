// Run only against a disposable gallery, never a production library.
const {spawnSync}=require('node:child_process');
const path=require('node:path');
const root=path.resolve(__dirname,'..');
const cases=[
 ['gallery-load-guards.cjs'],['gallery-network-stress.cjs'],['gallery-response-contract.cjs'],['gallery-revision.cjs'],
 ['auto-load-stationary.cjs',{TEST_WIDTH:'1280'}],['auto-load-stationary.cjs',{TEST_WIDTH:'360'}],
 ['gallery-resize-stress.cjs'],['virtual-gallery-reference.cjs'],
 ['virtual-gallery-flow.cjs'],['virtual-gallery.cjs']
];
const failures=[];
for(const [file,env={}] of cases){
 const result=spawnSync(process.execPath,[path.join(__dirname,file)],{cwd:root,env:{...process.env,...env},stdio:'inherit',timeout:180000});
 if(result.status!==0){failures.push(file);console.error('FAILED:',file,result.error?.message||'exit '+result.status);}
}
if(failures.length){console.error('Failed gallery cases:',failures.join(', '));process.exitCode=1;}
else console.log('PASS all '+cases.length+' gallery regression cases');
