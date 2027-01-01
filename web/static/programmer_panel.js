/* Isolated advisory worker controls; never send model text to chat or execution. */
(() => {
  'use strict';
  const $=id=>document.getElementById(id),dialog=$('programmerDialog');
  if (!dialog || !window.GemmaProgramming) return;
  const key='gemma-programmer-job-v1',peer=$('programmerPeer'),task=$('programmerTask');
  let rows=[],timer=null,rosterTimer=null,rosterBusy=false,storageError='';
  async function request(url,options={}) {
    const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),20000);
    try {
      const response=await fetch(url,{...options,signal:controller.signal,cache:'no-store'});
      const value=await response.json();
      if (!response.ok) throw new Error(value.error || 'Selected computer could not complete this request.');
      return value;
    } finally {clearTimeout(timeout);}
  }
  const session=new window.GemmaProgramming.JobSession({
    makeId:()=>crypto.randomUUID().replaceAll('-',''),
    save:value=>value ? localStorage.setItem(key,JSON.stringify(value)) : localStorage.removeItem(key),
    change:render,
    send:payload=>request('/api/programmer/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
  });
  function workers() {
    const selected=session.job?.peer || peer.value,seen=new Set();
    peer.replaceChildren(new Option('Choose a computer',''));
    for (const row of rows) {
      if (!row || typeof row.id!=='string' || !row.id || seen.has(row.id)) continue;
      seen.add(row.id);
      const capable=row.programmer_enabled===true,available=row.available===true && row.checking!==true;
      const label=typeof row.label==='string' && row.label ? row.label : 'Gemma computer';
      const option=new Option(`${label} — ${!available?'unavailable':capable?'Qwen prepared':'worker not enabled'}`,row.id);
      option.disabled=!available || !capable;peer.add(option);
    }
    if (selected && !seen.has(selected)) {
      const missing=new Option('Saved worker — unavailable',selected);missing.disabled=true;peer.add(missing);
    }
    peer.value=selected;
  }
  function render() {
    const state=session.snapshot(),active=!!state.job;
    if (active) {peer.value=state.job.peer;task.value=state.job.task;}
    peer.disabled=active;task.readOnly=active;
    const selected=rows.find(row=>row.id===peer.value);
    const eligible=selected?.available===true && selected?.programmer_enabled===true && selected?.checking!==true;
    $('programmerSubmit').disabled=state.pending || state.terminal || !!state.job?.cancelWanted || (!active && !eligible) || !!storageError;
    $('programmerSubmit').textContent=active?'Retry same submission':'Request proposal';
    $('programmerCheck').disabled=!active || state.pending;
    $('programmerCancel').disabled=!active || state.terminal || (!!state.job?.cancelWanted && !state.error);
    $('programmerCancel').textContent=state.job?.cancelWanted && state.error?'Retry cancellation':'Cancel job';
    $('programmerNew').disabled=state.pending || (active && !state.terminal);
    $('programmerNew').textContent=storageError?'Reset saved details':'New task';
    $('programmerOutput').value=state.proposal;
    $('programmerIdentity').textContent=active?`Job ${state.job.id} · Worker ${state.job.peer}`:'';
    const phase=state.row?.status?.replaceAll('_',' ') || (active?'Saved job — check progress before retrying.':'Choose a prepared worker.');
    let message=state.error || phase;
    if (!state.error && state.row?.status==='unverified_proposal') message+=state.row.thinking?' · Thinking on (low).':' · Thinking off.';
    if (state.job?.cancelWanted) message=state.terminal?'Job ended; output withheld after your cancellation.':`Cancellation requested. ${message}`;
    if (state.row?.status==='failed' && state.row.cleanup_confirmed!==true) message+=' Cleanup is not confirmed; inspect the worker.';
    message=[message,state.notice,storageError].filter(Boolean).join(' ');
    if ($('programmerStatus').textContent!==message) $('programmerStatus').textContent=message;
    schedule();
  }
  function schedule() {
    clearTimeout(timer);timer=null;
    if (dialog.open && !document.hidden && session.job && !session.pending && !session.terminal && !session.error) {
      timer=setTimeout(()=>session.check(),2000);
    }
  }
  async function refreshWorkers(force=true) {
    if (rosterBusy) return;
    clearTimeout(rosterTimer);rosterTimer=null;
    rosterBusy=true;$('programmerRefresh').disabled=true;
    try {
      const value=await request('/api/helper/servers'+(force?'?refresh=1':''));
      if (!Array.isArray(value.servers)) throw new Error('Invalid worker list.');
      rows=value.servers;workers();
      $('programmerWorkers').textContent=value.checking?'Checking saved connections…':
        'Only prepared, reachable workers accept new tasks. No worker is selected automatically.';
      if (value.checking && dialog.open) rosterTimer=setTimeout(()=>refreshWorkers(false),2000);
    } catch (_) {
      rows=[];workers();$('programmerWorkers').textContent='Worker list unavailable. Existing jobs keep their selected computer.';
    } finally {rosterBusy=false;$('programmerRefresh').disabled=false;render();}
  }
  $('openProgrammer').addEventListener('click',()=>{
    dialog.showModal();render();refreshWorkers();
    if (session.job && !session.pending) session.check();
  });
  $('programmerClose').addEventListener('click',()=>dialog.close());
  dialog.addEventListener('close',()=>{clearTimeout(timer);timer=null;clearTimeout(rosterTimer);rosterTimer=null;});
  $('programmerRefresh').addEventListener('click',()=>refreshWorkers());
  $('programmerSubmit').addEventListener('click',async()=>{
    try {await session.submit(task.value,peer.value);}
    catch(error) {$('programmerStatus').textContent=error.message;}
  });
  $('programmerCheck').addEventListener('click',()=>session.check());
  $('programmerCancel').addEventListener('click',()=>session.cancel());
  $('programmerNew').addEventListener('click',()=>{
    if (session.clear()) {storageError='';task.value='';peer.value='';render();task.focus();}
  });
  peer.addEventListener('change',render);
  document.addEventListener('visibilitychange',schedule);
  try {
    const saved=localStorage.getItem(key);
    if (saved) {session.restore(JSON.parse(saved));workers();}
  } catch (_) {
    storageError='Saved job details could not be read. Inspect the worker first. Reset saved details forgets this browser record; it does not cancel work.';
  }
  render();
})();
