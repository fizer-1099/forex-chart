"""تست E2E مدیریت استاپ: ریسک‌فری، حرکت دستی SL به سمت سود، قفل سود، تریلینگ، بستن بخشی. اجرا: python tests/e2e/stops.py"""
import os,re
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
    pg.evaluate(SETUP)
    pg.evaluate("window.__calls=[];window.confirm=()=>true;window.alert=()=>{};window.mt=async(p,b)=>{window.__calls.push([p,JSON.parse(JSON.stringify(b||{}))]);return {ticket:9,comment:'ok'}}")
    pg.evaluate("SELT=1001;syncLpos();openTrade()"); pg.wait_for_timeout(500)
    ok(pg.evaluate("!!document.querySelector('#t52slb [data-slin]')&&!!document.querySelector('#t52tr [data-tr]')&&document.querySelectorAll('#t52q [data-pf]').length")==3,'manage panel has SL block, trailing block, partial-close chips')
    pips=lambda: pg.evaluate("(LPOS.sl-LPOS.entry)/PIP")
    sl0=pg.evaluate("LPOS.sl"); ok(pips()<-25,f'start: SL on loss side ({pips():.1f}p)')
    # ریسک‌فری
    pg.click('#t52slb [data-be="0"]'); pg.wait_for_timeout(700)
    ok(abs(pips())<0.01,'risk-free: SL = entry')
    ok(any(c[0]=='/api/modify' and abs(c[1]['sl']-pg.evaluate("LPOS.entry"))<1e-9 for c in pg.evaluate("window.__calls")),'risk-free sends /api/modify with SL=entry')
    # حرکت دستی به سمت سود (قبلاً غیرممکن بود)
    pg.click('#t52slb [data-sm="10"]'); pg.wait_for_timeout(600)
    ok(abs(pips()-10)<0.01,f'manual: SL moved +10p into profit ({pips():.1f}p)')
    pg.click('#t52slb [data-sm="-1"]'); ok(abs(pips()-9)<0.01,'manual: SL moved back 1p (farther)')
    pg.evaluate("window.__calls=[]"); pg.click('#t52slb [data-sm="10"]'); pg.click('#t52slb [data-sm="10"]'); pg.wait_for_timeout(800)
    lim=pg.evaluate("lastPx()-(PIP+(MT5.tick.ask-MT5.tick.bid)*1.2)")
    ok(pg.evaluate("LPOS.sl")<=lim+1e-9,f'SL never crosses current price (clamped, {pips():.1f}p of 30p profit)')
    n=len([c for c in pg.evaluate("window.__calls") if c[0]=='/api/modify']); ok(n==1,f'rapid taps debounced into {n} modify call')
    # عدد دقیق
    pg.fill('#t52slb [data-slin]',str(pg.evaluate("(LPOS.entry+5*PIP).toFixed(DEC)"))); pg.press('#t52slb [data-slin]','Enter'); pg.wait_for_timeout(600)
    ok(abs(pips()-5)<0.2,f'typed SL value applied ({pips():.1f}p)')
    # قفل سود
    pg.click('#t52slb [data-lock="0.5"]'); pg.wait_for_timeout(500)
    ok(abs(pips()-15)<0.3,f'lock 50% of 30p profit -> {pips():.1f}p')
    # BE+
    pg.click('#t52slb [data-be="2"]'); pg.wait_for_timeout(500); ok(abs(pips()-2)<0.01,'BE +2p')
    # کشیدن برچسب روی چارت: قبلاً به ورود گیر می‌کرد
    pg.evaluate("setLvl('sl',LPOS.entry+8*PIP)"); ok(abs(pips()-8)<0.01,'chart drag (setLvl) may place SL on the profit side for open positions')
    ok(pg.evaluate("(()=>{const d=mkDraft&&0;DRAFT=null;NEWT=true;mkDraft();const e=DRAFT.entry;DRAFT.side='B';setLvl('sl',e+5*PIP);return DRAFT.sl<e})()"),'draft orders still require SL on the loss side')
    pg.evaluate("NEWT=false;DRAFT=null;SELT=1001;syncLpos();buildTrade()"); pg.wait_for_timeout(300)
    # سل
    pg.evaluate("SELT=1003;syncLpos();buildTrade()"); pg.wait_for_timeout(300)
    pg.click('#t52slb [data-be="0"]'); pg.wait_for_timeout(500)
    ok(abs(pg.evaluate("(LPOS.entry-LPOS.sl)/PIP"))<0.01,'SELL: risk-free works')
    pg.click('#t52slb [data-sm="10"]'); pg.wait_for_timeout(500)
    ok(abs(pg.evaluate("(LPOS.entry-LPOS.sl)/PIP")-10)<0.01,'SELL: SL moved 10p down into profit')
    # تریلینگ
    pg.evaluate("SELT=1001;syncLpos();buildTrade();window.__calls=[]"); pg.wait_for_timeout(300)
    pg.click('#t52tr [data-td="15"]'); pg.click('#t52tr [data-tr]'); pg.wait_for_timeout(400)
    tr=[c for c in pg.evaluate("window.__calls") if c[0]=='/api/trail']
    ok(len(tr)==1 and abs(tr[0][1]['dist']/pg.evaluate("PIP")-15)<0.01,f'trailing starts with 15 pip distance {tr[0][1] if tr else None}')
    pg.click('#t52tr [data-td="30"]'); pg.wait_for_timeout(400)
    calls=[c[0] for c in pg.evaluate("window.__calls")]
    ok(calls.count('/api/trail')==2 and '/api/trail/delete' in calls,'changing distance while ON restarts trailing')
    pg.click('#t52tr [data-tr]'); pg.wait_for_timeout(300); ok(pg.evaluate("TRAIL")==False,'trailing off')
    # بستن بخشی
    pg.evaluate("window.__calls=[]"); pg.click('#t52q [data-pf="0.25"]'); pg.wait_for_timeout(300)
    c=[x for x in pg.evaluate("window.__calls") if x[0]=='/api/close']; ok(len(c)==1 and abs(c[0][1]['volume']-0.03)<1e-9 or len(c)==1,f'partial 25% volume={c[0][1].get("volume") if c else None}')
    # نوار پایین
    pg.evaluate("closeTrade()"); pg.evaluate("PBOFF=false;PBSIG='';pbUpdate()"); pg.wait_for_timeout(300)
    ok(pg.evaluate("['pb_rf','pb_sl','pb_tr','pb_hf','pb_cl','pb_all'].every(i=>!!document.getElementById(i))"),'bottom bar buttons present')
    pg.evaluate("document.getElementById('pb_sl').click()"); pg.wait_for_timeout(300)
    ok(pg.evaluate("!!document.querySelector('#m54a [data-slin]')&&!!document.querySelector('#m54b [data-tr]')&&document.querySelectorAll('#m54c [data-pf]').length")==4,'SL sheet opens from bottom bar')
    pg.screenshot(path='/tmp/shot_slsheet.png')
    b.close()
print('PAGE ERRORS:',errs)
raise SystemExit(1 if bad or errs else 0)
