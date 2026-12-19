/* Bounded, tab-local timings only: no prompts, transcripts or audio retained. */
(function(root) {
  const samples=[];
  function start(kind, clock=()=>performance.now()) {
    const began=clock(), sample={kind};
    let saved=false;
    return {
      mark(name) { if (!(name in sample)) sample[name]=+(clock()-began).toFixed(2); },
      finish(outcome='done') {
        if (saved) return;
        saved=true;
        sample.outcome=outcome; sample.total_ms=+(clock()-began).toFixed(2);
        samples.push(sample);
        if (samples.length>30) samples.shift();
      }
    };
  }
  const api={start, snapshot:()=>samples.map(sample=>({...sample})), clear:()=>{ samples.length=0; }};
  if (typeof module!=='undefined') module.exports=api;
  else root.GemmaVoiceMetrics=api;
})(typeof window==='undefined' ? globalThis : window);
