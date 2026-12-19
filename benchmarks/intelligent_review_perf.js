(() => {
  if(typeof gc!=='function') throw new Error('Explicit GC unavailable');
  const root=document.createElement('section');document.body.append(root);
  const rows=[];
  for(const count of [1,100]) {
    for(const mode of ['text','card','card','text','text','card']) {
      const times=[],heaps=[];
      let elements;
      for(let iteration=0;iteration<6;iteration++) {
        root.replaceChildren();gc();
        const before=performance.memory.usedJSHeapSize,start=performance.now();
        for(let i=0;i<count;i++) {
          const host=document.createElement('article');root.append(host);
          if(mode==='card') GemmaReviewPrototype.update(host,
            {id:'perf-'+i,revision:1,complete:true,data:reviewFixture});
          else {
            host.style.whiteSpace='pre-wrap';
            host.innerHTML=formatText(reviewFixture.summary+'\n\nOriginal\n'+
              reviewFixture.original+'\n\nRevised\n'+reviewFixture.revised);
          }
        }
        void root.offsetHeight;
        const elapsed=performance.now()-start;
        gc();const retained=performance.memory.usedJSHeapSize-before;
        elements=root.querySelectorAll('*').length;
        if(iteration) {times.push(elapsed);heaps.push(retained);}
      }
      rows.push({count,mode,times_ms:times,retained_js_heap_bytes:heaps,elements});
    }
  }
  root.remove();gc();
  return {rows,user_agent:navigator.userAgent,
    limits:'Synthetic short source texts; common browser/runtime already loaded. Forced-GC JS heap excludes native DOM, GPU, OS and process memory. Layout included; no full-app or 8GB claim.'};
})()
