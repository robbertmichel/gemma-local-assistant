/* Word-difference cost only; no model, microphone or browser rendering. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const changed=require('../web/static/transcription_review.js').changedWords;
const script=fs.readFileSync(__dirname+'/owner-english-reference.txt','utf8');
let typedBytes=0;
class Counted8 extends Uint8Array { constructor(...args){super(...args);typedBytes+=this.byteLength;} }
class Counted16 extends Uint16Array { constructor(...args){super(...args);typedBytes+=this.byteLength;} }
const sandbox={module:{exports:{}},Uint8Array:Counted8,Uint16Array:Counted16};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(__dirname+'/../web/static/transcription_review.js','utf8'),sandbox);
const fixtures=[
  ['one_word',script,script.replace('city','2T'),'2T'],
  ['three_changes',script,script.replace('city','2T').replace('thirty percent','forty percent').replace('shopping','shipping'),'2T … forty … shipping'],
  ['large_unrelated',Array.from({length:500},(_,i)=>'word'+i).join(' '),Array.from({length:500},(_,i)=>'heard'+i).join(' '),null],
];
const rows=fixtures.map(([name,primary,alternative,expected])=>{
  const result=changed(primary,alternative);
  if(expected!==null)assert.equal(result,expected);
  const samples=[];
  for(let batch=0;batch<5;batch++){
    const began=process.hrtime.bigint();
    for(let i=0;i<25;i++)changed(primary,alternative);
    samples.push(Number(process.hrtime.bigint()-began)/1e6/25);
  }
  typedBytes=0;
  assert.equal(sandbox.module.exports.changedWords(primary,alternative),result);
  return {fixture:name,median_ms:Number(samples.sort((a,b)=>a-b)[2].toFixed(4)),typed_alignment_bytes:typedBytes};
});
const report={node:process.version,rows,limits:'Five warm batches of25, one Node process. Instrumented typed-array allocations per call only, excluding tokens/strings/DOM/native heap. Not browser latency, total memory or a C/Rust comparison. Large inputs have alignment-work limits.'};
fs.writeFileSync(__dirname+'/transcription-diff-results.json',JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify(rows));
