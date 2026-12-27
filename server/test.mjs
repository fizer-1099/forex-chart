import assert from 'node:assert/strict';
import { once } from 'node:events';
import { mkdtemp, rm } from 'node:fs/promises';
import { join } from 'node:path';
import { tmpdir } from 'node:os';

const dir = await mkdtemp(join(tmpdir(), 'forexchart-api-'));
Object.assign(process.env, { HOST:'127.0.0.1', PORT:'0', ALERTS_FILE:join(dir,'alerts.json'), TD_KEY:'', VAPID_PRIVATE:'', VAPID_PUBLIC:'' });
const { server } = await import('./index.js');
if (!server.listening) await once(server,'listening');
const get = (path, data) => fetch('http://127.0.0.1:'+server.address().port+path,
  data ? { method:'POST', headers:{ 'Content-Type':'application/json' }, body:JSON.stringify(data) } : {});
try {
  assert.equal((await get('/healthz')).status, 200);
  assert.equal((await get('/api/history?symbol=UNKNOWN')).status, 404);
  assert.equal((await get('/api/history?symbol=EURUSD&tf=bad')).status, 400);
  assert.equal((await get('/api/price?symbol=EURUSD')).status, 503);
  const a = { id:1, symbol:'EURUSD', price:1.1010 };
  assert.equal((await get('/api/alerts',a)).status, 400);
  a.ref = 1.1000;
  assert.equal((await get('/api/alerts',a)).status, 200);
  assert.equal((await (await get('/api/alerts',a)).json()).duplicate, true);
  assert.equal((await get('/api/alerts',{...a,price:1.2})).status,409);
  assert.equal((await (await get('/healthz')).json()).alerts, 1);
  assert.equal((await get('/api/alerts/delete',{id:1})).status, 200);
  assert.equal((await (await get('/healthz')).json()).alerts, 0);
  console.log('PASS 11 local API checks');
} finally {
  await new Promise(resolve=>server.close(resolve));
  await rm(dir,{recursive:true,force:true});
}
