/* Bounded local view commands. No model, network, markup or data edits. */
((root) => {
  const views={review:['original','revised','diff'],chart:['bar','line','data']};
  const phrases={
    'show original':{target:'review',view:'original'},
    'show revised':{target:'review',view:'revised'},
    'show diff':{target:'review',view:'diff'},
    'show bar chart':{target:'chart',view:'bar'},
    'show line chart':{target:'chart',view:'line'},
    'show chart data':{target:'chart',view:'data'},
  };
  const plain=value=>value!==null&&typeof value==='object'&&!Array.isArray(value)&&
    Object.getPrototypeOf(value)===Object.prototype;
  const exact=(value,keys)=>plain(value)&&Object.keys(value).length===keys.length&&
    keys.every(key=>Object.hasOwn(value,key));
  const identifier=value=>typeof value==='string'&&/^[a-z0-9-]{1,64}$/i.test(value);
  const revision=value=>Number.isSafeInteger(value)&&value>=0;
  function parse(text) {
    if(typeof text!=='string'||text.length>160) return null;
    const key=text.trim().toLowerCase().replace(/^(?:hey gemma[,!]?[ ]+)?(?:please[ ]+)?/,'')
      .replace(/[.!?]$/,'');
    return Object.hasOwn(phrases,key)?{...phrases[key]}:null;
  }
  function validate(command) {
    return exact(command,['target','id','revision','view'])&&
      typeof command.target==='string'&&typeof command.view==='string'&&
      Object.hasOwn(views,command.target)&&identifier(command.id)&&revision(command.revision)&&
      views[command.target].includes(command.view);
  }
  function create(target,id,apply) {
    if(typeof target!=='string'||!Object.hasOwn(views,target)||!identifier(id)||typeof apply!=='function')
      throw new TypeError('Invalid visual control target');
    let current=-1,stopped=false;
    return {
      publish(event) {
        if(stopped||!exact(event,['id','revision','complete'])||event.id!==id||
           !revision(event.revision)||event.complete!==true||event.revision<=current) return false;
        current=event.revision;return true;
      },
      stop() {stopped=true;},
      snapshot() {return {id,revision:current};},
      execute(command) {
        if(!validate(command)) return {ok:false,message:'Invalid visual command.'};
        if(command.target!==target||command.id!==id||command.revision!==current||current<0)
          return {ok:false,message:'That view has changed. Try the command again.'};
        try {apply(command.view);}
        catch {return {ok:false,message:'The view could not be changed.'};}
        return {ok:true,message:`Showing ${command.view}.`};
      },
    };
  }
  const api={parse,validate,create};
  if(typeof module==='object'&&module.exports) module.exports=api;
  else root.GemmaVisualControls=api;
})(typeof window==='object'?window:globalThis);
