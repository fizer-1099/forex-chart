(function(){
  const lenient=o=>new Proxy(o,{get:(t,k)=>k in t?t[k]:(typeof k==='string'&&k!=='then'?()=>undefined:undefined)});
  const T0=Math.floor(Date.now()/1000)-86400*30;
  const mkSeries=()=>{const s={data:[],setData(d){s.data=d},update(){},applyOptions(o){s.__opt=Object.assign(s.__opt||{},o)},
    attachPrimitive(p){p.attached({chart:window.__chart,series:s,requestUpdate(){}})},detachPrimitive(){},
    priceToCoordinate:p=>300-(p-(window.__P0||1.0))*(window.__K||60000),coordinateToPrice:y=>(window.__P0||1.0)+(300-y)/(window.__K||60000),
    createPriceLine:o=>{const opt=Object.assign({},o);return lenient({options:()=>opt,applyOptions:n=>Object.assign(opt,n)})},removePriceLine(){},setMarkers(){},priceScale:()=>lenient({}),barsInLogicalRange:()=>null};return lenient(s)};
  const ts=lenient({timeToCoordinate:t=>{const v=window.__VR;return v?(t-v.from)/(v.to-v.from)*800:(t-T0)/30*0.5},coordinateToTime:x=>T0+x/0.5*30,height:()=>25,logicalToCoordinate:i=>i,coordinateToLogical:x=>x,width:()=>800,
    getVisibleRange:()=>window.__VR||({from:T0,to:T0+86400}),getVisibleLogicalRange:()=>({from:0,to:100})});
  window.LightweightCharts={createChart(el){const click=[];const ch=lenient({chartElement:()=>el,timeScale:()=>ts,addCandlestickSeries:mkSeries,addLineSeries:mkSeries,addHistogramSeries:mkSeries,addAreaSeries:mkSeries,
    subscribeClick(f){click.push(f)},_click:click,priceScale:()=>lenient({}),panes:()=>[]});window.__chart=ch;return ch},
    CrosshairMode:{Normal:0,Magnet:1},LineStyle:{Solid:0,Dotted:1,Dashed:2},LineType:{},PriceScaleMode:{}};
})();
