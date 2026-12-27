/* Forex Chart 81. Use only visible candles and never place orders from this module. */
(()=>{
'use strict';
const read=(key,fallback)=>{try{return JSON.parse(localStorage.getItem(key))??fallback}catch{return fallback}};
const uid=()=>Date.now().toString(36)+Math.random().toString(36).slice(2,9);
const account=()=>JSON.stringify([MT5.pf,MT5.acc?.server,MT5.acc?.login]);
const fmt=n=>Number(n).toLocaleString('en',{maximumFractionDigits:2,minimumFractionDigits:2});
const paint=n=>`<b dir="ltr" style="color:${n<0?'var(--dn)':n>0?'var(--up)':'var(--fg)'}">${fmt(n)}</b>`;
const style=document.createElement('style');style.textContent=`
.p81{padding:0;width:min(94vw,640px);max-width:96vw;max-height:92dvh;background:var(--bg);color:var(--fg);border:1px solid var(--bd);border-radius:16px;direction:rtl;font-size:14px;line-height:1.75;overscroll-behavior:contain}
.p81::backdrop{background:#030918aa}
.p81 header{padding:10px 14px;display:flex;align-items:center;gap:12px;position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--bd);z-index:5}
.p81 article{padding:14px}.p81 button{min-height:38px;white-space:normal}.p81 button:disabled{opacity:.55}
.p81 p,.p81 small{color:var(--mut)}.p81 h4{margin:16px 0 6px;color:var(--ac)}
.p81 label,.pair81{display:flex;align-items:center;justify-content:space-between;gap:8px;margin:6px 0}
.p81 input:not([type=checkbox]),.p81 select{padding:9px;min-width:0;max-width:65%}
.p81 input[type=number]{width:90px;direction:ltr}
.p81 input[type=checkbox]{width:19px;height:19px;accent-color:var(--ac)}
.p81 .primary81{background:var(--ac);color:white;width:100%;margin-top:12px}
.p81 .block81{padding:10px;border:1px solid var(--bd);background:var(--surf);border-radius:10px;margin-bottom:9px;overflow-wrap:anywhere}
.p81 table{border-collapse:collapse;min-width:100%;text-align:right;font-size:12px}
.p81 td,.p81 th{padding:7px;border-bottom:1px solid var(--bd);white-space:nowrap}
.p81 .scroll81{overflow:auto;max-height:290px}
.quad81{display:grid!important;grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:repeat(2,minmax(0,1fr));gap:2px;background:var(--bd);direction:ltr}
.quad81>#chart,.quad81>#second-chart,.q81{position:relative;min-width:0!important;min-height:0!important;width:100%!important;height:100%!important;max-height:none!important;max-width:none!important;background:var(--bg);overflow:hidden}
.quad81 #grip,.quad81 #second-chart [role=status]:not(.warn81):not(.label82){display:none!important}
.quad81 #second-chart>div:first-child,.q81>div:first-child{position:absolute;inset:0!important}
.quad81 select{position:absolute;top:4px!important;left:4px!important;font-size:11px;padding:4px;z-index:6}
.q81 small{position:absolute;top:36px;left:6px;background:var(--bg);z-index:5;pointer-events:none}
@media(max-width:700px){
 .quad81 #srcb{width:auto!important;max-width:92%!important;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;direction:rtl;font-size:9px!important;top:3px!important;left:2px!important}
 .quad81 #info,.quad81 #qlsF,.quad81 button[aria-label="عکس چارت"],.quad81 button[aria-label="قفل برنامه"]{display:none!important}
 .quad81 #chart>div:has(>button[aria-label="دو چارت"]){left:auto!important;right:5px!important}
 .quad81 button[aria-label="دو چارت"]{width:32px!important;height:32px!important}
 .quad81 #second-chart [role=status].warn81{display:block!important;top:42px!important;max-width:90%;font-size:10px}
}
.blind81{width:100vw;max-width:100vw;height:100dvh;max-height:100dvh;border:0;border-radius:0;margin:0}
.blind81[open]{display:flex;flex-direction:column;padding:env(safe-area-inset-top) 0 env(safe-area-inset-bottom)}
.blind81 article{flex:1;display:flex;flex-direction:column;min-height:0;padding:6px}
.blind81 .controls81{display:flex;flex-wrap:wrap;justify-content:center;gap:6px;margin:5px}
.blind81 .controls81 input{width:64px!important;padding:4px!important}
`;document.head.append(style);
function sheet(title,html){
 const o=document.createElement('dialog');o.className='p81';
 o.innerHTML=`<header><button aria-label="بستن">×</button><b>${esc(title)}</b></header><article>${html}</article>`;
 document.body.append(o);o.querySelector('header button').onclick=()=>o.close();
 o.onclose=()=>o.remove();o.onkeydown=e=>e.stopPropagation();o.showModal();return o;
}
const chk=(k,l,v)=>`<label>${l}<input id="${k}" type="checkbox" ${v?'checked':''}></label>`;
const field=(k,l,v='',type='text')=>`<label>${l}<input id="${k}" type="${type}" maxlength="240" value="${esc(v)}"></label>`;
function workspaces(){
 const list=read('fx_spaces81',[]),items=[{id:'',name:'اصلی'},...(Array.isArray(list)?list:[]).filter(a=>a&&/^[a-z0-9]{1,40}$/.test(a.id))];
 const o=sheet('محیط‌های تحلیلی · Workspace',`<p>نماد، بازه، چیدمان، رسم‌ها، اندیکاتورها و تنظیمات نمودار جدا هستند. حساب، ژورنال و پل مشترک‌اند. تغییر محیط صفحه را دوباره بارگیری می‌کند.</p>
 ${items.map((w,i)=>`<div class="block81 pair81"><b>${esc(w.name)}</b><button data-w="${i}" ${w.id===space81?'disabled':''}>${w.id===space81?'فعال':'ورود'}</button></div>`).join('')}
 ${field('wsName81','نام محیط جدید')}${chk('wsClone81','کپی محیط فعلی',false)}
 <button class="primary81" id="wsNew81">ساخت و ورود</button><p role="status"></p>`);
 function go(i){
  const warn=m=>o.querySelector('[role=status]').textContent=m;
  if(rp.on||LOADING||ORDBUSY||DRAFT)return warn('ابتدا Replay یا پیش‌نویس سفارش را ببندید و منتظر پایان بارگیری بمانید.');
  if(!saveState())return warn('ذخیرهٔ محیط فعلی ممکن نشد.');
  if(SRCL==='CSV'&&!confirm('برای برگشت به دادهٔ فایل باید آن را دوباره وارد کنید. ادامه می‌دهید؟'))return;
  let id=items[i]?.id;
  try{
   if(i<0){
    const name=$('wsName81').value.trim().slice(0,50);
    if(!name||items.some(x=>x.name===name))return warn('نام جدید و غیرتکراری وارد کنید.');
    id=uid();const changes={fx_spaces81:JSON.stringify([...items.slice(1),{id,name}])};
    const prefix=ws81('fx_');
    if($('wsClone81').checked)for(const k of Object.keys(localStorage)){
      const suffix=k.slice(prefix.length);
      if(k.startsWith(prefix)&&/^(s_.+|state|set|gdr|tf2|split|split_w|split_h|ov|adr|pivots|analysis81|sessions82|quad81)$/.test(suffix))
        changes['fx_w81_'+id+'_'+suffix]=localStorage.getItem(k);
    }
    writeBackup(changes);
   }
   localStorage.setItem('fx_active81',id);o.close();location.reload();
  }catch{warn('فضای ذخیره‌سازی در دسترس نیست')}
 }
 o.querySelectorAll('[data-w]').forEach(b=>b.onclick=()=>go(+b.dataset.w));$('wsNew81').onclick=()=>go(-1);
}
const wrap=$('chart').parentNode,extras=[];
let quad=false,frame=0;
function stopQuad(){
 quad=false;window.symbolTwo82="";window.refreshSplit?.();wrap.classList.remove('quad81');
 for(const e of extras){e.req?.abort();e.chart.remove();e.box.remove()}
 extras.length=0;localStorage.removeItem(ws81('fx_quad81'));
}
function quadStart(config={}){
 if(quad){stopQuad();return}
 window.symbolTwo82=config.s2||"";window.split81(true);quad=true;wrap.classList.add('quad81');
 for(const i of [3,4]){
   const box=document.createElement('div');box.className='q81';box.id='chart81'+i;
   const opts=['m1','m5','m15','m30','h1','h4','d1'];
   box.innerHTML=`<div></div><select aria-label="بازه نمودار ${i}">${opts.map(k=>'<option value="'+k+'">'+k.toUpperCase()+'</option>').join('')}</select><small></small>`;
   wrap.append(box);
   const select=box.querySelector('select');select.value=opts.includes(config[i])?config[i]:i===3?'h1':'d1';
   const ch=LightweightCharts.createChart(box.firstChild,{...themeOpts(),autoSize:true,localization:chart.options().localization,timeScale:{timeVisible:true,tickMarkFormatter:chart.options().timeScale.tickMarkFormatter}});
   const series=ch.addCandlestickSeries();
   extras.push({symbol:config["s"+i]||"",chart:ch,series,box,select,note:box.lastChild});
   select.onchange=()=>{remember();refresh()};
 }
 function remember(){localStorage.setItem(ws81('fx_quad81'),JSON.stringify(Object.assign({s2:window.symbolTwo82},Object.fromEntries(extras.flatMap((x,i)=>[[i+3,x.select.value],["s"+(i+3),x.symbol]])))))}
 remember();refresh();
}
async function loadExtra(e){
 const t=e.select.value,live=MT5.ok&&LIVEMODE()&&!rp.on,symbol=e.symbol||MT5S(SYM),k=[symbol,SYM,t,LOADSEQ,connectionId,live,rp.on,SRCL].join('/');
 const changed=e.k!==k;
 if(changed||LOADING){e.req?.abort();e.req=null;e.k=k;e.series.setData([]);e.note.textContent='…';e.fit=true}
 if(LOADING||e.req)return;
 const ctrl=e.req=new AbortController();
 try{
   let rows,pf=candles.options().priceFormat;
   if(live){
     const result=await mtS('/api/candles?symbol='+encodeURIComponent(symbol)+'&tf='+t+'&n=500',ctrl.signal);
     if(ctrl.signal.aborted||e.k!==k||rp.on||!MT5.ok||LOADING)return;
     const digits=result.digits??Math.max(0,...result.rows.slice(-50).map(r=>String(r[4]).split(".")[1]?.length||0));pf={type:"price",precision:digits,minMove:10**-digits};rows=result.rows.map(([time,open,high,low,close])=>({time,open,high,low,close}));
   }else{
     if(TFS[t]<baseSec||TFS[t]%baseSec){e.note.textContent='بازهٔ بزرگ‌تر انتخاب کنید';return}
     rows=resample(TFS[t],rp.on?rp.i+1:base.length).slice(-600);
   }
   e.chart.applyOptions(themeOpts());e.series.applyOptions({priceFormat:pf,...{upColor:SET.up||css('--up'),downColor:SET.dn||css('--dn'),borderVisible:false}});
   e.series.setData(rows);e.note.textContent=rows.length?(live?symbol:SYM):'بدون داده';if(e.fit){e.chart.timeScale().scrollToRealTime();e.fit=false}
 }catch{if(!ctrl.signal.aborted)e.note.textContent='خطای دریافت'}
 finally{if(e.req===ctrl)e.req=null}
}
function refresh(){
 if(frame)return;frame=requestAnimationFrame(()=>{frame=0;if(quad)extras.forEach(loadExtra);recalc()});
}
setInterval(()=>{if(!document.hidden&&quad&&MT5.ok&&!rp.on)extras.forEach(loadExtra)},6000);
function rules(p){return $(p+'wk')?{weekly_on:$(p+'wk').checked,weekly_pct:+$(p+'pct').value,streak_on:$(p+'ls').checked,streak_n:+$(p+'n').value,pause_minutes:+$(p+'pause')?.value||0}:{}}
function gate(){
 const active=!!localStorage.lk_trade81;
 const o=sheet('تأیید جداگانهٔ سفارش واقعی',`<p>برای هر سفارش جدید دستی بازار یا پندینگ در حساب واقعی، بعد از تأیید جزئیات باید تأیید دستگاه را هم انجام دهید. این تنظیم محلی است. خروج، تغییر حدها، سفارش‌های قبلی و ربات‌های سرور مستقل‌اند.</p><p>روش تأیید را دستگاه تعیین می‌کند. در مرورگر به HTTPS یا localhost نیاز دارید. در صورت از دست دادن دسترسی به حسگر، این روش ممکن است در دسترس نباشد.</p><button id="gate81" class="primary81">${active?'تأیید و غیرفعال‌کردن':'ثبت و فعال‌کردن'}</button><p role="status"></p>`);
 const b=$('gate81');b.onclick=async()=>{
  b.disabled=true;
  try{
   const data=await tradeIdentity81(!active);
   if(!o.open||$('lk'))return;
   if(active)localStorage.removeItem('lk_trade81');else localStorage.setItem('lk_trade81',data);
   o.close();flash(active?'قفل سفارش غیرفعال شد':'تأیید مستقل سفارش فعال شد');
  }catch{o.querySelector('[role=status]').textContent='تأیید لغو شد یا دستگاه پشتیبانی نمی‌کند. تنظیم قبلی حفظ شد.'}
  finally{b.disabled=false}
 };
}
// Confirm a swing only after its right flank has closed. Labels are stamped on the break.
const defaults={structure:false,fvg:false,ob:false,levels:false,n:3,gap:1,depth:12,wick:false,body:false,max:10};
let cfg={...defaults,...read(ws81('fx_analysis81'),{})};
const limit=(v,min,max)=>Math.min(max,Math.max(min,Number(v)||min));
function analyze(data,c,unit){
 const n=Math.floor(limit(c.n,1,25)),depth=Math.floor(limit(c.depth,1,100)),gap=limit(c.gap,0,5000)*unit;
 let bias=0,hi,lo;
 const breaks=[],zones=[],levels=[];
 for(let i=0;i<data.length;i++){
  const bar=data[i],p=i-n;
  if(p>=n){
   const b=data[p];let top=true,bot=true;
   for(let j=p-n;j<=i;j++)if(j!==p){
    if(data[j].high>=b.high)top=false;
    if(data[j].low<=b.low)bot=false;
   }
   if(top){hi={price:b.high,time:b.time,confirmed:bar.time,dir:1};levels.push(hi)}
   if(bot){lo={price:b.low,time:b.time,confirmed:bar.time,dir:-1};levels.push(lo)}
  }
  for(const a of levels)if(!a.end&&(a.dir>0?bar.high>a.price:bar.low<a.price))a.end=bar.time;
  if(levels.length>120)levels.shift();
  for(const z of zones)if(!z.end&&i>z.i){
    if(z.kind==='FVG'?(z.dir>0?bar.low<=z.low:bar.high>=z.high):(z.dir>0?bar.close<z.low:bar.close>z.high))z.end=bar.time;
  }
  if(i>=2&&c.fvg){
   const prev=data[i-2];
   const up=bar.low>prev.high,down=bar.high<prev.low;
   if(up||down){
    const high=up?bar.low:prev.low,low=up?prev.high:bar.high;
    if(high-low+1e-12>=gap)zones.push({kind:'FVG',i,time:bar.time,dir:up?1:-1,low,high});
   }
  }
  const up=hi&&(c.wick?bar.high:bar.close)>hi.price,down=lo&&(c.wick?bar.low:bar.close)<lo.price;
  if(up&&down){hi=lo=null;continue}
  if(up||down){
   const dir=up?1:-1,level=up?hi:lo;
   breaks.push({kind:bias&&bias!==dir?'CHoCH':'BOS',dir,time:bar.time,price:level.price,start:level.time});
   bias=dir;if(up)hi=null;else lo=null;
   if(c.ob)for(let j=i-1;j>=Math.max(0,i-depth);j--){
    const b=data[j];if((b.close-b.open)*dir>=0)continue;
    zones.push({kind:'OB',dir,i,time:bar.time,origin:b.time,high:c.body?Math.max(b.open,b.close):b.high,low:c.body?Math.min(b.open,b.close):b.low});break
   }
  }
  if(zones.length>150)zones.splice(0,zones.length-150);
 }
 const count=Math.floor(limit(c.max,1,40));
 return {breaks:breaks.slice(-count),zones:zones.filter(z=>!z.end).slice(-count),levels:levels.filter(l=>!l.end).slice(-count)};
}
let analysis,signature='',redraw;
function recalc(){
 if(!(cfg.structure||cfg.fvg||cfg.ob||cfg.levels)||D.length<3||LOADING){analysis=null;signature='';redraw?.();return}
 const b=D.at(-2),k=[SYM,LOADSEQ,tf,D.length,b.time,b.high,b.low,b.close,D[0].time,rp.on].join('|');
 if(k===signature)return;
 signature=k;analysis=analyze(D.slice(-2501,-1),cfg,pip());redraw?.();
}
const overlay={attached(p){redraw=p.requestUpdate},detached(){redraw=null},updateAllViews(){},paneViews:()=>[{
 zOrder:()=>'normal',renderer:()=>({draw:target=>{
  if(!analysis||LOADING)return;
  target.useMediaCoordinateSpace(({context:g,mediaSize:{width:w,height:h}})=>{
   const x=t=>chart.timeScale().timeToCoordinate(t),y=v=>candles.priceToCoordinate(v);
   const compact=w<230,used=[];
   function label(text,a,b){
    if(b<10||b>h||a<0||a>w)return;
    const left=Math.max(1,Math.min(w-g.measureText(text).width-1,a));
    if(used.some(([i,j])=>Math.abs(i-left)<55&&Math.abs(j-b)<14))return;
    used.push([left,b]);g.fillText(text,left,b)
   }
   g.save();g.font='bold 11px sans-serif';g.direction='ltr';g.textAlign='left';
   for(const z of analysis.zones.slice(compact?-3:0).reverse()){
    const a=x(z.time),b=y(z.high),bottom=y(z.low);if(a==null||a>w||b==null||bottom==null)continue;
    const color=z.kind==='OB'?(z.dir>0?'#0891b2':'#a855f7'):(z.dir>0?'#16a34a':'#e04b65');
    g.fillStyle=g.strokeStyle=color;g.globalAlpha=.12;g.fillRect(a,b,w-a,Math.max(1,bottom-b));
    g.globalAlpha=.65;g.strokeRect(a,b,w-a,Math.max(1,bottom-b));g.globalAlpha=1;
    label(z.kind+(z.dir>0?' +':' −'),Math.max(2,a+3),b+11);
   }
   if(cfg.levels)for(const l of analysis.levels.slice(compact?-3:0).reverse()){
    const a=x(l.confirmed),b=y(l.price);if(a==null||b==null)continue;
    g.strokeStyle=g.fillStyle=l.dir>0?'#d97706':'#0284c7';g.setLineDash([3,5]);g.beginPath();g.moveTo(a,b);g.lineTo(w,b);g.stroke();
    label(l.dir>0?'BSL':'SSL',w-28,b-3);
   }
   if(cfg.structure)for(const l of analysis.breaks.slice(compact?-3:0).reverse()){
    const a=x(l.start),b=y(l.price),end=x(l.time);if(a==null||end==null||end<0||b==null)continue;
    g.strokeStyle=g.fillStyle=l.dir>0?css('--up'):css('--dn');g.setLineDash([4,2]);g.beginPath();g.moveTo(a,b);g.lineTo(end,b);g.stroke();
    label(l.kind+(l.dir>0?' ↑':' ↓'),Math.max(0,end-26),b+(l.dir>0?-4:13));
   }
   g.restore();
  });
 }})
}]};
candles.attachPrimitive(overlay);
function setup(){
 const o=sheet('ساختار و نواحی بازار',`
 ${chk('s81','شکست و تغییر جهت · BOS / CHoCH',cfg.structure)}
 ${chk('l81','نقدینگی احتمالی بالای سقف و زیر کف',cfg.levels)}
 ${field('n81','تعداد کندل تأیید در هر طرف',cfg.n,'number')}
 ${chk('wick81','شکست با سایه به‌جای بسته‌شدن',cfg.wick)}
 ${chk('fvg81','شکاف سه کندلی · FVG',cfg.fvg)}
 ${field('gap81','حداقل شکاف به پیپ',cfg.gap,'number')}
 ${chk('ob81','آخرین کندل مخالف پیش از شکست · OB',cfg.ob)}
 ${field('depth81','حداکثر کندل جست‌وجو',cfg.depth,'number')}
 ${chk('body81','فقط بدنهٔ کندل برای OB',cfg.body)}
 ${field('max81','حداکثر نمایش هر گروه',cfg.max,'number')}
 <p>تا ۲۵۰۰ کندل قبل از آخرین کندل نمایش‌داده‌شده بررسی می‌شوند. نواحی از زمان تأیید ظاهر می‌شوند. سطوح نقدینگی تخمینی هستند.</p>
 <button class="primary81" id="apply81">اعمال روی چارت اصلی</button>`);
 $('apply81').onclick=()=>{
  cfg={structure:$('s81').checked,levels:$('l81').checked,fvg:$('fvg81').checked,ob:$('ob81').checked,wick:$('wick81').checked,body:$('body81').checked,
   n:Math.floor(limit($('n81').value,1,25)),gap:limit($('gap81').value,0,5000),depth:Math.floor(limit($('depth81').value,1,100)),max:Math.floor(limit($('max81').value,1,40))};
  localStorage.setItem(ws81('fx_analysis81'),JSON.stringify(cfg));signature='';recalc();o.close()
 };
}
let lastTick=null,simAlerts=new Map(),run='',blind=null;
function newRun(){
 run=new Date().toISOString().slice(0,19).replace('T',' ')+' · '+uid().slice(-4);
 simAlerts=new Map();lastTick=null;observed=null;
}
function alerts(){
 const items=DR.items.filter(d=>['trend','rect'].includes(d.k)&&d.t2!=null);
 const o=sheet('هشدار روی ابزار رسم',`<p>${rp.on?'تمرینی، فقط در همین دوره':'زنده، هنگام اجرای برنامه روی همین نماد'} · هر هشدار یک‌بار اجرا می‌شود. خط و مستطیل به سمت راست ادامه می‌یابند. برای فعال‌سازی دوباره تیک بزنید.</p>
 ${items.map((d,i)=>chk('al81'+i,(d.k==='trend'?'خط روند':'ورود به مستطیل')+' '+(i+1)+' · <bdi>'+Number(d.p1).toFixed(DEC)+' → '+Number(d.p2).toFixed(DEC)+'</bdi>',rp.on?simAlerts.get(d)??d.alert81:d.alert81)).join('')||'<p>ابتدا خط روند یا مستطیل رسم کنید.</p>'}
 <button class="primary81" id="alertsSave81">ذخیره</button>`);
 $('alertsSave81').onclick=()=>{
  items.forEach((d,i)=>{const on=$('al81'+i).checked;if(rp.on)simAlerts.set(d,on);else d.alert81=on});
  if(!rp.on){saveState();if(items.some(d=>d.alert81)&&window.Notification?.permission==='default')Notification.requestPermission().catch(()=>{})}
  o.close();
 };
}
function touched(d,a,b){
 if(b.time<Math.min(d.t1,d.t2))return false;
 if(d.k==='rect'){
  const lo=Math.min(d.p1,d.p2),hi=Math.max(d.p1,d.p2);
  return (a.close<lo||a.close>hi||a.time<Math.min(d.t1,d.t2))&&Math.max(a.close,b.high)>=lo&&Math.min(a.close,b.low)<=hi;
 }
 if(d.k!=='trend'||d.t1===d.t2)return false;
 const line=t=>d.p1+(d.p2-d.p1)*(t-d.t1)/(d.t2-d.t1);
 const prev=a.close-line(a.time),p=line(b.time);
 return (b.low<=p&&b.high>=p)||(a.time>=Math.min(d.t1,d.t2)&&prev*(b.close-p)<=0);
}
function watch(a,b,sim){
 if(!sim){
   if(lastTick?.sym===SYM&&lastTick.seq===LOADSEQ)a=lastTick;
   lastTick={...b,sym:SYM,seq:LOADSEQ};
 }
 for(const d of DR.items){
  if(!(sim?simAlerts.get(d)??d.alert81:d.alert81)||!touched(d,a,b))continue;
  if(sim)simAlerts.set(d,false);else{d.alert81=false;saveState()}
  const text=(sim?'Replay · ':'')+SYM+' · '+(d.k==='trend'?'برخورد با خط روند':'ورود به مستطیل')+' · '+b.close.toFixed(DEC);
  flash('🔔 '+text);
  try{navigator.vibrate?.([140,90,140]);if(!sim&&window.Notification?.permission==='granted')new Notification(text)}catch{}
 }
}
// Private gallery. Keep only the newest 120 captures, separate from synced JSON.
let dbPromise,observed=null;
function db(){
 if(!dbPromise)dbPromise=new Promise((ok,no)=>{
  const r=indexedDB.open('forex-chart-photos81',1);r.onupgradeneeded=()=>r.result.createObjectStore('photos',{keyPath:'id',autoIncrement:true});
  r.onerror=()=>no(r.error);r.onsuccess=()=>ok(r.result);
 }).catch(e=>{dbPromise=null;throw e});
 return dbPromise;
}
async function storeShot(mode,payload){
 const data=await db();
 return new Promise((ok,no)=>{
  const tx=data.transaction('photos',mode==='read'?'readonly':'readwrite'),st=tx.objectStore('photos');
  let result;
  if(mode==='read'){const r=st.getAll();r.onsuccess=()=>result=r.result.reverse()}
  if(mode==='add'){st.add(payload);let count=0;const r=st.openKeyCursor(null,'prev');r.onsuccess=()=>{
    const c=r.result;if(!c)return;if(++count>120)st.delete(c.key);c.continue()
  }}
  if(mode==='delete')st.delete(payload);
  tx.oncomplete=()=>ok(result);tx.onabort=()=>no(tx.error);tx.onerror=()=>no(tx.error);
 });
}
function capture(id,event,source,price){
 if(localStorage.autoPic81!=='1')return;
 try{
  const c=(blind?.ch||chart).takeScreenshot(),g=c.getContext('2d');
  if(!c.width||!c.height)throw Error();
  const sym=SYM,tfName=tfLabel(),when=Date.now(),acct=source==='Replay'?'':account();
  const title=[sym,tfName,source,event,Number(price).toFixed(DEC)].join(' · ');
  const ratio=c.width/Math.max(1,(blind?.el||$('chart')).clientWidth);
  g.font='bold '+Math.round(12*ratio)+'px sans-serif';g.direction='ltr';g.textAlign='left';
  g.fillStyle=css('--bg');g.fillRect(0,0,c.width,24*ratio);g.fillStyle=css('--fg');g.fillText(title,5*ratio,16*ratio,c.width-8*ratio);
  c.toBlob(blob=>{
    if(!blob){flash('ذخیرهٔ عکس ممکن نشد');return}
    storeShot('add',{trade:String(id),event,source,when,sym,acct,blob,title}).catch(()=>flash('فضای ذخیرهٔ عکس را بررسی کنید'));
  },'image/jpeg',.88);
 }catch{flash('عکس چارت ثبت نشد')}
}
function entry(p){
 p.run81=run;p.shot81=uid();
 if(rp.i!==D.at(-1)?.li)rp.snap81=[...(rp.snap81||[]),[p.shot81,'ورود','Replay',p.entry]];
 else capture(p.shot81,'ورود','Replay',p.entry);
}
function exit(p,price,why){
 const args=[p.shot81,'خروج '+why,'Replay',price];
 if(rp.i!==D.at(-1)?.li)rp.snap81=[...(rp.snap81||[]),args];else capture(...args)
}
function afterStep(){
 if(blind&&!blind.el.isConnected)blind=null;
 blind?.draw();
 for(const args of rp.snap81||[])capture(...args);rp.snap81=[];
}
function positions(ps){
 if(!Array.isArray(ps)||localStorage.autoPic81!=='1'||rp.on||LOADING||!LIVEMODE()){observed=null;return}
 const key=[account(),connectionId,SYM,LOADSEQ].join('/'),cur=new Map(ps.filter(p=>p.symbol===MT5S(SYM)).map(p=>[p.ticket,p]));
 if(observed?.key===key){
  for(const [id,p] of cur){
   const old=observed.cur.get(id);
   if(!old||p.side!==old.side||p.lots>old.lots)capture(p.identifier||id,'ورود '+id,'MT',p.price);
   if(old&&(old.side!==p.side||p.lots<old.lots))capture(old.identifier||id,'خروج '+id,'MT',p.current);
  }
  for(const [id,p] of observed.cur)if(!cur.has(id))capture(p.identifier||id,'خروج '+id,'MT',MT5.tick?.[p.side==='B'?'bid':'ask']??p.current);
 }
 observed={key,cur};
}
async function gallery(trade=null,acct=''){
 const o=sheet('تصاویر معاملات',chk('photos81','ثبت خودکار ورود و خروج',localStorage.autoPic81==='1')+
 '<p>۱۲۰ عکس آخر فقط روی این دستگاه می‌ماند. برای متاتریدر، تغییر حجم یا وضعیت در چارت زندهٔ نماد فعال باید در زمان باز بودن برنامه دیده شود. قیمت عکس خروج متاتریدر آخرین قیمت مشاهده‌شده است.</p><div id="pics81">در حال بارگیری…</div>');
 const box=o.querySelector('#pics81'),urls=[];
 o.addEventListener('close',()=>urls.forEach(u=>URL.revokeObjectURL(u)));
 $('photos81').onchange=e=>{localStorage.autoPic81=e.target.checked?'1':'0';observed=null};
 try{
  const pics=(await storeShot('read')).filter(p=>trade===null||p.trade===String(trade)&&p.acct===acct);
  if(!o.open)return;box.textContent=pics.length?'':'هنوز عکسی ثبت نشده است.';
  for(const p of pics){
   const item=document.createElement('div'),url=URL.createObjectURL(p.blob);urls.push(url);
   item.className='block81';item.innerHTML=`<bdi>${esc(p.title)}</bdi><p>${new Date(p.when).toLocaleString('fa-IR')}</p><img loading="lazy" style="width:100%" alt="چارت" src="${url}"><div class="pair81"><button>ذخیرهٔ عکس</button><button>حذف</button></div>`;
   const [save,remove]=item.querySelectorAll('button');
   save.onclick=async()=>{
    const name='trade-'+p.when+'-'+p.id+'.jpg';
    try{
     if(window.Capacitor?.isNativePlatform?.()){
      const reader=new FileReader();reader.onload=async()=>{try{const P=Capacitor.Plugins,f=await P.Filesystem.writeFile({path:name,data:reader.result.split(',')[1],directory:'CACHE'});await P.Share.share({files:[f.uri]})}catch{}};reader.readAsDataURL(p.blob);
     }else{const a=document.createElement('a');a.href=url;a.download=name;a.click()}
    }catch{flash('ذخیره نشد')}
   };
   remove.onclick=async()=>{if(confirm('عکس حذف شود؟')){await storeShot('delete',p.id);item.remove();URL.revokeObjectURL(url)}};
   box.append(item)
  }
 }catch{box.textContent='فضای ذخیرهٔ مرورگر در دسترس نیست.'}
}
function editTrade(t,data,write){
 const o=sheet('جزئیات معامله · '+t.sym,`<div class="block81 pair81">${esc(t.side)} · ${paint(t.net)}<button id="linked81">تصاویر</button></div>
 ${field('strat81','استراتژی',data.strategy81)}${field('cause81','دلیل ورود',data.reason81)}
 ${field('mood81','وضعیت روانی',data.mood81)}${field('mistake81','اشتباه یا نقض قانون',data.error81)}
 <label>یادداشت<textarea id="nt81" style="width:64%;height:100px;background:var(--bg);color:var(--fg)">${esc(data.note)}</textarea></label>
 <small>برای مقایسه، نام یکسان وارد کنید. اگر اشتباهی ثبت نشده، فیلد اشتباه را خالی بگذارید.</small>
 <button class="primary81" id="saveMeta81">ذخیره در ژورنال</button>`);
 $('linked81').onclick=()=>gallery(t.rp?t.rp.shot81||'-':t.id,t.acct81||'');
 $('saveMeta81').onclick=()=>{
  const text=id=>$(id).value.trim();
  write({note:text('nt81'),strategy81:text('strat81'),reason81:text('cause81'),mood81:text('mood81'),error81:text('mistake81')});o.close()
 };
}
function reportData(rows,meta){
 const iran=t=>new Date((t+12600)*1000),iso=d=>d.toISOString().slice(0,10);
 const monday=t=>{const d=iran(t.ct);d.setUTCDate(d.getUTCDate()-(d.getUTCDay()+6)%7);return iso(d)};
 function group(fn,subset=rows){
  const map=new Map();
  for(const t of subset){
   const name=fn(t)||'بدون برچسب';if(!map.has(name))map.set(name,[]);map.get(name).push(t)
  }
  return [...map].map(([label,list])=>({label,...jStats(list,0)})).sort((a,b)=>b.net-a.net)
 }
 const recent=a=>a.sort((x,y)=>y.label.localeCompare(x.label));
 const tagged=rows.filter(t=>meta(t).error81);
 const hour=group(t=>String(iran(t.ot).getUTCHours()).padStart(2,'0')+':00',rows.filter(t=>t.ot>0));
 const reports=[
  ['استراتژی',group(t=>meta(t).strategy81)],
  ['هفته از دوشنبه',recent(group(monday))],
  ['ماه میلادی',recent(group(t=>iso(iran(t.ct)).slice(0,7)))],
  ['ساعت ورود',hour],['اشتباه ثبت‌شده',group(t=>meta(t).error81,tagged)],
  ['وضعیت روانی',group(t=>meta(t).mood81,rows.filter(t=>meta(t).mood81))],
  ['دلیل ورود',group(t=>meta(t).reason81,rows.filter(t=>meta(t).reason81))]
 ];
 if(rows.some(t=>t.rp))reports.unshift(['دورهٔ Replay · شروع UTC',recent(group(t=>t.rp?.run81||'قدیمی'))]);
 return {reports,hour,tagged};
}
function review(rows,st,src,meta){
 const {reports,hour,tagged}=reportData(rows,meta);
 let peak=0;const dd=st.curve.map(({v})=>{peak=Math.max(v,peak);return v-peak});
 function graph(a,color){
  const min=Math.min(0,...a),range=Math.max(.0000001,Math.max(0,...a)-min);
  const pts=a.map((v,i)=>[i*320/(a.length-1),69-63*(v-min)/range].join(',')).join(' ');
  return `<svg width="100%" height="76" viewBox="0 0 320 76" preserveAspectRatio="none"><polyline points="${pts}" stroke="${color}" fill="none" stroke-width="2"/></svg>`
 }
 const m=reports.find(r=>r[0]==='اشتباه ثبت‌شده')[1].slice().sort((a,b)=>b.n-a.n)[0];
 const o=sheet('گزارش عملکرد · '+(src==='rp'?'Replay':'حساب'),`
 <p>${rows.length} معاملهٔ فیلترشده · تاریخ خروج به وقت ایران. ساعت ورود فقط برای سوابق دارای زمان ورود است. خروج‌های جزئی تمرین جدا محاسبه می‌شوند.</p>
 ${hour.length?`<div class="block81">بهترین ساعت ورود بر اساس خالص <bdi>${hour[0].label}</bdi> · ${paint(hour[0].net)} · ${hour[0].n} معامله
 ${hour.length>1?`<br>ضعیف‌ترین ساعت <bdi>${hour.at(-1).label}</bdi> · ${paint(hour.at(-1).net)} · ${hour.at(-1).n} معامله`:''}</div>`:''}
 <div class="block81">رشد تجمعی از صفر ${paint(st.net)}${graph(st.curve.map(p=>p.v),'var(--ac)')}افت از بالاترین نقطه ${paint(-st.dd)}${graph(dd,'var(--dn)')}</div>
 <h4>مرور اشتباهات</h4>
 <div class="block81">${m?`پرتکرارترین مورد «${esc(m.label)}» در ${m.n} خروج با نتیجهٔ خالص ${paint(m.net)} ثبت شده است. مجموع موارد برچسب‌خورده ${tagged.length} است.`:'برای تحلیل، روی ردیف معامله بزنید و اشتباه را ثبت کنید.'}
 <br>طولانی‌ترین رشتهٔ زیان ${st.ml} · میانگین باخت ${paint(-st.avgL)} · میانگین برد ${paint(st.avgW)}
 <small>این داده‌ها علت ضرر یا سود را اثبات نمی‌کنند.</small></div>
 ${reports.filter(([,a])=>a.length).map(([label,a])=>`<h4>${label}</h4><div class="scroll81"><table><thead><tr><th>گروه</th><th>تعداد</th><th>خالص</th><th>برد ٪</th><th>PF</th><th>افت</th><th>امید</th></tr></thead><tbody>${a.map(r=>`<tr><td dir="auto">${esc(r.label)}</td><td>${r.n}</td><td>${paint(r.net)}</td><td>${r.wr.toFixed(1)}</td><td>${isFinite(r.pf)?r.pf.toFixed(2):'∞'}</td><td>${paint(-r.dd)}</td><td>${paint(r.exp)}</td></tr>`).join('')}</tbody></table></div>`).join('')}
 <button class="primary81" id="export81">دریافت گزارش CSV</button>`);
 o.querySelector('#export81').onclick=()=>{
  const q=x=>'"'+String(x).replace(/^([\s]*[=+@-])/,"'$1").replaceAll('"','""')+'"';
  const lines=reports.flatMap(([label,a])=>a.map(r=>[q(label),q(r.label),r.n,r.net.toFixed(2),r.wr.toFixed(2),r.pf.toFixed(3),r.dd.toFixed(2),r.exp.toFixed(2)].join(',')));
  saveCSV('report-'+src+'-'+Date.now()+'.csv','group,label,count,net,win_percent,pf,drawdown,expectancy\r\n'+lines.join('\r\n'));
 };
}
function hiddenReplay(){
 if(!rp.on){
  if(LOADING||!base.length){flash('منتظر دریافت نمودار بمانید');return}
  const old=$('rpos').value;$('rpos').value=String(15+Math.floor(Math.random()*60));startReplay();$('rpos').value=old;
 }
 if(!rp.on)return;
 clearInterval(rp.timer);rp.timer=null;rp.epoch++;$('rplay').textContent='▶';
 const o=sheet('تمرین بدون نام و تاریخ',`<div id="hiddenChart81" style="flex:1;min-height:120px;position:relative;direction:ltr"></div>
 <div id="hiddenStatus81" style="text-align:center"></div>
 <div class="controls81">${field('lot81','لات',$('lot').value,'number')}${field('sl81','SL',$('slp').value,'number')}${field('tp81','TP',$('tpp').value,'number')}</div>
 <div class="controls81"><button id="buy81" style="color:var(--up)">خرید</button><button id="sell81" style="color:var(--dn)">فروش</button><button id="close81">بستن</button><button id="step81">کندل بعد</button><button id="jump81">۵ کندل</button></div>
 <small>فقط تمرین · فاصله‌ها به پیپ · × برای بازگشت به Replay معمولی</small>`);
 o.classList.add('blind81');const el=$('hiddenChart81');
 const ch=LightweightCharts.createChart(el,{autoSize:true,...themeOpts(),timeScale:{visible:false},crosshair:{vertLine:{labelVisible:false}}});
 const s=ch.addCandlestickSeries({priceFormat:candles.options().priceFormat});
 let levels=[];
 function draw(){
  if(!rp.on||!base[rp.i]){o.close();return}
  const data=D.slice(-400).map((b,i)=>({time:i+1000,open:b.open,high:b.high,low:b.low,close:b.close}));
  s.setData(data);ch.timeScale().scrollToRealTime();
  for(const l of levels)s.removePriceLine(l);levels=[];
  const p=rp.pos,b=base[rp.i];
  if(p)for(const [price,title,color] of [[p.entry,'IN','#3b82f6'],[p.sl,'SL','#e05266'],[p.tp,'TP','#0ab594']])
    if(price>0)levels.push(s.createPriceLine({price,title,color,lineWidth:1,lineStyle:2}));
  const pnl=trades.filter(t=>t.run81===run).reduce((a,t)=>a+t.pnl,0);
  $('hiddenStatus81').textContent=(p?(p.side==='B'?'خرید':'فروش')+' · '+((b.close-p.entry)/pip()*(p.side==='B'?1:-1)).toFixed(1)+' پیپ':'بدون معامله')+' · خالص دوره '+fmt(pnl);
  $('buy81').disabled=$('sell81').disabled=!!p;$('close81').disabled=!p;
  $('step81').disabled=$('jump81').disabled=rp.i>=base.length-1;
 }
 blind={ch,el,draw};
 function place(side){
  if(!rp.on||!($('lot81').valueAsNumber>0&&$('sl81').valueAsNumber>0&&$('tp81').valueAsNumber>=0)){
   $('hiddenStatus81').textContent='مقادیر حجم و فاصله‌ها را بررسی کنید';return
  }
  for(const [id,k] of [['lot','lot81'],['slp','sl81'],['tpp','tp81']])$(id).value=$(k).value;
  open(side);draw();if(!rp.pos)$('hiddenStatus81').textContent='ورود انجام نشد. محدودیت‌های تمرین را بررسی کنید.'
 }
 $('buy81').onclick=()=>place('B');$('sell81').onclick=()=>place('S');
 $('close81').onclick=()=>{if(rp.on&&rp.pos){closePos(base[rp.i].close,'MAN');status();draw()}};
 $('step81').onclick=()=>step();$('jump81').onclick=()=>{for(let i=0;i<5;i++)if(!step())break};
 o.addEventListener('close',()=>{blind=null;ch.remove()});draw()
}
const menu=()=>[
 ['ساختار بازار · BOS / CHoCH / FVG / Order Block و نقدینگی',setup],
 ['هشدار خط روند و ورود به مستطیل',alerts],
 [quad?'بازگشت از چهار نمودار به دو نمودار':'چهار نمودار هم‌زمان',()=>quadStart()],
 ['محیط‌های تحلیلی · Workspace',workspaces],
 ['تمرین بدون نام و تاریخ · بک‌تست',hiddenReplay],
 ['تصاویر خودکار ورود و خروج',()=>gallery()],
 ['تأیید سفارش واقعی با اثر انگشت'+(localStorage.lk_trade81?' ✓':''),gate],
 ['گزارش هفتگی و ماهانه و مقایسهٔ استراتژی‌ها',()=>window.openJournal()]
];
window.Pro81={sheet,field,chk,read,menu,analyze,setup,refresh,watch,touched,alerts,newRun,entry,exit,afterStep,positions,quadStart,stopQuad,workspaces,hiddenReplay,reportData,review,editTrade,gallery,account,gate,rules};
const notice=$('second-chart')?.querySelector('[role=status]');
if(notice)new MutationObserver(()=>{notice.classList.toggle('label82',!!window.symbolTwo82);notice.classList.toggle('warn81',/خطا|نیست|انتخاب/.test(notice.textContent))}).observe(notice,{childList:true});
const config=read(ws81('fx_quad81'),null);
if(config)quadStart(config);
refresh();
})();
