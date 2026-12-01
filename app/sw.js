const C='fx-v49';
self.addEventListener('install',e=>{self.skipWaiting()});
self.addEventListener('activate',e=>{
  e.waitUntil(
    caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==C).map(k=>caches.delete(k)))).then(()=>clients.claim())
  );
});
// شبکه‌اول؛ فقط فایل‌های خود اپ (هم‌مبدأ) کش می‌شوند. پاسخ APIها و دیتای بیرونی (Binance، Twelve Data، پل) کش نمی‌شوند تا کش بی‌خود بزرگ نشود
self.addEventListener('fetch',e=>{
  const u=new URL(e.request.url);
  if(e.request.method!=='GET'||u.origin!==self.location.origin||u.pathname.startsWith('/api')||u.pathname.endsWith('/config.js'))return;
  e.respondWith(
    fetch(e.request).then(r=>{
      if(r&&r.status===200&&r.type==='basic'){const c=r.clone();caches.open(C).then(x=>x.put(e.request,c)).catch(()=>{});}
      return r;
    }).catch(()=>caches.match(e.request).then(m=>m||Response.error()))
  );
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
