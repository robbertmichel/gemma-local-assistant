/* Persistent failures keep the supplied reason readable and the draft ready. */
const {test}=require('node:test'),assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs');
const source=fs.readFileSync('web/static/app.js','utf8');
const start=source.indexOf('    const reason=/network|fetch|connection|closed/i');
const end=source.indexOf('\n  }\n  finally {',start);
assert.ok(start>0&&end>start,'Actual request-error branch must be exercised');
function render(message){
 const draft={value:''},classes=[],notices=[];
 const scope={error:new Error(message),visible:'',prompt:'original request',
  reply:{content:{}},status:{classList:{remove:value=>classes.push(value)}},
  formatText:value=>value,$:()=>draft,toast:(...args)=>notices.push(args)};
 vm.runInNewContext(source.slice(start,end),scope);
 assert.equal(draft.value,'original request');
 assert.equal(scope.reply.content.innerHTML,'I couldn’t finish that request.');
 assert.deepEqual(classes,['working-status']);assert.equal(notices.length,1);
 return scope.status.textContent;
}
for(const [message,expected] of [
 ['2 PDF table pages need review. Click Review PDF tables first.',
  'Request stopped: 2 PDF table pages need review. Click Review PDF tables first. Your message is ready to retry.'],
 ['What would you like me to look up online?',
  'Request stopped: What would you like me to look up online? Your message is ready to retry.'],
 ['Try again!', 'Request stopped: Try again! Your message is ready to retry.'],
 ['Still checking…', 'Request stopped: Still checking… Your message is ready to retry.'],
 ['  Version 1.2  ', 'Request stopped: Version 1.2. Your message is ready to retry.'],
 ['Connection closed', 'Connection interrupted: Connection closed. Your message is ready to retry.'],
 ['', 'Request stopped: Unknown error. Your message is ready to retry.'],
 [' \n ', 'Request stopped: Unknown error. Your message is ready to retry.'],
 ['<img src=x>', 'Request stopped: <img src=x>. Your message is ready to retry.'],
]) test('persistent reason punctuation: '+JSON.stringify(message),()=>{
 assert.equal(render(message),expected);
});
