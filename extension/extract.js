export function originalImage(value){
 const url=new URL(value);
 if(!['http:','https:'].includes(url.protocol))throw new Error('此图片不是 HTTP/HTTPS 图片');
 if(url.hostname==='pbs.twimg.com'&&url.pathname.startsWith('/media/')){
 const suffix=url.pathname.match(/\.(jpg|png|webp)(?::\w+)?$/);
 if(suffix){url.searchParams.set('format',suffix[1]);url.pathname=url.pathname.slice(0,suffix.index);}
 url.searchParams.set('name','orig');}return url.href;
}
export function pageSource(value){
 try{const url=new URL(value);return ['http:','https:'].includes(url.protocol)&&!url.username&&!url.password&&value.length<=4096?value:'';}catch{return '';}
}
