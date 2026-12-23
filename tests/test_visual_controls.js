const {test}=require('node:test');
const assert=require('node:assert/strict');
const Controls=require('../web/static/visual_controls.js');
const ready={id:'review-1',revision:1,complete:true};
const command={target:'review',id:'review-1',revision:1,view:'revised'};

test('English commands are bounded and literal requests never become actions',()=>{
  assert.deepEqual(Controls.parse('Hey Gemma, please show revised.'),{target:'review',view:'revised'});
  assert.deepEqual(Controls.parse('show chart data'),{target:'chart',view:'data'});
  for(const text of ['say "show revised"','show revised and delete it','show original\nshow diff',
    'show revised? then bar','x'.repeat(161),null,{},'__proto__']) assert.equal(Controls.parse(text),null);
  const parsed=Controls.parse('show original');parsed.view='invalid';
  assert.equal(Controls.parse('show original').view,'original');
});

test('malformed arguments, exact types and unknown fields are rejected',()=>{
  assert.equal(Controls.validate(command),true);
  const invalid=[null,[],{}, {...command,extra:true}, {...command,revision:true},
    {...command,revision:-1},{...command,revision:1.5},{...command,revision:Infinity},
    {...command,revision:Number.MAX_SAFE_INTEGER+1},{...command,id:'a\n'},
    {...command,target:['review']},{...command,view:['revised']},
    {...command,target:'chart'},{...command,view:'<script>'}];
  for(const value of invalid) assert.equal(Controls.validate(value),false,JSON.stringify(value));
  const inherited=Object.create(command);assert.equal(Controls.validate(inherited),false);
});

test('only current complete target can change views; Stop rejects late publications',()=>{
  const applied=[],control=Controls.create('review','review-1',view=>applied.push(view));
  assert.equal(control.execute(command).ok,false);
  for(const value of [{...ready,complete:false},{...ready,complete:1},
    {...ready,id:'other'},{...ready,revision:true},{...ready,extra:1}])
    assert.equal(control.publish(value),false);
  assert.equal(control.publish(ready),true);
  const before=JSON.stringify(command);assert.equal(control.execute(command).ok,true);
  assert.equal(JSON.stringify(command),before);
  assert.equal(control.publish(ready),false);
  assert.equal(control.publish({...ready,revision:2}),true);
  assert.equal(control.execute(command).ok,false);
  assert.equal(control.execute({...command,id:'other',revision:2}).ok,false);
  control.stop();assert.equal(control.publish({...ready,revision:3}),false);
  assert.equal(control.execute({...command,revision:2,view:'diff'}).ok,true);
  assert.deepEqual(applied,['revised','diff']);
  const snapshot=control.snapshot();snapshot.revision=99;
  assert.equal(control.snapshot().revision,2);
});

test('renderer failure has a clear error without claiming completion',()=>{
  const control=Controls.create('review','review-1',()=>{throw new Error('render');});
  control.publish(ready);assert.equal(control.execute(command).ok,false);
  assert.throws(()=>Controls.create('__proto__','review-1',()=>{}),TypeError);
});
