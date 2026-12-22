"""تست E2E: تحلیل هوشمند (کار پس‌زمینه)، هشدار EMA، SL/TP خودکار (ATR)، لیست قیمت با مشخصات، حساب و معاملات. اجرا: python tests/e2e/v56.py"""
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
    pg.goto(APP); pg.wait_for_timeout(1200); pg.evaluate(SETUP)
    pg.evaluate("window.confirm=()=>true;window.alert=()=>{}")
    # ---------- هوش مصنوعی ----------
    pg.evaluate("""window.__n=0;window.__posts=[];
      window.mtPost=async(p,b)=>{window.__posts.push([p,JSON.parse(JSON.stringify(b||{}))]);if(p==='/api/aitest')return {job:'j1'};if(p==='/api/analyze')return b.async?{job:'j2'}:{text:'old bridge'};return {ok:1}};
      window.mtTO=async(p)=>{if(p==='/api/aijob/j1'){return ++window.__n<2?{status:'pending',elapsed:1}:{status:'done',text:'OK from luna'}}
        if(p==='/api/aijob/j2')return {status:'error',error:'خطای سرویس هوش مصنوعی 404: model not found · مدل‌های موجود: luna-1'};
        if(p==='/api/aijob/j3')return {status:'done',text:'تحلیل کامل'};
        if(p==='/api/aiconfig')return {provider:'openai',base_url:'https://netarz.ir/api/ai/v1/',model:'GPT-6 Luna',has_key:true,key_tail:'abcd'};
        if(p==='/api/aidiag')return {steps:[{step:'DNS',ok:true,ms:10,detail:'1.2.3.4'},{step:'TCP',ok:false,ms:8000,detail:'VPS به netarz.ir:443 نمی‌رسد'}]};
        return {}};0""")
    pg.evaluate("openAICfg()"); pg.wait_for_timeout(500)
    ok(pg.evaluate("!!document.getElementById('a_diag')"),'AI settings: diagnostics button exists')
    pg.evaluate("document.getElementById('a_test').click()"); pg.wait_for_timeout(4500)
    ok('OK from luna' in pg.inner_text('#a_st'),f"AI test polls the background job -> {pg.inner_text('#a_st')[:40]!r}")
    ok(any(x[0]=='/api/aitest' and x[1].get('async') for x in pg.evaluate("window.__posts")),'test is started as an async job (no long tunnel request)')
    pg.evaluate("document.getElementById('a_diag').click()"); pg.wait_for_timeout(400)
    t=pg.inner_text('#a_st'); ok('✓ DNS' in t and '✗ TCP' in t and 'نمی‌رسد' in t,'diagnostics shows which step fails')
    r=pg.evaluate("aiRun('/api/analyze',{symbols:['EURUSD'],scope:'daily'}).then(()=>'ok',e=>e.message)"); ok('luna-1' in r,f'job error text reaches the user: {r[:50]}')
    r=pg.evaluate("(async()=>{window.mtPost=async()=>({text:'old bridge'});return (await aiRun('/api/analyze',{})).text})()"); ok(r=='old bridge','old bridge (no job support) still works')
    # ---------- هشدار EMA ----------
    pg.evaluate("""window.mtTO=async(p)=>{if(p==='/api/ema')return {cfg:{enabled:true,platform:'',fallback:true,symbols:'EURUSD_o',fast:20,slow:50,sma_on:false,sma:200,buffer_on:false,buffer_pips:2,interval:30,tfs:{h1:{f:false,s:false},h4:{f:true,s:true},d1:{f:true,s:true},w1:{f:false,s:false}}},log:[],errors:{AUDCAD_o:'نماد پیدا نشد'},platforms:['mt5','mt4'],status:{state:'fallback',platform:'MT5',t:1700000000,scanned:28,total:28,msg:'MT4 وصل نبود؛ با MT5 بررسی شد'}};return {}};
      window.mtPost=async(p,b)=>{window.__posts.push([p,JSON.parse(JSON.stringify(b||{}))]);return {ok:1}};0""")
    pg.evaluate("window.__posts=[];openEMA()"); pg.wait_for_timeout(500)
    ok(pg.evaluate("document.getElementById('e_pf').value")=='' and 'خودکار' in pg.evaluate("document.getElementById('e_pf').options[0].text"),'EMA: platform defaults to AUTO')
    ok('با MT5 بررسی شد' in pg.inner_text('#dlg') and '28 از 28' in pg.inner_text('#dlg').replace('۲۸','28'),'EMA: one status banner (fallback to MT5) instead of per-symbol errors')
    ok(pg.evaluate("document.querySelectorAll('#dlg details').length")==1,'EMA: symbol errors collapsed in a details block')
    pg.evaluate("document.getElementById('e_save').click()"); pg.wait_for_timeout(300)
    po=[x for x in pg.evaluate("window.__posts") if x[0]=='/api/ema']; ok(po and po[0][1]['platform']=='' and po[0][1]['fallback'] is True,'EMA save sends platform="" and fallback=true')
    # ---------- SL/TP خودکار با ATR ----------
    pg.evaluate("""window.mtTO=async(p)=>({cfg:{sltp:{enabled:true,sl_on:true,tp_on:true,sl_mode:'atr',sl_val:2,tp_mode:'rr',tp_val:2,symbols:'',atr_tf:'h4',atr_n:14},trade:{enabled:false,lot_mode:'fixed',lot:0.1,risk_pct:1,sl_mode:'pips',sl_val:20,tp_mode:'rr',tp_val:2,atr_tf:'h1',atr_n:14,invert:false,one_per_symbol:true,tfs:{h1:true,h4:true,d1:true,w1:true}},rules:{enabled:true,max_open_on:true,max_open:5,daily_loss_on:true,daily_loss_pct:5,max_risk_on:true,max_risk_pct:2,apply_manual:false},manage:{enabled:false}}});0""")
    pg.evaluate("window.__posts=[];openAuto()"); pg.wait_for_timeout(500)
    ok(pg.evaluate("document.getElementById('a_sl_m').value")=='atr' and pg.evaluate("document.getElementById('a_s_atf').value")=='h4','Auto SL/TP dialog: ATR mode and timeframe')
    pg.evaluate("document.getElementById('a_s_atn').value=21;document.getElementById('a_save').click()"); pg.wait_for_timeout(300)
    po=[x for x in pg.evaluate("window.__posts") if x[0]=='/api/auto']; ok(po and po[0][1]['sltp']['atr_tf']=='h4' and po[0][1]['sltp']['atr_n']==21 and po[0][1]['trade']['atr_tf']=='h1','Auto SL/TP save includes ATR settings')
    # ---------- لیست قیمت با مشخصات ----------
    pg.evaluate("""window.mtTO=async(p)=>{
      if(/api\\/watch/.test(p)){const sy=decodeURIComponent(p.split('symbols=')[1]).split(',');return sy.map((s,i)=>({symbol:s,bid:1.1+i/100,ask:1.1002+i/100,chg:0.1*(i+1)}))}
      if(/api\\/symspec/.test(p)){const sy=decodeURIComponent(p.split('symbols=')[1]).split(',');return sy.map(s=>({symbol:s,category:'فارکس',description:'Euro vs US Dollar',digits:5,point:0.00001,pip_size:0.0001,pip_value:10,spread:12,spread_pips:1.2,spread_cost:12,swap_long:-6.5,swap_short:2.1,swap_unit:'points',swap_long_money:-6.5,swap_short_money:2.1,swap3_day:'چهارشنبه',contract:100000,volume_min:0.01,volume_step:0.01,volume_max:100,margin_1lot:1090,leverage:100,stops_level:20,freeze_level:0,tick_size:0.00001,tick_value:1,base:'EUR',profit_ccy:'USD',margin_ccy:'EUR',acct_ccy:'USD',tradable:true,platform:'MT5'}))}
      return {}};0""")
    pg.evaluate("openWatch()"); pg.wait_for_timeout(900)
    ok('پیپ $10' in pg.inner_text('#m55wl') and 'اسپرد 1.2p' in pg.inner_text('#m55wl'),'watchlist: compact specs shown next to each symbol (pip value, spread, swap, lots)')
    pg.evaluate("document.querySelector('#m55wl .m55w').click()"); pg.wait_for_timeout(500)
    t=pg.inner_text('#m55wl'); ok(all(k in t for k in ['ارزش هر پیپ','سواپ خرید','سواپ فروش','حجم قرارداد','مارجین ۱ لات','Stops Level'.replace('Stops Level','حداقل فاصله SL/TP')]) and '100,000' in t,'watchlist: tapping a symbol opens ALL specs')
    pg.screenshot(path='/tmp/shot_watch_specs.png')
    ok(pg.evaluate("document.querySelectorAll('#m55wl [data-go]').length")==2,'expanded row has chart / order buttons')
    pg.evaluate("document.querySelector('#dcl').click()")
    # ---------- حساب و معاملات ----------
    pg.evaluate("""window.__calls=[];window.mt=async(p,b)=>{window.__calls.push([p,JSON.parse(JSON.stringify(b||{}))]);return p==='/api/close_bulk'?{ok:1,closed:[{ticket:1}],failed:[]}:{ticket:9}};
      window.mtTO=async(p)=>{if(/history/.test(p))return [{ticket:1,pos:7,time:1700000000,symbol:'EURUSD',side:'B',entry:0,lots:0.1,price:1.1,profit:0,comm:0,swap:0},{ticket:2,pos:7,time:1700003600,symbol:'EURUSD',side:'S',entry:1,lots:0.1,price:1.101,profit:10,comm:0,swap:0}];return []};0""")
    pg.evaluate("MT5.acc=Object.assign(MT5.acc,{login:123,server:'Demo-1',platform:'MT5',demo:true});openAcc()"); pg.wait_for_timeout(500)
    ok('10,123.40' in pg.inner_text('#m60'),'account card shows equity')
    ok(pg.evaluate("document.querySelectorAll('#m60 .m60p[data-t]').length")==6,'6 position cards')
    ok('بدون SL' not in pg.inner_text('#m60') and pg.evaluate("document.querySelectorAll('#m60 .m60bar').length")>=5,'cards have SL→TP progress bars')
    pg.screenshot(path='/tmp/shot_acc.png')
    pg.evaluate("(()=>{const s=document.getElementById('m60fs');s.value='win';s.dispatchEvent(new Event('change'))})()"); ok(pg.evaluate("document.querySelectorAll('#m60 .m60p[data-t]').length")==4,'filter: winners only (compact dropdown, no horizontal chip row)')
    ok(pg.evaluate("!document.querySelector('#m60 .m55cats')&&!document.querySelector('#m60 [data-tab=jr]')"),'no overflowing chip rows in the positions tab')
    pg.evaluate("(()=>{const s=document.getElementById('m60fs');s.value='all';s.dispatchEvent(new Event('change'));const o=document.getElementById('m60s');o.value='pl';o.dispatchEvent(new Event('change'))})()"); pg.wait_for_timeout(200)
    ok(pg.evaluate("document.querySelector('#m60 .m60p[data-t]').dataset.t")=='1002','sort: highest profit first')
    pg.evaluate("document.getElementById('m60bk').click()"); pg.wait_for_timeout(200)
    pg.evaluate("[...document.querySelectorAll('.m55md button')].find(b=>b.textContent.includes('سودده')).click()"); pg.wait_for_timeout(300)
    c=[x for x in pg.evaluate("window.__calls") if x[0]=='/api/close_bulk']; ok(c and c[0][1]['mode']=='winners','bulk close winners uses /api/close_bulk')
    pg.evaluate("window.__calls=[];document.querySelector('#m60 .m60p[data-t=\"1005\"] [data-q=close]').click()"); pg.wait_for_timeout(200)
    c=[x for x in pg.evaluate("window.__calls") if x[0]=='/api/close']; ok(c and c[0][1]['ticket']==1005,'quick close on a card')
    pg.evaluate("document.querySelector('#m60 .m60p[data-t=\"1004\"] [data-q=more]').click()"); pg.wait_for_timeout(300)
    ok(pg.evaluate("document.getElementById('acd').style.display==='block'&&+getComputedStyle(document.getElementById('acd')).zIndex>9000"),'the ⋯ button opens the position sheet ABOVE the account sheet'); pg.evaluate("document.getElementById('acd').style.display='none'")
    pg.evaluate("document.querySelector('#m60 [data-tab=ord]').click()"); pg.wait_for_timeout(200); ok(pg.evaluate("document.querySelectorAll('#m60 .m60p[data-o]').length")==1,'orders tab lists pending orders')
    pg.evaluate("document.querySelector('#m60 [data-tab=his]').click()"); pg.wait_for_timeout(500); ok('+10.00' in pg.inner_text('#m60').replace('−','-'),'history tab built from account deals')
    pg.evaluate("closeAcc()"); ok(pg.evaluate("getComputedStyle(document.getElementById('m60')).display")=='none','closeAcc closes the new sheet')
    pg.evaluate("MT5.ok=false;openAcc()"); ok('اتصال MT4/MT5' in pg.inner_text('#m60'),'not connected -> friendly state')
    b.close()
print('PAGE ERRORS:',errs)
raise SystemExit(1 if bad or errs else 0)
