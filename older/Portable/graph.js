// Bipartite graph: routine prefixes receive messages from observed transitions
// sharing their final action. An observation cannot vote for its own label.
(function(root){
"use strict";
const F=typeof module!=="undefined"?require("./engine"):root.Finch;
const vocab=["note","task","priority","done"];
function network(edges){
 // Mean neighbor aggregation followed by a shared 12 x 6 x 4 MLP.
 const w=Array.from({length:72},(_,i)=>.23*Math.sin((i+1)*19)),v=Array(24).fill(0);
 function aggregate(steps,neighbors){
  const x=Array(12).fill(0);
  for(const a of steps)x[vocab.indexOf(a)]=1/steps.length;
  x[4+vocab.indexOf(steps.at(-1))]=1;
  for(const e of neighbors)x[8+e.label]+=1/neighbors.length;
  return x;
 }
 function forward(x){
  const h=Array.from({length:6},(_,j)=>Math.tanh(x.reduce((s,z,i)=>s+z*w[i*6+j],0)));
  const p=vocab.map((_,k)=>Math.exp(h.reduce((s,z,j)=>s+z*v[k*6+j],0)));
  const sum=p.reduce((a,b)=>a+b);
  return {h,p:p.map(z=>z/sum)};
 }
 const examples=edges.map(e=>({x:aggregate(e.prefix,edges.filter(o=>o.id!==e.id&&o.from===e.from)),target:e.label}));
 for(let epoch=0;epoch<20;epoch++){
  const lr=.18/(1+epoch*.1);
  for(const {x,target} of examples){
   const {h,p}=forward(x);
   for(let j=0;j<6;j++){
    let delta=0;
    for(let k=0;k<4;k++){
     const g=(k===target?1:0)-p[k];
     delta+=g*v[6*k+j];v[6*k+j]+=lr*g*h[j];
    }
    for(let i=0;i<12;i++)w[6*i+j]+=lr*x[i]*delta*(1-h[j]**2);
   }
  }
 }
 return (steps,neighbors)=>forward(aggregate(steps,neighbors)).p;
}
function build(skills,events,hidden){
 const local=skills.filter(s=>s.steps.length&&s.steps.every(a=>vocab.includes(a)&&a!=="done"));
 const links=[],edges=[],ideas=[],known=new Set(local.map(s=>s.steps.join()));
 const byAction=new Map();
 for(const s of local){
  for(const a of s.steps){
   const peer=byAction.get(a);
   if(peer&&peer.key!==s.key&&links.length<6)links.push({left:peer.key,right:s.key,action:a});
   if(!peer)byAction.set(a,s);
  }
 }
 events.forEach(({key},id)=>{
  const seq=key.split(",");
  if(hidden.has(key)||seq.some(a=>!vocab.includes(a)||a==="done"))return;
  for(let i=1;i<seq.length;i++)edges.push({id,from:seq[i-1],prefix:seq.slice(0,i),label:vocab.indexOf(seq[i])});
 });
 if(edges.length<3||!local.length)return {links,ideas,edges:edges.length};
 const predict=network(edges);
 for(const s of local){
  const from=s.steps.at(-1),neighbors=edges.filter(e=>e.from===from);
  if(neighbors.length<3)continue;
  const scores=predict(s.steps,neighbors),label=scores.indexOf(Math.max(...scores));
  const support=neighbors.filter(e=>e.label===label);
  const next=vocab[label],steps=[...s.steps,next],key=steps.join();
  if(scores[label]<.55||support.length<3||support.length/neighbors.length<.7||
     next==="done"||known.has(key)||hidden.has(key)||events.some(e=>e.key===key))continue;
  // Transfer only from a different context, never repeat an observed draft.
  if(!support.some(e=>e.prefix.join()!==s.steps.join()))continue;
  try{F.validate(steps,{})}catch{continue}
  ideas.push({name:s.key,steps,from,next,count:support.length,total:neighbors.length,score:scores[label]});
  known.add(key);
 }
 ideas.sort((a,b)=>b.score-a.score);
 return {links,ideas:ideas.slice(0,3),edges:edges.length};
}
const api={build};
if(typeof module!=="undefined")module.exports=api;else root.FinchGraph=api;
})(globalThis);
