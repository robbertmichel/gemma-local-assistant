/* An independent check may ask for confirmation, but never changes the transcript. */
(function(root) {
  function changedWords(primary, alternative) {
    const pattern=/[€$£]?[+-]?\d+(?:[.,:]\d+)*%?(?![\p{L}\p{N}])|[\p{L}\p{N}]+(?:['’][\p{L}\p{N}]+)*/gu;
    const tokenize=text=>(String(text || '').match(pattern) || []);
    const key=word=>word.normalize('NFKC').toLowerCase().replace(/’/g,"'");
    const p=tokenize(primary), q=tokenize(alternative), pk=p.map(key), qk=q.map(key);
    let start=0, pe=p.length, qe=q.length;
    while (start<pe && start<qe && pk[start]===qk[start]) start++;
    while (pe>start && qe>start && pk[pe-1]===qk[qe-1]) { pe--; qe--; }
    const n=pe-start, m=qe-start;
    if (!n && !m) return '';
    if (n>2048 || m>2048 || n*m>1000000) return '[large disagreement]';
    const directions=new Uint8Array(n*m);
    let below=Uint16Array.from({length:m+1},(_,j)=>m-j), row=new Uint16Array(m+1);
    for (let i=n-1;i>=0;i--) {
      row[m]=n-i;
      for (let j=m-1;j>=0;j--) {
        if (pk[start+i]===qk[start+j]) row[j]=below[j+1];
        else if (below[j+1]<=below[j] && below[j+1]<=row[j+1]) {
          row[j]=below[j+1]+1; directions[i*m+j]=1;
        } else if (below[j]<=row[j+1]) {
          row[j]=below[j]+1; directions[i*m+j]=2;
        } else { row[j]=row[j+1]+1; directions[i*m+j]=3; }
      }
      [below,row]=[row,below];
    }
    const fragments=[];
    let i=0,j=0,heard=[],omitted=[];
    const flush=()=>{
      if (heard.length) fragments.push(heard.join(' '));
      else if (omitted.length) fragments.push('[omitted: '+omitted.join(' ')+']');
      heard=[]; omitted=[];
    };
    while (i<n || j<m) {
      const direction=i===n ? 3 : j===m ? 2 : directions[i*m+j];
      if (direction===0) { flush(); i++; j++; }
      else if (direction===1) { heard.push(q[start+j++]); i++; }
      else if (direction===2) omitted.push(p[start+i++]);
      else heard.push(q[start+j++]);
    }
    flush();
    return fragments.join(' … ');
  }

  class TranscriptionReview {
    constructor({fetchJob,onUpdate,pause=ms=>new Promise(resolve=>setTimeout(resolve,ms))}) {
      this.fetchJob=fetchJob; this.onUpdate=onUpdate; this.pause=pause; this.current=null; this.sequence=0;
    }
    clear() { this.current=null; this.onUpdate(null); }
    markSent(text) {
      const item=this.current;
      if (!item || item.sent || (text!==item.primary && text!==item.confirmed)) return null;
      item.sent=true;
      return {...item};
    }
    confirm(text) {
      if (!this.current) return;
      this.current.confirmed=text; this.onUpdate({...this.current});
    }
    async start(result,{keepDraft=false}={}) {
      const item={id:++this.sequence,primary:result.text,alternative:'',pending:false,needs_clarification:false,confirmed:null,sent:false,outcome:'unavailable'};
      this.current=item;
      const check=result.check;
      if (!check || check.state==='disabled') {
        if (!keepDraft) { this.clear(); return; }
        item.outcome='unchecked';
        item.message=item.primary.trim() ? 'Your edited text was kept. The Apple transcription is available.' : 'No words were transcribed. Your edited text was kept.';
        this.onUpdate({...item}); return;
      }
      if (!check.job) {
        item.needs_clarification=true;
        item.message=check.message || 'The Whisper check is unavailable. Please review and confirm.';
        this.onUpdate({...item}); return;
      }
      item.pending=true; this.onUpdate({...item});
      const deadline=Date.now()+180000;
      try {
        while (this.current===item && Date.now()<deadline) {
          const job=await this.fetchJob(check.job);
          if (this.current!==item) return;
          if (job.state==='error') throw new Error('The Whisper check could not finish. Please review and confirm.');
          if (job.state==='done') {
            const report=job.result;
            if (!report || typeof report.needs_clarification!=='boolean') throw new Error('The Whisper check returned an invalid result. Please review and confirm.');
            item.pending=false; item.needs_clarification=report.needs_clarification; item.outcome=report.state;
            item.alternative=report.alternative || '';
            item.message=report.state==='agree' ? 'Whisper agrees with Apple’s wording.' :
              report.state==='uncertain' ? 'Whisper is uncertain. Apple text remains the primary reading.' :
                'Whisper heard different wording. Apple text remains primary; Gemma can clarify if needed.';
            if (!item.primary.trim()) {
              item.alternative=''; item.needs_clarification=false; item.outcome='empty';
              item.message='Apple did not transcribe any words. Record again or type your message.';
            }
            this.onUpdate({...item}); return;
          }
          await this.pause(750);
        }
        if (this.current!==item) return;
        throw new Error('The Whisper check timed out. Please review and confirm.');
      } catch(error) {
        if (this.current!==item) return;
        item.pending=false; item.needs_clarification=true; item.message=error.message;
        this.onUpdate({...item});
      }
    }
  }
  TranscriptionReview.changedWords=changedWords;
  if (typeof module!=='undefined') module.exports=TranscriptionReview;
  else root.GemmaTranscriptionReview=TranscriptionReview;
})(typeof window==='undefined' ? globalThis : window);
