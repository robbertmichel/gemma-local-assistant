/* Trial adapter. Existing renderers own all markup and source data. */
(() => {
  const $=id=>document.getElementById(id),started=performance.now();
  const fixture={kind:'review',version:1,title:'Draft comparison',summary:'Launch moves to Thursday.',
    original:'Launch Tuesday. Invite 50 teams.',revised:'Launch Thursday. Invite 50 teams.'};
  const spec={kind:'bar',title:'Example journey times',x_label:'Journey',y_label:'Minutes',
    points:[{x:'A',y:12},{x:'B',y:17},{x:'C',y:9}]};
  const storageKey='gemma.visual-controls.chart.demo';
  const chartViews=['bar','line','data'];
  function chartView(view) {
    $('plot').replaceChildren();
    $('plot').hidden=view==='data';
    if(view!=='data') window.addGemmaVisualization($('plot'),{...structuredClone(spec),kind:view});
    for(const button of document.querySelectorAll('[data-chart-view]'))
      button.setAttribute('aria-pressed',String(button.dataset.chartView===view));
    try {sessionStorage.setItem(storageKey,view);} catch {}
  }
  function reviewView(view) {
    const buttons=[...$('review').querySelectorAll('[role=tab]')];
    const button=buttons.find(item=>item.textContent.toLowerCase()===view);
    if(!button) throw new Error('Review unavailable');
    button.click();
  }
  window.GemmaReviewPrototype.update($('review'),{id:'review-demo',revision:1,complete:true,data:fixture});
  const review=GemmaVisualControls.create('review','review-demo',reviewView);
  const chart=GemmaVisualControls.create('chart','chart-demo',chartView);
  review.publish({id:'review-demo',revision:1,complete:true});
  chart.publish({id:'chart-demo',revision:1,complete:true});
  let saved='bar';
  try {const value=sessionStorage.getItem(storageKey);if(chartViews.includes(value)) saved=value;} catch {}
  chartView(saved);
  const controls={review,chart};
  function execute(text) {
    const parsed=GemmaVisualControls.parse(text);
    const result=parsed?controls[parsed.target].execute({...parsed,...controls[parsed.target].snapshot()}):
      {ok:false,message:'Command not recognised. Use one of the examples.'};
    $('commandStatus').textContent=result.message;
    return result;
  }
  $('commands').addEventListener('submit',event=>{event.preventDefault();execute($('command').value);});
  for(const button of document.querySelectorAll('[data-chart-view]'))
    button.addEventListener('click',()=>execute(button.dataset.chartView==='data'?
      'show chart data':`show ${button.dataset.chartView} chart`));
  $('stopUpdates').addEventListener('click',()=>{
    review.stop();chart.stop();
    GemmaReviewPrototype.update($('review'),{id:'review-demo',type:'stop'});
    $('commandStatus').textContent='Updates stopped. Existing views remain available.';
  });
  window.GemmaVisualTrial={controls,execute,firstDisplayMs:performance.now()-started,
    modelCalls:0,modelInputTokens:0,limits:'Synthetic fixture; typed/confirmed transcript only. No live microphone or independent screen-reader acceptance.'};
})();
