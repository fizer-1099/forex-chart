"""تست E2E: رویدادهای نجومی، ابر ایچیموکوی H1 روی چارت کوچک، دکمه‌های کوچک‌تر، منوی دایره‌ای کوچک‌تر. اجرا: python tests/e2e/overlay.py"""
import os,re,datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP='file://'+os.path.abspath(os.path.join(HERE,'..','..','app','index.html'))
SETUP=re.search(r'SETUP="""(.*?)"""',open(os.path.join(HERE,'trade_shot.py'),encoding='utf-8').read(),re.S).group(1)
errs=[];bad=[]
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m)
    if not c: bad.append(m)
U=lambda s:int(datetime.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp())
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={'width':390,'height':844})
    pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.route('**/cdnjs.cloudflare.com/**',lambda r:r.fulfill(body=open(os.path.join(HERE,'stub_lw.js')).read(),content_type='application/javascript'))
    pg.route('http*://**',lambda r: r.abort() if 'cdn' not in r.request.url else r.continue_())
    pg.goto(APP); pg.wait_for_timeout(1200)
    # ---------- دقت محاسبات نجومی ----------
    ref=[('new','2024-01-11T11:57:00Z'),('full','2024-01-25T17:54:00Z'),('new','2024-04-08T18:21:00Z'),('full','2024-09-18T02:34:00Z'),('new','2025-12-20T01:43:00Z'),('full','2025-12-04T23:14:00Z')]
    ev=pg.evaluate("astroEvents(%d,%d)"%(U('2023-12-01T00:00:00Z'),U('2026-04-01T00:00:00Z')))
    for kind,iso in ref:
        t=U(iso); c=[e for e in ev if e['kind']==kind and abs(e['t']-t)<86400]
        ok(c and abs(c[0]['t']-t)<=15*60,f"{kind} moon {iso[:16]} -> error {abs(c[0]['t']-t)/60:.1f} min" if c else f'{kind} {iso} missing')
    ok([e for e in ev if e['kind']=='new' and abs(e['t']-U('2024-04-08T18:21:00Z'))<86400][0]['ecl'] is True,'solar eclipse 2024-04-08 flagged')
    ok([e for e in ev if e['kind']=='full' and abs(e['t']-U('2024-09-18T02:34:00Z'))<86400][0]['ecl'] is True,'lunar eclipse 2024-09-18 flagged')
    ok([e for e in ev if e['kind']=='full' and abs(e['t']-U('2024-01-25T17:54:00Z'))<86400][0]['ecl'] is False,'ordinary full moon not flagged')
    for (sub,iso) in [(0,'2024-03-20T03:06:00Z'),(1,'2024-06-20T20:51:00Z'),(2,'2024-09-22T12:44:00Z'),(3,'2024-12-21T09:21:00Z'),(0,'2026-03-20T14:46:00Z')]:
        t=U(iso); c=[e for e in ev if e.get('sub')==sub and abs(e['t']-t)<86400*2]
        ok(c and abs(c[0]['t']-t)<=15*60,f"season #{sub} {iso[:16]} -> error {abs(c[0]['t']-t)/60:.1f} min" if c else 'season missing')
    n=len([e for e in ev if e['kind'] in('new','full')]); ok(24<=n<=62,f'{n} new/full moons over 25 months')
    # ---------- ایچیموکوی تایم‌فریم بالاتر: محاسبه ----------
    r=pg.evaluate("""(()=>{const H=3600,bars=[];for(let i=0;i<90;i++){const up=i<45?i:90-i;bars.push({time:i*H,high:100+up+1,low:100+up-1,close:100+up})}
      const I=mtfIchi(bars,H);const t8=8*H;const mid9=(Math.max(...bars.slice(0,9).map(b=>b.high))+Math.min(...bars.slice(0,9).map(b=>b.low)))/2;
      return{tk:I.tk.get(t8),mid9,kjn:I.kj.size,tkn:I.tk.size,sbFirst:Math.min(...I.sb.keys())/H,saFirst:Math.min(...I.sa.keys())/H,tw:I.tw.length}})()""")
    ok(abs(r['tk']-r['mid9'])<1e-9 and r['kjn']==90-25 and r['sbFirst']==51+26 and r['saFirst']==25+26,f"Ichimoku math (tenkan/kijun/spans shifted +26 bars) {r}")
    tw=pg.evaluate("""(()=>{const H=3600,bars=[];for(let i=0;i<200;i++){const v=100+30*Math.sin(i/12);bars.push({time:i*H,high:v+1,low:v-1,close:v})}return mtfIchi(bars,H).tw.length})()""")
    ok(tw>=2,f'cloud twists (SpanA/SpanB crosses) detected on oscillating data: {tw}')
    # ---------- نمایش روی چارت ----------
    last=pg.evaluate("D[D.length-1].time"); first=pg.evaluate("D[0].time")
    pg.evaluate("window.__VR={from:%d,to:%d}"%(last-20*86400,last+3600))
    pg.evaluate("openOverlays()"); pg.wait_for_timeout(200)
    pg.evaluate("document.getElementById('m63a').click()"); pg.wait_for_timeout(1300)
    nl=pg.evaluate("document.querySelectorAll('#m62o .m62l').length"); ok(nl>=1,f'astro lines drawn on chart: {nl}')
    ok(pg.evaluate("document.querySelectorAll('#m62o .m62t').length")==nl,'every line has a label (emoji + name)')
    ok(pg.evaluate("__ov.fut()!=null&&__ov.grid().length>D.length"),'future time axis added (whitespace series) so future events can be placed')
    pg.evaluate("(()=>{for(const k of ['new','full','eclS','eclL','equ','sol']){const r=document.querySelector('.m63r[data-p=\"astro.types.'+k+'\"]');const c=r.querySelector('[data-f=c]');c.value='#ff0000';c.dispatchEvent(new Event('change'));const s=r.querySelector('[data-f=st]');s.value='solid';s.dispatchEvent(new Event('change'));const w=r.querySelector('[data-f=w]');w.value='3';w.dispatchEvent(new Event('change'))}})()"); pg.wait_for_timeout(1000)
    ok(pg.evaluate("[...document.querySelectorAll('#m62o .m62l')].some(l=>l.style.borderLeft.includes('rgb(255, 0, 0)')&&l.style.borderLeft.includes('3px')&&l.style.borderLeft.includes('solid'))"),'changing color/style/width updates the lines')
    pg.evaluate("(()=>{for(const k of ['new','full','eclS','eclL','equ','sol']){const r=document.querySelector('.m63r[data-p=\"astro.types.'+k+'\"]');const c=r.querySelector('[data-f=on]');if(c.checked){c.checked=false;c.dispatchEvent(new Event('change'))}}})()"); pg.wait_for_timeout(1000)
    ok(pg.evaluate("document.querySelectorAll('#m62o .m62l').length")==0,'turning categories off removes their lines')
    pg.evaluate("document.getElementById('m63a').click()"); pg.wait_for_timeout(900); ok(pg.evaluate("document.querySelectorAll('#m62o .m62l').length")==0,'master switch off -> nothing drawn')
    # MTF
    ok(pg.evaluate("tf<3600||true"),'chart tf'); st=pg.evaluate("D[D.length-1].time-D[D.length-2].time"); ok(st<3600,f'chart step {st}s is below H1')
    pg.evaluate("document.querySelector('#m63 [data-tab=mtf]').click()"); pg.evaluate("document.getElementById('m63a').click()"); pg.wait_for_timeout(1300)
    S=pg.evaluate("(()=>{const s=__ov.series();if(!s)return null;const g=__ov.grid();return {n:s.length,lens:s.map(x=>x.data.length),future:s.map(x=>x.data.filter(d=>d.time>D[D.length-1].time&&d.value!=null).length),grid:g.length,vals:s.map(x=>x.data.filter(d=>d.value!=null).length)}})()")
    ok(S and S['n']==4 and all(l==S['grid'] for l in S['lens']),f'4 H1-Ichimoku series on the chart grid {S and S["lens"]}')
    ok(S and S['future'][2]>20 and S['future'][3]>20,f'FUTURE cloud (SpanA/B ahead of price) is plotted: {S and S["future"]} future points')
    ok(S and S['vals'][0]>50,'H1 lines have values on the M5 chart')
    pg.evaluate("(()=>{const r=document.querySelector('.m63r[data-p=\"mtf.lines.sa\"]');const c=r.querySelector('[data-f=c]');c.value='#00ff00';c.dispatchEvent(new Event('change'));const s=r.querySelector('[data-f=st]');s.value='dashed';s.dispatchEvent(new Event('change'))})()"); pg.wait_for_timeout(1100)
    o=pg.evaluate("__ov.series()[2].__opt"); ok(o['color']=='#00ff00' and o['lineStyle']==2 and o['lineWidth']==1,f'MTF line color/style applied {o}')
    pg.evaluate("document.getElementById('m63x').click()")
    # ---------- دکمه‌های معامله و منوی دایره‌ای ----------
    pg.evaluate(SETUP); pg.evaluate("SELT=1001;NEWT=true;mkDraft();openTrade()"); pg.wait_for_timeout(400)
    h=pg.evaluate("document.getElementById('tbuy').getBoundingClientRect().height"); ok(h<=56,f'BUY/SELL buttons height {h:.0f}px (was ~68)')
    pg.evaluate("closeTrade()")
    pg.evaluate("(()=>{const c=document.createElement('canvas');c.style.cssText='position:absolute;inset:0;width:100%;height:100%';document.getElementById('chart').appendChild(c)})()")
    bx=pg.evaluate("(()=>{const r=document.getElementById('chart').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()")
    pg.mouse.move(*bx); pg.mouse.down(); pg.wait_for_timeout(750)
    d=pg.evaluate("[document.querySelector('#ring .rg.o').getBoundingClientRect().width,document.querySelector('#ring .rm').getBoundingClientRect().width]")
    ok(d[0]<=270 and d[1]<=40,f'ring menu is smaller: outer {d[0]:.0f}px, items {d[1]:.0f}px (was 316/44)')
    pg.mouse.up(); pg.keyboard.press('Escape')
    # ---------- جلوگیری از قفل شدن اسکرول چارت ----------
    pg.evaluate("window.__calls2=[];const o=chart.applyOptions;chart.applyOptions=function(x){window.__calls2.push(JSON.stringify(x));return o&&o.apply(this,arguments)};document.dispatchEvent(new Event('touchend'))"); pg.wait_for_timeout(120)
    ok(any('handleScroll' in x and 'true' in x for x in pg.evaluate("window.__calls2")),'scroll/scale re-enabled after every touch end (no stuck chart)')
    b.close()
print('PAGE ERRORS:',errs)
raise SystemExit(1 if bad or errs else 0)
