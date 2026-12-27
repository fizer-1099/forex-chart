"""تست E2E ژورنال، مرکز ریسک و Replay. اجرا: python tests/e2e/panels.py"""
import os,re
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
from browser_fixture import load_app, launch
errs=[];bad=[]
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m)
    if not c: bad.append(m)
DEALS="""[
 {ticket:1,pos:100,time:1700000000,symbol:'EURUSD',side:'B',entry:0,lots:0.2,price:1.10,profit:0,comm:-1,swap:0,fee:0},
 {ticket:2,pos:100,time:1700003600,symbol:'EURUSD',side:'S',entry:1,lots:0.1,price:1.101,profit:10,comm:-0.5,swap:0,fee:0,reason:5},
 {ticket:3,pos:100,time:1700007200,symbol:'EURUSD',side:'S',entry:1,lots:0.1,price:1.102,profit:20,comm:-0.5,swap:-0.2,fee:0,reason:5},
 {ticket:4,pos:101,time:1700010000,symbol:'XAUUSD',side:'S',entry:0,lots:0.1,price:2000,profit:0,comm:-1,swap:0,fee:0},
 {ticket:5,pos:101,time:1700013600,symbol:'XAUUSD',side:'B',entry:1,lots:0.1,price:2005,profit:-50,comm:0,swap:0,fee:0,reason:4},
 {ticket:6,pos:102,time:1700090000,symbol:'GBPUSD',side:'B',entry:0,lots:0.1,price:1.25,profit:0,comm:-1,swap:0,fee:0},
 {ticket:7,pos:102,time:1700093600,symbol:'GBPUSD',side:'S',entry:1,lots:0.1,price:1.26,profit:100,comm:0,swap:0,fee:0},
 {ticket:8,pos:103,time:1700100000,symbol:'USDJPY',side:'S',entry:1,lots:0.1,price:150,profit:-5,comm:0,swap:0,fee:0}
]"""
with sync_playwright() as p:
    b=launch(p); pg=b.new_page(service_workers="block",viewport={'width':390,'height':844})
    pg.on('pageerror',lambda e:errs.append(e.stack or str(e)))
    load_app(pg); pg.wait_for_timeout(1200)
    # ---------- ژورنال: محاسبات ----------
    r=pg.evaluate("(()=>{const T=jBuild(%s),S=jStats(T,10000);return{n:T.length,sides:T.map(t=>t.side).join(''),nets:T.map(t=>+t.net.toFixed(2)),lots:T.map(t=>t.lots),why:T.map(t=>t.why).join('|'),net:+S.net.toFixed(2),pf:+S.pf.toFixed(3),wr:+S.wr.toFixed(1),dd:+S.dd.toFixed(2),mw:S.mw,ml:S.ml,longs:S.longs,shorts:S.shorts,exp:+S.exp.toFixed(3)}})()"%DEALS)
    ok(r['n']==4,f"4 trades built from 8 deals (partial closes merged, missing entry handled): {r['n']}")
    ok(r['nets']==[27.8,-51,99,-5],f"net per trade incl. commission/swap {r['nets']}")
    ok(r['lots']==[0.2,0.1,0.1,0.1] and r['sides']=='BSBB','lots and sides (missing-entry deal infers BUY from SELL exit)')
    ok(r['why']=='TP|SL||' ,f"exit reasons {r['why']}")
    ok(r['net']==70.8 and r['wr']==50.0 and abs(r['pf']-(126.8/56))<0.01,f"net/winrate/profit factor {r['net']} {r['wr']} {r['pf']}")
    ok(r['mw']==1 and r['ml']==1 and r['dd']>=51 and r['longs']==3 and r['shorts']==1,f"streaks, drawdown, long/short {r['mw']},{r['ml']},{r['dd']}")
    # ---------- ژورنال: رابط ----------
    pg.evaluate("MT5.ok=true;MT5.pf='mt5';MT5.url='http://x';MT5.tok='t';MT5.acc={balance:10071.8,equity:10071.8,profit:0,currency:'USD',demo:true,platform:'MT5',max_lot:5};window.__deals=%s;window.mtTO=async(p,ms)=>{if(/history/.test(p))return window.__deals;if(/auto/.test(p))return {cfg:window.__cfg};return []}"%DEALS)
    pg.evaluate("document.querySelector('[data-p=jr]').click()"); pg.wait_for_timeout(500)
    ok(pg.evaluate("getComputedStyle(document.getElementById('m56')).display")=='block','journal sheet opens from the Journal button')
    ok('+70.80' in pg.inner_text('.m56hero'),'hero shows net P/L from live account history')
    ok(pg.evaluate("document.querySelectorAll('.m56t').length")==4 and pg.evaluate("document.querySelectorAll('.m56c').length")>=12,'trade list and stat cards rendered')
    pg.locator('.m56t').first.click()
    pg.fill('#nt81','ورود عالی')
    pg.fill('#strat81','برگشت')
    pg.click('#saveMeta81')
    ok(pg.evaluate("Object.values(JSON.parse(localStorage.getItem('fx_jnotes')||'{}')).some(t=>t.note==='ورود عالی'&&t.strategy81==='برگشت')"),'note and strategy saved for a live trade')
    pg.locator('.m56t').first.click()
    ok(pg.input_value('#nt81')=='ورود عالی','saved trade fields reopen')
    pg.click('#saveMeta81')
    pg.evaluate("document.querySelector('[data-tab=wd]').click()"); ok(pg.evaluate("document.querySelectorAll('.m56b').length")>=1,'weekday breakdown')
    pg.screenshot(path='/tmp/shot_journal.png')
    pg.evaluate("trades.length=0;trades.push({side:'B',entry:1.1,exit:1.101,pips:10,pnl:10,xt:1700000000,why:'TP'},{side:'S',entry:1.1,exit:1.102,pips:-20,pnl:-20,xt:1700090000,why:'SL'});document.querySelector('#m56 [data-src=rp]').click()"); pg.wait_for_timeout(300)
    ok(pg.evaluate("document.querySelectorAll('.m56t').length")==2 and '-10.00' in pg.inner_text('.m56hero').replace('−','-'),'Replay source works')
    pg.evaluate("document.getElementById('m56x').click()")
    # ---------- مرکز ریسک ----------
    pg.evaluate("MT5.pos=[{ticket:1,symbol:MT5S(SYM),side:'B',lots:0.1,price:1.1000,sl:1.0950,tp:1.11,profit:-5,current:1.0995},{ticket:2,symbol:MT5S(SYM),side:'B',lots:0.2,price:1.1000,sl:1.1010,tp:1.12,profit:20,current:1.1010},{ticket:3,symbol:'GBPUSD',side:'S',lots:0.1,price:1.25,sl:0,tp:0,profit:3,current:1.2497}]")
    ex=pg.evaluate("m57Exposure(MT5.pos,10000)")
    ok(abs(ex['risk']-(0.0050*(-5/(1.0995-1.1000))))<0.01 and ex['noSL']==1 and ex['lock']>0,f"exposure: risk={ex['risk']:.2f}, noSL={ex['noSL']}, locked={ex['lock']:.2f}")
    pg.evaluate("window.__cfg={sltp:{enabled:false},trade:{enabled:false,tfs:{h1:false}},rules:{enabled:true,max_open_on:true,max_open:5,daily_loss_on:true,daily_loss_pct:5,weekly_on:false,weekly_pct:5,streak_on:false,streak_n:3,max_risk_on:true,max_risk_pct:2,apply_manual:false},manage:{enabled:false,be_on:true,be_mode:'pips',be_val:20,be_lock:1,tr_on:false,tr_mode:'pips',tr_start:30,tr_dist:15,tr_step:1,tr_after_be:true,symbols:'',notify:true}};window.__posts=[];window.mtPost=async(p,b)=>{window.__posts.push([p,JSON.parse(JSON.stringify(b))]);return {ok:1}};0")
    pg.evaluate("document.querySelector('[data-p=rk]').click()"); pg.wait_for_timeout(700)
    ok(pg.evaluate("getComputedStyle(document.getElementById('m57')).display")=='block','risk center opens from the Risk button')
    ok(pg.evaluate("document.querySelectorAll('#m57 .m56c').length")==4 and '⚠ 1' in pg.inner_text('#m57'),'live dashboard (warns about position without SL)')
    pg.evaluate("SYMI={vmin:.01,vmax:100,vstep:.01};PV=10;document.getElementById('c_bal').value=10000;document.getElementById('c_rk').value=1;document.getElementById('c_sl').value=20;document.getElementById('c_bal').dispatchEvent(new Event('input'))")
    ok('0.50 lot' in pg.inner_text('#c_out'),'calculator: 1% of 10000 with 20 pip SL = 0.50 lot')
    pg.click('#m57 [data-rk="2"]'); ok('1.00 lot' in pg.inner_text('#c_out'),'risk chip 2% -> 1.00 lot')
    pg.click('#c_save'); pg.wait_for_timeout(300)
    ok(pg.evaluate("document.getElementById('rkp').value")=='2' and pg.evaluate("JSON.parse(localStorage.getItem('fx_rk')).rkp")=='2','calculator saves into the shared risk settings')
    pg.check('#r_wk');pg.check('#r_ls');pg.fill('#r_n','4');pg.fill('#r_pct','3.5')
    pg.evaluate("document.getElementById('r_mov').value=3;document.getElementById('r_man').checked=true"); pg.click('#r_save'); pg.wait_for_timeout(300)
    po=pg.evaluate("window.__posts[0]")
    ok(po[1]['rules']['weekly_on'] and po[1]['rules']['weekly_pct']==3.5 and po[1]['rules']['streak_on'] and po[1]['rules']['streak_n']==4,'new limits submitted to the simulated bridge')
    ok(po and po[0]=='/api/auto' and po[1]['rules']['max_open']==3 and po[1]['rules']['apply_manual'] and 'sltp' in po[1] and 'trade' in po[1],'rules saved with the FULL config (sltp/trade preserved)')
    ok(pg.evaluate("!!document.getElementById('g_on')&&!!document.getElementById('g_bem')&&!!document.getElementById('g_trd')"),'auto-management settings visible in risk center')
    pg.evaluate("window.__posts.length=0;document.getElementById('g_on').checked=true;document.getElementById('g_bem').value='rr';document.getElementById('g_bev').value=0.8;document.getElementById('g_tr').checked=true;document.getElementById('g_trd').value=12;document.getElementById('g_sy').value='EURUSD, XAUUSD'"); pg.click('#g_save'); pg.wait_for_timeout(300)
    po=pg.evaluate("window.__posts[0]")
    ok(po and po[1]['manage']['enabled'] and po[1]['manage']['be_mode']=='rr' and po[1]['manage']['be_val']==0.8 and po[1]['manage']['tr_on'] and po[1]['manage']['tr_dist']==12 and po[1]['manage']['symbols']=='EURUSD, XAUUSD' and 'rules' in po[1] and 'sltp' in po[1],'auto-management saved with the full config')
    pg.screenshot(path='/tmp/shot_risk.png')
    pg.evaluate("document.getElementById('m57x').click()")
    # ---------- Replay ----------
    pg.evaluate("MT5.ok=false;window.confirm=()=>true"); pg.wait_for_timeout(200)
    ok('Replay غیرفعال' in pg.inner_text('#rpcard'),'replay card idle message')
    pg.evaluate("document.querySelector('[data-p=rp]').click()"); pg.wait_for_timeout(100)
    pg.evaluate("document.getElementById('rstart').click()"); pg.wait_for_timeout(300)
    i0=pg.evaluate("rp.i"); ok(pg.evaluate("rp.on")==True and 'زمان' in pg.inner_text('#rpcard'),'replay starts; status card shows time/equity')
    pg.evaluate("document.querySelector('[data-j=\"5\"]').click()"); pg.wait_for_timeout(500)
    ok(pg.evaluate("rp.i")>i0,f'jump +5 candles advances replay ({i0} -> {pg.evaluate("rp.i")})')
    pg.evaluate("document.querySelector('[data-sp=\"100\"]').click()"); ok(pg.evaluate("document.getElementById('rspd').value")=='100','speed chip sets speed')
    ok(pg.evaluate("getComputedStyle(document.getElementById('rbuy')).display!=='none'&&!document.getElementById('rbuy').disabled"),'buy/sell buttons visible in the panel')
    pg.evaluate("document.getElementById('rbuy').click()"); pg.wait_for_timeout(200)
    ok(pg.evaluate("!!rp.pos")==True and 'خرید' in pg.inner_text('#rpcard'),'open trade shown in the card')
    pg.keyboard.press('Space'); pg.wait_for_timeout(200); ok(pg.evaluate("!!rp.timer")==True,'Space starts playback')
    pg.evaluate("document.getElementById('rclose').click()"); pg.wait_for_timeout(300)
    ok(pg.evaluate("!rp.timer")==True,'auto-pause when a trade closes')
    pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(100)
    pg.screenshot(path='/tmp/shot_replay.png')
    b.close()
print('PAGE ERRORS:',errs)
raise SystemExit(1 if bad or errs else 0)
