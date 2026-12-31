(() => {
  'use strict';
  const list=document.getElementById('serverList');
  const status=document.getElementById('serverStatus');
  const refresh=document.getElementById('refreshServers');
  if (!list || !status) return;
  let busy=false, previous='';
  function setStatus(message) {
    if (status.textContent!==message) status.textContent=message;
  }
  const failures={network_blocked:'Network access blocked',network_unreachable:'Network unavailable',ssh_auth:'SSH sign-in needed',
    ssh_trust:'SSH trust needed',address_unavailable:'Address unavailable',ssh_unavailable:'SSH unavailable',
    helper_unavailable:'Helper unavailable',invalid_response:'Status unavailable',timeout:'Unavailable',
    invalid_connection:'Setup needed',check_failed:'Check unavailable',unavailable:'Unavailable'};
  function detail(row) {
    if (row.checking===true) return 'Checking…';
    if (row.available!==true) return Object.hasOwn(failures,row.status)?failures[row.status]:'Unavailable';
    return row.setup_pending===true ? 'Finish helper setup' : row.ready===true ? 'Gemma ready' : 'Gemma inactive';
  }
  function render(rows) {
    const seen=new Set(),existing=new Map([...list.children].map(node=>[node.dataset.serverId,node]));
    for (const row of rows) {
      if (!row || typeof row.id!=='string' || !row.id || seen.has(row.id)) throw new Error('Invalid roster');
      seen.add(row.id);
    }
    for (const row of rows) {
      let item=existing.get(row.id);
      if (!item) {
        item=document.createElement('li');item.dataset.serverId=row.id;
        item.append(document.createElement('strong'),document.createElement('small'));
      }
      item.querySelector('strong').textContent=typeof row.label==='string' && row.label ? row.label : 'Gemma computer';
      item.querySelector('small').textContent=detail(row);
      item.querySelector('small').title=['network_blocked','network_unreachable'].includes(row.status) ?
        'If Terminal can connect, check Voice Assistant under macOS Privacy & Security → Local Network.' : '';
      list.append(item);
    }
    for (const [id,node] of existing) if (!seen.has(id)) node.remove();
  }
  async function update(force=false) {
    if (busy || document.hidden) return;
    busy=true;
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),6000);
    try {
      const response=await fetch('/api/helper/servers'+(force?'?refresh=1':''),{signal:controller.signal,cache:'no-store'});
      if (!response.ok) throw new Error('unavailable');
      const data=await response.json();
      if (!Array.isArray(data.servers) || !data.servers.length) throw new Error('Missing roster');
      const rows=data.servers;
      const signature=JSON.stringify(rows);
      if (signature!==previous) {
        render(rows);
        previous=signature;
      }
      setStatus(data.error ? 'Server checks unavailable.' : data.checking ? 'Checking available servers…' :
        data.unavailable ? `${data.unavailable} saved connection(s) unavailable or awaiting SSH setup.` :
        rows.length ? 'Available now. Other computers may be asleep or disconnected.' : 'No servers available now.');
    } catch (_) {
      for (const item of list.children) {
        item.querySelector('small').textContent='Check unavailable';item.querySelector('small').title='';
      }
      previous='';
      setStatus('Server checks unavailable. Chat remains available.');
    } finally {clearTimeout(timeout);busy=false;}
  }
  refresh?.addEventListener('click',()=>update(true));
  document.addEventListener('visibilitychange',()=>{if (!document.hidden) update();});
  update();setInterval(update,10000);
})();
