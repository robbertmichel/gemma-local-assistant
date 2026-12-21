const assert=require('node:assert/strict');
const changed=require('../web/static/transcription_review.js').changedWords;

const cases=[
  ['Hey Gemma, tell me about city builder games?','Hey Gemma, tell me about 2T Builder games?','2T'],
  ['Rain is thirty percent. Buy bread.','Rain is forty percent. Buy cheese.','forty … cheese'],
  ['Do not delete the file.','Do delete the file.','[omitted: not]'],
  ['Open the file.','Open the blue file.','blue'],
  ['Pay €17.50 at 9:15.','Pay $17.50 at 9:50.','$17.50 … 9:50'],
  ['Rain: 30%.','Rain: 40%.','40%'],
  ['Book the the train.','Book the train.','[omitted: the]'],
  ['Alice followed Bob.','Bob followed Alice.','Bob … Alice'],
  ['Hello, Gemma!','hello gemma',''],
  ["Don’t cancel.","don't cancel",''],
  ['', 'Hello Gemma', 'Hello Gemma'],
  ['Hello Gemma', '', '[omitted: Hello Gemma]'],
  ['', '', ''],
];
for (const [apple,whisper,expected] of cases) assert.equal(changed(apple,whisper),expected);

const long=Array.from({length:1000},(_,i)=>'word'+i);
const edited=[...long];edited[500]='corrected';
assert.equal(changed(long.join(' '),edited.join(' ')),'corrected');
const unrelated=Array.from({length:1100},(_,i)=>'other'+i).join(' ');
assert.equal(changed(Array.from({length:1100},(_,i)=>'original'+i).join(' '),unrelated),'[large disagreement]');
console.log('Whisper changed-word, omission, ordering, formatting and bounded-alignment checks passed.');
