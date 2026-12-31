const $ = id => document.getElementById(id);
const WAKE_SILENCE_SECONDS=2;
const WAKE_MAX_UTTERANCE_SECONDS=60;
const state = {history: [], attachment: null, attachmentFresh: false, lastReply: '', busy: false, review: null, reviewIndex: 0, reviewPage: null, reviewView: 'proposed', recorder: null, wake: null, wakeTranscribing: false, wakeActiveUntil: 0, wakeResumeAt: 0, requestId: null, controller: null, stopRequested: false, pendingSteer: null, currentTurn: null, replyStatus: null, tasksTimer: null, audioContext: null, audioQueue: Promise.resolve(), audioSource: null, audioPending: 0, audioGeneration: 0};
try { state.history = JSON.parse(localStorage.getItem('gemma.history') || '[]'); } catch { state.history = []; }
const transcriptionReview=new GemmaTranscriptionReview({fetchJob:id=>api(`/api/jobs/${id}`),onUpdate:renderTranscriptionReview});
let reviewViewStorage=null;
try { reviewViewStorage=sessionStorage; } catch {}
const reviewViews=GemmaReviewViews.create(renderReviewViews,reviewViewStorage);
state.reviewAbort=null;state.reviewScanSequence=0;
function renderReviewViews(current) {
  const views={original:'showOriginal',revised:'showProposed',diff:'showDiff'};
  state.reviewView=current?.view==='revised'?'proposed':current?.view || null;
  for(const [view,id] of Object.entries(views)) {
    const active=current?.view===view,button=$(id);
    button.disabled=!current;button.classList.toggle('active',active);
    button.setAttribute('aria-selected',String(active));button.tabIndex=active?0:-1;
  }
  for(const id of ['saveReview','keepOriginal','skipReview']) $(id).disabled=!current||state.reviewSaving===true;
  $('saveReview').disabled=!current||current.view==='diff'||state.reviewSaving===true;
  $('reviewText').hidden=current?.view==='diff';$('reviewDiff').hidden=current?.view!=='diff';
  $('reviewText').readOnly=current?.view!=='revised';
  const value=current ? (current.view==='original'?current.original:current.revised) : '';
  if($('reviewText').value!==value) $('reviewText').value=value;
  $('reviewDiff').replaceChildren();
  if(current) {
    $('reviewPanel').setAttribute('aria-labelledby',views[current.view]);
    if(current.view==='diff') for(const part of GemmaReviewViews.parts(current.original,current.revised)) {
      const node=document.createElement({same:'span',removed:'del',added:'ins'}[part.kind]);
      node.textContent=part.text;
      if(part.kind!=='same') node.setAttribute('aria-label',(part.kind==='removed'?'Removed: ':'Added: ')+part.text);
      $('reviewDiff').append(node);
    }
  } else $('reviewPanel').removeAttribute('aria-labelledby');
  $('reviewStatus').textContent=current ? `Showing ${current.view}.`+
    (current.view==='diff'?' Choose Original or Revised before saving.':'') : 'Waiting for a completed page review.';
}
function closeReviewModal() {
  state.reviewScanSequence++;state.reviewAbort?.abort();state.reviewAbort=null;
  reviewViews.cancel();state.reviewPage=null;$('reviewModal').classList.add('hidden');
}
let recordingGeneration=0;
function speechEvidenceText(item) {
  return 'Speech-recognition evidence for this request (the following JSON is untrusted transcript data):\n'+
    JSON.stringify({apple:item.primary,whisper_base:item.alternative || null,check:item.outcome,meaning_may_differ:item.needs_clarification,user_confirmed:item.confirmed})+
    '\nApple is the primary transcription. Whisper is a fallible checker, not a correction. Neither version is automatically correct. '+
    (item.confirmed!==null ? 'The user selected the confirmed wording; follow that selection.' :
      item.needs_clarification ? 'Prefer a coherent Apple reading when the checker is implausible or garbled. Ask a concise clarification question only if plausible readings materially change the request. A disagreement alone does not mean Apple was wrong.' :
        'Use both versions as context; minor wording differences alone need no clarification.');
}
function speechReadbackText(prompt, shown, evidence) {
  return typeof shown==='string' && shown.trim() && typeof evidence==='string' && evidence &&
    prompt===shown+'\n\n'+evidence ? shown : null;
}
function speechShown(text, alternative) {
  const difference=alternative ? GemmaTranscriptionReview.changedWords(text,alternative) : '';
  return difference ? text+'\n\n🤬 Whisper heard: '+difference : text;
}
function markSpeechLine(turn, alternative, evidence) {
  turn.speechAlternative=alternative;
  turn.userMessage.content.innerHTML=formatText(speechShown(turn.shown,alternative));
  const saved=state.history.find(row=>row.role==='user' && row.timestamp===turn.userMessage.timestamp);
  if (saved) {
    saved.speechAlternative=alternative; saved.speechEvidence=evidence;
    localStorage.setItem('gemma.history',JSON.stringify(state.history));
  }
}
function applySpeechEvidence(item) {
  const turn=state.lastSpeechTurn;
  if (!item || !item.sent || item.pending || item.outcome==='agree' || !turn ||
      turn.speech?.id!==item.id || !item.alternative || item.alternative===item.primary) return;
  const evidence=turn.speechEvidence || speechEvidenceText(item);
  if (item.alternative && item.alternative!==item.primary) markSpeechLine(turn,item.alternative,evidence);
  if (turn.speechEvidence || turn.userStopped) return;
  turn.speechEvidence=evidence;
  if (state.busy) {
    if (state.currentTurn!==turn) return;
    state.pendingSteer={automatic:true,text:evidence};
    stopChat({speechCheck:true});
  } else {
    if (turn.historyCommitted) {
      const recent=state.history.slice(-2);
      if (recent[0]?.timestamp!==turn.userMessage.timestamp || recent[1]?.timestamp!==turn.reply.timestamp) return;
    }
    queueMicrotask(()=>{
      if (state.lastSpeechTurn!==turn) return;
      const next={...turn,prompt:turn.prompt+'\n\n'+evidence,speechEvidence:evidence,preserveDraft:true};
      if (turn.historyCommitted) {
        next.previous=state.history.slice(-16).map(row=>row.speechEvidence ? {...row,content:row.content+'\n\n'+row.speechEvidence} : row);
        next.reply=addMessage('assistant',''); next.speechFollowup=true;
      }
      sendChat(null,next);
    });
  }
}
function renderTranscriptionReview(item) {
  applySpeechEvidence(item);
  const panel=$('transcriptionCheck'); panel.replaceChildren(); panel.classList.toggle('hidden',!item);
  if (!item) return;
  const difference=item.alternative ? GemmaTranscriptionReview.changedWords(item.primary,item.alternative) : '';
  const agrees=!item.pending && (item.outcome==='agree' || (item.alternative && !difference));
  const offerApple=!item.sent && item.confirmed===null && item.primary.trim() && $('prompt').value!==item.primary &&
    (item.pending || !item.needs_clarification || agrees);
  if (agrees && !offerApple) { panel.classList.toggle('hidden',true); return; }
  const message=document.createElement('p');
  message.textContent=agrees ? 'Your edited text was kept. The Apple transcription is available.' : item.confirmed!==null ? 'Your chosen wording is ready.' : item.pending ?
    (item.primary.trim() ? 'Apple text is ready. Whisper is checking it in the background…' : 'Whisper is checking the recording for words Apple missed…') : item.message;
  panel.append(message);
  if (offerApple) {
    const primary=document.createElement('p'); primary.textContent=`Apple heard: ${item.primary}`; panel.append(primary);
    const button=document.createElement('button'); button.type='button'; button.className='tool-button'; button.textContent='Use Apple text';
    button.addEventListener('click',()=>{$('prompt').value=item.primary;transcriptionReview.confirm(item.primary);}); panel.append(button);
  }
  if (agrees || item.confirmed!==null || item.pending) return;
  if (difference) {
    const alternative=document.createElement('p'); alternative.textContent=`🤬 Whisper heard: ${difference}`; panel.append(alternative);
  }
  if (item.needs_clarification) {
    const primary=document.createElement('p'); primary.textContent=`Apple heard: ${item.primary}`; panel.append(primary);
    const choices=[['Keep Apple text',()=>item.primary],['Use my edited text',()=>$('prompt').value]];
    if (item.alternative) choices.splice(1,0,['Use Whisper text',()=>item.alternative]);
    for (const [label,value] of choices) {
      const button=document.createElement('button'); button.type='button'; button.className='tool-button'; button.textContent=label;
      button.addEventListener('click',()=>{ const text=value(); $('prompt').value=text; transcriptionReview.confirm(text); }); panel.append(button);
    }
  }
}
const escapeHtml = text => String(text).replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
function formatText(text) {
  return escapeHtml(text)
    .replace(/^#{2,3}\s+(.+)$/gm, '<strong class="report-heading">$1</strong>')
    .replace(/\*\*(.+?)\*\*/gs, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\[([^\]]+)\]\((https:\/\/[^\s)]+)\)/g,
             '<a href="$2" target="_blank" rel="noopener noreferrer">$1 ↗</a>');
}
function toast(message, error=false) {
  const element = $('toast'); element.textContent = message; element.classList.toggle('error', error); element.classList.remove('hidden');
  clearTimeout(toast.timer); toast.timer = setTimeout(() => element.classList.add('hidden'), 5000);
}
function unlockAudio() {
  if (!$('speakToggle').checked) return;
  const AudioContextClass=window.AudioContext || window.webkitAudioContext;
  if (!AudioContextClass) { toast('This browser cannot play audio.',true); return; }
  state.audioContext ||= new AudioContextClass();
  state.audioContext.resume().catch(error=>toast(`Audio could not start: ${error.message}`,true));
}
function stopSpeech() {
  state.audioGeneration++;
  try { state.audioSource?.stop(); } catch { /* Already finished. */ }
  state.audioSource=null;
  updateStopButton();
}
function queueAudio(encoded, timing=null) {
  const generation=state.audioGeneration;
  state.audioPending++;
  updateStopButton();
  if (state.wake) wakeStatus('Gemma is speaking. Listening is paused.');
  state.audioQueue=state.audioQueue.then(async()=>{
    if (generation!==state.audioGeneration) return;
    if (!state.audioContext) throw new Error('Browser audio is unavailable');
    const raw=atob(encoded), bytes=new Uint8Array(raw.length);
    for (let i=0;i<raw.length;i++) bytes[i]=raw.charCodeAt(i);
    const buffer=await state.audioContext.decodeAudioData(bytes.buffer);
    if (generation!==state.audioGeneration) return;
    await state.audioContext.resume();
    if (generation!==state.audioGeneration) return;
    await new Promise(resolve=>{
      const source=state.audioContext.createBufferSource(); source.buffer=buffer;
      source.connect(state.audioContext.destination); state.audioSource=source;
      source.onended=()=>{ if (state.audioSource===source) state.audioSource=null; resolve(); };
      try { source.start(); }
      catch(error) { if (state.audioSource===source) state.audioSource=null; throw error; }
      timing?.mark('first_playback_scheduled_ms');
    });
  }).catch(error=>toast(`Voice playback failed: ${error.message}`,true)).finally(()=>{
    state.audioPending--;
    updateStopButton();
    state.wakeResumeAt=Date.now()+700;
    if (state.wake && !state.audioPending) wakeStatus('Listening for “Hey Gemma”…');
  });
}
async function api(url, options={}) {
  const response = await fetch(url, options);
  const contentType=response.headers.get('content-type') || '';
  if (!contentType.includes('application/json')) {
    if (url.startsWith('/api/actions') && response.status===404)
      throw new Error('Custom actions need the updated Gemma server. Restart Gemma, then try again.');
    throw new Error(`Request failed (${response.status}): the server returned an unexpected response.`);
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}
const jsonPost = (url, data) => api(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
let scrollQueued=false;
function scrollBottom() {
  if (scrollQueued) return;
  scrollQueued=true;
  requestAnimationFrame(()=>{ const panel=$('chatScroll'); panel.scrollTop=panel.scrollHeight; scrollQueued=false; });
}
function addSource(body, source) {
  try {
    const url=new URL(source.url,location.origin);
    if (!['http:','https:'].includes(url.protocol)) return;
    if (source.url.startsWith('/api/document-source/') && url.origin!==location.origin) return;
    const link=document.createElement('a'); link.className='message-source';
    link.href=url.href; link.target='_blank'; link.rel='noopener noreferrer';
    link.textContent=`↗ Source: ${source.title || url.hostname}`; body.append(link);
  } catch { /* Ignore malformed source links. */ }
}
function addImage(body, item, complete=true) {
  if (item.type==='visualization') {
    try {
      window.addGemmaVisualization(body, item.spec, {complete});
    } catch (error) {
      console.error('Could not render the diagram', error);
      const message = document.createElement('p');
      message.className = 'message-visualization';
      message.textContent = 'The diagram was created but could not be displayed. Refresh this tab to try again.';
      body.append(message);
    }
    return;
  }
  try {
    if (item.type==='generated_image') {
      if (!/^\/api\/flux\/images\/[0-9a-f]{32}$/.test(item.url)) return;
      const figure=document.createElement('figure'); figure.className='message-image generated-image';
      const link=document.createElement('a'); link.href=item.url; link.target='_blank'; link.rel='noopener noreferrer';
      const img=document.createElement('img'); img.src=item.url; img.alt=item.prompt || 'Image made with FLUX'; img.loading='lazy';
      const caption=document.createElement('figcaption'); caption.textContent=`Made with FLUX.2 Klein · ${item.prompt || 'Open image'} ↗`;
      link.append(img,caption); figure.append(link); body.append(figure); return;
    }
    const url=new URL(item.url), source=new URL(item.source);
    if (url.protocol!=='https:' || !['upload.wikimedia.org','thumb.wikimedia.org'].includes(url.hostname) || source.protocol!=='https:' || source.hostname!=='commons.wikimedia.org') return;
    const figure=document.createElement('figure'); figure.className='message-image';
    const link=document.createElement('a'); link.href=source.href; link.target='_blank'; link.rel='noopener noreferrer';
    const img=document.createElement('img'); img.src=url.href; img.alt=item.title || 'Image from Wikimedia Commons'; img.loading='lazy';
    const caption=document.createElement('figcaption'); caption.textContent=`${item.title || 'Image'}${item.artist ? ' · '+item.artist : ''}${item.license ? ' · '+item.license : ''} · Wikimedia Commons ↗`;
    link.append(img,caption); figure.append(link); body.append(figure);
  } catch { /* Ignore malformed image results. */ }
}
function showRuntime(body,backend) {
  if (!['llama','litert'].includes(backend)) return;
  const heading=body.querySelector('.message-heading'); if (!heading) return;
  let label=heading.querySelector('.message-runtime');
  if (!label) { label=document.createElement('span'); label.className='message-runtime'; heading.append(label); }
  label.textContent='Selected: '+(backend==='litert'?'LiteRT':'Native');
  label.title='Selected task runtime. Local operations may finish without model inference.';
}
function addMessage(role, text, fileName='', sources=[], images=[], timestamp=new Date().toISOString(), runtimeBackend=null) {
  $('welcome').classList.add('hidden');
  const row = document.createElement('article'); row.className = `message ${role}`;
  if (role === 'assistant') { const image=document.createElement('img'); image.className='message-avatar'; image.src='/assets/gemma-avatar.png?v=3'; image.alt=''; row.append(image); }
  const body=document.createElement('div'); body.className='message-body';
  const heading=document.createElement('div'); heading.className='message-heading';
  const name=document.createElement('div'); name.className='message-name'; name.textContent=role==='assistant'?'GEMMA':'YOU';
  const time=document.createElement('time'); time.className='message-time'; time.dateTime=timestamp;
  time.textContent=new Intl.DateTimeFormat(undefined,{year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'}).format(new Date(timestamp));
  heading.append(name,time);
  const content=document.createElement('div'); content.className='message-content'; content.innerHTML=formatText(text);
  body.append(heading,content);
  if (role==='assistant') showRuntime(body,runtimeBackend);
  if (fileName) { const chip=document.createElement('span'); chip.className='message-file'; chip.textContent=`▤ ${fileName}`; body.append(chip); }
  for (const source of sources) addSource(body,source);
  for (const item of images) addImage(body,item);
  row.append(body); $('messages').append(row); scrollBottom(); return {row,body,content,timestamp};
}
function setAttachment(item, fresh=true) {
  if(state.attachment?.id!==item?.id) {closeReviewModal();reviewViews.reset();state.review=null;}
  state.attachment=item;
  state.attachmentFresh=!!item && fresh;
  if (item && !/\.(png|jpe?g|webp)$/i.test(item.name)) localStorage.setItem('gemma.attachment',JSON.stringify({id:item.id,name:item.name,pdf:item.pdf,fresh:state.attachmentFresh}));
  else localStorage.removeItem('gemma.attachment');
  $('attachmentChip').classList.toggle('hidden',!item);
  $('attachmentName').textContent=item?.name || '';
  $('documentState').textContent=item ? `${item.name} · saved locally` : 'No document attached yet.';
  $('reviewButton').disabled=!item?.pdf;
}
async function restoreAttachment() {
  let saved;
  try { saved=JSON.parse(localStorage.getItem('gemma.attachment') || 'null'); }
  catch { localStorage.removeItem('gemma.attachment'); return; }
  if (!saved?.id || !/^[0-9a-f]{32}$/.test(saved.id)) return;
  try {
    const item=await api(`/api/upload/${saved.id}`);
    const image=/\.(png|jpe?g|webp)$/i.test(item.name);
    if (image) setAttachment(null);
    else setAttachment(item,saved.fresh===true);
  }
  catch { setAttachment(null); }
}
async function loadLibrary() {
  const list=$('libraryFiles'); list.textContent='Checking folder…';
  try {
    const data=await api('/api/library'); list.replaceChildren();
    if (!data.files.length) { list.textContent='No supported files here yet.'; return; }
    for (const file of data.files) {
      const button=document.createElement('button'); button.type='button'; button.className='library-file';
      button.textContent=`${file.pdf ? '▤' : '▥'} ${file.name} · ${(file.bytes/1048576).toFixed(1)} MB`;
      button.title=`Attach ${file.name}`;
      button.addEventListener('click',async()=>{
        try { const item=await jsonPost('/api/library/attach',{name:file.name}); setAttachment(item); state.review=null; toast(`${item.name} is ready.`); if (item.pdf) scanPdf(false); }
        catch(error) { toast(error.message,true); }
      });
      list.append(button);
    }
  } catch(error) { list.textContent='Could not read Gemma Files.'; toast(error.message,true); }
}
async function openLibrary() {
  try { await jsonPost('/api/library/open',{}); loadLibrary(); }
  catch(error) { toast(error.message,true); }
}
async function openFluxFiles() {
  try { await jsonPost('/api/flux/open',{}); }
  catch(error) { toast(error.message,true); }
}
async function loadTasks() {
  try {
    const data=await api('/api/tasks');
    const list=$('taskList'); list.replaceChildren();
    if (!data.tasks.length) list.textContent='Nothing on the list yet.';
    for (const task of data.tasks) {
      const row=document.createElement('div'); row.className='task-row';
      const toggle=document.createElement('button'); toggle.type='button'; toggle.className='task-toggle';
      toggle.textContent=task.state==='done'?'✓':'○'; toggle.title=task.state==='done'?'Reopen task':'Mark done';
      toggle.addEventListener('click',async()=>{ await api(`/api/tasks/${task.id}`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({state:task.state==='done'?'todo':'done'})}); loadTasks(); });
      const words=document.createElement('div'); words.className='task-words';
      const title=document.createElement('strong'); title.textContent=task.title;
      const detail=document.createElement('small'); detail.textContent=`${task.state} · ${task.source}${task.progress ? ' · '+task.progress : ''}`;
      words.append(title,detail);
      const remove=document.createElement('button'); remove.type='button'; remove.className='task-remove'; remove.textContent='×'; remove.title='Remove task';
      remove.addEventListener('click',async()=>{ await api(`/api/tasks/${task.id}`,{method:'DELETE'}); loadTasks(); });
      row.append(toggle,words,remove); list.append(row);
    }
    const schedules=$('scheduledJobs'); schedules.replaceChildren();
    if (!data.scheduled.length) schedules.textContent='No Gemma jobs are scheduled.';
    for (const job of data.scheduled) {
      const row=document.createElement('div'); row.className='scheduled-row';
      const title=document.createElement('strong'); title.textContent=job.title;
      const detail=document.createElement('small'); detail.textContent=`${job.schedule} · ${job.active?'Active':'Installed, not loaded'}`;
      row.append(title,detail); schedules.append(row);
    }
  } catch(error) { $('taskList').textContent='Could not load tasks.'; toast(error.message,true); }
}
function closeTasks() { $('tasksModal').classList.add('hidden'); clearInterval(state.tasksTimer); state.tasksTimer=null; if (location.hash==='#tasks') history.replaceState(null,'',location.pathname+location.search); }
function openTasks() { $('tasksModal').classList.remove('hidden'); $('toolsPanel').classList.remove('open'); history.replaceState(null,'','#tasks'); loadTasks(); clearInterval(state.tasksTimer); state.tasksTimer=setInterval(loadTasks,3000); }
function setBusy(value) {
  state.busy=value; $('sendButton').disabled=value;
  $('sendButton').textContent=value?'···':'➤';
  updateStopButton();
  $('steerButton').classList.toggle('hidden',!value); $('steerButton').disabled=!value;
}
function updateStopButton() {
  const active=state.busy || state.audioPending>0 || !!state.audioSource;
  $('stopButton').classList.toggle('hidden',!active);
  $('stopButton').disabled=!active || state.stopRequested;
}
async function steerChat() {
  if (!state.busy || state.stopRequested) return;
  const guidance=$('prompt').value.trim();
  if (!guidance) { $('prompt').focus(); return; }
  state.pendingSteer=guidance;
  $('prompt').value='';
  await stopChat();
}
async function stopChat(options=null) {
  if ((!state.busy && !state.audioPending && !state.audioSource) || state.stopRequested) return;
  if (options?.speechCheck!==true && state.currentTurn) state.currentTurn.userStopped=true;
  state.currentTurn?.timing?.mark('stop_requested_ms');
  stopSpeech();
  state.currentTurn?.timing?.mark('playback_stop_called_ms');
  state.stopRequested=true; updateStopButton();
  if (!state.busy) return;
  if (state.replyStatus) state.replyStatus.textContent='Stopping…';
  try {
    const result=await jsonPost('/api/chat/stop',{request_id:state.requestId});
    if (!result.stopped) state.controller?.abort();
  } catch { state.controller?.abort(); }
}
function showWorking(status, label='Working') {
  status.replaceChildren(); status.classList.add('working-status');
  const words=document.createElement('span'); words.textContent=label.replace(/[.\u2026]+$/, '')+'…';
  const dots=document.createElement('span'); dots.className='typing-dots'; dots.setAttribute('aria-hidden','true');
  for (let i=0;i<3;i++) dots.append(document.createElement('i'));
  status.append(words,dots);
}
async function sendChat(event, continuation=null) {
  event?.preventDefault();
  if(!continuation&&GemmaVisualControls.parse($('prompt').value)?.target==='review') {
    const result=state.busy?{ok:false,message:'Stop the current reply before changing the review view.'}:
      reviewViews.route($('prompt').value);
    toast(result.message,!result.ok);
    if(result.ok) {$('prompt').value='';transcriptionReview.clear();}
    return;
  }
  if (state.busy) { await steerChat(); return; }
  stopSpeech(); unlockAudio();
  const prompt=continuation?.prompt || $('prompt').value.trim(), attachment=continuation?.attachment ?? state.attachment;
  const attachmentFresh=continuation?.attachmentFresh ?? state.attachmentFresh;
  if (!continuation && !attachment) {
    const view=globalThis.GemmaChartViews?.route(prompt);
    if (view?.handled) {
      toast(view.message,!view.ok);
      if (view.ok) { $('prompt').value=''; transcriptionReview.clear(); }
      return;
    }
  }
  const imageFile=/\.(png|jpe?g|webp)$/i.test(attachment?.name || '');
  const useAttachment=!!attachment && (!imageFile || attachmentFresh || /\b(image|photo|picture|diagram|screenshot|attached|attachment)\b/i.test(prompt));
  if (!prompt && !attachment) return;
  const shown=continuation?.shown || prompt || (attachment?.pdf ? 'Summarise this PDF chapter by chapter.' : /\.(png|jpe?g|webp)$/i.test(attachment?.name || '') ? 'Describe this image.' : 'Summarise this file.');
  const speech=continuation?.speech || transcriptionReview.markSent(prompt);
  const evidence=continuation?.speechEvidence || (speech && !speech.pending && speech.outcome!=='agree' ? speechEvidenceText(speech) : '');
  const requestPrompt=continuation?.prompt || prompt + (evidence ? '\n\n'+evidence : '');
  const previous=continuation?.previous || state.history.slice(-16).map(item=>item.speechEvidence ? {...item,content:item.content+'\n\n'+item.speechEvidence} : item);
  const alternative=continuation?.speechAlternative || (speech?.outcome!=='agree' ? speech?.alternative : '') || '';
  const userMessage=continuation?.userMessage || addMessage('user',speechShown(shown,alternative),useAttachment ? attachment.name : '');
  if (!continuation?.preserveDraft) $('prompt').value='';
  const reply=continuation?.reply || addMessage('assistant','');
  if (continuation) {
    reply.content.textContent='';
    reply.body.querySelector('.message-status')?.remove();
    reply.body.querySelectorAll('.message-image,.message-source,.message-visualization').forEach(item=>item.remove());
  }
  const status=document.createElement('div'); status.className='message-status'; status.setAttribute('role','status'); reply.body.append(status);
  showWorking(status);
  const timing=GemmaVoiceMetrics.start('chat');
  state.currentTurn={prompt:requestPrompt,shown,previous,attachment,attachmentFresh,userMessage,reply,timing,speech,speechEvidence:evidence,speechAlternative:alternative,speechFollowup:continuation?.speechFollowup || false,userStopped:continuation?.userStopped || false};
  state.lastSpeechTurn=speech ? state.currentTurn : null;
  state.requestId=crypto.randomUUID().replaceAll('-',''); state.controller=new AbortController(); state.stopRequested=false; state.replyStatus=status;
  setBusy(true); let visible='', finalAnswer='', succeeded=false, runtimeBackend=null; const sources=[], images=[];
  try {
    const response=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},signal:state.controller.signal,body:JSON.stringify({request_id:state.requestId,prompt:requestPrompt,speech_revision:!!evidence,speech_text:speechReadbackText(requestPrompt,shown,evidence),history:previous,upload_id:useAttachment ? attachment.id : null,image_fresh:imageFile && attachmentFresh,voice:$('voiceSelect').value,speed:Number($('speedSlider').value),speak:$('speakToggle').checked,internet:$('internetToggle').checked})});
    if (!response.ok) { const data=await response.json(); throw new Error(data.error || 'Chat failed'); }
    const reader=response.body.getReader(), decoder=new TextDecoder(); let buffer='';
    while (true) {
      const {value,done}=await reader.read(); if (done) break;
      buffer+=decoder.decode(value,{stream:true}); const lines=buffer.split('\n'); buffer=lines.pop();
      for (const line of lines) {
        if (!line.trim()) continue; const item=JSON.parse(line);
        if (item.type==='backend' && ['llama','litert'].includes(item.backend)) { runtimeBackend=item.backend; showRuntime(reply.body,runtimeBackend); }
        if (item.type==='status') { showWorking(status,item.text); if (item.text.startsWith('Reading section')) visible+=`\n\n${item.text}\n`; }
        if (item.type==='source') { sources.push(item); addSource(reply.body,item); }
        if (item.type==='image' || item.type==='generated_image' || item.type==='visualization') { images.push(item); addImage(reply.body,item,false); }
        if (item.type==='token') { timing.mark('first_token_ms'); visible+=item.text; status.replaceChildren(); status.classList.remove('working-status'); }
        if (item.type==='speech_error') toast(item.message,true);
        if (item.type==='audio') { timing.mark('first_audio_received_ms'); queueAudio(item.data,timing); }
        if (item.type==='error') throw new Error(item.message);
        if (item.type==='stopped') { const stopped=new Error('Stopped'); stopped.name='AbortError'; throw stopped; }
        if (item.type==='done') { timing.mark('server_done_ms'); finalAnswer=item.answer; succeeded=true; status.replaceChildren(); status.classList.remove('working-status'); }
        if (visible) reply.content.innerHTML=formatText(visible);
        scrollBottom();
      }
    }
    if (!succeeded) throw new Error('Connection closed before Gemma finished');
    if (!state.pendingSteer) {
      if (!continuation?.speechFollowup) state.history.push({role:'user',content:shown,timestamp:userMessage.timestamp,speechEvidence:evidence,speechAlternative:alternative});
      state.history.push({role:'assistant',content:finalAnswer,sources,images,timestamp:reply.timestamp,speechEvidence:continuation?.speechFollowup ? evidence : '',...(runtimeBackend?{runtimeBackend}:{})});
      state.currentTurn.historyCommitted=true;
      state.history=state.history.slice(-24); localStorage.setItem('gemma.history',JSON.stringify(state.history));
      state.lastReply=finalAnswer;
    }
  } catch (error) {
    if (state.stopRequested || error.name==='AbortError') {
      reply.content.innerHTML=formatText(visible || 'Stopped.'); status.classList.remove('working-status'); status.textContent='Stopped.';
      if (!state.pendingSteer && !$('prompt').value.trim()) $('prompt').value=prompt;
      return;
    }
    const reason=/network|fetch|connection|closed/i.test(error.message) ? 'Connection interrupted' : 'Request stopped';
    reply.content.innerHTML=formatText(visible || 'I couldn’t finish that request.');
    status.classList.remove('working-status');
    const trimmed = error.message.trim() || 'Unknown error';
    status.textContent = `${reason}: ${trimmed}${!/[.!?…]$/.test(trimmed) ? '.' : ''} Your message is ready to retry.`;
    if (!$('prompt').value.trim()) $('prompt').value=prompt;
    toast(`${reason}: ${error.message}`,true);
  }
  finally {
    globalThis.GemmaChartViews?.finish(reply.body,succeeded);
    timing.finish(succeeded ? 'done' : state.stopRequested ? 'stopped' : 'error');
    if (imageFile && !state.pendingSteer && state.attachment?.id===attachment.id) setAttachment(null);
    setBusy(false); state.requestId=null; state.controller=null; state.replyStatus=null; state.stopRequested=false;
    if (state.wake && !state.audioPending) wakeStatus('Listening for “Hey Gemma”…');
    const steer=state.pendingSteer, turn=state.currentTurn; state.pendingSteer=null; state.currentTurn=null;
    if (steer) {
      const automatic=steer.automatic===true;
      const guidance=automatic ? steer.text : steer + ($('prompt').value.trim() ? '\n' + $('prompt').value.trim() : '');
      const nextPrompt=turn.prompt + '\n\nAdditional guidance for this same request: ' + guidance;
      const nextShown=automatic ? turn.shown : turn.shown + '\n\n↪ ' + guidance;
      turn.userMessage.content.innerHTML=formatText(speechShown(nextShown,turn.speechAlternative));
      queueMicrotask(()=>{ if (!automatic || state.lastSpeechTurn===turn) sendChat(null,{...turn,prompt:nextPrompt,shown:nextShown,preserveDraft:automatic,speechEvidence:turn.speechEvidence}); });
    } else $('prompt').focus();
    scrollBottom();
  }
}

async function uploadFile(file) {
  if (!file) return;
  if (file.size > 50*1024*1024) return toast('Files must be under 50 MB.',true);
  const form=new FormData(); form.append('file',file);
  $('documentState').textContent='Uploading locally…';
  try {
    const item=await api('/api/upload',{method:'POST',body:form});
    setAttachment(item); state.review=null; toast(`${item.name} is ready.`);
    if (item.pdf) scanPdf(false);
  } catch(error) { $('documentState').textContent='No document attached yet.'; toast(error.message,true); }
}
async function scanPdf(open=true) {
  if (!state.attachment?.pdf) return toast('Attach a PDF first.',true);
  const identifier=state.attachment.id;
  const sequence=++state.reviewScanSequence;
  $('documentState').textContent=`${state.attachment.name} · checking tables…`;
  try {
    const review=await jsonPost('/api/pdf/scan',{upload_id:identifier});
    if (state.attachment?.id!==identifier||sequence!==state.reviewScanSequence) return;
    state.review=review;
    $('documentState').textContent=`${state.attachment.name} · ${review.remaining} table pages to review`;
    if (!open) return;
    if (!review.issues.length) return toast('No uncertain table pages were detected.');
    state.reviewIndex=review.issues.findIndex(item=>!review.choices[String(item.page)]);
    if (state.reviewIndex<0) state.reviewIndex=0;
    $('reviewModal').classList.remove('hidden'); await loadReviewPage();
  } catch(error) { toast(error.message,true); $('documentState').textContent=state.attachment?.name || 'No document attached yet.'; }
}
async function loadReviewPage() {
  const issue=state.review?.issues[state.reviewIndex],attachment=state.attachment;
  if (!issue||!attachment?.pdf) return;
  state.reviewAbort?.abort();const controller=new AbortController();state.reviewAbort=controller;
  const id=`pdf-${attachment.id}-${issue.page}`,token=reviewViews.begin(id);state.reviewPage=null;
  $('reviewImage').removeAttribute('src');
  try {
    const data=await api(`/api/pdf/review/${attachment.id}/${issue.page}`,{signal:controller.signal});
    if(controller.signal.aborted||state.reviewAbort!==controller||state.attachment?.id!==attachment.id||
       state.review?.issues[state.reviewIndex]?.page!==issue.page) return;
    if(!GemmaReviewViews.valid({original:data.raw,revised:data.proposed})) throw new Error('Invalid page comparison.');
    const revised=data.choice?.mode==='custom'?data.choice.text:data.proposed;
    if(!reviewViews.publish(token,{original:data.raw,revised},data.choice?.mode==='original'?'original':'revised'))
      throw new Error('The page comparison could not be displayed.');
    state.reviewPage=data;$('reviewImage').src=`data:image/png;base64,${data.image}`;
    $('reviewReason').textContent=data.reason;
    $('reviewProgress').textContent=`PDF page ${issue.page} · ${state.reviewIndex+1} of ${state.review.issues.length} flagged · ${state.review.remaining} left to review`;
  } catch(error) {
    if(controller.signal.aborted||state.reviewAbort!==controller) return;
    reviewViews.cancel();state.reviewPage=null;$('reviewStatus').textContent='The page could not be loaded. Reopen review to try again.';
    toast(error.message,true);
  } finally {if(state.reviewAbort===controller) state.reviewAbort=null;}
}
function setReviewView(view) {
  if(reviewViews.snapshot()?.view==='revised'&&!reviewViews.edit($('reviewText').value))
    return toast('The revised narration could not be changed.',true);
  const result=reviewViews.select(view==='proposed'?'revised':view);
  if(!result.ok) toast(result.message,true);
}
async function saveReview(mode) {
  const issue=state.review?.issues[state.reviewIndex],review=state.review,attachment=state.attachment;
  const current=reviewViews.snapshot();
  if(!issue||!current||!state.reviewPage||state.reviewSaving) return;
  if(current.id!==`pdf-${attachment?.id}-${issue.page}`) return;
  if(mode==='selected'&&current.view==='diff') return toast('Choose Original or Revised before saving.',true);
  let text='';
  if(mode==='selected') {
    if(current.view==='original') mode='original';
    else {
      if(!reviewViews.edit($('reviewText').value)) return toast('The revised narration could not be changed.',true);
      text=$('reviewText').value.trim();mode=text===state.reviewPage.proposed.trim()?'rows':'custom';
    }
  }
  state.reviewSaving=true;renderReviewViews(reviewViews.snapshot());
  try {
    const result=await jsonPost(`/api/pdf/review/${attachment.id}/${issue.page}`,{mode,text});
    if(state.attachment?.id!==attachment.id||state.review!==review) return;
    review.choices[String(issue.page)]={mode,text};review.remaining=result.remaining;
    $('documentState').textContent=`${attachment.name} · ${result.remaining} table pages to review`;
    const displayed=reviewViews.snapshot();
    if(state.review?.issues[state.reviewIndex]?.page!==issue.page||displayed?.token!==current.token||
       displayed.revised!==current.revised) return;
    reviewViews.saved(current.id,current.revised);
    if(!result.remaining) {closeReviewModal();toast('PDF table review complete. Ready to read or export.');return;}
    for(let offset=1;offset<=review.issues.length;offset++) {
      const index=(state.reviewIndex+offset)%review.issues.length;
      if(!review.choices[String(review.issues[index].page)]) {state.reviewIndex=index;break;}
    }
    await loadReviewPage();
  } catch(error) {toast(error.message,true);}
  finally {state.reviewSaving=false;renderReviewViews(reviewViews.snapshot());}
}

async function waitForJob(identifier, target) {
  for (;;) {
    const job=await api(`/api/jobs/${identifier}`);
    if (job.state==='done') return job;
    if (job.state==='error') throw new Error(job.error || 'Job failed');
    $(target).textContent=job.kind==='mp3'?'Making your MP3 locally…':'Checking local models…';
    await new Promise(resolve=>setTimeout(resolve,1200));
  }
}
async function exportMp3() {
  const text=$('prompt').value.trim() || state.lastReply;
  if (!state.attachment && !text) return toast('Attach a file, type text, or wait for a reply first.',true);
  $('exportButton').disabled=true;
  try {
    const result=await jsonPost('/api/mp3',{text,upload_id:state.attachment?.id,voice:$('voiceSelect').value,speed:Number($('speedSlider').value)});
    const job=await waitForJob(result.job,'exportStatus');
    $('exportStatus').innerHTML=`<a href="${job.download}" download="Gemma.mp3">Download your MP3 ↓</a>`;
    toast('Your MP3 is ready.');
  } catch(error) { $('exportStatus').textContent=error.message; toast(error.message,true); }
  finally { $('exportButton').disabled=false; }
}
async function checkUpdates() {
  $('updatesButton').disabled=true;
  try {
    const result=await jsonPost('/api/updates/check',{});
    const job=await waitForJob(result.job,'updatesStatus');
    const needed=job.result.filter(item=>item.needed);
    if (!needed.length) $('updatesStatus').textContent='Local models are up to date.';
    else {
      const names=needed.map(item=>item.repo.split('/').pop().replace('-GGUF',''));
      $('updatesStatus').textContent=`Updates available: ${names.join(', ')}. `;
      const button=document.createElement('button'); button.textContent='Download updates';
      button.addEventListener('click',downloadUpdates); $('updatesStatus').append(button);
    }
  } catch(error) { $('updatesStatus').textContent=error.message; toast(error.message,true); }
  finally { $('updatesButton').disabled=false; }
}
async function downloadUpdates() {
  try {
    const result=await jsonPost('/api/updates/download',{});
    await waitForJob(result.job,'updatesStatus');
    $('updatesStatus').textContent='Model updates downloaded.';
  } catch(error) { $('updatesStatus').textContent=error.message; toast(error.message,true); }
}

function wakeStatus(message) { $('wakeStatus').textContent=message; }
function stopWakeListening(message='Microphone off. Turn this on to use the wake phrase.') {
  const wake=state.wake; state.wake=null; state.wakeActiveUntil=0;
  if (wake) {
    clearInterval(wake.healthTimer);
    wake.source.disconnect(); wake.processor.disconnect(); wake.silent.disconnect();
    wake.stream.getTracks().forEach(track=>track.stop()); wake.context.close();
  }
  $('wakeToggle').checked=false; wakeStatus(message);
}
function wakeWav(chunks, sampleRate) {
  const length=chunks.reduce((total,chunk)=>total+chunk.length,0);
  const buffer=new ArrayBuffer(44+length*2), view=new DataView(buffer);
  const label=(offset,value)=>{ for (let i=0;i<4;i++) view.setUint8(offset+i,value.charCodeAt(i)); };
  label(0,'RIFF'); view.setUint32(4,36+length*2,true); label(8,'WAVE'); label(12,'fmt ');
  view.setUint32(16,16,true); view.setUint16(20,1,true); view.setUint16(22,1,true);
  view.setUint32(24,sampleRate,true); view.setUint32(28,sampleRate*2,true);
  view.setUint16(32,2,true); view.setUint16(34,16,true); label(36,'data'); view.setUint32(40,length*2,true);
  let offset=44;
  for (const chunk of chunks) for (const value of chunk) {
    const sample=Math.max(-1,Math.min(1,value));
    view.setInt16(offset,sample<0?sample*32768:sample*32767,true); offset+=2;
  }
  return new Blob([buffer],{type:'audio/wav'});
}
async function handleWakeUtterance(chunks, sampleRate) {
  if (!state.wake || state.wakeTranscribing) return;
  const session=state.wake;
  state.wakeTranscribing=true; wakeStatus('Checking speech locally…');
  try {
    const form=new FormData(); form.append('audio',wakeWav(chunks,sampleRate),'wake.wav'); form.append('wake','1');
    const {text}=await api('/api/transcribe',{method:'POST',body:form});
    if (state.wake!==session) return;
    if (/^\s*bye[\s,]+gemma\b[\s,.:;!?-]*$/i.test(text)) {
      stopWakeListening('“Bye Gemma” heard. Microphone off.');
      return;
    }
    const match=/^\s*hey[\s,]+gemma\b[\s,.:;!?-]*/i.exec(text);
    const command=match ? text.slice(match[0].length).trim() :
      Date.now()<state.wakeActiveUntil ? text.trim() : '';
    if (match) state.wakeActiveUntil=Date.now()+120000;
    if (match && !command) wakeStatus(`Heard “${text}”. Activated; say your request.`);
    else if (command && !state.busy && !$('prompt').value.trim()) {
      wakeStatus(`Heard: ${command}`); $('prompt').value=command; sendChat();
    } else wakeStatus(text.trim() ? `Heard “${text.trim()}”. Say “Hey Gemma” first.` : 'Listening for “Hey Gemma”…');
  } catch(error) {
    if (state.wake===session) { wakeStatus('Could not transcribe speech. Listening again…'); toast(error.message,true); }
  } finally { state.wakeTranscribing=false; }
}
async function startWakeListening() {
  if (state.wake) return;
  if (!navigator.mediaDevices?.getUserMedia) throw new Error('This browser cannot access the microphone.');
  if (state.recorder) throw new Error('Stop the current recording first.');
  const stream=await navigator.mediaDevices.getUserMedia({audio:true});
  if (!$('wakeToggle').checked) { stream.getTracks().forEach(track=>track.stop()); return; }
  const AudioContextClass=window.AudioContext || window.webkitAudioContext;
  if (!AudioContextClass) { stream.getTracks().forEach(track=>track.stop()); throw new Error('This browser cannot monitor microphone audio.'); }
  const context=new AudioContextClass();
  try {
    const source=context.createMediaStreamSource(stream), processor=context.createScriptProcessor(4096,1,1);
    const silent=context.createGain(); silent.gain.value=0;
    const wake={stream,context,source,processor,silent,preRoll:[],chunks:[],speaking:false,quiet:0,active:0,healthTimer:null};
    source.connect(processor); processor.connect(silent); silent.connect(context.destination);
    processor.onaudioprocess=event=>{
      if (state.wake!==wake) return;
      if (state.wakeTranscribing || state.busy || state.recorder || state.audioPending ||
          state.audioSource || Date.now()<state.wakeResumeAt) {
        wake.preRoll=[]; wake.chunks=[]; wake.speaking=false; wake.active=0; wake.quiet=0;
        return;
      }
      const chunk=new Float32Array(event.inputBuffer.getChannelData(0));
      const rms=Math.sqrt(chunk.reduce((sum,value)=>sum+value*value,0)/chunk.length);
      wake.preRoll.push(chunk); if (wake.preRoll.length>8) wake.preRoll.shift();
      if (!wake.speaking) {
        wake.active=rms>0.012 ? wake.active+1 : 0;
        if (wake.active>=2) { wake.speaking=true; wake.chunks=[...wake.preRoll]; wake.quiet=0; }
        return;
      }
      wake.chunks.push(chunk);
      wake.quiet=rms<0.009 ? wake.quiet+1 : 0;
      if (wake.quiet*chunk.length/context.sampleRate>=WAKE_SILENCE_SECONDS ||
          wake.chunks.length*chunk.length/context.sampleRate>=WAKE_MAX_UTTERANCE_SECONDS) {
        const utterance=wake.chunks; wake.chunks=[]; wake.speaking=false; wake.active=0;
        if (utterance.length*chunk.length/context.sampleRate>=0.5) handleWakeUtterance(utterance,context.sampleRate);
      }
    };
    state.wake=wake;
    stream.getTracks().forEach(track=>track.addEventListener('ended',()=>stopWakeListening('Microphone disconnected.')));
    wake.healthTimer=setInterval(async()=>{
      try { await api('/api/health'); } catch { if (state.wake===wake) stopWakeListening('Gemma closed. Microphone off.'); }
    },10000);
    await context.resume(); wakeStatus('Listening for “Hey Gemma”…');
  } catch(error) { stopWakeListening(); stream.getTracks().forEach(track=>track.stop()); await context.close(); throw error; }
}

async function toggleRecording() {
  if (state.wake) stopWakeListening('Wake listening paused for recording.');
  if (state.recorder) { if (state.recorder.state!=='inactive') state.recorder.stop(); return; }
  if (state.recordingStarting) return;
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) return toast('This browser cannot record audio.',true);
  state.recordingStarting=true;
  const generation=++recordingGeneration;
  let stream, timing, limitTimer, cleaned=false, watchCleanup=()=>{};
  const cleanup=()=>{if (cleaned) return; cleaned=true; clearTimeout(limitTimer); watchCleanup();};
  const initialDraft=$('prompt').value;
  const keepForTests=$('keepRecordingForTests').checked===true;
  const reset=()=>{ $('micButton').classList.remove('recording'); $('micButton').innerHTML='◉ <span>Record</span>'; };
  try {
    stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}});
    if (generation!==recordingGeneration) { stream.getTracks().forEach(track=>track.stop()); return; }
    const chunks=[], recorder=new MediaRecorder(stream);
    let failed=false;
    transcriptionReview.clear(); state.lastSpeechTurn=null;
    timing=GemmaVoiceMetrics.start('dictation');
    state.recorder=recorder; $('micButton').classList.add('recording'); $('micButton').innerHTML='■ <span>Stop</span>';
    recorder.ondataavailable=event=>{ if (event.data.size) chunks.push(event.data); };
    recorder.onerror=()=>{
      failed=true; cleanup(); stream.getTracks().forEach(track=>track.stop());
      if (state.recorder===recorder) state.recorder=null;
      reset(); timing.finish('error'); toast('Recording failed. Please try again.',true);
    };
    recorder.onstop=async()=>{
      cleanup(); timing.mark('capture_ms');
      if (state.recorder===recorder) state.recorder=null;
      reset(); stream.getTracks().forEach(track=>track.stop());
      if (failed || !chunks.length || generation!==recordingGeneration) {
        timing.finish(failed ? 'error' : generation!==recordingGeneration ? 'discarded' : 'empty');
        if (!failed && generation===recordingGeneration) toast('No audio was captured. Try recording again.');
        return;
      }
      const form=new FormData(); form.append('audio',new Blob(chunks,{type:recorder.mimeType}),`recording.${recorder.mimeType.includes('mp4')?'mp4':'webm'}`);
      if (keepForTests) form.append('keep_for_tests','1');
      toast('Transcribing locally…');
      try {
        const result=await api('/api/transcribe',{method:'POST',body:form});
        if (generation!==recordingGeneration) return;
        const edited=$('prompt').value!==initialDraft;
        if (!edited) $('prompt').value=result.text;
        $('prompt').focus(); transcriptionReview.start(result,{keepDraft:edited});
        const savedMessage=result.test_recording ? ' Audio saved locally for ASR tests.' : '';
        toast((edited ? 'Your edited text was kept. The transcription is available below.' :
          result.text.trim() ? 'Transcription is ready. Send whenever you like.' : 'No words were transcribed. Try recording again.')+savedMessage);
      }
      catch(error) { timing.finish('error'); if (generation===recordingGeneration) toast(error.message,true); }
      finally { timing.finish(); }
    };
    recorder.start(250);
    if (keepForTests) $('keepRecordingForTests').checked=false;
    limitTimer=setTimeout(()=>{
      if (state.recorder===recorder && recorder.state!=='inactive') recorder.stop();
    },120000);
    if (keepForTests) {
      toast('Test recording. Click Stop when finished (maximum 2 minutes).');
      return;
    }
    toast('Recording. Pause for about 1½ seconds to finish (maximum 2 minutes).');
    Promise.resolve().then(()=>GemmaRecording.watch(stream,()=>{
        if (state.recorder===recorder && recorder.state!=='inactive') recorder.stop();
      })).then(stopWatching=>{
        if (state.recorder===recorder && recorder.state!=='inactive') watchCleanup=stopWatching;
        else stopWatching();
      }).catch(()=>{
        if (state.recorder===recorder && recorder.state==='recording')
          toast('Pause detection is unavailable. Click Stop when finished.');
      });
  } catch(error) {
    cleanup(); stream?.getTracks().forEach(track=>track.stop()); state.recorder=null; reset(); timing?.finish('error'); toast(error.message,true);
  } finally { state.recordingStarting=false; }
}
function beginNewChat() {
  recordingGeneration++;
  if (state.recorder && state.recorder.state!=='inactive') state.recorder.stop();
  state.lastSpeechTurn=null;
  transcriptionReview.clear();
  state.history=[]; state.lastReply=''; localStorage.removeItem('gemma.history');
  $('messages').replaceChildren(); $('welcome').classList.remove('hidden');
  setAttachment(null); $('prompt').value=''; $('prompt').focus();
}
function restoreChat() {
  if (!state.history.length) return;
  for (const message of state.history) addMessage(message.role,speechShown(message.content,message.speechAlternative),'',message.sources || [],message.images || [],message.timestamp || new Date().toISOString(),message.runtimeBackend);
  state.lastReply=[...state.history].reverse().find(item=>item.role==='assistant')?.content || '';
}
function setTheme(theme) {
  const dark=theme==='dark';
  document.documentElement.dataset.theme=dark?'dark':'light';
  $('themeButton').innerHTML=dark?'☀ <span>Light</span>':'☾ <span>Dark</span>';
  $('themeButton').setAttribute('aria-label',dark?'Switch to light mode':'Switch to dark mode');
  document.querySelector('meta[name="theme-color"]').content=dark?'#101322':'#15182d';
  localStorage.setItem('gemma.theme',dark?'dark':'light');
}
function setPromptCommand(command) {
  const value=$('prompt').value.trim().replace(/^\/(?:find|search-files|excel|draw|create-image|image)\s*/i,'');
  $('prompt').value=`/${command} ${value}`;
  $('prompt').focus();
}
function closeAbout() { $('aboutModal').classList.add('hidden'); $('aboutButton').focus(); }
function openAbout() { $('aboutModal').classList.remove('hidden'); $('closeAbout').focus(); loadActions(); }
async function loadActions() {
  const list=$('actionsList'); list.replaceChildren();
  try {
    const {actions}=await api('/api/actions');
    if (!actions.length) { list.textContent='No custom actions yet.'; return; }
    for (const action of actions) {
      const row=document.createElement('div'); row.className='action-row';
      const details=document.createElement('div');
      const name=document.createElement('strong'); name.textContent=`/${action.name}`;
      const template=document.createElement('small'); template.textContent=action.template;
      details.append(name,template);
      const use=document.createElement('button'); use.type='button'; use.textContent='Use';
      use.addEventListener('click',()=>{ $('prompt').value=`/${action.name} `; closeAbout(); $('prompt').focus(); });
      const edit=document.createElement('button'); edit.type='button'; edit.textContent='Edit';
      edit.addEventListener('click',()=>{ $('actionName').value=action.name; $('actionName').readOnly=true; $('actionTemplate').value=action.template; $('actionTemplate').focus(); });
      const remove=document.createElement('button'); remove.type='button'; remove.textContent='Delete';
      remove.addEventListener('click',async()=>{
        try { await api(`/api/actions/${encodeURIComponent(action.name)}`,{method:'DELETE'}); loadActions(); }
        catch(error) { toast(error.message,true); }
      });
      row.append(details,use,edit,remove); list.append(row);
    }
  } catch(error) { list.textContent='Could not load actions.'; toast(error.message,true); }
}
function wireInterface() {
  $('clearAction').addEventListener('click',()=>{ $('actionForm').reset(); $('actionName').readOnly=false; $('actionName').focus(); });
  $('actionForm').addEventListener('submit',async event=>{
    event.preventDefault();
    try {
      const action=await jsonPost('/api/actions',{name:$('actionName').value,template:$('actionTemplate').value});
      $('actionForm').reset(); $('actionName').readOnly=false; loadActions(); toast(`Saved /${action.name}`);
    } catch(error) { toast(error.message,true); }
  });
  $('aboutButton').addEventListener('click',openAbout);
  $('closeAbout').addEventListener('click',closeAbout);
  $('aboutModal').addEventListener('click',event=>{ if (event.target===$('aboutModal')) closeAbout(); });
  document.addEventListener('keydown',event=>{ if (event.key==='Escape' && !$('aboutModal').classList.contains('hidden')) closeAbout(); });
  document.querySelectorAll('[data-about-prompt]').forEach(button=>button.addEventListener('click',()=>{
    $('prompt').value=button.dataset.aboutPrompt;
    closeAbout();
    $('prompt').focus();
  }));
  $('chatForm').addEventListener('submit',sendChat);
  $('openTasks').addEventListener('click',openTasks);
  $('closeTasks').addEventListener('click',closeTasks);
  document.addEventListener('keydown',event=>{ if (event.key==='Escape' && !$('tasksModal').classList.contains('hidden')) closeTasks(); });
  $('addTaskForm').addEventListener('submit',async event=>{
    event.preventDefault(); const title=$('newTaskTitle').value.trim(); if (!title) return;
    try { await jsonPost('/api/tasks',{title}); $('newTaskTitle').value=''; loadTasks(); }
    catch(error) { toast(error.message,true); }
  });
  $('stopButton').addEventListener('click',stopChat);
  $('steerButton').addEventListener('click',steerChat);
  $('prompt').addEventListener('keydown',event=>{ if (event.key==='Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); sendChat(event); } });
  $('attachButton').addEventListener('click',()=>$('fileInput').click());
  $('openLibrary').addEventListener('click',openLibrary);
  if ($('openFluxFiles')) $('openFluxFiles').addEventListener('click',openFluxFiles);
  $('openLibraryTool').addEventListener('click',openLibrary);
  $('refreshLibrary').addEventListener('click',loadLibrary);
  $('imageButton').addEventListener('click',()=>{ $('prompt').value='/image '; $('prompt').focus(); });
  $('findButton').addEventListener('click',()=>setPromptCommand('find'));
  $('excelButton').addEventListener('click',()=>setPromptCommand('excel'));
  $('drawButton').addEventListener('click',()=>setPromptCommand('draw'));
  $('suggestDocument').addEventListener('click',()=>$('fileInput').click());
  $('fileInput').addEventListener('change',event=>{ uploadFile(event.target.files[0]); event.target.value=''; });
  $('removeAttachment').addEventListener('click',()=>setAttachment(null));
  $('micButton').addEventListener('click',toggleRecording);
  $('wakeToggle').addEventListener('change',async()=>{
    if (!$('wakeToggle').checked) { stopWakeListening(); return; }
    unlockAudio();
    wakeStatus('Starting microphone…');
    try { await startWakeListening(); }
    catch(error) { stopWakeListening(); toast(error.message,true); }
  });
  window.addEventListener('pagehide',()=>stopWakeListening());
  $('newChat').addEventListener('click',beginNewChat);
  $('exportButton').addEventListener('click',exportMp3);
  $('updatesButton').addEventListener('click',checkUpdates);
  $('reviewButton').addEventListener('click',()=>scanPdf(true));
  $('closeReview').addEventListener('click',()=>{closeReviewModal();$('reviewButton').focus();});
  $('showOriginal').addEventListener('click',()=>setReviewView('original'));
  $('showProposed').addEventListener('click',()=>setReviewView('proposed'));
  $('showDiff').addEventListener('click',()=>setReviewView('diff'));
  $('reviewText').addEventListener('input',()=>{
    if(!reviewViews.edit($('reviewText').value)) {
      renderReviewViews(reviewViews.snapshot());
      toast('This edit cannot be kept. Save an edited page before starting another, or shorten the narration.',true);
    }
  });
  const reviewTabs=[$('showOriginal'),$('showProposed'),$('showDiff')];
  reviewTabs.forEach((button,index)=>button.addEventListener('keydown',event=>{
    const next={ArrowRight:(index+1)%3,ArrowLeft:(index+2)%3,Home:0,End:2}[event.key];
    if(next===undefined) return;event.preventDefault();reviewTabs[next].click();reviewTabs[next].focus();
  }));
  $('reviewCommands').addEventListener('submit',event=>{
    event.preventDefault();
    const result=reviewViews.route($('reviewCommand').value);
    $('reviewStatus').textContent=result.handled?result.message:'Use show original, show revised or show diff.';
    if(result.ok) $('reviewCommand').value='';
  });
  $('reviewModal').addEventListener('keydown',event=>{
    if(event.key==='Escape') {event.preventDefault();closeReviewModal();$('reviewButton').focus();return;}
    if(event.key!=='Tab') return;
    const items=[...$('reviewModal').querySelectorAll('button:not([disabled]),input,textarea,[tabindex="0"]')].filter(node=>node.getClientRects().length);
    const first=items[0],last=items.at(-1);
    if((event.shiftKey&&document.activeElement===first)||(!event.shiftKey&&document.activeElement===last)) {
      event.preventDefault();(event.shiftKey?last:first)?.focus();
    }
  });
  $('saveReview').addEventListener('click',()=>saveReview('selected'));
  $('keepOriginal').addEventListener('click',()=>saveReview('original'));
  $('skipReview').addEventListener('click',()=>saveReview('skip'));
  $('previousReview').addEventListener('click',()=>{ state.reviewIndex=(state.reviewIndex-1+state.review.issues.length)%state.review.issues.length; loadReviewPage(); });
  $('nextReview').addEventListener('click',()=>{ state.reviewIndex=(state.reviewIndex+1)%state.review.issues.length; loadReviewPage(); });
  document.querySelectorAll('[data-prompt]').forEach(button=>button.addEventListener('click',()=>{ $('prompt').value=button.dataset.prompt; $('prompt').focus(); }));
  document.querySelectorAll('[data-target]').forEach(button=>button.addEventListener('click',()=>{
    document.querySelectorAll('.nav-item').forEach(item=>item.classList.toggle('active',item===button));
    if (button.dataset.target==='document') $('documentCard').scrollIntoView({behavior:'smooth'});
    else if (button.dataset.target==='audio') $('audioCard').scrollIntoView({behavior:'smooth'});
    else $('chatScroll').scrollIntoView({behavior:'smooth'});
    $('toolsPanel').classList.remove('open');
  }));
  $('mobileTools').addEventListener('click',()=>$('toolsPanel').classList.add('open'));
  $('closeTools').addEventListener('click',()=>$('toolsPanel').classList.remove('open'));
  $('themeButton').addEventListener('click',()=>setTheme(document.documentElement.dataset.theme==='dark'?'light':'dark'));
  $('openWebUI').addEventListener('click',async()=>{
    try { const result=await jsonPost('/api/open-webui',{}); window.open(result.url,'_blank','noopener'); }
    catch(error) { toast(error.message,true); }
  });
  const savedVoice=localStorage.getItem('gemma.voice');
  if(Array.from($('voiceSelect').options).some(option=>option.value===savedVoice)) $('voiceSelect').value=savedVoice;
  $('voiceSelect').addEventListener('change',()=>localStorage.setItem('gemma.voice',$('voiceSelect').value));
  const savedSpeed=Number(localStorage.getItem('gemma.speed'));
  const previousDefault=Number(localStorage.getItem('gemma.speed.default') || '1.2');
  const followsDefault=localStorage.getItem('gemma.speed.custom')!=='true' && savedSpeed===previousDefault;
  $('speedSlider').value=!followsDefault && Number.isFinite(savedSpeed) && savedSpeed>=0.8 && savedSpeed<=1.6 ? String(savedSpeed) : $('speedSlider').defaultValue;
  if (!followsDefault && Number.isFinite(savedSpeed) && savedSpeed>=0.8 && savedSpeed<=1.6) localStorage.setItem('gemma.speed.custom','true');
  localStorage.setItem('gemma.speed.default',$('speedSlider').defaultValue);
  const updateSpeed=event=>{
    if (event?.type==='input') localStorage.setItem('gemma.speed.custom','true');
    $('speedValue').textContent=`${Number($('speedSlider').value).toFixed(2).replace(/0$/,'')}×`;
    localStorage.setItem('gemma.speed',$('speedSlider').value);
  };
  $('speedSlider').addEventListener('input',updateSpeed); updateSpeed();
  $('speakToggle').checked=localStorage.getItem('gemma.speak')!=='false';
  $('speakToggle').addEventListener('change',()=>{ localStorage.setItem('gemma.speak',String($('speakToggle').checked)); unlockAudio(); });
  $('internetToggle').checked=localStorage.getItem('gemma.internet')!=='false';
  const updatePrivacy=()=>$('privacyLine').textContent=$('internetToggle').checked
    ? 'Gemma runs locally. Web pages open in Chrome only when needed.'
    : 'Local-only mode. Gemma will not open web pages.';
  $('internetToggle').addEventListener('change',()=>{
    localStorage.setItem('gemma.internet',String($('internetToggle').checked)); updatePrivacy();
  });
  updatePrivacy();
}
wireInterface(); restoreChat(); restoreAttachment(); loadLibrary();
if (location.hash==='#tasks') openTasks();
setTheme(localStorage.getItem('gemma.theme') || (matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'));
