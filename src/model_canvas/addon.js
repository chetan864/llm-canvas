// The LangGraph add-on, and the Microsoft Agent Framework one. Only `model-canvas app` loads it, after the website's own script. The website's flow, look and checks stay as they are.
// It does three things: sends each message through the chosen engine, goes through saved answers again when a run carries on, and waits for the person's approval.
const HERE=__HERE__;
const WAYS={langgraph:{name:'LangGraph',path:'lg/',ready:HERE.ready},microsoft:{name:'Microsoft Agent Framework',path:'ms/',ready:HERE.microsoft}};
const way=()=>WAYS[$('engine').value];
let lg=null,lgNext=null; // lg: the saved run that is working now. lgNext: a saved run that should carry on
const net=window.fetch.bind(window);
async function lgcall(what,body,key,w=lg?lg.way:way()){
 let r;try{r=await net(w.path+what,{method:'POST',headers:{'content-type':'application/json',...(key?{'x-key':key}:{})},body:JSON.stringify(body||{})});}
 catch{throw Error('the app has closed. Start it again in your terminal, and press Carry on')}
 const j=await r.json().catch(()=>({}));if(!r.ok)throw Error(j.error||'the app answered '+r.status);return j;
}
const lgcount=()=>{$('lgsaved').textContent=lg?`${lg.way.name}: ${lg.at} ${lg.at===1?'step':'steps'} saved`:'';};
const lgstep=()=>({id:lg.id,at:lg.at,kind:lg.now.kind,job:lg.now.job,seat:{...job.seat}});
// 1. A call to an AI company goes through the engine instead. What comes back looks the same to the website's code
window.fetch=async(url,o={})=>{
 const by=!lg||!lg.now?'':/^https:\/\/api\.anthropic\.com\//.test(url)?'claude':/^https:\/\/api\.openai\.com\//.test(url)?'chatgpt':/^https:\/\/generativelanguage\.googleapis\.com\//.test(url)?'gemini':'';
 if(!by)return net(url,o);
 const body=JSON.parse(o.body),model=by==='gemini'?url.match(/models\/([^:]+):/)[1]:body.model,sig=o.signal,was=lg;
 const r=await new Promise((ok,no)=>{const stop=()=>no(sig.reason);sig?.addEventListener('abort',stop,{once:true});lgcall('ask',{...lgstep(),by,model,body},keys[by]).then(ok,no).finally(()=>sig?.removeEventListener('abort',stop));});
 if(!r.status)throw TypeError('no connection');
 if(r.saved&&lg===was){lg.at=r.at;lgcount();}
 return new Response(JSON.stringify(r.body),{status:r.status,headers:{'content-type':'application/json',...(r.wait?{'retry-after':r.wait}:{})}});
};
// 2. Saved answers come first, in the same order. Nothing is asked or paid for twice
const ask0=ask;
ask=async(n,kind,prompt,j)=>{
 if(!lg)return ask0(n,kind,prompt,j);
 ctl.signal.throwIfAborted();
 const x=lg.steps[lg.at];
 if(x&&x.kind===kind&&x.job===j){lg.at++;lgcount();Object.assign(job.seat,x.seat);spent+=x.usd;return{text:x.text,cut:x.cut};}
 lg.steps.length=Math.min(lg.steps.length,lg.at);lg.now={kind,job:j};
 if(!demo)return ask0(n,kind,prompt,j);
 const r=await ask0(n,kind,prompt,j);await pause(.5);lg.at=(await lgcall('keep',{...lgstep(),by:n,text:r.text})).at;lgcount();return r;
};
// 3. The approval. The run rests in the engine until a person has read the design
beforeQuestions=async()=>{
 while(lg&&lg.wait){
  let wish;const x=lg.steps[lg.at];
  if(x&&x.kind==='approve'){lg.at++;wish=x.text;}
  else{lg.steps.length=Math.min(lg.steps.length,lg.at);lg.now={kind:'approve',job:'architect'};await lgcall('gate',lgstep());wish=mask((await lgcard()).trim());lg.at=(await lgcall('answer',{id:lg.id,text:wish})).at;}
  lgcount();
  if(!wish){post1('you','architect','I have read the design, and I approve it.','Approval');return;}
  post1('you','architect',wish,'Change to the design');
  const c=await ask1('architect','arch',`${intro('architect',job.task)}${senseFence()}${archFence()}\nThe customer has read your architecture and asks for this change. Where they differ, the change wins:\n${wish}\nChange what it touches and keep the rest. Send the full corrected architecture in Markdown, with the same headings and requirement numbers, and nothing else.`);
  if(c.text.trim().length>200){job.arch=mask(c.text.replace(/⟦\d⟧/g,'').trim());post1('architect','team',job.arch,'Architecture');await designData(job.task);}
 }
};
function lgcard(){
 status('Waiting for you: read the design');const was=document.title;document.title='Your approval is needed';
 return new Promise((ok,no)=>{
  const li=el('li',{className:'pausecard'}),t=el('textarea',{rows:3,id:'lgwish',maxLength:3000,placeholder:'Use rupees, and add a button that clears everything'}),row=el('div',{className:'pair'});
  const end=f=>{ctl.signal.removeEventListener('abort',stop);document.title=was;li.remove();$('hand').hidden=!$('todo').children.length;$('trail').hidden=false;f();},stop=()=>end(()=>no(ctl.signal.reason));
  const yes=el('button',{className:'big',textContent:'Approve and build'}),change=el('button',{className:'big line',textContent:'Send my change'}),read=el('button',{className:'big line',textContent:'Read the design'}),say=el('p',{className:'why'});say.setAttribute('role','status');
  yes.onclick=()=>{if(t.value.trim()){say.textContent='You wrote a change. Press Send my change, or clear the box to approve the design as it is.';return;}end(()=>ok(''));};
  change.onclick=()=>{if(!t.value.trim()){say.textContent='Write what should change first.';t.focus();return;}end(()=>ok(t.value));};
  read.onclick=()=>{const d=$('reader');d.querySelector('h3').textContent=P('The design, by ⟦A⟧');d.querySelector('.text').innerHTML=draw(md(docText('arch')));d.showModal();};
  li.setAttribute('role','alert');row.append(read,yes);li.append(el('b',{className:'who',textContent:'Is this what you want?'}),el('p',{textContent:'Nothing is built yet. Read the design, then approve it or ask for a change. You can also close the app and decide later.'}),row,el('label',{htmlFor:'lgwish',textContent:'Something to change?'}),t,change,say);
  $('todo').append(li);$('hand').hidden=false;$('turn').textContent='Your turn';$('trail').hidden=true;ctl.signal.addEventListener('abort',stop,{once:true});$('space').scrollIntoView();
 });
}
// ---- a run starts, carries on and ends
const develop0=develop,work0=work;
develop=async(task,sample,hid)=>{
 lg=null;lgcount();if(!way()?.ready)return develop0(task,sample,hid);
 const old=lgNext;lgNext=null;
 const r=old||await lgcall('start',{task,sample,wait:$('lgwait').checked,seat:sample?OURS:keySeats(haveKeys())});
 lg={way:way(),id:r.id,at:0,steps:r.answers||[],wait:r.wait,now:null};lgcount();lgpaint([]);
 const going=develop0(old?r.task:task,sample,hid),n=lg.steps.length;
 if(old&&n)note(`${lg.way.name} carries on. It had ${n} ${n===1?'answer':'answers'} saved, so those are not asked or paid for again. The checks run again on this page.`);
 return going;
};
work=async fn=>{
 await work0(fn);if(!lg)return;
 const {id,way:w}=lg,state=job?.end?'done':ctl.signal.aborted?'stopped':'failed';
 lg=null;
 try{await lgcall('end',{id,state},'',w);if(state!=='done')note('The finished steps are saved on this computer. Press Carry on at the top, now or after you close the app.');}catch{}
 await lglist();
};
async function lgcarry(id,sample){
 try{lgNext=await lgcall('open',{id});}catch(e){$('lgmsg').textContent=e.message;return;}
 $('task').value=lgNext.task;if(!sample){Object.assign(SEAT,lgNext.seat);refresh();}
 if(!sample&&!haveKeys().length){askKey();$('say-gemini').textContent='Paste your keys again, and the run carries on. They were never saved.';return;}
 go1(sample?'sample':undefined);
}
// ---- what is different on the page
const lglist=async()=>{const w=way();if(!w?.ready)return;try{const r=await lgcall('list');if(way()===w)lgpaint(r)}catch{}};
function lgpaint(rows){
 $('lgruns').replaceChildren(...rows.map(r=>{
  const li=el('li'),b=el('button',{className:'quiet',textContent:r.state==='done'?'Open':'Carry on'}),x=el('button',{className:'textlink',textContent:'Delete'});
  b.onclick=()=>lgcarry(r.id,r.sample);x.onclick=async()=>{if(x.textContent==='Delete'){x.textContent='Delete for good?';return;}await lgcall('delete',{id:r.id}).catch(()=>{});lglist();};
  const say=el('span');say.append(el('b',{textContent:(r.sample?'Sample: ':'')+r.task.slice(0,120)}),el('small',{textContent:`${new Date(r.made*1000).toLocaleString()}. ${r.steps} steps saved${r.usd?`, $${r.usd.toFixed(3)}`:''}. ${{done:'Finished.',waiting:'Waiting for your approval.'}[r.state]||'Stopped before the end.'}`}));
  li.append(say,b,x);return li;}));
 $('lghead').hidden=!rows.length;$('lghead').textContent=rows.length>1?'Your saved runs':'Your latest run';
}
const how=el('div'),panel=el('div'),engine0=engine;how.append(...$('lg').childNodes);$('lg').append(how,panel); // how: the website's own text, for an engine that isn't installed
panel.innerHTML='<p><b><span id="lgname"></span> saves each step on this computer.</b> A stopped run can carry on, even after you close the app or restart the computer.</p><label class="lgw"><input type="checkbox" id="lgwait"> Wait for my approval after the design</label><p id="lghead" hidden></p><ul id="lgruns"></ul><p id="lgmsg" role="status"></p>';
engine=()=>{
 const w=way();engine0();how.hidden=!!w?.ready;panel.hidden=!w?.ready;
 if(w?.ready){document.querySelector('.choose').hidden=false;$('n-engine').textContent='saves each step';$('lgname').textContent=w.name;}
};
$('engine').onchange=()=>{engine();$('lgmsg').textContent='';lgpaint([]);lglist();};
$('status').before(el('span',{id:'lgsaved'}));
document.head.append(el('style',{textContent:'.lgw{display:flex;gap:10px;align-items:center;font-weight:600}.lgw input{width:18px;height:18px;flex:none}#lghead{margin-top:14px!important;font-weight:600}#lgruns{list-style:none;margin:0;padding:0}#lgruns li{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;padding:10px 0;border-top:1px solid #d9d8f0}#lgruns span{flex:1 1 200px;min-width:0;overflow-wrap:anywhere}#lgruns small{display:block;color:#4d4977}#lgruns .quiet{padding:7px 14px;color:#17123f;box-shadow:inset 0 0 0 1.5px #b9b5e6}#lgruns .textlink{background:none;color:#8a1c12;padding:0;text-decoration:underline;font-size:.9rem}#lgmsg:empty{display:none}#lgsaved{color:var(--soft);font-size:.94rem;margin-left:auto}#lgsaved:empty{display:none}#lgsaved:not(:empty)+#status{margin-left:0}.pausecard textarea{width:100%}'}));
$('run').onclick=()=>{lgNext=null;go1()};$('sample').onclick=()=>{lgNext=null;go1('sample')};
Object.assign(SEAT,HERE.seat);$('engine').value=HERE.engine;refresh();engine();lglist();
