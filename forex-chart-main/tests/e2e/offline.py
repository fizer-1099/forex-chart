"""Install a local service worker, verify a cold offline launch, and check optional portable HTML."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from functools import partial
from pathlib import Path
import threading
import sys
from browser_fixture import ROOT, launch
from playwright.sync_api import sync_playwright


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(ROOT)))
origin = 'http://127.0.0.1:%s/' % server.server_port
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    with sync_playwright() as pw:
        browser = launch(pw)
        context = browser.new_context()
        page = context.new_page()
        page.set_default_timeout(12000)
        errors = []
        page.on('pageerror', lambda e: errors.append(e.stack or str(e)))
        page.goto(origin)
        page.wait_for_function('!!navigator.serviceWorker.controller && DR.ready && D.length>10')
        assert page.evaluate("async()=>!!(await caches.match('lw.js'))")
        assert page.evaluate("async()=>!!(await caches.match('config.js'))")
        assert page.evaluate("async()=>!(await caches.match('/api/sync'))")
        context.set_offline(True)
        page.reload(wait_until='domcontentloaded')
        page.wait_for_function("DR.ready && D.length > 10 && !LOADING")
        page.click('[aria-label="دو چارت"]')
        page.wait_for_selector('#second-chart canvas')
        page.click('[aria-label="دو چارت"]')
        with page.expect_download() as downloaded:
            page.click('[aria-label="عکس چارت"]')
        assert Path(downloaded.value.path()).read_bytes()[:8] == b'\x89PNG\r\n\x1a\n'
        print('PASS offline reload, second chart and PNG export')
        context.close()
        if len(sys.argv)>1:
            portable=Path(sys.argv[1]).read_text()
            page=browser.new_page()
            page.set_default_timeout(10000)
            page.on('pageerror', lambda e: errors.append(e.stack or str(e)))
            requests=[]
            def respond(route):
                requests.append(route.request.url)
                if route.request.url == origin+'portable.html':
                    route.fulfill(body=portable,content_type='text/html; charset=utf-8')
                else:
                    route.abort()
            page.route('**/*',respond)
            page.goto(origin+'portable.html')
            page.wait_for_function('window.FX_PORTABLE && D.length>10 && DR.ready && !LOADING')
            page.evaluate("startReplay();step();stopReplay();openMenu()")
            assert 'خروجی CSV کندل‌ها' in page.inner_text('#dlg')
            assert requests == [origin+'portable.html'], requests
            print('PASS portable document, Replay and menu without external requests')
        assert not errors, errors[:2]
        browser.close()
finally:
    server.shutdown()
    server.server_close()
