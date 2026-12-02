"""تست E2E منوی دایره‌ای (لمس طولانی روی چارت). اجرا: python tests/e2e/ring.py"""
import os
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
    # کانواس جعلی داخل چارت (کتابخانه‌ی واقعی خودش کانواس می‌سازد)
    pg.evaluate("(()=>{const c=document.createElement('canvas');c.id='tc';c.style.cssText='position:absolute;inset:0;width:100%;height:100%';document.getElementById('chart').appendChild(c)})()")
    box=pg.evaluate("(()=>{const r=document.getElementById('chart').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()")
    x,y=box
    pg.mouse.move(x,y); pg.mouse.down(); pg.wait_for_timeout(230)
    ok(pg.evaluate("!!document.getElementById('rhint')"),'long-press hint ring appears')
    pg.wait_for_timeout(300)
    ok(pg.evaluate("getComputedStyle(document.getElementById('ring')).display")=='block','ring opens after long press')
    n=pg.evaluate("document.querySelectorAll('#ring .rm').length"); ok(n==14,f'{n} items (9 timeframes + 5 tools)')
    ok(pg.evaluate("!document.getElementById('rhint')"),'hint removed when ring opens')
    ok(pg.evaluate("document.querySelector('#ring .rhub b').textContent")==pg.evaluate("SYM"),'hub shows symbol by default')
    pg.screenshot(path='/tmp/shot_ring.png')
    pg.wait_for_timeout(200)
    # حرکت روی M5 با کمی انحراف (انتخاب زاویه‌ای)
    c=pg.evaluate("(()=>{const e=[...document.querySelectorAll('#ring .rm')].find(x=>x.textContent==='M5').getBoundingClientRect();return [e.left+e.width/2,e.top+e.height/2]})()")
    pg.mouse.move(c[0]+10,c[1]+9,steps=5); pg.wait_for_timeout(80)
    ok(pg.evaluate("document.querySelector('#ring .rm.hot').textContent")=='M5','angular hit: M5 hot with offset pointer')
    ok('۵ دقیقه' in pg.evaluate("document.querySelector('#ring .rhub').textContent"),'hub shows timeframe name')
    pg.screenshot(path='/tmp/shot_ring_hot.png')
    pg.mouse.up(); pg.wait_for_timeout(200)
    ok(pg.evaluate("tf")==300,f'released on M5 -> timeframe = {pg.evaluate("tf")}')
    ok(pg.evaluate("getComputedStyle(document.getElementById('ring')).display")=='none','ring closes after selection')
    # حلقه‌ی داخلی: ƒ → پنل اندیکاتور
    pg.mouse.move(x,y); pg.mouse.down(); pg.wait_for_timeout(700)
    c=pg.evaluate("(()=>{const e=[...document.querySelectorAll('#ring .rm')].find(x=>x.textContent==='ƒ').getBoundingClientRect();return [e.left+e.width/2,e.top+e.height/2]})()")
    pg.mouse.move(c[0],c[1],steps=4); pg.wait_for_timeout(450); pg.mouse.up(); pg.wait_for_timeout(250)
    ok(pg.evaluate("document.getElementById('ma').classList.contains('show')"),'inner ring: ƒ opens indicators panel')
    pg.evaluate("document.querySelector('[data-p=ma]').click()"); pg.wait_for_timeout(150)   # بستن پنل تا چارت دوباره زیر انگشت باشد
    # رها کردن بدون انتخاب: حلقه باز می‌ماند؛ لمس بیرون آن را می‌بندد
    pg.mouse.move(x,y); pg.mouse.down(); pg.wait_for_timeout(650); pg.mouse.up(); pg.wait_for_timeout(200)
    ok(pg.evaluate("getComputedStyle(document.getElementById('ring')).display")=='block','release on hub keeps ring open')
    pg.mouse.click(15,60); pg.wait_for_timeout(150)
    ok(pg.evaluate("getComputedStyle(document.getElementById('ring')).display")=='none','tap outside closes ring')
    # کلیک کوتاه نباید حلقه باز کند
    pg.mouse.move(x,y); pg.mouse.down(); pg.wait_for_timeout(100); pg.mouse.up(); pg.wait_for_timeout(500)
    ok(pg.evaluate("getComputedStyle(document.getElementById('ring')).display")=='none','short tap does not open ring')
    # حرکت انگشت = اسکرول چارت، نه منو
    pg.mouse.move(x,y); pg.mouse.down(); pg.mouse.move(x+60,y,steps=5); pg.wait_for_timeout(600); pg.mouse.up()
    ok(pg.evaluate("getComputedStyle(document.getElementById('ring')).display")=='none','dragging does not open ring')
    b.close()
print('PAGE ERRORS:',errs)
raise SystemExit(1 if bad or errs else 0)
