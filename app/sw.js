const C='fx-v40';
self.addEventListener('install',e=>{self.skipWaiting()});
self.addEventListener('activate',e=>{
  e.waitUntil(
    caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==C).map(k=>caches.delete(k)))).then(()=>clients.claim())
  );
});
self.addEventListener('fetch',e=>{
  const u=new URL(e.request.url);
  if(e.request.method!=='GET'||u.pathname.startsWith('/api')||u.pathname.endsWith('/config.js')||u.hostname.includes('twelvedata'))return;
  e.respondWith(
    fetch(e.request).then(r=>{
      if(r&&r.status===200){const c=r.clone();caches.open(C).then(x=>x.put(e.request,c)).catch(()=>{});}
      return r;
    }).catch(()=>caches.match(e.request))
  );
});
self.addEventListener('push',e=>{
  const d=e.data?e.data.json():{title:'Alert',body:''};
  e.waitUntil(self.registration.showNotification(d.title,{body:d.body,icon:'icon-192.png',vibrate:[200,100,200]}));
});
self.addEventListener('notificationclick',e=>{e.notification.close();e.waitUntil(clients.openWindow('./'))});
