(function(){
  const lenient=o=>new Proxy(o,{get:(t,k)=>k in t?t[k]:(typeof k==='string'&&k!=='then'?()=>undefined:undefined)});
  const T0=Math.floor(Date.now()/1000)-86400*30;
  const mkSeries=()=>{const s={data:[],setData(d){s.data=d},update(){},applyOptions(){},
    attachPrimitive(p){p.attached({chart:window.__chart,series:s,requestUpdate(){}})},detachPrimitive(){},
    priceToCoordinate:p=>400-(p-1.0)*2000,coordinateToPrice:y=>1.0+(400-y)/2000,
    createPriceLine:()=>lenient({}),removePriceLine(){},setMarkers(){},priceScale:()=>lenient({}),barsInLogicalRange:()=>null};return lenient(s)};
  const ts=lenient({timeToCoordinate:t=>(t-T0)/30*0.5,coordinateToTime:x=>T0+x/0.5*30,width:()=>800,
    getVisibleRange:()=>({from:T0,to:T0+86400}),getVisibleLogicalRange:()=>({from:0,to:100})});
  window.LightweightCharts={createChart(){const click=[];const ch=lenient({timeScale:()=>ts,addCandlestickSeries:mkSeries,addLineSeries:mkSeries,addHistogramSeries:mkSeries,addAreaSeries:mkSeries,
    subscribeClick(f){click.push(f)},_click:click,priceScale:()=>lenient({}),panes:()=>[]});window.__chart=ch;return ch},
    CrosshairMode:{Normal:0,Magnet:1},LineStyle:{Solid:0,Dotted:1,Dashed:2},LineType:{},PriceScaleMode:{}};
})();
