const assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const code=fs.readFileSync('extension/extract.js','utf8');
 const {originalImage,creatorFromPost}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
 assert.equal(originalImage('https://pbs.twimg.com/media/abc?format=jpg&name=4096x4096'),'https://pbs.twimg.com/media/abc?format=jpg&name=orig');
 assert.equal(originalImage('https://pbs.twimg.com/media/abc.jpg:large'),'https://pbs.twimg.com/media/abc?format=jpg&name=orig');
 assert.equal(creatorFromPost('https://x.com/NS_LinAn/status/2118352554719629633/photo/1'),'https://x.com/NS_LinAn');
 assert.equal(creatorFromPost('https://x.com/home'),'');
 assert.equal(creatorFromPost('https://x.com.evil.test/artist/status/123'),'');
 assert.equal(creatorFromPost('https://x.com/i/status/123'),'');
 assert.throws(()=>originalImage('javascript:alert(1)'));
 console.log('PASS original image URL and creator attribution boundaries');
})().catch(e=>{console.error(e);process.exit(1);});
