"""Private 82 regression suite, real Chromium, simulated broker only."""
from browser_fixture import launch, load_app
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    browser=launch(pw)
    page=browser.new_page(viewport=dict(width=390,height=844),service_workers="block")
    errors=[]
    page.on('pageerror',lambda e: (errors.append(e.stack),print(str(e))))
    page.on('dialog',lambda d:(print(d.message[:100]),d.accept()))
    load_app(page,real=True)
    js=page.evaluate
    wait=page.wait_for_function
    wait('window.Pro82 && DR.ready&&!LOADING')
    js("openMenu()")
    page.fill('#menu80q','trend')
    page.locator('.menu80row:visible .star80').first.click()
    js("$('dlg').style.display='none'")
    page.click('#star82')
    assert 'trend' in page.inner_text('dialog article')
    page.click('dialog header button')
    js('Pro82.appearance()')
    page.fill('#font82','15')
    page.click('#apply82')
    assert js("JSON.parse(localStorage.fx_ui82).font===15")
    print("PASS floating tools and sizing")
    js("DR.items=[{k:'trend',t1:D[0].time,t2:D[1].time,p1:1,p2:1.1}];Pro82.objects()")
    page.click('#select82')
    page.locator('#actions82 button').nth(2).click()
    assert js('DR.items[0].locked82&&dist(DR.items[0],0,0)===1e9')
    page.click('dialog header button')
    js("DR.items=[];Pro82.hours()")
    page.check('#on820')
    page.click('#hours82')
    js('Pro82.custom()')
    page.fill('#minutes82',str(js('Math.max(1,baseSec/60)*7')))
    page.click('dialog .primary81')
    assert js("tf===Math.max(60,baseSec)*7")
    print('PASS drawing lock, sessions and timeframe')
    js('Pro82.profiles()')
    page.click('#presets82 button')
    page.click('#use82')
    assert js("ARISK&&$('rkp').value==='0.5'")
    js("""() => {
      rp.on=true;rp.i=40;const c=base[rp.i].close;
      rp.pos={side:'B',entry:c,t:base[rp.i].time,lots:.1,sl:c-.03,tp:c+.05};
      Pro82.targets();
      [...$('levels82').children].forEach((el,i)=>{el.children[0].value=c+.01*(i+1);el.children[1].value=[30,70][i]})
    }""")
    page.click('#arm82')
    assert js("rp.pos.targets82.levels[0].volume===.03")
    page.click('dialog header button')
    js("checkPos({low:rp.pos.entry,high:rp.pos.entry+.015,close:rp.pos.entry})")
    assert js('rp.pos.lots===.07')
    js("checkPos({low:rp.pos.entry-.04,high:rp.pos.entry+.04,close:rp.pos.entry})")
    assert js("!rp.pos&&trades.at(-1).why==='SL'&&trades.at(-1).lots===.07")
    print('PASS profiles, partial exits and stop priority')
    js("""() => {
      rp.on=false; MT5.ok=true;MT5.acc={login:1,server:'test',demo:false,platform:'MT5',balance:10000};
      MT5.tick={bid:1.1000,ask:1.1002,received80:Date.now()-40000};SRCL='MT5';ARISK=false;
      DRAFT={entry:1.1002,side:'B',sl:1.09,tp:1.12,lots:.01};
      window.sent=[];window.fakeLogin=1;
      mt=async(path,payload)=>{
        if(path==='/api/ping')return {...MT5.acc,login:fakeLogin};
        if(path==='/api/max_spread')return {version:82};
        if(path.includes('/api/candles'))return {rows:Array.from({length:42},(_,i)=>[1700000000+3600*i,1,1,1,10+i%6])};
        sent.push({path,payload});return {ticket:1}};
      Pro82.health();
    }""")
    page.check('#network82')
    page.click('#save82')
    page.click('dialog header button')
    js("liveOrder('B','mkt')")
    assert js('!sent.length&&!ORDBUSY&&Pro82.guarded()')
    js("fakeLogin=2;MT5.tick.received80=Date.now();liveOrder('B','mkt')")
    assert js('!sent.length&&!ORDBUSY')
    js("fakeLogin=1;liveOrder('B','mkt')")
    assert js("sent.filter(x=>x.path==='/api/order').length===1")
    print('PASS stale quote, account mismatch, valid simulated order')
    js("Pro82.compare()")
    page.click('#go82')
    assert '1.000' in page.inner_text('#result82')
    page.click('dialog header button')
    print('PASS H1 comparison')
    js("""() => {
      window.symbols82=new Set();mtS=async url=>{
        const s=new URL(url,location.href).searchParams.get('symbol');symbols82.add(s);
        return {digits:3,rows:[[1700000000,1,2,1,1.5],[1700003600,1.5,2,1,1.7]]}
      };
      Pro82.quad()
    }""")
    for n,name in enumerate(['USDJPY','GBPUSD','XAUUSD'],2):
        page.fill('#s'+str(n)+'82',name)
    page.click('#quad82')
    wait("['USDJPY','GBPUSD','XAUUSD'].every(s=>symbols82.has(s))")
    assert js("JSON.parse(localStorage.fx_quad81).s2==='USDJPY'")
    assert js("document.querySelector('#second-chart [role=status]').textContent==='USDJPY'")
    js("Pro81.stopQuad();split81(false)")
    print('PASS four charts with three alternate broker symbols')
    assert not errors,errors[:2]
    browser.close()
