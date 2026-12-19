/* An independent check may ask for confirmation, but never changes the transcript. */
(function(root) {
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
  if (typeof module!=='undefined') module.exports=TranscriptionReview;
  else root.GemmaTranscriptionReview=TranscriptionReview;
})(typeof window==='undefined' ? globalThis : window);
