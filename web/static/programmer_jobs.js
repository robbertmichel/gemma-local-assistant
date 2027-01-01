/* Explicit job state. No chat, audio, code execution or automatic submission retries. */
((root) => {
  'use strict';
  const phases=new Set(['submitted','verifying_assets','waiting_for_model','loading','generating','restoring']);
  const final=new Set(['failed','cancelled','unverified_proposal']);
  const id=value=>typeof value==='string' && /^[0-9a-f]{32}$/.test(value);
  const text=value=>typeof value==='string' && value.trim().length>0;
  const bytes=value=>new TextEncoder().encode(value).length;
  function metadata(value) {
    if (!value || Array.isArray(value) || typeof value!=='object' ||
        Object.keys(value).sort().join(',')!=='cancelWanted,id,peer,task' ||
        !id(value.id) || !text(value.peer) || value.peer.length>80 ||
        !text(value.task) || bytes(value.task)>9000 || typeof value.cancelWanted!=='boolean') {
      throw new Error('Saved job details are invalid. Inspect the worker before submitting again.');
    }
    return {...value};
  }
  function result(value, job) {
    if (!value || typeof value!=='object' || Array.isArray(value)) throw new Error('Invalid job response.');
    let row=value;
    if (Object.hasOwn(value,'result')) {
      if (value.peer_id!==job.peer) throw new Error('Worker identity changed.');
      row=value.result;
    } else if (job.peer!=='local') throw new Error('Missing selected-worker identity.');
    if (!row || Array.isArray(row) || row.job_id!==job.id ||
        (!phases.has(row.status) && !final.has(row.status))) throw new Error('Invalid job identity or status.');
    if (row.status==='unverified_proposal') {
      const effort=Object.hasOwn(row,'reasoning_effort')?row.reasoning_effort:'none';
      const counted=Object.hasOwn(row,'reasoning_characters');
      if (!['none','low'].includes(effort) || typeof row.thinking!=='boolean' || row.thinking!==(effort==='low') ||
          (effort==='low' && (!counted || !Number.isSafeInteger(row.reasoning_characters) || row.reasoning_characters<0)) ||
          (effort==='none' && counted && row.reasoning_characters!==0)) throw new Error('Invalid thinking receipt; output withheld.');
      if (!['cleanup_confirmed','original_state_restored','private_settings_preserved','validation_required'].every(k=>row[k]===true) ||
          row.code_applied!==false || row.tests_executed!==false ||
          !text(row.proposal) || bytes(row.proposal)>32000) throw new Error('Proposal receipt is incomplete; output withheld.');
    } else if (Object.hasOwn(row,'proposal')) throw new Error('Unexpected proposal before successful cleanup.');
    return JSON.parse(JSON.stringify(row));
  }
  class JobSession {
    constructor({send,save=()=>{},change=()=>{},makeId}) {
      this.send=send;this.save=save;this.change=change;this.makeId=makeId;
      this.job=null;this.row=null;this.pending=false;this.error='';this.notice='';this.cancelSent=false;
    }
    get terminal(){return !!this.row && final.has(this.row.status);}
    get proposal(){return this.row?.status==='unverified_proposal' && !this.job?.cancelWanted ? this.row.proposal : '';}
    snapshot(){return JSON.parse(JSON.stringify({job:this.job,row:this.row,pending:this.pending,error:this.error,notice:this.notice,terminal:this.terminal,proposal:this.proposal}));}
    emit(){this.change(this.snapshot());}
    persist(){try{this.save(this.job ? {...this.job} : null);}catch(_){this.notice='Job details could not be saved in this browser. Keep its ID before closing.';}}
    restore(value){this.job=metadata(value);this.row=null;this.error='';this.emit();}
    clear(){
      if (this.pending) return false;
      this.job=null;this.row=null;this.error='';this.notice='';this.cancelSent=false;this.persist();this.emit();return true;
    }
    async submit(task,peer) {
      if (this.pending) return false;
      if (this.job && (task!==this.job.task || peer!==this.job.peer)) throw new Error('Choose New task before changing a submitted request.');
      if (!this.job) this.job=metadata({id:this.makeId(),peer,task,cancelWanted:false});
      this.persist();return this.perform('submit');
    }
    async check(){if (!this.job || this.pending) return false;return this.perform('status');}
    async cancel(){
      if (!this.job || this.terminal) return false;
      this.job.cancelWanted=true;this.persist();this.emit();
      if (this.pending) return true;
      return this.perform('cancel');
    }
    async perform(action) {
      this.pending=true;this.error='';this.emit();
      const job={...this.job};
      const payload=action==='submit' ? {action,task:job.task,peer_id:job.peer,request_id:job.id} :
        {action,job_id:job.id,peer_id:job.peer};
      try {
        this.row=result(await this.send(payload),job);
        if (action==='cancel') this.cancelSent=true;
      } catch(error) {this.error=error instanceof Error ? error.message : 'Job request failed.';}
      finally {this.pending=false;this.emit();}
      if (action!=='cancel' && this.job.cancelWanted && !this.terminal && !this.cancelSent) return this.perform('cancel');
      return !this.error;
    }
  }
  const api={JobSession,metadata,result};
  if (typeof module!=='undefined' && module.exports) module.exports=api;
  else root.GemmaProgramming=api;
})(globalThis);
