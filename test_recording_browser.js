const assert=require('node:assert/strict');
const vm=require('node:vm'), fs=require('node:fs');
const app=fs.readFileSync('web/static/app.js','utf8');
const flush=async()=>{for(let i=0;i<8;i++) await Promise.resolve();};

function harness(options={}) {
  const h={recorders:[],timers:new Map(),posts:0,reviewed:0,closed:0,off:0,messages:[],outcomes:[]};
  const element=()=>({value:'',classList:{add(){},remove(){}},replaceChildren(){},focus(){}});
  h.elements=new Map();
  const $=id=>{if(!h.elements.has(id))h.elements.set(id,element());return h.elements.get(id);};
  h.prompt=$('prompt');h.prompt.value='Original draft';
  const track={stopped:false,stop(){if(!this.stopped){this.stopped=true;h.off++;}}};
  const stream={getTracks:()=>[track]};
  class Recorder {
    constructor(){this.state='inactive';this.mimeType='audio/webm';h.recorders.push(this);}
    start(slice){assert.equal(slice,250);this.state='recording';}
    stop(){assert.notEqual(this.state,'inactive');this.state='inactive';this.done=this.onstop();}
  }
  const cleanup=()=>{let done=false;return ()=>{if(!done){done=true;h.closed++;}};};
  const sandbox={state:{wake:null,recorder:null},MediaRecorder:Recorder,window:{MediaRecorder:Recorder},Blob,FormData,$,
    navigator:{mediaDevices:{getUserMedia:()=>options.permissionPending ? new Promise(resolve=>{h.allow=()=>resolve(stream);}) : Promise.resolve(stream)}},
    GemmaRecording:{watch:(_stream,end)=>{
      h.endpoint=end;
      if(options.watchFails) return Promise.reject(new Error('monitor unavailable'));
      if(options.watchPending) return new Promise(resolve=>{h.monitorReady=()=>resolve(cleanup());});
      return Promise.resolve(cleanup());
    }},
    setTimeout:(fn,delay)=>{const id=h.timers.size+1;h.timers.set(id,{fn,delay});return id;},clearTimeout:id=>h.timers.delete(id),
    toast:message=>h.messages.push(message),setAttachment(){},localStorage:{removeItem(){}},
    GemmaVoiceMetrics:{start:()=>{let done=false;return {mark(){},finish(outcome='done'){if(!done){done=true;h.outcomes.push(outcome);}}};}},
    transcriptionReview:{clear(){},start(result){h.reviewed++;h.result=result;}},
    api:(_path,requestOptions)=>{h.form=requestOptions.body;h.posts++;return options.uploadPending ? new Promise(resolve=>{h.uploaded=resolve;}) : Promise.resolve({text:'Apple transcript'});}};
  vm.createContext(sandbox);
  vm.runInContext('let recordingGeneration=0;'+app.slice(app.indexOf('async function toggleRecording('),app.indexOf('function restoreChat(')),sandbox);
  h.toggle=sandbox.toggleRecording;h.newChat=sandbox.beginNewChat;h.state=sandbox.state;
  h.chunk=()=>h.recorders.at(-1).ondataavailable({data:new Blob(['clip'])});
  return h;
}

async function main() {
  const automatic=harness();
  await automatic.toggle();await flush();automatic.chunk();automatic.endpoint('pause');
  await automatic.recorders[0].done;
  assert.equal(automatic.posts,1);assert.equal(automatic.off,1);assert.equal(automatic.closed,1);
  assert.equal(automatic.prompt.value,'Apple transcript');assert.equal(automatic.timers.size,0);
  assert.equal(automatic.form.has('keep_for_tests'),false);

  const retained=harness();retained.elements.set('keepRecordingForTests',{checked:true});
  await retained.toggle();await flush();
  assert.equal(retained.elements.get('keepRecordingForTests').checked,false);
  assert.equal(retained.endpoint,undefined); // Scripted tests never end on natural pauses.
  assert.equal([...retained.timers.values()][0].delay,120000);
  assert.ok(retained.messages.some(message=>message.includes('Click Stop')));
  retained.chunk();await retained.toggle();await retained.recorders.at(-1).done;
  assert.equal(retained.form.get('keep_for_tests'),'1');
  await retained.toggle();await flush();retained.chunk();retained.endpoint('pause');
  await retained.recorders.at(-1).done;
  assert.equal(retained.form.has('keep_for_tests'),false);

  const early=harness({watchPending:true});
  await early.toggle();await flush();
  assert.equal(early.recorders[0].state,'recording'); // Capture never waits for audio monitoring.
  early.chunk();await early.toggle();await early.recorders[0].done;
  early.monitorReady();await flush();
  assert.equal(early.closed,1);assert.equal(early.off,1);assert.equal(early.posts,1);

  const fallback=harness({watchFails:true});
  await fallback.toggle();await flush();fallback.chunk();
  assert.ok(fallback.messages.some(message=>message.includes('Pause detection is unavailable')));
  const limit=[...fallback.timers.values()][0];assert.equal(limit.delay,120000);
  limit.fn();await fallback.recorders[0].done;assert.equal(fallback.off,1);

  const permission=harness({permissionPending:true});
  const starting=permission.toggle();permission.newChat();permission.allow();await starting;
  assert.equal(permission.recorders.length,0);assert.equal(permission.off,1);assert.equal(permission.posts,0);

  const discarded=harness();await discarded.toggle();await flush();discarded.chunk();discarded.newChat();
  await discarded.recorders[0].done;
  assert.equal(discarded.posts,0);assert.equal(discarded.off,1);assert.equal(discarded.prompt.value,'');
  assert.deepEqual(discarded.outcomes,['discarded']);

  const edited=harness({uploadPending:true});
  await edited.toggle();await flush();edited.chunk();edited.endpoint('pause');
  edited.prompt.value='Typed while transcription was pending';edited.uploaded({text:'Apple transcript'});
  await edited.recorders[0].done;
  assert.equal(edited.prompt.value,'Typed while transcription was pending');assert.equal(edited.reviewed,1);
  assert.ok(edited.messages.some(message=>message.includes('edited text was kept')));

  const stale=harness({uploadPending:true});await stale.toggle();await flush();stale.chunk();stale.endpoint('pause');
  stale.newChat();stale.prompt.value='New chat draft';stale.uploaded({text:'Old transcript'});
  await stale.recorders[0].done;assert.equal(stale.prompt.value,'New chat draft');assert.equal(stale.reviewed,0);

  const failed=harness();await failed.toggle();await flush();failed.recorders[0].onerror();
  failed.recorders[0].state='inactive';await failed.recorders[0].onstop();
  assert.equal(failed.posts,0);assert.equal(failed.off,1);assert.equal(failed.closed,1);
  assert.deepEqual(failed.outcomes,['error']);

  const html=fs.readFileSync('web/static/index.html','utf8');
  assert.ok(html.indexOf('recording_pause.js')<html.indexOf('app.js'));
  console.log('Recording auto/manual stop, limits, permission/capture cancellation, draft and stale-result checks passed.');
}
main().catch(error=>{console.error(error);process.exitCode=1;});
