/* Saved rows remain mounted through availability and polling failures. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const test=require('node:test');
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.dataset={};this._textContent='';this.textWrites=0;}
  get textContent(){return this._textContent;}
  set textContent(value){this._textContent=value;this.textWrites++;}
  append(...nodes){for(const node of nodes){node.remove();node.parent=this;this.children.push(node);}}
  remove(){if(this.parent){const rows=this.parent.children;rows.splice(rows.indexOf(this),1);this.parent=null;}}
  querySelector(tag){return this.children.find(node=>node.tag===tag);}
  set innerHTML(_){throw new Error('Untrusted HTML must not be inserted');}
}
const rows=()=>[{id:'local',label:'This Mac',available:true,ready:true},
  {id:'one',label:'Laptop',available:true,ready:true},{id:'two',label:'Desktop',available:true,ready:false}];
const tick=()=>new Promise(resolve=>setImmediate(resolve));
async function fixture(){
  const list=new Element('ul'),status=new Element('p');let poll,data={servers:rows()},failure=false;
  for(const row of rows()){
    const node=new Element('li');node.dataset.serverId=row.id;
    const label=new Element('strong'),detail=new Element('small');label.textContent=row.label;
    node.append(label,detail);list.append(node);
  }
  const document={hidden:false,getElementById:id=>({serverList:list,serverStatus:status}[id]??null),
    createElement:tag=>new Element(tag),addEventListener(){}};
  vm.runInNewContext(fs.readFileSync('web/static/servers.js','utf8'),{document,AbortController,
    setTimeout:()=>0,clearTimeout(){},setInterval:fn=>{poll=fn;},
    fetch:async()=>{if(failure) throw new Error('offline');return {ok:true,json:async()=>data};}});
  await tick();
  return {list,status,update:async(value,reject=false)=>{data=value;failure=reject;await poll();await tick();}};
}
test('offline and inactive saved peers retain names and DOM identities',async()=>{
  const {list,update}=await fixture(),original=[...list.children],next=rows();
  next[1].available=false;next[1].ready=false;next[1].status='network_unreachable';
  await update({servers:next});
  assert.deepEqual(list.children,original);
  assert.equal(list.children[1].querySelector('strong').textContent,'Laptop');
  assert.equal(list.children[1].querySelector('small').textContent,'Network unavailable');
  assert.ok(list.children[1].querySelector('small').title.includes('Local Network'));
  assert.equal(list.children[2].querySelector('small').textContent,'Gemma inactive');
  await update({servers:rows()});assert.deepEqual(list.children,original);
  assert.equal(list.children[1].querySelector('small').textContent,'Gemma ready');
  assert.equal(list.children[1].querySelector('small').title,'');
});
test('polling and malformed responses preserve all saved rows',async()=>{
  const {list,update}=await fixture(),original=[...list.children];
  for(const data of [{servers:null},{servers:[]},{servers:[null]},{servers:[rows()[0],rows()[0]]}]){
    await update(data);assert.deepEqual(list.children,original);
  }
  await update({},true);assert.deepEqual(list.children,original);
  assert.ok(list.children.every(row=>row.querySelector('small').textContent==='Check unavailable'));
});
test('labels stay literal and only deleted saved connections remove rows',async()=>{
  const {list,update}=await fixture(),next=rows();next[1].label='<img src=x onerror=alert(1)>';
  await update({servers:next});
  assert.equal(list.children[1].querySelector('strong').textContent,next[1].label);
  await update({servers:next.slice(0,2)});assert.equal(list.children.length,2);
});
test('background server summary remains readable without live announcements or unchanged writes',async()=>{
  const {status,update}=await fixture(),initialWrites=status.textWrites;
  assert.ok(status.textContent.startsWith('Available now.'));
  await update({servers:rows()});await update({servers:rows()});
  assert.equal(status.textWrites,initialWrites);
  await update({},true);
  assert.equal(status.textContent,'Server checks unavailable. Chat remains available.');
  const failedWrites=status.textWrites;
  await update({},true);assert.equal(status.textWrites,failedWrites);
  await update({servers:rows()});assert.ok(status.textContent.startsWith('Available now.'));
  const tag=fs.readFileSync('web/static/index.html','utf8').match(/<p\b[^>]*\bid="serverStatus"[^>]*>/)?.[0];
  assert.ok(tag);assert.match(tag,/aria-live="off"/);
  assert.doesNotMatch(tag,/role="(?:status|alert)"|aria-hidden="true"/);
});
