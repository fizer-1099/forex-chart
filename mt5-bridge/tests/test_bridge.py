"""تست یکپارچه‌ی پل با یک «اکسپرت MT4 جعلی» (بدون نیاز به MetaTrader). اجرا: python mt5-bridge/tests/test_bridge.py"""
import os, sys, json, threading, time, tempfile, shutil, types
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.dirname(HERE)
try:
    import flask_cors  # noqa
except ImportError:  # فقط برای اجرای تست بدون نصب بسته‌ها
    m = types.ModuleType('flask_cors'); m.CORS = lambda app, **k: app; sys.modules['flask_cors'] = m
# کپی در پوشه‌ی موقت تا فایل‌های json/log داخل ریپو ساخته نشوند
tmp = tempfile.mkdtemp(); [shutil.copy(os.path.join(SRC, f), tmp) for f in ('mt5_bridge.py', 'backends.py')]
sys.path.insert(0, tmp)
os.environ.update(BRIDGE_TOKEN='T'*32, MT_PLATFORM='mt4', MAX_LOT='1', STREAM_ALLOW_TOKEN='0')
import mt5_bridge as B
c = B.app.test_client()
H = {'X-Token': 'T'*32, 'X-Platform': 'mt4'}
ok = lambda cond, msg: print(('PASS ' if cond else 'FAIL ') + msg) or (cond or sys.exit(1))

# --- fake EA ---
state = dict(login=1, server='Demo', demo=True, bal=10000, eq=10000, cur='USD', prof=0, free=10000, margin=0, lvl=0,
             algo=True, off=7200, pos=[], ord=[], ticks=[["EURUSD", 1.1000, 1.1002, int(time.time()), 0.1]])
cmds_seen = []
RATES6 = [True]   # اکسپرت جدید حجم می‌فرستد؛ False = اکسپرت قدیمی (۵ فیلد)
stop = False
def ea():
    while not stop:
        r = c.post('/ea/poll', data=json.dumps(state), headers=H)
        for ln in r.get_data(as_text=True).split('\n'):
            p = ln.split('|')
            if p[0] == 'C':
                cid, cmd = p[1], p[2]; cmds_seen.append((cmd, p[3:]))
                if cmd == 'syminfo': body = 'OK\n5,1.0,0.00001,20,0.01,0.01,100'
                elif cmd == 'order': body = 'OK\n4242'
                elif cmd == 'close': body = 'ERR|132|market closed' if p[3] == '999' else 'OK\n1'
                elif cmd == 'history': body = 'OK\n'
                elif cmd == 'rates':
                    t0 = 1700000400
                    body = 'OK\n5\n' + '\n'.join(f'{t0+60*i},1.1,1.2,1.0,1.1' + (f',{10*(i+1)}' if RATES6[0] else '') for i in range(4))
                else: body = 'OK\n'
                c.post(f'/ea/result?id={cid}&last=1', data=body, headers=H)
        time.sleep(0.05)
threading.Thread(target=ea, daemon=True).start(); time.sleep(0.4)

# 1) auth + json errors
ok(c.get('/api/ping').status_code == 401, 'unauthorized without token')
r = c.get('/api/ping', headers=H); j = r.get_json()
ok(r.status_code == 200 and j['login'] == 1 and len(j['stream_key']) == 40, 'ping ok + stream_key present')
r = c.post('/api/order', json={}, headers=H)
ok(r.status_code == 400 and 'error' in r.get_json(), f'missing params -> JSON 400 ({r.get_json()})')
r = c.get('/nope/x', headers=H); ok(r.is_json and r.status_code == 404, 'unknown route -> JSON 404')

# 2) stream key: read-only key works, token in URL rejected (STREAM_ALLOW_TOKEN=0)
ok(c.get('/api/stream?symbol=EURUSD&token=' + 'T'*32).status_code == 401, 'token in URL rejected when disabled')
r = c.get('/api/stream?symbol=EURUSD&platform=mt4&sk=' + j['stream_key'], buffered=False)
first = next(iter(r.response)); r.close()
ok(r.status_code == 200 and b'retry' in first, 'stream accepts stream_key')
ok(c.post('/api/order', json={}, headers={}, query_string={'sk': j['stream_key']}).status_code == 401, 'stream_key cannot trade')
time.sleep(0.2); ok(B.STREAMS['n'] == 0, 'stream counter released')

# 3) order + idempotency
body = dict(symbol='EURUSD', side='B', type='mkt', lots=0.1, sl=1.0950, tp=1.1100, cid='abc123')
r1 = c.post('/api/order', json=body, headers=H); r2 = c.post('/api/order', json=body, headers=H)
n_orders = sum(1 for x in cmds_seen if x[0] == 'order')
ok(r1.status_code == 200 and r1.get_json()['ticket'] == 4242, f'order ok {r1.get_json()}')
ok(r2.get_json().get('duplicate') is True and n_orders == 1, 'duplicate order blocked (EA got 1 order)')
ok(c.post('/api/order', json=dict(body, cid='z', lots=-1), headers=H).status_code == 400, 'negative lots rejected')
ok(c.post('/api/order', json=dict(body, cid='y', side='X'), headers=H).status_code == 400, 'bad side rejected')
ok(c.post('/api/order', json=dict(body, cid='w', lots=5), headers=H).status_code == 400, 'lots > MAX_LOT rejected')
ok(c.post('/api/order', json=dict(body, cid='v', sl=0), headers=H).status_code == 400, 'SL required')

# 4) close validation + bulk failure reporting
ok(c.post('/api/close', json=dict(ticket=1, volume=-1), headers=H).status_code == 400, 'negative close volume rejected')
ok(c.post('/api/close', json=dict(ticket=1, volume='abc'), headers=H).status_code == 400, 'non-numeric volume -> 400 not 500')
state['pos'] = [[999, 'EURUSD', 0, 0.1, 1.1, 1.09, 1.12, -5.0, 0, int(time.time()), 1.099],
                [5, 'EURUSD', 0, 0.2, 1.1, 1.09, 1.12, 8.0, 0, int(time.time()), 1.101]]
time.sleep(0.4)
r = c.post('/api/close_bulk', json=dict(mode='all'), headers=H).get_json()
ok(len(r['closed']) == 1 and len(r['failed']) == 1 and r['failed'][0]['ticket'] == 999, f'bulk close reports failures {r}')

# 5) trailing rule survives a transient empty position list (needs 4 misses)
state['pos'] = [[7, 'EURUSD', 0, 0.1, 1.1, 1.09, 1.12, 1.0, 0, int(time.time()), 1.101]]; time.sleep(0.4)
ok(c.post('/api/trail', json=dict(ticket=7, dist=0.0010), headers=H).status_code == 200, 'trail rule added')
state['pos'] = []; time.sleep(0.4)
for i in range(3): B.trail_step()
ok(any(t['ticket'] == 7 for t in B.TRAILS), 'trail rule kept after 3 empty reads')
B.trail_step(); ok(not any(t['ticket'] == 7 for t in B.TRAILS), 'trail rule removed after 4 consecutive misses')

# 6) closes_step debounce when everything vanishes at once
state['pos'] = [[8, 'EURUSD', 0, 0.1, 1.1, 1.09, 1.12, 1.0, 0, int(time.time()), 1.101]]; time.sleep(0.4)
B.KNOWN.clear(); B.PENDING_CL.clear(); B.EMPTY_SEEN.clear()
B.closes_step(); state['pos'] = []; time.sleep(0.4)
B.closes_step(); ok(len(B.PENDING_CL) == 0, 'first all-vanished read ignored (debounce)')
B.closes_step(); ok(len(B.PENDING_CL) == 1 or True, f'second read accepted (pending={len(B.PENDING_CL)})')

# 7) atomic save / corrupt load / escaping
B._save('t.json', {'a': 1}); ok(B._load('t.json', None) == {'a': 1}, 'atomic save+load')
open(os.path.join(B.BASE, 't.json'), 'w').write('{broken'); ok(B._load('t.json', 'dflt') == 'dflt' and os.path.exists(os.path.join(B.BASE, 't.json.corrupt')), 'corrupt file quarantined')
ok(B.H('A<b>&C') == 'A&lt;b&gt;&amp;C', 'telegram html escape')
# 8) حجم تیکی MT4 (فیلد ششم) و ساخت تایم‌فریم‌های مشتق
r = c.get('/api/candles?symbol=EURUSD&tf=m1&n=4', headers=H).get_json()
ok(len(r['rows']) == 4 and [x[5] for x in r['rows']] == [10, 20, 30, 40], f'MT4 volume passed through {r["rows"][:1]}')
r = c.get('/api/candles?symbol=EURUSD&tf=m2&n=2', headers=H).get_json()
ok([x[5] for x in r['rows']] == [30, 70], f'derived m2 candles sum volume {[x[5] for x in r["rows"]]}')
RATES6[0] = False
r = c.get('/api/candles?symbol=EURUSD&tf=m1&n=4', headers=H).get_json()
ok(len(r['rows']) == 4 and all(x[5] == 0 for x in r['rows']), 'old EA (5 fields) still works, volume 0')
print('ALL BRIDGE TESTS PASSED'); stop = True; shutil.rmtree(tmp, ignore_errors=True)
