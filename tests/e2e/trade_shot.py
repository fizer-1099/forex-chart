"""اسکرین‌شات از پنل و چارت معامله با چند پوزیشن (خروجی در /tmp). اجرا: python tests/e2e/trade_shot.py [پیشوند]"""
import os,sys
HERE=os.path.dirname(os.path.abspath(__file__))
from playwright.sync_api import sync_playwright
APP='file://'+os.path.abspath(os.path.join(HERE,'..','..','app','index.html'))
out=sys.argv[1] if len(sys.argv)>1 else 'before'
SETUP="""()=>{
 const px=D[D.length-1].close;window.__P0=px;window.__K=1.2/px*60000;MT5.ok=true;MT5.pf='mt5';MT5.url='http://x';MT5.tok='t';
 MT5.acc={balance:10000,equity:10123.4,profit:123.4,margin:310,free:9813,level:3265,currency:'USD',demo:true,platform:'MT5',max_lot:5,algo:true};
 MT5.tick={bid:px,ask:px+0.00012,time:Date.now()/1000};
 const sym=MT5S(SYM),pip=PIP;
 MT5.pos=[
  {ticket:1001,symbol:sym,side:'B',lots:0.10,price:px-30*pip,sl:px-60*pip,tp:px+40*pip,profit:30,current:px,time:0},
  {ticket:1002,symbol:sym,side:'B',lots:0.20,price:px-22*pip,sl:px-50*pip,tp:px+60*pip,profit:44,current:px,time:0},
  {ticket:1003,symbol:sym,side:'S',lots:0.10,price:px+18*pip,sl:px+55*pip,tp:px-40*pip,profit:18.5,current:px,time:0},
  {ticket:1004,symbol:sym,side:'B',lots:0.05,price:px-8*pip,sl:px-35*pip,tp:px+30*pip,profit:4,current:px,time:0},
  {ticket:1005,symbol:sym,side:'S',lots:0.30,price:px+6*pip,sl:px+40*pip,tp:px-25*pip,profit:-9.5,current:px,time:0},
  {ticket:1006,symbol:'GBPUSD',side:'B',lots:0.10,price:1.25,sl:1.24,tp:1.27,profit:-6,current:1.25,time:0}];
 MT5.orders=[{ticket:2001,symbol:sym,type:'bl',side:'B',lots:0.1,price:px-45*pip,sl:0,tp:0}];
 MT5.trails=[];MTSIG='';syncLpos();
}"""
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={'width':390,'height':844})
    pg.on('pageerror',lambda e:print('PAGEERR',e))
    pg.route('**/cdnjs.cloudflare.com/**',lambda r:r.fulfill(body=open(os.path.join(HERE,'stub_lw.js')).read(),content_type='application/javascript'))
    pg.route('http*://**',lambda r: r.abort() if 'cdn' not in r.request.url else r.continue_())
    pg.goto(APP); pg.wait_for_timeout(1200)
    pg.evaluate(SETUP); pg.wait_for_timeout(500)
    pg.screenshot(path=f'/tmp/{out}_chart.png')
    pg.evaluate("openTrade()"); pg.wait_for_timeout(500); pg.screenshot(path=f'/tmp/{out}_trade_manage.png')
    pg.evaluate("NEWT=true;mkDraft();buildTrade()"); pg.wait_for_timeout(400); pg.screenshot(path=f'/tmp/{out}_trade_new.png')
    pg.evaluate("openTP()"); pg.wait_for_timeout(500); pg.screenshot(path=f'/tmp/{out}_tp.png')
    b.close()
