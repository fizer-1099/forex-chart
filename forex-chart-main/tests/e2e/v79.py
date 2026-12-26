"""App lock with a Chromium virtual platform authenticator on localhost."""
from playwright.sync_api import sync_playwright
from browser_fixture import ROOT,launch

with sync_playwright() as pw:
    browser=launch(pw)
    p=browser.new_page(viewport=dict(width=390,height=844),service_workers="block")
    p.set_default_timeout(7000)
    errors=[]
    p.on("pageerror",lambda e: errors.append(e.message))
    def serve(r):
        file=r.request.url.removeprefix('http://localhost:3339/')
        if '/' in file or not (ROOT/file).is_file():
            r.abort()
        else:
            r.fulfill(path=ROOT/file)
    p.route('**/*',serve)
    session=p.context.new_cdp_session(p)
    session.send("WebAuthn.enable")
    aid=session.send("WebAuthn.addVirtualAuthenticator",{"options":{
        "protocol":"ctap2","transport":"internal","hasResidentKey":True,
        "hasUserVerification":True,"isUserVerified":True,"automaticPresenceSimulation":True
    }})['authenticatorId']
    p.goto('http://localhost:3339/index.html')
    p.wait_for_function('DR.ready && !LOADING')
    lock='[aria-label="قفل برنامه"]'
    p.click(lock)
    p.fill('#lk .p1','۱۲۳۴')
    p.fill('#lk .p2','1234')
    p.click('#lk .manage')
    def opened():
        try:p.wait_for_selector('#lk',state='detached')
        except Exception:
            print(p.inner_text('#lk'),errors)
            raise
    opened()
    assert p.evaluate("!!localStorage.lk_bio && !bkDump().includes('lk_')")
    print('PASS registration and backup exclusions')
    p.reload()
    p.press('#lk .p1','Escape')
    p.fill('#lk .p1','9999')
    p.click('#lk .ok')
    p.wait_for_function("document.querySelector('#lk .er').textContent.includes('درست نیست')")
    assert p.evaluate("document.querySelector('#lk').matches(':modal')")
    print('PASS restart locked, Escape and incorrect PIN rejected')
    p.click('#lk .scan')
    opened()
    print('PASS verified WebAuthn assertion')
    p.evaluate('Pro81.gate()')
    p.click('#gate81')
    p.wait_for_function("!!localStorage.lk_trade81")
    assert p.evaluate("localStorage.lk_bio!==localStorage.lk_trade81 && !bkDump().includes('lk_trade81')")
    p.evaluate('tradeIdentity81(false)')
    print('PASS dedicated order credential with virtual WebAuthn')
    p.click(lock)
    session.send('WebAuthn.setResponseOverrideBits',{'authenticatorId':aid,'isBogusSignature':True})
    p.click('#lk .scan')
    p.wait_for_function("document.querySelector('#lk .er').textContent.includes('لغو')")
    p.fill('#lk .p1','1234')
    p.click('#lk .manage')
    opened()
    assert p.evaluate("!!localStorage.lk_pin && !localStorage.lk_bio")
    print('PASS invalid signature rejected, PIN fallback, disable biometric')
    p.click(lock)
    p.fill('#lk .p1','1234')
    p.click('#lk .x')
    opened()
    p.click('[aria-label="دو چارت"]')
    p.wait_for_selector('#second-chart canvas')
    p.set_viewport_size(dict(width=1200,height=700))
    p.wait_for_function("document.querySelector('#second-chart').getBoundingClientRect().left>300")
    grip=p.locator('#grip').bounding_box()
    p.mouse.move(grip['x']+8,grip['y']+100)
    p.mouse.down()
    p.mouse.move(grip['x']-48,grip['y']+100,steps=6)
    p.mouse.up()
    assert p.evaluate("localStorage.fx_split_w.endsWith('px')")
    assert not errors,errors
    print('PASS landscape split and resize')
    p.evaluate("localStorage.setItem('lk_pin','2014451461')")
    p.reload()
    p.fill('#lk .p1','۵۲۷۳')
    p.click('#lk .ok')
    opened()
    assert p.evaluate("localStorage.lk_pin.includes('.')")
    print('PASS version 78 PIN migration')
    p.evaluate("""() => {
        Object.defineProperty(document,'hidden',{value:true,configurable:true});
        document.dispatchEvent(new Event('visibilitychange'));
        delete document.hidden;
        const now=Date.now;
        Date.now=()=>now()+61000;
        document.dispatchEvent(new Event('visibilitychange'));
        Date.now=now;
    }""")
    p.wait_for_selector('#lk')
    p.evaluate("""window.Capacitor={isNativePlatform:()=>true,Plugins:{NativeBiometric:{
        isAvailable:async()=>({isAvailable:true}),
        verifyIdentity:async o=>{if(o.useFallback!==false||window.fail)throw Error('declined')}
    }}}""")
    p.fill('#lk .p1','5273')
    p.click('#lk .manage')
    opened()
    assert p.evaluate("localStorage.lk_bio==='native'")
    p.click(lock)
    p.evaluate("window.fail=true")
    p.click('#lk .scan')
    p.wait_for_function("document.querySelector('#lk .er').textContent.includes('لغو')")
    p.evaluate("window.fail=false")
    p.click('#lk .scan')
    opened()
    assert not errors,errors
    print('PASS auto-lock, simulated native refusal and approval')
    browser.close()
