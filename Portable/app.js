"use strict";
const $=id=>document.getElementById(id), F=Finch, store="finch.v3";
const R=FinchRuntime;
const platform=R.environment(navigator,false,typeof Worker==="function");
const os=platform.os;
let listening=null;
function cancelVoice(){
 const rec=listening;listening=null;
 if(rec){rec.abort();$("voice").disabled=false}
}
let db=F.initial(),draft=[],plan=null,rating=null,token="",busy=false;
function status(msg){$("status").textContent=msg}
function persist(){localStorage.setItem(store,JSON.stringify(db))}
function mutate(fn){
 const old=JSON.stringify(db);
 try{
  if(localStorage.getItem(store)!==old)throw Error("Storage changed. Reload before continuing.");
  fn();persist();
 }catch(e){db=JSON.parse(old);reset();throw Error("Update cancelled. "+e.message)}
}
function guard(fn){return async()=>{try{await fn()}catch(e){status(e.message)}}}
function make(parent,tag,text,click){
 const el=document.createElement(tag);el.textContent=text;
 if(click)el.onclick=guard(click);$(parent).append(el);return el;
}
const P=Perception, learner=FinchPolicy;
let mode="text",stopRequested=false,recovery=null;
const D=FinchDiscovery,patterns=D.tracker();
const demo=D.demonstration();
function demoView(){
 const {active,message,steps}=demo.state();
 $("demoBar").hidden=!active&&!message;
 $("demoState").textContent=message||"Demonstrating · "+(steps.map(a=>F.labels[a]).join(" → ")||"Run a local command");
 $("finishDemo").hidden=!active||!steps.length;
 $("startDemo").disabled=active;
 $("cancelDemo").textContent=active?"Cancel demonstration":"Dismiss";
}
$("startDemo").onclick=guard(()=>{
 if(busy)return;
 demo.start();demoView();navigate("run");$("command").value="";$("command").focus();
 status("Run local commands with the same text. Changes are real.");
});
$("cancelDemo").onclick=()=>{demo.clear();demoView()};
$("finishDemo").onclick=guard(()=>{
 if(busy)return;
 if(draft.length&&!confirm("Replace your current draft?"))return;
 draft=demo.finish();demoView();navigate("teach");$("name").value="";$("name").focus();
 status("Review the demonstrated actions and name the routine. No input text is included.");
});
let pendingNext=null;
function clearNext(){
 pendingNext=null;$("nextAction").hidden=true;
 $("nextReason").textContent="";$("nextPreview").textContent="";
}
function offerNext(p,result){
 if(!$("discover").checked||!$("predict").checked||demo.state().active||p.resumed)return;
 const hint=patterns.predict(db,p,result);
 if(!hint)return;
 const {next,confidence,count,total}=hint;
 pendingNext={next,input:p.input};
 $("nextReason").textContent=count+" of "+total+" matching combinations continued this way · "+Math.round(confidence*100)+"/100 confidence score";
 $("nextPreview").textContent="Preview "+next.spec.actions.map(a=>F.labels[a]).join(" → ");
 $("nextAction").hidden=false;
}
$("nextDismiss").onclick=clearNext;
$("nextPreview").onclick=guard(()=>{
 if(!pendingNext||busy)return;
 const {next,input}=pendingNext;
 if(input!==$("command").value||localStorage.getItem(store)!==JSON.stringify(db)||
    next.spec.baseline!==JSON.stringify(FinchLoop.snapshot(db))){
  clearNext();throw Error("Context changed. Preview a new command.");
 }
 reset();
 next.input=F.labels[next.steps[0]]+": "+next.payload;
 $("command").value=next.input;mode=next.mode;
 reviewPlan(next);
 status("Suggested from prior workflows. Review all steps before Run.");
});
function learnWorkflow(p,result){
 if($("discover").checked&&patterns.observe(p,result))saveWorkflow();
 demo.observe(p,result);demoView();
}
function breakWorkflow(){
 patterns.interrupt();
 if(demo.state().active)demo.clear("Demonstration ended. Interrupted or resumed work cannot teach a routine.");
 demoView();
}
function graphView(){
 const box=$("skillGraph");
 box.replaceChildren();
 if(!$("discover").checked){
  make("skillGraph","small","Enable discovery to see relationships between local routines.");return;
 }
 const graph=patterns.graph(db);
 make("skillGraph","p",graph.edges+" observed transitions · "+graph.ideas.length+" proposed extensions");
 for(const link of graph.links)make("skillGraph","p","“"+link.left+"” and “"+link.right+"” share "+F.labels[link.action]+".");
 if(!graph.ideas.length)make("skillGraph","small","No new extension has enough support. Try a local routine ending in an action you often follow with another step.");
 for(const item of graph.ideas){
  make("skillGraph","p","Extend “"+item.name+"” · "+item.steps.map(a=>F.labels[a]).join(" → "));
  make("skillGraph","small",item.count+" of "+item.total+" recorded transitions after "+F.labels[item.from]+" led to "+F.labels[item.next]+".");
  make("skillGraph","button","Review extension",()=>{
   if(busy||!patterns.graph(db).ideas.some(x=>x.name===item.name&&x.steps.join()===item.steps.join()))return;
   if(draft.length&&!confirm("Replace your current draft?"))return;
   draft=item.steps.slice();$("name").value="";render();$("name").focus();
   status("Choose a new phrase to keep the original routine unchanged.");
  });
  make("skillGraph","button","Hide extension",()=>{patterns.dismiss(item.steps);saveWorkflow();listPatterns()});
 }
}
function listPatterns(){
 graphView();
 $("mined").replaceChildren();
 const info=patterns.summary();
 $("workflowStats").textContent=($("discover").checked?(db.workflowMemory?"On this device":"This session"):"Discovery off")+" · "+info.total+" / 64 combinations · "+info.sessions+" sessions · "+info.hidden+" hidden";
 const probe=patterns.insight();
 $("insight").textContent=!$("discover").checked?"Enable discovery to learn from local action sequences.":!probe?"Needs seven visible combinations, including the latest one.":
  (probe.unusual?"Unusual sequence":"No novelty flag")+" · "+probe.steps.map(a=>F.labels[a]).join(" → ")+
  " · Trained on "+probe.training+" earlier combinations. Average prediction loss "+probe.after.toFixed(2)+" · Latest loss "+probe.surprise.toFixed(2)+". Lower means more predictable.";
 $("clearFlows").hidden=!info.total&&!info.hidden;
 $("unhideFlows").hidden=!info.hidden;
 if(!$("discover").checked)return;
 const suggestions=patterns.suggestions(db);
 if(!suggestions.length)make("mined","small","No repeated combinations yet.");
 for(const item of suggestions){
  make("mined","p",item.steps.map(a=>F.labels[a]).join(" → ")+" · "+item.count+" times");
  make("mined","button","Use as draft",()=>{
   if(draft.length&&!confirm("Replace the current draft?"))return;
   draft=item.steps.slice();$("name").value="";render();$("name").focus();
   status("Choose a phrase, review the actions and save.");
  });
  make("mined","button","Hide suggestion",()=>{patterns.dismiss(item.steps);saveWorkflow();listPatterns()});
 }
}
function saveWorkflow(){
 if(!db.workflowMemory)return;
 try{mutate(()=>{db.workflowMemory=patterns.snapshot()})}
 catch(e){patterns.restore(db.workflowMemory);$("workflowStats").textContent="History could not be saved. Reload before continuing."}
}
$("rememberFlows").onchange=guard(()=>{
 const on=$("rememberFlows").checked;
 if(!on&&!confirm("Delete saved workflow history and continue with session-only discovery?")){
  $("rememberFlows").checked=true;return;
 }
 try{
  mutate(()=>{if(on)db.workflowMemory=D.tracker().snapshot();else delete db.workflowMemory});
  patterns.clear();$("discover").checked=true;
 }finally{$("rememberFlows").checked=!!db.workflowMemory;listPatterns()}
});
$("discover").onchange=guard(()=>{
 if(db.workflowMemory&&!$("discover").checked){
  if(!confirm("Turn off discovery and erase saved workflow history?")){$("discover").checked=true;return}
  try{mutate(()=>{delete db.workflowMemory})}
  finally{$("rememberFlows").checked=$("discover").checked=!!db.workflowMemory}
 }
 patterns.clear();listPatterns();
});
$("clearFlows").onclick=guard(()=>{
 if(!confirm("Clear workflow counts and hidden suggestions? Saved routines will stay."))return;
 patterns.clear();saveWorkflow();listPatterns();
});
$("unhideFlows").onclick=guard(()=>{patterns.unhide();saveWorkflow();listPatterns()});

function identify(steps){
 const rows=P.scan($("controls"));
 const found=P.locate(steps,rows);
 rows.forEach(r=>r.el.classList.toggle("selected",found.includes(r)));
 return found.map(r=>r.el.dataset.intent);
}
function reset(){
 clearNext();
 $("extensionPreview").hidden=true;$("extText").textContent="";$("sendExt").onclick=null;
 recovery=null;$("resume").hidden=true;$("similar").replaceChildren();
 $("evidence").textContent="";
 $("trace").replaceChildren();$("autoreward").checked=false;$("autobox").hidden=true;
 $("stop").hidden=true;$("handoff").onclick=null;
 for(const el of $("controls").children)el.classList.toggle("selected",false);
 plan=null;rating=null;$("rate").hidden=$("review").hidden=$("handoff").hidden=true;$("handoff").removeAttribute("href");$("start").hidden=false;
}
function navigate(page){
 if(busy)return;
 cancelVoice();reset();status("");$("surface").hidden=page==="notes"||page==="manage";$("hint").textContent=page==="teach"?"Tap actions in order to add them to your routine.":"Select an action to start a command. Highlighted controls match the preview.";for(const tab of document.querySelectorAll("nav button")){
 const active=tab.dataset.page===page;tab.classList.toggle("on",active);$(tab.dataset.page).hidden=!active}
 render();
}
function example(t){if(busy)return;mode="text";navigate("run");$("command").value=t;$("command").focus()}
function render(){
 dashboard();
 listPatterns();
 $("expressions").replaceChildren();
 if(!db.expressions?.length)make("expressions","small","No saved expressions.");
 for(const e of db.expressions||[]){
  make("expressions","button","Forget “"+e.phrase+"” · "+F.labels[e.action],()=>{
   mutate(()=>{db.expressions=db.expressions.filter(row=>row!==e)});render();
  });
 }
 demoView();
 $("stats").textContent="96 graph weights · 48 workflow weights · 4,096 intent weights · "+learner.parameters.toLocaleString()+" policy parameters · "+(db.policy?.updates||0)+" updates · "+(db.policy?.memory.length||0)+" / "+learner.capacity+" replay examples · "+(db.policy?.winners?.length||0)+" saved choices · "+(db.policy?.verifiedUpdates||0)+" automatic updates · "+(db.policy?.planRatings||0)+" plan ratings";
 $("undo").disabled=!db.rollback;
 for(const id of ["saved","library","draft"])$(id).replaceChildren();
 draft.forEach(a=>make("draft","li",F.labels[a]));
 if(!db.skills.length)make("library","small","No routines yet.");
 db.skills.forEach((s,i)=>{
 make("library","p",s.key+"  ·  "+s.steps.map(a=>F.labels[a]).join(" → ")+"  ·  "+s.runs+" ratings");
 make("library","button","Use phrase",()=>example(s.key+(s.steps.every(a=>F.native.includes(a))?"":": ")));
 make("library","button","Add to draft",()=>{
 const next=[...draft,...s.steps];F.validate(next,platform);draft=next;render();status("Copied these steps into the draft.");
 });
 make("library","button","Remove",()=>{if(confirm("Remove this version?")){mutate(()=>{
 db.skills.splice(i,1);delete db.rollback;
 if(db.policy)learner.forget(db.policy,s);
 });render()}});
 });
 $("tasks").replaceChildren();
 if(!db.tasks?.length)make("tasks","small","Try “priority task: Call Sam”.");
 for(const t of db.tasks||[]){
  make("tasks","p",(t.done?"✓ Done · ":t.priority?"★ Priority · ":"Open · ")+t.text);
  make("tasks","button",t.done?"Reopen":"Complete",()=>{mutate(()=>{t.done=!t.done});render()});
  make("tasks","button","Remove",()=>{if(confirm("Remove this task?")){mutate(()=>{db.tasks.splice(db.tasks.indexOf(t),1);if(t.text===db.lastTask)delete db.lastTask});render()}});
 }
 if(!db.notes.length)make("saved","small","No saved notes.");
 db.notes.forEach((n,i)=>{make("saved","p",n);make("saved","button","Delete",()=>{if(confirm("Delete note?")){mutate(()=>db.notes.splice(i,1));render()}})});
}
const agent=FinchAgent.create(platform,{plan:(...args)=>visualTargets.plan(...args),check:v=>visualTargets.check(v)});
function bindReview(p){
 p.route=agent.bind(p);
 $("route").textContent=p.route.description;
 $("autobox").hidden=!p.route.learn;
}
function suggestRoutine(input){
 const hits=agent.suggest(db,input,mode);
 const out=$("similar");
 out.replaceChildren();
 for(const {skill,payload,shared} of hits){
  const title=skill.key+" · "+skill.steps.map(a=>F.labels[a]).join(" → ");
  const button=make("similar","button",title,()=>{
   if(busy||!db.skills.includes(skill))return;
   const needs=skill.steps.some(a=>!F.native.includes(a));
   $("command").value=skill.key+(needs?": "+payload:"");
   if(needs&&!payload){reset();$("command").focus();status("Enter the text after the colon and preview the plan.");return}
   preview(skill);
  });
  button.title="Shared concepts: "+shared.join(", ");
 }
 if(hits.length)status("Related routines · Choose one to review. No actions have run.");
 else status(db.skills.length?"No close match. Try a different phrase.":"Teach a routine before using skill search.");
 return hits.length;
}
$("findSkill").onclick=guard(()=>{
 if(busy)return;
 cancelVoice();reset();suggestRoutine($("command").value);
});
function reviewBatch(jobs,input,resumed=false){
 const actions=jobs.flatMap(j=>j.spec.actions);
 identify(actions);
 plan={jobs,input,mode,resumed,spec:{actions,baseline:jobs[0].spec.baseline}};
 $("source").textContent=mode.toUpperCase()+" · LOCAL BATCH";
 $("steps").replaceChildren();$("options").replaceChildren();
 for(const {spec,skill} of jobs){
  const names=spec.actions.map(a=>F.labels[a]).join(" → ");
  make("steps","li",(skill?skill.key+" · ":"")+names+" — "+spec.text);
 }
 $("payload").textContent=jobs.length+" commands · "+actions.length+" actions";
 $("notice").textContent="Run processes this list in order. Earlier changes remain if stopped.";
 bindReview(plan);
 $("review").hidden=false;
 status(resumed?"Review the remaining actions. Learning is off for recovery.":"Review every command before running the batch.");
}
async function processBatch(p,io,auto){
 const {outcomes,verified,remaining,message}=await D.runBatch(p.jobs,io);
 $("review").hidden=true;plan=null;
 if(localStorage.getItem(store)!==JSON.stringify(db)){
  breakWorkflow();status("Storage changed. Check Tasks & notes before continuing.");return;
 }
 try{mutate(()=>{for(const {job,result,ms} of outcomes)R.log(db,job,result,ms)})}
 catch(e){breakWorkflow();status(verified+" verified changes. Could not save statistics. Check Tasks & notes. "+e.message);return}
 dashboard();
 if(message!==null||p.resumed)breakWorkflow();
 else for(const {job,result} of outcomes)learnWorkflow(job,result);
 if(message!==null){
  if(remaining.length){
   recovery={jobs:remaining,input:p.input,spec:remaining[0].spec};
   $("resume").hidden=false;
  }
  status(message+" "+verified+" changes verified. No learning update.");return;
 }
 const winners=FinchAgent.rewards(outcomes);
 let summary="Completed "+outcomes.length+" commands · "+verified+" verified changes.";
 if(auto&&!p.resumed&&winners.size){
  try{
   mutate(()=>{
    const model=db.policy||null;
    const batch=Array.from(winners,s=>({key:s.key,id:s.steps.join(),q:s.q,runs:s.runs}));
    for(const skill of winners)learner.train(db,skill,p.mode,1,false,true);
    db.rollback={model,batch};
   });
   scheduleTraining();summary+=" Learned from "+winners.size+" distinct routines.";
  }catch(e){summary+=" Learning skipped. "+e.message}
 }
 status(summary);
}
function offerIntent(input,data){
 const options=FinchIntent.actions.slice();
 if(data.action)options.sort((a,b)=>Number(b===data.action)-Number(a===data.action));
 for(const action of options){
  const prefix=action===data.action?(data.learned?"Learned · ":"Suggested · "):"";
  make("similar","button",prefix+F.labels[action],()=>{
   if(busy||$("command").value!==input)return;
   const p=agent.choose(db,input,mode,action);
   reset();reviewPlan(p);
  });
 }
 status(data.action?"Choose the suggested action or correct it. Nothing has run.":"No clear match. Choose a local action to preview.");
}
function preview(selected=null){
 if(busy)return;
 cancelVoice();reset();const input=$("command").value;
 let p;
 try{
  const result=agent.prepare(db,input,mode,selected);
  if(result.kind==="ledger"){
   $("ledgerPanel").open=true;$("ledgerInput").focus();status("Review the month, paste your table and select Analyze table.");return;
  }
  if(result.kind==="batch")return reviewBatch(result.jobs,input);
  if(result.kind==="browser")return browserCommand(input);
  if(result.kind==="search")return suggestRoutine(result.query);
  p=result.plan;
 }
 catch(err){
  const data=err.message.startsWith("Unknown command")?agent.infer(db,input):null;
  if(data?.learned)return offerIntent(input,data);
  for(const key of D.near(db,input)){
   make("similar","button","Preview “"+key+"”",()=>{
    $("command").value=key+input.slice(input.indexOf(":"));preview();
   });
  }
  if(!$("similar").children.length&&err.message.startsWith("Unknown command")){
   const found=db.skills.length&&suggestRoutine(input);
   if(data)return offerIntent(input,data);
   if(found)return;
  }
  throw err;
 }
 reviewPlan(p);
}
function reviewPlan(p){
 F.validate(p.steps,platform);
 $("source").textContent=(mode==="voice"?"VOICE":"TEXT")+(p.follow?" · REMEMBERED TASK":"");
 bindReview(p);
 identify(p.spec.actions);plan=p;$("steps").replaceChildren();p.spec.actions.forEach(a=>make("steps","li",F.labels[a]));

 $("payload").textContent=p.payload;$("review").hidden=false;
 $("notice").textContent=p.steps.includes("shortcut")?"Running this named shortcut may change your device. Review it in Shortcuts first.":p.steps.some(a=>F.external.includes(a))?"External steps open another app or service. Check the text before continuing.":"Local actions only.";
 $("options").replaceChildren();
 if(p.setting)$("notice").textContent="Run opens the desktop panel with your request. Review the window scan, then approve any change separately.";
 if(p.optimization){
  const {path,states,edges}=p.optimization;
  make("options","small","Simulated "+edges+" transitions across "+states+" decision states.");
  for(const edge of path)make("options","p",(edge.key?"Routine “"+edge.key+"”":"Direct")+" · "+edge.actions.map(a=>F.labels[a]).join(" → "));
  $("notice").textContent="Review the sequence. Rate the whole plan after verification.";
 }
 if(p.expression){
  make("options","button","Remember “"+p.expression+"” as "+F.labels[p.steps[0]],()=>{
   if(busy||p!==plan||p.input!==$("command").value)return;
   mutate(()=>FinchIntent.remember(db,p.expression,p.steps[0]));
   $("options").replaceChildren();status("Expression saved. No action has run.");
  });
 }
 if(p.visual){
  $("notice").textContent="Visual "+p.visual.name+" · Check blue region "+(p.visual.pick+1)+" in Screen comparison. Run performs the listed Finch action only. No screenshot clicks.";
 }
 if(p.parts){
  for(const part of p.parts)make("options","p",part.key+" → "+(part.actions.map(a=>F.labels[a]).join(" + ")||"Included above"));
  make("options","button","Copy plan to Teach",()=>{
   if(plan!==p||busy)return;
   if(draft.length&&!confirm("Replace the current draft?"))return;
   draft=p.steps.slice();navigate("teach");$("name").value="";$("name").focus();
   status("Name this copy to reuse the actions with different text.");
  });
  $("notice").textContent="Local plan. All actions use the same text. Review any added prerequisite before running.";
 }
 if(p.choices.length>1){
  make("options","small","Choose a preferred version for "+mode+" commands. This trains without running.");
  for(const {skill} of p.choices){
   make("options","button",(skill===p.skill?"Selected · ":"Prefer · ")+skill.steps.map(a=>F.labels[a]).join(" → "),()=>{
    if(busy||plan!==p)return;
    mutate(()=>learner.train(db,skill,p.mode,1,true));scheduleTraining();
    preview();status("Preference learned. Check the selected plan.");
   });
  }
 }
 status(p.parts?"Review "+p.parts.length+" routines and their combined actions.":p.trial?"Simulated "+p.trial.tested+" local states. "+(p.trial.steps.length?"Review before running.":"Goal already satisfied."):"Ready for review.");
}
function finish(p,msg){
 $("handoff").onclick=null;
 status(msg);$("review").hidden=true;plan=null;
 if(p.skill||p.optimization&&p.completed){
  rating=p;$("rate").hidden=false;
  if(p.steps.some(a=>!FinchLoop.local.includes(a)))$("evidence").textContent="Optional: compare before and after images in Screen comparison below, then rate the result here.";
 }
}
$("stop").onclick=()=>{
 stopRequested=true;
 if(!busy){reset();status("Handoff cancelled. Earlier actions remain.")}
 else status("Stopping after the current step…");
};
$("resume").onclick=guard(()=>{
 if(!recovery||busy)return;
 const {spec,input,jobs}=recovery;
 if($("command").value!==input||spec.baseline!==JSON.stringify(FinchLoop.snapshot(db))||localStorage.getItem(store)!==JSON.stringify(db)){
  reset();throw Error("State changed. Review Tasks & notes before trying again.");
 }
 if(jobs){reset();reviewBatch(jobs,input,true);return}
 identify(spec.actions);
 reset();
 plan={spec,input,steps:spec.actions,payload:spec.text,choices:[],mode,skill:null,resumed:true};bindReview(plan);
 $("steps").replaceChildren();$("options").replaceChildren();
 spec.actions.forEach(a=>make("steps","li",F.labels[a]));
 $("payload").textContent=spec.text;$("notice").textContent="Remaining local actions only. No training on partial runs.";
 $("review").hidden=false;status("Earlier verified actions will not repeat. Review and select Run.");
});
async function run(){
 if(!plan||busy||$("start").hidden)return;
 if($("command").value!==plan.input){reset();status("Command changed. Preview again.");return}
 try{plan.route.check()}catch(e){reset();throw e}
 const p=plan,auto=p.route.learn&&$("autoreward").checked;
 $("options").replaceChildren();$("autobox").hidden=true;busy=true;stopRequested=false;
 $("stop").hidden=false;
 for(const id of ["command","start","preview","voice","findSkill"])$(id).disabled=true;
 function read(){
  const value=localStorage.getItem(store);
  if(value!==JSON.stringify(db))throw Error("Storage changed. Reload Finch.");
  return JSON.parse(value);
 }
 function report(a,state){make("trace","li",F.labels[a]+" · "+state)}
 const ports={
  async copy(text){
   if(!navigator.clipboard)throw Error("Clipboard unavailable.");
   await navigator.clipboard.writeText(text);
  },
  async launch(action,request){
   const r=await fetch("/launch",{method:"POST",headers:{"X-Finch":token,"Content-Type":"application/json"},body:JSON.stringify({action,request})});
   if(!r.ok)throw Error("Desktop launch unavailable.");
  },
  link(a,href){
  const link=$("handoff");
  link.href=href;link.target=platform.embedded?"_self":"_blank";link.rel="noopener noreferrer";
  link.textContent=F.labels[a];link.hidden=false;$("start").hidden=true;
  link.onclick=event=>{
   try{
    if(plan!==p||stopRequested||link.href!==new URL(href).href)throw Error("Handoff changed.");
    p.route.check();read();identify([a]);
   }catch(e){event.preventDefault();reset();status(e.message);return}
   report(a,"Handoff requested · check result");
   $("stop").hidden=true;finish(p,"Check the destination app before rating.");
  };
  return true;
  }
 };
 let awaiting=false;
 try{
  const started=Date.now();
  const io={
   read,observe:actions=>{p.route.check();identify(actions)},dispatch:(a,text)=>p.route.dispatch(a,text,ports),report,stopped:()=>stopRequested,
   pause:()=>new Promise(resolve=>setTimeout(resolve,600)),
   write:(a,text)=>mutate(()=>FinchLoop.apply(db,a,text))
  };
  if(p.jobs){
   io.report=(a,state,index,n,total)=>{
    status("Batch · "+n+" / "+total+" actions complete");
    make("trace","li","Command "+index+" · "+F.labels[a]+" · "+state);
   };
   await processBatch(p,io,auto);return;
  }
  const result=await FinchLoop.execute(p.spec,io);
  if(localStorage.getItem(store)===JSON.stringify(db)){
   try{mutate(()=>R.log(db,p,result,Date.now()-started));dashboard()}
   catch(e){breakWorkflow();status("Run ended. Statistics could not be saved. "+e.message);return}
  }
  if(p.resumed||localStorage.getItem(store)!==JSON.stringify(db))breakWorkflow();
  else {offerNext(p,result);learnWorkflow(p,result)}
  if(result.kind==="handoff"){
   awaiting=true;status("Select the link below to finish the handoff.");return;
  }
  if(result.kind==="manual"){finish(p,"Check the result before rating.");return}
  if(p.optimization&&result.kind==="verified"&&result.verified===p.spec.actions.length)p.completed=true;
  if(result.kind==="verified"&&(!auto||!FinchAgent.rewards([{job:p,result}]).size)){finish(p,"Verified "+result.verified+" local changes.");return}
  $("review").hidden=true;plan=null;
  if(result.kind==="stopped"){
   const rest=localStorage.getItem(store)===JSON.stringify(db)?D.recover(p.spec,result,db):null;
   if(rest&&!p.visual){recovery={spec:rest,input:p.input};$("resume").hidden=false}
   status(result.message+(result.attempted?" Earlier actions may remain.":"")+" No learning update.");return;
  }
  if(result.kind==="unchanged"){status("Goal already reached. Nothing changed or learned.");return}
  try{
   mutate(()=>learner.train(db,p.skill,p.mode,1,false,true));scheduleTraining();
   status("Verified "+result.verified+" local changes. Positive feedback saved. Undo in Teach.");
  }catch(e){status("Changes verified. No learning update. "+e.message)}
 }finally{
  busy=false;$("stop").hidden=!awaiting;
  for(const id of ["command","start","preview","voice","findSkill"])$(id).disabled=false;
 }
}
for(const tab of document.querySelectorAll("nav button"))tab.onclick=()=>navigate(tab.dataset.page);
$("preview").onclick=guard(preview);$("start").onclick=guard(run);
$("command").oninput=()=>{cancelVoice();$("source").textContent="TEXT";mode="text";reset();status("")};$("command").onkeydown=e=>{if(e.key==="Enter")$("preview").click()};
$("add").onclick=guard(()=>{const next=[...draft,$("action").value];F.validate(next,platform);draft=next;render();status("")});
$("back").onclick=()=>{draft.pop();render()};
$("save").onclick=guard(()=>{
 const name=$("name").value;
 F.validate(draft,platform);mutate(()=>F.teach(db,name,draft,platform));
 example(F.norm(name)+(draft.every(a=>F.native.includes(a))?"":": "));draft=[];$("name").value="";status("Learned. Complete the command and preview it.");
});
for(const [id,value] of [["yes",1],["no",-1]])$(id).onclick=guard(()=>{if(!rating)return;mutate(()=>rating.optimization?learner.ratePath(db,rating,value):F.rate(rating,value,db));scheduleTraining();reset();status("Rating saved. Future choices use this feedback.")});
$("undo").onclick=guard(()=>{stopTraining();mutate(()=>{learner.undo(db);delete db.refinement});$("training").textContent="";render();status("Restored the previous learning state.")});
$("forget").onclick=guard(()=>{
 if(!confirm("Clear workflow memory, expressions, active weights, replay and ratings? Named checkpoints are kept."))return;
 stopTraining();$("training").textContent="";mutate(()=>{delete db.refinement;delete db.policy;delete db.expressions;delete db.workflowMemory;delete db.rollback;for(const s of db.skills){s.q=0;s.runs=0}});
 patterns.clear();$("discover").checked=$("rememberFlows").checked=false;render();status("Learning reset.");
});
$("voice").onclick=guard(()=>{
 const Rec=globalThis.SpeechRecognition||globalThis.webkitSpeechRecognition;
 if(platform.embedded||!Rec){$("command").focus();return status("Use the microphone on your device keyboard or type.")}
 if(!confirm("Your browser may send audio to its speech service. Listen for one command?"))return;
 const r=new Rec();r.lang="en-US";r.continuous=false;r.interimResults=false;
 reset();listening=r;$("source").textContent="LISTENING";
 r.onresult=e=>{
  if(listening!==r||busy)return;
  listening=null;$("voice").disabled=false;
  mode="voice";$("command").value=e.results[0][0].transcript;$("preview").click();
 };
 r.onerror=()=>{if(listening===r){listening=null;$("voice").disabled=false;$("source").textContent="TEXT";status("Speech unavailable. Use keyboard dictation or type.")}};
 r.onend=()=>{if(listening===r){listening=null;$("source").textContent="TEXT";$("voice").disabled=busy;status("No transcript. Try again or type.")}};
 try{r.start();$("voice").disabled=true;status("Listening…")}catch(e){listening=null;$("source").textContent="TEXT";throw e}
});
async function init(){
 try{db=JSON.parse(localStorage.getItem(store))||F.initial();persist()}catch{status("Local storage unavailable. Use a regular browser profile.")}
 if(location.hostname==="127.0.0.1"){
 try{const r=await fetch("/session",{cache:"no-store"});if(r.ok){const session=await r.json();token=session.token;Object.assign(platform,R.environment(navigator,token,typeof Worker==="function"));platform.ocr=platform.desktop&&session.ocr}}catch{}
 }
 $("predict").checked=true;
 $("discover").checked=$("rememberFlows").checked=!!db.workflowMemory;
 if(db.workflowMemory)patterns.restore(db.workflowMemory);
 $("settingHelp").hidden=!platform.desktop;
 visualTargets.init();
 const commands={report:"Expense report",controls:"Desktop routines",task:"Add task: ",priority:"Priority task: ",done:"Complete task: ",note:"Save note: ",copy:"Copy: ",search:"Search web: ",map:"Map: ",email:"Draft email: ",shortcut:"Run shortcut: ",editor:"Open text editor",files:"Open files",calc:"Open calculator"};
 if(platform.embedded){
  $("voice").textContent="Dictate";
  $("import").hidden=true;$("transferBox").open=true;
 }
 $("badge").textContent=os+(platform.desktop?" · Desktop":" · Portable");
 for(const [a,label] of Object.entries(F.labels)){
 try{F.validate([a],platform);make("action","option",label).value=a;
 const el=make("controls","button",label,()=>{
 if(busy)return;
 if(!$("teach").hidden){$("action").value=a;$("add").click();identify(draft)}
 else example(commands[a]);
 });
 el.dataset.intent=a}catch{}
 }
 const examples=["Expense report","Jot down and prioritize: Book tickets","Map: Kathmandu","Search for sunsets"];
 if(platform.apple)examples.push("Run shortcut: Morning");if(platform.desktop)examples.push("Open files");
 for(const e of examples)make("examples","button",e,()=>example(e));
 render();
 if(db.background&&db.policy?.memory.length)scheduleTraining();
 if(!platform.embedded&&"serviceWorker" in navigator&&location.protocol==="https:")navigator.serviceWorker.register("./sw.js").catch(()=>status("Offline cache unavailable."));
}
$("layout").onclick=guard(()=>{
 const box=$("controls");box.classList.toggle("compact");
 for(const el of Array.from(box.children).reverse())box.append(el);
 if(plan)identify(plan.spec.actions);
 $("report").replaceChildren();status("Layout changed. Preview matches use role and identity.");
});
$("inspect").onclick=guard(()=>{
 $("report").replaceChildren();
 for(const {control:c} of P.scan($("controls")))make("report","div",c.name+" · "+c.role+" · "+c.id+" · "+(!c.visible?"hidden":c.enabled?"ready":"disabled"));
});
$("export").onclick=guard(()=>{
 if(!db.skills.length)throw Error("Teach a routine first.");
 if(platform.embedded){
  $("transfer").value=JSON.stringify(P.pack(db));
  $("transfer").focus();$("transfer").select();return;
 }
 const blob=new Blob([JSON.stringify(P.pack(db),null,2)],{type:"application/json"});
 const url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download="Finch-routines.json";a.click();
 setTimeout(()=>URL.revokeObjectURL(url),30000);
});
let incoming="";
$("import").onclick=()=>{$("incoming").hidden=true;incoming="";$("file").value="";$("file").click()};
$("file").onchange=guard(async()=>{
 const f=$("file").files[0];if(!f)return;
 if(f.size>131072)throw Error("Routine file too large.");
 reviewTransfer(await f.text());
});
$("fromText").onclick=guard(()=>reviewTransfer($("transfer").value));
function reviewTransfer(raw){
 incoming="";$("incoming").hidden=true;
 const items=P.unpack(db,raw,platform);
 if(!items.length)throw Error("These routines are already here.");
 incoming=raw;
 $("summary").textContent=items.map(s=>(db.skills.some(existing=>existing.key===s.key)?"Alternative for existing phrase · ":"")+s.key+" → "+s.steps.map(a=>F.labels[a]).join(" → ")+" ("+s.runs+" ratings, score "+s.q.toFixed(2)+")").join("\n");
 $("incoming").hidden=false;
}
$("cancel").onclick=()=>{incoming="";$("incoming").hidden=true};
$("accept").onclick=guard(()=>{
 const items=P.unpack(db,incoming,platform);
 mutate(()=>db.skills.push(...items));$("cancel").click();render();status(items.length+" routines added. Preview before running.");
});

let activeSnapshot=null;
function clearView(){
 activeSnapshot=null;
 $("screenrows").replaceChildren();$("screentitle").textContent="";
 $("rawscreen").value="";$("snapshotfile").value="";
}
function readView(raw){
 clearView();
 try{
  const {source,controls}=P.snapshot(raw);
 activeSnapshot=source==="iOS"?null:{source,controls};
  $("screentitle").textContent=source+" · "+controls.length+(source==="iOS"?" Finch actions":" controls at capture time");
  for(const c of controls){
   let state="available";
   try{P.resolve(c,controls)}catch{state=c.enabled?"ambiguous":"disabled"}
   make("screenrows","p",c.name+" · "+c.role+" · "+state);
  }
 }catch(e){$("screentitle").textContent="Invalid snapshot. Use a Finch screen export."}
}
$("loadscreen").onclick=()=>{clearView();$("snapshotfile").click()};
$("clearview").onclick=clearView;
$("readscreen").onclick=()=>readView($("rawscreen").value);
$("snapshotfile").onchange=guard(async()=>{
 const f=$("snapshotfile").files[0];if(!f)return;
 if(f.size>524288){$("screentitle").textContent="File too large.";return}
 readView(await f.text());
});

// The native shell can populate a reviewed draft. It cannot request execution.
globalThis.finchDraft=text=>{
 if(busy||typeof text!=="string"||!text.trim()||text.length>4000)return false;
 example(text);$("preview").click();
 return true;
};
