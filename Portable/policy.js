// Local contextual bandit. The scorer never receives a command payload.
(function(root){
"use strict";
const D=256,H=16,capacity=64,parameters=D*H+2*H+1;
function init(){
 let seed=103;
 function rand(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296-.5}
 return {version:1,w:Array.from({length:D*H},()=>rand()*.55),b:Array(H).fill(0),
         v:Array(H).fill(0),bias:0,memory:[],updates:0};
}
function hash(text){
 let h=2166136261;
 for(const c of text)h=Math.imul(h^c.codePointAt(0),16777619);
 return (h^(h>>>16))&(D-1);
}
function features(key,steps,mode){
 const sequence=steps.join('/');
 const tags=["plan:"+sequence,"key:"+key,"mode:"+mode,...steps.map((s,i)=>i+"="+s)];
 for(let i=0;i<4;i++)tags.push(JSON.stringify([i,key,sequence,mode]));
 return tags.map(hash);
}
function forward(m,x){
 const h=m.b.slice(),scale=1/Math.sqrt(x.length);
 for(const i of x)for(let j=0;j<H;j++)h[j]+=scale*m.w[i*H+j];
 let value=m.bias;
 for(let j=0;j<H;j++){h[j]=Math.tanh(h[j]);value+=h[j]*m.v[j]}
 return {value:Math.tanh(value),h,scale};
}
function step(m,ex,lr){
 const {value,h,scale}=forward(m,ex.x);
 // Binary cross-entropy on (1+tanh(logit))/2 for rewards -1 and +1.
 const g=lr*(ex.reward-value);
 m.bias+=g*.1;
 for(let j=0;j<H;j++){
  const delta=g*m.v[j]*(1-h[j]*h[j]);
  m.v[j]+=g*h[j];m.b[j]+=delta*.1;
  for(const i of ex.x)m.w[i*H+j]+=delta*scale;
 }
}
function score(m,s,mode){
 const prior=Number.isFinite(s.q)?s.q:0;
 if(!m||!m.updates)return prior;
 const x=features(s.key,s.steps,mode);
 // Avoid changing unrelated or unseen choices on a training update.
 if(!m.memory.some(e=>e.key===s.key&&e.mode===mode))return prior;
 return .85*forward(m,x).value+.15*prior;
}
// Compact positive winners survive eviction from the neural replay window.
const needsText=steps=>steps.some(a=>!["editor","files","calc","controls","report"].includes(a));
function sameContext(e,s,mode){
 return e.key===s.key&&e.mode===mode&&needsText(e.id.split(","))===needsText(s.steps);
}
function remember(m,s,mode){
 m.winners=m.winners.filter(e=>!sameContext(e,s,mode));
 m.winners.push({key:s.key,mode,id:s.steps.join()});
}
function forget(m,s){
 const keep=e=>e.key!==s.key||e.id!==s.steps.join();
 m.memory=m.memory.filter(keep);
 if(m.returns)m.returns=m.returns.filter(r=>{
  const [, ,key,steps]=JSON.parse(r.token);
  return key!==s.key||steps.join()!==s.steps.join();
 });
 if(m.winners)m.winners=m.winners.filter(keep);
}
function rank(model,skills,mode){
 const winner=skills.length>1&&model?.winners?.find(e=>sameContext(e,skills[0],mode));
 const preferred=s=>winner&&s.key===winner.key&&s.steps.join()===winner.id?1:0;
 return skills.map(s=>({skill:s,score:score(model,s,mode)})).sort((a,b)=>preferred(b.skill)-preferred(a.skill)||b.score-a.score);
}
// Rehearse every example, then revisit the highest absolute errors.
function rehearse(m,examples,lr,offset){
 const hard=examples.map(e=>({e,error:Math.abs(forward(m,e.x).value-e.reward)}))
  .sort((a,b)=>b.error-a.error).slice(0,Math.ceil(examples.length/4));
 for(let i=0;i<examples.length;i++)step(m,examples[(i+offset)%examples.length],lr);
 for(const {e,error} of hard)if(error>.1)step(m,e,lr*.5);
}
function train(db,chosen,mode,reward,demonstration=false,verified=false){
 if(!db.skills.includes(chosen)||!["voice","text"].includes(mode)||![1,-1].includes(reward))throw Error("Invalid feedback.");
 const old=db.policy||init(),m=JSON.parse(JSON.stringify(old));
 const optionsFor=s=>db.skills.filter(o=>o.key===s.key&&needsText(o.steps)===needsText(s.steps));
 const group=optionsFor(chosen);
 if(!m.winners){
  m.winners=[];
  for(const e of m.memory){
   const s=db.skills.find(o=>o.key===e.key&&o.steps.join()===e.id);
   if(s&&e.reward>0&&rank(old,optionsFor(s),e.mode)[0].skill===s)remember(m,s,e.mode);
  }
 }
 // Let fresh feedback change this choice, without releasing other contexts.
 const auto=verified&&!demonstration&&reward===1;
 const protectedChoice=auto&&m.winners.some(e=>sameContext(e,chosen,mode));
 if(!auto)m.winners=m.winners.filter(e=>!sameContext(e,chosen,mode));
 const current=(demonstration?group:[chosen]).map(s=>({
   key:s.key,id:s.steps.join(),mode,x:features(s.key,s.steps,mode),reward:s===chosen?(auto ? 0.6:reward):-1
 }));
 if(current.length>capacity)throw Error("Use fewer alternatives for this phrase.");
 const previous=m.memory.filter(e=>!current.some(r=>r.mode===e.mode&&r.key===e.key&&r.id===e.id)).slice(current.length===capacity?m.memory.length:current.length-capacity);
 m.memory=previous.concat(current);
 m.updates++;
 const guards=[];
 for(const prior of previous){
  if(sameContext(prior,chosen,mode))continue;
  const needsText=prior.id.split(",").some(a=>!["editor","files","calc","controls","report"].includes(a));
  const options=db.skills.filter(s=>s.key===prior.key&&s.steps.some(a=>!["editor","files","calc","controls","report"].includes(a))===needsText);
  if(options.length<2)continue;
  const top=rank(old,options,prior.mode)[0].skill;
  if(prior.reward>0&&top.steps.join()===prior.id)guards.push([prior.mode,options,top]);
 }
 const before={q:chosen.q,runs:chosen.runs};
 if(!demonstration){chosen.q+=(auto ? 0.12:.4)*(reward-chosen.q);chosen.runs++}
 const acceptable=()=>guards.every(([mode,opts,top])=>rank(m,opts,mode)[0].skill===top)
   &&(!demonstration||rank(m,group,mode)[0].skill===chosen);
 for(let epoch=0;epoch<96;epoch++){
  const lr=.19/(1+epoch/18);
  rehearse(m,previous,lr*.8,epoch*7);
  for(const e of current)step(m,e,lr);
  if(epoch>=4&&acceptable()){
   const top=rank(m,group,mode)[0].skill;
   if(!protectedChoice&&reward>0&&top===chosen)remember(m,chosen,mode);
   else if(!protectedChoice&&top!==chosen&&m.memory.some(e=>sameContext(e,top,mode)&&e.id===top.steps.join()&&e.reward>0))remember(m,top,mode);
   m.verifiedUpdates=(old.verifiedUpdates||0)+Number(auto);
   db.rollback={model:db.policy||null,key:chosen.key,id:chosen.steps.join(),...before};
   db.policy=m;
   return;
  }
 }
 Object.assign(chosen,before);
 throw Error("Training would conflict with another preference. Try a distinct phrase.");
}
// Credit earlier decisions with the discounted terminal rating.
function ratePath(db,p,reward){
 if(![1,-1].includes(reward)||!p.completed||!p.optimization)throw Error("Complete the reviewed plan before rating.");
 const model=db.policy||null,m=model?{...model}:init();
 let rows=[...(m.returns||[])],target=reward;
 for(const edge of [...p.optimization.path].reverse()){
  const old=rows.find(r=>r.token===edge.token);
  rows=rows.filter(r=>r.token!==edge.token);
  const value=old?.value||0;
  rows.push({token:edge.token,value:value+.45*(target-value)});
  target*=.94**edge.actions.length;
 }
 m.returns=rows.slice(-128);m.planRatings=(m.planRatings||0)+1;
 db.rollback={model,batch:[]};db.policy=m;
}
function undo(db){
 const r=db.rollback;
 if(!r)throw Error("No update to undo.");
 const changes=(r.batch||[r]).map(x=>{
  const s=db.skills.find(s=>s.key===x.key&&s.steps.join()===x.id);
  if(!s)throw Error("Routine no longer available.");
  return {s,x};
 });
 for(const {s,x} of changes){s.q=x.q;s.runs=x.runs}
 db.policy=r.model;delete db.rollback;
}
// Extra replay passes are evaluated on retained examples, not a held-out test.
function refine({policy,skills}){
 if(!policy?.memory.length)return null;
 const m=JSON.parse(JSON.stringify(policy)),examples=m.memory;
 const loss=net=>examples.reduce((a,e)=>a+(forward(net,e.x).value-e.reward)**2,0)/examples.length;
 const groups=examples.map(e=>{
  const needs=e.id.split(",").some(k=>!["editor","files","calc","controls","report"].includes(k));
  const opts=skills.filter(s=>s.key===e.key&&s.steps.some(k=>!["editor","files","calc","controls","report"].includes(k))===needs);
  return {mode:e.mode,opts,top:rank(policy,opts,e.mode)[0]?.skill};
 }).filter(g=>g.opts.length>1);
 const before=loss(policy);
 let best=before,candidate=null;
 for(let pass=0;pass<8;pass++){
  rehearse(m,examples,.025/(1+pass),pass);
  const after=loss(m);
  if(after<best-1e-8&&groups.every(g=>rank(m,g.opts,g.mode)[0].skill===g.top)){
   best=after;candidate=JSON.parse(JSON.stringify(m));
  }
 }
 return candidate?{policy:candidate,before,after:best}:null;
}
const api={ratePath,rank,train,forget,undo,parameters,capacity,features,forward,refine};
if(typeof module!=="undefined")module.exports=api;else root.FinchPolicy=api;
})(globalThis);
