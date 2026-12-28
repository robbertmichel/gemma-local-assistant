const assert=require('node:assert/strict');
const vm=require('node:vm'), fs=require('node:fs');
const Review=require('../web/static/transcription_review.js');
const app=fs.readFileSync('web/static/app.js','utf8');
async function main() {
  let complete;
  const updates=[];
  const review=new Review({fetchJob:()=>new Promise(resolve=>{complete=resolve;}),onUpdate:item=>updates.push(item)});
  const pending=review.start({text:'Keep the invoice',check:{job:'one'}});
  const claimed=review.markSent('Keep the invoice');
  assert.equal(claimed.pending,true); assert.equal(claimed.sent,true);
  assert.equal(review.markSent('Keep the invoice'),null);
  complete({state:'done',result:{state:'different',needs_clarification:true,alternative:'Delete the invoice'}});
  await pending;
  assert.equal(updates.at(-1).sent,true);
  assert.equal(updates.at(-1).alternative,'Delete the invoice');
  review.clear();
  const stale=review.start({text:'Old clip',check:{job:'old'}});
  review.clear(); const count=updates.length;
  complete({state:'done',result:{state:'different',needs_clarification:true,alternative:'Stale'}});
  await stale; assert.equal(updates.length,count);

  const disabled=new Review({fetchJob:()=>assert.fail('Disabled checking must not poll'),onUpdate:()=>{}});
  await disabled.start({text:'Apple text',check:{state:'disabled'}},{keepDraft:true});
  assert.equal(disabled.current.outcome,'unchecked');assert.equal(disabled.current.primary,'Apple text');
  const uncertainReport={state:'uncertain',needs_clarification:true,alternative:'Thank you'};
  const silence=new Review({fetchJob:async()=>({state:'done',result:uncertainReport}),onUpdate:()=>{}});
  await silence.start({text:'',check:{job:'silent-recording'}});
  assert.equal(silence.current.alternative,'');
  assert.equal(silence.current.needs_clarification,false);
  assert.equal(silence.current.message,'Apple did not transcribe any words. Record again or type your message.');
  const noSpeech={...silence.current};
  assert.equal(uncertainReport.alternative,'Thank you'); // Preserve raw checker evidence.
  await silence.start({text:'Nora paid thirteen euros',check:{job:'quiet-speech'}});
  assert.equal(silence.current.alternative,'Thank you'); // Do not suppress a nonempty primary's review.
  assert.equal(silence.current.needs_clarification,true);
  // Live silence was also labelled confident wording: confidence cannot establish speech.
  // Replace the earlier rescue-policy oracle; empty Apple now requires a new recording or typing.
  for (const outcome of ['wording','different','agree']) {
    const raw={state:outcome,needs_clarification:outcome!=='agree',alternative:outcome==='agree'?'':'Thank you'};
    const quarantined=new Review({fetchJob:async()=>({state:'done',result:raw}),onUpdate:()=>{}});
    await quarantined.start({text:'  ',check:{job:'no-primary'}});
    assert.equal(quarantined.current.alternative,'');
    assert.equal(quarantined.current.needs_clarification,false);
    assert.equal(quarantined.current.outcome,'empty');
    assert.equal(raw.alternative,outcome==='agree'?'':'Thank you');
  }
  await disabled.start({text:'Apple text',check:{state:'disabled'}});
  assert.equal(disabled.current,null);

  const primary={value:'Apple transcript',checked:false,focus(){}};
  const element=()=>({replaceChildren(){},append(){},setAttribute(){},querySelector(){return null;},querySelectorAll(){return [];},classList:{add(){},remove(){}}});
  const state={busy:false,history:[],attachment:null,attachmentFresh:false};
  let posted,stops=0;
  const pendingReview=new Review({fetchJob:()=>new Promise(()=>{}),onUpdate:()=>{}});
  pendingReview.start({text:primary.value,check:{job:'running'}});
  const sandbox={GemmaTranscriptionReview:Review,state,transcriptionReview:pendingReview,$:()=>primary,stopSpeech(){},unlockAudio(){},formatText:text=>text,
    GemmaVisualControls:require('../web/static/visual_controls.js'),
    addMessage:()=>({timestamp:'now',body:element(),content:{}}),document:{createElement:element},
    showWorking(){},GemmaVoiceMetrics:{start:()=>({mark(){},finish(){}})},crypto:require('node:crypto'),AbortController,
    setBusy:value=>{state.busy=value;},fetch:(_url,options)=>{posted=JSON.parse(options.body);return new Promise(()=>{});},
    stopChat:()=>{stops++;return Promise.resolve();}};
  vm.createContext(sandbox);
  vm.runInContext(app.slice(app.indexOf('function speechEvidenceText('),app.indexOf('function renderTranscriptionReview(')),sandbox);
  vm.runInContext(app.slice(app.indexOf('async function sendChat('),app.indexOf('async function uploadFile(')),sandbox);
  sandbox.sendChat({preventDefault(){}});
  assert.equal(posted.prompt,'Apple transcript'); // Sent while the independent check is still pending.
  const speechId=state.currentTurn.speech.id;
  sandbox.applySpeechEvidence({id:speechId,sent:true,pending:false,outcome:'different',primary:'Apple transcript',alternative:'Other meaning',needs_clarification:true,confirmed:null});
  assert.equal(stops,1);
  assert.equal(state.pendingSteer.automatic,true);
  assert.match(state.currentTurn.userMessage.content.innerHTML,/\n🤬 Whisper heard: Other meaning/);
  assert.match(state.pendingSteer.text,/Neither version is automatically correct/);
  assert.match(state.pendingSteer.text,/Other meaning/);
  sandbox.applySpeechEvidence({id:speechId,sent:true,pending:false,outcome:'different',primary:'Apple transcript',alternative:'Other meaning'});
  assert.equal(stops,1); // No duplicate automatic steer.
  const queued=[];
  const completed={speech:{id:99},prompt:'Original',shown:'Original',previous:[],historyCommitted:true,
    userMessage:{timestamp:'u',content:{}},reply:{timestamp:'a'}};
  const history=[{role:'user',timestamp:'u'},{role:'assistant',timestamp:'a'}];
  const idle={GemmaTranscriptionReview:Review,state:{busy:false,lastSpeechTurn:completed,history},queueMicrotask:fn=>queued.push(fn),
    formatText:text=>text,localStorage:{setItem(){}},addMessage:()=>({timestamp:'followup'}),sendChat:(_event,next)=>{idle.next=next;}};
  vm.createContext(idle);
  vm.runInContext(app.slice(app.indexOf('function speechEvidenceText('),app.indexOf('function renderTranscriptionReview(')),idle);
  idle.applySpeechEvidence({id:99,sent:true,pending:false,outcome:'different',primary:'Original',alternative:'Alternative',needs_clarification:true,confirmed:null});
  assert.equal(queued.length,1); assert.equal(history.length,2);
  queued.shift()();
  assert.equal(idle.next.preserveDraft,true); assert.equal(idle.next.shown,'Original');
  assert.equal(idle.next.speechFollowup,true); assert.equal(idle.next.previous.length,2);
  assert.equal(history[0].speechAlternative,'Alternative');
  assert.match(completed.userMessage.content.innerHTML,/🤬 Whisper heard: Alternative/);
  assert.match(idle.next.prompt,/Alternative/);
  completed.speechEvidence=''; completed.userStopped=true;
  idle.applySpeechEvidence({id:99,sent:true,pending:false,outcome:'different',primary:'Original',alternative:'Alternative'});
  assert.equal(queued.length,0);

  const recorders=[];
  class Recorder { constructor(){this.mimeType='audio/webm';this.state='inactive';recorders.push(this);} start(){this.state='recording';} }
  const field={value:'New request',focus(){},classList:{add(){},remove(){}}};
  let uploaded,reviewed=0;
  const recording={state:{wake:null,recorder:null},navigator:{mediaDevices:{getUserMedia:async()=>({getTracks:()=>[]})}},
    setTimeout:()=>1,clearTimeout(){},
    window:{MediaRecorder:Recorder},MediaRecorder:Recorder,Blob,FormData,$:()=>field,toast(){},
    GemmaVoiceMetrics:{start:()=>({mark(){},finish(){}})},transcriptionReview:{clear(){},start(){reviewed++;}},
    api:()=>new Promise(resolve=>{uploaded=resolve;})};
  vm.createContext(recording);
  vm.runInContext('let recordingGeneration=0;'+app.slice(app.indexOf('async function toggleRecording('),app.indexOf('function beginNewChat(')),recording);
  await recording.toggleRecording();
  recorders[0].ondataavailable({data:new Blob(['clip'])});
  const staleUpload=recorders[0].onstop();
  vm.runInContext('recordingGeneration++;',recording);
  uploaded({text:'Old transcript'}); await staleUpload;
  assert.equal(field.value,'New request'); assert.equal(reviewed,0);
  for (const alternative of ['', 'Hello']) {
    state.pendingSteer=null;
    state.currentTurn=state.lastSpeechTurn={speech:{id:501},shown:'Hello',userMessage:{content:{}}};
    sandbox.applySpeechEvidence({id:501,sent:true,pending:false,outcome:'uncertain',primary:'Hello',alternative});
    assert.equal(stops,1);assert.equal(state.pendingSteer,null);
  }

  const panel={children:[],replaceChildren(){this.children=[];},append(child){this.children.push(child);},classList:{toggle(){}}};
  const input={value:'Hey Gemma, what can you tell me about city builder games?'};
  let confirmed;
  const ui={GemmaTranscriptionReview:Review,applySpeechEvidence(){},$:id=>id==='prompt'?input:panel,
    transcriptionReview:{confirm:text=>{confirmed=text;}},
    document:{createElement:tag=>({tag,handlers:{},addEventListener(name,fn){this.handlers[name]=fn;}})}};
  vm.createContext(ui);
  vm.runInContext(app.slice(app.indexOf('function renderTranscriptionReview('),app.indexOf('const escapeHtml')),ui);
  const preservedDraft=input.value;
  ui.renderTranscriptionReview(noSpeech);
  assert.equal(input.value,preservedDraft);
  assert.deepEqual(panel.children.map(child=>child.textContent),['Apple did not transcribe any words. Record again or type your message.']);
  const item={primary:input.value,alternative:'Hey Gemma, what can you tell me about 2T Builder games?',
    needs_clarification:true,pending:false,confirmed:null,sent:false,message:'Whisper heard different wording.'};
  ui.renderTranscriptionReview(item);
  assert.ok(panel.children.some(child=>child.textContent==='🤬 Whisper heard: 2T'));
  assert.equal(sandbox.speechShown(item.primary,item.alternative),item.primary+'\n\n🤬 Whisper heard: 2T');
  assert.ok(panel.children.some(child=>child.textContent==='Apple heard: '+item.primary));
  assert.deepEqual(panel.children.filter(child=>child.tag==='button').map(child=>child.textContent),
    ['Keep Apple text','Use Whisper text','Use my edited text']);
  assert.equal(input.value,item.primary); // An inferior checker reading never replaces Apple automatically.
  assert.match(sandbox.speechEvidenceText(item),/Prefer a coherent Apple reading/);
  assert.ok(sandbox.speechEvidenceText(item).includes(JSON.stringify(item.alternative)));
  panel.children.find(child=>child.textContent==='Use Whisper text').handlers.click();
  assert.equal(input.value,item.alternative);assert.equal(confirmed,item.alternative);
  input.value='Typed draft';ui.renderTranscriptionReview({...item,pending:true});
  assert.equal(input.value,'Typed draft');
  panel.children.find(child=>child.textContent==='Use Apple text').handlers.click();
  assert.equal(input.value,item.primary);assert.equal(confirmed,item.primary);
  panel.classList.toggle=(name,value)=>{if(name==='hidden') panel.hidden=value;};
  for (const [outcome,alternative] of [
    ['agree','Hey, Gemma. Can you hear me?'],
    ['different','HEY GEMMA CAN YOU HEAR ME'],
    ['agree',''],
  ]) {
    input.value='Hey Gemma, can you hear me?';
    const agreement={...item,primary:input.value,alternative,outcome,needs_clarification:outcome==='different'};
    ui.renderTranscriptionReview(agreement);
    assert.equal(panel.hidden,true);
    assert.equal(panel.children.length,0);
    assert.equal(sandbox.speechShown(agreement.primary,alternative),agreement.primary);
    input.value='My edited draft';
    ui.renderTranscriptionReview(agreement);
    assert.equal(panel.hidden,false);
    assert.equal(input.value,'My edited draft');
    assert.ok(panel.children.every(child=>!child.textContent.includes('Whisper')));
    panel.children.find(child=>child.textContent==='Use Apple text').handlers.click();
    assert.equal(input.value,agreement.primary);
    ui.renderTranscriptionReview({...agreement,confirmed:agreement.primary});
    assert.equal(panel.hidden,true);
  }
  ui.renderTranscriptionReview({...item,primary:input.value,pending:true});
  assert.equal(panel.hidden,false);
  ui.renderTranscriptionReview({...item,primary:input.value,alternative:'',outcome:'unavailable',message:'Check failed.'});
  assert.equal(panel.hidden,false);
  assert.equal(panel.children[0].textContent,'Check failed.');
  const selected='Repeat only. Nora paid €17, not 70. The windows are closed, not open.';
  const evidence=sandbox.speechEvidenceText({...item,primary:selected});
  assert.equal(sandbox.speechReadbackText(selected+'\n\n'+evidence,selected,evidence),selected);
  assert.equal(sandbox.speechReadbackText(selected+'\n\n'+evidence+'\nAdditional guidance',selected,evidence),null);
  assert.equal(sandbox.speechReadbackText(selected,selected,''),null);
  assert.equal(sandbox.speechReadbackText('Different request',selected,evidence),null);
  assert.equal(sandbox.speechReadbackText(evidence,'',evidence),null);
  assert.equal(sandbox.speechReadbackText(evidence,17,evidence),null);
  state.busy=false;state.pendingSteer=null;
  sandbox.sendChat(null,{prompt:selected+'\n\n'+evidence,shown:selected,speechEvidence:evidence,previous:[]});
  assert.equal(posted.speech_text,selected);
  assert.equal(posted.speech_revision,true);
  assert.equal(posted.prompt,selected+'\n\n'+evidence);
  state.busy=false;
  sandbox.sendChat(null,{prompt:selected+'\n\n'+evidence+'\nAdditional guidance',shown:selected,speechEvidence:evidence,previous:[]});
  assert.equal(posted.speech_text,null); // Added guidance stays on the review path.

  console.log('Apple-first sending, steering, source labels, draft choices, silent agreement, stop and stale-result checks passed.');
}
main().catch(error=>{console.error(error);process.exitCode=1;});
