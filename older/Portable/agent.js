// Shared Portable controller. Planning has no action ports.
(function(root){
"use strict";
const node=typeof module!=="undefined";
const F=node?require("./engine"):root.Finch;
const D=node?require("./discovery"):root.FinchDiscovery;
const R=node?require("./runtime"):root.FinchRuntime;
const L=node?require("./loop"):root.FinchLoop;
const S=node?require("./semantic"):root.FinchSemantic;
const I=node?require("./intent"):root.FinchIntent;
function adapter(a,platform){
 F.validate([a],platform);
 if(L.local.includes(a))return "Finch storage";
 if(F.native.includes(a))return "Desktop launcher";
 if(a==="copy")return "Clipboard";
 if(a==="map")return platform.android?"Android Maps":platform.apple?"Apple Maps":"Google Maps";
 if(a==="shortcut")return "Apple Shortcuts";
 if(a==="email")return "Mail app";
 if(a==="search")return "Web search";
 throw Error("No adapter for this action.");
}
function create(platform,visual){
 const library=new S.Library(),infer=I.create();
 function choose(db,input,mode,action){
  const data=I.split(input);
  if(!data||!I.actions.includes(action))throw Error("Choose a supported local action.");
  const p={input,mode,expression:data.phrase,payload:data.payload,steps:[action],choices:[],skill:null};
  p.spec=L.compile(p,db,platform);
  return p;
 }
 function suggest(db,input,mode){return library.lookup(db,input,platform,mode)}
 function prepare(db,input,mode,selected=null){
  if(!["text","voice"].includes(mode)||input.length>4000)throw Error("Invalid input mode or command length.");
  const t=input.trim(),named=db.skills.some(s=>s.key===F.norm(t.split(":")[0]));
  if(!selected&&!named){
   const setting=/^desktop settings(?:\s*:\s*|\s+)(.+)$/i.exec(t)||
     /^finch[, :]\s*((?:please|could|can|would|show|hide|turn|switch|enable|disable|check|uncheck|set)\b.+)$/i.exec(t);
   if(setting){
    const payload=setting[1].trim();
    if(!platform.desktop||!payload||payload.length>240||/[\x00-\x1f]/.test(payload))throw Error("Use a short setting request with the desktop launcher.");
    const p={input,mode,payload,steps:["controls"],setting:true,choices:[],skill:null};
    p.spec=L.compile(p,db,platform);return {kind:"plan",plan:p};
   }
   if(!platform.desktop&&["expense report","open expense report","analyze expenses","analyze last month's expenses","analyse last month’s expenses"].includes(F.norm(t)))return {kind:"ledger"};
   if(/^batch\s+/i.test(t))return {kind:"batch",jobs:D.batch(db,input,mode,platform)};
   if(/^browser(?:\s+|:)/i.test(t)){
    if(!platform.desktop||!db.extension)throw Error("Connect the desktop browser extension in Agent first.");
    return {kind:"browser"};
   }
   if(/^find (routine|skill)\s+/i.test(t))return {kind:"search",query:t.replace(/^find (routine|skill)\s+/i,"")};
  }
  if(!selected&&!named&&/^optimize\s+/i.test(t)){
   const p=D.optimize(db,input,mode);
   p.input=input;p.spec=L.compile(p,db,platform);
   return {kind:"plan",plan:p};
  }
  const context=selected?null:!named&&/^visual\s+/i.test(t)?visual.plan(input,mode):R.follow(db,input);
  const p=context?{...context,mode}:D.parse(db,input,mode,platform);
  if(selected){
   if(!p.choices.some(o=>o.skill===selected))throw Error("Routine unavailable. Search again.");
   p.skill=selected;p.steps=selected.steps;
  }
  p.input=input;p.spec=L.compile(p,db,platform);
  return {kind:"plan",plan:p};
 }
 function inspect(p){
  const actions=p.jobs?p.jobs.flatMap(j=>j.spec.actions):p.spec.actions;
  const routes=[...new Set(actions.map(a=>adapter(a,platform)))];
  const local=actions.every(a=>L.local.includes(a));
  const source=p.setting?"Desktop settings request":p.optimization?"Optimized local plan":p.predicted?"Suggested next step":p.expression?"Confirmed expression":p.resumed?"Recovery":p.jobs?"Batch":p.visual?"Visual match":p.follow?"Remembered task":p.parts?"Combined routines":p.skill?"Taught routine":p.trial?"Simulated goals":"Built-in command";
  const learn=local&&!p.resumed&&!!(p.jobs?p.jobs.some(j=>j.skill):p.skill);
  return {learn,description:[source,platform.os,...routes,local?"Finch verifies changes":"Check external results manually"].join(" · ")};
 }
 function bind(p){
  const route=inspect(p);
  const snapshot=()=>JSON.stringify([platform.os,p.mode,(p.jobs||[p]).map(j=>[j.spec.text,j.spec.actions.map(a=>[a,adapter(a,platform)])])]);
  const baseline=snapshot();
  function check(){
   if(snapshot()!==baseline)throw Error("Action or device changed. Preview again.");
   if(p.visual)visual.check(p.visual);
  }
  async function dispatch(a,text,ports){
   check();
   if(p.jobs||!p.spec.actions.includes(a)||text!==p.spec.text||L.local.includes(a))throw Error("Action outside preview.");
   if(a==="copy"){await ports.copy(text);return false}
   if(F.native.includes(a)){await ports.launch(a,p.setting?text:undefined);return false}
   return ports.link(a,F.link(a,text,platform));
  }
  return {...route,check,dispatch};
 }
 return {prepare,suggest,bind,infer,choose};
}
function rewards(outcomes){
 if(outcomes.some(o=>!["verified","unchanged"].includes(o.result.kind)))return new Set();
 return new Set(outcomes.filter(({job,result})=>job.skill&&!job.resumed&&result.kind==="verified"&&result.verified>0&&job.spec.actions.every(a=>L.local.includes(a))).map(o=>o.job.skill));
}
const api={create,adapter,rewards};
if(node)module.exports=api;else root.FinchAgent=api;
})(globalThis);
