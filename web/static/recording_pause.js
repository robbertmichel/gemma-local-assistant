/* Endpoint an explicitly started recording; this never opens a microphone. */
(function(root) {
  class PauseEndpoint {
    constructor(started, {silenceMs=1500,minVoiceMs=200,maxMs=120000,idleMs=15000,threshold=0.008}={}) {
      Object.assign(this,{started,lastSample:started,silenceMs,minVoiceMs,maxMs,idleMs,threshold});
      this.voiceMs=0; this.lastVoice=null; this.done=false;
    }
    update(rms,now) {
      if (this.done || !Number.isFinite(rms) || !Number.isFinite(now)) return null;
      const elapsed=Math.max(0,Math.min(250,now-this.lastSample)); this.lastSample=now;
      if (rms>=this.threshold) {
        this.voiceMs+=elapsed;
        if (this.voiceMs>=this.minVoiceMs) this.lastVoice=now;
      } else if (this.lastVoice===null) this.voiceMs=Math.max(0,this.voiceMs-elapsed*2);
      let reason=null;
      if (this.lastVoice!==null && now-this.lastVoice>=this.silenceMs) reason='pause';
      else if (now-this.started>=this.maxMs) reason='limit';
      else if (this.lastVoice===null && now-this.started>=this.idleMs) reason='idle';
      if (reason) this.done=true;
      return reason;
    }
  }
  async function watch(stream,onEnd,AudioContextClass=root.AudioContext || root.webkitAudioContext) {
    if (!AudioContextClass) throw new Error('Pause detection is unavailable');
    const context=new AudioContextClass();
    let source,timer,cleaned=false;
    const cleanup=()=>{
      if (cleaned) return;
      cleaned=true;
      clearInterval(timer);
      source?.disconnect();
      if (context.state!=='closed') context.close().catch(()=>{});
    };
    try {
      source=context.createMediaStreamSource(stream);
      const analyser=context.createAnalyser(); analyser.fftSize=2048; source.connect(analyser);
      const samples=new Float32Array(analyser.fftSize);
      let timeout;
      try {
        await Promise.race([context.resume(),new Promise((_,reject)=>{
          timeout=setTimeout(()=>reject(new Error('Audio monitoring did not start')),2000);
        })]);
      } finally { clearTimeout(timeout); }
      if (context.state!=='running') throw new Error('Audio monitoring is suspended');
      const detector=new PauseEndpoint(performance.now());
      timer=setInterval(()=>{
        if (cleaned) return;
        analyser.getFloatTimeDomainData(samples);
        let energy=0; for (const value of samples) energy+=value*value;
        const reason=detector.update(Math.sqrt(energy/samples.length),performance.now());
        if (reason) { cleanup(); onEnd(reason); }
      },50);
      return cleanup;
    } catch(error) { cleanup(); throw error; }
  }
  const api={PauseEndpoint,watch};
  if (typeof module!=='undefined') module.exports=api;
  else root.GemmaRecording=api;
})(typeof window==='undefined' ? globalThis : window);
