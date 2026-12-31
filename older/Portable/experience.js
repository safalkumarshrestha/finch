// Fixed vocabulary is part of the version 2 storage format.
(function(root){
"use strict";
const names=["note","task","priority","done"];
function pack(events,hidden){
 const runs=[];
 for(const {key,session} of events){
  const code=key.split(",").reduce((v,a)=>v*5+names.indexOf(a)+1,0);
  const last=runs.at(-1);
  if(last&&last[0]===code&&last[1]===session)last[2]++;
  else runs.push([code,session,1]);
 }
 return {version:2,events:runs,hidden:[...hidden]};
}
function unpack(data){
 if(!Array.isArray(data?.events))return [];
 if(data.version===1)return data.events.slice(-64);
 if(data.version!==2)return [];
 const events=[];
 for(const row of data.events.slice(-64)){
  if(!Array.isArray(row)||row.length!==3)continue;
  let [code,session,count]=row;
  if(!Number.isInteger(code)||code<6||code>=625||!Number.isInteger(count)||count<1||count>64)continue;
  const steps=[];
  while(code){steps.unshift(names[code%5-1]);code=Math.floor(code/5)}
  if(steps.includes(undefined))continue;
  for(let i=0;i<count;i++)events.push({key:steps.join(),session});
 }
 return events.slice(-64);
}
// Two positions of one-hot context, four hidden units and a four-way softmax.
// The next observed action supplies the label. Never fit on the probe sequence.
function analyze(events){
 if(events.length<7)return null;
 const rows=events.map(e=>e.key.split(",").map(a=>names.indexOf(a)));
 const probe=rows.pop(),examples=[];
 function transitions(seq){
  return seq.slice(1).map((target,i)=>({indices:i?[seq[i],4+seq[i-1]]:[seq[i]],target}));
 }
 for(const seq of rows)examples.push(...transitions(seq));
 const w=Array.from({length:32},(_,i)=>.34*Math.sin(13*(i+1))),v=Array(16).fill(0);
 function forward({indices}){
  const h=Array.from({length:4},(_,j)=>Math.tanh(indices.reduce((s,i)=>s+w[4*i+j],0)));
  const y=names.map((_,k)=>Math.exp(h.reduce((s,x,j)=>s+x*v[k*4+j],0)));
  const sum=y.reduce((a,b)=>a+b);
  return {h,p:y.map(x=>x/sum)};
 }
 const loss=set=>set.reduce((s,e)=>s-Math.log(forward(e).p[e.target]),0)/set.length;
 const before=loss(examples);
 for(let epoch=0;epoch<14;epoch++){
  const lr=.14/(1+.12*epoch);
  for(const e of examples){
   const {h,p}=forward(e);
   for(let j=0;j<4;j++){
    let d=0;
    for(let k=0;k<4;k++){
     const g=(k===e.target?1:0)-p[k];
     d+=g*v[4*k+j];v[4*k+j]+=lr*g*h[j];
    }
    for(const i of e.indices)w[4*i+j]+=lr*d*(1-h[j]**2);
   }
  }
 }
 const surprise=loss(transitions(probe)),after=loss(examples);
 return {before,after,surprise,training:rows.length,steps:probe.map(i=>names[i]),
  unusual:surprise>Math.log(4)&&surprise>after+.6};
}
const api={pack,unpack,analyze};
if(typeof module!=="undefined")module.exports=api;else root.FinchExperience=api;
})(globalThis);
