"""تست E2E معامله روی چارت و پنل معامله (چند معامله‌ی باز). اجرا: python tests/e2e/trading.py"""
import os,re,json
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP='file://'+os.path.abspath(os.path.join(HERE,'..','..','app','index.html'))
SETUP=re.search(r'SETUP="""(.*?)"""',open(os.path.join(HERE,'trade_shot.py'),encoding='utf-8').read(),re.S).group(1)
errs=[];bad=[]
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m)
    if not c: bad.append(m)
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={'width':390,'height':844})
    pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.route('**/cdnjs.cloudflare.com/**',lambda r:r.fulfill(body=open(os.path.join(HERE,'stub_lw.js')).read(),content_type='application/javascript'))
    pg.route('http*://**',lambda r: r.abort() if 'cdn' not in r.request.url else r.continue_())
    pg.goto(APP); pg.wait_for_timeout(1200)
    pg.evaluate(SETUP); pg.wait_for_timeout(500)
    # --- چارت خلوت ---
    n=pg.evaluate("document.querySelectorAll('.m52pill').length"); ok(n==4,f'{n} pills for the 4 other positions of this symbol (GBPUSD excluded)')
    ys=sorted(pg.evaluate("[...document.querySelectorAll('.m52pill')].filter(e=>e.style.display!=='none').map(e=>parseFloat(e.style.top))"))
    ok(all(b-a>=25 for a,b in zip(ys,ys[1:])),f'pills never overlap (gaps {[round(b-a) for a,b in zip(ys,ys[1:])]})')
    ok(pg.evaluate("GH.items.length>0&&GH.items.every(i=>i.k==='en')"),'other positions draw ONLY an entry line by default (no SL/TP clutter)')
    ok(pg.evaluate("GH.items.every(i=>i.line.options().axisLabelVisible===false)"),'entry lines have no axis label')
    pg.evaluate("M52.all=true"); pg.wait_for_timeout(300)
    ok(pg.evaluate("GH.items.some(i=>i.k==='sl')&&GH.items.some(i=>i.k==='tp')"),'toggle shows SL/TP of all positions on demand'); pg.evaluate("M52.all=false"); pg.wait_for_timeout(300)
    ok(pg.evaluate("document.getElementById('plchip').textContent.includes('▲4')&&document.getElementById('plchip').textContent.includes('▼2')"),'summary chip shows buy/sell counts')
    # انتخاب با لمس قرص
    pg.click('.m52pill[data-t="1002"]'); pg.wait_for_timeout(300)
    ok(pg.evaluate("LPOS.ticket")==1002,'tapping a pill selects that position')
    ok(pg.evaluate("document.querySelectorAll('.m52pill[data-t=\"1002\"]').length")==0 and pg.evaluate("document.querySelectorAll('.m52pill').length")==4,'selected position moves from pill to SL/TP tags')
    # --- پنل مدیریت ---
    pg.evaluate("openTrade()"); pg.wait_for_timeout(400)
    ok(pg.evaluate("!!document.querySelector('.t52card')&&!!document.getElementById('tcp')&&!!document.getElementById('thf')&&!!document.querySelector('[data-be=\"0\"]')&&!!document.querySelector('[data-tr]')&&!!document.getElementById('tca')"),'manage panel: card + all actions present')
    ok(pg.evaluate("document.querySelectorAll('.t52chips button').length")==5,'position chips for every position of the symbol')
    ok(pg.evaluate("document.getElementById('t52pl').textContent")=='+44.00$','card shows live P/L of the selected position')
    ok(pg.evaluate("!document.getElementById('tplay')"),'no replay buttons in live mode')
    pg.click('.t52chips button[data-pt="1003"]'); pg.wait_for_timeout(300)
    ok(pg.evaluate("LPOS.ticket")==1003 and 'SELL' in pg.inner_text('.t52side'),'chip switches selected position (SELL card)')
    # ریسک‌فری و بستن نصف: باید با mt جعلی درست صدا زده شوند
    pg.evaluate("window.__calls=[];window.confirm=()=>true;window.alert=()=>{};mt=async(p,b)=>{window.__calls.push([p,b]);return {ticket:9,comment:'ok'}}")
    pg.click('#thf'); pg.wait_for_timeout(300)
    c=pg.evaluate("window.__calls"); ok(any(x[0]=='/api/close' and x[1].get('volume') for x in c),f'half close sends /api/close with volume {c[:1]}')
    # --- سفارش جدید ---
    pg.click('#tnw'); pg.wait_for_timeout(300)
    ok(pg.evaluate("!!document.getElementById('tbuy')&&!!document.getElementById('tsell')&&document.querySelectorAll('[data-lp]').length")==5,'new order: Buy/Sell + 5 lot presets')
    pg.click('[data-lp="0.5"]'); ok(abs(pg.evaluate("DRAFT.lots")-0.5)<1e-9 and pg.evaluate("document.getElementById('tlot').value")=='0.5','lot preset sets lots')
    pg.evaluate("window.__calls=[]"); pg.click('#tbuy'); pg.wait_for_timeout(500)
    o=[x for x in pg.evaluate("window.__calls") if x[0]=='/api/order']
    ok(len(o)==1 and o[0][1]['side']=='B' and o[0][1]['lots']==0.5 and o[0][1]['sl']>0 and o[0][1].get('cid'),f'BUY order payload ok {o[0][1] if o else None}')
    pg.evaluate("openTrade()") if pg.evaluate("document.getElementById('trd').style.display")!='block' else None
    # دوبار لمس سریع: فقط یک سفارش
    pg.evaluate("window.__calls=[];NEWT=true;mkDraft();buildTrade();window.mt=async(p,b)=>{window.__calls.push([p,b]);await new Promise(r=>setTimeout(r,300));return {ticket:10,comment:'ok'}}")
    pg.evaluate("document.getElementById('tsell').click();document.getElementById('tsell')&&document.getElementById('tsell').click()"); pg.wait_for_timeout(700)
    ok(len([x for x in pg.evaluate("window.__calls") if x[0]=='/api/order'])==1,'double tap sends a single order')
    # قالب‌بندی سفارش در انتظار
    pg.evaluate("NEWT=false;MTSIG='';syncLpos();buildTrade()"); pg.wait_for_timeout(200)
    t=pg.evaluate("document.getElementById('tpl').innerText"); ok(not re.search(r'\d\.\d{7,}',t),f'pending order price formatted ({t.strip()[:40]})')
    # صفحه‌ی کامل سفارش
    pg.evaluate("closeTrade();NEWT=true;mkDraft();openTP()"); pg.wait_for_timeout(500)
    ok(pg.evaluate("getComputedStyle(document.querySelector('.tpact')).position")=='sticky','full order page: Buy/Sell bar is sticky')
    ok(pg.evaluate("document.querySelectorAll('#tplpr [data-lp]').length")==5,'full order page: 5 lot presets')
    pg.click('#tplpr [data-lp="0.1"]'); pg.wait_for_timeout(100)
    ok(abs(pg.evaluate("DRAFT.lots")-0.1)<1e-9 and pg.evaluate("document.getElementById('tplot').value")=='0.1','preset sets lots on full page')
    pg.evaluate("buildTP()"); ok(pg.evaluate("document.querySelectorAll('#tplpr').length")==1,'rebuild does not duplicate presets')
    # مدیریت خودکار برای هر معامله
    pg.evaluate("closeTrade();window.__skips=[];window.mtTO=async(p)=>({enabled:true,cfg:{enabled:true,be_on:true,be_mode:'pips',be_val:20,be_lock:1,tr_on:true,tr_mode:'pips',tr_start:30,tr_dist:15,tr_step:1,tr_after_be:true,symbols:'',notify:true},tickets:{1001:{be:false,skip:false}}});window.mtPost=async(p,b)=>{window.__skips.push([p,b]);return {ok:1}};0")
    pg.evaluate("SELT=1001;NEWT=false;syncLpos();openTrade()"); pg.wait_for_timeout(800)
    txt=pg.inner_text('#t52auto'); ok('ریسک‌فری در +20 پیپ' in txt and 'تریلینگ 15p' in txt,f'per-position auto status: {txt.strip()[:80]!r}')
    pg.evaluate("document.querySelector('#t52auto [data-am=skip]').click()"); pg.wait_for_timeout(400)
    sk=pg.evaluate("window.__skips[0]"); ok(sk and sk[0]=='/api/manage/skip' and sk[1]['ticket']==1001 and sk[1]['skip']==True,'toggle sends /api/manage/skip')
    b.close()
print('PAGE ERRORS:',errs)
raise SystemExit(1 if bad or errs else 0)
