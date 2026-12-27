// Only this app's shell is cached. Never cache requests to the broker or the data API.
const root=self.registration.scope;
const prefix='forexchart:'+root+':';
const cacheName=prefix+'v85';
const assets=['./','index.html','lw.js','pro81.js','pro82.js','config.js','manifest.webmanifest','icon-192.png','icon-512.png'];
const urls=new Set(assets.map(path=>new URL(path,root).href));
self.addEventListener('install',event=>{
  event.waitUntil((async()=>{
    const cache=await caches.open(cacheName);
    await cache.addAll([...urls].map(url=>new Request(url,{cache:'reload'})));
    await self.skipWaiting();
  })());
});
self.addEventListener('activate',event=>{
  event.waitUntil((async()=>{
    const names=await caches.keys();
    for(const name of names){
      if(name.startsWith(prefix)&&name!==cacheName)await caches.delete(name);
      else if(/^fx-v\d+$/.test(name)){
        const old=await caches.open(name);
        if(await old.match(new URL('index.html',root).href)||await old.match(root)){
          for(const url of urls)await old.delete(url);
          if(!(await old.keys()).length)await caches.delete(name);
        }
      }
    }
    await clients.claim();
  })());
});
self.addEventListener('fetch',event=>{
  const req=event.request;
  if(req.method!=='GET'||!urls.has(req.url))return;
  event.respondWith((async()=>{
    const cache=await caches.open(cacheName);
    try{
      const response=await fetch(req);
      if(response.ok&&response.type==='basic'&&!response.redirected){
        await cache.put(req,response.clone()).catch(()=>{});
      }
      return response;
    }catch{
      return (await cache.match(req))||Response.error();
    }
  })());
});
self.addEventListener('push',e=>{
  let d={title:'Alert',body:''};
  try{if(e.data)d=e.data.json()}catch(_){try{d={title:'Alert',body:e.data.text()}}catch(__){}}
  e.waitUntil(self.registration.showNotification(d.title||'Alert',{body:d.body||'',icon:'icon-192.png',badge:'icon-192.png',vibrate:[200,100,200]}));
});
self.addEventListener('notificationclick',e=>{
  e.notification.close();
  e.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(l=>{
    for(const c of l){if('focus' in c)return c.focus()}
    return clients.openWindow('./');
  }));
});
