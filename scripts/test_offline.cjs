const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
(async()=>{
 const scope='https://example.test/concertradar/';
 const stores=new Map(),handlers={};
 let offline=false,fail=false,invalid=false;
 const fetch=async request=>{
  const url=typeof request==='string'?request:request.url;
  if(offline)throw Error('offline');
  if(fail)return new Response('unavailable',{status:503});
  return new Response(url.endsWith('.json')?(invalid?'not json':'{"events":[{"id":"test"}]}'):'shell',{status:200});
 };
 const caches={
  async open(name){
   if(!stores.has(name))stores.set(name,new Map());
   const store=stores.get(name);
   return {async put(key,r){store.set(key,r.clone())},async match(key){return store.get(key)?.clone()},async addAll(paths){for(const path of paths){const key=new URL(path,scope).href;store.set(key,await fetch(key))}}};
  },async keys(){return [...stores.keys()]},async delete(name){return stores.delete(name)}
 };
 const self={registration:{scope},addEventListener:(name,fn)=>handlers[name]=fn,skipWaiting:async()=>{},clients:{claim:async()=>{}}};
 vm.runInNewContext(fs.readFileSync('sw.js','utf8'),{self,caches,fetch,URL,Response,Headers,AbortSignal});
 async function lifecycle(name){let promise;handlers[name]({waitUntil:p=>{promise=p}});await promise}
 async function request(path){let promise;handlers.fetch({request:{method:'GET',url:new URL(path,scope).href},respondWith:p=>{promise=p}});return promise}
 stores.set('other-app-cache',new Map());stores.set('concertradar-shell-v22',new Map());
 await lifecycle('install');await lifecycle('activate');
 assert(stores.has('other-app-cache'));assert(!stores.has('concertradar-shell-v22'));
 assert.equal((await request('./data/concerts.json')).status,200);
 invalid=true;await request('./data/concerts.json');invalid=false;
 fail=true;
 let response=await request('./data/concerts.json');
 assert.equal(response.headers.get('X-ConcertRadar-Cache'),'offline');
 assert.deepEqual(await response.json(),{events:[{id:'test'}]});
 fail=false;offline=true;
 assert.equal(await (await request('./')).text(),'shell');
 response=await request('./data/concerts.json');
 assert.equal(response.headers.get('X-ConcertRadar-Cache'),'offline');
 assert.equal(await request('./data/cloud-config.json'),undefined);
 assert.equal(await request('../other-app/index.html'),undefined);
 const cache=await caches.open('concertradar-shell-v23');stores.get('concertradar-shell-v23').delete(new URL('./data/concerts.json',scope).href);
 assert.equal((await request('./data/concerts.json')).status,503);
 console.log('Offline cache: valid data, 503 fallback, disconnected use, uncached response, scope isolation passed');
})().catch(err=>{console.error(err);process.exit(1)});
