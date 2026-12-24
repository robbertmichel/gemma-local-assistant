(async()=>{
  const checks=[];
  const require=(ok,label)=>{if(!ok)throw new Error(label);checks.push(label);};
  const csrf=document.querySelector('meta[name="gemma-csrf"]').content;
  const post=(path,data,token=csrf,extra={})=>fetch(path,{method:'POST',
    headers:{'Content-Type':'application/json','X-Gemma-CSRF':token},
    body:JSON.stringify(data),...extra});
  const state=async()=>await (await fetch('/api/fixture-state')).json();
  const idle=async()=>{
    for(let i=0;i<100;i++){
      if((await state()).active===0)return true;
      await new Promise(resolve=>setTimeout(resolve,50));
    }
    return false;
  };
  require((await window.__fixtureFetch('/api/chat/stop',{method:'POST',
    headers:{'Content-Type':'application/json','X-Gemma-CSRF':'wrong'},
    body:JSON.stringify({request_id:'0'.repeat(32)})})).status===403,
    'signed-in mutation rejects wrong CSRF');
  const form=new FormData();form.append('file',new Blob(['CEDAR-17\n'],{type:'text/plain'}),'fixture.txt');
  const uploaded=await fetch('/api/upload',{method:'POST',headers:{'X-Gemma-CSRF':csrf},body:form});
  require(uploaded.status===200,'actual upload route accepts synthetic file');
  const file=await uploaded.json();
  require(file.name==='fixture.txt'&&/^[a-f0-9]{32}$/.test(file.id),'upload identity and filename preserved');
  const saved=await (await fetch('/api/upload/'+file.id)).json();
  require(saved.id===file.id&&saved.name===file.name,'authenticated upload lookup matches');
  const id=()=>crypto.randomUUID().replaceAll('-','');
  const readAll=async reader=>{
    let text='';const decoder=new TextDecoder();
    while(true){const part=await reader.read();if(part.done)break;text+=decoder.decode(part.value,{stream:true});}
    return text;
  };
  const requestId=id(),prompt='complete-'+requestId;
  const response=await post('/api/chat',{prompt,request_id:requestId,upload_id:file.id,speak:false});
  require(response.status===200&&response.headers.get('Content-Type').includes('ndjson'),'real chat route streams NDJSON');
  const reader=response.body.getReader(),first=new TextDecoder().decode((await reader.read()).value);
  require(first.includes('"token"')&&!first.includes('"done"'),'first token arrives before released completion');
  require((await post('/api/fixture-release',{prompt})).status===200,'fixture gate released through authenticated route');
  const frames=(first+await readAll(reader)).trim().split('\n').map(JSON.parse);
  require(frames.at(-1).type==='done'&&frames.at(-1).answer==='fixture reply','stream completion and answer preserved');
  const stoppedId=id(),waiting=await post('/api/chat',{prompt:'wait',request_id:stoppedId,speak:false});
  const pending=waiting.body.getReader();await pending.read();
  const stop=await (await post('/api/chat/stop',{request_id:stoppedId})).json();
  require(stop.stopped===true,'real Stop route cancels active request');
  require((await readAll(pending)).includes('"stopped"')&&await idle(),'Stop terminates stream and worker');
  const controller=new AbortController();
  const disconnected=await post('/api/chat',{prompt:'disconnect',request_id:id(),speak:false},csrf,{signal:controller.signal});
  await disconnected.body.getReader().read();controller.abort();
  require(await idle(),'browser disconnect cleans up actual chat worker');
  require((await state()).model_calls===0,'synthetic worker performs no model inference');
  const logout=await fetch('/logout',{method:'POST',body:new URLSearchParams({csrf})});
  require(logout.ok&&(await window.__fixtureFetch('/api/fixture-state')).status===401,'sign-out revokes protected access');
  return {checks,scope:'Real browser/auth/upload/chat/Stop routes with synthetic worker; no model, microphone or audio playback.'};
})()
