"""Private Chromium tests. All bridge responses and biometric prompts are simulated."""
from browser_fixture import launch, load_app
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    browser=launch(pw)
    page=browser.new_page(viewport=dict(width=390,height=844),service_workers="block")
    errors=[]
    page.on('pageerror',lambda e: (errors.append(e.stack),print(str(e))))
    page.on('dialog',lambda d:d.accept())
    load_app(page,real=True)
    js=page.evaluate
    wait=page.wait_for_function
    wait('window.Pro81 && DR.ready&&!LOADING')
    print('PASS startup')
    result=js("""() => {
      const data=[[2,3,1,2],[4,6,3,5],[5,5,2,3],[7,9,7,8],[6,7,3,4],[4,5,1,1]].map(([open,high,low,close],i)=>({open,high,low,close,time:i+1}));
      const cfg={n:1,depth:5,max:20,gap:1,ob:true,fvg:true};
      return [data.slice(0,3),data.slice(0,4),data].map(d=>Pro81.analyze(d,cfg,1));
    }""")
    assert not result[0]['breaks'] and result[1]['breaks'][0]['kind']=='BOS',result
    assert {z['kind'] for z in result[1]['zones']}=={'FVG','OB'},result
    assert result[2]['breaks'][-1]['kind']=='CHoCH',result
    print('PASS confirmed BOS, CHoCH, FVG and OB')
    js("Pro81.setup()")
    for item in ['s81','l81','fvg81','ob81']:page.check('#'+item)
    page.click('#apply81')
    assert js("""() => {
      const d={k:'rect',t1:10,t2:20,p1:10,p2:12,alert81:true};
      const l={k:'trend',t1:10,t2:20,p1:10,p2:15,alert81:true};
      const a={time:19,close:8},b={time:20,close:16,high:16,low:8};
      DR.items=[l,d]; Pro81.watch(a,b,true);
      if(!d.alert81||!l.alert81)return false;
      Pro81.watch(a,b,false);return !d.alert81&&!l.alert81;
    }""")
    print("PASS independent drawing triggers")
    js("DR.items=[];Pro81.quadStart()")
    wait("document.querySelectorAll('.q81 canvas').length>=2")
    assert js("['chart','second-chart','chart813','chart814'].every(k=>$(k).clientWidth>100&&$(k).clientHeight>100)")
    page.set_viewport_size(dict(width=1200,height=740))
    page.select_option('#chart813 select','m15')
    assert js("JSON.parse(localStorage.fx_quad81)[3]==='m15'")
    js("Pro81.stopQuad();split81(false)")
    assert js("!document.querySelector('.q81')")
    print('PASS four charts and stored settings')
    js("localStorage.autoPic81='1';$('slp').value=1000;$('tpp').value=1000;Pro81.hiddenReplay()")
    page.wait_for_selector('.blind81 canvas')
    assert js("!document.querySelector('.blind81').innerText.includes(SYM)")
    page.click('#buy81')
    assert js('!!rp.pos')
    page.click('#step81')
    page.click('#close81')
    page.click('.blind81 header button')
    wait('!document.querySelector(".blind81")')
    js("stopReplay();startReplay();open('S');step();if(rp.pos)closePos(base[rp.i].close,'MAN');stopReplay()")
    assert js('new Set(trades.map(t=>t.run81)).size===2')
    page.wait_for_timeout(500)
    js('Pro81.gallery()')
    wait("document.querySelectorAll('#pics81 img').length>=4")
    page.click('.p81 header button')
    print('PASS blind Replay and entry/exit gallery')
    js("openJournal()")
    page.locator('.m56t').first.click()
    for k,v in [('strat81','برگشت'),('cause81','پولبک'),('mood81','عجله'),('mistake81','ورود زود'),('nt81','یادداشت')]:
        page.fill('#'+k,v)
    page.click('#saveMeta81')
    assert js("JSON.parse(localStorage.fx_trades).some(t=>t.strategy81==='برگشت')")
    page.click('#review81')
    assert 'ورود زود' in page.inner_text('.p81 article')
    with page.expect_download() as download:
        page.click('#export81')
    text=download.value.path().read_text()
    assert all(x in text for x in ('برگشت','هفته','ماه','ورود زود','Replay'))
    page.click('.p81 header button')
    page.click('#m56x')
    print('PASS annotations, strategy, periods, CSV and mistakes')
    js('Pro81.workspaces()')
    page.fill('#wsName81','دوم')
    page.click('#wsNew81')
    wait("window.Pro81 && DR.ready&&!LOADING&&!!space81")
    assert js("!localStorage.getItem(ws81('fx_analysis81')) && !!localStorage.fx_analysis81 && trades.length>=2")
    print('PASS isolated workspaces and shared journal')
    js("""() => {
      window.Capacitor={isNativePlatform:()=>true,Plugins:{NativeBiometric:{isAvailable:async()=>({isAvailable:true}),verifyIdentity:async()=>{if(window.no)throw Error('refused')}}}};
      Pro81.gate();
    }""")
    page.click('#gate81')
    wait("!!localStorage.lk_trade81")
    assert js("!bkDump().includes('lk_trade81')")
    js("""() => {
      window.sent=[];mt=async(path,payload)=>{sent.push({path,payload});return {ticket:1}};
      MT5.ok=true;MT5.acc={login:1,server:'test',demo:false,platform:'MT5',balance:10000};
      MT5.tick={bid:1.1000,ask:1.1002};SRCL='MT5';ARISK=false;
      DRAFT={entry:1.1002,side:'B',sl:1.09,tp:1.12,lots:.01};
    }""")
    js("window.no=true;liveOrder('B','mkt')")
    assert js("!sent.length&&!ORDBUSY")
    js("window.no=false;liveOrder('B','mkt')")
    assert js("sent.filter(x=>x.path==='/api/order').length===1")
    print("PASS simulated real-account gate, refused and approved")
    js("""() => {
       const p={ticket:222,identifier:55,symbol:MT5S(SYM),side:'B',price:1.1010,lots:.1,current:1.1020};
       Pro81.positions([]);Pro81.positions([p]);Pro81.positions([]);
    }""")
    page.wait_for_timeout(600)
    js("Pro81.gallery(55,Pro81.account())")
    wait("document.querySelectorAll('#pics81 img').length===2")
    print("PASS simulated terminal position entry and exit capture")
    assert not errors,errors[:2]
    browser.close()
