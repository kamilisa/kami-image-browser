export function originalImage(value){
 const url=new URL(value);
 if(!['http:','https:'].includes(url.protocol))throw new Error('此图片不是 HTTP/HTTPS 图片');
 if(url.hostname==='pbs.twimg.com'&&url.pathname.startsWith('/media/')){
 const suffix=url.pathname.match(/\.(jpg|png|webp)(?::\w+)?$/);
 if(suffix){url.searchParams.set('format',suffix[1]);url.pathname=url.pathname.slice(0,suffix.index);}
 url.searchParams.set('name','orig');}return url.href;
}
export function creatorFromPost(value){
 try{const url=new URL(value);if(!['x.com','www.x.com','twitter.com','www.twitter.com'].includes(url.hostname))return '';
 const match=url.pathname.match(/^\/([A-Za-z0-9_]{1,15})\/status\/\d+(?:\/|$)/);
 return match&&match[1]!=='i'?'https://x.com/'+match[1]:'';}catch{return '';}
}

