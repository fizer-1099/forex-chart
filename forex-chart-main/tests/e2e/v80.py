"""Private, network-isolated UI regressions for version 80."""
from browser_fixture import launch, load_app
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    browser=launch(pw)
    page=browser.new_page(viewport=dict(width=360,height=800),service_workers="block")
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    load_app(page,real=True)
    js=page.evaluate
    page.wait_for_function('DR.ready&&!LOADING')
    js("openMenu()")
    page.fill('#menu80q','تقويم سود')
    assert page.locator('.menu80row:visible').count()==1
    page.click('.menu80row:visible .star80')
    js("openMenu()")
    assert 'ژورنال' in page.inner_text('.menu80row:first-child')
    assert js("bkDump().includes('fx_fav80')")
    assert js("$('dlg').scrollWidth<=$('dlg').clientWidth")
    print("PASS menu, favorites, backup and mobile width")
    page.fill('#menu80q','AMOLED')
    page.click('.menu80row:visible .tl')
    page.select_option('#s_theme','oled')
    page.click('#dok')
    assert js("css('--bg')==='#000'")
    page.reload()
    page.wait_for_function("DR.ready&&!LOADING")
    assert js("SET.theme==='oled'&&css('--bg')==='#000'")
    js("openMenu()")
    assert 'ژورنال' in page.inner_text('.menu80row:first-child')
    print("PASS OLED and favorites persist")
    page.fill('#menu80q','تأخیر')
    page.click('.menu80row:visible .tl')
    assert page.is_disabled('#ping80')
    js("""() => {
      MT5.ok=true; MT5.acc={login:42,server:'Demo'};
      window.fetch=async (path,options)=>{
        if(!path.endsWith('/api/ping')||options.method!=='GET')throw Error('unexpected request');
        return new Response(JSON.stringify({login:42,server:'Demo'}));
      };health80();
    }""")
    page.click('#ping80')
    page.wait_for_function("$('rtt80').textContent.includes('میلی')")
    page.click('#dcl')
    print("PASS disconnected state and simulated read-only latency check")
    js("""() => {
      MT5.ok=false;MT5.acc=null;
      trades.splice(0,trades.length,...[[-2,'2026-02-28T20:29:59Z'],[5,'2026-02-28T20:30:00Z'],[1,'2026-03-02T15:00:00Z']].map(([pnl,s])=>({pnl,xt:Date.parse(s)/1000,sym:'EURUSD',side:'B',entry:1,exit:1.1})));
      openJournal();
    }""")
    page.click('#cal80 summary')
    assert page.input_value('#month80')=='2026-03'
    assert page.locator('[data-day80]').count()==2
    assert js("$('cal80').scrollWidth<=$('cal80').clientWidth")
    page.click('[data-day80="2026-03-01"]')
    assert page.inner_text('.m56hero b')=='+5.00'
    with page.expect_download() as file:
        page.click('#m56csv')
    assert len(file.value.path().read_text().splitlines())==2
    page.click('#only80')
    assert page.inner_text('.m56hero b')=='+6.00'
    page.select_option('#month80','2026-02')
    assert page.inner_text('.m56hero b')=='−2.00'
    page.click('#all80')
    assert page.inner_text('.m56hero b')=='+4.00'
    print("PASS Iran date boundary, calendar filtering and CSV")
    assert not errors,errors
    browser.close()
