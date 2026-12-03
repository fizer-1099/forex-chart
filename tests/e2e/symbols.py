"""تست E2E نمادها و لیست قیمت‌ها: گروه‌ها، ویرایش، جابجایی، دسته‌بندی. اجرا: python tests/e2e/symbols.py"""
import os,re
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP='file://'+os.path.abspath(os.path.join(HERE,'..','..','app','index.html'))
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
    ok(pg.evaluate("[catOfSym('EURUSD'),catOfSym('XAUUSD'),catOfSym('BTCUSD'),catOfSym('US30'),catOfSym('USOIL'),catOfSym('GBPJPY'),catOfSym('NAS100'),catOfSym('FOO')].join()")=='فارکس,فلزات,کریپتو,شاخص,انرژی,فارکس,شاخص,سایر','auto categories')
    pg.click('#symb'); pg.wait_for_timeout(300)
    ok(pg.evaluate("getComputedStyle(document.getElementById('m55')).display")=='block','symbols sheet opens from the symbol button')
    ok(pg.evaluate("document.querySelectorAll('#m55 [data-tab]').length")>=3,'tabs: favorites, my list, all')
    pg.screenshot(path='/tmp/shot_syms.png')
    # علاقه‌مندی
    s0=pg.evaluate("document.querySelector('#m55l .m55r').dataset.s")
    pg.click('#m55l .m55r [data-a=fav]'); pg.wait_for_timeout(100)
    ok(pg.evaluate("JSON.parse(localStorage.getItem('fx_groups'))[0].syms.includes('%s')"%s0),'star adds to favorites')
    # همه + دسته
    pg.click('#m55 [data-tab=all]'); pg.click('#m55 [data-cat="فلزات"]'); pg.wait_for_timeout(100)
    ok(pg.evaluate("[...document.querySelectorAll('#m55l .m55r')].every(r=>catOfSym(r.dataset.s)==='فلزات')&&document.querySelectorAll('#m55l .m55r').length>0"),'category filter in All tab')
    pg.fill('#m55q','xau'); ok(pg.evaluate("document.querySelectorAll('#m55l .m55r').length")>=1,'search works')
    pg.fill('#m55q','')
    # گروه جدید و افزودن
    pg.click('#m55ed'); pg.click('#m55 [data-tab=__new]'); pg.wait_for_timeout(200)
    pg.fill('input[style*="font-size: 16px"]','طلا و فلزات'); pg.keyboard.press('Enter'); pg.wait_for_timeout(200)
    ok(pg.evaluate("JSON.parse(localStorage.getItem('fx_groups')).some(g=>g.name==='طلا و فلزات')"),'new group created')
    pg.click('#m55 [data-tab=all]'); pg.click('#m55 [data-cat="فلزات"]')
    pg.click('#m55l .m55r [data-a=add]'); pg.wait_for_timeout(200)
    pg.click('.m55md button:has-text("طلا و فلزات")'); pg.wait_for_timeout(200)
    ok(pg.evaluate("JSON.parse(localStorage.getItem('fx_groups')).find(g=>g.name==='طلا و فلزات').syms.length")==1,'symbol added to the group')
    # جابجایی با کشیدن
    pg.evaluate("(()=>{const g=JSON.parse(localStorage.getItem('fx_groups')).find(g=>g.id==='my');g.syms=['EURUSD','GBPUSD','USDJPY','AUDUSD'];const all=JSON.parse(localStorage.getItem('fx_groups'));localStorage.setItem('fx_groups',JSON.stringify(all))})()")
    pg.reload(); pg.wait_for_timeout(1200); pg.click('#symb'); pg.wait_for_timeout(200)
    pg.click('#m55 [data-tab=my]'); pg.click('#m55ed'); pg.wait_for_timeout(200)
    order0=pg.evaluate("[...document.querySelectorAll('#m55l .m55r')].map(r=>r.dataset.s)")
    h=pg.query_selector('#m55l .m55r:nth-child(1) .m55h').bounding_box(); t=pg.query_selector('#m55l .m55r:nth-child(3)').bounding_box()
    pg.mouse.move(h['x']+h['width']/2,h['y']+h['height']/2); pg.mouse.down(); pg.mouse.move(h['x']+10,t['y']+t['height']/2,steps=8); pg.mouse.up(); pg.wait_for_timeout(200)
    order1=pg.evaluate("JSON.parse(localStorage.getItem('fx_groups')).find(g=>g.id==='my').syms")
    ok(order1!=order0 and order1[2]==order0[0],f'drag reorder saved {order0} -> {order1}')
    # انتقال
    pg.click('#m55l .m55r:nth-child(1) [data-a=mv]'); pg.wait_for_timeout(200); pg.click('.m55md button:has-text("علاقه‌مندی")'); pg.wait_for_timeout(200)
    ok(pg.evaluate("JSON.parse(localStorage.getItem('fx_groups'))[0].syms.includes('%s')"%order1[0]) and order1[0] not in pg.evaluate("JSON.parse(localStorage.getItem('fx_groups')).find(g=>g.id==='my').syms"),'move between groups')
    # تغییر ترتیب و حذف گروه
    n0=pg.evaluate("JSON.parse(localStorage.getItem('fx_groups')).length")
    pg.on('dialog',lambda d:d.accept()); pg.evaluate("window.confirm=()=>true")
    pg.click('#m55 [data-tab=my]'); pg.click('#m55 [data-g=r]'); pg.wait_for_timeout(100)
    pg.evaluate("S52=0") if False else None
    ok(pg.evaluate("JSON.parse(localStorage.getItem('fx_groups')).length")==n0,'group reorder keeps all groups')
    # انتخاب نماد
    pg.click('#m55ed'); pg.click('#m55l .m55r:nth-child(1) .m55n'); pg.wait_for_timeout(300)
    ok(pg.evaluate("getComputedStyle(document.getElementById('m55')).display")=='none','selecting a symbol closes the sheet')
    ok(pg.evaluate("MYL.length")>0,'MYL kept in sync for other features (AI, watchlist)')
    # لیست قیمت (MT5 جعلی)
    pg.evaluate("MT5.ok=true;MT5.pf='mt5';MT5.url='http://x';MT5.tok='t';window.mtTO=async(p)=>{if(!/symbols=/.test(p))return [];const sy=decodeURIComponent(p.split('symbols=')[1]).split(',');return sy.map((s,i)=>({symbol:s,bid:1.1+i/100,ask:1.1002+i/100,chg:(i%2?-1:1)*(i+1)*0.1}))}")
    pg.evaluate("openWatch()"); pg.wait_for_timeout(600)
    ok(pg.evaluate("document.querySelectorAll('#m55wl .m55w').length")>=2,'watchlist shows rows with prices')
    pg.evaluate("document.querySelector('[data-ws=chg]').click()"); pg.wait_for_timeout(200)
    ch=pg.evaluate("[...document.querySelectorAll('#m55wl .m55c')].map(e=>Math.abs(parseFloat(e.textContent)))")
    ok(ch==sorted(ch,reverse=True),f'sort by biggest change {ch}')
    pg.screenshot(path='/tmp/shot_watch.png')
    b.close()
print('PAGE ERRORS:',errs)
raise SystemExit(1 if bad or errs else 0)
