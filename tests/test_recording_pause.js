const assert=require('node:assert/strict');
const vm=require('node:vm'), fs=require('node:fs');
const {PauseEndpoint}=require('../web/static/recording_pause.js');

const pause=new PauseEndpoint(0);
for (let t=50;t<=200;t+=50) assert.equal(pause.update(.02,t),null);
assert.equal(pause.update(0,1699),null);
assert.equal(pause.update(0,1700),'pause');
assert.equal(pause.update(.1,1750),null); // Once only.

const click=new PauseEndpoint(0);
assert.equal(click.update(.1,50),null);
assert.equal(click.update(0,100),null);
assert.equal(click.update(0,2000),null); // A click is not sustained speech.
assert.equal(click.update(0,15000),'idle');

const talking=new PauseEndpoint(0);
for (let t=50;t<120000;t+=50) assert.equal(talking.update(.02,t),null);
assert.equal(talking.update(.02,120000),'limit');
const quiet=new PauseEndpoint(0);
assert.equal(quiet.update(Number.NaN,100),null);
assert.equal(quiet.update(.005,14999),null);
assert.equal(quiet.update(.005,15000),'idle');

function harness(blocked=false) {
  const h={now:0,rms:0,closed:0,disconnected:0,timers:new Map(),intervals:new Map()};
  let next=0;
  class Context {
    constructor(){this.state='suspended';}
    createMediaStreamSource(stream){
      h.stream=stream;
      return {connect(){},disconnect(){h.disconnected++;}};
    }
    createAnalyser(){return {getFloatTimeDomainData:array=>array.fill(h.rms)};}
    resume(){if (blocked) return new Promise(()=>{}); this.state='running';return Promise.resolve();}
    close(){h.closed++;this.state='closed';return Promise.resolve();}
  }
  const sandbox={module:{exports:{}},performance:{now:()=>h.now},
    setInterval:fn=>{h.intervals.set(++next,fn);return next;},clearInterval:id=>h.intervals.delete(id),
    setTimeout:(fn,delay)=>{h.timers.set(++next,{fn,delay});return next;},clearTimeout:id=>h.timers.delete(id)};
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync('web/static/recording_pause.js','utf8'),sandbox);
  h.api=sandbox.module.exports;h.Context=Context;
  h.tick=(now,rms)=>{h.now=now;h.rms=rms;for (const fn of [...h.intervals.values()]) fn();};
  return h;
}

async function main() {
  const h=harness(), events=[], stream={id:'already-authorized stream'};
  const cleanup=await h.api.watch(stream,reason=>events.push(reason),h.Context);
  assert.equal(h.stream,stream);
  assert.equal(h.timers.size,0);
  const queued=[...h.intervals.values()][0];
  for (let t=50;t<=200;t+=50) h.tick(t,.02);
  h.tick(1699,0); assert.equal(events.length,0);
  h.tick(1700,0);
  assert.deepEqual(events,['pause']);
  assert.equal(h.closed,1);assert.equal(h.disconnected,1);assert.equal(h.intervals.size,0);
  cleanup();queued();assert.equal(h.closed,1);assert.equal(events.length,1);

  const manual=harness();
  const stop=await manual.api.watch(stream,()=>assert.fail('No endpoint after cleanup'),manual.Context);
  const stale=[...manual.intervals.values()][0];
  stop();manual.now=20000;stale();
  assert.equal(manual.closed,1);assert.equal(manual.intervals.size,0);

  const blocked=harness(true);
  const pending=blocked.api.watch(stream,()=>assert.fail('Blocked monitor cannot endpoint'),blocked.Context);
  const timeout=[...blocked.timers.values()][0];
  assert.equal(timeout.delay,2000);timeout.fn();
  await assert.rejects(pending,/did not start/);
  assert.equal(blocked.closed,1);assert.equal(blocked.disconnected,1);
  assert.equal(blocked.intervals.size,0);assert.equal(blocked.timers.size,0);
  console.log('Recording pause, click rejection, limits, timeout and cleanup checks passed.');
}
main().catch(error=>{console.error(error);process.exitCode=1;});
