(async()=>{
  const checks=[], receipts=[];
  const require=(ok,label)=>{if(!ok)throw new Error(label);checks.push(label);};
  const csrf=document.querySelector('meta[name="gemma-csrf"]').content;
  const post=(path,data,token=csrf,extra={})=>window.__fixtureFetch(path,{method:'POST',
    headers:{'Content-Type':'application/json','X-Gemma-CSRF':token},
    body:JSON.stringify(data),...extra});
  const state=async()=>await (await fetch('/api/fixture-state')).json();
  const idle=async()=>{
    for(let i=0;i<200;i++){
      const value=await state();
      if(value.active===0&&value.model_idle===true)return true;
      await new Promise(resolve=>setTimeout(resolve,50));
    }
    return false;
  };
  const frames=async function*(response){
    const reader=response.body.getReader(),decoder=new TextDecoder();let pending='';
    try {while(true){
      const part=await reader.read();pending+=decoder.decode(part.value||new Uint8Array(),{stream:!part.done});
      let end;while((end=pending.indexOf('\n'))!==-1){
        const line=pending.slice(0,end);pending=pending.slice(end+1);
        if(line.trim())yield JSON.parse(line);
      }
      if(part.done){if(pending.trim())yield JSON.parse(pending);break;}
    }}finally{reader.releaseLock();}
  };
  require((await post('/api/chat/stop',{request_id:'0'.repeat(32)},'wrong')).status===403,
    'signed-in mutation rejects wrong CSRF');
  const form=new FormData();form.append('file',new Blob(['CEDAR-17\n'],{type:'text/plain'}),'fixture.txt');
  const uploaded=await fetch('/api/upload',{method:'POST',headers:{'X-Gemma-CSRF':csrf},body:form});
  require(uploaded.status===200,'actual upload route accepts synthetic file');
  const file=await uploaded.json(),saved=await (await fetch('/api/upload/'+file.id)).json();
  require(file.name==='fixture.txt'&&/^[a-f0-9]{32}$/.test(file.id)&&saved.id===file.id,
    'authenticated upload identity and lookup preserved');
  const requestId=()=>crypto.randomUUID().replaceAll('-','');
  const ask=(prompt,id,extra={})=>post('/api/chat',{
    prompt,request_id:id,upload_id:file.id,speak:false,internet:false},csrf,extra);
  const before=await state(),answerFrames=[];
  const response=await ask('Identify the identifier in the attached text file. Answer with only its exact characters.',requestId());
  require(response.ok&&response.headers.get('Content-Type').includes('ndjson'),'real-model chat streams NDJSON');
  for await(const frame of frames(response)){answerFrames.push(frame);if(frame.type==='error')throw new Error(frame.message);}
  const done=answerFrames.findIndex(f=>f.type==='done'),token=answerFrames.findIndex(f=>f.type==='token');
  require(token>=0&&done>token,'real inference emits token frames before completion');
  require(answerFrames[done].answer.trim()==='CEDAR-17','real model reads exact uploaded identifier');
  require(await idle()&&(await state()).model_calls>before.model_calls,'completion used real model transport and worker is idle');
  receipts.push({answer:answerFrames[done].answer,events:answerFrames.map(f=>f.type)});
  const long='Use the identifier in the attached file as a topic. Write 200 numbered sentences explaining a fictional catalogue. Each sentence must be a complete sentence.';
  for(const mode of ['stop','disconnect']){
    const baseline=await state(),id=requestId(),controller=new AbortController();
    let sawToken=false,sawStopped=false;
    const pending=await ask(long,id,{signal:controller.signal});
    require(pending.ok,'active '+mode+' request accepted');
    for await(const frame of frames(pending)){
      if(frame.type==='error')throw new Error(frame.message);
      if(frame.type==='done')throw new Error(mode+' request finished before cancellation');
      if(frame.type==='stopped'){sawStopped=true;break;}
      if(frame.type==='token'&&!sawToken){
        sawToken=true;
        require((await state()).model_calls>baseline.model_calls,'real model transport entered before '+mode);
        if(mode==='stop')require((await (await post('/api/chat/stop',{request_id:id})).json()).stopped===true,'Stop targets active real inference');
        if(mode==='disconnect'){controller.abort();break;}
      }
    }
    if(mode==='stop')require(sawStopped,'Stop returns terminal stopped frame without browser abort');
    require(sawToken&&await idle(),mode+' releases app worker and actual model slot');
  }
  require((await state()).model_calls>=before.model_calls+3,'three actual model requests completed or cancelled');
  const logout=await fetch('/logout',{method:'POST',body:new URLSearchParams({csrf})});
  require(logout.ok&&(await window.__fixtureFetch('/api/fixture-state')).status===401,'sign-out revokes protected access');
  return {checks,receipts,scope:'Real M5 model over signed-in SSH/browser APIs with synthetic text; muted, no physical audio or microphone.'};
})()
