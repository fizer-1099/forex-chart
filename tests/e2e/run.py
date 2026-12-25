"""تست E2E ابزارهای ترسیم با Playwright و یک نسخه‌ی جعلی از کتابخانه‌ی نمودار (آفلاین). اجرا: pip install playwright && playwright install chromium && python tests/e2e/run.py"""
import json, sys
from playwright.sync_api import sync_playwright
import os
HERE=os.path.dirname(os.path.abspath(__file__))
APP='file://'+os.path.abspath(os.path.join(HERE,'..','..','app','index.html'))
errs=[]
def ok(c,m): print(('PASS ' if c else 'FAIL ')+m); 
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={'width':390,'height':844}); 
    pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.on('console',lambda m: errs.append('console:'+m.text) if m.type=='error' and 'Failed to load resource' not in m.text else None)
    pg.route('**/cdnjs.cloudflare.com/**',lambda r:r.fulfill(body=open(os.path.join(HERE,'stub_lw.js')).read(),content_type='application/javascript'))
    pg.route('**/cdn.jsdelivr.net/**',lambda r:r.fulfill(body=open(os.path.join(HERE,'stub_lw.js')).read(),content_type='application/javascript'))
    pg.route('http*://**',lambda r: r.abort() if 'cdn' not in r.request.url else r.continue_())
    pg.goto(APP); pg.wait_for_timeout(1500)
    ok(pg.evaluate("!!document.getElementById('m5panel')"),'m5 panel built')
    pass
    pg.click('[data-p=dr]'); pg.wait_for_timeout(200)
    ok(pg.evaluate("document.getElementById('dr').classList.contains('show')"),'panel opens')
    n=pg.evaluate("document.querySelectorAll('#m5grid .m5tile').length"); ok(n==10,f'lines category has {n} tiles')
    pg.screenshot(path='/tmp/shot_panel.png')
    pg.click('#m5cats [data-c=fib]'); pg.wait_for_timeout(100)
    pg.screenshot(path='/tmp/shot_fib.png')
    pg.click('#m5grid [data-k=farc]'); pg.wait_for_timeout(200)
    ok(pg.evaluate("DR.tool")=='farc','tool picked')
    ok(not pg.evaluate("document.getElementById('dr').classList.contains('show')"),'panel closes after pick')
    ok(pg.evaluate("getComputedStyle(document.getElementById('m5bar')).display")=='flex','floating bar visible')
    pg.screenshot(path='/tmp/shot_tool.png')
    # simulate two chart clicks (stub chart exposes click handlers)
    clk="(x,y,t)=>__chart._click.forEach(f=>f({point:{x,y},time:t}))"
    T=pg.evaluate("D[D.length-60].time"); T2=pg.evaluate("D[D.length-30].time")
    pg.evaluate(f"({clk})(100,300,{T})"); ok(pg.evaluate("DR.pend&&DR.pend.n")==1,'first point placed')
    ok('نقطه 2 از 2' in pg.inner_text('#m5bar'),'bar shows progress')
    pg.evaluate(f"({clk})(200,200,{T2})")
    ok(pg.evaluate("DR.items.length")==1 and pg.evaluate("DR.items[0].k")=='farc','farc created')
    ok(pg.evaluate("DR.tool")is None and pg.evaluate("DR.sel")==0,'tool released + object selected (MT5 behaviour)')
    pg.wait_for_timeout(200); pg.screenshot(path='/tmp/shot_sel.png')
    ok(pg.evaluate("document.querySelectorAll('#m5bar [data-a]').length")>=5,'selection bar has actions')
    pg.click('#m5bar [data-a=w3]'); ok(pg.evaluate("DR.items[0].w")==3,'width button sets 3')
    pg.click('#m5bar [data-a="c#dc2626"]'); ok(pg.evaluate("DR.items[0].c")=='#dc2626','swatch sets colour')
    pg.click('#m5bar [data-a=st]'); ok(pg.evaluate("DR.items[0].st")=='dash','style cycles')
    pg.click('#m5bar [data-a=clone]'); ok(pg.evaluate("DR.items.length")==2,'clone works')
    pg.click('#m5bar [data-a=del]'); ok(pg.evaluate("DR.items.length")==1,'delete works')
    # undo point
    pg.evaluate("m5Pick('tri')"); pg.evaluate(f"({clk})(100,300,{T})"); ok('نقطه 2 از 3' in pg.inner_text('#m5bar'),'triangle point 2 of 3')
    pg.click('#m5bar [data-a=undopt]'); ok(pg.evaluate("DR.pend")is None,'undo point clears pending')
    pg.click('#m5bar [data-a=cancel]'); ok(pg.evaluate("DR.tool")is None,'cancel releases tool')
    # sticky
    pg.evaluate("M5.sticky=true"); pg.evaluate("m5Pick('hray')"); pg.evaluate(f"({clk})(100,250,{T})"); pg.evaluate(f"({clk})(120,260,{T2})")
    ok(pg.evaluate("DR.tool")=='hray' and pg.evaluate("DR.items.length")==3,'sticky keeps tool active'); pg.evaluate("M5.sticky=false;DR.tool=null")
    # geometry of every tool: no NaN, non-empty
    res=pg.evaluate("""()=>{const bad=[];const t1=D[D.length-60].time,t2=D[D.length-30].time,t3=D[D.length-10].time;
      Object.keys(TOOLS).forEach(k=>{if(k==='alert')return;const it={k,t1,p1:1.05,t2,p2:1.08,t3,p3:1.06,c:'#2563eb',txt:'x'};
        try{const g=geo(it,1e7,600);if(!g||!g.S.length)bad.push(k+':empty');else if(JSON.stringify(g).includes('null')||/NaN/.test(JSON.stringify(g.S)))bad.push(k+':nan')}catch(e){bad.push(k+':'+e.message)}});return bad}""")
    ok(res==[],f'geometry for all {pg.evaluate("Object.keys(TOOLS).length")} tools ({res})')
    # magnet
    r=pg.evaluate("""()=>{const b=D[D.length-5];M5.mag=true;const near=b.high+0.00003;return [snapPr(b.time,near)===b.high, (M5.mag=false, snapPr(b.time,near)===near)]}""")
    ok(r==[True,True],'magnet snaps to high, off = untouched')
    # persistence of drawings
    pg.evaluate("saveState()"); ok(len(json_ := pg.evaluate("localStorage.getItem('fx_s_'+SYM)"))>10,'drawings persisted')
    ok(pg.evaluate("document.getElementById('errb')&&getComputedStyle(document.getElementById('errb')).display")!='block','no error banner')
    b.close()
print('PAGE ERRORS:',[e for e in errs if 'net::' not in e][:8])
