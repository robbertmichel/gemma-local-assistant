/* Exercise production playback/Stop code with controllable browser audio. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const test=require('node:test');
const app=fs.readFileSync('web/static/app.js','utf8');
const audio=app.slice(app.indexOf('function stopSpeech('),app.indexOf('async function api('));
const controls=app.slice(app.indexOf('function setBusy('),app.indexOf('function showWorking('));
function deferred(){let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};}
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function scenario({decode,resume,startFails=false}={}) {
  const buttons=new Map(),sources=[],errors=[],posts=[];
  const $=id=>{
    if(!buttons.has(id)) buttons.set(id,{disabled:false,hidden:false,
      classList:{toggle(name,value){if(name==='hidden') buttons.get(id).hidden=value;}}});
    return buttons.get(id);
  };
  const state={busy:false,audioPending:0,audioGeneration:0,audioSource:null,
    audioQueue:Promise.resolve(),stopRequested:false,requestId:'owned-request',
    audioContext:{decodeAudioData:()=>decode?.promise??Promise.resolve({}),
      resume:()=>resume?.promise??Promise.resolve(),destination:{},createBufferSource(){
        const source={connect(){},start(){if(startFails) throw new Error('device unavailable');source.started=true;},stop(){source.stopped=true;source.onended();}};
        sources.push(source);return source;
      }}};
  const scope={state,$,Date,Uint8Array,atob:()=> 'a',toast:message=>errors.push(message),
    jsonPost:async(url,body)=>{posts.push({url,body});return {stopped:true};}};
  vm.createContext(scope);vm.runInContext(audio+'\n'+controls,scope);
  return {scope,state,$,sources,errors,posts};
}

test('Stop remains after generation and cancels playing and queued speech locally',{timeout:1000},async()=>{
  const {scope,state,$,sources,posts}=scenario();
  scope.setBusy(true);scope.queueAudio('first');scope.queueAudio('second');scope.setBusy(false);
  assert.equal($('sendButton').disabled,false);
  assert.equal($('stopButton').hidden,false,'Stop disappeared when generation finished');
  await tick();assert.equal(sources.length,1);
  await scope.stopChat();await state.audioQueue;
  assert.equal(sources[0].stopped,true);assert.equal(sources.length,1);
  assert.equal(state.audioPending,0);assert.equal($('stopButton').hidden,true);
  assert.equal(posts.length,0,'Playback-only Stop must not send a null/stale request ID');
});

test('Stop during audio resume prevents late playback',{timeout:1000},async()=>{
  const resume=deferred();const {scope,state,sources,$}=scenario({resume});
  scope.queueAudio('first');await tick();
  await scope.stopChat();resume.resolve();await state.audioQueue;
  assert.equal(sources.length,0,'Cancelled audio started after resume completed');
  assert.equal($('stopButton').hidden,true);
});

test('normal audio completion clears Stop without a chat request',{timeout:1000},async()=>{
  const {scope,state,sources,$}=scenario();
  scope.queueAudio('first');await tick();
  assert.equal($('stopButton').hidden,false);
  sources[0].onended();await state.audioQueue;
  assert.equal(state.audioPending,0);assert.equal($('stopButton').hidden,true);
});

test('Stop while decoding suppresses audio and accepts a fresh reply',{timeout:1000},async()=>{
  const decode=deferred();const {scope,state,sources,$}=scenario({decode});
  scope.queueAudio('old');await tick();await scope.stopChat();
  decode.resolve({});await state.audioQueue;assert.equal(sources.length,0);
  state.stopRequested=false;scope.setBusy(true);scope.queueAudio('fresh');
  await tick();assert.equal(sources.length,1);assert.equal($('stopButton').hidden,false);
  scope.setBusy(false);assert.equal($('stopButton').hidden,false);
  sources[0].onended();await state.audioQueue;assert.equal($('stopButton').hidden,true);
});

test('active generation Stop still targets only its owned request',{timeout:1000},async()=>{
  const {scope,state,posts,$}=scenario();scope.setBusy(true);
  await scope.stopChat();await scope.stopChat();
  assert.equal(posts.length,1);assert.equal(posts[0].body.request_id,'owned-request');
  assert.equal($('stopButton').disabled,true);
  scope.setBusy(false);assert.equal($('stopButton').hidden,true);
});

test('audio failures drain the queue and remove Stop',{timeout:1000},async()=>{
  for(const kind of ['decode','start']) {
    const decode=kind==='decode'?deferred():null;
    const {scope,state,$,errors}=scenario({decode,startFails:kind==='start'});
    scope.queueAudio('bad');if(decode) decode.reject(new Error('invalid audio'));
    await state.audioQueue;
    assert.equal(state.audioPending,0);assert.equal(errors.length,1);
    assert.equal($('stopButton').hidden,true,kind+' failure kept Stop active');
  }
});
