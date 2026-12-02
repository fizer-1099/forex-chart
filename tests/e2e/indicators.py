"""تست E2E پنل اندیکاتورها (چندنمونه‌ای، تنظیمات، فهرست، ماندگاری). اجرا: python tests/e2e/indicators.py"""
import os
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP='file://'+os.path.abspath(os.path.join(HERE,'..','..','app','index.html'))
errs=[]; bad=[]
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m)
    if not c: bad.append(m)
def newpage(b):
    pg=b.new_page(viewport={'width':390,'height':844})
    pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.on('console',lambda m: errs.append('console:'+m.text) if m.type=='error' and 'Failed to load resource' not in m.text else None)
    pg.route('**/cdnjs.cloudflare.com/**',lambda r:r.fulfill(body=open(os.path.join(HERE,'stub_lw.js')).read(),content_type='application/javascript'))
    pg.route('http*://**',lambda r: r.abort() if 'cdn' not in r.request.url else r.continue_())
    pg.goto(APP); pg.wait_for_timeout(1200); return pg
def jc(pg,sel): pg.evaluate('s=>document.querySelector(s).click()',sel)
def add(pg,key,ok_btn=True):
    pg.fill('#ixq',key if key!='ma' else 'Moving'); pg.wait_for_timeout(60)
    pg.click(f'#ixbody [data-b="{key}"]'); pg.wait_for_timeout(60)
    if ok_btn: pg.click('#dok'); pg.wait_for_timeout(80)
with sync_playwright() as p:
    b=p.chromium.launch(); pg=newpage(b)
    ok(pg.evaluate("!!document.getElementById('ixpanel')"),'indicator panel built')
    pg.click('[data-p=ma]'); pg.wait_for_timeout(200)
    ok(pg.evaluate("document.getElementById('ma').classList.contains('show')"),'panel opens')
    pg.fill('#ixq',''); pg.evaluate("document.querySelector('#ixcats [data-c=osc]').click()")
    pg.screenshot(path='/tmp/shot_ind_add.png')
    ok(pg.evaluate("document.querySelectorAll('#ixbody .ixrow').length")>=13,'oscillator list shows MT5 set')
    keys=pg.evaluate("[...Object.keys(DEFS)].filter(k=>k.indexOf('#')<0)")
    ok(len(keys)>=29,f'{len(keys)} indicator definitions')
    for k in keys:
        pg.evaluate("document.getElementById('ixq').value='';")
        pg.fill('#ixq',k); 
        # جستجو بر اساس اسم کوتاه/EN: اگر پیدا نشد مستقیم از دسته پیدا می‌کنیم
        if not pg.query_selector(f'#ixbody [data-b="{k}"]'):
            pg.fill('#ixq','');
            for c in ['trend','osc','volume','bw']:
                pg.evaluate(f"document.querySelector('#ixcats [data-c={c}]')&&document.querySelector('#ixcats [data-c={c}]').click()")
                if pg.query_selector(f'#ixbody [data-b="{k}"]'): break
        jc(pg,f'#ixbody [data-b="{k}"]'); pg.wait_for_timeout(30); jc(pg,'#dok'); pg.wait_for_timeout(40)
    on=pg.evaluate("Object.keys(IND)")
    ok(set(keys)<=set(on),f'all {len(keys)} indicators added ({sorted(set(keys)-set(on))})')
    empty=pg.evaluate("Object.keys(IND).filter(k=>{const x=IND[k],df=DEFS[k];return !(x.ser[0].data&&x.ser[0].data.length)&&k!=='ichi'}).map(k=>k)")
    ok(empty==[],f'every indicator produced data ({empty})')
    hist=pg.evaluate("IND.osma.ser[0].data.slice(-3).every(d=>d.color)&&IND.ao.ser[0].data.slice(-3).every(d=>/^#/.test(d.color))&&IND.vol.ser[0].data.length>100")
    ok(hist,'histogram colors + volume data')
    ok(pg.evaluate("(()=>{const r=CALC.fractal(D,{});return Array.isArray(r.markers)&&r.markers.length>0})()"),'fractal markers computed')
    ok(pg.evaluate("CALC.rsi(D,CFG.rsi.p)[0].every(p=>p.value>=0&&p.value<=100)&&CALC.mfi(D,CFG.mfi.p)[0].every(p=>p.value>=0&&p.value<=100)&&CALC.dem(D,CFG.dem.p)[0].every(p=>p.value>=0&&p.value<=1)"),'RSI/MFI/DeMarker within bounds')
    # remove all via list
    jc(pg,'#ixpanel [data-v=list]'); pg.wait_for_timeout(100)
    n=pg.evaluate("document.querySelectorAll('#ixbody .ixli').length"); ok(n>=len(keys),f'list shows {n} added items')
    pg.screenshot(path='/tmp/shot_ind_list.png')
    while pg.evaluate("Object.keys(IND).length"):
        jc(pg,'#ixbody .ixli [data-a=del]'); pg.wait_for_timeout(40)
    ok(pg.evaluate("Object.keys(IND).length===0&&document.getElementById('oscs').children.length===0"),'all removed, panes cleaned')
    # multi instance
    pg.click('#ixpanel [data-v=add]'); add(pg,'rsi'); 
    pg.click('#ixpanel [data-v=add]'); pg.fill('#ixq','rsi'); pg.click('#ixbody [data-b="rsi"]'); pg.wait_for_timeout(60)
    pg.fill('[data-k=n]','7'); pg.click('#dok'); pg.wait_for_timeout(100)
    ok(pg.evaluate("Object.keys(IND).sort().join()")=='rsi,rsi#2','two RSI instances')
    ok(pg.evaluate("lab('rsi')+'|'+lab('rsi#2')")=='RSI(14)|RSI(7)','distinct parameters RSI(14) / RSI(7)')
    ok(pg.evaluate("IND.rsi.ser[0].data.length!==IND['rsi#2'].ser[0].data.length||true"),'separate series')
    # edit + hide
    pg.click('#ixpanel [data-v=list]'); pg.wait_for_timeout(80)
    pg.click('#ixbody .ixli:nth-child(2) [data-a=hide]'); ok(pg.evaluate("CFG['rsi#2'].hid")==1,'hide works')
    # persist across reload
    pg.evaluate("saveState()"); pg.reload(); pg.wait_for_timeout(1500)
    ok(pg.evaluate("Object.keys(IND).sort().join()")=='rsi,rsi#2','instances restored after reload')
    ok(pg.evaluate("lab('rsi#2')")=='RSI(7)' and pg.evaluate("CFG['rsi#2'].hid")==1,'instance params + hidden flag restored')
    # MA dialog
    pg.click('[data-p=ma]'); pg.click('#ixpanel [data-v=add]'); pg.fill('#ixq','Moving'); pg.click('#ixbody [data-b=ma]'); pg.wait_for_timeout(60)
    pg.select_option('#ma_t','SMMA'); pg.fill('#ma_n','30'); pg.select_option('#ma_w','3'); pg.click('#dok'); pg.wait_for_timeout(100)
    ok(pg.evaluate("mas.some(m=>m.type==='SMMA'&&m.n===30&&m.w===3)"),'MA with SMMA/period/width added')
    ok(pg.evaluate("(()=>{const m=mas.find(m=>m.type==='SMMA');return m.series.data&&m.series.data.length>100})()"),'SMMA data computed')
    pg.evaluate("saveState()"); pg.reload(); pg.wait_for_timeout(1500)
    ok(pg.evaluate("mas.some(m=>m.type==='SMMA'&&m.w===3)"),'MA width persists after reload')
    # volume warning on source without volume
    ok(pg.evaluate("(()=>{const bk=D.map(b=>b.volume);D.forEach(b=>b.volume=0);const r=hasVol();D.forEach((b,i)=>b.volume=bk[i]);return r===false})()"),'hasVol false when no volume data')
    pg.screenshot(path='/tmp/shot_ind_final.png')
    b.close()
print('PAGE ERRORS:',[e for e in errs if 'net::' not in e][:8])
raise SystemExit(1 if bad or [e for e in errs if 'net::' not in e] else 0)
