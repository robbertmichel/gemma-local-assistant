/* Attach the signed-page request token only to this Gemma origin. */
(() => {
  const token=document.querySelector('meta[name="gemma-csrf"]')?.content;
  if (!token) return;
  const original=window.fetch.bind(window);
  window.fetch=(input,options={})=>{
    const isRequest=typeof Request!=='undefined' && input instanceof Request;
    const url=new URL(isRequest ? input.url : input,window.location.href);
    const local=url.origin===window.location.origin;
    const method=String(options.method || (isRequest ? input.method : 'GET')).toUpperCase();
    if (local && !['GET','HEAD','OPTIONS'].includes(method)) {
      const headers=new Headers(isRequest ? input.headers : undefined);
      new Headers(options.headers || {}).forEach((value,key)=>headers.set(key,value));
      headers.set('X-Gemma-CSRF',token);
      options={...options,headers};
    }
    return original(input,options).then(response=>{
      if (local && url.pathname.startsWith('/api/') && response.status===401) {
        window.location.assign('/login');
      }
      return response;
    });
  };
})();
