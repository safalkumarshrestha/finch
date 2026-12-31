// A preview fixes the permitted effects. Re-observation may skip a satisfied
// goal, but cannot substitute another action or expand the preview.
(function(root){
"use strict";
const F=typeof module!=="undefined"?require("./engine.js"):root.Finch;
const local=["note","task","priority","done"];
function task(state,text){
 const hits=(state.tasks||[]).filter(t=>t.text===text);
 if(hits.length>1)throw Error("Multiple tasks match. Resolve duplicates before running.");
 return hits[0];
}
function satisfied(state,a,text){
 if(a==="note")return false; // explicit note commands always append
 const t=task(state,text);
 if(t?.done&&a!=="done")throw Error("This task is already completed. Reopen it first.");
 return !!t&&(a==="task"||!!t[a]);
}
function apply(state,a,text){
 if(!local.includes(a)||!text)throw Error("Invalid local action.");
 if(satisfied(state,a,text))return;
 if(a==="note"){state.notes.unshift(text);return}
 if(a==="task"){(state.tasks??=[]).unshift({text,done:false,priority:false});return}
 const t=task(state,text);
 if(!t)throw Error("Task missing. Preview again.");
 t[a]=true;
}
function snapshot(db){
 return {notes:[...db.notes],tasks:(db.tasks||[]).map(t=>({...t}))};
}
function confirmed(state,a,text,before){
 if(a==="note")return state.notes.length===before.notes.length+1&&state.notes[0]===text;
 const t=task(state,text);
 if(!t)return false;
 if(a==="task")return !t.done&&state.tasks.length===before.tasks.length+1;
 return t[a]===true;
}
function compile(plan,db,platform){
 F.validate(plan.steps,platform);
 const state=snapshot(db),actions=[];
 for(const a of plan.steps){
  if(a==="priority"&&!task(state,plan.payload)){
   actions.push("task");apply(state,"task",plan.payload);
  }
  actions.push(a);
  if(local.includes(a))apply(state,a,plan.payload);
 }
 if(actions.length>5)throw Error("Plan exceeds five steps.");
 return {actions,text:plan.payload,baseline:JSON.stringify(snapshot(db))};
}
async function execute(spec,io){
 const log=[],text=spec.text;
 let expected=spec.baseline,verified=0,external=false,attempted=false;
 function check(){
  if(io.stopped())throw Error("Stopped by user.");
  if(JSON.stringify(snapshot(io.read()))!==expected)throw Error("Saved state changed. Refresh and preview again.");
 }
 function emit(a,state){log.push({action:a,state});io.report(a,state)}
 try{
  if(!spec.actions.length||spec.actions.length>5)throw Error("Invalid plan length.");
  const canRetry=spec.actions.every(a=>local.includes(a));
  // A temporary missing control is safe to rescan before any dispatch.
  function observe(actions){
   try{io.observe(actions)}
   catch(e){
    if(!canRetry||!e.message.startsWith("Missing control"))throw e;
    io.report(actions[0],"Waiting for control");
    return io.pause().then(()=>{check();io.observe(actions)});
   }
  }
  const initial=observe(spec.actions);if(initial)await initial;
  for(const [i,a] of spec.actions.entries()){
   if(i)await io.pause();
   check();
   const waiting=observe([a]);if(waiting)await waiting;
   check();
   if(!local.includes(a)){
    attempted=true;external=true;
    const handoff=await io.dispatch(a,text);
    if(handoff){emit(a,"Awaiting handoff");return {kind:"handoff",log,verified}}
    emit(a,"Requested · check result");
    continue;
   }
   const before=snapshot(io.read()),state=snapshot(before);
   if(satisfied(state,a,text)){emit(a,"Already satisfied");continue}
   apply(state,a,text);
   const target=JSON.stringify(state);
   attempted=true;
   io.write(a,text);
   let after=snapshot(io.read());
   // Retry a no-effect task write once. Never repeat an append or handoff.
   if(canRetry&&a!=="note"&&JSON.stringify(after)===expected){
    io.report(a,"Unchanged · retrying once");
    await io.pause();check();io.observe([a]);check();
    io.write(a,text);after=snapshot(io.read());
   }
   expected=target;
   if(!confirmed(after,a,text,before)||JSON.stringify(after)!==expected)throw Error("Write could not be verified. Check Tasks & notes.");
   verified++;emit(a,"Verified");
  }
  check();
  return {kind:external?"manual":verified?"verified":"unchanged",log,verified};
 }catch(error){return {kind:"stopped",message:error.message,attempted,log,verified}}
}
const api={compile,execute,apply,snapshot,local};
if(typeof module!=="undefined")module.exports=api;else root.FinchLoop=api;
})(globalThis);
