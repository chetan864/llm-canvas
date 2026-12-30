function harness(nonce,steps){ // runs inside the sandbox, before the build's own code
 document.currentScript.remove();
 const send=parent.postMessage.bind(parent),errs=[],later=setTimeout.bind(window),wait=ms=>new Promise(r=>later(r,ms));
 const add=m=>{if(errs.length<6)errs.push(String(m).slice(0,300))};
 addEventListener('error',e=>{if(e.message)add(e.message+(e.lineno?` (line ${e.lineno})`:''))},true);
 addEventListener('unhandledrejection',e=>add('Unhandled promise: '+(e.reason?.message||e.reason)));
 addEventListener('securitypolicyviolation',e=>add(`Blocked by the sandbox: ${e.effectiveDirective} ${e.blockedURI}`));
 const get=id=>document.querySelector(`[data-testid="${id}"]`),shown=e=>!!e&&e.getClientRects().length>0;
 const text=e=>(('value'in e&&e.tagName!=='BUTTON'&&e.tagName!=='LI')?String(e.value):e.innerText||e.textContent||'').trim();
 async function step([op,id,v='']){
  let e,last='';
  for(let i=0;i<15;i++){ // allow up to 1.5s for the page to catch up
   e=get(id);
   if(op==='gone'){if(!shown(e)||(v&&!text(e).toLowerCase().includes(v.toLowerCase())))return;last=`"${id}" still shows "${v||text(e).slice(0,80)}"`;}
   else if(!e)last=`no element with data-testid="${id}"`;
   else if(op==='see'){if(shown(e)&&text(e).toLowerCase().includes(v.toLowerCase()))return;last=`"${id}" should contain "${v}" but shows "${text(e).slice(0,80)}"${shown(e)?'':', and it is hidden'}`;}
   else if(op==='is'){if(shown(e)&&text(e)===v.trim())return;last=`"${id}" should be exactly "${v}" but shows "${text(e).slice(0,80)}"${shown(e)?'':', and it is hidden'}`;}
   else break;
   await wait(100);
  }
  if(!e||!['click','type','press'].includes(op))throw Error(last);
  if(op==='click')e.click();
  if(op==='type'){
   e.focus();
   if(e.tagName==='SELECT')v=[...e.options].find(o=>o.value===v||o.text.trim()===v)?.value??v;
   const p=Object.getPrototypeOf(e),d=Object.getOwnPropertyDescriptor(p,'value');d?.set?d.set.call(e,v):e.textContent=v;
   e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));
  }
  if(op==='press'){
   e.focus();const o={key:v||'Enter',code:v||'Enter',bubbles:true,cancelable:true},go=e.dispatchEvent(new KeyboardEvent('keydown',o));
   if(go&&o.key==='Enter'&&e.form&&e.tagName==='INPUT')e.form.requestSubmit();
   e.dispatchEvent(new KeyboardEvent('keyup',o));
  }
  await wait(30);
 }
 addEventListener('load',async()=>{
  await wait(200);let fail='';
  if(!document.body||(!document.body.innerText.trim()&&!document.querySelector('canvas,svg,img,input,button')))fail='the page is blank';
  for(let i=0;!fail&&i<steps.length;i++)try{await step(steps[i])}catch(x){fail=`step ${i+1} (${steps[i].join(' ')}): ${x.message}`}
  send({nonce,errs,fail},'*');
 });
}
function sandboxDoc(html,nonce,steps){
 const csp="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data: blob:; form-action 'none'; base-uri 'none'";
 return`<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${csp}"><script>(${harness})(${JSON.stringify(nonce)},${JSON.stringify(steps).replace(/</g,'\\u003c')})<\/script>`+html;
}
function box(html,steps,nonce=hex()){const f=el('iframe',{title:'Sandboxed build'});f.setAttribute('sandbox','allow-scripts allow-forms');f.srcdoc=sandboxDoc(html,nonce,steps);return f;}
function runOne(html,steps){
 return new Promise(done=>{
  const nonce=hex(),f=box(html,steps,nonce);f.tabIndex=-1;f.setAttribute('aria-hidden','true');
  f.style.cssText='position:fixed;right:0;bottom:0;width:800px;height:600px;opacity:.01;pointer-events:none;border:0';
  const end=r=>{clearTimeout(t);removeEventListener('message',on);f.remove();done(r)};
  const on=e=>{if(e.source===f.contentWindow&&e.data?.nonce===nonce)end({errs:[].concat(e.data.errs||[]).map(String),fail:String(e.data.fail||'')})};
  const t=setTimeout(()=>end({errs:[],fail:'did not finish in 25 seconds (endless loop, or it left the page?)'}),25000);
  addEventListener('message',on);document.body.append(f);
 });
}
