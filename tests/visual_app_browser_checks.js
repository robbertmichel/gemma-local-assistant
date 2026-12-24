(async()=>{
 const checks=[],assert=(ok,message)=>{if(!ok) throw new Error(message);checks.push(message);};
 const spec={kind:'bar',title:'Quiet journeys',x_label:'Trip',y_label:'Minutes',points:[{x:'Utrecht',y:17},{x:'Amsterdam',y:30}]};
 const original=JSON.stringify(spec);let requests=0;
 const fetchOriginal=window.fetch;
 window.fetch=(url,options)=>{if(String(url).includes('/api/chat')) {requests++;throw new Error('View command must not request inference');}return fetchOriginal(url,options);};
 const create=(complete=true)=>{
   const message=addMessage('assistant','Synthetic chart.');addImage(message.body,{type:'visualization',spec},complete);return message;
 };
 let message=create();
 showRuntime(message.body,'litert');
 assert(message.body.querySelector('.message-runtime').textContent==='Selected: LiteRT','selected task runtime is visible');
 const chart=()=>[...document.querySelectorAll('.gemma-chart-controls')].at(-1);
 assert(chart().querySelectorAll('button').length===3,'three chart controls');
 assert([...chart().querySelectorAll('button')].every(b=>b.getBoundingClientRect().height>=44),'44-pixel targets');
 const historyBefore=JSON.stringify(state.history);
 $('prompt').value='show line chart';await sendChat();
 assert(chart().querySelector('[data-chart-view=line]').getAttribute('aria-pressed')==='true','typed command changes current chart');
 await transcriptionReview.start({text:'Show chart data.',check:{state:'disabled'}});
 $('prompt').value='Show chart data.';await sendChat();
 assert(chart().querySelector('details').open,'confirmed transcript uses ordinary send route');
 assert([...chart().querySelectorAll('tbody tr')].map(r=>r.textContent).join('|')==='Utrecht17|Amsterdam30','data labels and amounts exact');
 assert(JSON.stringify(spec)===original&&JSON.stringify(state.history)===historyBefore,'source and conversation history unchanged');
 assert(requests===0,'zero model requests for view changes');
 message=create(false);
 $('prompt').value='show bar chart';await sendChat();
 assert([...chart().querySelectorAll('button')].every(b=>b.disabled),'unfinished chart blocks view routing');
 GemmaChartViews.finish(message.body,false);GemmaChartViews.finish(message.body,true);
 assert([...chart().querySelectorAll('button')].every(b=>b.disabled),'Stop rejects late completion');
 assert(!GemmaChartViews.route('say "show line chart"').handled,'quoted literal does not route');
 assert(!GemmaChartViews.route('show line chart and delete it').handled,'compound request does not route');
 message=create();$('prompt').value='show chart data';await sendChat();
 localStorage.setItem('gemma.history',JSON.stringify([{role:'assistant',content:'Synthetic chart.',images:[{type:'visualization',spec}],timestamp:new Date().toISOString(),runtimeBackend:'litert'}]));
 return {checks,modelRequests:requests,modelInputTokens:0,sourceUnchanged:true,
   limits:'Synthetic full-app route/confirmed transcript; no live microphone, physical audio or independent screen-reader acceptance.'};
})()
