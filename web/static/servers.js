(() => {
  'use strict';
  const list=document.getElementById('serverList');
  const status=document.getElementById('serverStatus');
  const refresh=document.getElementById('refreshServers');
  if (!list || !status || !refresh) return;
  let busy=false, previous='';
  async function update(force=false) {
    if (busy || document.hidden) return;
    busy=true;
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),6000);
    try {
      const response=await fetch('/api/helper/servers'+(force?'?refresh=1':''),{signal:controller.signal,cache:'no-store'});
      if (!response.ok) throw new Error('unavailable');
      const data=await response.json();
      const rows=Array.isArray(data.servers) ? data.servers.filter(row=>row.available===true) : [];
      const signature=JSON.stringify(rows);
      if (signature!==previous) {
        list.replaceChildren();
        for (const row of rows) {
          const item=document.createElement('li');
          const label=document.createElement('strong');
          label.textContent=row.label || 'Gemma computer';
          const detail=document.createElement('small');
          detail.textContent=row.setup_pending ? 'Online · finish helper setup' : row.ready ? 'Gemma ready' : 'Online · Gemma inactive';
          item.append(label,detail);list.append(item);
        }
        previous=signature;
      }
      status.textContent=data.error ? 'Server checks unavailable.' : data.checking ? 'Checking available servers…' :
        data.unavailable ? `${data.unavailable} saved connection(s) unavailable or awaiting SSH setup.` :
        rows.length ? 'Available now. Other computers may be asleep or disconnected.' : 'No servers available now.';
    } catch (_) {
      list.replaceChildren();previous='';
      status.textContent='Server checks unavailable. Chat remains available.';
    } finally {clearTimeout(timeout);busy=false;}
  }
  refresh.addEventListener('click',()=>update(true));
  document.addEventListener('visibilitychange',()=>{if (!document.hidden) update();});
  update();setInterval(update,10000);
})();
