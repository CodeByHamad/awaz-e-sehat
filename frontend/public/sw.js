const key='sehat-shell-v4';
self.addEventListener('install',event=>{
  event.waitUntil((async()=>{
    const cache=await caches.open(key);
    const response=await fetch('/');
    if(!response.ok) throw new Error('App shell unavailable');
    const html=await response.clone().text();
    const assets=[...html.matchAll(/(?:src|href)="(\/assets\/[^"]+)"/g)].map(match=>match[1]);
    await cache.addAll(['/manifest.webmanifest','/icon-192.png','/icon-512.png','/pcm-capture.js',...assets]);
    await cache.put('/',response);
    await self.skipWaiting();
  })());
});
self.addEventListener('activate',event=>{
  event.waitUntil((async()=>{
    for(const name of await caches.keys())if(name.startsWith('sehat-shell-')&&name!==key)await caches.delete(name);
    await self.clients.claim();
  })());
});
self.addEventListener('fetch',event=>{
  const url=new URL(event.request.url);
  if(event.request.method!=='GET'||url.origin!==self.location.origin||url.pathname.startsWith('/api/'))return;
  if(event.request.mode==='navigate'){
    event.respondWith(fetch(event.request).catch(()=>caches.match('/')));return;
  }
  if(url.pathname.startsWith('/assets/')||url.pathname==='/pcm-capture.js')event.respondWith(caches.match(event.request).then(hit=>hit??fetch(event.request)));
});

