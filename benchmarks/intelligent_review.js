/* Prototype: application-owned controls, validated text data only. */
(() => {
  const views=['Original','Revised','Diff'], cards=new WeakMap();
  const storageKey='gemma.review-prototype.views';
  let serial=0;
  function selections() {
    try {
      const saved=JSON.parse(sessionStorage.getItem(storageKey)||'[]');
      return new Map(saved.filter(row=>Array.isArray(row)&&row.length===2&&
        typeof row[0]==='string'&&views.includes(row[1])).slice(-100));
    } catch { return new Map(); }
  }
  function remember(id,view) {
    const saved=selections(); saved.delete(id); saved.set(id,view);
    try { sessionStorage.setItem(storageKey,JSON.stringify([...saved].slice(-100))); } catch {}
  }
  function valid(event) {
    const data=event?.data;
    return typeof event?.id==='string'&&/^[a-z0-9-]{1,64}$/i.test(event.id)&&Number.isSafeInteger(event?.revision)&&
      event.revision>=0&&data?.kind==='review'&&data.version===1&&
      ['title','summary','original','revised'].every(key=>typeof data[key]==='string'&&
        data[key].length<=({title:120,summary:240}[key]||20000));
  }
  function element(tag,text) {
    const node=document.createElement(tag); if(text!==undefined) node.textContent=text; return node;
  }
  function passage(panel,before,after) {
    if(before===after) {panel.textContent=before;return;}
    let start=0,end=0;
    while(start<before.length&&start<after.length&&before[start]===after[start]) start++;
    while(end<before.length-start&&end<after.length-start&&
      before[before.length-1-end]===after[after.length-1-end]) end++;
    while(start>0&&/\S/.test(before[start-1])) start--;
    while(end>0&&/\S/.test(before[before.length-end])) end--;
    const oldEnd=before.length-end,newEnd=after.length-end;
    panel.append(document.createTextNode(before.slice(0,start)));
    if(oldEnd>start) {
      const removed=element('del',before.slice(start,oldEnd));
      removed.setAttribute('aria-label','Removed: '+removed.textContent);panel.append(removed);
    }
    if(newEnd>start) {
      const added=element('ins',after.slice(start,newEnd));
      added.setAttribute('aria-label','Added: '+added.textContent);panel.append(added);
    }
    panel.append(document.createTextNode(before.slice(oldEnd)));
  }
  function draw(card) {
    for(const button of card.buttons) {
      const active=button.textContent===card.view;
      button.setAttribute('aria-selected',String(active));button.tabIndex=active?0:-1;
    }
    card.panel.replaceChildren();
    card.panel.setAttribute('aria-labelledby',card.buttons[views.indexOf(card.view)].id);
    if(card.view==='Diff') passage(card.panel,card.data.original,card.data.revised);
    else card.panel.textContent=card.data[card.view.toLowerCase()];
  }
  function create(host,id) {
    const title=element('h2'),summary=element('p'),tabs=element('div'),panel=element('div');
    const fallback=element('pre'),details=element('details');
    details.append(element('summary','Read as text'),fallback);
    tabs.setAttribute('role','tablist');tabs.setAttribute('aria-label','Draft versions');
    panel.setAttribute('role','tabpanel');panel.tabIndex=0;panel.id='review-panel-'+(++serial);
    const card={id,title,summary,panel,fallback,buttons:[],view:selections().get(id)||'Diff',revision:-1};
    for(const view of views) {
      const button=element('button',view);button.type='button';button.id=panel.id+'-'+view;
      button.setAttribute('role','tab');button.setAttribute('aria-controls',panel.id);
      button.onclick=()=>{card.view=view;remember(id,view);draw(card);};
      button.onkeydown=event=>{
        let next=views.indexOf(view);
        if(event.key==='ArrowRight') next=(next+1)%3;
        else if(event.key==='ArrowLeft') next=(next+2)%3;
        else if(event.key==='Home') next=0;
        else if(event.key==='End') next=2;else return;
        event.preventDefault();card.buttons[next].click();card.buttons[next].focus();
      };
      card.buttons.push(button);tabs.append(button);
    }
    host.replaceChildren(title,summary,tabs,panel,details);cards.set(host,card);return card;
  }
  function update(host,event) {
    let card=cards.get(host);
    if(event?.type==='stop') {
      if(card?.id===event.id) card.stopped=true;
      return false;
    }
    if(event?.complete!==true) return false;
    if(!valid(event)) {
      if(!card) host.textContent='The comparison could not be displayed.';
      return false;
    }
    if(card&&(card.id!==event.id||card.stopped||event.revision<=card.revision)) return false;
    if(!card) card=create(host,event.id);
    card.data=Object.fromEntries(['title','summary','original','revised'].map(key=>[key,event.data[key]]));
    card.title.textContent=card.data.title;card.summary.textContent=card.data.summary;
    card.fallback.textContent=card.data.summary+'\n\nOriginal\n'+card.data.original+'\n\nRevised\n'+card.data.revised;
    card.revision=event.revision;draw(card);return true;
  }
  window.GemmaReviewPrototype={update};
})();
