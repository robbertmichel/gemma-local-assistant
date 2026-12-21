/* Run from the repository root with node tests/test_voice_browser.js. No microphone or browser required. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const metrics=require('../web/static/voice_metrics.js');
let now=100;
const turn=metrics.start('chat',()=>now);
now=120; turn.mark('first_token_ms');
now=130; turn.mark('first_token_ms');
now=150; turn.finish(); turn.finish();
now=180; turn.mark('first_playback_scheduled_ms');
assert.deepEqual(metrics.snapshot(),[{kind:'chat',outcome:'done',first_token_ms:20,
  total_ms:50,first_playback_scheduled_ms:80}]);
metrics.snapshot()[0].kind='changed';
assert.equal(metrics.snapshot()[0].kind,'chat');
for(let i=0;i<35;i++) metrics.start('dictation',()=>now).finish();
assert.equal(metrics.snapshot().length,30);
metrics.clear(); assert.equal(metrics.snapshot().length,0);

const app=fs.readFileSync('web/static/app.js','utf8');
const handler=app.slice(app.indexOf('async function handleWakeUtterance('),app.indexOf('async function startWakeListening('));
async function scenario(restart, reject=false) {
  const session={}, state={wake:session,wakeTranscribing:false,wakeActiveUntil:0,busy:false};
  const statuses=[]; let sends=0, complete;
  const field={value:''};
  const sandbox={state,FormData,Date,wakeWav:()=>new Blob(),
    api:()=>new Promise((resolve,fail)=>{ complete=reject?fail:resolve; }),
    wakeStatus:text=>statuses.push(text),$:()=>field,
    sendChat:()=>sends++,stopWakeListening:()=>{state.wake=null;},toast:()=>{}};
  vm.createContext(sandbox); vm.runInContext(handler,sandbox);
  const pending=sandbox.handleWakeUtterance([],16000);
  if(restart) state.wake={};
  complete(reject ? new Error('failed') : {text:'Hey Gemma, hello'});
  await pending;
  assert.equal(state.wakeTranscribing,false);
  assert.equal(sends,restart||reject?0:1);
  if(restart) assert.deepEqual(statuses,['Checking speech locally…']);
}
(async()=>{
  await scenario(false); await scenario(true); await scenario(true,true);
  console.log('Voice timing and stale-session regression checks passed.');
})().catch(error=>{console.error(error);process.exitCode=1;});
