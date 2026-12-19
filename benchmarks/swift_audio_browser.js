/* Trusted benchmark code, inserted beside the unchanged app audio functions. */
let lastDecode=0,lastBuffer=null,gate=null,gain=null,starts=0,lastClock=0,lastBegan=0;
async function resetAudio() {
  stopSpeech();await state.audioQueue;
  if(state.audioContext) await state.audioContext.close();
  const began=performance.now();
  const context=new AudioContext();state.audioContext=context;
  gain=context.createGain();gain.gain.value=0;gain.connect(context.destination);
  const decode=context.decodeAudioData.bind(context),create=context.createBufferSource.bind(context);
  context.decodeAudioData=async bytes=>{
    const start=performance.now(),buffer=await decode(bytes);
    lastDecode=performance.now()-start;lastBuffer={length:buffer.length,sampleRate:buffer.sampleRate};
    if(gate) await gate;return buffer;
  };
  context.createBufferSource=()=>{
    const node=create(),connect=node.connect.bind(node),start=node.start.bind(node);
    node.connect=target=>connect(target===context.destination?gain:target);
    node.start=(...args)=>{starts++;start(...args);};return node;
  };
  await context.resume();
  return {startup_ms:performance.now()-began,sample_rate:context.sampleRate,
    base_latency:context.baseLatency,output_latency:context.outputLatency};
}
async function browserPlay(kind='full',volume=0) {
  gain.gain.value=volume;lastBegan=performance.now();
  const item=JSON.parse(kind==='full'?window.fullMessage:window.shortMessage);
  return await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(new Error('Browser schedule deadline')),10000);
    queueAudio(item.audio,{mark(){
      clearTimeout(timer);lastClock=state.audioContext.currentTime;
      resolve({schedule_ms:performance.now()-lastBegan,decode_ms:lastDecode,
        frames:lastBuffer.length,sample_rate:lastBuffer.sampleRate,starts});
    }});
  });
}
async function observedRender() {
  const deadline=performance.now()+1000,context=state.audioContext;
  while(performance.now()<deadline) {
    if(context.getOutputTimestamp&&context.getOutputTimestamp().contextTime>lastClock)
      return {render_observed_ms:performance.now()-lastBegan};
    await new Promise(resolve=>setTimeout(resolve,2));
  }
  return {render_observed_ms:null};
}
async function browserStop() {
  const began=performance.now();stopSpeech();const api_ms=performance.now()-began;
  await state.audioQueue;
  return {api_ms,settled_ms:performance.now()-began,pending:state.audioPending,
    source_released:state.audioSource===null,generation:state.audioGeneration};
}
async function fidelity() {
  const context=new AudioContext({sampleRate:24000});
  try {
    const raw=atob(JSON.parse(window.fullMessage).audio),bytes=new Uint8Array(raw.length);
    for(let i=0;i<raw.length;i++) bytes[i]=raw.charCodeAt(i);
    const buffer=await context.decodeAudioData(bytes.buffer);
    const digest=await crypto.subtle.digest('SHA-256',buffer.getChannelData(0).buffer);
    const rawPCM=atob(JSON.parse(window.fullMessage).audio),view=new DataView(new ArrayBuffer(rawPCM.length));
    for(let i=0;i<rawPCM.length;i++) view.setUint8(i,rawPCM.charCodeAt(i));
    let offset=12;
    while(view.getUint32(offset,true)!==0x61746164) offset+=8+view.getUint32(offset+4,true)+(view.getUint32(offset+4,true)%2);
    const samples=buffer.getChannelData(0);let maxError=0,mismatched=0,asymmetricMismatches=0;
    for(let i=0;i<samples.length;i++) {
      const error=Math.abs(samples[i]-view.getInt16(offset+8+2*i,true)/32768);
      maxError=Math.max(maxError,error);if(error!==0) mismatched++;
      const integer=view.getInt16(offset+8+2*i,true);
      if(samples[i]!==Math.fround(integer*Math.fround(1/(integer>0?32767:32768)))) asymmetricMismatches++;
    }
    return {frames:buffer.length,sample_rate:buffer.sampleRate,
      max_sample_error:maxError,mismatched_samples:mismatched,asymmetric_mismatches:asymmetricMismatches,
      float32_sha256:[...new Uint8Array(digest)].map(n=>n.toString(16).padStart(2,'0')).join('')};
  } finally {await context.close();}
}
async function queueChecks() {
  const before=starts;
  queueAudio(JSON.parse(window.shortMessage).audio);
  queueAudio(JSON.parse(window.shortMessage).audio);
  await state.audioQueue;
  if(starts-before!==2||state.audioPending!==0) throw new Error('Browser natural queue failed');
  let release;gate=new Promise(resolve=>{release=resolve;});
  const captured=starts;queueAudio(JSON.parse(window.shortMessage).audio);
  await new Promise(resolve=>setTimeout(resolve,20));stopSpeech();release();gate=null;
  await state.audioQueue;
  if(starts!==captured||state.audioPending!==0) throw new Error('Stopped decode played late');
  return {natural_queue:true,late_decode_suppressed:true};
}
window.audioProbe={resetAudio,browserPlay,observedRender,browserStop,fidelity,queueChecks};
