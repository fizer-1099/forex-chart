"""پل بین اپ و MetaTrader (MT5 یا MT4) روی VPS ویندوزی.
- فقط روی 127.0.0.1 گوش می‌دهد؛ با Cloudflare Tunnel (HTTPS) در دسترس اپ قرار می‌گیرد.
- همه درخواست‌ها نیاز به هدر X-Token دارند.
- پیش‌فرض: فقط حساب دمو. حساب واقعی فقط با ALLOW_REAL=1.
- پلتفرم با متغیر MT_PLATFORM انتخاب می‌شود: mt5 (پیش‌فرض) یا mt4 (با اکسپرت FxBridge.mq4).
"""
import math
import os, re, time, hmac, hashlib, html, logging, threading, uuid, json as _json, urllib.request, urllib.error
from logging.handlers import RotatingFileHandler
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from flask import Flask, request, jsonify, has_request_context, Response, send_from_directory, abort, make_response
from flask_cors import CORS
from backends import BErr, make_backend, checked_volume

_LOG_DIR = os.path.dirname(os.path.abspath(__file__))
log = logging.getLogger("fxbridge")
log.setLevel(logging.INFO)
if not log.handlers:
    _fh = RotatingFileHandler(os.path.join(_LOG_DIR, "bridge.log"), maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    _fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(_fh)
    _sh = logging.StreamHandler()
    _sh.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
    log.addHandler(_sh)
_LOG_SEEN = {}


def log_once(key, msg, every=300):
    """خطای تکراری حلقه‌های پس‌زمینه را حداکثر هر چند دقیقه یک‌بار می‌نویسد (بدون پر کردن دیسک)."""
    now = time.time()
    if now - _LOG_SEEN.get(key, 0) >= every:
        _LOG_SEEN[key] = now
        log.error(msg, exc_info=True)


def H(x):
    """escape برای پیام‌های تلگرام (parse_mode=HTML): نام نماد، عنوان خبر و متن خطا ممکن است < یا & داشته باشند."""
    return html.escape(str(x), quote=False)


TOKEN = os.environ.get("BRIDGE_TOKEN", "")
MAX_LOT = float(os.environ.get("MAX_LOT", "0.1"))
if not math.isfinite(MAX_LOT) or MAX_LOT <= 0:
    raise SystemExit("MAX_LOT باید عددی مثبت باشد")
ALLOW_REAL = os.environ.get("ALLOW_REAL", "0") == "1"
UTC_OFFSET_H = os.environ.get("MT5_UTC_OFFSET")  # اختلاف ساعت سرور بروکر با UTC (ساعت)
PORT = int(os.environ.get("BRIDGE_PORT", "8787"))
EA_PORT = int(os.environ.get("EA_PORT", "80"))  # پورت مخصوص اکسپرت MT4 (MT4 فقط پورت 80/443 را در WebRequest می‌پذیرد)
PLATFORM = os.environ.get("MT_PLATFORM", "both").strip().lower()  # mt5 | mt4 | both
if len(TOKEN) < 24 or TOKEN.startswith("PUT_A_LONG"):
    raise SystemExit("BRIDGE_TOKEN باید حداقل ۲۴ کاراکتر باشد و مقدار نمونه نباشد")
# کلید فقط‌خواندنی برای SSE: توکن اصلی (که اجازه معامله دارد) هیچ‌وقت داخل URL نمی‌رود
STREAM_KEY = hmac.new(TOKEN.encode(), b"fxbridge-stream-v1", hashlib.sha256).hexdigest()[:40]
STREAM_ALLOW_TOKEN = os.environ.get("STREAM_ALLOW_TOKEN", "0") == "1"  # سازگاری با اپ قدیمی؛ بعد از به‌روزرسانی اپ 0 کنید

# هر دو پلتفرم می‌توانند همزمان فعال باشند؛ اپ با هدر X-Platform یکی را انتخاب می‌کند
BACKENDS = {}
for _k in (["mt5", "mt4"] if PLATFORM in ("both", "auto", "") else [PLATFORM]):
    try:
        BACKENDS[_k] = make_backend(_k, UTC_OFFSET_H)
    except Exception as _e:
        print(f"پلتفرم {_k} فعال نشد: {_e}")
if not BACKENDS:
    raise SystemExit("هیچ پلتفرمی فعال نشد (MT_PLATFORM را mt4 یا mt5 بگذارید)")
DEFAULT = BACKENDS.get("mt5") or BACKENDS["mt4"]
_tl = threading.local()


def _cur():
    b = getattr(_tl, "be", None)
    if b is not None:
        return b
    if has_request_context():
        k = (request.headers.get("X-Platform") or request.args.get("platform") or "").strip().lower()
        if k:
            if k not in BACKENDS:
                raise BErr(f"پلتفرم {k.upper()} روی پل فعال نیست (MT_PLATFORM در run.bat را بررسی کنید)", 400)
            return BACKENDS[k]
    return DEFAULT


class _Proxy:
    def __getattr__(self, n):
        return getattr(_cur(), n)


BE = _Proxy()

app = Flask(__name__)
CORS(app, allow_headers=["X-Token", "Content-Type", "X-Platform", "X-Account"])


@app.errorhandler(BErr)
def _berr(e):
    return jsonify(error=e.msg), e.code


@app.errorhandler(KeyError)
def _keyerr(e):
    return jsonify(error=f"پارامتر لازم ارسال نشده: {e.args[0] if e.args else ''}"), 400


@app.errorhandler(ValueError)
@app.errorhandler(TypeError)
def _valerr(e):
    return jsonify(error=f"مقدار نامعتبر: {e}"), 400


@app.errorhandler(Exception)
def _anyerr(e):
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        return jsonify(error=e.description or e.name), e.code
    log.error("خطای پیش‌بینی‌نشده در %s", request.path, exc_info=True)
    return jsonify(error="خطای داخلی پل؛ فایل bridge.log را ببینید"), 500


@app.after_request
def _gzip(r):
    """پاسخ‌های JSON بزرگ (کندل‌ها) فشرده می‌شوند تا بارگذاری سریع‌تر شود."""
    try:
        if (r.status_code != 200 or r.direct_passthrough or r.mimetype != "application/json" or "Content-Encoding" in r.headers
                or "gzip" not in request.headers.get("Accept-Encoding", "")):
            return r
        data = r.get_data()
        if len(data) < 4096:
            return r
        import gzip
        z = gzip.compress(data, compresslevel=3)
        r.set_data(z)
        r.headers["Content-Encoding"] = "gzip"
        r.headers["Content-Length"] = str(len(z))
        r.headers["Vary"] = "Accept-Encoding"
    except Exception:
        pass
    return r


@app.before_request
def auth():
    if request.method == "OPTIONS":
        return None
    if request.endpoint in ("web_index", "web_file"):
        return None  # خود فایل‌های اپ (بدون هیچ اطلاعات محرمانه)؛ APIها همچنان توکن می‌خواهند
    if request.path == "/api/stream":
        if hmac.compare_digest(request.args.get("sk", ""), STREAM_KEY):
            return None
        if STREAM_ALLOW_TOKEN and hmac.compare_digest(request.args.get("token", ""), TOKEN):
            return None
    if not hmac.compare_digest(request.headers.get("X-Token", ""), TOKEN):
        return jsonify(error="unauthorized"), 401


def guard():
    a = BE.account()
    if a is None:
        return f"{BE.name} آماده نیست"
    if has_request_context():
        expected = request.headers.get("X-Account")
        if expected and expected != str(a["login"]):
            return "حساب متاتریدر تغییر کرده است. دوباره متصل شوید"
    if not a["algo"]:
        return BE.algo_hint
    if not a["demo"] and not ALLOW_REAL:
        return "حساب واقعی مسدود است (ALLOW_REAL=1 لازم است)"
    return None


# ---- مسیرهای اختصاصی اکسپرت MT4 ----
@app.post("/ea/poll")
def ea_poll():
    b = BACKENDS.get("mt4")
    if b is None:
        return jsonify(error="MT4 روی پل فعال نیست (MT_PLATFORM)"), 400
    d = _json.loads(request.get_data().decode("utf-8", "replace").replace("\x00", "") or "{}")
    return b.ea_poll(d), 200, {"Content-Type": "text/plain; charset=utf-8"}


@app.post("/ea/result")
def ea_result():
    b = BACKENDS.get("mt4")
    if b is None:
        return jsonify(error="MT4 روی پل فعال نیست (MT_PLATFORM)"), 400
    b.ea_result(request.args["id"], request.args.get("last", "1") == "1", request.get_data().decode("utf-8", "replace"))
    return "ok"


# ---- سرو کردن خود اپ از روی پل (برای وقتی github.io در دسترس نیست) ----
HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = next((d for d in (os.environ.get("APP_DIR"), os.path.join(HERE, "app"), os.path.join(HERE, "..", "app"))
                if d and os.path.isfile(os.path.join(d, "index.html"))), None)
WEB_FILES = {"index.html", "sw.js", "manifest.webmanifest", "icon-192.png", "icon-512.png", "lw.js", "pro81.js", "pro82.js", "config.js", "LICENSE-lightweight-charts.txt"}
LW_URLS = ("https://cdn.jsdelivr.net/npm/lightweight-charts@4.1.3/dist/lightweight-charts.standalone.production.js",
           "https://unpkg.com/lightweight-charts@4.1.3/dist/lightweight-charts.standalone.production.js")


def _ensure_lw():
    """اگر کتابخانه نمودار کنار اپ نیست، یک‌بار دانلود می‌شود تا اپ به CDN بیرونی وابسته نباشد."""
    if not APP_DIR or os.path.isfile(os.path.join(APP_DIR, "lw.js")):
        return
    for u in LW_URLS:
        try:
            data = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "fxapp"}), timeout=25).read()
            if len(data) > 50000:
                with open(os.path.join(APP_DIR, "lw.js"), "wb") as f:
                    f.write(data)
                print("کتابخانه نمودار دانلود شد (lw.js)")
                return
        except Exception:
            continue
    print("دانلود کتابخانه نمودار ممکن نشد؛ اپ از CDN استفاده می‌کند")


@app.get("/")
def web_index():
    if not APP_DIR:
        return "پوشه app کنار پل پیدا نشد (APP_DIR را در run.bat بگذارید یا پوشه app را کنار mt5-bridge کپی کنید)", 404
    import re
    html = open(os.path.join(APP_DIR, "index.html"), encoding="utf-8").read()
    if os.path.isfile(os.path.join(APP_DIR, "lw.js")):
        html = re.sub(r'<script src="https://cdnjs\.cloudflare\.com/ajax/libs/lightweight-charts[^"]*"></script>', '<script src="lw.js"></script>', html, count=1)
    return Response(html, mimetype="text/html", headers={"Cache-Control": "no-cache"})


@app.get("/<path:f>")
def web_file(f):
    if not APP_DIR or f not in WEB_FILES:
        abort(404)
    if f == "index.html":
        return web_index()
    return send_from_directory(APP_DIR, f, max_age=0)


@app.get("/api/platforms")
def platforms():
    out = {}
    for k, b in BACKENDS.items():
        try:
            a = b.account()
        except Exception:
            a = None
        out[k] = dict(online=a is not None, login=a["login"] if a else None, server=a["server"] if a else None,
                      demo=a["demo"] if a else None)
    return jsonify(platforms=out, default=DEFAULT.name.lower())


@app.get("/api/ping")
def ping():
    a = BE.account()
    if a is None:
        return jsonify(error=f"{BE.name} آماده نیست" + (" (اکسپرت FxBridge در MT4 وصل نیست)" if BE.name == "MT4" else "")), 503
    return jsonify(login=a["login"], server=a["server"], demo=a["demo"], balance=a["balance"], equity=a["equity"],
                   currency=a["currency"], allow_real=ALLOW_REAL, max_lot=MAX_LOT, algo=a["algo"],
                   ai=bool(ai_conf()["key"]), tg=bool(all(tg_conf())), platform=BE.name, stream_key=STREAM_KEY)


@app.get("/api/candles")
def candles():
    sym = request.args["symbol"]
    n = min(int(request.args.get("n", "5000")), 50000)
    d, rows = BE.candles(sym, request.args.get("tf", "m15"), n)
    return jsonify(digits=d, rows=rows)


@app.get("/api/tick")
def tick():
    t = BE.tick(request.args["symbol"])
    if t is None:
        return jsonify(error="no tick"), 404
    return jsonify(t)


def _pos_payload(b):
    ps, os_ = b.positions()
    a = b.account()
    if a is None:
        raise BErr(f"{b.name} آماده نیست", 503)
    pf = b.name.lower()
    return dict(positions=ps, orders=os_, login=a["login"], server=a["server"], balance=a["balance"], equity=a["equity"], profit=a["profit"],
                free=a["free"], margin=a["margin"], level=a["level"],
                trails=[dict(ticket=t["ticket"], dist=t["dist"]) for t in TRAILS if t["pf"] == pf])


@app.get("/api/positions")
def positions():
    return jsonify(_pos_payload(_cur()))


STREAMS = {"n": 0}
_streams_lock = threading.Lock()


@app.get("/api/stream")
def stream():
    """قیمت زنده و پوزیشن‌ها به‌صورت Server-Sent Events (بدون پرس‌وجوی مکرر)."""
    sym = request.args["symbol"]
    b = _cur()
    with _streams_lock:
        if STREAMS["n"] >= 8:
            return jsonify(error="تعداد اتصال‌های زنده زیاد است"), 429
        STREAMS["n"] += 1

    def gen():
        try:
            yield "retry: 3000\n\n"
            last_t, last_p, t_pos, t_ka = None, "", 0.0, time.time()
            while True:
                now = time.time()
                try:
                    t = b.tick(sym)
                except BErr as e:
                    yield "event: err\ndata: " + _json.dumps(dict(error=e.msg), ensure_ascii=False) + "\n\n"
                    t_ka = time.time()
                    time.sleep(2)
                    continue
                if t:
                    key = (t["bid"], t["ask"], t["time"])
                    if key != last_t:
                        last_t, t_ka = key, now
                        yield "event: tick\ndata: " + _json.dumps(t) + "\n\n"
                if now - t_pos >= 1.0:
                    t_pos = now
                    try:
                        js = _json.dumps(_pos_payload(b), ensure_ascii=False)
                        if js != last_p:
                            last_p, t_ka = js, now
                            yield "event: pos\ndata: " + js + "\n\n"
                    except BErr:
                        pass
                if now - t_ka >= 4:
                    t_ka = now
                    yield "event: ka\ndata: 1\n\n"
                time.sleep(0.1)
        finally:
            with _streams_lock:
                STREAMS["n"] -= 1

    return Response(gen(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"})


ORDER_LOCK = threading.Lock()
ORDER_SEEN = {}  # client_id -> (زمان، پاسخ)؛ جلوگیری از ثبت دوباره‌ی سفارش با دوبار لمس یا تلاش مجدد شبکه


def _dedupe(cid):
    now = time.time()
    for k in [k for k, v in ORDER_SEEN.items() if now - v[0] > 120]:
        ORDER_SEEN.pop(k, None)
    return ORDER_SEEN.get(cid) if cid else None


@app.post("/api/order")
def order():
    d = request.get_json(force=True) or {}
    if not isinstance(d, dict):
        return jsonify(error="درخواست نامعتبر"), 400
    raw_id = str(d.get("cid") or "")
    if len(raw_id) > 64:
        return jsonify(error="شناسه سفارش طولانی است"), 400
    cid = (BE.name, request.headers.get("X-Account"), raw_id) if raw_id else None
    with ORDER_LOCK:
        hit = _dedupe(cid)
        if hit:
            if hit[2] != d:
                return jsonify(error="سفارش با همین شناسه و مشخصات دیگری ثبت شده است"), 409
            return jsonify(dict(hit[1], duplicate=True))
        resp = make_response(_order_locked(d))
        if cid and resp.status_code == 200:
            ORDER_SEEN[cid] = (time.time(), resp.get_json(), d)
        return resp


def _number(value):
    if isinstance(value, bool):
        raise BErr("عدد نامعتبر است", 400)
    number = float(value)
    if not math.isfinite(number):
        raise BErr("عدد نامعتبر است", 400)
    return number


def _order_locked(d):
    g = guard()
    if g:
        return jsonify(error=g), 403
    sym, side, typ = d["symbol"], d["side"], d.get("type", "mkt")
    if not isinstance(sym, str) or not sym.strip() or side not in ("B", "S"):
        return jsonify(error="نماد یا جهت معامله نامعتبر"), 400
    if typ not in ("mkt", "bl", "sl", "bs", "ss") or (typ != "mkt" and typ[0].upper() != side):
        return jsonify(error="نوع سفارش با جهت معامله سازگار نیست"), 400
    lots, sl, tp = _number(d["lots"]), _number(d.get("sl") or 0), _number(d.get("tp") or 0)
    if tp < 0:
        return jsonify(error="حد سود نامعتبر است"), 400
    if lots <= 0:
        return jsonify(error="حجم باید بیشتر از صفر باشد"), 400
    info = BE.symbol_info(sym)
    if info is None:
        return jsonify(error="نماد پیدا نشد"), 404
    if sl <= 0:
        return jsonify(error="حد ضرر (SL) الزامی است"), 400
    if lots > MAX_LOT:
        return jsonify(error=f"حجم بیشتر از سقف MAX_LOT={MAX_LOT} است"), 400
    lots = checked_volume(lots, info["volume_step"] or 0.01, info["volume_min"], min(info["volume_max"], MAX_LOT))
    t = BE.tick(sym)
    if t is None:
        return jsonify(error="قیمت نماد در دسترس نیست"), 503
    spread_error = _check_spread_guard(sym, info, t)
    if spread_error:
        return jsonify(error=spread_error), 409
    if typ != "mkt":
        price = _number(d["price"])
        market = t["ask"] if side == "B" else t["bid"]
        if price <= 0 or not (price < market if typ in ("bl", "ss") else price > market):
            return jsonify(error="قیمت سفارش نسبت به بازار در سمت اشتباه است"), 400
    else:
        price = t["ask"] if side == "B" else t["bid"]
    if (side == "B" and sl >= price) or (side == "S" and sl <= price):
        return jsonify(error="SL در سمت اشتباه است"), 400
    why = _rules_check(BE, sym, lots, abs(price - sl), info, manual=True)
    if why:
        return jsonify(error="قوانین ریسک: " + why), 403
    if tp and ((side == "B" and tp <= price) or (side == "S" and tp >= price)):
        return jsonify(error="TP در سمت اشتباه است"), 400
    # History may take several seconds. Check the same terminal again before submission.
    problem = guard()
    if problem:
        return jsonify(error=problem), 403
    current = BE.account()
    if (not current or ("expected_demo" in d and bool(current.get("demo")) != d["expected_demo"])
            or ("expected_server" in d and current.get("server") != d["expected_server"])):
        return jsonify(error="حساب یا نوع حساب تغییر کرده است. دوباره متصل شوید"), 409
    if MAX_SPREAD_CFG.get("enabled") or MAX_SPREAD_CFG.get("quote_seconds"):
        problem = _check_spread_guard(sym, info, BE.tick(sym) or {})
        if problem:
            return jsonify(error=problem),409
    res = BE.order(sym, side, typ, lots, price, sl, tp)
    log.info("order %s %s %s lots=%s sl=%s tp=%s -> %s", sym, side, typ, lots, sl, tp, res)
    return jsonify(res)


@app.post("/api/modify")
def modify():
    g = guard()
    if g:
        return jsonify(error=g), 403
    d = request.get_json(force=True)
    sl, tp = _number(d.get("sl") or 0), _number(d.get("tp") or 0)
    if tp < 0:
        return jsonify(error="حد سود نامعتبر است"), 400
    if sl <= 0:
        return jsonify(error="حد ضرر (SL) الزامی است"), 400
    return jsonify(BE.modify(int(d["ticket"]), sl, tp))


@app.post("/api/close")
def close():
    g = guard()
    if g:
        return jsonify(error=g), 403
    d = request.get_json(force=True)
    k = (BE.name.lower(), int(d["ticket"]))
    vol = d.get("volume")
    if vol is not None:
        vol = _number(vol)
        if not vol > 0:
            return jsonify(error="حجم بستن نامعتبر است"), 400
    MANUAL[k] = time.time()  # بستن دستی از اپ؛ در پیام تلگرام «دستی» نوشته می‌شود
    try:
        return jsonify(BE.close(int(d["ticket"]), vol))
    except Exception:
        MANUAL.pop(k, None)
        raise



def _check_spread_guard(sym, info, tick):
    max_age = MAX_SPREAD_CFG.get("quote_seconds", 0)
    if max_age and not abs(time.time()-float(tick.get("time") or 0)) <= max_age:
        return "زمان آخرین قیمت ترمینال خارج از محدوده است"
    if not MAX_SPREAD_CFG.get("enabled"):
        return None
    limit = MAX_SPREAD_CFG.get("by_symbol", {}).get(sym.upper()) or MAX_SPREAD_CFG.get("max_pips")
    if not limit or limit <= 0:
        return None
    # MT4 caches the symbol specifications, so use the execution quote for the spread.
    bid, ask = tick.get("bid"), tick.get("ask")
    if not bid or not ask or not (math.isfinite(ask) and math.isfinite(bid) and 0 < bid <= ask):
        return "قیمت معتبر برای بررسی اسپرد موجود نیست"
    spread = (ask - bid) / _pipsize(info)
    if spread > limit + 1e-8:
        return f"اسپرد فعلی ({spread:.1f} پیپ) از سقف مجاز ({limit:.1f} پیپ) بیشتر است"
    return None


@app.post("/api/close_bulk")
def close_bulk():
    g = guard()
    if g:
        return jsonify(error=g), 403
    d = request.get_json(force=True) or {}
    mode = d.get("mode") if isinstance(d, dict) else None
    if mode not in ("all", "winners", "losers", "partial"):
        return jsonify(error="نوع بستن گروهی نامعتبر است"), 400
    if mode == "partial":
        pct = _number(d["pct"])
        if not 0.05 <= pct <= 0.95:
            return jsonify(error="درصد بستن باید بین ۵ و ۹۵ باشد"), 400
    sym_filter = str(d.get("symbol") or "").strip()
    ps, _ = BE.positions()
    closed, failed = [], []
    for p in ps:
        if sym_filter and p.get("symbol") != sym_filter:
            continue
        pnl = float(p.get("profit") or 0)
        if mode == "winners" and pnl <= 0:
            continue
        if mode == "losers" and pnl >= 0:
            continue
        vol = None
        if mode == "partial":
            info = BE.symbol_info(p["symbol"])
            if not info:
                failed.append({"ticket": p["ticket"], "error": "مشخصات نماد نامعلوم است"})
                continue
            step = float(info.get("volume_step") or 0.01)
            vmin = float(info.get("volume_min") or 0.01)
            vol = round(math.floor(float(p["lots"]) * pct / step + 1e-9) * step, 8)
            if vol < vmin or round(float(p["lots"]) - vol, 8) < vmin:
                failed.append({"ticket": p["ticket"], "error": "حجم برای بستن جزئی کافی نیست"})
                continue
        k = (BE.name.lower(), int(p["ticket"]))
        MANUAL[k] = time.time()
        try:
            res = BE.close(int(p["ticket"]), vol)
            closed.append({"ticket": p["ticket"], "volume": vol or p["lots"], "res": res})
        except Exception as ex:
            MANUAL.pop(k, None)
            failed.append({"ticket": p["ticket"], "error": getattr(ex, "msg", str(ex))})
    if mode == "all" and not sym_filter:
        os_ = BE.positions()[1]  # (پوزیشن‌ها، سفارش‌های pending)؛ تابع BE.orders() وجود ندارد و «بستن همه» کرش می‌کرد
        for o in os_:
            try:
                BE.cancel(int(o["ticket"]))
            except Exception as ex:
                failed.append({"ticket": o["ticket"], "error": getattr(ex, "msg", str(ex))})
    log.info("close_bulk mode=%s symbol=%s closed=%d failed=%d", mode, sym_filter or "*", len(closed), len(failed))
    return jsonify(ok=0 if failed and not closed else 1, closed=closed, failed=failed)


@app.get("/api/symbols")
def symbols():
    # نمادهای روشن در Market Watch
    return jsonify(BE.symbols(request.args.get("all") == "1"))


@app.get("/api/symbol")
def symbol():
    i = BE.symbol_info(request.args["symbol"])
    if i is None:
        return jsonify(error="نماد پیدا نشد"), 404
    return jsonify(tick_value=i["tick_value"], tick_size=i["tick_size"], digits=i["digits"],
                   spread=i["spread"], volume_min=i["volume_min"], volume_step=i["volume_step"],
                   volume_max=i["volume_max"])


@app.get("/api/watch")
def watch():
    return jsonify(BE.watch([s for s in request.args.get("symbols", "").split(",") if s]))


SYNC_LOCK = threading.Lock()
SYNC_DAY = re.compile(r"day-([0-9]{8})[.]json")


def _sync_days(d):
    if not os.path.isdir(d):
        return []
    return sorted((m[1] for n in os.listdir(d) if (m := SYNC_DAY.fullmatch(n))), reverse=True)


@app.route("/api/sync", methods=["GET", "POST"])
def sync():
    """Authenticated latest snapshot and up to 30 daily recovery points."""
    directory = os.path.join(HERE, "sync")
    if request.method == "GET":
        with SYNC_LOCK:
            if "days" in request.args:
                return jsonify(days=_sync_days(directory))
            day = request.args.get("day")
            if day is not None and not re.fullmatch(r"[0-9]{8}", day):
                return jsonify(error="تاریخ نامعتبر"), 400
            path = os.path.join(directory, f"day-{day}.json" if day else "latest.json")
            if not os.path.isfile(path):
                return jsonify(error="نسخه‌ای برای این تاریخ پیدا نشد"), 404
            with open(path, encoding="utf-8") as f:
                return Response(f.read(), mimetype="application/json", headers={"Cache-Control": "no-store"})
    limit = 3_000_000
    if (request.content_length or 0) > limit:
        return jsonify(error="too large"), 413
    body = request.stream.read(limit + 1)
    if len(body) > limit:
        return jsonify(error="too large"), 413
    try:
        snapshot = _json.loads(body)
        _json.dumps(snapshot, allow_nan=False)
        values = snapshot["data"]
        if not (snapshot["app"] == "fxchart" and snapshot.get("v", 1) == 1
                and isinstance(values, dict) and values and all(isinstance(v, str) for v in values.values())):
            raise ValueError
        # Older clients included their device-specific Web Push subscription.
        for key in ("fx_mt5", "td_key", "push_sub", "lk_pin", "lk_bio", "lk_trade81"):
            values.pop(key, None)
        if not values:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        return jsonify(error="bad backup"), 400
    with SYNC_LOCK:
        os.makedirs(directory, exist_ok=True)
        for name in (f"day-{time.strftime('%Y%m%d')}.json", "latest.json"):
            path = os.path.join(directory, name)
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                _json.dump(snapshot, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(path + ".tmp", path)
        for old in _sync_days(directory)[30:]:
            os.remove(os.path.join(directory, f"day-{old}.json"))
    return jsonify(ok=True)


@app.get("/api/history")
def history():
    return jsonify(BE.history(int(request.args["from"]), int(request.args["to"])))


@app.get("/api/margin")
def margin():
    sym, side, lots = request.args["symbol"], request.args.get("side", "B"), float(request.args["lots"])
    m, free = BE.margin(sym, side, lots)
    return jsonify(margin=m, free=free)


@app.post("/api/modifyorder")
def modifyorder():
    g = guard()
    if g:
        return jsonify(error=g), 403
    d = request.get_json(force=True)
    sl = _number(d.get("sl") or 0)
    price, tp = _number(d["price"]), _number(d.get("tp") or 0)
    if price <= 0 or tp < 0:
        return jsonify(error="قیمت یا حد سود نامعتبر است"), 400
    if sl <= 0:
        return jsonify(error="حد ضرر (SL) الزامی است"), 400
    return jsonify(BE.modify_order(int(d["ticket"]), price, sl, tp))


@app.post("/api/cancel")
def cancel():
    g = guard()
    if g:
        return jsonify(error=g), 403
    return jsonify(BE.cancel(int(request.get_json(force=True)["ticket"])))


# ===================== اخبار، تقویم اقتصادی و تحلیل هوشمند =====================
CACHE = {}
cache_lock = threading.Lock()


def cached(key, ttl, fn):
    with cache_lock:
        h = CACHE.get(key)
        if h and time.time() - h[0] < ttl:
            return h[1]
    try:
        v = fn()
    except Exception:
        if h:
            return h[1]
        raise
    with cache_lock:
        CACHE[key] = (time.time(), v)
        if len(CACHE) > 256:
            for ok, _ in sorted(CACHE.items(), key=lambda x: x[1][0])[:64]:
                CACHE.pop(ok, None)
    return v


def _ssl_ctx():
    """TELEGRAM_VERIFY_SSL=0 فقط برای تلگرام: وقتی VPS/آنتی‌ویروس/پروکسی گواهی خودامضا وسط راه می‌گذارد."""
    import ssl
    if os.environ.get("TELEGRAM_VERIFY_SSL", "1") == "0":
        return ssl._create_unverified_context()
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return None


def http_get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (fxapp)"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx() if "api.telegram.org" in url else None) as r:
        return r.read()


def load_calendar():
    raw = _json.loads(http_get("https://nfs.faireconomy.media/ff_calendar_thisweek.json"))
    out = []
    for e in raw:
        try:
            ts = int(datetime.fromisoformat(e["date"].replace("Z", "+00:00")).timestamp())
        except Exception:
            continue
        out.append(dict(title=e.get("title", ""), country=e.get("country", ""), ts=ts, impact=e.get("impact", ""),
                        forecast=e.get("forecast", ""), previous=e.get("previous", "")))
    return out


FEEDS = ["https://www.fxstreet.com/rss/news", "https://www.forexlive.com/feed/news"]


def load_headlines():
    out = []
    for u in FEEDS:
        try:
            root = ET.fromstring(http_get(u))
            for it in root.iter("item"):
                try:
                    ts = int(parsedate_to_datetime(it.findtext("pubDate") or "").timestamp())
                except Exception:
                    ts = 0
                out.append(dict(title=(it.findtext("title") or "").strip(), link=(it.findtext("link") or "").strip(),
                                ts=ts, src=u.split("/")[2]))
        except Exception:
            continue
    out.sort(key=lambda x: -x["ts"])
    if not out:
        raise RuntimeError("هیچ خبری دریافت نشد")
    return out[:40]


@app.get("/api/calendar")
def calendar():
    try:
        return jsonify(cached("cal", 1800, load_calendar))
    except Exception as ex:
        return jsonify(error=f"دریافت تقویم ناموفق بود: {ex}"), 502


@app.get("/api/headlines")
def headlines():
    try:
        return jsonify(cached("hl", 600, load_headlines))
    except Exception as ex:
        return jsonify(error=f"دریافت اخبار ناموفق بود: {ex}"), 502


def _ema(v, n):
    k, e = 2 / (n + 1), v[0]
    for x in v[1:]:
        e = x * k + e * (1 - k)
    return e


def _rsi(c, n=14):
    g = l = 0.0
    for i in range(1, n + 1):
        d = c[i] - c[i - 1]
        g += max(d, 0)
        l += max(-d, 0)
    g, l = g / n, l / n
    for i in range(n + 1, len(c)):
        d = c[i] - c[i - 1]
        g = (g * (n - 1) + max(d, 0)) / n
        l = (l * (n - 1) + max(-d, 0)) / n
    return 100.0 if l == 0 else 100 - 100 / (1 + g / l)


def _atr(h, l, c, n=14):
    trs = [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))]
    a = sum(trs[:n]) / n
    for x in trs[n:]:
        a = (a * (n - 1) + x) / n
    return a


def snapshot(sym):
    d = 5
    res = {}
    for name, tf, n in (("D1", "d1", 260), ("H4", "h4", 200), ("H1", "h1", 120)):
        try:
            d, rows = BE.candles(sym, tf, n)
        except BErr:
            continue
        if len(rows) < 40:
            continue
        c = [r[4] for r in rows]
        h = [r[2] for r in rows]
        lo = [r[3] for r in rows]
        res[name] = dict(
            last=round(c[-1], d), chg_pct_1bar=round((c[-1] / c[-2] - 1) * 100, 3),
            chg_pct_5bar=round((c[-1] / c[-6] - 1) * 100, 3), ema20=round(_ema(c, 20), d), ema50=round(_ema(c, 50), d),
            ema200=round(_ema(c, 200), d) if len(c) >= 200 else None, rsi14=round(_rsi(c), 1),
            atr14=round(_atr(h, lo, c), d), high20=round(max(h[-20:]), d), low20=round(min(lo[-20:]), d),
            high60=round(max(h[-60:]), d), low60=round(min(lo[-60:]), d))
    return res


def ccy_of(sym):
    s = "".join(ch for ch in sym if ch.isalpha())[:6].upper()
    return {s[:3], s[3:6]} if len(s) == 6 else {"USD"}


def iran(ts):
    return (datetime.fromtimestamp(ts, timezone.utc) + timedelta(hours=3, minutes=30)).strftime("%Y-%m-%d %H:%M")


def call_claude(prompt):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY روی VPS تنظیم نشده است (فایل run.bat)")
    body = _json.dumps({"model": os.environ.get("AI_MODEL", "claude-sonnet-5-5"), "max_tokens": 4500,
                        "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=170) as r:
            j = _json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"خطای سرویس هوش مصنوعی {e.code}: {e.read().decode('utf-8', 'ignore')[:300]}")
    return "".join(b.get("text", "") for b in j.get("content", []) if b.get("type") == "text")


@app.post("/api/analyze")
def analyze():
    d = request.get_json(force=True)
    symbols = [s for s in d.get("symbols", []) if isinstance(s, str)][:6]
    scope = d.get("scope", "both")
    if not symbols:
        return jsonify(error="نمادی انتخاب نشده"), 400

    def build():
        now = int(time.time())
        cur = set()
        for s in symbols:
            cur |= ccy_of(s)
        try:
            cal = cached("cal", 1800, load_calendar)
        except Exception:
            cal = []
        evs = [e for e in cal if e["impact"] in ("High", "Medium") and e["country"] in (cur | {"USD"})]
        if scope == "daily":
            evs = [e for e in evs if now - 6 * 3600 <= e["ts"] <= now + 36 * 3600]
        evs = sorted(evs, key=lambda e: e["ts"])[:70]
        try:
            news = [h["title"] for h in cached("hl", 600, load_headlines)][:25]
        except Exception:
            news = []
        data = dict(now_utc=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"), now_iran=iran(now),
                    symbols={s: snapshot(s) for s in symbols},
                    calendar=[dict(time_iran=iran(e["ts"]), ccy=e["country"], impact=e["impact"], event=e["title"],
                                   forecast=e["forecast"], previous=e["previous"]) for e in evs],
                    headlines=news)
        want = {"daily": "تحلیل روزانه", "weekly": "تحلیل هفتگی", "both": "تحلیل روزانه و هفتگی"}[scope]
        prompt = f"""تو یک تحلیل‌گر ارشد بازارهای مالی (فارکس، فلزات، شاخص‌ها و کریپتو) هستی. بر اساس فقط داده‌های زیر (JSON) یک گزارش جامع و منظم به فارسی بنویس. نوع گزارش: {want}.

قواعد:
- فقط از داده‌های داده‌شده استفاده کن و چیزی از خودت درباره قیمت‌ها یا رویدادهایی که در داده نیست نساز. اگر داده‌ای ناقص بود صریح بگو.
- ساعت‌ها را به وقت ایران بنویس.
- قطعی‌گویی نکن؛ سناریوهای صعودی و نزولی، سطوح کلیدی (حمایت و مقاومت از high/low و EMAها) و شرایط ابطال را بگو.
- قالب: عناوین با ## ، فهرست با - ، متن‌های مهم با **bold**.

بخش‌های گزارش:
## خلاصه کلی بازار
## تحلیل اقتصادی (روزانه و هفتگی طبق نوع گزارش): رویدادهای مهم تقویم، ارزهای درگیر، زمان انتشار و اثر احتمالی
## تحلیل اخبار: جمع‌بندی سرفصل‌ها و موضوعات مسلط بازار
## تحلیل تکنیکال هر نماد: روند در D1 و H4، RSI، ATR، سطوح کلیدی، سناریوها
## ریسک‌ها و نکات مدیریت سرمایه
## جمع‌بندی نهایی (در چند خط)
در پایان یک جمله بنویس که این تحلیل آموزشی است و توصیه مالی نیست.

داده‌ها:
{_json.dumps(data, ensure_ascii=False)}"""
        return call_llm(prompt)

    key = "ai|" + BE.name + "|" + "|".join(sorted(symbols)) + "|" + scope
    if d.get("async"):
        cur = _cur()

        def work():
            _tl.be = cur
            try:
                return cached(key, 1200, build)
            finally:
                _tl.be = None
        return jsonify(job=_ai_job(work))
    try:
        text = cached(key, 1200, build)
        return jsonify(text=text)
    except Exception as ex:
        return jsonify(error=str(ex)), 502


# ===================== تلگرام، هشدار قیمت سمت سرور و محافظ اخبار =====================
BASE = os.path.dirname(os.path.abspath(__file__))


def _load(name, default):
    p = os.path.join(BASE, name)
    try:
        with open(p, encoding="utf-8") as f:
            return _json.load(f)
    except FileNotFoundError:
        return default
    except Exception as e:
        log.error("فایل %s خراب است (%s)؛ نسخه‌ی خراب به .corrupt منتقل شد", name, e)
        try:
            os.replace(p, p + ".corrupt")
        except Exception:
            pass
        return default


_save_lock = threading.Lock()


def _save(name, data):
    """نوشتن اتمی: اگر برق/برنامه وسط نوشتن قطع شود، فایل قبلی سالم می‌ماند."""
    p = os.path.join(BASE, name)
    tmp = p + ".tmp"
    try:
        with _save_lock:
            with open(tmp, "w", encoding="utf-8") as f:
                _json.dump(data, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, p)
    except Exception:
        log_once("save:" + name, f"ذخیره {name} ناموفق بود")


MAX_SPREAD_CFG = _load("max_spread.json", {"enabled": False, "max_pips": 0.0, "by_symbol": {}})

@app.get("/api/max_spread")
def api_get_max_spread():
    return jsonify(**MAX_SPREAD_CFG,version=82)

@app.post("/api/max_spread")
def api_set_max_spread():
    d = request.get_json(force=True) or {}
    global MAX_SPREAD_CFG
    nxt = dict(MAX_SPREAD_CFG)
    if "enabled" in d:
        if not isinstance(d["enabled"], bool):
            raise BErr("وضعیت نامعتبر", 400)
        nxt["enabled"] = d["enabled"]
    for field in ("max_pips", "quote_seconds"):
        if field in d:
            value = _number(d[field])
            if not 0 <= value <= (3600 if field=="quote_seconds" else 100000):
                raise BErr("حد مجاز نامعتبر", 400)
            nxt[field] = value
    if isinstance(d.get("by_symbol"), dict):
        nxt["by_symbol"] = {str(k).upper():max(0.,_number(v)) for k,v in d["by_symbol"].items()}
    if nxt.get("enabled") and not (nxt.get("max_pips") or nxt.get("by_symbol")):
        raise BErr("سقف اسپرد باید مثبت باشد",400)
    _save("max_spread.json",nxt)
    MAX_SPREAD_CFG = nxt
    return jsonify(ok=1, cfg=MAX_SPREAD_CFG)



TG_ERR = ""


def norm_chat(c):
    c = str(c or "").strip()
    for pre in ("https://t.me/", "http://t.me/", "t.me/", "telegram.me/"):
        if c.lower().startswith(pre):
            c = c[len(pre):]
    c = c.strip("/")
    if c and not c.lstrip("-").isdigit() and not c.startswith("@"):
        c = "@" + c
    return c


def tg_conf():
    f = _load("tg.json", {})
    tok = (f.get("token") or os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    cid = norm_chat(f.get("chat_id") or os.environ.get("TELEGRAM_CHAT_ID") or "")
    return tok, cid


def tg_explain(d):
    low = d.lower()
    if "chat not found" in low:
        return f"شناسه یا نام کانال اشتباه است، یا ربات عضو و ادمین کانال نیست ({d})"
    if any(k in low for k in ("not a member", "not enough rights", "no rights to send", "administrator")):
        return f"ربات را به‌عنوان Administrator با مجوز Post Messages به کانال اضافه کنید ({d})"
    if "unauthorized" in low:
        return f"توکن ربات اشتباه است ({d})"
    return d


def tg_send(text):
    global TG_ERR
    tok, cid = tg_conf()
    if not tok or not cid:
        TG_ERR = "توکن ربات یا شناسه چت تنظیم نشده است"
        return False
    try:
        body = _json.dumps({"chat_id": cid, "text": text, "parse_mode": "HTML"}).encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=body,
                                     headers={"content-type": "application/json"})
        urllib.request.urlopen(req, timeout=15, context=_ssl_ctx()).read()
        TG_ERR = ""
        return True
    except urllib.error.HTTPError as e:
        try:
            d = _json.loads(e.read().decode()).get("description", "")
        except Exception:
            d = str(e)
        TG_ERR = tg_explain(d)
    except Exception as e:
        TG_ERR = f"اتصال VPS به api.telegram.org ناموفق بود ({e})"
    return False


@app.post("/api/telegram/test")
def tg_test():
    if tg_send("🔔 <b>تست ربات تلگرام</b>\nپل MT5 با موفقیت به تلگرام وصل است."):
        return jsonify(ok=1)
    return jsonify(error="ارسال ناموفق: " + TG_ERR), 400


@app.get("/api/telegram/chatid")
def tg_chatid():
    tok, _ = tg_conf()
    if not tok:
        return jsonify(error="توکن ربات تنظیم نشده است"), 400
    try:
        j = _json.loads(http_get(f"https://api.telegram.org/bot{tok}/getUpdates"))
    except Exception as ex:
        return jsonify(error=f"ارتباط با تلگرام ناموفق بود: {ex}"), 502
    ids = {}
    for u in j.get("result", []):
        c = (u.get("message") or u.get("channel_post") or {}).get("chat", {})
        if c.get("id"):
            ids[c["id"]] = c.get("first_name") or c.get("title") or ""
    return jsonify([dict(id=k, name=v) for k, v in ids.items()])


@app.get("/api/tgconfig")
def tgconfig_get():
    tok, cid = tg_conf()
    return jsonify(has_token=bool(tok), token_tail=tok[-4:] if tok else "", chat_id=cid,
                   notify_close=bool(_load("tg.json", {}).get("notify_close", True)),
                   notify_open=bool(_load("tg.json", {}).get("notify_open", True)))


@app.post("/api/tgconfig")
def tgconfig_set():
    d = request.get_json(force=True)
    cur = {} if d.get("clear") else _load("tg.json", {})
    if d.get("token"):
        cur["token"] = str(d["token"]).strip()
    if "chat_id" in d:
        cur["chat_id"] = norm_chat(d["chat_id"])
    if "notify_close" in d:
        cur["notify_close"] = bool(d["notify_close"])
    if "notify_open" in d:
        cur["notify_open"] = bool(d["notify_open"])
    _save("tg.json", cur)
    return tgconfig_get()


# ---- سرویس هوش مصنوعی: Anthropic یا هر API سازگار با OpenAI (OpenAI، DeepSeek، OpenRouter، سرویس‌های ایرانی و...) ----
def ai_conf():
    f = _load("ai.json", {})
    prov = (f.get("provider") or os.environ.get("AI_PROVIDER") or "anthropic").lower()
    key = f.get("key") or os.environ.get("AI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY") or ""
    base = f.get("base_url") or os.environ.get("AI_BASE_URL") or ""
    model = f.get("model") or os.environ.get("AI_MODEL") or ("claude-sonnet-5-5" if prov == "anthropic" else "")
    return dict(provider=prov, key=key, base_url=base, model=model)


AI_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"


def _ai_endpoint(c):
    if c["provider"] == "anthropic":
        return "https://api.anthropic.com/v1/messages", "https://api.anthropic.com/v1/models"
    base = c["base_url"].strip().rstrip("/")
    if base.endswith("/chat/completions"):
        base = base[: -len("/chat/completions")]
    return base + "/chat/completions", base + "/models"


def _ai_headers(c):
    h = {"User-Agent": AI_UA, "Accept": "application/json", "Content-Type": "application/json"}  # بسیاری از سرویس‌ها User-Agent پیش‌فرض پایتون را مسدود می‌کنند
    if c["provider"] == "anthropic":
        h.update({"x-api-key": c["key"], "anthropic-version": "2023-06-01"})
    else:
        h["Authorization"] = "Bearer " + c["key"]
    return h


def _http_raw(method, url, headers, body=None, ctimeout=12, rtimeout=170, _hops=0):
    """اتصال با timeout جدا برای برقراری ارتباط (کوتاه) و دریافت پاسخ (بلند)؛ ریدایرکت را دنبال می‌کند."""
    import http.client
    from urllib.parse import urlparse, urljoin
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise RuntimeError("آدرس سرویس نامعتبر است: " + url)
    kw = {}
    if u.scheme == "https":
        ctx = _ssl_ctx()
        if ctx is not None:
            kw["context"] = ctx
        conn = http.client.HTTPSConnection(u.hostname, u.port, timeout=ctimeout, **kw)
    else:
        conn = http.client.HTTPConnection(u.hostname, u.port, timeout=ctimeout)
    try:
        conn.connect()
        conn.sock.settimeout(rtimeout)
        conn.request(method, (u.path or "/") + (("?" + u.query) if u.query else ""), body=body, headers=headers)
        r = conn.getresponse()
        data = r.read()
        if r.status in (301, 302, 307, 308) and r.getheader("Location") and _hops < 3:
            return _http_raw(method, urljoin(url, r.getheader("Location")), headers, body, ctimeout, rtimeout, _hops + 1)
        return r.status, data
    finally:
        conn.close()


def ai_diag(c=None):
    """مرحله‌به‌مرحله: DNS ← اتصال TCP ← TLS/HTTP؛ می‌گوید VPS دقیقاً کجا به سرویس نمی‌رسد."""
    import socket
    from urllib.parse import urlparse
    c = c or ai_conf()
    steps = []
    if c["provider"] != "anthropic" and not c["base_url"]:
        return [dict(step="تنظیمات", ok=False, ms=0, detail="آدرس سرویس (Base URL) وارد نشده")]
    url, murl = _ai_endpoint(c)
    u = urlparse(url)
    port = u.port or (443 if u.scheme == "https" else 80)
    t = time.time()
    try:
        ips = sorted({a[4][0] for a in socket.getaddrinfo(u.hostname, port)})
        steps.append(dict(step="DNS", ok=True, ms=int((time.time() - t) * 1000), detail=", ".join(ips[:3])))
    except Exception as e:
        return [dict(step="DNS", ok=False, ms=int((time.time() - t) * 1000), detail=f"آدرس {u.hostname} پیدا نشد ({e})")]
    t = time.time()
    try:
        sk = socket.create_connection((u.hostname, port), timeout=8)
        sk.close()
        steps.append(dict(step="TCP", ok=True, ms=int((time.time() - t) * 1000), detail=f"پورت {port} باز است"))
    except Exception as e:
        steps.append(dict(step="TCP", ok=False, ms=int((time.time() - t) * 1000),
                          detail=f"VPS به {u.hostname}:{port} نمی‌رسد ({e}). سرویس ممکن است فقط از IP ایران پاسخ بدهد یا IP سرور شما را مسدود کرده باشد"))
        return steps
    t = time.time()
    try:
        st, data = _http_raw("GET", murl, _ai_headers(c), None, 8, 12)
        hint = {200: "اتصال و کلید درست است", 401: "کلید API اشتباه یا منقضی است", 403: "دسترسی مسدود شد (IP سرور/کلید مجاز نیست یا فایروال سرویس)", 404: "آدرس /models وجود ندارد (طبیعی است؛ سرویس برخی مسیرها را ندارد)"}.get(st, "")
        steps.append(dict(step="HTTP", ok=st < 500 and st not in (401, 403), ms=int((time.time() - t) * 1000), detail=f"HTTP {st} {hint}".strip()))
    except Exception as e:
        steps.append(dict(step="TLS/HTTP", ok=False, ms=int((time.time() - t) * 1000), detail=f"گواهی/پاسخ نامعتبر ({e})"))
    return steps


def _diag_text(steps):
    bad = next((x for x in steps if not x["ok"]), None)
    return ("عیب‌یابی: " + bad["step"] + " ← " + bad["detail"]) if bad else "عیب‌یابی: مسیر شبکه سالم است"


def _ai_match_model(c):
    """نام نمایشی مثل «DeepSeek V4 Pro» را به شناسه‌ی واقعی (deepseek-v4-pro) تبدیل می‌کند"""
    norm = lambda s: re.sub(r"[^a-z0-9]", "", str(s).lower())
    try:
        st, data = _http_raw("GET", _ai_endpoint(c)[1], _ai_headers(c), None, 8, 10)
        j = _json.loads(data) if st == 200 else []
        for m in (j.get("data") if isinstance(j, dict) else j) or []:
            mid = m.get("id") if isinstance(m, dict) else None
            if mid and mid != c["model"] and norm(mid) == norm(c["model"]):
                return mid
    except Exception:
        pass
    return None


def _ai_models_hint(c):
    try:
        st, data = _http_raw("GET", _ai_endpoint(c)[1], _ai_headers(c), None, 8, 10)
        if st == 200:
            j = _json.loads(data)
            ids = [m.get("id") for m in (j.get("data") if isinstance(j, dict) else j) or [] if isinstance(m, dict) and m.get("id")]
            if ids:
                return " · مدل‌های موجود: " + ", ".join(ids[:20])
    except Exception:
        pass
    return ""


def _ai_text(c, j):
    if c["provider"] == "anthropic":
        return "".join(b.get("text", "") for b in j.get("content", []) if b.get("type") == "text")
    ch = (j.get("choices") or [{}])[0]
    m = ch.get("message") or {}
    t = m.get("content")
    if isinstance(t, list):
        t = "".join(x.get("text", "") for x in t if isinstance(x, dict))
    t = t or ch.get("text") or j.get("output_text") or j.get("response")
    if not t:
        raise RuntimeError("پاسخ سرویس قالب OpenAI نداشت: " + _json.dumps(j, ensure_ascii=False)[:200])
    return t


def call_llm(prompt):
    c = ai_conf()
    if not c["key"]:
        raise RuntimeError("سرویس هوش مصنوعی تنظیم نشده است (در اپ: تحلیل هوشمند ← تنظیم سرویس)")
    if c["provider"] != "anthropic" and (not c["base_url"] or not c["model"]):
        raise RuntimeError("آدرس سرویس (Base URL) و نام مدل را وارد کنید")
    url, _ = _ai_endpoint(c)
    if c["provider"] == "anthropic":
        body = {"model": c["model"], "max_tokens": 4500, "messages": [{"role": "user", "content": prompt}]}
    else:
        body = {"model": c["model"], "messages": [{"role": "user", "content": prompt}]}
    try:
        st, data = _http_raw("POST", url, _ai_headers(c), _json.dumps(body).encode(), 12, 175)
        if st in (400, 404) and b"model" in data.lower():
            real = _ai_match_model(c)
            if real:
                c["model"] = body["model"] = real
                st, data = _http_raw("POST", url, _ai_headers(c), _json.dumps(body).encode(), 12, 175)
    except Exception as e:
        raise RuntimeError(f"اتصال به سرویس هوش مصنوعی ناموفق بود ({type(e).__name__}: {e}). " + _diag_text(ai_diag(c)))
    if st >= 400:
        msg = data.decode("utf-8", "ignore")[:300]
        hint = {401: " · کلید API اشتباه است", 403: " · دسترسی مسدود است (IP سرور یا کلید مجاز نیست)", 429: " · محدودیت تعداد درخواست/اعتبار"}.get(st, "")
        if st in (400, 404) and "model" in msg.lower():
            hint += _ai_models_hint(c)
        raise RuntimeError(f"خطای سرویس هوش مصنوعی {st}: {msg}{hint}")
    try:
        return _ai_text(c, _json.loads(data))
    except RuntimeError:
        raise
    except Exception:
        raise RuntimeError("پاسخ سرویس JSON معتبر نبود: " + data.decode("utf-8", "ignore")[:200])


# کارهای پس‌زمینه: تونل Cloudflare درخواست طولانی (بالای ~۱۰۰ ثانیه) را قطع می‌کند و اپ «Failed to fetch» می‌بیند؛ پس تحلیل در پس‌زمینه اجرا و اپ نتیجه را می‌پرسد
AIJOBS = {}
ai_lock = threading.Lock()


def _ai_job(fn):
    jid = uuid.uuid4().hex[:12]
    job = dict(status="pending", t=time.time())
    with ai_lock:
        AIJOBS[jid] = job
        for k in [k for k, v in AIJOBS.items() if time.time() - v["t"] > 1800]:
            AIJOBS.pop(k, None)

    def run():
        try:
            job["text"] = fn()
            job["status"] = "done"
        except Exception as ex:
            job["error"] = str(ex)
            job["status"] = "error"
        job["t2"] = time.time()
    threading.Thread(target=run, daemon=True).start()
    return jid


@app.get("/api/aijob/<jid>")
def aijob(jid):
    job = AIJOBS.get(jid)
    if not job:
        return jsonify(error="کار پیدا نشد (پل ری‌استارت شده یا زمان آن گذشته)"), 404
    out = dict(status=job["status"], elapsed=int((job.get("t2") or time.time()) - job["t"]))
    if job["status"] == "done":
        out["text"] = job["text"]
    elif job["status"] == "error":
        out["error"] = job["error"]
    return jsonify(out)


@app.get("/api/aidiag")
def aidiag():
    return jsonify(steps=ai_diag())


@app.get("/api/aiconfig")
def aiconfig_get():
    c = ai_conf()
    return jsonify(provider=c["provider"], base_url=c["base_url"], model=c["model"], has_key=bool(c["key"]))


@app.post("/api/aiconfig")
def aiconfig_set():
    d = request.get_json(force=True)
    cur = {} if d.get("clear") else _load("ai.json", {})
    for k in ("provider", "base_url", "model"):
        if k in d:
            cur[k] = str(d[k]).strip()
    if d.get("key"):
        cur["key"] = str(d["key"]).strip()
    _save("ai.json", cur)
    with cache_lock:
        for k in [k for k in list(CACHE) if str(k).startswith("ai|")]:
            CACHE.pop(k, None)
    return aiconfig_get()


@app.post("/api/aitest")
def aitest():
    d = request.get_json(silent=True) or {}
    if d.get("async"):
        return jsonify(job=_ai_job(lambda: call_llm("فقط یک کلمه بنویس: OK")[:200]))
    try:
        return jsonify(text=call_llm("فقط یک کلمه بنویس: OK")[:200])
    except Exception as ex:
        return jsonify(error=str(ex)), 502


TALERTS = _load("talerts.json", [])
tlock = threading.Lock()


@app.post("/api/talerts")
def talerts_add():
    d = request.get_json(force=True)
    sym, price = d["symbol"], float(d["price"])
    ref = d.get("ref")
    if ref is None:
        t = BE.tick(sym)
        ref = t["bid"] if t else price
    with tlock:
        TALERTS.append(dict(id=d["id"], symbol=sym, price=price, up=price >= float(ref), pf=BE.name.lower()))
        _save("talerts.json", TALERTS)
    return jsonify(ok=1)


@app.post("/api/talerts/delete")
def talerts_del():
    global TALERTS
    with tlock:
        TALERTS = [a for a in TALERTS if a["id"] != request.get_json(force=True)["id"]]
        _save("talerts.json", TALERTS)
    return jsonify(ok=1)


def talerts_step():
    with tlock:
        snap = list(TALERTS)
    hit = []
    for a in snap:  # قیمت‌گیری (ممکن است ثانیه‌ها طول بکشد) بیرون از قفل
        try:
            t = (BACKENDS.get(a.get("pf")) or DEFAULT).tick(a["symbol"])
        except BErr:
            t = None
        if t and ((a["up"] and t["bid"] >= a["price"]) or (not a["up"] and t["bid"] <= a["price"])):
            hit.append((a, t["bid"]))
    if hit:
        with tlock:
            for a, _ in hit:
                if a in TALERTS:
                    TALERTS.remove(a)
            _save("talerts.json", TALERTS)
        for a, p in hit:
            tg_send(f"🔔 <b>هشدار قیمت {H(a['symbol'])}</b>\nقیمت به {a['price']} رسید (الان {p})")
    return len(hit)


GUARD = dict(enabled=False, mode="warn", before=5, after=2, warn=15, impact="High")
GUARD.update(_load("guard.json", {}))
GLOG, GDONE = [], set()


def glog(msg):
    GLOG.append(dict(t=int(time.time()), msg=msg))
    del GLOG[:-40]


def guard_step(now=None):
    """هر ۱۵ ثانیه: معامله‌های باز را با خبرهای مهم نزدیک مقایسه می‌کند."""
    if not GUARD["enabled"] or BE.account() is None:
        return 0
    now = now or time.time()
    GDONE.difference_update({k for k in GDONE if k[2] < now - 7200})  # جلوگیری از رشد بی‌پایان
    try:
        cal = cached("cal", 1800, load_calendar)
    except Exception:
        return 0
    imp = ("High", "Medium") if GUARD["impact"] == "Medium" else ("High",)
    evs = [e for e in cal if e["impact"] in imp]
    acted = 0
    try:
        plist = BE.positions()[0]
    except BErr:
        return 0
    for p in plist:
        cc = ccy_of(p["symbol"])
        for e in sorted(evs, key=lambda x: x["ts"]):
            if e["country"] not in cc:
                continue
            dt = e["ts"] - now
            if dt > GUARD["warn"] * 60 or dt < -GUARD["after"] * 60:
                continue
            label = f"{e['country']} · {e['title']} ({iran(e['ts'])} به وقت ایران)"
            if dt > GUARD["before"] * 60 or GUARD["mode"] != "close":
                k = (BE.name, p["ticket"], e["ts"], "w")
                if k not in GDONE and dt > 0:
                    GDONE.add(k)
                    glog(f"هشدار برای {p['symbol']}: خبر {label}")
                    tg_send(f"⚠️ <b>خبر مهم نزدیک است</b>\n{H(p['symbol'])} باز است\n{H(label)}\nحدود {int(dt // 60)} دقیقه دیگر")
                continue
            g = guard()
            if g:
                k = (BE.name, p["ticket"], e["ts"], "b")
                if k not in GDONE:
                    GDONE.add(k)
                    glog(f"بستن {p['symbol']} ممکن نشد: {g}")
                break
            IGNORE[(BE.name.lower(), p["ticket"])] = time.time()
            try:
                BE.close(p["ticket"], None, True)
                ok = True
            except Exception:
                IGNORE.pop((BE.name.lower(), p["ticket"]), None)
                ok = False
            glog(f"{'بسته شد' if ok else 'بستن ناموفق'}: {p['symbol']} #{p['ticket']} قبل از خبر {label}")
            tg_send(f"{'🛡 معامله بسته شد' if ok else '❗ بستن ناموفق'}\n{H(p['symbol'])} #{p['ticket']}\nقبل از خبر {H(label)}")
            acted += 1 if ok else 0
            break
    return acted


@app.get("/api/guard")
def guard_get():
    return jsonify(dict(GUARD, log=GLOG[-20:]))


@app.post("/api/guard")
def guard_set():
    d = request.get_json(force=True)
    if "enabled" in d:
        GUARD["enabled"] = bool(d["enabled"])
    if d.get("mode") in ("warn", "close"):
        GUARD["mode"] = d["mode"]
    if d.get("impact") in ("High", "Medium"):
        GUARD["impact"] = d["impact"]
    for k, lo, hi in (("before", 1, 60), ("after", 0, 30), ("warn", 1, 120)):
        if k in d:
            GUARD[k] = max(lo, min(hi, int(d[k])))
    _save("guard.json", {k: GUARD[k] for k in ("enabled", "mode", "before", "after", "warn", "impact")})
    glog(f"تنظیمات محافظ: {'فعال' if GUARD['enabled'] else 'غیرفعال'} · {GUARD['mode']}")
    return jsonify(dict(GUARD, log=GLOG[-20:]))


# ===================== تریلینگ استاپ روی سرور =====================
# با بسته بودن اپ هم کار می‌کند. هر قانون: پلتفرم، تیکت، فاصله (به واحد قیمت) و حداقل جابه‌جایی SL.
TRAILS = _load("trails.json", [])
trlock = threading.Lock()
CLOSED_TRAIL = set()


@app.get("/api/trail")
def trail_list():
    pf = BE.name.lower()
    return jsonify([dict(ticket=t["ticket"], dist=t["dist"], step=t.get("step"),
                         be_pips=t.get("be_pips", 0), be_lock_pips=t.get("be_lock_pips", 1),
                         symbol=t.get("symbol")) for t in TRAILS if t["pf"] == pf])


@app.post("/api/trail")
def trail_set():
    g = guard()
    if g:
        return jsonify(error=g), 403
    d = request.get_json(force=True)
    ticket, dist = int(d["ticket"]), float(d["dist"])
    if dist <= 0:
        return jsonify(error="فاصله تریلینگ نامعتبر است"), 400
    p = next((x for x in BE.positions()[0] if x["ticket"] == ticket), None)
    if p is None:
        return jsonify(error="معامله پیدا نشد"), 404
    if not p["sl"]:
        return jsonify(error="اول برای معامله SL بگذارید"), 400
    pf = BE.name.lower()
    info = BE.symbol_info(p["symbol"]) or {}
    pip_sz = _pipsize(info) if info else 0.0001
    step = float(d.get("step") or 0) or max(pip_sz, dist * 0.1)
    be_trigger_pips = max(0.0, float(d.get("be_pips") or 0))
    be_lock_pips = float(d.get("be_lock_pips") or 1.0)
    with trlock:
        TRAILS[:] = [t for t in TRAILS if not (t["pf"] == pf and t["ticket"] == ticket)]
        TRAILS.append(dict(pf=pf, ticket=ticket, symbol=p["symbol"], dist=dist, step=step,
                           be_pips=be_trigger_pips, be_lock_pips=be_lock_pips, since=int(time.time())))
        _save("trails.json", TRAILS)
    return jsonify(ok=1)


@app.post("/api/trail/delete")
def trail_del():
    ticket, pf = int(request.get_json(force=True)["ticket"]), BE.name.lower()
    with trlock:
        TRAILS[:] = [t for t in TRAILS if not (t["pf"] == pf and t["ticket"] == ticket)]
        _save("trails.json", TRAILS)
    return jsonify(ok=1)



_LAST_BRIDGE_ONLINE = None
def _bridge_health_step():
    global _LAST_BRIDGE_ONLINE
    online = False
    for _, b in list(BACKENDS.items()):
        try:
            if b.account() is not None:
                online = True
                break
        except Exception:
            pass
    if _LAST_BRIDGE_ONLINE is None:
        _LAST_BRIDGE_ONLINE = online
        return
    if online != _LAST_BRIDGE_ONLINE:
        _LAST_BRIDGE_ONLINE = online
        if _tg_on("notify_close"):
            if online:
                tg_send("✅ <b>اتصال پل به ترمینال معاملاتی برقرار شد</b>")
            else:
                tg_send("⚠️ <b>هشدار: اتصال پل به ترمینال معاملاتی یا اینترنت قطع شد</b>")

def trail_step():
    for k, b in list(BACKENDS.items()):
        rules = [t for t in TRAILS if t["pf"] == k]
        if not rules:
            continue
        _tl.be = b
        try:
            if b.account() is None or guard():
                continue
            try:
                ps = {p["ticket"]: p for p in b.positions()[0]}
            except BErr:
                continue
            for r in rules:
                p = ps.get(r["ticket"])
                if p is None and r.get("sig"):  # MT4 بعد از بستن بخشی، تیکت جدید می‌دهد
                    used = {x["ticket"] for x in rules}
                    p = next((q for q in ps.values() if q["ticket"] not in used
                              and [q["symbol"], q["side"], q["price"], q.get("time")] == r["sig"]), None)
                    if p:
                        with trlock:
                            r["ticket"] = p["ticket"]
                            _save("trails.json", TRAILS)
                if p:
                    r["sig"] = [p["symbol"], p["side"], p["price"], p.get("time")]
                if p is None:
                    r["miss"] = r.get("miss", 0) + 1
                    if r["miss"] < 4:  # چند ثانیه صبر؛ خالی آمدن لحظه‌ای لیست نباید قانون تریلینگ را پاک کند
                        continue
                    with trlock:
                        if r in TRAILS:
                            TRAILS.remove(r)
                            _save("trails.json", TRAILS)
                    CLOSED_TRAIL.add((k, r["ticket"]))
                    continue
                r["miss"] = 0
                if not p["sl"] or time.time() < r.get("retry", 0):
                    continue
                try:
                    t = b.tick(p["symbol"])
                    if not t:
                        continue
                    d = 1 if p["side"] == "B" else -1
                    price = t["bid"] if d == 1 else t["ask"]
                    info = b.symbol_info(p["symbol"])
                    dg = info["digits"] if info else 5
                    pip_sz = _pipsize(info) if info else 0.0001
                    be_pips = float(r.get("be_pips") or 0)
                    be_lock = float(r.get("be_lock_pips") or 1.0)
                    cand_sl = None
                    if be_pips > 0 and (price - p["price"]) * d >= be_pips * pip_sz:
                        be_price = round(p["price"] + d * be_lock * pip_sz, dg)
                        if (be_price - p["sl"]) * d > 0:
                            cand_sl = be_price
                    tr_price = round(price - d * r["dist"], dg)
                    base_sl = cand_sl if cand_sl is not None else p["sl"]
                    if (tr_price - base_sl) * d > r["step"]:
                        cand_sl = tr_price
                    if cand_sl is not None and (cand_sl - p["sl"]) * d > 0:
                        b.modify(p["ticket"], cand_sl, p["tp"] or 0)
                except BErr as e:
                    r["retry"] = time.time() + 10
                    if not r.get("logged"):
                        r["logged"] = True
                        glog(f"تریلینگ {p['symbol']} #{p['ticket']} ناموفق: {e.msg}")
        finally:
            _tl.be = None


# ===================== مدیریت خودکار معامله‌های باز: ریسک‌فری + تریلینگ =====================
MGST = _load("manage_state.json", {})  # "پلتفرم:تیکت" -> {be, skip, r0, seen}
mglock = threading.Lock()
MG_RETRY = {}


def _mg_one(b, pf, p, st, c):
    t = b.tick(p["symbol"])
    if not t:
        return False
    d = 1 if p["side"] == "B" else -1
    price = t["bid"] if d == 1 else t["ask"]
    info = b.symbol_info(p["symbol"])
    dg = info["digits"] if info else 5
    pip = _pipsize(info) if info else 0.0001
    entry, sl, tp = p["price"], float(p["sl"] or 0), float(p["tp"] or 0)
    gain = (price - entry) * d
    # ارزش دلاری هر ۱ واحد حرکت قیمت برای حجم همین معامله
    money = (info["tick_value"] / info["tick_size"] * p["lots"]) if info and info.get("tick_size") else 0
    unit = lambda mode: ((1 / money if money else 0) if mode == "usd"
                         else _atr_price(b, p["symbol"], "m15", 14) if mode == "atr" else pip)
    changed = False

    def trig(mode, val):
        if mode == "usd":
            return money > 0 and gain * money >= val
        if mode == "atr":
            return gain >= val * unit("atr")
        if mode == "rr":
            return st.get("r0", 0) > 0 and gain >= val * st["r0"]
        if mode == "pct":
            return tp > 0 and gain >= val / 100.0 * abs(tp - entry)
        return gain >= val * pip

    if c["be_on"] and not st.get("be"):
        t = b.tick(p["symbol"]) or {}
        spread = max(0.0, t.get("ask", 0) - t.get("bid", 0))
        fees = _commission(b, p) + max(0.0, -float(p.get("swap") or 0))
        extra = c["be_lock"] * (pip if c["be_mode"] == "atr" else unit(c["be_mode"]))
        lock = round(entry + d * ((fees / money if money else 0) + spread + extra), dg)
        if sl and (sl - lock) * d >= -pip * 0.01:  # SL از قبل در ریسک‌فری یا بهتر از آن است
            st["be"] = True
            return True
        if trig(c["be_mode"], c["be_val"]):
            if (price - lock) * d <= pip:  # هنوز آن‌قدر از قیمت دور نیست که سرور قبول کند
                return changed
            b.modify(p["ticket"], lock, tp)
            st["be"] = True
            glog(f"ریسک‌فری خودکار {p['symbol']} #{p['ticket']} → SL {lock}")
            if c.get("notify"):
                tg_send(f"🛡 <b>ریسک‌فری خودکار</b>\n{H(p['symbol'])} #{p['ticket']}\nSL به {lock} رفت (ورود + کمیسیون، سواپ و اسپرد)")
            return True
    if c["tr_on"] and sl > 0 and (not c["tr_after_be"] or st.get("be") or not c["be_on"]):
        if any(r["pf"] == pf and r["ticket"] == p["ticket"] for r in TRAILS):  # تریلینگ دستی فعال است؛ تداخل نکنیم
            return changed
        if trig(c["tr_mode"], c["tr_start"]):
            tr = round(price - d * c["tr_dist"] * unit(c["tr_mode"]), dg)
            if (tr - sl) * d > max(c["tr_step"] * unit(c["tr_mode"]), pip * 0.1):
                b.modify(p["ticket"], tr, tp)
                changed = True
    return changed


def _commission(b, p):
    """برآورد کمیسیون رفت‌وبرگشت این معامله (پول حساب)، از تاریخچه‌ی ۶۰ روز اخیر"""
    def calc():
        now = int(time.time())
        return b.history(now - 60 * 86400, now + 86400)
    try:
        deals = cached(("comm", b.name), 120, calc)
    except Exception:
        return 0.0
    cost = lambda ds: max(0.0, -sum((x.get("comm") or 0) + (x.get("fee") or 0) for x in ds))
    groups = {}
    for x in deals:
        if x["symbol"] == p["symbol"]:
            groups.setdefault(x.get("pos") or x["ticket"], []).append(x)
    own = cost(groups.pop(p["ticket"], []))
    # معامله‌های بسته‌شده‌ی همین نماد: کمیسیون کامل هر لات
    rates = sorted(cost(g) / max(x["lots"] for x in g) for g in groups.values() if len(g) > 1)
    if rates:
        return max(own, rates[len(rates) // 2] * p["lots"])
    return own * 2  # بدون سابقه: محتاطانه دو برابر کمیسیون ورود


def manage_step():
    c = AUTO_CFG.get("manage") or {}
    if not c.get("enabled"):
        return
    syms = {x.strip().upper() for x in str(c.get("symbols", "")).split(",") if x.strip()}
    dirty = False
    for k, b in list(BACKENDS.items()):
        _tl.be = b
        try:
            if b.account() is None or guard():
                continue
            try:
                ps = b.positions()[0]
            except BErr:
                continue
            now = time.time()
            for p in ps:
                key = f"{k}:{p['ticket']}"
                st = MGST.get(key)
                if st is None:
                    st = MGST[key] = dict(be=False, skip=False, r0=abs(p["price"] - p["sl"]) if p["sl"] else 0.0, seen=now)
                    dirty = True
                elif not st.get("r0") and p["sl"]:
                    st["r0"] = abs(p["price"] - p["sl"])  # ریسک اولیه برای حالت R:R
                    dirty = True
                st["seen"] = now
                if st.get("skip") or (syms and p["symbol"].upper() not in syms) or now < MG_RETRY.get(key, 0):
                    continue
                try:
                    if _mg_one(b, k, p, st, c):
                        dirty = True
                except BErr as e:
                    MG_RETRY[key] = now + 15
                    if not st.get("logged"):
                        st["logged"] = True
                        glog(f"مدیریت خودکار {p['symbol']} #{p['ticket']} ناموفق: {e.msg}")
        finally:
            _tl.be = None
    old = time.time() - 7 * 86400  # وضعیت معامله‌های بسته‌شده بعد از یک هفته پاک می‌شود
    for key in [x for x, v in MGST.items() if v.get("seen", 0) < old]:
        MGST.pop(key, None)
        dirty = True
    if dirty:
        with mglock:
            _save("manage_state.json", MGST)


@app.get("/api/manage/state")
def manage_state():
    pf = BE.name.lower()
    tk = {key.split(":", 1)[1]: dict(be=bool(v.get("be")), skip=bool(v.get("skip"))) for key, v in MGST.items() if key.startswith(pf + ":")}
    return jsonify(enabled=bool(AUTO_CFG["manage"]["enabled"]), cfg=AUTO_CFG["manage"], tickets=tk)


@app.post("/api/manage/skip")
def manage_skip():
    d = request.get_json(force=True)
    key = f"{BE.name.lower()}:{int(d['ticket'])}"
    with mglock:
        st = MGST.setdefault(key, dict(be=False, skip=False, r0=0.0, seen=time.time()))
        st["skip"] = bool(d.get("skip", True))
        _save("manage_state.json", MGST)
    return jsonify(ok=1)


# ===================== اعلان تلگرام وقتی معامله بسته شد (TP / SL / ...) =====================
KNOWN, PENDING_CL, IGNORE, MANUAL = {}, [], {}, {}
EMPTY_SEEN = {}


def _tg_on(key):
    return bool(_load("tg.json", {}).get(key, True))


def _side_fa(p):
    return "خرید" if p["side"] == "B" else "فروش"


def _notify_open(k, p):
    if not _tg_on("notify_open"):
        return
    tag = AUTOTAG.pop((k, p["ticket"]), None)
    lines = ["🤖 <b>معامله خودکار باز شد</b>" if tag else "📈 <b>معامله باز شد</b>",
             f"{H(p['symbol'])} · {_side_fa(p)} · {p['lots']} لات · {BACKENDS[k].name} #{p['ticket']}",
             f"قیمت ورود: {p['price']}"]
    lv = []
    if p.get("sl"):
        lv.append(f"SL: {p['sl']}")
    if p.get("tp"):
        lv.append(f"TP: {p['tp']}")
    if lv:
        lines.append(" · ".join(lv))
    if tag:
        lines.append("دلیل: " + H(tag))
    tg_send("\n".join(lines))


def _resolve_close(it, now):
    k, p = it["pf"], it["pos"]
    b = BACKENDS[k]
    partial = it.get("partial")
    deals = []
    try:
        deals = [d for d in b.history(int(now) - 3 * 86400, int(now) + 600) if d["pos"] == p["ticket"]]
    except BErr:
        pass
    outs = [d for d in deals if d["entry"] != 0]
    if partial:  # فقط معامله‌ی بخشی همین لحظه (نه بخشی‌های قبلی)
        outs = [d for d in outs if d["time"] >= it["t0"] - 15]
    if not outs:
        it["tries"] += 1
        if it["tries"] < 8:
            return False
    out = outs[-1] if outs else None
    price = out["price"] if out else None
    if out:
        total = (out["profit"] + out["comm"] + out["swap"] + out.get("fee", 0)) if partial else \
            sum(d["profit"] + d["comm"] + d["swap"] + d.get("fee", 0) for d in deals)
    else:
        total = p.get("profit", 0)
    reason = out.get("reason") if out else None
    kind = "close"
    if out:
        try:  # تلورانس بر اساس پیپ؛ ۰٫۰۵٪ قیمت (حدود ۵۰ پیپ در EURUSD) باعث اشتباه گرفتن بستن دستی با TP/SL می‌شد
            _inf = b.symbol_info(p["symbol"]) or {}
            tol = _pipsize(_inf) * 3 if _inf else abs(price) * 0.0002
        except Exception:
            tol = abs(price) * 0.0002
        if reason == 5 or (reason is None and p["tp"] and abs(price - p["tp"]) <= tol):
            kind = "tp"
        elif reason == 4 or (reason is None and p["sl"] and abs(price - p["sl"]) <= tol):
            kind = "sl"
        elif reason == 6:
            kind = "so"
        elif it.get("manual"):
            kind = "manual"
    elif it.get("manual"):
        kind = "manual"
    if it.get("manual") and kind in ("tp", "sl") and reason is None:
        kind = "manual"  # قیمت نزدیک TP/SL بوده ولی خودمان از اپ بسته‌ایم
    if _tg_on("notify_close"):
        trail = it.get("trail")
        head = {"tp": "✅ <b>TP فعال شد</b>", "sl": "🛑 <b>SL فعال شد</b>" + (" (تریلینگ)" if trail else ""),
                "so": "⚠️ <b>Stop Out (بسته شدن اجباری)</b>", "manual": "🔒 <b>معامله بسته شد (دستی)</b>",
                "close": "ℹ️ <b>معامله بسته شد</b>"}[kind]
        if partial:
            head = "✂️ <b>بخشی از معامله بسته شد</b>" + {"tp": " · TP", "sl": " · SL"}.get(kind, "")
        try:
            cur = (b.account() or {}).get("currency", "")
        except Exception:
            cur = ""
        lots = partial if partial else p["lots"]
        lines = [head, f"{H(p['symbol'])} · {_side_fa(p)} · {lots} لات · {b.name} #{p['ticket']}"]
        lines.append(f"ورود {p['price']}" + (f" ← خروج {price}" if price is not None else ""))
        lines.append(f"{'سود' if total >= 0 else 'زیان'}: {total:+.2f} {cur}".strip() + ("" if out else " (تقریبی)"))
        if partial:
            lines.append(f"باقی‌مانده: {it.get('remnant')} لات")
        tg_send("\n".join(lines))
    return True


def closes_step():
    now = time.time()
    for key in [x for x, t in IGNORE.items() if now - t > 3600]:
        IGNORE.pop(key, None)
    for key in [x for x, t in MANUAL.items() if now - t > 3600]:
        MANUAL.pop(key, None)
    for k, b in list(BACKENDS.items()):
        _tl.be = b
        try:
            if b.account() is None:
                continue
            try:
                cur = {p["ticket"]: p for p in b.positions()[0]}
            except BErr:
                continue
            prev = KNOWN.get(k)
            if prev and not cur:
                # همه‌ی پوزیشن‌ها یک‌دفعه ناپدید شدند؛ ممکن است خطای لحظه‌ای MT4/MT5 باشد: یک دور صبر کن
                EMPTY_SEEN[k] = EMPTY_SEEN.get(k, 0) + 1
                if EMPTY_SEEN[k] < 2:
                    continue
            else:
                EMPTY_SEEN[k] = 0
            KNOWN[k] = cur
            if prev is None:
                continue
            gone = [p for t, p in prev.items() if t not in cur]
            new = [p for t, p in cur.items() if t not in prev]
            # MT4: بستن بخشی = تیکت قدیمی بسته می‌شود و تیکت جدید با لات کمتر می‌آید
            for n in list(new):
                m = next((g for g in gone if g["symbol"] == n["symbol"] and g["side"] == n["side"]
                          and abs(g["price"] - n["price"]) < 1e-9 and g["lots"] > n["lots"] + 1e-9), None)
                if m:
                    new.remove(n)
                    gone.remove(m)
                    with trlock:
                        for r in TRAILS:
                            if r["pf"] == k and r["ticket"] == m["ticket"]:
                                r["ticket"] = n["ticket"]
                        _save("trails.json", TRAILS)
                    PENDING_CL.append(dict(pf=k, pos=m, tries=0, t0=now, partial=round(m["lots"] - n["lots"], 3),
                                           remnant=n["lots"], manual=MANUAL.pop((k, m["ticket"]), None) is not None,
                                           trail=False))
            # MT5: بستن بخشی = همان تیکت با لات کمتر
            for t, p in cur.items():
                q = prev.get(t)
                if q and q["lots"] > p["lots"] + 1e-9:
                    PENDING_CL.append(dict(pf=k, pos=q, tries=0, t0=now, partial=round(q["lots"] - p["lots"], 3),
                                           remnant=p["lots"], manual=MANUAL.pop((k, t), None) is not None, trail=False))
            for p in gone:
                t = p["ticket"]
                if IGNORE.pop((k, t), None):
                    continue
                trail = (k, t) in CLOSED_TRAIL or any(r["pf"] == k and r["ticket"] == t for r in TRAILS)
                CLOSED_TRAIL.discard((k, t))
                PENDING_CL.append(dict(pf=k, pos=p, tries=0, t0=now, trail=trail,
                                       manual=MANUAL.pop((k, t), None) is not None))
            for p in new:
                try:
                    _notify_open(k, p)
                except Exception:
                    pass
        finally:
            _tl.be = None
    keep = []
    for it in PENDING_CL:
        _tl.be = BACKENDS[it["pf"]]
        try:
            done = _resolve_close(it, now)
        except Exception:
            it["tries"] += 1
            done = it["tries"] >= 8
        finally:
            _tl.be = None
        if not done:
            keep.append(it)
    PENDING_CL[:] = keep


# ===================== هشدار برخورد قیمت به EMA / SMA (جایگزین اکسپرت EMA_MultiPair_Alert) =====================
# روی کندل بسته‌شده‌ی آخر هر نماد و تایم‌فریم بررسی می‌شود؛ برای هر کندل فقط یک‌بار هشدار می‌دهد.
EMA_DEF = dict(enabled=False, platform="", fallback=True, symbols="EURUSD,GBPUSD,USDJPY,USDCHF,USDCAD,AUDUSD,NZDUSD",
               fast=200, slow=1000, interval=30, buffer_on=True, buffer_pips=2.0, sma_on=False, sma=200,
               tfs=dict(h1=dict(f=False, s=False), h4=dict(f=True, s=True), d1=dict(f=True, s=True),
                        w1=dict(f=True, s=True)))
EMA_TFL = {"h1": "1H", "h4": "4H", "d1": "Daily", "w1": "Weekly"}
EMA_CFG = {}
EMA_STATE = _load("ema_state.json", {})  # {"init": bool, "sent": {key: barTime}}
EMA_STATE.setdefault("sent", {})
EMA_LOG, EMA_ERR, EMA_SEEN = [], {}, {}
EMA_STATUS = dict(state="idle", platform="", t=0, scanned=0, total=0, msg="")
SYM_MAP = {}
EMA_FORCE = [False]
emalock = threading.Lock()


def _ema_merge(src):
    c = _json.loads(_json.dumps(EMA_DEF))
    for k in c:
        if k == "tfs":
            for tk in c["tfs"]:
                t = (src.get("tfs") or {}).get(tk) or {}
                c["tfs"][tk]["f"] = bool(t.get("f", c["tfs"][tk]["f"]))
                c["tfs"][tk]["s"] = bool(t.get("s", c["tfs"][tk]["s"]))
        elif k in src:
            c[k] = src[k]
    return c


def _ema_valid(d):
    import re
    out = _ema_merge(d)
    syms = [x.strip() for x in str(out["symbols"]).replace("\n", ",").replace(";", ",").split(",") if x.strip()]
    if len(syms) > 40 or any(not re.fullmatch(r"[A-Za-z0-9._#\-+]{1,32}", x) for x in syms):
        raise BErr("لیست نمادها نامعتبر است (حداکثر ۴۰ نماد، با کاما جدا کنید)", 400)
    out["symbols"] = ",".join(syms)
    for k, lo, hi in (("fast", 2, 5000), ("slow", 2, 5000), ("sma", 2, 5000), ("interval", 10, 3600)):
        try:
            out[k] = int(out[k])
        except Exception:
            raise BErr(f"مقدار {k} نامعتبر است", 400)
        if not lo <= out[k] <= hi:
            raise BErr(f"مقدار {k} باید بین {lo} و {hi} باشد", 400)
    try:
        out["buffer_pips"] = float(out["buffer_pips"])
    except Exception:
        raise BErr("مقدار بافر نامعتبر است", 400)
    if not 0 <= out["buffer_pips"] <= 1000:
        raise BErr("بافر باید بین ۰ و ۱۰۰۰ پیپ باشد", 400)
    out["enabled"], out["buffer_on"], out["sma_on"] = bool(out["enabled"]), bool(out["buffer_on"]), bool(out["sma_on"])
    out["fallback"] = bool(out["fallback"])
    if out["platform"] not in BACKENDS:
        out["platform"] = ""
    return out


EMA_CFG.update(_ema_merge(_load("ema.json", {})))


@app.get("/api/ema")
def ema_get():
    c = dict(EMA_CFG)
    c["platform_eff"] = EMA_STATUS.get("platform") or c["platform"] or DEFAULT.name.lower()
    return jsonify(cfg=c, log=EMA_LOG[-30:][::-1], errors=EMA_ERR, platforms=list(BACKENDS), status=EMA_STATUS)


@app.post("/api/ema")
def ema_set():
    d = request.get_json(force=True)
    c = _ema_valid(d)
    with emalock:
        EMA_CFG.clear()
        EMA_CFG.update(c)
        _save("ema.json", c)
        EMA_SEEN.clear()
        EMA_FORCE[0] = True
    return jsonify(ok=1)


@app.post("/api/ema/scan")
def ema_scan():
    EMA_SEEN.clear()
    EMA_FORCE[0] = True
    return jsonify(ok=1)


def _ema_last(closes, period):
    k, e = 2.0 / (period + 1), closes[0]
    for c in closes[1:]:
        e = k * c + (1 - k) * e
    return e


def _sma_last(closes, period):
    return sum(closes[-period:]) / period


def _ema_alert(b, sym, tfk, name, level, bt, row, baseline, digits):
    key = f"{sym}|{tfk}|{name}"
    sec = {"h1": 3600, "h4": 14400, "d1": 86400, "w1": 604800}[tfk]
    old = EMA_STATE["sent"].get(key)
    if old is not None and old // sec == bt // sec:
        return
    EMA_STATE["sent"][key] = bt
    if baseline:
        return
    txt = f"{sym} | {EMA_TFL[tfk]} | price touched {name}"
    EMA_LOG.append(dict(t=int(time.time()), sym=sym, tf=EMA_TFL[tfk], name=name, text=txt))
    del EMA_LOG[:-100]
    tg_send(f"🔔 <b>{sym} | {EMA_TFL[tfk]}</b>\nقیمت به {name} برخورد کرد\n"
            f"{name}: {level:.{digits}f} · کندل بسته‌شده: H {row[2]:.{digits}f} / L {row[3]:.{digits}f}"
            f"\n{b.name}")
    try:
        auto_trade_from_alert(b, sym, tfk, name, level, row)
    except Exception as e:
        glog(f"معامله خودکار خطا: {e}")


def _ema_sym(b, sym):
    """نام نماد را روی این پلتفرم پیدا می‌کند (مثلاً EURUSD_o روی MT4 ↔ EURUSD یا EURUSD.m روی MT5)."""
    k = (b.name, sym)
    h = SYM_MAP.get(k)
    if h and time.time() - h[0] < 600:
        return h[1]
    out = None
    try:
        if b.symbol_info(sym):
            out = sym
    except BErr as e:
        if e.code in (503, 504):
            raise
    if out is None:
        base = "".join(ch for ch in sym if ch.isalpha()).upper()[:6]
        try:
            names = b.symbols(True)
        except BErr as e:
            if e.code in (503, 504):
                raise
            names = []
        cand = [n for n in names if n.upper().startswith(base)] if len(base) == 6 else [n for n in names if n.upper() == sym.upper()]
        if cand:
            out = sorted(cand, key=len)[0]
    if out is None:
        raise BErr(f"نماد {sym} روی {b.name} پیدا نشد", 404)
    SYM_MAP[k] = (time.time(), out)
    return out


def _ema_check(b, sym, tfk, cfg, baseline, msym=None):
    msym = msym or sym
    t = cfg["tfs"][tfk]
    want = []
    if t["f"]:
        want.append(("EMA", cfg["fast"]))
    if t["s"]:
        want.append(("EMA", cfg["slow"]))
    if cfg["sma_on"] and tfk in ("d1", "w1"):
        want.append(("SMA", cfg["sma"]))
    if not want:
        return
    d, rows = b.candles(msym, tfk, 3)
    if len(rows) < 2:
        return
    bt = rows[-2][0]
    if EMA_SEEN.get((sym, tfk)) == bt:
        return
    need = max(p for _, p in want)
    d, rows = b.candles(msym, tfk, min(6000, max(need * 3 + 50, need + 20)))
    closed = rows[:-1]  # آخرین کندل در حال تشکیل است
    if len(closed) < 2:
        return
    bt, row = closed[-1][0], closed[-1]
    info = b.symbol_info(msym) or {}
    digits = info.get("digits", d)
    pip = 10 ** -digits * (10 if digits in (3, 5) else 1)
    buf = cfg["buffer_pips"] * pip if cfg["buffer_on"] else 0.0
    closes = [r[4] for r in closed]
    for kind, per in want:
        if len(closed) < per + 1:
            continue  # تاریخچه کافی نیست
        lvl = _ema_last(closes, per) if kind == "EMA" else _sma_last(closes, per)
        if row[3] <= lvl + buf and row[2] >= lvl - buf:
            _ema_alert(b, sym, tfk, f"{kind}{per}", lvl, bt, row, baseline, digits)
    EMA_SEEN[(sym, tfk)] = bt
    if len(EMA_SEEN) > 2000:
        for ek in list(EMA_SEEN)[:500]:
            EMA_SEEN.pop(ek, None)


def _ema_pick(cfg):
    """پلتفرم‌های آنلاین به ترتیب اولویت: انتخاب کاربر، پیش‌فرض، بقیه (اگر fallback روشن باشد)."""
    pref = cfg["platform"]
    order = ([pref] if pref else []) + [DEFAULT.name.lower()] + list(BACKENDS)
    seen, outs = set(), []
    for n in order:
        if n in seen or n not in BACKENDS:
            continue
        seen.add(n)
        if pref and n != pref and not cfg.get("fallback", True):
            continue
        try:
            if BACKENDS[n].account() is not None:
                outs.append(BACKENDS[n])
        except Exception:
            pass
    return outs


def ema_scan_once():
    cfg = dict(EMA_CFG)
    syms = [x for x in cfg["symbols"].split(",") if x]
    bs = _ema_pick(cfg)
    now = int(time.time())
    if not bs:
        EMA_ERR.clear()
        EMA_STATUS.update(state="offline", platform="", t=now, scanned=0, total=len(syms),
                          msg="هیچ پلتفرمی (MT4/MT5) وصل نیست؛ به‌محض اتصال، اسکن خودکار ادامه پیدا می‌کند")
        return
    b = bs[0]
    state = "ok" if (not cfg["platform"] or cfg["platform"] == b.name.lower()) else "fallback"
    _tl.be = b
    try:
        baseline = not EMA_STATE.get("init")
        errs, scanned, dead = {}, 0, False
        for sym in syms:
            if not EMA_CFG["enabled"]:
                return
            try:
                msym = _ema_sym(b, sym)
            except BErr as e:
                if e.code in (503, 504):
                    dead = True
                    break
                errs[sym] = e.msg
                continue
            for tfk in ("h1", "h4", "d1", "w1"):
                try:
                    _ema_check(b, sym, tfk, cfg, baseline, msym)
                except BErr as e:
                    if e.code in (503, 504):  # قطع اتصال: خطای تک‌تک نمادها نیست
                        dead = True
                        break
                    errs[sym] = e.msg
                except Exception as e:
                    errs[sym] = str(e)[:80]
            if dead:
                break
            scanned += 1
        EMA_ERR.clear()
        if dead:
            EMA_STATUS.update(state="offline", platform=b.name, t=now, scanned=scanned, total=len(syms),
                              msg=f"ارتباط با {b.name} وسط اسکن قطع شد؛ دوباره تلاش می‌شود")
            return
        EMA_ERR.update(errs)
        EMA_STATUS.update(state=state, platform=b.name, t=now, scanned=scanned, total=len(syms),
                          msg=(f"{cfg['platform'].upper()} وصل نبود؛ با {b.name} بررسی شد" if state == "fallback" else ""))
        if baseline:
            EMA_STATE["init"] = True
        _save("ema_state.json", EMA_STATE)
    finally:
        _tl.be = None


def ema_loop():
    last = 0.0
    while True:
        time.sleep(1)
        try:
            if not EMA_CFG.get("enabled"):
                continue
            if EMA_FORCE[0] or time.time() - last >= max(10, EMA_CFG["interval"]):
                EMA_FORCE[0] = False
                last = time.time()
                ema_scan_once()
        except Exception:
            log_once("ema_loop", "خطا در حلقه هشدار EMA")



SPEC_CACHE = {}
_CCY = set("USD EUR GBP JPY CHF CAD AUD NZD NOK SEK SGD HKD MXN ZAR TRY CNH PLN CZK HUF DKK".split())


def _cat_of(sym):
    u = str(sym).upper()
    if re.match(r"^(XAU|XAG|XPT|XPD)", u):
        return "فلزات"
    m = re.match(r"^([A-Z]{3})([A-Z]{3})", u)
    if m and m.group(1) in _CCY and m.group(2) in _CCY:
        return "فارکس"
    if re.search(r"(BTC|ETH|LTC|XRP|SOL|ADA|DOGE|BNB|DOT|AVAX|LINK)", u) or u.endswith("USDT"):
        return "کریپتو"
    if re.search(r"(OIL|BRENT|WTI|NGAS|NATGAS|XTI|XBR|XNG)", u):
        return "انرژی"
    if re.search(r"(US30|DJ30|DJI|WS30|NAS|NDX|US100|SPX|US500|SP500|DAX|GER|DE40|UK100|FTSE|JP225|NIKKEI|N225|HK50|FRA40|CAC|EU50|AUS200|STOXX)", u) or u in ("YM", "NQ", "ES"):
        return "شاخص"
    return "سایر"


def _spec_derive(sp):
    """مقادیر محاسبه‌ای: پیپ، ارزش پیپ، هزینه‌ی اسپرد، سواپ شبانه به پول حساب (در صورت امکان)."""
    if not sp or sp.get("error"):
        return sp
    dg = int(sp["digits"])
    pt = sp.get("point") or 10 ** -dg
    pip = pt * (10 if dg in (3, 5) else 1)
    tv, ts = sp.get("tick_value") or 0, sp.get("tick_size") or 0
    sp["pip_size"] = pip
    sp["pip_value"] = (tv / ts * pip) if tv and ts else None
    sp["spread_pips"] = (sp["spread"] * pt / pip) if sp.get("spread") is not None else None
    sp["spread_cost"] = (sp["spread_pips"] * sp["pip_value"]) if sp.get("spread_pips") is not None and sp.get("pip_value") else None
    sp["category"] = _cat_of(sp["symbol"])
    name = "".join(ch for ch in sp["symbol"] if ch.isalpha()).upper()
    if not sp.get("base") and len(name) >= 6:
        sp["base"], sp["profit_ccy"] = name[:3], name[3:6]
    mode = sp.get("swap_mode")
    kind = {1: "points", 2: "base", 3: "margin", 4: "deposit", 5: "interest", 6: "interest", 7: "points", 8: "points"}.get(mode) if sp.get("platform") == "MT5" \
        else {0: "points", 1: "base", 2: "interest", 3: "margin"}.get(mode)
    sp["swap_unit"] = kind
    acct = sp.get("acct_ccy")
    px = ((sp.get("bid") or 0) + (sp.get("ask") or 0)) / 2

    def money(v):
        if v is None or kind is None:
            return None
        if kind == "points":
            return v * pt / ts * tv if ts and tv else None
        if kind == "deposit":
            return v
        if kind == "base":
            return v if acct and sp.get("base") == acct else None
        if kind == "margin":
            return v if acct and sp.get("margin_ccy") == acct else None
        if kind == "interest" and sp.get("contract") and px and acct and sp.get("profit_ccy") == acct:
            return v / 100.0 / 360.0 * sp["contract"] * px
        return None
    sp["swap_long_money"], sp["swap_short_money"] = money(sp.get("swap_long")), money(sp.get("swap_short"))
    r3 = sp.get("swap3")
    sp["swap3_day"] = ["یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه"][r3] if isinstance(r3, int) and 0 <= r3 <= 6 else None
    sp["tradable"] = sp.get("trade_mode") not in (0,)
    return sp


@app.get("/api/symspec")
def symspec_ep():
    syms = [x.strip() for x in request.args.get("symbols", "").split(",") if x.strip()][:30]
    out = []
    for sy in syms:
        key = (BE.name, sy)
        h = SPEC_CACHE.get(key)
        if h and time.time() - h[0] < 300:
            out.append(h[1])
            continue
        try:
            sp = BE.symspec(sy)
            sp = _spec_derive(sp) if sp else dict(symbol=sy, error="نماد پیدا نشد")
            SPEC_CACHE[key] = (time.time(), sp)
        except BErr as e:
            sp = dict(symbol=sy, error=e.msg)
        out.append(sp)
    return jsonify(out)


# ===================== SL/TP خودکار و معامله خودکار (جایگزین بخش‌های اکسپرت EMA_MultiPair_Alert) =====================
AUTO_DEF = dict(
    sltp=dict(enabled=False, sl_on=True, tp_on=True, sl_mode="pips", sl_val=20.0, tp_mode="rr", tp_val=2.0, symbols="",
              atr_tf="h1", atr_n=14),
    trade=dict(enabled=False, lot_mode="fixed", lot=0.01, risk_pct=1.0, sl_mode="pips", sl_val=20.0, tp_mode="pips",
               tp_val=40.0, atr_tf="h1", atr_n=14,
               hours_on=True, block_hours="00:00-03:00", fri_stop="21:00", mon_start="04:00",
               spread_on=True, max_spread=3.0, spread_sl_pct=15.0,
               trend_on=False, trend_tf="h4", trend_n=200, cooldown_h=4.0, max_day=4.0, invert=False, one_per_symbol=True, tfs=dict(h1=False, h4=True, d1=True, w1=True)),
    rules=dict(enabled=True, max_open_on=True, max_open=5, daily_loss_on=True, daily_loss_pct=5.0, max_risk_on=True,
               max_risk_pct=2.0, apply_manual=False, weekly_on=False, weekly_pct=5.0, streak_on=False, streak_n=3, pause_minutes=0),
    # مدیریت خودکار معامله‌های باز (روی سرور؛ با بسته بودن اپ هم کار می‌کند)
    manage=dict(enabled=False, be_on=True, be_mode="pips", be_val=20.0, be_lock=1.0,
                tr_on=False, tr_mode="pips", tr_start=30.0, tr_dist=15.0, tr_step=1.0, tr_after_be=True,
                symbols="", notify=True),
)
AUTO_CFG = {}
AUTOTAG, AUTOSLTP_TRIES = {}, {}
autolock = threading.Lock()


def _auto_merge(src):
    c = _json.loads(_json.dumps(AUTO_DEF))
    for grp, d in c.items():
        sg = (src or {}).get(grp) or {}
        for k, dv in d.items():
            if k == "tfs":
                for tk in dv:
                    dv[tk] = bool((sg.get("tfs") or {}).get(tk, dv[tk]))
            elif k in sg:
                d[k] = sg[k]
    return c


def _auto_valid(src):
    c = _auto_merge(src)
    def num(grp, k, lo, hi):
        try:
            c[grp][k] = float(c[grp][k])
        except Exception:
            raise BErr(f"مقدار {k} نامعتبر است", 400)
        if not lo <= c[grp][k] <= hi:
            raise BErr(f"مقدار {k} باید بین {lo} و {hi} باشد", 400)
    for grp in ("sltp", "trade"):
        for k in ("sl_val", "tp_val"):
            num(grp, k, 0, 1e7)
        if c[grp]["sl_mode"] not in ("pips", "usd", "atr"):
            raise BErr("حالت SL نامعتبر است", 400)
        if c[grp]["tp_mode"] not in ("pips", "usd", "rr", "atr"):
            raise BErr("حالت TP نامعتبر است", 400)
        num(grp, "atr_n", 2, 200)
        c[grp]["atr_n"] = int(c[grp]["atr_n"])
        if c[grp]["atr_tf"] not in ("h1", "h4", "d1", "w1"):
            raise BErr("تایم‌فریم ATR نامعتبر است", 400)
    import re
    syms = [x.strip() for x in str(c["sltp"]["symbols"]).replace(";", ",").split(",") if x.strip()]
    if len(syms) > 40 or any(not re.fullmatch(r"[A-Za-z0-9._#\-+]{1,32}", x) for x in syms):
        raise BErr("لیست نمادهای SL/TP خودکار نامعتبر است", 400)
    c["sltp"]["symbols"] = ",".join(syms)
    t = c["trade"]
    num("trade", "lot", 0.001, 1000)
    num("trade", "risk_pct", 0.01, 100)
    if t["lot_mode"] not in ("fixed", "risk"):
        raise BErr("حالت حجم نامعتبر است", 400)
    if t["lot_mode"] == "risk" and t["sl_mode"] == "usd":
        raise BErr("با حجم بر اساس ریسک، SL باید بر حسب پیپ باشد", 400)
    if t["enabled"] and t["sl_val"] <= 0:
        raise BErr("برای معامله خودکار، SL الزامی است", 400)
    if c["sltp"]["enabled"] and c["sltp"]["sl_on"] and c["sltp"]["sl_val"] <= 0:
        raise BErr("مقدار SL خودکار باید بیشتر از صفر باشد", 400)
    for k, lo, hi in (("max_spread", 0, 10000), ("spread_sl_pct", 0, 100), ("trend_n", 10, 200), ("cooldown_h", 0, 720), ("max_day", 0, 500)):
        num("trade", k, lo, hi)
    hm = r"([01]?\d|2[0-3]):[0-5]\d"
    t["block_hours"] = ",".join(x.strip() for x in str(t["block_hours"]).replace("،", ",").split(",") if x.strip())
    if any(not re.fullmatch(hm + "-" + hm, x) for x in t["block_hours"].split(",") if x):
        raise BErr("ساعت ممنوع را مثل 00:00-03:00,16:55-17:30 بنویسید", 400)
    for k in ("fri_stop", "mon_start"):
        if t[k] and not re.fullmatch(hm, str(t[k])):
            raise BErr("ساعت جمعه/دوشنبه نامعتبر است", 400)
    if t["trend_tf"] not in ("h1", "h4", "d1", "w1"):
        raise BErr("تایم‌فریم روند نامعتبر است", 400)
    r = c["rules"]
    num("rules", "weekly_pct", 0.1, 100)
    num("rules", "pause_minutes", 0, 1440)
    num("rules", "streak_n", 1, 100)
    if not r["streak_n"].is_integer():
        raise BErr("تعداد زیان باید عدد صحیح باشد", 400)
    r["streak_n"] = int(r["streak_n"])
    num("rules", "max_open", 1, 500)
    num("rules", "daily_loss_pct", 0.1, 100)
    num("rules", "max_risk_pct", 0.1, 100)
    r["max_open"] = int(r["max_open"])
    m = c["manage"]
    for k, lo, hi in (("be_val", 0, 1e5), ("be_lock", 0, 1000), ("tr_start", 0, 1e5), ("tr_dist", 0.1, 1e5), ("tr_step", 0, 1000)):
        num("manage", k, lo, hi)
    if m["be_mode"] not in ("pips", "rr", "pct", "usd", "atr") or m["tr_mode"] not in ("pips", "rr", "usd", "atr"):
        raise BErr("حالت ریسک‌فری/تریلینگ خودکار نامعتبر است", 400)
    msyms = [x.strip() for x in str(m["symbols"]).replace(";", ",").split(",") if x.strip()]
    if len(msyms) > 40 or any(not re.fullmatch(r"[A-Za-z0-9._#\-+]{1,32}", x) for x in msyms):
        raise BErr("لیست نمادهای مدیریت خودکار نامعتبر است", 400)
    m["symbols"] = ",".join(msyms)
    for grp in c:
        for k, v in c[grp].items():
            if isinstance(AUTO_DEF[grp][k], bool):
                c[grp][k] = bool(v)
    return c


AUTO_CFG.update(_auto_merge(_load("auto.json", {})))


@app.get("/api/auto")
def auto_get():
    return jsonify(cfg=AUTO_CFG)


@app.post("/api/auto")
def auto_set():
    src = request.get_json(force=True) or {}
    for g in AUTO_DEF:  # گروهی که ارسال نشده به‌جای بازگشت به پیش‌فرض، مقدار فعلی را نگه می‌دارد
        if g not in src and g in AUTO_CFG:
            src[g] = AUTO_CFG[g]
    if isinstance(src.get("rules"), dict):
        src["rules"] = {**AUTO_CFG["rules"], **src["rules"]}
    c = _auto_valid(src)
    with autolock:
        AUTO_CFG.clear()
        AUTO_CFG.update(c)
        _save("auto.json", c)
        AUTOSLTP_TRIES.clear()
    return jsonify(ok=1)


def _pipsize(info):
    d = info["digits"]
    return 10 ** -d * (10 if d in (3, 5) else 1)


def _pipvalue(info):  # دلار به ازای هر پیپ برای ۱ لات
    ts = info["tick_size"] or 10 ** -info["digits"]
    return info["tick_value"] * (_pipsize(info) / ts)


def _dist(mode, val, info, lots, sl_dist=None, atr=None):
    """فاصله قیمتی از مبلغ پیپ / دلار / ریسک به ریوارد"""
    if mode == "atr":  # ضریبی از ATR
        if not atr:
            raise BErr("ATR نماد در دسترس نیست", 400)
        return val * atr
    if mode == "pips":
        return val * _pipsize(info)
    if mode == "usd":
        if not info["tick_value"] or not lots:
            raise BErr("ارزش تیک نماد معلوم نیست؛ حالت دلار ممکن نیست", 400)
        return val * info["tick_size"] / (info["tick_value"] * lots)
    return val * (sl_dist or 0)


def _lots_ok(l, info):
    st = info["volume_step"] or 0.01
    limit = min(l, info["volume_max"], MAX_LOT)
    value = round(math.floor(limit / st + 1e-9) * st, 8)
    return value if info["volume_min"] <= value <= min(MAX_LOT, info["volume_max"]) else 0


def _day_pnl(b):
    now = time.time()
    lt = time.localtime(now)
    day0 = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
    realized = sum(d["profit"] + d["comm"] + d["swap"] + d.get("fee", 0) for d in b.history(int(day0), int(now) + 600))
    a = b.account()
    return realized, a["profit"], a["balance"]


def _period_guard81(b, r, a, now=None):
    """Use a Tehran Monday week. Count closed positions, not individual exit fills."""
    if not (r.get("weekly_on") or r.get("streak_on")):
        return None
    now = datetime.now(TEHRAN) if now is None else now
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week0 = int((day0 - timedelta(days=day0.weekday())).timestamp())
    ts = int(now.timestamp())
    try:
        deals = b.history(week0, ts+60)
        realized = 0.0
        groups = {}
        for d in deals:
            if not week0 <= d["time"] <= ts+60:
                continue
            net = sum(float(d.get(k, 0)) for k in ("profit", "swap", "comm", "fee"))
            if not math.isfinite(net):
                raise ValueError()
            realized += net
            row = groups.setdefault(d["pos"], [0.0, 0, 0])
            row[0] += net
            if d["entry"] in (1, 2, 3):
                row[1:] = max((row[1], row[2]), (d["time"], int(d.get("ticket", 0))))
        if r.get("weekly_on"):
            start = float(a["balance"]) - realized
            loss = -realized - float(a["profit"])
            if not math.isfinite(start) or not math.isfinite(loss) or start <= 0:
                raise ValueError()
            if loss >= start * r["weekly_pct"] / 100:
                return f"سقف ضرر هفتگی {r['weekly_pct']}٪ رسیده است"
        if r.get("streak_on"):
            opened = {p.get("identifier") or p["ticket"] for p in b.positions()[0]}
            rows = sorted((t, ticket, v) for pos, (v, t, ticket) in groups.items()
                          if pos not in opened and t >= day0.timestamp())
            losses = 0
            minutes = r.get("pause_minutes", 0)
            until = 0
            for stamp, _, pnl in rows:
                if stamp < until:
                    continue
                losses = losses + 1 if pnl < -1e-8 else 0
                if losses >= r["streak_n"]:
                    if minutes:
                        until = stamp + minutes*60
                        if ts < until:
                            return f"توقف پس از زیان پیاپی، {math.ceil((until-ts)/60)} دقیقه تا آزادسازی یا نیمه‌شب تهران"
                        losses = 0
                        continue
                    return f"{losses} زیان متوالی، ورود جدید تا نیمه‌شب تهران متوقف است"
    except Exception:
        return "بررسی تاریخچه برای محدودیت زیان ممکن نشد. سفارش ارسال نشد"
    return None


def _rules_check(b, sym, lots, sl_dist, info, manual=False):
    r = AUTO_CFG["rules"]
    if not r["enabled"] or (manual and not r["apply_manual"]):
        return None
    a = b.account()
    if a is None:
        return "اطلاعات حساب برای بررسی ریسک در دسترس نیست"
    guard = _period_guard81(b, r, a)
    if guard:
        return guard
    if r["max_open_on"] and len(b.positions()[0]) >= r["max_open"]:
        return f"تعداد معامله‌های باز به سقف {r['max_open']} رسیده است"
    if r["max_risk_on"] and sl_dist:
        if not (info["tick_size"] > 0 and info["tick_value"] > 0):
            return "ارزش تیک برای محاسبه ریسک در دسترس نیست"
        risk = lots * sl_dist / info["tick_size"] * info["tick_value"]
        lim = a["balance"] * r["max_risk_pct"] / 100
        if risk > lim:
            return f"ریسک این معامله {risk:.2f} است و از {r['max_risk_pct']}٪ موجودی ({lim:.2f}) بیشتر است"
    if r["daily_loss_on"]:
        realized, floating, bal = _day_pnl(b)
        loss = -(realized + floating)
        lim = (bal - realized) * r["daily_loss_pct"] / 100
        if loss >= lim > 0:
            return f"سقف ضرر روزانه {r['daily_loss_pct']}٪ رسیده است (ضرر امروز {loss:.2f})"
    return None


AUTO_LAST = _load("auto_last.json", {})  # "پلتفرم:نماد" -> زمان‌های ورود خودکار
TEHRAN = timezone(timedelta(hours=3, minutes=30))


def _time_block(t, now=None):
    """دلیل بسته بودن ورود در این ساعت (به وقت ایران) یا None"""
    if not t["hours_on"]:
        return None
    n = now or datetime.now(TEHRAN)
    cur, wd = n.hour * 60 + n.minute, n.weekday()  # دوشنبه=0
    mins = lambda s: int(s.split(":")[0]) * 60 + int(s.split(":")[1])
    if wd in (5, 6):
        return "آخر هفته است"
    if wd == 4 and t["fri_stop"] and cur >= mins(t["fri_stop"]):
        return "نزدیک بسته شدن بازار (جمعه)"
    if wd == 0 and t["mon_start"] and cur < mins(t["mon_start"]):
        return "ابتدای باز شدن بازار (دوشنبه)"
    for rg in filter(None, t["block_hours"].split(",")):
        a, z = (mins(x) for x in rg.split("-"))
        if (a <= cur < z) if a <= z else (cur >= a or cur < z):
            return f"ساعت ممنوع {rg}"
    return None


def _auto_open(b, sym, tfk, name, level, row):
    t = AUTO_CFG["trade"]
    g = guard()
    if g:
        return g
    blocked = _time_block(t)
    if blocked:
        return blocked
    key, now = f"{b.name}:{sym}", time.time()
    hist = [x for x in AUTO_LAST.get(key, []) if now - x < 31 * 86400]
    if hist and now - hist[-1] < t["cooldown_h"] * 3600:
        return "فاصله‌ی لازم از ورود قبلی نگذشته است"
    today = datetime.now(TEHRAN).date()
    if t["max_day"] and sum(datetime.fromtimestamp(x, TEHRAN).date() == today for x in hist) >= t["max_day"]:
        return "سقف تعداد ورود امروز برای این نماد پر شده است"
    info = b.symbol_info(sym)
    if info is None:
        return "نماد پیدا نشد"
    ps = b.positions()[0]
    if t["one_per_symbol"] and any(p["symbol"] == sym for p in ps):
        return "برای این نماد معامله باز وجود دارد"
    tk = b.tick(sym)
    if tk is None:
        return "قیمت نماد در دسترس نیست"
    side = "S" if row[1] < level else "B"  # مثل اکسپرت قبلی: کندل از زیر EMA آمده ← فروش، از بالا ← خرید
    if t["invert"]:
        side = "B" if side == "S" else "S"
    d = 1 if side == "B" else -1
    price = tk["ask"] if side == "B" else tk["bid"]
    spread_error = _check_spread_guard(sym, info, tk)
    if spread_error:
        return spread_error
    spread = (tk["ask"] - tk["bid"]) / _pipsize(info)
    if t["spread_on"] and t["max_spread"] and spread > t["max_spread"]:
        return f"اسپرد {spread:.1f} پیپ بیشتر از حد مجاز است"
    if t["trend_on"]:
        n = int(t["trend_n"])
        closed = b.candles(sym, t["trend_tf"], n * 3 + 30)[1][:-1]
        if len(closed) < n:
            return "تاریخچه برای فیلتر روند کافی نیست"
        if (closed[-1][4] - _ema([r[4] for r in closed], n)) * d <= 0:
            return f"خلاف روند EMA{n} در {EMA_TFL[t['trend_tf']]}"
    a = b.account()
    atr = None
    if "atr" in (t["sl_mode"], t["tp_mode"]):
        atr = _atr_price(b, sym, t.get("atr_tf", "h1"), int(t.get("atr_n", 14)))
    mind = _min_dist(info) * 1.1
    if t["lot_mode"] == "risk":
        # Size against the actual stop, including broker distance and price precision.
        distance = max(_dist(t["sl_mode"], t["sl_val"], info, 1, None, atr), mind)
        effective = abs(price - round(price - d * distance, info["digits"]))
        if not (effective > 0 and info["tick_value"] > 0 and info["tick_size"] > 0):
            return "محاسبه حجم از ریسک ممکن نشد"
        lots = a["equity"] * t["risk_pct"] / 100 * info["tick_size"] / (effective * info["tick_value"])
    else:
        lots = t["lot"]
    if t["lot_mode"] == "risk" and lots < info["volume_min"]:
        return f"حجم مجاز با این ریسک ({lots:.3f}) از حداقل بروکر کمتر است"
    lots = _lots_ok(lots, info)
    if lots <= 0:
        return "حجم نامعتبر"
    sl_dist = max(_dist(t["sl_mode"], t["sl_val"], info, lots, None, atr), mind)
    tp_dist = max(_dist(t["tp_mode"], t["tp_val"], info, lots, sl_dist, atr), mind) if t["tp_val"] > 0 else 0
    if sl_dist <= 0:
        return "SL الزامی است"
    if t["spread_on"] and t["spread_sl_pct"] and spread * _pipsize(info) > sl_dist * t["spread_sl_pct"] / 100:
        return f"اسپرد نسبت به SL زیاد است ({spread:.1f} پیپ)"
    why = _rules_check(b, sym, lots, sl_dist, info)
    if why:
        return why
    dg = info["digits"]
    sl = round(price - d * sl_dist, dg)
    tp = round(price + d * tp_dist, dg) if tp_dist > 0 else 0
    try:
        if MAX_SPREAD_CFG.get("enabled") or MAX_SPREAD_CFG.get("quote_seconds"):
            problem = _check_spread_guard(sym, info, b.tick(sym) or {})
            if problem:
                return problem
        r = b.order(sym, side, "mkt", lots, price, sl, tp)
    except BErr as e:
        if e.code == 504:  # نتیجه نامشخص است؛ دوباره وارد نشود
            AUTO_LAST[key] = hist + [now]
            _save("auto_last.json", AUTO_LAST)
        raise
    AUTO_LAST[key] = hist + [now]
    _save("auto_last.json", AUTO_LAST)
    AUTOTAG[(b.name.lower(), r["ticket"])] = f"لمس {name} در {EMA_TFL[tfk]}"
    return None


def auto_trade_from_alert(b, sym, tfk, name, level, row):
    t = AUTO_CFG["trade"]
    if not t["enabled"] or not t["tfs"].get(tfk):
        return
    try:
        why = _auto_open(b, sym, tfk, name, level, row)
    except BErr as e:
        why = e.msg
    except Exception as e:
        why = str(e)[:120]
    if why:
        tg_send(f"🤖 <b>معامله خودکار انجام نشد</b>\n{sym} · {name} · {EMA_TFL[tfk]}\nدلیل: {H(why)}")


AUTOSLTP_DONE = set(_load("sltp_done.json", []))  # "پلتفرم:تیکت"؛ بعد از ری‌استارت پل، SL/TP که کاربر عمداً برداشته دوباره گذاشته نمی‌شود
AUTOSLTP_NEXT = {}


def _atr_price(b, sym, tfk, n):
    def calc():
        d, rows = b.candles(sym, tfk, n * 3 + 30)
        closed = rows[:-1]
        if len(closed) < n + 2:
            raise BErr("تاریخچه برای محاسبه‌ی ATR کافی نیست", 400)
        return _atr([r[2] for r in closed], [r[3] for r in closed], [r[4] for r in closed], n)
    return cached(("atr", b.name, sym, tfk, n), 300, calc)


def _min_dist(info):
    """حداقل فاصله‌ی مجاز از قیمت (Stops Level + اسپرد) به واحد قیمت"""
    return ((info.get("stops_level") or 0) + (info.get("spread") or 0)) * 10 ** -info["digits"]


def autosltp_step():
    c = AUTO_CFG["sltp"]
    if not c["enabled"] or not (c["sl_on"] or c["tp_on"]):
        return
    only = {x for x in c["symbols"].split(",") if x}
    for k, b in list(BACKENDS.items()):
        _tl.be = b
        try:
            if b.account() is None or guard():
                continue
            try:
                ps = b.positions()[0]
            except BErr:
                continue
            for p in ps:
                if only and p["symbol"] not in only:
                    continue
                need_sl, need_tp = c["sl_on"] and not p["sl"], c["tp_on"] and not p["tp"]
                key, dkey = (k, p["ticket"]), f"{k}:{p['ticket']}"
                if not (need_sl or need_tp) or dkey in AUTOSLTP_DONE:
                    continue
                if AUTOSLTP_TRIES.get(key, 0) >= 4 or time.time() < AUTOSLTP_NEXT.get(key, 0):
                    continue
                try:
                    info, tk = b.symbol_info(p["symbol"]), b.tick(p["symbol"])
                    if not info or not tk:
                        continue
                    AUTOSLTP_TRIES[key] = AUTOSLTP_TRIES.get(key, 0) + 1
                    d, entry, lots, dg = (1 if p["side"] == "B" else -1), p["price"], p["lots"], info["digits"]
                    cur = tk["bid"] if d == 1 else tk["ask"]
                    sl, tp = p["sl"] or 0, p["tp"] or 0
                    atr = _atr_price(b, p["symbol"], c.get("atr_tf", "h1"), int(c.get("atr_n", 14))) \
                        if ("atr" in (c["sl_mode"] if need_sl else "") or "atr" in (c["tp_mode"] if need_tp else "")) else None
                    mind = _min_dist(info) * 1.1  # فاصله‌ی کمتر از Stops Level را بروکر رد می‌کند
                    sl_dist = abs(entry - p["sl"]) if p["sl"] else max(_dist(c["sl_mode"], c["sl_val"], info, lots, None, atr), mind)
                    if need_sl:
                        sl = round(entry - d * sl_dist, dg)
                        if (cur - sl) * d <= mind:
                            sl = round(cur - d * sl_dist, dg)
                        if sl <= 0:
                            raise BErr("SL محاسبه‌شده نامعتبر است (فاصله خیلی زیاد)", 400)
                    if need_tp:
                        td = _dist(c["tp_mode"], c["tp_val"], info, lots, sl_dist, atr)
                        if td > 0:
                            td = max(td, mind)
                            tp = round(entry + d * td, dg)
                            if (tp - cur) * d <= mind:
                                tp = round(cur + d * td, dg)
                    b.modify(p["ticket"], sl, tp)
                    AUTOSLTP_DONE.add(dkey)
                    if len(AUTOSLTP_DONE) > 3000:
                        AUTOSLTP_DONE.clear()
                    _save("sltp_done.json", sorted(AUTOSLTP_DONE))
                    tg_send(f"🛡 <b>SL/TP خودکار گذاشته شد</b>\n{H(p['symbol'])} · {'خرید' if d == 1 else 'فروش'} · {lots} لات · {b.name} #{p['ticket']}\n"
                            f"SL: {sl or '—'} · TP: {tp or '—'}")
                except BErr as e:
                    n = AUTOSLTP_TRIES.get(key, 0)
                    AUTOSLTP_NEXT[key] = time.time() + 30 * n  # تلاش مجدد با فاصله‌ی بیشتر
                    if n >= 4:
                        tg_send(f"🛡 SL/TP خودکار برای {H(p['symbol'])} #{p['ticket']} ناموفق بود: {H(e.msg)}")
        finally:
            _tl.be = None


# Explicit, in-memory scale-outs. A restart or ambiguous execution must never replay a close.
TARGETS82 = {}
TARGET_LOCK82 = threading.RLock()


def _owner82(b):
    a = b.account()
    if not a:
        raise BErr("ترمینال قطع است", 503)
    return (b.name, str(a["login"]), a["server"], bool(a["demo"]))


def _position82(b, ticket):
    return next((p for p in b.positions()[0] if p["ticket"] == ticket), None)


def _identity82(p):
    return [p["symbol"], p["side"], p["time"], p["price"], p.get("identifier", p["ticket"])]


def _targets82(p, targets, info, tick):
    if not isinstance(targets, list) or not 1 <= len(targets) <= 6 or not info or not tick:
        raise BErr("یک تا شش هدف و قیمت معتبر لازم است", 400)
    direction = 1 if p["side"] == "B" else -1
    price = tick["bid" if direction == 1 else "ask"]
    if not math.isfinite(price) or price <= 0:
        raise BErr("قیمت نامعتبر", 400)
    last = max(price*direction, p["price"]*direction)
    left, total, result = p["lots"], 0, []
    for line in targets:
        target, pct = _number(line["price"]), _number(line["pct"])
        total = round(total+pct, 8)
        if pct <= 0 or total > 100 or target <= 0 or direction*target <= last:
            raise BErr("قیمت‌ها باید به ترتیب در سمت سود و مجموع درصد حداکثر ۱۰۰ باشد", 400)
        if p.get("tp") and direction*(target-p["tp"]) >= -1e-10:
            raise BErr("هدف پله‌ای باید قبل از TP بروکر باشد", 400)
        if abs(round(target, info["digits"])-target) > 1e-10:
            raise BErr("دقت قیمت با نماد سازگار نیست", 400)
        volume = checked_volume(round(p["lots"]*pct/100, 8), info["volume_step"],
                                info["volume_min"], left, current=left)
        if (volume >= left) != (total == 100):
            raise BErr("درصد خروج با حجم سازگار نیست", 400)
        result.append(dict(price=target, pct=pct, volume=volume))
        left, last = round(left-volume, 8), target*direction
    return result


@app.route("/api/targets", methods=["GET", "POST"])
def targets82():
    b = _cur()
    owner = _owner82(b)
    if request.method == "GET":
        with TARGET_LOCK82:
            return jsonify(plans=[p for k,p in TARGETS82.items() if k[:4] == owner])
    d = request.get_json(force=True)
    if request.headers.get("X-Account") != owner[1] or d.get("server") != owner[2] or d.get("demo") is not owner[3]:
        raise BErr("حساب تغییر کرده است", 409)
    ticket = int(d["ticket"])
    k = owner+(ticket,)
    with TARGET_LOCK82:
        if d.get("action") == "cancel":
            TARGETS82.pop(k, None)
            return jsonify(ok=True)
        if d.get("action") != "arm" or k in TARGETS82:
            raise BErr("درخواست نامعتبر یا برنامهٔ قبلی هنوز حذف نشده", 409)
        problem = guard()
        if problem:
            raise BErr(problem, 403)
        p = _position82(b, ticket)
        if not p or d.get("identity") != _identity82(p) or _number(d["lots"]) != p["lots"]:
            raise BErr("وضعیت معامله عوض شده است", 409)
        levels = _targets82(p, d["targets"], b.symbol_info(p["symbol"]), b.tick(p["symbol"]))
        if _owner82(b) != owner:
            raise BErr("حساب تغییر کرد", 409)
        plan = dict(ticket=ticket, identity=_identity82(p), left=p["lots"], levels=levels, state="active")
        TARGETS82[k] = plan
        return jsonify(ok=True, plan=plan)


def _target_check82(k, plan, b):
    if plan["state"] == "paused":
        return
    if _owner82(b) != k[:4]:
        plan["state"] = "paused"
        return
    p = _position82(b, k[-1])
    if not p or _identity82(p) != plan["identity"]:
        plan["state"] = "paused"
        return
    if abs(p["lots"]-plan["left"]) > 1e-8:
        if plan["state"] != "waiting" or time.monotonic() > plan["until"]:
            plan["state"] = "paused"
        return
    plan["state"] = "active"
    if guard():
        plan["state"] = "paused"
        return
    line = plan["levels"][0]
    t = b.tick(p["symbol"])
    if not t or abs(time.time()-t["time"]) > 30 or not 0 < t["bid"] <= t["ask"]:
        return
    buy = p["side"] == "B"
    if (t["bid"] < line["price"] if buy else t["ask"] > line["price"]):
        return
    # Invalidate first; no automatic retry after a timeout, rejection or partial execution.
    plan["state"] = "paused"
    if _owner82(b) != k[:4] or guard():
        return
    latest = _position82(b, k[-1])
    if not latest or _identity82(latest) != plan["identity"] or abs(latest["lots"]-plan["left"]) > 1e-8:
        return
    b.close(p["ticket"], line["volume"])
    plan["left"] = round(plan["left"]-line["volume"], 8)
    plan["levels"].pop(0)
    if not plan["levels"]:
        TARGETS82.pop(k,None)
    else:
        plan.update(state="waiting", until=time.monotonic()+12)


def targets_step82():
    with TARGET_LOCK82:
        keys = list(TARGETS82)
    for k in keys:
        b = BACKENDS.get(k[0].lower())
        if b is None:
            continue
        with TARGET_LOCK82:
            plan = TARGETS82.get(k)
            if plan is None:
                continue
            _tl.be = b
            try:
                _target_check82(k, plan, b)
            except Exception:
                plan["state"] = "paused"
                log_once("target82:"+str(k[-1]), "توقف خروج پله‌ای، وضعیت ترمینال را بررسی کنید")
            finally:
                _tl.be = None


def target_loop82():
    while True:
        time.sleep(1)
        if TARGETS82:
            targets_step82()


def background_loop():
    n = 0
    while True:
        time.sleep(1)
        n += 1
        for fn, every in ((trail_step, 1), (autosltp_step, 3), (closes_step, 2), (talerts_step, 2), (_guard_all, 16),
                          (_bridge_health_step, 5), (manage_step, 2)):
            if n % every:
                continue
            try:
                if fn is talerts_step and not TALERTS:
                    continue
                if fn is trail_step and not TRAILS:
                    continue
                fn()
            except Exception:
                log_once("bg:" + fn.__name__, f"خطا در حلقه پس‌زمینه {fn.__name__}")


def _guard_all():
    for b in list(BACKENDS.values()):
        _tl.be = b
        try:
            guard_step()
        finally:
            _tl.be = None


if __name__ == "__main__":
    _ensure_lw()
    for b in BACKENDS.values():
        b.start()
    print("پلتفرم‌های فعال:", ", ".join(k.upper() for k in BACKENDS), "| پیش‌فرض:", DEFAULT.name)
    print("سقف حجم:", MAX_LOT, "| حساب واقعی مجاز:", ALLOW_REAL)
    threading.Thread(target=target_loop82, daemon=True).start()
    threading.Thread(target=background_loop, daemon=True).start()
    threading.Thread(target=ema_loop, daemon=True).start()
    from waitress import serve
    if EA_PORT and EA_PORT != PORT and "mt4" in BACKENDS:
        try:
            print(f"پل روی 127.0.0.1:{PORT} و برای اکسپرت MT4 روی 127.0.0.1:{EA_PORT} گوش می‌دهد")
            serve(app, listen=f"127.0.0.1:{PORT} 127.0.0.1:{EA_PORT}", threads=32)
        except OSError as e:
            print(f"پورت {EA_PORT} در دسترس نیست ({e}). فقط روی {PORT} اجرا می‌شود؛ اکسپرت MT4 کار نخواهد کرد مگر EA_PORT را روی پورت آزاد 80 یا 443 بگذارید.")
            serve(app, host="127.0.0.1", port=PORT, threads=32)
    else:
        serve(app, host="127.0.0.1", port=PORT, threads=32)
