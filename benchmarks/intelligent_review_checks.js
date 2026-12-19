(() => {
  const check=(ok,message)=>{if(!ok) throw new Error(message);};
  const host=document.getElementById('review'), data=window.reviewFixture;
  const panel=()=>host.querySelector('[role=tabpanel]');
  const buttons=[...host.querySelectorAll('button')];
  buttons[0].click();check(panel().textContent===data.original,'Original differs');
  buttons[1].click();check(panel().textContent===data.revised,'Revised differs');
  buttons[2].click();
  const reconstruct=exclude=>[...panel().childNodes].filter(n=>n.nodeName!==exclude).map(n=>n.textContent).join('');
  check(reconstruct('INS')===data.original,'Diff loses original characters');
  check(reconstruct('DEL')===data.revised,'Diff loses revised characters');
  check(panel().querySelector('del').textContent.startsWith('Tuesday'),'Diff splits a removed word');
  check(panel().querySelector('ins').textContent.startsWith('Thursday'),'Diff splits an added word');
  buttons[1].click();buttons[1].focus();
  const changed={...data,revised:data.revised+' Keep the budget.'};
  const event={id:'launch-1',revision:2,complete:true,data:changed};
  check(GemmaReviewPrototype.update(host,event),'Complete update rejected');
  check(host.querySelectorAll('button')[1]===buttons[1],'Button identity changed');
  check(document.activeElement===buttons[1],'Update lost keyboard focus');
  check(buttons[1].getAttribute('aria-selected')==='true','Selection reset');
  check(panel().textContent===changed.revised,'Revised update missing');
  check(host.querySelector('pre').textContent.includes(changed.revised),'Text fallback stale');
  const before=host.innerHTML;
  for(const candidate of [
    {...event,revision:3,complete:false}, {...event,revision:1},
    {...event,id:'old-turn'}, {...event,id:123}, {...event,revision:-1},
    {...event,revision:3,data:{...data,version:2}},
    {...event,revision:3,data:{...data,original:'x'.repeat(20001)}},
    {...event,revision:3,data:{...data,title:12}},
  ]) check(!GemmaReviewPrototype.update(host,candidate),'Invalid/stale update accepted');
  check(host.innerHTML===before,'Invalid update changed a valid view');
  GemmaReviewPrototype.update(host,{id:'launch-1',type:'stop'});
  check(!GemmaReviewPrototype.update(host,{...event,revision:4}),'Stop allowed late update');
  buttons[0].click();
  const literal='<img src=x onerror="window.reviewInjected=true">';
  const other=document.createElement('article');document.body.append(other);
  check(GemmaReviewPrototype.update(other,{id:'literal',revision:1,complete:true,
    data:{...data,original:literal,revised:literal}}),'Literal text rejected');
  check(!other.querySelector('img')&&!window.reviewInjected,'Markup executed');
  check(other.querySelector('[role=tabpanel]').textContent===literal,'Literal text changed');
  other.remove();
  return {passed:true,checks:['source fidelity','diff reconstruction','stable identity/focus',
    'selection preservation','text fallback','partial/stale/schema/size rejection',
    'Stop precedence','literal markup'],revision:event.revision};
})()
