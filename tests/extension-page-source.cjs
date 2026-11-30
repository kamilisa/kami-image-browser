const fs=require('fs'),assert=require('node:assert/strict');
(async()=>{
 const listener={addListener(){}};
 global.chrome={runtime:{onInstalled:listener},contextMenus:{onClicked:listener},action:{onClicked:listener,setBadgeText:async()=>{},setBadgeBackgroundColor:async()=>{}},storage:{local:{get:async()=>({endpoint:'http://nas.test',token:'test'}),set:async()=>{}}},notifications:{create:async()=>{}}};
 const helper='data:text/javascript;base64,'+Buffer.from(fs.readFileSync('extension/extract.js','utf8')).toString('base64');
 const blobHelper='data:text/javascript;base64,'+Buffer.from(fs.readFileSync('extension/blob.js','utf8')).toString('base64');
 const code=fs.readFileSync('extension/background.js','utf8').replace("'./extract.js'",JSON.stringify(helper)).replace("'./blob.js'",JSON.stringify(blobHelper));
 const {saveImage}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
 for(const [page,src] of [['https://x.com/home','https://pbs.twimg.com/media/test?format=jpg&name=small'],['https://www.pixiv.net/tags/test/artworks?p=2','https://i.pximg.net/img/123_p0.jpg'],['https://example.org/post?a=1#image','https://cdn.example.org/image.jpg']]){
  let uploaded=false;const calls=[];
  global.fetch=async(url,options)=>{
   calls.push(url);
   if(url.endsWith('/api/extension/upload')){assert.equal(options.body.get('source'),page);assert.equal(options.body.get('page_url'),page);uploaded=true;return Response.json({name:'test.jpg'});}
   if(url.includes('/ajax/illust/')){assert(url.endsWith('/pages'));return Response.json({body:[{urls:{original:'https://i.pximg.net/original.jpg'}}]});}
   return new Response(new Uint8Array([1,2,3]),{headers:{'content-type':'image/jpeg'}});
  };
  await saveImage({menuItemId:'save-gallery',pageUrl:page,srcUrl:src},{});assert(uploaded);console.log('PASS current page retained:',page);
 }
})().catch(e=>{console.error(e);process.exit(1)});
