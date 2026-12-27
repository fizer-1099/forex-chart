"""Regression suite with the real local chart library. No network or broker."""
import csv
import io
from pathlib import Path
from playwright.sync_api import sync_playwright
from browser_fixture import load_app, launch


def check(value, label):
    if not value:
        raise AssertionError(label)
    print("PASS", label, flush=True)


with sync_playwright() as pw:
    browser = launch(pw)
    page = browser.new_page(viewport={"width":390, "height":844}, service_workers="block")
    errors = []
    page.on("pageerror", lambda err: errors.append(err.stack or str(err)))
    page.on("console", lambda m: errors.append(m.text) if m.type=="error" and "Failed to load resource" not in m.text else None)
    page.on("dialog", lambda dialog: dialog.accept())
    load_app(page, real=True)
    js = page.evaluate
    page.wait_for_function("DR.ready && !LOADING && D.length > 10")
    check(js("LightweightCharts.version() === '4.1.3'"), "bundled chart library")
    js("""DR.items=[{k:'hline',p1:1.04,c:'#2563eb',t1:D[0].time}];
      ALERTS=[{id:10,on:true,price:1.09}];saveState()""")
    page.reload()
    page.wait_for_function("DR.ready && !LOADING")
    check(js("DR.items.length===1 && ALERTS.length===1"), "drawings and alerts survive initialization")
    js("localStorage.setItem('td_key','secret');localStorage.setItem('push_sub','secret');localStorage.setItem('fx_mt5','secret')")
    check(js("!bkDump().includes('secret')"), "device credentials excluded from backups")
    js("openBackup();$('b_tx').value=JSON.stringify({app:'fxchart',data:{fx_state:'{}',fx_trades:'BAD'}});$('b_im').click()")
    check(js("!RESTORING && JSON.parse(localStorage.fx_state).sym==='EURUSD'"), "bad restore changes nothing")
    js("""window.__snap=bkDump();DR.items=[];saveState();$('b_tx').value=__snap""")
    page.click('#dlg summary')
    with page.expect_event("load"):
        page.click("#b_im")
    page.wait_for_function("DR.ready && !LOADING && DR.items.length===1")
    check(js("localStorage.push_sub==='secret'"), "restore preserves local notification subscription")
    js("localStorage.removeItem('td_key');localStorage.removeItem('push_sub');localStorage.removeItem('fx_mt5')")
    sample = ['<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>']
    sample += [f'2025.05.05\t10:{i:02d}:00\t1.10000\t1.10100\t1.09800\t1.10050\t4' for i in reversed(range(50))]
    sample += ['2025.05.05\t10:00:00\t1.10000\t1.10200\t1.09900\t1.10100\t7', '2025.05.05,10:51,1.1,NaN,1.0,1.1']
    page.set_input_files('#csv',dict(name='file.tsv', mimeType='text/plain', buffer='\n'.join(sample).encode()))
    page.wait_for_function("SRCL==='CSV'")
    check(js("base.length===50 && base[0].volume===7 && base[0].high===1.102 && D[0].volume===23 && DEC===5"),
          "MetaTrader TSV sorted, deduplicated and validated with volume")
    check(js("parseCandles('2025-01-03T08:30:00-03:00,1,1,1,1').rows[0].time===Date.parse('2025-01-03T11:30Z')/1000"), "negative UTC offset")
    page.click('[aria-label="دو چارت"]')
    page.wait_for_function("document.querySelector('#second-chart [role=status]').textContent.includes('CSV')")
    check(js("!!document.querySelector('#second-chart canvas')"), "offline second chart")
    page.select_option('#second-chart select','m5')
    js("startReplay();$('slp').value='5';$('tpp').value='30';$('lot').value='0.1';open('B')")
    check(js("rp.alerts!==ALERTS && rp.alerts[0]!==ALERTS[0]"), "Replay has independent alerts")
    js("rp.alerts[0].on=false")
    start=js("rp.i")
    js("document.querySelector('[data-j=\"25\"]').click()")
    page.wait_for_timeout(300)
    check(js("rp.i")==start+1 and js("!rp.pos&&trades.length===1&&trades[0].why==='SL'"), "Replay jump stops at the actual exit")
    check(js("trades[0].sym==='EURUSD'&&trades[0].lots===.1&&trades[0].ot>0"), "Replay metadata saved")
    check(js("D.at(-1).li===rp.i"), "chart does not include future candles on auto pause")
    with page.expect_download() as downloaded:
        js("exportCandles()")
    candles=Path(downloaded.value.path()).read_text(encoding="utf-8-sig")
    check(len(candles.splitlines())==js("D.length")+1 and js("s=>parseCandles(s).rows.length===D.length",candles), "Replay candle CSV round-trip")
    js("PEND=[{price:1.09,type:'bl',side:'B'}];stopReplay();startReplay()")
    check(js("ALERTS[0].on && rp.alerts[0].on"), "Replay did not consume live alert")
    check(js("!PEND.length&&!rp.pos&&$('rclose').disabled"), "new Replay has no stale orders")
    js("""stopReplay();trades.push({...trades[0],sym:'GBPUSD',pnl:11,side:'S',note:'طرح, جدید "الف"'});save();openJournal()""")
    page.select_option('#m56 [data-filter="symbol"]','GBPUSD')
    check('+11.00' in page.inner_text('.m56hero') and page.locator('.m56t').count()==1, "symbol filter recalculates net and list")
    page.fill('#jsearch','طرح')
    with page.expect_download() as downloaded:
        page.click('#m56csv')
    data=list(csv.DictReader(io.StringIO(Path(downloaded.value.path()).read_text(encoding='utf-8-sig'))))
    check(len(data)==1 and data[0]['symbol']=='GBPUSD' and data[0]['note']=='طرح, جدید "الف"', 'filtered CSV preserves Persian notes and quotes')
    page.select_option('#m56 [data-filter="result"]','-1')
    check(page.is_disabled('#m56csv') and not page.locator('.m56t').count(), 'empty filter disables export')
    page.click('#jreset')
    check(page.locator('.m56t').count()==2, 'clear filters')
    page.click('#m56x')
    page.click('[aria-label="دو چارت"]')
    js("""MT5.ok=true;MT5.acc={login:1,server:'Demo',balance:10000,equity:10000,max_lot:.075,platform:'MT5',demo:true};
      MT5.tick={bid:1.1,ask:1.1002};SYMI={vstep:.01,vmin:.01,vmax:1};
      MT5.pos=[{ticket:11,lots:.1,symbol:'EURUSD',side:'B',price:1.08,current:1.1,profit:2,sl:1.07,tp:1.2},
      {ticket:22,lots:.4,symbol:'GBPUSD',side:'S',price:1.25,current:1.24,profit:3,sl:1.27,tp:1.22}];
      window.sent=[];mt=async(path,payload)=>{sent.push({path,payload});return {ticket:22}};
      syncLpos();openAcc()""")
    check(js("sizedLots(.001,true)===0&&sizedLots(.8,true)===.07"),'no rounding above lot limit or risk budget')
    page.click('#m60 [data-t="22"] [data-q="half"]')
    page.click('#m60 [data-t="22"] [data-q="be"]')
    check(js("sent.filter(x=>x.payload?.ticket===22).length===2 && sent.some(x=>x.payload?.volume===.2)&&sent.some(x=>x.payload?.sl===1.25)&&LPOS.ticket===11"),
          "account actions use clicked ticket even on another symbol")
    js("closeAcc();MT5.pos[0].lots=.04;MT5.pos[0].price=1.09;syncLpos()")
    check(js("LPOS.lots===.04&&LPOS.entry===1.09"),"updated position size and entry")
    js("window.sent=[];DRAFT={side:'B',lots:.1,sl:1.09,tp:1.12,entry:1.1};liveOrder('B','mkt')")
    check(js("!sent.some(x=>x.path==='/api/order')"),"file data cannot trigger live order")
    js("onPos({login:2,server:'Demo'})")
    check(js("!MT5.ok && !MT5.tick && !LPOS && !DRAFT"), "account change invalidates local trading state")
    js("startReplay();openTP()")
    old_lots=js("DRAFT.lots")
    page.click('#tpLotPlus')
    check(js("DRAFT.lots")>old_lots and js("$('tpp').value==='30'"), "full-page plus changes lot, not take-profit input")
    js("closeTP();stopReplay();onInd('ichihl');onInd('apivot')")
    page.wait_for_timeout(600)
    js("offInd('ichihl');offInd('apivot')")
    for width,height in [(360,740),(768,1024),(1366,800)]:
        page.set_viewport_size(dict(width=width,height=height))
        page.emulate_media(color_scheme='dark')
        js("openJournal()")
        check(js("document.querySelector('.jfilters').getBoundingClientRect().right<=innerWidth && document.querySelector('.m56body').scrollWidth<=innerWidth"),f"journal fits {width}px")
        page.click('#m56x')
    check(not errors and not js("document.getElementById('errbox')?.innerText"), f"browser errors {errors[:2]}")
    browser.close()
