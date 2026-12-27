(()=>{
'use strict';
const {sheet,field,chk,read}=Pro81;
const save=(k,v)=>localStorage.setItem(k,JSON.stringify(v)), num=(k,t,v)=>field(k,t,v,'number');
const ui={font:14,size:36,star:true,double:true,...read('fx_ui82',{})};
const style=document.createElement('style'),star=document.createElement('button'),chip=document.createElement('button');
document.head.append(style);star.id='star82';star.textContent='★';star.title='میانبرها · برای جابه‌جایی بکشید';
chip.id='chip82';chip.onclick=health;chip.hidden=true;
$('chart').append(star,chip);
function place(){
 const box=$('chart');star.style.left=Math.max(0,Math.min(box.clientWidth-44,ui.x??8))+'px';
 star.style.top=Math.max(0,Math.min(box.clientHeight-44,ui.y??96))+'px';
}
function apply(){
 const f=Math.min(21,Math.max(11,+ui.font||14)),s=Math.min(52,Math.max(28,+ui.size||36));
 style.textContent=`
 #star82,#chip82{position:absolute;z-index:7;border-radius:20px;box-shadow:0 2px 8px #0003;background:var(--surf)}
 #star82{touch-action:none;width:40px;height:40px;font-size:19px;color:var(--ac);padding:0}
 #chip82{bottom:82px;left:8px;direction:ltr;font-size:11px;padding:4px 8px;border-color:currentColor}
 .quad81 #chip82,.quad81 #star82,body.idle82 #top,body.idle82 #v40_subbar,body.idle82 #active-pills-wrap{display:none!important}
 .p81 .line82{display:flex;align-items:center;gap:6px;margin:6px 0}
 .p81 .line82>*{min-width:0;flex:1}
 .p81 .line82 button+button{flex:0 0 auto}
 .p81 .line82 input{width:40%!important}
 ${ui.scaled?`#top button,#v40_subbar button,.p81 article button,#dlg button,#trd button{min-height:${s}px!important;font-size:${f}px!important}
 .p81 article,.p81 label,#dlg,#trd,#dlg input,.p81 input,#v40_subbar{font-size:${f}px!important}`:''}`;
 star.hidden=!ui.star;place();if(ui.scaled)chart.applyOptions({layout:{fontSize:f}});
}
apply();new ResizeObserver(place).observe($('chart'));
let drag;
star.onpointerdown=e=>{star.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,star.offsetLeft,star.offsetTop]};
star.onpointermove=e=>{if(!drag)return;const [x,y,a,b]=drag;
 if(Math.hypot(x-e.clientX,y-e.clientY)>5||drag.moved){drag.moved=true;ui.x=a+e.clientX-x;ui.y=b+e.clientY-y;place()}};
star.onpointercancel=()=>drag=null;
star.onclick=()=>{const moved=drag?.moved;drag=null;if(moved)save('fx_ui82',ui);else favorites()};
function favorites(){
 const items=commands82(),arr=read('fx_fav80',[]),fav=Array.isArray(arr)?arr.filter(i=>Number.isInteger(i)&&items[i]):[];
 const o=sheet('میانبرهای من','<p>با ☆ در منو ابزار اضافه کنید. دکمهٔ ستاره را روی چارت بکشید تا جابه‌جا شود.</p><div></div><button>جست‌وجو و افزودن</button> <button>ظاهر و اندازه</button>');
 const body=o.querySelector('article'),list=body.querySelector('div');
 body.children[2].onclick=()=>{o.close();openMenu();$('menu80q').focus()};
 body.lastChild.onclick=()=>{o.close();appearance()};
 function render(){
  list.replaceChildren();fav.forEach((id,i)=>{
   const row=document.createElement('div');row.className='line82';list.append(row);
   for(const [text,fn] of [[items[id][0],()=>{o.close();items[id][1]()}],['↑',()=>move(i,-1)],['↓',()=>move(i,1)],['×',()=>move(i,0)]]){
    const b=document.createElement('button');b.textContent=text;b.onclick=fn;row.append(b)
   }
  })
 }
 function move(i,n){if(i+n<0||i+n>=fav.length)return;const [v]=fav.splice(i,1);if(n)fav.splice(i+n,0,v);save('fx_fav80',fav);render()}
 render()
}
let timer,tap,start;
function wake(){
 document.body.classList.remove('idle82');clearTimeout(timer);
 if(ui.idle)timer=setTimeout(()=>{if(!$('lk')&&!document.querySelector('dialog[open]')&&$('dlg').style.display!=='block')document.body.classList.add('idle82')},4000)
}
document.addEventListener('pointerdown',e=>{
 start=ui.double&&e.isPrimary&&e.target.tagName==='CANVAS'&&$('chart').contains(e.target)&&!DR.tool&&!DR.grab&&!DR.pend&&!document.body.classList.contains('idle82')?e:null;
 if(!start)tap=null;
},true);
document.addEventListener('pointerup',e=>{
 wake();const a=start;start=null;
 const near=t=>t&&Math.hypot(t.clientX-e.clientX,t.clientY-e.clientY)<20&&e.timeStamp-t.timeStamp<310;
 if(!near(a)||DR.sel!=null){tap=null;return}
 if(near(tap)){tap=null;toggleFS()}else tap=e
},true);
document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement&&document.body.classList.contains('fs'))toggleFS()});
document.addEventListener('keydown',wake);
$('chart').addEventListener('pointermove',e=>{if(ui.idle&&e.buttons&&e.target.tagName==='CANVAS'&&start&&Math.hypot(e.clientX-start.clientX,e.clientY-start.clientY)>16){clearTimeout(timer);document.body.classList.add('idle82')}});
wake();
function appearance(){
 const o=sheet('ظاهر و ابزارها',chk('starOn','ستارهٔ شناور',ui.star)+chk('idleOn','مخفی شدن نوار بالا پس از ۴ ثانیه',ui.idle)+chk('doubleOn','دو ضربه برای تمام‌صفحه',ui.double)+chk('magOn','مگنت هوشمند',M5.mag)+chk('hlOn','فقط سقف و کف کندل',ui.hl)+num('font82','اندازهٔ متن ۱۱ تا ۲۱',ui.font)+num('size82','ارتفاع دکمه ۲۸ تا ۵۲',ui.size)+num('width82','ضخامت رسم جدید ۱ تا ۶',M5.w)+'<button id="apply82" class="primary81">ذخیره</button> <button id="theme82">تم AMOLED و رنگ‌ها</button>');
 $('theme82').onclick=()=>{o.close();openSettings()};
 $('apply82').onclick=()=>{
  const font=+$('font82').value,size=+$('size82').value,w=+$('width82').value;
  if(font<11||font>21||size<28||size>52||w<1||w>6)return alert('مقادیر خارج از محدوده است');
  Object.assign(ui,{font,size,scaled:true,star:$('starOn').checked,idle:$('idleOn').checked,double:$('doubleOn').checked,hl:$('hlOn').checked});
  M5.mag=$('magOn').checked;M5.w=w;m5save();save('fx_ui82',ui);apply();wake();o.close()
 }
}
function objects(){
 const a=DR.items,groups=[...new Set(a.map(x=>x.group82||''))];
 const o=sheet('گروه‌های رسم','<select id="group82"><option value="-1">همهٔ رسم‌ها</option>'+groups.map((g,i)=>'<option value="'+i+'">'+esc(g||'بدون گروه')+'</option>').join('')+'</select><button id="select82">انتخاب گروه</button><div class="block81">'+a.map((x,i)=>chk('obj82'+i,esc([i+1,TOOLS[x.k]?.n||x.k,x.group82,x.locked82?'🔒':'',x.hidden82?'پنهان':''].filter(Boolean).join(' · ')),false)).join('')+'</div>'+field('name82','نام گروه (خالی برای حذف گروه)')+num('pen82','ضخامت',M5.w)+'<div id="actions82"></div>');
 $('select82').onclick=()=>a.forEach((x,i)=>$('obj82'+i).checked=$('group82').value==='-1'||(x.group82||'')===groups[+$('group82').value]);
 for(const [label,k,v] of [['گروه‌بندی','group82'],['ضخامت','w'],['قفل','locked82',true],['باز کردن','locked82',false],['پنهان','hidden82',true],['نمایش','hidden82',false]]){
  const b=document.createElement('button');b.textContent=label;$('actions82').append(b);
  b.onclick=()=>{
   const selected=a.filter((x,i)=>$('obj82'+i).checked);if(!selected.length)return alert('ابتدا رسم‌ها را انتخاب کنید');
   if(k==='w'&&!(+$('pen82').value>=1&&+$('pen82').value<=6))return alert('ضخامت از ۱ تا ۶ است');
   for(const x of selected)if(!x.locked82||['locked82','hidden82'].includes(k))x[k]=v??(k==='w'?+$('pen82').value:$('name82').value.trim().slice(0,40));
   DR.sel=null;DR.grab=0;saveState();drawPrim.rq?.();window.refreshSplit?.();o.remove();objects()
  }
 }
}
function custom(){
 const o=sheet('تایم‌فریم سفارشی',num('minutes82','دقیقه · ۱ تا ۱۴۳۹',7)+'<button>۷</button><button>۱۲</button><button>۴۵</button><button class="primary81">اعمال</button>');
 o.querySelectorAll('article button').forEach((b,i)=>b.onclick=()=>{
  if(i<3){$('minutes82').value=[7,12,45][i];return}
  const n=+$('minutes82').value*60;
  if(!n||n<60||n>=86400||n%60||((rp.on||!LIVEMODE())&&(n<baseSec||n%baseSec)))return alert('تعداد دقیقهٔ صحیح و سازگار با دادهٔ پایه انتخاب کنید');
  tf=n;syncTF();if(!autoBase(tf)){render(true);saveState()}o.close()
 })
}
const sk=ws81('fx_sessions82'),zones=['Asia/Tokyo','Europe/London','America/New_York'],names=['توکیو','لندن','نیویورک'],colors=['#0ea5e9','#a855f7','#e59615'];
let sessions=read(sk,[]),redraw;
const clocks=zones.map(timeZone=>new Intl.DateTimeFormat('en-GB',{timeZone,day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',hourCycle:'h23'}));
function boxes({context:g,mediaSize}){
 if(!Array.isArray(sessions)||!sessions.some(x=>x?.on)||!(tf<86400)||!D.length)return;
 const scale=chart.timeScale(),r=scale.getVisibleLogicalRange();if(!r)return;
 const n=Math.ceil(86400/tf),first=Math.max(0,Math.floor(r.from)-n),last=Math.min(D.length-1,Math.ceil(r.to)+n);
 g.save();g.font='11px sans-serif';
 clocks.forEach((clock,i)=>{
  const s=sessions[i];if(!s?.on)return;
  let day='',a,h,l,z;
  function paint(){
   if(!day)return;
   const x=scale.logicalToCoordinate(a-.5),y=candles.priceToCoordinate(h),w=scale.logicalToCoordinate(z+.5)-x,height=candles.priceToCoordinate(l)-y;
   if(x==null||y==null||x>mediaSize.width||x+w<0)return;
   g.fillStyle=g.strokeStyle=colors[i];g.globalAlpha=.09;g.fillRect(x,y,w,height);g.globalAlpha=.68;g.strokeRect(x,y,w,height);if(w>44)g.fillText(names[i],x+4,y+12)
  }
  for(let j=first;j<=last;j++){
   const bar=D[j],key=clock.format(bar.time*1000),hour=+key.slice(-2);
   if(hour<s.from||hour>=s.to)continue;
   if(day!==key.slice(0,10)){paint();day=key.slice(0,10);a=j;h=-Infinity;l=Infinity}
   z=j;h=Math.max(h,bar.high);l=Math.min(l,bar.low)
  }
  paint()
 });g.restore()
}
candles.attachPrimitive({attached:p=>redraw=p.requestUpdate,paneViews:()=>[{zOrder:()=>'bottom',renderer:()=>({draw:t=>t.useMediaCoordinateSpace(boxes)})}]});
function hours(){
 const o=sheet('محدودهٔ سشن‌ها','<p>ساعت محلی هر بازار با تغییر ساعت تابستانی، بر اساس زمان شروع کندل‌های درون‌روزی</p>'+names.map((name,i)=>'<div class="block81">'+chk('on82'+i,name,sessions[i]?.on)+num('from82'+i,'شروع',sessions[i]?.from??(i?8:9))+num('to82'+i,'پایان',sessions[i]?.to??(i?17:18))+'</div>').join('')+'<button id="hours82" class="primary81">ذخیره</button>');
 $('hours82').onclick=()=>{
  const a=names.map((_,i)=>({on:$('on82'+i).checked,from:+$('from82'+i).value,to:+$('to82'+i).value}));
  if(a.some(x=>x.from%1||x.to%1||x.from<0||x.to>24||x.from>=x.to))return alert('ساعت صحیح از ۰ تا ۲۴ وارد کنید. پایان باید بعد از شروع باشد');
  sessions=a;save(sk,a);redraw?.();o.close()
 }
}

function quad(){
 const c=read(ws81('fx_quad81'),{}),o=sheet('نمادهای چهار نمودار','<p>نمودار اول نماد اصلی را نشان می‌دهد. نام کامل بروکر را با پسوند بنویسید یا خالی بگذارید. در تمرین و فایل، همه از دادهٔ اصلی استفاده می‌کنند.</p>'+field('s282','نمودار دوم',c.s2)+field('s382','نمودار سوم',c.s3)+field('s482','نمودار چهارم',c.s4)+'<button id="quad82" class="primary81">نمایش</button>');
 $('quad82').onclick=()=>{Pro81.stopQuad();Pro81.quadStart({...c,s2:$('s282').value.trim(),s3:$('s382').value.trim(),s4:$('s482').value.trim()});o.close()}
}
const live=()=>MT5.ok&&MT5.acc&&!rp.on;
async function history(symbol){
 if(!live())throw Error('به متاتریدر وصل شوید و از Replay خارج شوید');
 const id=connectionId,a=await mt('/api/candles?symbol='+encodeURIComponent(symbol)+'&tf=h1&n=160',null,9000);
 if(!live()||id!==connectionId)throw Error('اتصال تغییر کرد');
 return new Map(a.rows.slice(0,-1).filter(x=>x[4]>0).map(x=>[x[0],x[4]]))
}
function paired(a,b){
 const t=[...a.keys()].filter(k=>b.has(k)).sort((x,y)=>x-y).slice(-121);
 if(t.length<21)throw Error('کمتر از ۲۱ کندل مشترک');
 const line=m=>t.map(time=>({time,value:100*(m.get(time)/m.get(t[0])-1)}));
 const diff=m=>t.slice(1).map((k,i)=>Math.log(m.get(k)/m.get(t[i])));
 const center=v=>{const avg=v.reduce((s,x)=>s+x,0)/v.length;return v.map(x=>x-avg)};
 const x=center(diff(a)),y=center(diff(b)),dot=(u,v)=>u.reduce((s,d,i)=>s+d*v[i],0);
 return {a:line(a),b:line(b),r:dot(x,y)/Math.sqrt(dot(x,x)*dot(y,y))}
}
function compare(){
 const o=sheet('مقایسهٔ بازده درصدی · H1',field('a82','آبی · نام کامل',MT5S(SYM))+field('b82','نارنجی · نام کامل','DXY')+'<button id="go82" class="primary81">مقایسه</button><p id="result82"></p><div style="height:280px;direction:ltr" id="lines82"></div>');
 const chart82=LightweightCharts.createChart($('lines82'),{...themeOpts(),autoSize:true,timeScale:{timeVisible:true}}),lines=['#0ea5e9','#f59e0b'].map(color=>chart82.addLineSeries({color,lineWidth:2}));
 o.addEventListener('close',()=>chart82.remove());
 $('go82').onclick=async()=>{
  const btn=$('go82'),out=$('result82'),syms=[$('a82'),$('b82')].map(e=>e.value.trim());
  btn.disabled=true;lines.forEach(s=>s.setData([]));out.textContent='در حال دریافت…';
  try{
   const {a,b,r}=paired(...await Promise.all(syms.map(history)));if(!o.open)return;
   lines[0].setData(a);lines[1].setData(b);chart82.timeScale().fitContent();
   out.textContent=syms.join(' / ')+' · '+a.length+' کندل بستهٔ مشترک · همبستگی بازده '+(Number.isFinite(r)?r.toFixed(3):'نامشخص')
  }catch(e){out.textContent=e.message}finally{btn.disabled=false}
 }
}
const cfg={network:false,ms:1500,age:10,corr:false,threshold:.8,spread:3,...read('fx_protect82',{})};
let last=null;
const age=()=>Math.max(0,(Date.now()-(MT5.tick?.received80||0))/1000);
const spread=()=>MT5.tick?(MT5.tick.ask-MT5.tick.bid)/pip():NaN;
async function ping(){
 const id=connectionId,start=performance.now(),acc=MT5.acc;
 if(!live())throw Error('اتصال فعال نیست');
 try{
  const a=await mt('/api/ping',null,Math.max(6000,cfg.ms+200));
  if(!live()||id!==connectionId||String(a.login)!==String(acc.login)||a.server!==acc.server||a.demo!==acc.demo)throw Error('حساب یا اتصال تغییر کرده است');
  return last={id,a,ms:Math.round(performance.now()-start)}
 }catch(e){if(id===connectionId)last={id,error:true};throw e}
}
function display(){
 chip.hidden=rp.on||(!MT5.ok&&!MT5.url);if(chip.hidden)return;
 const info=last?.id===connectionId?last:null,ms=info?.ms,s=spread();
 const ratio=Math.max(age()/cfg.age,(ms||0)/cfg.ms,s/cfg.spread);
 chip.style.color=(!live()||info?.error||ratio>1||s<0)?'#ef4444':(!info||!Number.isFinite(ratio)||ratio>.7)?'#d99a10':'#16a878';
 chip.textContent=!live()?'VPS ×':'VPS '+(info?.error?'×':(ms??'…')+' ms')+' · '+(Number.isFinite(s)?s.toFixed(1):'—')+' pip'
}
uiEvery(display,1000);uiEvery(()=>{if(live())ping().catch(()=>{})},20000);
function health(){
 const id=connectionId,account=Pro81.account(),sym=MT5S(SYM).toUpperCase(),valid=()=>live()&&account===Pro81.account()&&id===connectionId&&!$('lk');
 const o=sheet('سلامت VPS و محافظ سفارش','<p id="status82"></p><button id="test82">بررسی اتصال</button><div class="block81"><b>روی این دستگاه · سفارش دستی جدید</b>'+chk('network82','رد سفارش با تأخیر یا دریافت قدیمی',cfg.network)+num('ms82','حداکثر رفت‌وبرگشت (ms)',cfg.ms)+num('age82','حداکثر سن دریافت (ثانیه)',cfg.age)+num('spread82','هشدار رنگی اسپرد (پیپ)',cfg.spread)+chk('corr82','هشدار همبستگی جهت‌دار H1',cfg.corr)+num('limit82','آستانه بین ۰ و ۱',cfg.threshold)+'<button id="save82" class="primary81">ذخیره روی دستگاه</button></div><div class="block81" id="server82">برای تنظیم محافظ پل نسخهٔ ۸۲ متصل شوید.</div>');
 const out=$('status82'),box=$('server82');
 $('save82').onclick=()=>{
  const ms=+$('ms82').value,age=+$('age82').value,spread=+$('spread82').value,threshold=+$('limit82').value;
  if(!(ms>=50&&ms<=30000&&age>=1&&age<=3600&&spread>0&&threshold>0&&threshold<=1))return alert('تأخیر ۵۰ تا ۳۰۰۰۰، سن ۱ تا ۳۶۰۰، اسپرد مثبت و آستانه حداکثر ۱ باشد');
  Object.assign(cfg,{ms,age,spread,threshold,network:$('network82').checked,corr:$('corr82').checked});save('fx_protect82',cfg);display();alert('تنظیمات دستگاه ذخیره شد')
 };
 async function check(){
  try{
   const {ms,a}=await ping();display();
   out.textContent=[a.platform,a.server,ms+' ms',a.algo?'Algo ✓':'Algo ×',a.allow_real?'مجوز واقعی فعال':'واقعی غیرفعال',MT5.tick?'دریافت '+age().toFixed(1)+' ثانیه قبل · '+spread().toFixed(2)+' پیپ':'بدون قیمت'].join(' · ');
   const c=await mt('/api/max_spread',null,6000);if(!o.open||!valid()||c.version!==82)return;
   box.innerHTML='<b>تنظیم سراسری پل · سفارش دستی و خودکار</b>'+chk('enabled82','رد اسپرد بالا',c.enabled)+num('pip82','حد عمومی پیپ',c.max_pips||3)+num('override82',esc(sym)+' · صفر برای حد عمومی',c.by_symbol?.[sym]||0)+num('quote82','سن قیمت ترمینال به ثانیه · صفر خاموش',c.quote_seconds||0)+'<button id="bridge82">ذخیره روی پل</button>';
   $('bridge82').onclick=async()=>{
    if(!valid()||!confirm('تغییر محافظ مشترک پل برای همهٔ دستگاه‌ها؟'))return;
    const max_pips=+$('pip82').value,quote_seconds=+$('quote82').value,v=+$('override82').value;
    if(!(max_pips>0&&v>=0&&quote_seconds>=0&&quote_seconds<=3600))return alert('حدود نامعتبر است');
    try{await mt('/api/max_spread',{enabled:$('enabled82').checked,max_pips,quote_seconds,by_symbol:{...c.by_symbol,[sym]:v}},8000);alert('روی پل ذخیره شد')}catch(e){alert(e.message)}
   }
  }catch(e){out.textContent=e.message}
 }
 $('test82').onclick=check;check()
}
function guarded(){return cfg.network||cfg.corr}
async function preflight(side){
 try{
  if(cfg.corr&&MT5.pos.length){
   const sym=MT5S(SYM),cache=new Map(),get=s=>{if(!cache.has(s))cache.set(s,history(s));return cache.get(s)},warnings=[];
   const positions=[...MT5.pos];
   for(const p of positions){
    try{
     const r=(sym===p.symbol?1:paired(...await Promise.all([get(sym),get(p.symbol)])).r)*(p.side===side?1:-1);
     if(!Number.isFinite(r))throw Error();
     if(r>=cfg.threshold)warnings.push(p.symbol+' #'+p.ticket+' · '+r.toFixed(2))
    }catch{warnings.push(p.symbol+' · داده کافی نیست')}
   }
   if(warnings.length&&!confirm('ریسک همبستگی جهت‌دار یا دادهٔ ناقص\n'+warnings.join('\n')+'\nادامه می‌دهید؟'))return false
  }
  if(cfg.network){
   const {ms}=await ping();
   if(ms>cfg.ms||!MT5.tick?.received80||age()>cfg.age||!Number.isFinite(spread())||spread()<0||!(MT5.tick.bid>0))throw Error('تأخیر زیاد یا قیمت نامعتبر است')
  }
  return true
 }catch(e){flash('ارسال متوقف شد · '+e.message);return false}
}

function profiles(){
 const key='fx_profiles82',items=read(key,[['اسکالپ',.5,10,1.5],['روزانه',1,25,2],['سوئینگ',1,60,3]]);
 const o=sheet('پروفایل مدیریت ریسک','<p>با انتخاب نام، مقادیر را بازبینی کنید. اعمال پروفایل، حجم خودکار و حدهای پیش‌فرض سفارش بعدی را فعال می‌کند. معاملهٔ باز تغییری نمی‌کند.</p><div id="presets82"></div>'+field('profile82','نام')+num('risk82','ریسک ٪',$('rkp').value)+num('sl82','فاصله توقف به پیپ',$('rks').value)+num('rr82','ریوارد به ریسک',$('rkrr').value)+'<button id="keep82">ذخیره با این نام</button> <button id="use82" class="primary81">اعمال</button> <button id="del82">حذف</button>');
 const ids=['profile82','risk82','sl82','rr82'];
 function refresh(){
  $('presets82').replaceChildren();items.forEach(p=>{const b=document.createElement('button');b.textContent=p[0];b.onclick=()=>ids.forEach((id,i)=>$(id).value=p[i]);$('presets82').append(b)})
 }
 refresh();
 for(const op of ['use','keep','del'])$(op+'82').onclick=()=>{
  const vals=ids.map((k,i)=>i?+$(k).value:$(k).value.trim()),[name,risk,sl,rr]=vals,i=items.findIndex(p=>p[0]===name);
  if(op==='del'){if(i!==-1&&confirm('حذف پروفایل؟'))items.splice(i,1)}
  else if(!(risk>0&&risk<=100&&sl>0&&rr>0&&Number.isFinite(sl*rr)))return alert('ریسک بین صفر و صد و فاصله و نسبت مثبت لازم است');
  else if(op==='keep'){if(!name)return alert('نام لازم است');items[i<0?items.length:i]=vals}
  else{
   if(ORDBUSY)return;const d=DRAFT;if(d&&!confirm('حدها و حجم پیش‌نویس فعلی با پروفایل جایگزین شود؟'))return;
   $('rkp').value=risk;$('rks').value=sl;$('rkrr').value=rr;$('rkpre').checked=true;setAR(true);if($('trk'))$('trk').value=risk;
   applyRK();calcRisk();saveRK(true);
   if(d){
    const dir=d.side==='B'?1:-1;d.sl=d.entry-dir*sl*PIP;d.tp=d.entry+dir*sl*rr*PIP;d.slU=d.tpU=0;
    PM='price';autoLot(true);if($('tpg')?.style.display==='block')buildTP();else if($('trd').style.display==='block')buildTrade()
   }
   o.close();return
  }
  save(key,items);refresh()
 }
}
const round=n=>+n.toFixed(8);
function take(bar,p){
 const plan=p.targets82;if(!plan)return;
 if(plan.left!==p.lots){delete p.targets82;return}
 while(plan.levels.length){
  const x=plan.levels[0];if(p.side==='B'?bar.high<x.price:bar.low>x.price)return;
  plan.levels.shift();
  if(x.volume>=p.lots){closePos(x.price,'TP '+x.pct+'%');return}
  recordExit(p,x.price,x.volume,'TP '+x.pct+'%');p.lots=plan.left=round(p.lots-x.volume)
 }
 delete p.targets82
}
function targets(){
 const sim=rp.on,owner=Pro81.account(),id=connectionId,sym=SYM,lp=curPos(),p=sim?rp.pos:MT5.pos?.find(x=>x.ticket===lp?.ticket),lots=p?.lots;
 if(!sim&&p&&p.symbol!==MT5S(SYM))return alert("نماد پوزیشن با چارت یکی نیست");
 if(!sim&&!live())return alert('ابتدا یک معاملهٔ تمرینی باز کنید یا به متاتریدر وصل شوید');
 const valid=()=>!$('lk')&&rp.on===sim&&sym===SYM&&(sim?rp.pos===p:live()&&owner===Pro81.account()&&id===connectionId);
 const o=sheet('برنامهٔ خروج پله‌ای', '<div id="plans82" class="block81"></div><p>'+(sim?'در تمرین، برخورد هم‌زمان با حد ضرر اولویت دارد.':'پل باید روشن بماند. با راه‌اندازی مجدد پل برنامه پاک می‌شود. با تغییر تیکت یا حجم، وضعیت را بررسی کنید. خروج با قیمت بازار است و قیمت هدف تضمین نمی‌شود.')+'</p>'+(p?'<b>'+esc(sym+' · '+p.side+' #'+(p.ticket||'Replay')+' · '+lots+' lot · TP '+(p.tp||'—'))+'</b><p>قیمت‌ها از نزدیک به دور و قبل از TP نهایی باشند. درصدها از حجم فعلی هنگام فعال‌سازی محاسبه می‌شوند.</p><div id="levels82"></div><button id="add82">+ هدف</button><p id="preview82"></p><button class="primary81" id="arm82">بازبینی و فعال‌سازی</button>':'پوزیشن انتخاب نشده است.'));
 const list=$('plans82'),baseReq={server:MT5.acc?.server,demo:!!MT5.acc?.demo};
 let busy=false;
 async function show(){
  list.textContent='در حال بررسی…';
  try{
   const a=sim?(p?.targets82?[p.targets82]:[]):(await mt('/api/targets',null,6000)).plans;
   if(!o.open||!valid())return;
   list.textContent=a.length?'':'برنامه‌ای فعال نیست';
   a.forEach(x=>{
    const row=document.createElement('p'),b=document.createElement('button');
    row.textContent=[x.identity?.[0],x.ticket,x.state,...x.levels.map(l=>l.price+' × '+l.volume)].join(' · ');
    b.textContent='لغو برنامه';row.append(b);list.append(row);
    b.onclick=async()=>{
     if(busy||!valid()||!confirm('لغو مراحل باقی‌مانده؟'))return;
     busy=true;
     try{if(sim)delete p.targets82;else await mt('/api/targets',{...baseReq,action:'cancel',ticket:x.ticket},8000);await show()}catch(e){alert(e.message)}finally{busy=false}
    }
   })
  }catch(e){list.textContent='پل ۸۲ لازم است · '+e.message}
 }
 show();if(!p)return;
 const container=$('levels82'),out=$('preview82');
 function rows(){return [...container.children].map(el=>({price:+el.children[0].value,pct:+el.children[1].value}))}
 function preview(){
  let left=lots;
  out.textContent=rows().map(x=>{const v=round(lots*x.pct/100);left=round(left-v);return x.price+' ← '+v+' لات'}).join(' | ')+' · باقی‌مانده '+left
 }
 function add(){
  if(container.children.length>=6)return;
  const row=document.createElement('div');row.className='line82';
  row.innerHTML='<input aria-label="قیمت هدف" type="number" step="any" placeholder="قیمت"><input aria-label="درصد خروج" type="number" step="any" placeholder="درصد"><button>×</button>';
  row.lastChild.onclick=()=>{row.remove();preview()};row.oninput=preview;container.append(row);preview()
 }
 add();add();$('add82').onclick=add;
 $('arm82').onclick=async()=>{
  if(busy||!valid()||!container.children.length)return;
  const dir=p.side==='B'?1:-1,targets=rows(),levels=[];
  let last=Math.max(dir*(p.price??p.entry),dir*(sim?base[rp.i].close:(dir===1?MT5.tick?.bid:MT5.tick?.ask))),left=lots,total=0;
  for(const {price,pct} of targets){
   const volume=round(lots*pct/100);total=round(total+pct);left=round(left-volume);
   if(!(price>0&&price*dir>last&&pct>0&&volume>0&&total<=100&&left>=0)||!!p.tp&&dir*(price-p.tp)>=0||((left===0)!==(total===100)))return alert('قیمت، ترتیب، درصد یا حجم نامعتبر است');
   last=price*dir;levels.push({price,pct,volume})
  }
  preview();
  if(!confirm((sim?'تمرین':baseReq.demo?'دمو':'حساب واقعی')+' · '+sym+' #'+(p.ticket||'')+'\n'+out.textContent+'\nفعال شود؟'))return;
  busy=true;
  try{
   const key=localStorage.lk_trade81;if(!sim&&!baseReq.demo&&key)await tradeIdentity81(false);if(key!==localStorage.lk_trade81)throw Error('تنظیم قفل تغییر کرد');
   if(!o.open||!valid()||p.lots!==lots||curPos()?.ticket!==p.ticket)throw Error('وضعیت تغییر کرد');
   if(sim){if(p.targets82)throw Error('ابتدا برنامهٔ قبلی را لغو کنید');p.targets82={levels,left:lots,state:'active'}}
   else await mt('/api/targets',{...baseReq,action:'arm',ticket:p.ticket,identity:[p.symbol,p.side,p.time,p.price,p.identifier??p.ticket],lots,targets},10000);
   await show()
  }catch(e){alert(e.message+' · پیش از تلاش مجدد وضعیت برنامه را بررسی کنید')}finally{busy=false}
 }
}
function extend(items){
 return items.concat([
 ['منوی شناور، اندازه، مخفی شدن خودکار، دو ضربه و مگنت',appearance],
 ['مدیریت گروهی رسم‌ها · قفل و پنهان کردن',objects],
 ['تایم‌فریم سفارشی · دقیقه',custom],['سشن‌ها · آسیا، لندن و نیویورک · Session Box',hours],
 ['نمادهای چهار چارت',quad],['مقایسه نمادها و همبستگی',compare],
 ['پروفایل ریسک · اسکالپ، روزانه و سوئینگ',profiles],['خروج پله‌ای و چند حد سود',targets],
 ['سلامت VPS و متاتریدر · اسپرد، تأخیر و هشدار همبستگی',health],
 ['محافظ ضرر روزانه و هفتگی و توقف پیاپی',()=>qs('rk')],
 ...Object.entries(TOOLS).map(([k,v])=>[v.n+' · '+k,()=>window.m5Pick(k),true]),
 ...Object.keys(DEFS).map(k=>[k+' · '+DEFS[k].s,()=>toggleInd(k,IB[k]||document.createElement('button')),true])
 ])
}
window.Pro82={extend,ui,custom,hours,profiles,targets,take,compare,paired,quad,objects,health,guarded,preflight,appearance};
})();

