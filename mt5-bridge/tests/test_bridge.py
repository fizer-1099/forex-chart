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
                if cmd == 'syminfo': body = 'OK\n5,1.0,0.00001,20,0.01,0.01,100,20'
                elif cmd == 'symspec': body = 'OK\n100000,-6.5,2.1,0,1090.0,20,0,0.00001,1'
                elif cmd == 'order': body = 'OK\n4242'
                elif cmd == 'close': body = 'ERR|132|market closed' if p[3] == '999' else 'OK\n1'
                elif cmd == 'history': body = 'OK\n'
                elif cmd == 'rates':
                    t0 = 1700000400
                    nn = min(300, max(4, int(float(p[5])))) if len(p) > 5 and p[5] else 4
                    if nn <= 4 or int(float(p[4])) < 60:
                        body = 'OK\n5\n' + '\n'.join(f'{t0+60*i},1.1,1.2,1.0,1.1' + (f',{10*(i+1)}' if RATES6[0] else '') for i in range(4))
                    else:  # تاریخچه‌ی ساختگی با دامنه‌ی ثابت ۱۰ پیپ (برای ATR)
                        body = 'OK\n5\n' + '\n'.join(f'{t0+3600*i},1.1000,1.1005,1.0995,1.1000' for i in range(nn))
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
ok(c.post('/api/order',json=dict(body,cid='wrong-server',expected_server='other'),headers=H).status_code==409,
   'reject server change before submission')
ok(c.post('/api/order',json=dict(body,cid='wrong-mode',expected_demo=False),headers=H).status_code==409,
   'reject mismatch between submitted and connected account type')
saved81=B.AUTO_CFG['rules'].copy()
B.AUTO_CFG['rules'].update(enabled=True,apply_manual=True,weekly_on=True,weekly_pct=1.0,daily_loss_on=False,max_risk_on=False)
state['prof']=-110; time.sleep(.45)
limited=c.post('/api/order',json=dict(body,cid='weekly-limit'),headers=H)
ok(limited.status_code==403 and 'هفتگی' in limited.get_json()['error'],'weekly rule blocks manual order before terminal')
ok(not any(cmd=='order' for cmd, _ in cmds_seen),'no command for denied orders')
B.AUTO_CFG['rules']=saved81
state['prof']=0;time.sleep(.45)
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
# Additional cases use the simulated terminal only.
for fields in [dict(lots="NaN"), dict(lots=0.105), dict(sl="NaN"), dict(tp="Infinity"),
               dict(type="sl", side="B", price=1.105), dict(type="bl", price=1.11),
               dict(type="bs", price=1.095), dict(type="ss", side="S", price=1.12)]:
    result = c.post('/api/order', json=dict(body, cid='invalid', **fields), headers=H)
    ok(result.status_code == 400, f'reject invalid order {fields}')
ok(c.post('/api/order', json=dict(body, lots=.3), headers=H).status_code == 409, 'same ID with changed body is not reported as success')
ok(sum(1 for cmd, _ in cmds_seen if cmd == 'order') == 1, 'invalid orders never reached the EA')
old_limit = B.MAX_LOT
B.MAX_LOT = 0.075
ok(B._lots_ok(1, dict(volume_min=.01, volume_max=10, volume_step=.01)) == .07, 'limit rounded down to step')
B.MAX_LOT = old_limit
for data in [{}, dict(mode="unknown"), dict(mode="partial", pct=0), dict(mode="partial", pct="NaN")]:
    ok(c.post('/api/close_bulk', json=data, headers=H).status_code == 400, f'invalid bulk mode or volume {data}')
for v in [0.105, 0.21, 'Infinity']:
    ok(c.post('/api/close', json=dict(ticket=5, volume=v), headers=H).status_code == 400, f'close volume {v} rejected')
ok(not any(cmd in ('cancel','close') for cmd, _ in cmds_seen), 'bad requests send no close/cancel command')
ok(c.post('/api/modify',json=dict(ticket=5,sl="NaN"),headers=H).status_code==400,'reject invalid modified stop')
ok(c.post('/api/modifyorder',json=dict(ticket=5,sl=1,price=-1),headers=H).status_code==400,'reject invalid modified order price')
ok(c.post('/api/close', json=dict(ticket=5), headers={**H, 'X-Account':'999'}).status_code == 403,
   'operation refused after account change')
B.MAX_SPREAD_CFG.update(enabled=True, max_pips=1.5)
ok(c.post('/api/order', json=dict(body,cid='spread'), headers=H).status_code==409, 'spread guard uses current quote')
B.MAX_SPREAD_CFG.update(enabled=False)
cfg = B.AUTO_CFG
B.AUTO_CFG = B._auto_merge({})
B.AUTO_CFG['trade'].update(hours_on=False, spread_on=False, one_per_symbol=False, lot_mode='risk',
                           risk_pct=.1, sl_mode='pips', sl_val=1)
B.AUTO_CFG['rules']['enabled']=False
result = B._auto_open(B.BACKENDS['mt4'], 'EURUSD', 'h1', 'EMA', 1.09, [0,1.1])
sent = [args for cmd,args in cmds_seen if cmd == 'order'][-1]
ok(result is None and float(sent[2]) == .22, 'risk sizing uses 4.4 pip broker stop, not the requested 1 pip')
B.AUTO_CFG = cfg
B.AUTO_LAST.clear()
B.AUTOTAG.clear()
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
B.closes_step(); ok(len(B.PENDING_CL) == 1, f'second read accepted (pending={len(B.PENDING_CL)})')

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

# 9) مدیریت خودکار: ریسک‌فری و تریلینگ روی سرور
nowt = int(time.time())
def setpos(rows, bid):
    state['pos'] = rows; state['ticks'] = [["EURUSD", bid, bid + 0.0002, nowt, 0.1]]; time.sleep(0.4)
def mods():
    return [x for x in cmds_seen if x[0] == 'modify']
B.AUTO_CFG["manage"].update(enabled=True, be_on=True, be_mode='pips', be_val=20, be_lock=1, tr_on=True, tr_mode='pips', tr_start=30, tr_dist=15, tr_step=1, tr_after_be=True, notify=False, symbols='')
B.MGST.clear(); B.TRAILS.clear()
setpos([[301, 'EURUSD', 0, 0.1, 1.1000, 1.0950, 1.1100, 3.0, 0, nowt, 1.1010]], 1.1010)
cmds_seen.clear(); B.manage_step(); ok(len(mods()) == 0, 'auto BE: +10 pips < trigger -> no change')
setpos([[301, 'EURUSD', 0, 0.1, 1.1000, 1.0950, 1.1100, 3.0, 0, nowt, 1.1025]], 1.1025)
B.manage_step(); m = mods()
ok(len(m) == 1 and abs(float(m[0][1][1]) - 1.1003) < 1e-9, f'auto BE at +25 pips: SL -> entry+spread(2p)+1p ({m[0][1] if m else None})')
ok(B.MGST['mt4:301']['be'] is True, 'BE state remembered')
setpos([[301, 'EURUSD', 0, 0.1, 1.1000, 1.1003, 1.1100, 3.0, 0, nowt, 1.1050]], 1.1050)
cmds_seen.clear(); B.manage_step(); m = mods()
ok(len(m) == 1 and abs(float(m[0][1][1]) - 1.1035) < 1e-9, f'auto trailing (15p behind price) after BE: SL -> 1.1035 ({m[0][1] if m else None})')
cmds_seen.clear(); setpos([[301, 'EURUSD', 0, 0.1, 1.1000, 1.1035, 1.1100, 3.0, 0, nowt, 1.1040]], 1.1040); B.manage_step()
ok(len(mods()) == 0, 'trailing never moves SL backwards / for tiny gains')
# پرش: معامله با skip دست‌نخورده می‌ماند
r = c.post('/api/manage/skip', json=dict(ticket=302, skip=True), headers=H); ok(r.get_json()['ok'] == 1, 'skip endpoint')
setpos([[302, 'EURUSD', 0, 0.1, 1.1000, 1.0950, 1.1100, 3.0, 0, nowt, 1.1060]], 1.1060); cmds_seen.clear(); B.manage_step()
ok(len(mods()) == 0, 'skipped position is not managed')
st = c.get('/api/manage/state', headers=H).get_json(); ok(st['enabled'] and st['tickets']['302']['skip'] and st['tickets']['301']['be'], 'state endpoint')
# حالت R:R
B.MGST.clear(); B.AUTO_CFG["manage"].update(be_mode='rr', be_val=0.5, tr_on=False)
setpos([[303, 'EURUSD', 0, 0.1, 1.1000, 1.0950, 1.1100, 3.0, 0, nowt, 1.1020]], 1.1020); cmds_seen.clear(); B.manage_step()
ok(len(mods()) == 0, 'R:R mode: +20p < 0.5R (25p) -> wait')
setpos([[303, 'EURUSD', 0, 0.1, 1.1000, 1.0950, 1.1100, 3.0, 0, nowt, 1.1026]], 1.1026); B.manage_step()
ok(len(mods()) == 1, 'R:R mode: +26p >= 0.5R -> BE')
# فروش
B.MGST.clear(); B.AUTO_CFG["manage"].update(be_mode='pips', be_val=20)
state['pos'] = [[304, 'EURUSD', 1, 0.1, 1.1000, 1.1050, 1.0900, 3.0, 0, nowt, 1.0975]]; state['ticks'] = [["EURUSD", 1.0975, 1.0977, nowt, 0.1]]; time.sleep(0.4); cmds_seen.clear(); B.manage_step(); m = mods()
ok(len(m) == 1 and abs(float(m[0][1][1]) - 1.0997) < 1e-9, f'SELL BE: SL -> entry-spread(2p)-1p ({m[0][1] if m else None})')
# تریلینگ دستی فعال = تریلینگ خودکار دخالت نمی‌کند
B.MGST.clear(); B.AUTO_CFG["manage"].update(be_on=False, tr_on=True, tr_after_be=False); B.TRAILS.append(dict(pf='mt4', ticket=305, dist=0.002, step=0.0001))
setpos([[305, 'EURUSD', 0, 0.1, 1.1000, 1.0950, 1.1100, 3.0, 0, nowt, 1.1080]], 1.1080); cmds_seen.clear(); B.manage_step()
ok(len(mods()) == 0, 'manual trailing rule has priority over auto trailing'); B.TRAILS.clear()
# ذخیره‌ی /api/auto بدون گروه manage، تنظیمات manage را پاک نمی‌کند
B.AUTO_CFG["manage"]["enabled"] = True
r = c.post('/api/auto', json={k: v for k, v in B.AUTO_CFG.items() if k != 'manage'}, headers=H); ok(r.status_code == 200 and B.AUTO_CFG["manage"]["enabled"] is True, 'saving /api/auto without "manage" keeps it')
r = c.post('/api/auto', json=dict(B.AUTO_CFG, manage=dict(B.AUTO_CFG["manage"], be_mode='xx')), headers=H); ok(r.status_code == 400, 'invalid manage mode rejected')

# 10) مشخصات نماد
r = c.get('/api/symspec?symbols=EURUSD', headers=H).get_json()[0]
ok(r.get('contract') == 100000 and abs(r['pip_value'] - 10) < 1e-6 and abs(r['spread_pips'] - 2.0) < 1e-9 and r['stops_level'] == 20, f"symspec basics pip_value={r.get('pip_value')} spread_pips={r.get('spread_pips')}")
ok(abs(r['swap_long_money'] + 6.5) < 1e-9 and r['swap_unit'] == 'points' and r['category'] == 'فارکس' and r['margin_1lot'] == 1090.0, 'symspec swap in money, category, margin')
r2 = c.get('/api/symspec?symbols=EURUSD,NOPE', headers=H).get_json(); ok(len(r2) == 2, 'symspec batch')

# 11) هوش مصنوعی: سرور ساختگی سازگار با OpenAI
import http.server, socketserver
SEEN = {'ua': None}
class H_(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        SEEN['ua'] = self.headers.get('User-Agent')
        if self.path.endswith('/models'): self._send(200, {'data': [{'id': 'luna-1'}, {'id': 'luna-2'}]})
        else: self._send(404, {})
    def do_POST(self):
        SEEN['ua'] = self.headers.get('User-Agent'); n = int(self.headers.get('Content-Length', 0)); body = json.loads(self.rfile.read(n))
        if self.headers.get('Authorization') != 'Bearer KEY': return self._send(401, {'error': 'bad key'})
        if body.get('model') != 'luna-1': return self._send(404, {'error': {'message': 'model not found'}})
        time.sleep(0.2); self._send(200, {'choices': [{'message': {'content': 'OK from luna'}}]})
srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), H_); srv.daemon_threads = True; threading.Thread(target=srv.serve_forever, daemon=True).start()
PORT = srv.server_address[1]
def aicfg(model, key='KEY', base=None): return c.post('/api/aiconfig', json=dict(provider='openai', base_url=base or f'http://127.0.0.1:{PORT}/v1/', model=model, key=key), headers=H)
aicfg('luna-1'); r = c.post('/api/aitest', json={}, headers=H).get_json()
ok(r.get('text') == 'OK from luna', f'AI test works with trailing-slash base URL {r}')
ok(SEEN['ua'] and 'Mozilla' in SEEN['ua'] and 'urllib' not in SEEN['ua'], f"browser-like User-Agent sent ({SEEN['ua'][:20]})")
jid = c.post('/api/aitest', json=dict(**{'async': True}), headers=H).get_json()['job']
ok(c.get('/api/aijob/' + jid, headers=H).get_json()['status'] == 'pending', 'async job starts as pending (request returns immediately)')
time.sleep(0.6); jr = c.get('/api/aijob/' + jid, headers=H).get_json(); ok(jr['status'] == 'done' and jr['text'] == 'OK from luna', 'async job completes')
aicfg('GPT-6 Luna'); r = c.post('/api/aitest', json={}, headers=H); ok(r.status_code == 502 and 'luna-1, luna-2' in r.get_json()['error'], f"wrong model name -> error lists available models: {r.get_json()['error'][-60:]}")
aicfg('luna-1', key='WRONG'); r = c.post('/api/aitest', json={}, headers=H); ok(r.status_code == 502 and 'کلید API اشتباه' in r.get_json()['error'], 'wrong key explained')
aicfg('luna-1', base='http://127.0.0.1:9/v1')
t0 = time.time(); r = c.post('/api/aitest', json={}, headers=H); ok(r.status_code == 502 and 'عیب‌یابی' in r.get_json()['error'] and time.time() - t0 < 20, f"unreachable host fails fast with diagnosis ({time.time()-t0:.1f}s): {r.get_json()['error'][:90]}")
st = c.get('/api/aidiag', headers=H).get_json()['steps']; ok(st[0]['step'] == 'DNS' and any(x['step'] == 'TCP' and not x['ok'] for x in st), 'diagnostic steps (DNS ok, TCP fails)')
aicfg('luna-1'); jid = c.post('/api/analyze', json=dict(symbols=['EURUSD'], scope='daily', **{'async': True}), headers=H).get_json()['job']
for _ in range(40):
    jr = c.get('/api/aijob/' + jid, headers=H).get_json()
    if jr['status'] != 'pending': break
    time.sleep(0.25)
ok(jr['status'] == 'done' and jr['text'] == 'OK from luna', f'async analysis end-to-end {jr}')

# 12) هشدار EMA: انتخاب خودکار پلتفرم، پیدا کردن نماد و وضعیت تمیز
class FakeBE:
    name = 'MT5'
    def __init__(self): self.t = 1700000000
    def account(self): return dict(login=1, equity=1000.0)
    def symbols(self, allv): return ['EURUSD', 'GBPUSD.m']
    def symbol_info(self, sym): return dict(digits=5, spread=10, tick_value=1.0, tick_size=0.00001) if sym in ('EURUSD', 'GBPUSD.m') else None
    def candles(self, sym, tf, n):
        n = max(n, 3); base = self.t
        return 5, [[base + 14400 * i, 1.1000, 1.1005, 1.0995, 1.1000] for i in range(n)]
B.BACKENDS['mt5'] = FakeBE(); B.SYM_MAP.clear()
alerts = []; B.tg_send = lambda *a, **k: alerts.append(a[0]) or True
B.EMA_CFG.update(B._ema_merge(dict(enabled=True, platform='mt4', fallback=True, symbols='EURUSD_o,GBPUSD_o', fast=5, slow=10, buffer_on=False, tfs=dict(h1=dict(f=False, s=False), h4=dict(f=True, s=False), d1=dict(f=False, s=False), w1=dict(f=False, s=False)))))
B.EMA_STATE['init'] = False; B.EMA_STATE['sent'].clear(); B.EMA_SEEN.clear()
B.BACKENDS['mt4'].online = lambda: False      # MT4 وصل نیست
B.ema_scan_once()
ok(B.EMA_STATUS['state'] == 'fallback' and B.EMA_STATUS['platform'] == 'MT5' and B.EMA_STATUS['scanned'] == 2, f"MT4 offline -> falls back to MT5 {B.EMA_STATUS}")
ok(B.EMA_ERR == {} and B.SYM_MAP[('MT5', 'GBPUSD_o')][1] == 'GBPUSD.m' and B.SYM_MAP[('MT5', 'EURUSD_o')][1] == 'EURUSD', f'symbol names mapped across platforms {B.EMA_ERR}')
B.BACKENDS['mt5'].t += 14400; B.EMA_SEEN.clear(); B.ema_scan_once()
ok(len(alerts) == 2 and 'EURUSD_o' in alerts[0], f'alerts sent after baseline (key keeps your symbol name): {len(alerts)}')
B.EMA_SEEN.clear(); B.ema_scan_once(); ok(len(alerts) == 2, 'same candle never alerts twice')
B.BACKENDS['mt5'].account = lambda: None; B.EMA_ERR['X'] = 'stale'; B.ema_scan_once()
ok(B.EMA_STATUS['state'] == 'offline' and B.EMA_ERR == {} and 'وصل نیست' in B.EMA_STATUS['msg'], 'all platforms offline -> ONE clear status, no per-symbol error spam')
del B.BACKENDS['mt5']; B.BACKENDS['mt4'].online = type(B.BACKENDS['mt4']).online.__get__(B.BACKENDS['mt4']); B.EMA_CFG['enabled'] = False

# 13) SL/TP خودکار: ATR، حداقل فاصله‌ی بروکر، حافظه‌ی دائمی
B.tg_send = lambda *a, **k: True
B.AUTO_CFG['sltp'].update(enabled=True, sl_on=True, tp_on=True, sl_mode='atr', sl_val=2.0, tp_mode='rr', tp_val=2.0, atr_tf='h1', atr_n=14, symbols='')
B.AUTOSLTP_TRIES.clear(); B.AUTOSLTP_DONE.clear(); B.AUTOSLTP_NEXT.clear()
nowt = int(time.time()); state['ticks'] = [["EURUSD", 1.1000, 1.1002, nowt, 0.1]]
state['pos'] = [[401, 'EURUSD', 0, 0.1, 1.1000, 0, 0, 0.0, 0, nowt, 1.1000]]; time.sleep(0.4); cmds_seen.clear(); B.autosltp_step(); m = mods()
ok(len(m) == 1 and abs(float(m[0][1][1]) - 1.0980) < 1e-6 and abs(float(m[0][1][2]) - 1.1040) < 1e-6, f'ATR mode: SL=2xATR(10p)=20p, TP=RR2 ({m[0][1] if m else None})')
ok('mt4:401' in B.AUTOSLTP_DONE and '"mt4:401"' in open(os.path.join(B.BASE, 'sltp_done.json')).read(), 'done-list persisted to disk')
B.AUTOSLTP_TRIES.clear()   # شبیه ری‌استارت: حافظه‌ی دائمی هنوز هست
state['pos'] = [[401, 'EURUSD', 0, 0.1, 1.1000, 0, 0, 0.0, 0, nowt, 1.1000]]; time.sleep(0.3); cmds_seen.clear(); B.autosltp_step()
ok(len(mods()) == 0, 'SL removed by user is NOT re-added again (persistent memory)')
B.AUTOSLTP_DONE.clear(); B.AUTO_CFG['sltp'].update(sl_mode='pips', sl_val=2.0, tp_mode='pips', tp_val=3.0)
state['pos'] = [[402, 'EURUSD', 0, 0.1, 1.1000, 0, 0, 0.0, 0, nowt, 1.1000]]; time.sleep(0.3); cmds_seen.clear(); B.autosltp_step(); m = mods()
ok(len(m) == 1 and abs(1.1000 - float(m[0][1][1]) - 0.00044) < 1e-6, f'distance below broker Stops Level+spread is clamped to 4.4p ({1.1000-float(m[0][1][1]) if m else None})')
r = c.post('/api/auto', json=dict(B.AUTO_CFG, sltp=dict(B.AUTO_CFG['sltp'], sl_mode='atr', atr_tf='m5')), headers=H); ok(r.status_code == 400, 'invalid ATR timeframe rejected')
B.AUTO_CFG['sltp']['enabled'] = False
# Backups are protected, recoverable and atomically replaced.
backup = dict(app='fxchart', v=1, t=1, data={'fx_set': '{}', 'push_sub': 'private', 'lk_pin': 'test', 'lk_bio': 'local'})
ok(c.post('/api/sync', json=backup).status_code == 401, 'snapshot requires authentication')
ok(c.post('/api/sync', json=backup, headers=H).status_code == 200, 'valid snapshot saved')
ok(c.post('/api/sync', json={'app': 'fxchart'}, headers=H).status_code == 400, 'malformed backup rejected')
days = c.get('/api/sync?days=1', headers=H).get_json()['days']
ok(len(days) == 1 and days[0] == time.strftime('%Y%m%d'), 'daily recovery index')
ok(c.get('/api/sync?day=2026', headers=H).status_code == 400, 'invalid day rejected')
ok(c.get('/api/sync?day='+days[0], headers=H).get_json()['data']=={'fx_set':'{}'}, 'daily restore excludes push keys')
ok(c.get('/api/sync', headers=H).get_json()['t']==1,'invalid snapshot cannot replace latest')
for i in range(1,32):
    with open(os.path.join(tmp,'sync',f'day-200001{i:02d}.json'),'w') as f:
        f.write('{}')
c.post('/api/sync', json=backup, headers=H)
ok(len(c.get('/api/sync?days=1', headers=H).get_json()['days']) == 30, 'only 30 newest days retained')
# Version 81, no connection to a terminal.
now81=B.datetime(2026, 3, 4, 12, tzinfo=B.TEHRAN)
class History81:
    def __init__(self):
        self.rows=[]
        self.live=[]
    def positions(self):
        return self.live,[]
    def history(self, start, end):
        return self.rows
f81=History81()
r81=dict(weekly_on=True,weekly_pct=5,streak_n=3,streak_on=True)
def reason81(floating=0):
    return B._period_guard81(f81,r81,dict(balance=1000,profit=floating),now81)
def fill81(i,n,age=0):
    return dict(pos=i,entry=1,profit=n,time=int(now81.timestamp())-age,ticket=i)
ok('هفتگی' in reason81(-50),'weekly includes floating at threshold')
f81.rows=[fill81(1,-100,4*86400)]
ok(reason81() is None,'prior week excluded')
f81.rows=[fill81(1,-1,50),fill81(1,-1,40),fill81(2,-1,30),fill81(3,-1,20)]
ok('متوالی' in reason81(),'losing streak threshold')
f81.live=[dict(ticket=3)]
ok(reason81() is None,'open partial positions not counted')
f81.live=[]
f81.rows.append(fill81(4,5))
ok('متوالی' in reason81(),'a later win does not lift the same-day lock')
f81.rows=[fill81(1,-1,50),fill81(2,-1,40),fill81(3,5,30),fill81(4,-1,20)]
ok(reason81() is None,'a win before the limit breaks the losing streak')
f81.rows=[fill81(i,-1,86400) for i in range(3)]
ok(reason81() is None,'streak resets at midnight')
f81.rows=[fill81(1,-54,86400)]
ok('هفتگی' in reason81(),'weekly realized losses')
f81.rows=None
ok(reason81() is not None,'history errors block protected orders')
ok(c.post('/api/auto',json=dict(rules=dict(streak_n=1.5)),headers=H).status_code==400,'reject fractional streak')
# 82: isolated target plan state. No broker connection.
class Sim82:
    name = 'MT4'
    def __init__(self):
        self.p=dict(ticket=812,symbol="EURUSD",lots=.1,time=1234,price=1.1,tp=1.15,side="B")
        self.acc=dict(login=42,server='test',demo=True,algo=True)
        self.mid=1.101
        self.orders=[]
        self.fail=False
    def account(self): return self.acc
    def positions(self): return [self.p], []
    def tick(self,s): return dict(time=time.time(),bid=self.mid,ask=self.mid+.0001)
    def symbol_info(self,s):return dict(volume_min=.01,volume_step=.01,digits=5)
    def close(self,ticket,volume):
        self.orders.append((ticket,volume))
        if self.fail:raise TimeoutError()
        self.p["lots"]=round(self.p["lots"]-volume,8)
stop = True
time.sleep(.2)
sim=Sim82()
B.BACKENDS['mt4']=sim
h82={**H,'X-Account':'42'}
arm=dict(ticket=812,lots=.1,identity=B._identity82(sim.p),server='test',demo=True,action='arm',
         targets=[dict(price=1.11,pct=30),dict(price=1.12,pct=70)])
post82=lambda **kw:c.post('/api/targets',json={**arm,**kw},headers=h82)
ok(post82(targets=[dict(price=1.11,pct=25)]).status_code==400,'reject off-step partial volume')
ok(post82(targets=[dict(price=1.11,pct=60),dict(price=1.13,pct=50)]).status_code==400,'reject exit over 100%')
ok(post82(targets=[dict(price=1.16,pct=30)]).status_code==400,'reject beyond broker TP')
ok(post82(lots=.2).status_code==409 and post82(demo=False).status_code==409,'bind to exact account and volume')
ok(post82().status_code==200 and post82().status_code==409,'arm once only')
B.targets_step82()
ok(not sim.orders,'no exit before target')
sim.mid=1.111
B.targets_step82();B.targets_step82()
ok(sim.orders==[(812,.03)] and sim.p["lots"]==.07,'one first partial')
sim.mid=1.124
B.targets_step82()
ok(sim.orders==[(812,.03),(812,.07)] and not B.TARGETS82,'remaining volume and clear')
sim.p["lots"]=.1;sim.mid=1.101
post82();sim.acc["login"]=100;sim.mid=1.12
B.targets_step82();sim.acc["login"]=42;B.targets_step82()
ok(len(sim.orders)==2 and next(iter(B.TARGETS82.values()))['state']=='paused','pause after account switch')
ok(post82(action='cancel').status_code==200,'cancel plan')
sim.mid=1.101;post82();sim.mid=1.12;sim.fail=True
B.targets_step82();B.targets_step82()
ok(len(sim.orders)==3,'no retry after ambiguous exit')
post82(action='cancel');sim.fail=False;sim.p.update(side='S',tp=1.05);sim.mid=1.099
ok(post82(identity=B._identity82(sim.p),targets=[dict(price=1.09,pct=50)]).status_code==200,'arm short')
sim.mid=1.089;B.targets_step82()
ok(sim.orders[-1]==(812,.05),'sell closes on ask')
r81.update(pause_minutes=5)
f81.rows=[fill81(i,-1,30+i) for i in range(3)]
ok(reason81() is not None,'temporary pause active')
f81.rows=[fill81(i,-1,360+i) for i in range(3)]
ok(reason81() is None,'temporary pause expires')
ok(c.post('/api/max_spread',json=dict(quote_seconds=8,enabled=False),headers=h82).status_code==200,'set quote guard')
ok(bool(B._check_spread_guard('EURUSD',{},dict(time=time.time()-15))),'stale terminal price blocked')
ok(c.post('/api/max_spread',json=dict(quote_seconds=-3),headers=h82).status_code==400,'reject negative age')
stop = True; shutil.rmtree(tmp, ignore_errors=True)

print('ALL BRIDGE TESTS PASSED')
