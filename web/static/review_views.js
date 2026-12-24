/* Local PDF comparison state. View changes never save text or request a model. */
((root)=>{
  const views=['original','revised','diff'];
  const exact=(value,keys)=>value!==null&&typeof value==='object'&&
    Object.getPrototypeOf(value)===Object.prototype&&Object.keys(value).length===keys.length&&
    keys.every(key=>Object.hasOwn(value,key));
  const text=value=>typeof value==='string'&&value.length<=100000;
  const valid=value=>exact(value,['original','revised'])&&text(value.original)&&text(value.revised);
  const identifier=value=>typeof value==='string'&&/^[a-z0-9-]{1,64}$/i.test(value);
  function parts(original,revised) {
    if(!text(original)||!text(revised)) throw new TypeError('Invalid comparison text');
    if(original===revised) return [{kind:'same',text:original}];
    let start=0,end=0;
    while(start<original.length&&start<revised.length&&original[start]===revised[start]) start++;
    while(end<original.length-start&&end<revised.length-start&&
      original[original.length-1-end]===revised[revised.length-1-end]) end++;
    while(start>0&&/\S/.test(original[start-1])) start--;
    while(end>0&&/\S/.test(original[original.length-end])) end--;
    return [{kind:'same',text:original.slice(0,start)},
      {kind:'removed',text:original.slice(start,original.length-end)},
      {kind:'added',text:revised.slice(start,revised.length-end)},
      {kind:'same',text:original.slice(original.length-end)}].filter(part=>part.text.length);
  }
  function create(apply,storage=null) {
    if(typeof apply!=='function') throw new TypeError('A comparison renderer is required');
    const controls=typeof module==='object'&&module.exports?require('./visual_controls.js'):root.GemmaVisualControls;
    const key='gemma.pdf.review.views',drafts=new Map();let sequence=0,active=null;
    function saved() {
      try {
        const rows=JSON.parse(storage?.getItem(key)||'[]');
        if(!Array.isArray(rows)) return new Map();
        return new Map(rows.filter(row=>Array.isArray(row)&&row.length===2&&
          identifier(row[0])&&views.includes(row[1])).slice(-24));
      } catch {return new Map();}
    }
    function remember(id,view) {
      try {const rows=saved();rows.delete(id);rows.set(id,view);
        storage?.setItem(key,JSON.stringify([...rows].slice(-24)));} catch {}
    }
    function snapshot() {
      if(!active?.ready) return null;
      return {id:active.id,token:active.token,view:active.view,...active.data};
    }
    function cancel() {
      active?.control.stop();active=null;apply(null);
    }
    function select(view) {
      if(!active?.ready) return {ok:false,message:'Open a completed PDF page review first.'};
      return active.control.execute({target:'review',...active.control.snapshot(),view});
    }
    return {
      begin(id) {
        if(!identifier(id)||sequence>=Number.MAX_SAFE_INTEGER) throw new TypeError('Invalid review target');
        cancel();const item={id,token:++sequence,ready:false};
        item.control=controls.create('review',id,view=>{
          item.view=view;remember(id,view);apply(snapshot());
        });
        active=item;return item.token;
      },
      publish(token,data,preferred='revised') {
        if(!active||active.ready||token!==active.token||!valid(data)||!views.includes(preferred)) return false;
        const cached=drafts.get(active.id);
        active.data={original:data.original,revised:cached?.original===data.original&&cached.proposed===data.revised?cached.draft:data.revised};
        active.base=data.revised;
        if(!active.control.publish({id:active.id,revision:0,complete:true})) return false;
        active.ready=true;
        if(!select(saved().get(active.id)||preferred).ok) {cancel();return false;}
        return true;
      },
      edit(value) {
        if(!active?.ready||active.view!=='revised'||!text(value)) return false;
        if(!drafts.has(active.id)) {
          if(value===active.data.revised) return true;
          if(drafts.size>=8) return false;
        }
        active.data.revised=value;drafts.delete(active.id);
        drafts.set(active.id,{original:active.data.original,proposed:active.base,draft:value});
        return true;
      },
      saved(id,expected) {
        if(!identifier(id)||!text(expected)||drafts.get(id)?.draft!==expected) return false;
        return drafts.delete(id);
      },
      route(value) {
        const parsed=controls.parse(value);
        if(parsed?.target!=='review') return {handled:false};
        return {handled:true,...select(parsed.view)};
      },
      select,snapshot,cancel,reset() {drafts.clear();cancel();},
    };
  }
  const api={valid,parts,create};
  if(typeof module==='object'&&module.exports) module.exports=api;
  else root.GemmaReviewViews=api;
})(typeof window==='object'?window:globalThis);
