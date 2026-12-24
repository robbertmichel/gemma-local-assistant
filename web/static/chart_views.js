/* Local chart views retain exact source data; never request model output. */
(() => {
  const cards=new WeakMap(),views=['bar','line','data'];
  const key='gemma.chart.views';let serial=0;
  const element=(tag,text)=>{const node=document.createElement(tag);if(text!==undefined) node.textContent=text;return node;};
  const number=value=>typeof value==='number'&&Number.isFinite(value)&&Math.abs(value)<=1e15;
  const label=(value,max=120)=>typeof value==='string'&&value.trim().length>0&&value.length<=max;
  const exact=(value,keys)=>value!==null&&typeof value==='object'&&Object.getPrototypeOf(value)===Object.prototype&&Object.keys(value).length===keys.length&&keys.every(k=>Object.hasOwn(value,k));
  function copy(spec) {
    if(!exact(spec,['kind','title','x_label','y_label','points'])||!['bar','line'].includes(spec.kind)||
       !['title','x_label','y_label'].every(k=>label(spec[k]))||
       !Array.isArray(spec.points)||!spec.points.length||spec.points.length>16||
       !spec.points.every(p=>exact(p,['x','y'])&&(label(p.x,40)||number(p.x))&&number(p.y)))
      throw new TypeError('Invalid chart data');
    return {kind:spec.kind,title:spec.title,x_label:spec.x_label,y_label:spec.y_label,
      points:spec.points.map(p=>({x:p.x,y:p.y}))};
  }
  function selections() {
    try {
      const saved=JSON.parse(sessionStorage.getItem(key)||'[]');
      if(!Array.isArray(saved)) return new Map();
      return new Map(saved.filter(row=>Array.isArray(row)&&row.length===2&&
        typeof row[0]==='string'&&row[0].length<=5000&&views.includes(row[1])).slice(-24));
    } catch {return new Map();}
  }
  function remember(id,view) {
    try {const saved=selections();saved.delete(id);saved.set(id,view);
      sessionStorage.setItem(key,JSON.stringify([...saved].slice(-24)));} catch {}
  }
  function mount(body,spec,render,{complete=true}={}) {
    const source=copy(spec),identity=JSON.stringify(source),figure=element('figure');
    figure.className='message-visualization gemma-chart-controls';
    const caption=element('figcaption',source.title),group=element('div'),plot=element('div');
    const details=element('details'),table=element('table'),head=element('thead'),rows=element('tbody');
    group.setAttribute('role','group');group.setAttribute('aria-label','Chart display');
    table.append(element('caption',source.title));
    const headings=element('tr');
    for(const text of [source.x_label,source.y_label]) {const th=element('th',text);th.scope='col';headings.append(th);}
    head.append(headings);
    for(const point of source.points) {
      const row=element('tr'),name=element('th',String(point.x));name.scope='row';
      row.append(name,element('td',String(point.y)));rows.append(row);
    }
    table.append(head,rows);details.append(element('summary','Read chart data'),table);
    const status=element('p');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
    const buttons=[];
    function apply(view) {
      plot.replaceChildren();plot.hidden=view==='data';
      if(view!=='data') render(plot,{...copy(source),kind:view});
      details.open=view==='data';
      for(const button of buttons) button.setAttribute('aria-pressed',String(button.dataset.chartView===view));
      remember(identity,view);
    }
    const control=GemmaVisualControls.create('chart','chart-'+(++serial),apply);
    for(const view of views) {
      const button=element('button',{bar:'Bar',line:'Line',data:'Data'}[view]);
      button.type='button';button.className='tool-button';button.style.minHeight='44px';
      button.dataset.chartView=view;button.disabled=true;
      button.addEventListener('click',()=>{status.textContent=control.execute({...control.snapshot(),target:'chart',view}).message;});
      buttons.push(button);group.append(button);
    }
    figure.append(caption,group,plot,details,status);cards.set(figure,{control,buttons,status});body.append(figure);
    apply(selections().get(identity)||source.kind);
    if(complete===true) finish(body,true);
    return figure;
  }
  function finish(body,success) {
    for(const node of body.querySelectorAll('.gemma-chart-controls')) {
      const card=cards.get(node);if(!card) continue;
      if(success===true&&card.control.publish({...card.control.snapshot(),revision:0,complete:true})) {
        for(const button of card.buttons) button.disabled=false;
      } else if(success!==true) {
        card.control.stop();card.status.textContent='Chart request did not finish. Retry to use these views.';
      }
    }
  }
  function route(text) {
    const parsed=GemmaVisualControls.parse(text);
    if(!parsed||parsed.target!=='chart') return {handled:false};
    const node=[...document.querySelectorAll('.gemma-chart-controls')].at(-1);
    const card=node&&cards.get(node);
    if(!card) return {handled:true,ok:false,message:'There is no chart to change. Create a chart first.'};
    const result=card.control.execute({...parsed,...card.control.snapshot()});
    card.status.textContent=result.message;
    return {handled:true,...result};
  }
  window.GemmaChartViews={mount,finish,route};
})();
