const {test}=require('node:test');
const assert=require('node:assert/strict');
const Review=require('../web/static/review_views.js');
const source={original:'Nora paid €17, not 70.\nWindows closed.',revised:'Nora paid €17.\nBoth windows closed.'};
const storage=()=>{let value=null;return {getItem:()=>value,setItem:(_,next)=>{value=next;}};};

test('bounded strict source schema rejects malformed data without mutation',()=>{
  assert.equal(Review.valid(source),true);
  for(const data of [null,[],{},Object.create(source),{...source,extra:1},
    {...source,original:true},{...source,revised:17},{...source,original:'x'.repeat(100001)}])
    assert.equal(Review.valid(data),false);
  assert.equal(Review.valid({original:'',revised:'x'.repeat(100000)}),true);
  const control=Review.create(()=>{}),token=control.begin('pdf-1');
  assert.equal(control.publish(true,source),false);
  assert.equal(control.publish(token,{...source,revised:null}),false);
  assert.equal(control.snapshot(),null);
  const before=JSON.stringify(source);assert.equal(control.publish(token,source),true);
  const snapshot=control.snapshot();snapshot.original='altered';
  assert.equal(control.snapshot().original,source.original);assert.equal(JSON.stringify(source),before);
  assert.throws(()=>control.begin('invalid/id'),TypeError);
});

test('linear diff reconstructs exact originals and revisions, including empty and Unicode',()=>{
  for(const [original,revised] of [[source.original,source.revised],['',''],['','new'],['old',''],
    ['same','same'],['😀 old\n<em>€1.01</em>','😀 new\n<em>€1.01</em>'],
    ['launch Tuesday','launch Thursday'],['a'.repeat(100000),'b'.repeat(100000)]]) {
    const parts=Review.parts(original,revised);
    assert.equal(parts.filter(p=>p.kind!=='added').map(p=>p.text).join(''),original);
    assert.equal(parts.filter(p=>p.kind!=='removed').map(p=>p.text).join(''),revised);
    assert.ok(parts.length<=4);
  }
  assert.throws(()=>Review.parts(null,'text'),TypeError);
});

test('only current completed page accepts commands; cancellation rejects late responses',()=>{
  const applied=[],control=Review.create(state=>applied.push(state));
  const old=control.begin('pdf-1'),current=control.begin('pdf-2');
  assert.equal(control.publish(old,source),false);
  assert.equal(control.route('show diff').ok,false);
  assert.equal(control.publish(current,source),true);
  assert.equal(control.publish(current,source),false);
  assert.equal(control.route('please show original.').ok,true);
  assert.equal(control.snapshot().view,'original');
  assert.equal(control.route('say "show revised"').handled,false);
  assert.equal(control.route('show diff and save').handled,false);
  control.cancel();assert.equal(control.publish(current,source),false);
  assert.equal(control.route('show revised').ok,false);
  assert.equal(applied.at(-1),null);
});

test('unsaved draft survives views and pages; storage persists view only',()=>{
  const saved=storage(),control=Review.create(()=>{},saved);
  control.publish(control.begin('pdf-1'),source);
  assert.equal(control.edit('PRIVATE EDIT €13'),true);
  control.select('original');assert.equal(control.edit('wrong'),false);
  control.select('diff');assert.equal(control.snapshot().revised,'PRIVATE EDIT €13');
  assert.ok(!saved.getItem().includes('PRIVATE'));
  control.publish(control.begin('pdf-2'),source);
  control.publish(control.begin('pdf-1'),source);
  assert.equal(control.snapshot().view,'diff');assert.equal(control.snapshot().revised,'PRIVATE EDIT €13');
  const reloaded=Review.create(()=>{},saved);reloaded.publish(reloaded.begin('pdf-1'),source);
  assert.equal(reloaded.snapshot().view,'diff');assert.equal(reloaded.snapshot().revised,source.revised);
  control.reset();control.publish(control.begin('pdf-1'),source);
  assert.equal(control.snapshot().revised,source.revised);
});

test('draft bounds reject overflow without losing edits; source changes reject obsolete drafts',()=>{
  const saved=storage(),control=Review.create(()=>{},saved);
  saved.setItem('ignored','{"invalid":true}');
  for(let i=0;i<30;i++) {
    control.publish(control.begin('pdf-'+i),source);control.select('revised');
    assert.equal(control.edit(source.revised),true);
    assert.equal(control.edit('edit-'+i),i<8);
  }
  assert.equal(JSON.parse(saved.getItem()).length,24);
  control.publish(control.begin('pdf-0'),source);assert.equal(control.snapshot().revised,'edit-0');
  assert.equal(control.saved('pdf-0','wrong value'),false);
  assert.equal(control.saved('pdf-0','edit-0'),true);
  control.publish(control.begin('pdf-29'),source);assert.equal(control.edit('new edit'),true);
  control.publish(control.begin('pdf-7'),{...source,original:'New source'});
  assert.equal(control.snapshot().revised,source.revised);
  assert.equal(control.edit('x'.repeat(100001)),false);
  assert.equal(control.edit(''),true);control.select('diff');
  control.publish(control.begin('pdf-7'),{...source,original:'New source'});
  assert.equal(control.snapshot().revised,'');
});
