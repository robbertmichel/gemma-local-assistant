(async()=>{
 const checks=[],assert=(ok,message)=>{if(!ok)throw new Error(message);checks.push(message);};
 const a={id:'a'.repeat(32),name:'Synthetic.pdf',pdf:true},b={id:'b'.repeat(32),name:'Other.pdf',pdf:true};
 const original='Nora paid €17, not 70.\nWindows closed.',revised='Nora paid €17.\nBoth windows closed.';
 const sourceFetch=window.fetch,posts=[];let modelRequests=0;
 const fetchChecked=(url,options={})=>{
  if(String(url).includes('/api/chat')) {modelRequests++;throw new Error('Review view requested a model');}
  if(options.method==='POST'&&String(url).startsWith('/api/pdf/review/')) posts.push(JSON.parse(options.body));
  return sourceFetch(url,options);
 };
 window.fetch=fetchChecked;setAttachment(a);await scanPdf(true);
 assert(!$('reviewModal').classList.contains('hidden'),'actual PDF review modal opens');
 assert(reviewViews.snapshot().original===original&&reviewViews.snapshot().revised===revised,'source strings and amounts exact');
 assert([...document.querySelectorAll('.review-tabs button')].every(node=>node.getBoundingClientRect().height>=44),'44-pixel review targets');
 const savedHistory=JSON.stringify(state.history),savedSource=JSON.stringify(state.reviewPage);
 setReviewView('diff');
 const reconstruct=excluded=>[...$('reviewDiff').children].filter(n=>n.tagName!==excluded).map(n=>n.textContent).join('');
 assert(reconstruct('INS')===original&&reconstruct('DEL')===revised,'Diff reconstructs both texts exactly');
 await saveReview('selected');assert($('saveReview').disabled&&posts.length===0,'Diff cannot approve or save narration');
 setReviewView('proposed');const edited='Nora paid €13.\n<em>Edited text</em>';
 $('reviewText').value=edited;$('reviewText').dispatchEvent(new Event('input',{bubbles:true}));
 setReviewView('original');assert($('reviewText').value===original&&$('reviewText').readOnly,'Original stays exact and read-only');
 setReviewView('diff');assert(!$('reviewDiff').querySelector('em,img,script'),'Diff renders markup literally');
 setReviewView('proposed');assert($('reviewText').value===edited&&!$('reviewText').readOnly,'view changes preserve unsaved edits');
 $('prompt').value='show diff';await sendChat();
 assert(reviewViews.snapshot().view==='diff'&&$('prompt').value==='','ordinary send routes review command with attachment locally');
 await transcriptionReview.start({text:'Show revised.',check:{state:'disabled'}});
 $('prompt').value='Show revised.';await sendChat();
 assert(reviewViews.snapshot().view==='revised','confirmed transcript uses local review routing');
 state.busy=true;$('prompt').value='show original';await sendChat();state.busy=false;
 assert(reviewViews.snapshot().view==='revised'&&modelRequests===0,'busy review command never steers model');
 $('reviewCommand').focus();$('reviewCommand').value='show diff';
 $('reviewCommands').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));
 assert(reviewViews.snapshot().view==='diff'&&document.activeElement===$('reviewCommand'),'modal command changes view without taking focus');
 assert(JSON.stringify(state.history)===savedHistory&&JSON.stringify(state.reviewPage)===savedSource,'view changes preserve source and conversation history');
 state.reviewIndex=1;await loadReviewPage();state.reviewIndex=0;await loadReviewPage();setReviewView('proposed');
 assert($('reviewText').value===edited,'page navigation retains unsaved edits');
 await saveReview('selected');assert(posts.length===1&&posts[0].mode==='custom'&&posts[0].text===edited,'only explicit approval saves exact edited text');
 assert(reviewViews.snapshot().id.endsWith('-2'),'explicit approval advances to next unreviewed page');
 const reply=data=>new Response(JSON.stringify(data),{status:200,headers:{'Content-Type':'application/json'}});
 let latePage;
 window.fetch=(url,options)=>String(url).endsWith('/2')&&options?.method!=='POST'?
   new Promise(resolve=>{latePage=resolve;}):fetchChecked(url,options);
 const oldPage=loadReviewPage();assert(!reviewViews.snapshot(),'loading page disables stale controls');
 closeReviewModal();setAttachment(b);await scanPdf(true);
 const newPage=JSON.stringify(reviewViews.snapshot());
 latePage(reply({raw:'OLD RESPONSE',proposed:'OLD RESPONSE',image:'',reason:'Old',choice:null}));await oldPage;
 assert(JSON.stringify(reviewViews.snapshot())===newPage,'late page from old attachment cannot replace current content');
 window.fetch=fetchChecked;closeReviewModal();
 let lateScan;window.fetch=(url,options)=>String(url)==='/api/pdf/scan'?
   new Promise(resolve=>{lateScan=resolve;}):fetchChecked(url,options);
 const oldScan=scanPdf(true);closeReviewModal();
 lateScan(reply({issues:[{page:1}],choices:{},remaining:1}));await oldScan;
 assert($('reviewModal').classList.contains('hidden')&&!reviewViews.snapshot(),'closing pending scan prevents modal reopening');
 window.fetch=fetchChecked;setAttachment(a);await scanPdf(true);setReviewView('proposed');
 let lateSave;window.fetch=(url,options)=>options?.method==='POST'&&String(url).startsWith('/api/pdf/review/')?
   new Promise(resolve=>{lateSave=resolve;}):fetchChecked(url,options);
 const oldSave=saveReview('selected');setAttachment(b);await scanPdf(true);
 const otherReview=state.review,otherSource=JSON.stringify(reviewViews.snapshot());
 lateSave(reply({remaining:0}));await oldSave;
 assert(state.review===otherReview&&JSON.stringify(reviewViews.snapshot())===otherSource&&!$('reviewModal').classList.contains('hidden'),
   'late save acknowledgment cannot approve or close another document');
 window.fetch=fetchChecked;setAttachment(a);await scanPdf(true);setReviewView('proposed');
 let finishReturned;window.fetch=(url,options)=>options?.method==='POST'&&String(url).startsWith('/api/pdf/review/')?
   new Promise(resolve=>{finishReturned=resolve;}):fetchChecked(url,options);
 const savedThenReturned=saveReview('selected');
 state.reviewIndex=1;await loadReviewPage();state.reviewIndex=0;await loadReviewPage();
 const returnedToken=reviewViews.snapshot().token;
 finishReturned(reply({remaining:0}));await savedThenReturned;
 assert(!$('reviewModal').classList.contains('hidden')&&reviewViews.snapshot()?.token===returnedToken,
   'save acknowledgment cannot close a page revisited after the save started');
 window.fetch=fetchChecked;await scanPdf(true);setReviewView('proposed');
 let finishEditing;window.fetch=(url,options)=>options?.method==='POST'&&String(url).startsWith('/api/pdf/review/')?
   new Promise(resolve=>{finishEditing=resolve;}):fetchChecked(url,options);
 const savedThenEdited=saveReview('selected');
 $('reviewText').value='Newer edit after Save';$('reviewText').dispatchEvent(new Event('input',{bubbles:true}));
 finishEditing(reply({remaining:0}));await savedThenEdited;
 assert(!$('reviewModal').classList.contains('hidden')&&reviewViews.snapshot()?.revised==='Newer edit after Save',
   'save acknowledgment preserves edits made while saving');
 window.fetch=fetchChecked;setAttachment(b);setAttachment(a);await scanPdf(true);setReviewView('proposed');
 $('reviewText').value='PRIVATE UNSAVED DRAFT';$('reviewText').dispatchEvent(new Event('input',{bubbles:true}));
 setReviewView('diff');
 assert(!sessionStorage.getItem('gemma.pdf.review.views').includes('PRIVATE'),'view persistence excludes private draft text');
 assert(modelRequests===0,'zero model requests for all review view commands');
 return {checks,modelRequests,modelInputTokens:0,sourceUnchanged:true,
   limits:'Synthetic full-app PDF review; no actual PDF extraction, live microphone or independent screen-reader acceptance.'};
})()
