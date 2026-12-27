import express from 'express';
import cors from 'cors';
import webpush from 'web-push';
import fs from 'fs';
import { getHistoricalRates } from 'dukascopy-node';

const KEY = process.env.TD_KEY, PORT = process.env.PORT || 3000, FILE = process.env.ALERTS_FILE || 'alerts.json';
const VAPID_READY = Boolean(process.env.VAPID_PUBLIC && process.env.VAPID_PRIVATE);
// تلگرام سرور فقط با توکن/چت خودِ هر هشدار کار می‌کند؛ برای استفاده از توکن محیطی (TELEGRAM_BOT_TOKEN) باید صریحاً ALLOW_ENV_TELEGRAM=1 بگذارید
const ALLOW_ENV_TG = process.env.ALLOW_ENV_TELEGRAM === '1';
const MAX_ALERTS = 1000;
const log = (...a) => console.log(new Date().toISOString(), ...a);
if (VAPID_READY) {
  webpush.setVapidDetails(process.env.VAPID_SUBJECT || 'mailto:you@example.com', process.env.VAPID_PUBLIC, process.env.VAPID_PRIVATE);
}
process.on('unhandledRejection', e => log('unhandledRejection', e && e.message || e));
process.on('uncaughtException', e => log('uncaughtException', e && e.stack || e));

// ---------- ابزارها ----------
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function fetchJson(url, opts = {}, ms = 15000) {
  const r = await fetch(url, { ...opts, signal: AbortSignal.timeout(ms) });
  let j = null;
  try { j = await r.json(); } catch (e) { /* پاسخ غیر JSON */ }
  return { ok: r.ok, status: r.status, j };
}
const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const q = s => /^[A-Z]{6}$/.test(s) ? s.slice(0, 3) + '/' + s.slice(3) : s;
const validSym = s => typeof s === 'string' && /^[A-Za-z0-9._#\-+]{1,32}$/.test(s);

// محدودکننده‌ی ساده‌ی درخواست (در حافظه) برای مسیرهای گران یا حساس
const buckets = new Map();
function rateLimit(name, max, windowMs) {
  return (req, res, next) => {
    const k = name + '|' + req.ip, now = Date.now();
    let b = buckets.get(k);
    if (!b || now - b.t > windowMs) b = { t: now, n: 0 };
    b.n++; buckets.set(k, b);
    if (b.n > max) return res.status(429).json({ error: 'درخواست‌ها زیاد است؛ کمی بعد دوباره تلاش کنید' });
    next();
  };
}
setInterval(() => { const now = Date.now(); for (const [k, b] of buckets) if (now - b.t > 3600e3) buckets.delete(k); }, 600e3).unref();

// ---------- هشدارها: بارگذاری و ذخیره‌ی امن ----------
let alerts = [];
try { if (fs.existsSync(FILE)) { const a = JSON.parse(fs.readFileSync(FILE, 'utf8')); if (Array.isArray(a)) alerts = a; } }
catch (e) { log('alerts.json خراب است؛ از لیست خالی شروع می‌شود:', e.message); try { fs.renameSync(FILE, FILE + '.corrupt'); } catch (_) {} }
let savingAlerts = false, pendingSave = false;
function save() {
  if (savingAlerts) { pendingSave = true; return; }
  savingAlerts = true;
  const tmp = FILE + '.tmp';
  fs.promises.writeFile(tmp, JSON.stringify(alerts), { encoding: 'utf8', mode: 0o600 })
    .then(() => fs.promises.rename(tmp, FILE))   // نوشتن اتمی: وسط ری‌استارت فایل نصفه نمی‌ماند
    .catch(e => log('ذخیره هشدارها ناموفق:', e.message))
    .finally(() => { savingAlerts = false; if (pendingSave) { pendingSave = false; save(); } });
}
function saveSync() { try { fs.writeFileSync(FILE, JSON.stringify(alerts), 'utf8'); } catch (e) { /* ignore */ } }
for (const sig of ['SIGTERM', 'SIGINT']) process.on(sig, () => { saveSync(); process.exit(0); });

const app = express();
app.disable('x-powered-by');
app.set('trust proxy', 1);   // پشت پروکسی Render/Railway تا IP واقعی کاربر دیده شود
app.use(cors(), express.json({ limit: '256kb' }));
app.use((req, res, next) => { res.set('X-Content-Type-Options', 'nosniff'); next(); });
app.get('/', (_, r) => r.send('ok'));
app.get('/healthz', (_, r) => r.json({ ok: 1, alerts: alerts.length, uptime: Math.round(process.uptime()) }));
app.get('/api/vapid', (_, r) => r.json({ key: VAPID_READY ? process.env.VAPID_PUBLIC : null }));

// ---------- پروکسی Twelve Data (کلید فقط روی سرور) ----------
app.get('/api/candles', rateLimit('candles', 60, 60e3), async (req, res) => {
  try {
    if (!KEY) return res.status(503).json({ message: 'TD_KEY روی سرور تنظیم نشده است' });
    const { symbol, interval = '15min' } = req.query;
    if (!validSym(q(String(symbol || '')).replace('/', '')) || !/^[0-9a-z]{2,8}$/i.test(String(interval))) return res.status(400).json({ message: 'پارامتر نامعتبر' });
    const u = `https://api.twelvedata.com/time_series?symbol=${encodeURIComponent(q(symbol))}&interval=${interval}&outputsize=5000&timezone=UTC&apikey=${KEY}`;
    res.json((await fetchJson(u)).j || { message: 'پاسخ خالی از Twelve Data' });
  } catch (e) { res.status(502).json({ message: e.message }); }
});

// ---------- دیتای تاریخی عمیق: Dukascopy و Binance ----------
const DUKA = { EURUSD:'eurusd', GBPUSD:'gbpusd', USDCAD:'usdcad', USDCHF:'usdchf', USDJPY:'usdjpy', AUDUSD:'audusd', NZDUSD:'nzdusd',
  EURGBP:'eurgbp', EURJPY:'eurjpy', GBPJPY:'gbpjpy', AUDJPY:'audjpy', EURCHF:'eurchf', XAUUSD:'xauusd', XAGUSD:'xagusd',
  YM:'usa30idxusd', NQ:'usatechidxusd', SPX:'usa500idxusd', USOIL:'lightcmdusd' };
const BIN = { BTCUSD:'BTCUSDT', ETHUSD:'ETHUSDT' };
const BI = { m1:'1m', m5:'5m', m15:'15m', m30:'30m', h1:'1h', h4:'4h', d1:'1d' };
const TFS = new Set(['s30', ...Object.keys(BI)]);
// کش با سقف (LRU ساده) تا حافظه‌ی پلن رایگان پر نشود + اشتراک درخواست‌های همزمان یکسان
const cache = new Map(), inflight = new Map(), CACHE_MAX = 16;
function cacheSet(k, rows) { cache.delete(k); cache.set(k, { t: Date.now(), rows }); while (cache.size > CACHE_MAX) cache.delete(cache.keys().next().value); }
async function duka(inst, tf, from, to) {
  if (tf === 's30') { // ساخت کندل ۳۰ ثانیه‌ای از دیتای تیکی
    const t = await getHistoricalRates({ instrument: inst, dates: { from, to }, timeframe: 'tick', format: 'json' });
    const m = new Map();
    for (const k of t) { const b = k.bidPrice, s = Math.floor(k.timestamp / 30000) * 30, c = m.get(s);
      if (!c) m.set(s, [s, b, b, b, b]); else { if (b > c[2]) c[2] = b; if (b < c[3]) c[3] = b; c[4] = b; } }
    return [...m.values()];
  }
  const d = await getHistoricalRates({ instrument: inst, dates: { from, to }, timeframe: tf, format: 'json', priceType: 'bid' });
  return d.map(x => [Math.floor(x.timestamp / 1000), x.open, x.high, x.low, x.close]);
}
async function binance(sym, tf, from, to) {
  const iv = BI[tf === 's30' ? 'm1' : tf] || '15m';
  const step = parseInt(iv, 10) * { m: 60000, h: 3600000, d: 86400000 }[iv.slice(-1)];
  let t = Math.max(+from, +to - 119999 * step), out = [];
  while (t < +to && out.length < 120000) {
    const { ok, status, j: r } = await fetchJson(`https://data-api.binance.vision/api/v3/klines?symbol=${sym}&interval=${iv}&startTime=${t}&limit=1000`);
    if (!ok) throw new Error('Binance HTTP ' + status + (r && r.msg ? ': ' + r.msg : ''));
    if (!Array.isArray(r) || !r.length) break;
    for (const k of r) out.push([k[0] / 1000, +k[1], +k[2], +k[3], +k[4], +k[5] || 0]);
    t = r[r.length - 1][0] + 1;
    if (r.length < 1000) break;
  }
  return out;
}
app.get('/api/history', rateLimit('history', 30, 60e3), async (req, res) => {
  try {
    const symbol = String(req.query.symbol || ''), tf = String(req.query.tf || 'm15');
    if (!TFS.has(tf)) return res.status(400).json({ message: 'تایم‌فریم نامعتبر' });
    let days = Math.min(Math.max(Math.floor(+req.query.days) || 30, 1), 3650);
    if (tf === 's30') days = Math.min(days, 3);
    if (!Object.hasOwn(BIN, symbol) && !Object.hasOwn(DUKA, symbol)) return res.status(404).json({ message: 'symbol not supported' });
    const key = `${symbol}|${tf}|${days}`, hit = cache.get(key);
    if (hit && Date.now() - hit.t < 300000) return res.json(hit.rows);
    let job = inflight.get(key);
    if (!job) {
      job = (async () => {
        const to = new Date(), from = new Date(Date.now() - days * 864e5);
        let rows = BIN[symbol] ? await binance(BIN[symbol], tf, from, to) : await duka(DUKA[symbol], tf, from, to);
        if (rows.length > 120000) rows = rows.slice(-120000);
        cacheSet(key, rows); return rows;
      })().finally(() => inflight.delete(key));
      inflight.set(key, job);
    }
    res.json(await job);
  } catch (e) { res.status(502).json({ message: e.message }); }
});

// ---------- قیمت لحظه‌ای با کش ۸ ثانیه‌ای ----------
const pcache = new Map();
async function tdPrice(sym) {
  const h = pcache.get(sym);
  if (h && Date.now() - h.t < 8000) return h.j;
  const { j } = await fetchJson(`https://api.twelvedata.com/price?symbol=${encodeURIComponent(q(sym))}&apikey=${KEY}`);
  const out = j || { message: 'پاسخ خالی' };
  pcache.set(sym, { t: Date.now(), j: out });
  if (pcache.size > 200) pcache.delete(pcache.keys().next().value);
  return out;
}
app.get('/api/price', rateLimit('price', 120, 60e3), async (req, res) => {
  try {
    const sym = String(req.query.symbol || '');
    if (!KEY) return res.status(503).json({ message: 'TD_KEY روی سرور تنظیم نشده است' });
    if (!validSym(sym)) return res.status(400).json({ message: 'نماد نامعتبر' });
    res.json(await tdPrice(sym));
  } catch (e) { res.status(502).json({ message: e.message }); }
});

// ---------- هشدارهای قیمتی ----------
app.post('/api/alerts', rateLimit('alerts', 30, 60e3), (req, res) => {
  const { id, sub, symbol, price, ref, tgToken, tgChatId } = req.body || {};
  if (!validSym(symbol) || !(+ref > 0) || !Number.isFinite(+ref) || !(+price > 0) || !Number.isFinite(+price) || id == null || String(id).length > 64) return res.status(400).json({ error: 'ورودی نامعتبر' });
  const existing = alerts.find(a => a.id === String(id));
  if (existing) {
    if (existing.symbol === symbol && existing.price === +price) return res.json({ ok: 1, duplicate: true });
    return res.status(409).json({ error: 'شناسهٔ هشدار تکراری است' });
  }
  if (alerts.length >= MAX_ALERTS) return res.status(429).json({ error: 'ظرفیت هشدارهای سرور پر است' });
  if (sub && (typeof sub !== 'object' || typeof sub.endpoint !== 'string' || !sub.endpoint.startsWith('https://'))) return res.status(400).json({ error: 'اشتراک اعلان نامعتبر' });
  alerts.push({ id: String(id), sub: sub || null, symbol, price: +price, up: +price >= +ref, tgToken: tgToken ? String(tgToken).slice(0, 100) : undefined, tgChatId: tgChatId ? String(tgChatId).slice(0, 100) : undefined });
  save(); res.json({ ok: 1 });
});
app.post('/api/alerts/delete', rateLimit('alerts_del', 60, 60e3), (req, res) => {
  alerts = alerts.filter(a => a.id !== String((req.body || {}).id)); save(); res.json({ ok: 1 });
});

// هر ۶۰ ثانیه قیمت نمادهای دارای هشدار را چک می‌کند. پلن رایگان Twelve Data: ۸ درخواست در دقیقه ← نمادها نوبتی بررسی می‌شوند (قبلاً نمادهای بعد از هشتم هیچ‌وقت چک نمی‌شدند)
let rr = 0, checking = false;
async function checkAlerts() {
  if (checking || !KEY) return;
  checking = true;
  try {
    const all = [...new Set(alerts.map(a => a.symbol))];
    if (!all.length) return;
    const n = Math.min(8, all.length), syms = [];
    for (let i = 0; i < n; i++) syms.push(all[(rr + i) % all.length]);
    rr = (rr + n) % all.length;
    for (const s of syms) {
      try {
        const j = await tdPrice(s);
        const p = +j.price; if (!(p > 0) || !Number.isFinite(p)) continue;
        for (const a of alerts.filter(a => a.symbol === s && (a.up ? p >= a.price : p <= a.price))) {
          alerts = alerts.filter(x => x !== a);   // اول حذف کن تا در خطای ارسال، پیام تکراری نرود
          save();
          if (VAPID_READY && a.sub) {
            try { await webpush.sendNotification(a.sub, JSON.stringify({ title: '🔔 ' + s, body: `قیمت به ${a.price} رسید (الان ${p})` })); }
            catch (e) { log('webpush:', e.statusCode || e.message); }
          }
          await sendTelegram(`🔔 <b>هشدار قیمت ${esc(a.symbol)}</b>\nقیمت به ${a.price} رسید! (قیمت فعلی: ${p})`, a.tgToken, a.tgChatId, true);
        }
      } catch (e) { log('alert check', s, e.message); }
      await sleep(300);
    }
  } finally { checking = false; }
}
setInterval(checkAlerts, 60000).unref();

// ---------- اخبار اقتصادی (تقویم هفتگی عمومی) با کش ۳۰ دقیقه‌ای ----------
let NEWS = { t: 0, j: null };
app.get('/api/news', async (req, res) => {
  if (NEWS.j && Date.now() - NEWS.t <= 30 * 60000) return res.json(NEWS.j);
  try {
    const { ok, status, j } = await fetchJson('https://nfs.faireconomy.media/ff_calendar_thisweek.json', { headers: { 'User-Agent': 'Mozilla/5.0' } });
    if (!ok || !Array.isArray(j)) throw new Error('news HTTP ' + status);
    NEWS = { t: Date.now(), j };
    res.json(j);
  } catch (e) {
    if (NEWS.j) return res.json(NEWS.j); // اگر منبع جواب نداد، آخرین دیتای ذخیره‌شده را بده
    res.status(502).json({ error: e.message });
  }
});

// ---------- تحلیل هوش مصنوعی (کلید فقط روی سرور) ----------
// متغیرهای محیطی: AI_PROVIDER (anthropic | openai) ، AI_BASE_URL ، AI_API_KEY ، AI_MODEL
async function callAI(prompt) {
  const prov = (process.env.AI_PROVIDER || 'anthropic').toLowerCase();
  const key = process.env.AI_API_KEY || process.env.ANTHROPIC_API_KEY;
  if (!key) throw new Error('کلید هوش مصنوعی روی سرور تنظیم نشده (AI_API_KEY)');
  if (prov === 'anthropic') {
    const { ok, status, j } = await fetchJson('https://api.anthropic.com/v1/messages', {
      method: 'POST',
      headers: { 'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json' },
      body: JSON.stringify({ model: process.env.AI_MODEL || process.env.ANTHROPIC_MODEL || 'claude-sonnet-5-5', max_tokens: 1800, messages: [{ role: 'user', content: prompt }] })
    }, 120000);
    if (!ok) throw new Error((j && j.error && j.error.message) || ('HTTP ' + status));
    return (j.content || []).map(c => c.text || '').join('\n');
  }
  const base = (process.env.AI_BASE_URL || 'https://api.openai.com/v1').replace(/\/$/, '');
  const url = base.endsWith('/chat/completions') ? base : base + '/chat/completions';
  if (!process.env.AI_MODEL) throw new Error('نام مدل (AI_MODEL) تنظیم نشده');
  const { ok, status, j } = await fetchJson(url, {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + key, 'content-type': 'application/json' },
    body: JSON.stringify({ model: process.env.AI_MODEL, messages: [{ role: 'user', content: prompt }] })
  }, 120000);
  if (!ok) throw new Error((j && j.error && (j.error.message || j.error)) || ('HTTP ' + status));
  return j.choices[0].message.content;
}

app.post('/api/analyze', rateLimit('analyze', 6, 3600e3), async (req, res) => {
  try {
    const { symbol = '', candles = [] } = req.body || {};
    if (!validSym(symbol) || !Array.isArray(candles)) return res.status(400).json({ error: 'ورودی نامعتبر' });
    const last = candles.slice(-150).filter(c => Array.isArray(c) && c.length >= 5 && c.every(x => Number.isFinite(+x)));
    if (last.length < 20) return res.status(400).json({ error: 'کندل کافی ارسال نشده' });
    const news = (NEWS.j || []).filter(e => e.impact === 'High' || e.impact === 'Medium')
      .map(e => `${e.date} | ${e.country} | ${e.impact} | ${e.title} | پیش‌بینی ${e.forecast || '-'} | قبلی ${e.previous || '-'}`).join('\n') || '(خبری در دسترس نیست)';
    const prompt = `تو یک تحلیلگر بازار مالی هستی. به فارسی، کوتاه و شفاف جواب بده و در انتها یادآوری کن که این تحلیل توصیه سرمایه‌گذاری نیست.
نماد: ${symbol}
کندل‌های اخیر (زمان یونیکس ثانیه، open، high، low، close):
${JSON.stringify(last)}
اخبار اقتصادی هفته (High و Medium):
${news}

لطفاً این سه بخش را با عنوان مشخص بنویس:
۱) تحلیل تکنیکال: روند، سطوح حمایت و مقاومت تقریبی، الگوهای مهم، و نظر کلی کوتاه‌مدت.
۲) تحلیل اقتصادی: نگاه روزانه و هفتگی بر اساس اخبار و تاثیرشان روی این نماد.
۳) جمع‌بندی: یک نتیجه کلی و سطوح کلیدی که باید رصد شوند.`;
    res.json({ text: await callAI(prompt) });
  } catch (e) { res.status(502).json({ error: e.message }); }
});

// ---------- ربات تلگرام ----------
let lastTgErr = '';
function normChat(c) {
  c = String(c || '').trim().replace(/^(https?:\/\/)?(t|telegram)\.me\//i, '').replace(/\/$/, '');
  if (c && !/^-?\d+$/.test(c) && !c.startsWith('@')) c = '@' + c;
  return c;
}
function tgExplain(d) {
  const t = String(d || '');
  if (/chat not found/i.test(t)) return 'شناسه یا نام کانال اشتباه است، یا ربات عضو و ادمین کانال نیست (' + t + ')';
  if (/not a member|not enough rights|no rights to send|administrator/i.test(t)) return 'ربات را به‌عنوان Administrator با مجوز Post Messages به کانال اضافه کنید (' + t + ')';
  if (/unauthorized/i.test(t)) return 'توکن ربات اشتباه است (' + t + ')';
  return t;
}
async function sendTelegram(text, token, chatId, viaAlert = false) {
  const useEnv = ALLOW_ENV_TG && viaAlert;   // مسیرهای عمومی هرگز از توکن محیطی استفاده نمی‌کنند (جلوگیری از سوءاستفاده به‌عنوان رله‌ی پیام)
  const tok = token || (useEnv ? process.env.TELEGRAM_BOT_TOKEN : '');
  const cid = normChat(chatId || (useEnv ? process.env.TELEGRAM_CHAT_ID : ''));
  if (!tok || !cid) { lastTgErr = 'توکن ربات یا شناسه چت تنظیم نشده است'; return false; }
  try {
    const r = await fetchJson(`https://api.telegram.org/bot${tok}/sendMessage`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ chat_id: cid, text, parse_mode: 'HTML' })
    }, 15000);
    if (!r.ok) { lastTgErr = tgExplain((r.j && r.j.description) || ('HTTP ' + r.status)); return false; }
    lastTgErr = '';
    return true;
  } catch (e) {
    lastTgErr = 'اتصال سرور به تلگرام ناموفق بود: ' + e.message;
    return false;
  }
}

app.post('/api/telegram/test', rateLimit('tg', 10, 60e3), async (req, res) => {
  const { token, chatId } = req.body || {};
  const ok = await sendTelegram('🔔 <b>تست ربات تلگرام فارکس چارت</b>\nربات با موفقیت وصل شد و آماده ارسال هشدارهاست!', token, chatId);
  if (ok) res.json({ ok: 1 });
  else res.status(400).json({ error: 'ارسال ناموفق: ' + lastTgErr });
});

app.post('/api/telegram/send', rateLimit('tg', 20, 60e3), async (req, res) => {
  const { text, token, chatId } = req.body || {};
  if (typeof text !== 'string' || !text || text.length > 3500) return res.status(400).json({ ok: 0, error: 'متن نامعتبر' });
  const ok = await sendTelegram(text, token, chatId);
  res.json({ ok: ok ? 1 : 0 });
});

app.use((err, req, res, next) => {   // همه‌ی خطاها JSON باشند (اپ پاسخ را JSON می‌خواند)
  if (res.headersSent) return next(err);
  res.status(err.status || 500).json({ error: err.type === 'entity.too.large' ? 'حجم درخواست زیاد است' : (err.message || 'خطای سرور') });
});

const HOST = process.env.HOST || '127.0.0.1';
export const server = app.listen(Number(PORT), HOST, () => log('server on', HOST, server.address().port));
