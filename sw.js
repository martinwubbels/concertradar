const CACHE='concertradar-shell-v23';
const PREFIX='concertradar-shell-';
const CORE=['./','./index.html'];
const PUBLIC_DATA=['concerts','photos','new-discoveries','changes','venue-locations','source-checks','artist-profiles','discovery-candidates','event-review','promotion-report','watch','coverage'].map(name=>'./data/'+name+'.json');
const OPTIONAL=['./manifest.webmanifest','./icon-192.png','./icon-512.png',...PUBLIC_DATA];
const scope=new URL(self.registration.scope);
const allowed=new Set([...CORE,...OPTIONAL].map(path=>new URL(path,scope).pathname));
const dataPaths=new Set(PUBLIC_DATA.map(path=>new URL(path,scope).pathname));
async function cacheResponse(cache,key,response,isData){
 if(!response.ok)return;
 if(isData){
  try{const value=await response.clone().json();if(!value||typeof value!=='object'||Array.isArray(value))return;
   if(/\/(concerts|new-discoveries)\.json$/.test(new URL(key).pathname)&&!Array.isArray(value.events))return;
  }catch{return;}
 }
 await cache.put(key,response.clone()).catch(()=>{});
}
self.addEventListener('install',event=>{
 event.waitUntil((async()=>{
  const cache=await caches.open(CACHE);
  await cache.addAll(CORE);
  await Promise.allSettled(OPTIONAL.map(async path=>{
   const url=new URL(path,scope);
   const response=await fetch(url.href,{cache:'no-store',signal:AbortSignal.timeout(15000)});
   await cacheResponse(cache,url.href,response,dataPaths.has(url.pathname));
  }));
  await self.skipWaiting();
 })());
});
self.addEventListener('activate',event=>{
 event.waitUntil((async()=>{
  const keys=await caches.keys();
  await Promise.all(keys.filter(key=>key.startsWith(PREFIX)&&key!==CACHE).map(key=>caches.delete(key)));
  await self.clients.claim();
 })());
});
async function fromCache(cache,key,isData){
 const cached=await cache.match(key);
 if(cached){
  if(!isData)return cached;
  const headers=new Headers(cached.headers);headers.set('X-ConcertRadar-Cache','offline');
  headers.delete('content-encoding');headers.delete('content-length');
  return new Response(await cached.arrayBuffer(),{status:cached.status,headers});
 }
 return new Response(isData?'{"error":"offline"}':'Geen opgeslagen pagina beschikbaar. Verbind met internet.',{status:503,headers:{'Content-Type':isData?'application/json':'text/plain; charset=utf-8'}});
}
self.addEventListener('fetch',event=>{
 const request=event.request,url=new URL(request.url);
 if(request.method!=='GET'||url.origin!==scope.origin||!allowed.has(url.pathname))return;
 const isData=dataPaths.has(url.pathname),key=new URL(url.pathname,scope).href;
 event.respondWith((async()=>{
  let cache;
  try{cache=await caches.open(CACHE);}catch{return fetch(request);}
  try{
   const response=await fetch(request);
   if(response.status>=500)return fromCache(cache,key,isData);
   await cacheResponse(cache,key,response,isData);
   return response;
  }catch{return fromCache(cache,key,isData);}
 })());
});
