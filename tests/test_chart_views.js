const {test}=require('node:test'),assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs');
class Element {
  constructor(tag){this.tagName=tag;this.children=[];this.dataset={};this.style={};this.attributes={};this.listeners={};}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=[...nodes];}
  setAttribute(name,value){this.attributes[name]=value;}
  addEventListener(name,fn){this.listeners[name]=fn;}
  querySelectorAll(selector){return this.children.flatMap(n=>[(n.className||'').split(' ').includes(selector.slice(1))?n:null,...n.querySelectorAll(selector)]).filter(Boolean);}
}
function setup(){
 const body=new Element('body'),saved=new Map();
 const scope={window:{},document:{body,createElement:t=>new Element(t),querySelectorAll:s=>body.querySelectorAll(s)},
   sessionStorage:{getItem:k=>saved.get(k)||null,setItem:(k,v)=>saved.set(k,v)}};
 scope.window=scope;vm.createContext(scope);
 for(const name of ['visual_controls','chart_views']) vm.runInContext(fs.readFileSync(`web/static/${name}.js`,'utf8'),scope);
 vm.runInContext(`var spec={kind:'bar',title:'Trips',x_label:'Trip',y_label:'Minutes',points:[{x:'A',y:17},{x:'B',y:-2}]};
 var host=document.createElement('div');document.body.append(host);var rendered=[];
 var draw=(body,data)=>{rendered.push(data);body.append(document.createElement('canvas'));};`,scope);
 return {scope,run:code=>vm.runInContext(code,scope)};
}
test('chart source remains exact and independent; malformed fields and boundaries reject',()=>{
 const {run}=setup();
 run('GemmaChartViews.mount(host,spec,draw);spec.points[0].y=99;GemmaChartViews.route("show line chart")');
 assert.equal(run('rendered.at(-1).points[0].y'),17);
 run('rendered.at(-1).points[0].y=70;GemmaChartViews.route("show bar chart")');
 assert.equal(run('rendered.at(-1).points[0].y'),17);
 for(const bad of ['null','[]','{...spec,extra:true}','{...spec,points:[]}',
  '{...spec,points:[{x:"A",y:true}]}','{...spec,points:[{x:"A",y:NaN}]}',
  '{...spec,points:[{x:"A",y:Infinity}]}','{...spec,points:[{x:"A",y:1,extra:1}]}',
  '{...spec,points:Array(17).fill({x:"A",y:1})}'])
  assert.throws(()=>run(`GemmaChartViews.mount(host,${bad},draw)`),/Invalid chart/);
 run('GemmaChartViews.mount(host,{...spec,points:Array(16).fill({x:0,y:1e15})},draw)');
});
test('unfinished and stopped charts cannot become current; no fallback to older chart',()=>{
 const {run}=setup();
 assert.equal(run('GemmaChartViews.route("show chart data").ok'),false);
 run('GemmaChartViews.mount(host,spec,draw);var next=document.createElement("div");document.body.append(next);GemmaChartViews.mount(next,spec,draw,{complete:false})');
 assert.equal(run('GemmaChartViews.route("show line chart").ok'),false);
 run('GemmaChartViews.finish(next,false);GemmaChartViews.finish(next,true)');
 assert.equal(run('GemmaChartViews.route("show line chart").ok'),false);
 run('var final=document.createElement("div");document.body.append(final);GemmaChartViews.mount(final,spec,draw,{complete:false});GemmaChartViews.finish(final,true)');
 assert.equal(run('GemmaChartViews.route("show line chart").ok'),true);
 assert.equal(run('GemmaChartViews.route(\'say "show line chart"\').handled'),false);
 assert.equal(run('GemmaChartViews.route("show revised").handled'),false);
});
test('current complete chart reload preserves view and exact source; corrupt preferences are safe',()=>{
 const {run}=setup();
 run('GemmaChartViews.mount(host,spec,draw);GemmaChartViews.route("show chart data");host.replaceChildren();GemmaChartViews.mount(host,spec,draw)');
 assert.equal(run('document.querySelectorAll(".gemma-chart-controls")[0].children[3].open'),true);
 assert.equal(run('document.querySelectorAll(".gemma-chart-controls")[0].children[1].children[2].attributes["aria-pressed"]'),'true');
 run('sessionStorage.setItem("gemma.chart.views", "{}");host.replaceChildren();GemmaChartViews.mount(host,spec,draw)');
 assert.equal(run('rendered.at(-1).kind'),'bar');
});
test('actual send entry routes view commands without chat; attachments and continuation stay ordinary',async()=>{
 const {scope,run}=setup();
 run('GemmaChartViews.mount(host,spec,draw)');
 const input={value:'show line chart'};let notices=0,cleared=0,steered=0;
 Object.assign(scope,{$:()=>input,state:{busy:false,attachment:null},stopSpeech(){},unlockAudio(){},
  toast(){notices++;},transcriptionReview:{clear(){cleared++;}},steerChat(){steered++;}});
 const source=fs.readFileSync('web/static/app.js','utf8');
 run(source.slice(source.indexOf('async function sendChat('),source.indexOf('  const imageFile=',source.indexOf('async function sendChat(')))+'return "normal";\n}');
 assert.equal(await scope.sendChat(),undefined);assert.equal(cleared,1);assert.equal(notices,1);
 assert.equal(run('rendered.at(-1).kind'),'line');
 input.value='say "show bar chart"';assert.equal(await scope.sendChat(),'normal');
 input.value='show bar chart';scope.state.attachment={id:'synthetic'};assert.equal(await scope.sendChat(),'normal');
 scope.state.attachment=null;assert.equal(await scope.sendChat(null,{prompt:'show bar chart'}),'normal');
 scope.state.busy=true;await scope.sendChat();assert.equal(steered,1);
});
