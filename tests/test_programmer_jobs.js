'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {JobSession,metadata,result}=require('../web/static/programmer_jobs.js');
const id='a'.repeat(32), job={id,peer:'local',task:'Propose code',cancelWanted:false};
const progress={job_id:id,status:'generating',model:'qwen'};
const proposal={...progress,status:'unverified_proposal',proposal:'<img onerror="bad()">',
  cleanup_confirmed:true,original_state_restored:true,private_settings_preserved:true,
  validation_required:true,code_applied:false,tests_executed:false,thinking:false};

test('one submission, same-ID recovery, no automatic retry after a lost response',async()=>{
  let release,calls=[],saved;
  const session=new JobSession({makeId:()=>id,save:value=>{saved=value;},send:payload=>{
    calls.push(payload);return new Promise(resolve=>{release=resolve;});}});
  const first=session.submit(job.task,'local');
  assert.equal(await session.submit(job.task,'local'),false);
  assert.deepEqual(calls,[{action:'submit',task:job.task,peer_id:'local',request_id:id}]);
  release(progress);await first;assert.equal(saved.id,id);
  session.send=async payload=>{calls.push(payload);throw new Error('lost reply');};
  await session.submit(job.task,'local');assert.equal(calls.length,2);
  assert.equal(session.error,'lost reply');assert.equal(session.job.id,id);
  const reopened=new JobSession({makeId:()=>{throw Error('new ID');},send:async payload=>{
    calls.push(payload);return progress;}});
  reopened.restore(saved);assert.equal(calls.length,2);
  await reopened.check();assert.equal(calls[2].action,'status');
  await reopened.submit(job.task,'local');assert.equal(calls[3].request_id,id);
  await assert.rejects(reopened.submit('changed','local'));
});

test('cancel during submission defers one cancellation and withholds late proposals',async()=>{
  let release,calls=[];
  const session=new JobSession({makeId:()=>id,send:payload=>{calls.push(payload);
    return payload.action==='submit'?new Promise(resolve=>{release=resolve;}):Promise.resolve(progress);}});
  const first=session.submit(job.task,'local');await session.cancel();release(progress);await first;
  assert.deepEqual(calls.map(x=>x.action),['submit','cancel']);
  session.send=async()=>proposal;await session.check();assert.equal(session.proposal,'');
  assert.equal(session.terminal,true);
});

test('strict identities, completed receipts, saved metadata and independent copies',()=>{
  assert.equal(result(proposal,job).proposal,proposal.proposal);
  assert.deepEqual(result({peer_id:'m5',result:progress},{...job,peer:'m5'}),progress);
  for(const row of [{...progress,job_id:'b'.repeat(32)}, {...progress,status:'unknown'},
    {...progress,proposal:'premature'}, {...proposal,cleanup_confirmed:1},
    {...proposal,thinking:true}, {...proposal,proposal:' '},
    {peer_id:'other',result:progress}]) assert.throws(()=>result(row,job));
  assert.throws(()=>result(progress,{...job,peer:'m5'}));
  for(const value of [null,[],{...job,id:'A'.repeat(32)},{...job,cancelWanted:1},
    {...job,task:'€'.repeat(3001)},{...job,extra:true}]) assert.throws(()=>metadata(value));
  const copied=metadata(job);copied.task='changed';assert.equal(job.task,'Propose code');
  const returned=result(proposal,job);returned.proposal='changed';assert.notEqual(returned.proposal,proposal.proposal);
});

test('explicit cancellation survives a lost in-flight submission reply',async()=>{
  let reject,calls=[];
  const session=new JobSession({makeId:()=>id,send:payload=>{
    calls.push(payload);
    return payload.action==='submit'?new Promise((_,fail)=>{reject=fail;}):
      Promise.resolve({job_id:id,status:'cancelled'});
  }});
  const first=session.submit(job.task,'local');await session.cancel();
  reject(new Error('submission reply lost'));await first;
  assert.deepEqual(calls.map(x=>x.action),['submit','cancel']);
  assert.equal(session.row.status,'cancelled');assert.equal(session.proposal,'');
});

test('a failed cancellation stops after one call and remains manually retryable',async()=>{
  let calls=0;
  const session=new JobSession({makeId:()=>id,send:async()=>{
    calls++;if(calls<3)throw new Error('network unavailable');
    return {job_id:id,status:'cancelled'};
  }});
  session.restore({...job,cancelWanted:true});
  assert.equal(await session.cancel(),false);
  assert.equal(calls,1);assert.equal(session.error,'network unavailable');
  session.send=async()=>({job_id:id,status:'cancelled'});
  assert.equal(await session.cancel(),true);assert.equal(session.proposal,'');
});

test('declared thinking is accepted without weakening receipt or action validation',()=>{
  const on={...proposal,thinking:true,reasoning_effort:'low',reasoning_characters:128};
  assert.equal(result(on,job).proposal,on.proposal);
  for(const row of [{...on,reasoning_effort:null},{...on,reasoning_effort:'none'},
    {...on,reasoning_effort:'high'},{...on,reasoning_characters:true},
    {...on,reasoning_characters:-1},{...on,code_applied:true},
    {...on,cleanup_confirmed:false},{...proposal,reasoning_characters:1}]) assert.throws(()=>result(row,job));
  const missing={...on};delete missing.reasoning_characters;assert.throws(()=>result(missing,job));
  assert.equal(result(proposal,job).thinking,false);
});
