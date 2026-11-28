const assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const code=fs.readFileSync('extension/extract.js','utf8');
 const {originalImage,pageSource}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
 assert.equal(originalImage('https://pbs.twimg.com/media/abc?format=jpg&name=4096x4096'),'https://pbs.twimg.com/media/abc?format=jpg&name=orig');
 assert.equal(originalImage('https://pbs.twimg.com/media/abc.jpg:large'),'https://pbs.twimg.com/media/abc?format=jpg&name=orig');
 for(const url of ['https://x.com/home','https://www.pixiv.net/artworks/123?p=2','https://example.org/post?q=1#picture','http://nas.local/'])assert.equal(pageSource(url),url);
 for(const url of ['javascript:alert(1)','file:///C:/image.png','https://user:pass@example.org/',''])assert.equal(pageSource(url),'');
 assert.throws(()=>originalImage('javascript:alert(1)'));
 console.log('PASS original image URL and current page attribution');
})().catch(e=>{console.error(e);process.exit(1);});
