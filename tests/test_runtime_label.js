const {test}=require('node:test'),assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs');
const source=fs.readFileSync('web/static/app.js','utf8');
class Element {
 constructor(){this.children=[];this.className='';this.textContent='';this.classList={add(){},remove(){}};}
 append(...nodes){this.children.push(...nodes);}
 replaceChildren(...nodes){this.children=[...nodes];}
 querySelector(selector){return this.children.find(n=>n.className===selector.slice(1))||this.children.map(n=>n.querySelector(selector)).find(Boolean)||null;}
 querySelectorAll(){return [];}
 setAttribute(){}
}
function setup(){
 const scope={document:{createElement:()=>new Element()}};vm.createContext(scope);
 vm.runInContext(source.slice(source.indexOf('function showRuntime('),source.indexOf('function addMessage(')),scope);
 const body=new Element(),heading=new Element();heading.className='message-heading';body.append(heading);
 return {scope,body,heading};
}
test('only application backend enums create a literal selected-runtime label',()=>{
 const {scope,body,heading}=setup();
 for(const invalid of [null,false,[],{},'<img src=x>', 'unknown']) scope.showRuntime(body,invalid);
 assert.equal(heading.children.length,0);
 scope.showRuntime(body,'llama');const label=heading.children[0];
 assert.equal(label.textContent,'Selected: Native');assert.match(label.title,/may finish without model inference/);
 scope.showRuntime(body,'litert');assert.equal(heading.children.length,1);
 assert.equal(label.textContent,'Selected: LiteRT');
});
test('history restoration forwards selected backend without changing saved data',()=>{
 const {scope}=setup(),calls=[];
 const history=[{role:'assistant',content:'Synthetic answer',timestamp:'2026-12-24T00:00:00Z',runtimeBackend:'litert'}];
 Object.assign(scope,{state:{history},speechShown:text=>text,addMessage:(...args)=>calls.push(args)});
 const before=JSON.stringify(history);
 vm.runInContext(source.slice(source.indexOf('function restoreChat('),source.indexOf('function setTheme(')),scope);
 scope.restoreChat();assert.equal(calls[0][6],'litert');assert.equal(JSON.stringify(history),before);
});
test('actual stream handler renders selected backend and saves it with the answer',async()=>{
 const {scope,body,heading}=setup();
 const input={value:'Hello',checked:false,focus(){}},messages=[];
 const state={busy:false,attachment:null,attachmentFresh:false,history:[]};
 const events=[{type:'backend',backend:'litert'},{type:'token',text:'4'},{type:'done',answer:'4'}];
 const bytes=new TextEncoder().encode(events.map(e=>JSON.stringify(e)+'\n').join(''));let read=false;
 Object.assign(scope,{state,$:()=>input,stopSpeech(){},unlockAudio(){},toast(){},
  GemmaVisualControls:require('../web/static/visual_controls.js'),
  transcriptionReview:{markSent:()=>null},speechShown:text=>text,
  addMessage:()=>{const result={body,content:{},timestamp:'synthetic'};messages.push(result);return result;},
  showWorking(){},formatText:text=>text,scrollBottom(){},crypto:require('node:crypto'),AbortController,TextDecoder,
  setBusy:value=>{state.busy=value;},GemmaVoiceMetrics:{start:()=>({mark(){},finish(){}})},
  localStorage:{setItem(){}},fetch:async()=>({ok:true,body:{getReader:()=>({read:async()=>{
   if(read)return {done:true};read=true;return {done:false,value:bytes};
  }})}})});
 vm.runInContext(source.slice(source.indexOf('function speechReadbackText('),source.indexOf('function speechShown(')),scope);
 vm.runInContext(source.slice(source.indexOf('async function sendChat('),source.indexOf('async function uploadFile(')),scope);
 await scope.sendChat();
 assert.equal(state.busy,false);assert.equal(state.history.length,2);
 assert.equal(state.history[1].runtimeBackend,'litert');assert.equal(state.lastReply,'4');
 assert.equal(heading.children[0].textContent,'Selected: LiteRT');
});
