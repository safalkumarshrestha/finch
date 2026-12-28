// Model snapshots and aggregate telemetry. No raw command log.
(function(root){
"use strict";
const F=typeof module!=="undefined"?require("./engine.js"):root.Finch;
const copy=v=>JSON.parse(JSON.stringify(v));
function environment(nav,bridge,worker){
 const ua=nav.userAgent||"",android=/Android/.test(ua);
 const ios=/iPhone|iPad|iPod/.test(ua)||(/Mac/.test(ua)&&nav.maxTouchPoints>1);
 const os=android?"Android":ios?"iOS":/Mac/.test(ua)?"macOS":/Win/.test(ua)?"Windows":/Linux/.test(ua)?"Linux":"Browser";
 const desktop=!!bridge&&!ios&&!android;
 return {os,embedded:ua.includes("FinchEmbedded"),android,apple:ios||os==="macOS",desktop,worker:!!worker,
  copy:!!nav.clipboard?.writeText,capture:!!nav.mediaDevices?.getDisplayMedia};
}
function context(db){
 if(!db.remember||!db.lastTask)return null;
 const hits=(db.tasks||[]).filter(t=>t.text===db.lastTask);
 return hits.length===1?hits[0]:null;
}
function follow(db,input){
 const key=F.norm(input);
 if(db.skills.some(s=>s.key===key))return null;
 const m=/^(?:please )?(prioriti[sz]e it|make it urgent|finish it|complete it|mark it done|mark it as done)$/.exec(key);
 if(!m)return null;
 const t=context(db);
 if(!t)throw Error("No remembered task. Enable context and run a task command first, or name the task.");
 // Do not reparse text as a routine, even if a custom phrase overlaps.
 const action=/^(prioriti|make)/.test(m[1])?"priority":"done";
 return {steps:[action],payload:t.text,skill:null,choices:[],follow:true};
}
function log(db,p,result,ms){
 const list=db.activity??=[];
 list.unshift({mode:p.mode==="voice"?"voice":"text",kind:result.kind,verified:result.verified,ms:Math.max(0,Math.round(ms))});
 list.length=Math.min(50,list.length);
 if(db.remember&&result.kind==="verified"&&result.log.some(e=>e.state==="Verified"&&["task","priority","done"].includes(e.action))){
  db.lastTask=p.spec.text;
 }
}
function report(db){
 const rows=db.activity||[],n=rows.length;
 const count=k=>rows.filter(r=>r.kind===k).length;
 const times=rows.map(r=>r.ms).sort((a,b)=>a-b);
 return {runs:n,verified:count("verified"),stopped:count("stopped"),unchanged:count("unchanged"),
  external:count("handoff")+count("manual"),voice:rows.filter(r=>r.mode==="voice").length,
  changes:rows.reduce((sum,r)=>sum+r.verified,0),median:n?Math.round((times[(n-1)>>1]+times[n>>1])/2):0};
}
function model(db){
 return copy({policy:db.policy||null,skills:db.skills});
}
function checkpoint(db,name){
 const label=name.trim();
 if(!label||label.length>48)throw Error("Use a checkpoint name of 1–48 characters.");
 const points=db.points??=[];
 if(points.length>=3)throw Error("Remove a checkpoint before adding a fourth.");
 if(points.some(p=>F.norm(p.label)===F.norm(label)))throw Error("This checkpoint name already exists.");
 points.unshift({label,time:Date.now(),...model(db)});
}
function restore(db,i,platform){
 const point=db.points?.[i];
 if(!point)throw Error("Checkpoint unavailable.");
 const saved=model(point);
 for(const s of saved.skills)F.validate(s.steps,platform);
 db.skills=saved.skills;db.policy=saved.policy;
 delete db.rollback;delete db.refinement;
}
const api={environment,context,follow,log,report,model,checkpoint,restore};
if(typeof module!=="undefined")module.exports=api;else root.FinchRuntime=api;
})(globalThis);
