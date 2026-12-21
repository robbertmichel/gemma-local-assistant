/* Execute the actual embedded provider selectors without a search/network call. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');

function embedded(name) {
  const source=fs.readFileSync(`browser_agent/search_${name}.py`,'utf8');
  const match=source.match(/page\.evaluate\(r?"""([\s\S]*?)"""\)/);
  assert.ok(match,'Embedded provider selector missing');
  return match[1];
}
function link(href,options={}) {
  return {href,innerText:options.title??'Evidence',
    querySelector(){return options.heading===false?null:{innerText:this.innerText};},
    closest(){return options.ad?{}:null;}};
}
function select(provider,items,hostname='www.google.com') {
  const context={URL,location:{hostname,pathname:'/search'},
    document:{querySelectorAll(){return items;}}};
  return JSON.parse(JSON.stringify(vm.runInNewContext(embedded(provider),context)));
}

for(const provider of ['google','qwant']) {
  const own=provider==='google'?['google.com','www.google.com','ads.googleadservices.com']:['qwant.com','www.qwant.com'];
  const other=provider==='google'?'notgoogle.com':'notqwant.com';
  const items=[...own.map(host=>link('https://'+host+'/evidence')),
    link('https://'+own[0]+'./evidence'),link('https://example.test/good'),
    link('https://'+other+'/good'),link('https://example.test/ad',{ad:true}),
    link('http://example.test/insecure'),link('https://example.test/blank',{title:'   '})];
  assert.deepEqual(select(provider,items).map(x=>x.url),
    ['https://example.test/good','https://'+other+'/good'],provider+' domain/ad filter');
  const many=Array.from({length:30},(_,i)=>link('https://example.test/'+i));
  assert.equal(select(provider,many).length,provider==='google'?10:20);
}
assert.deepEqual(select('google',[link('https://example.test/good')],'consent.google.com'),[]);
assert.deepEqual(select('google',[link('https://example.test/no-heading',{heading:false})]),[]);
console.log('Google/Qwant domain boundaries, ads, result limits and Google origin checks passed.');
