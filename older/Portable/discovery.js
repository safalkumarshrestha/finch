(function(root){
"use strict";
const F=typeof module!=="undefined"?require("./engine"):root.Finch;
const L=typeof module!=="undefined"?require("./loop"):root.FinchLoop;
const phrases={
 note:["jot down","jot this down","make a note","take a note","note down","save a note","save note","remember","note","write down"],
 task:["put on my list","add to my list","add a task","create a task","add task","create task","make a task","add a to do","add a todo"],
 priority:["flag as urgent","make it urgent","mark as urgent","mark it urgent","prioritize","prioritize it","prioritise","prioritise it","make a priority task","add an urgent task","priority task","add a high priority task"],
 done:["mark as done","mark it done","mark done","mark complete","complete task","finish task","check off","finish the task","complete the task"]
};
const rules=Object.entries(phrases).flatMap(([a,names])=>names.map(k=>[k,a])).sort((a,b)=>b[0].length-a[0].length);
function grammar(input){
 const t=input.trim().replace(/^(?:(?:can|could|would) you\s+)?(?:please[, ]+)?/i,"");
 const j=t.indexOf(":");
 let head=j<0?t:t.slice(0,j),payload=j<0?"":t.slice(j+1).trim();
 const goals=[];
 for(let n=0;n<4;n++){
  const pair=rules.find(([k])=>head.toLowerCase()===k||head.toLowerCase().startsWith(k+" "));
  if(!pair)return null;
  const [k,a]=pair;goals.push(a);
  head=head.slice(k.length).trim();
  const next=head.match(/^(?:and then|and|then)\s+/i);
  if(next){head=head.slice(next[0].length);continue}
  if(j<0)payload=head;
  else if(head)return null;
  if(!payload)return null;
  F.validate(goals,{});
  return {goals,payload};
 }
 return null;
}
// Search copies only. No loop executor, output device, network or policy writes.
function explore(db,text,goals){
 F.validate(goals,{});
 if(!text||!goals.every(a=>L.local.includes(a)))throw Error("Simulation supports local tasks and notes only.");
 const matches=(db.tasks||[]).filter(t=>t.text===text);
 if(matches.length>1)throw Error("Resolve duplicate tasks first.");
 if(goals.includes("done")&&!matches.length)throw Error("Cannot complete a missing task.");
 if(matches[0]?.done&&goals.some(a=>a==="task"||a==="priority"))throw Error("Task already completed. Reopen it first.");
 const queue=[{state:{tasks:matches.map(t=>({...t})),notes:[]},steps:[]}];
 const seen=new Set();
 let tested=0;
 const allowed=[...goals];
 if(goals.includes("priority")&&!allowed.includes("task"))allowed.push("task");
 while(queue.length){
  const {state,steps}=queue.shift(),key=JSON.stringify(state);
  if(seen.has(key))continue;
  seen.add(key);tested++;
  const t=state.tasks[0];
  if(goals.every(a=>a==="note"?state.notes.length===1:a==="task"?!!t:!!t?.[a]))return {steps,tested};
  for(const a of allowed){
   if(steps.includes(a))continue;
   const copy=L.snapshot(state);
   try{L.apply(copy,a,text)}catch{continue}
   queue.push({state:copy,steps:[...steps,a]});
  }
 }
 throw Error("No supported plan found.");
}
// Resolve whole clause names only. Never interpret payload text as instructions.
function compose(db,input,mode,platform){
 const body=input.trim().replace(/^plan\s+/i,"");
 const sep=body.match(/:/)||body.match(/\s+for\s+/i);
 if(!sep)throw Error("Use Plan followed by routines separated by then, and add text after a colon.");
 const payload=body.slice(sep.index+sep[0].length).trim();
 const names=body.slice(0,sep.index).split(/\s+(?:and\s+)?then\s+/i).map(F.norm);
 if(!payload||names.length<2||names.length>4)throw Error("Use two to four routines and one shared text.");
 const parts=[],steps=[];
 for(const key of names){
  const taught=db.skills.some(s=>s.key===key);
  const builtin=rules.find(([name])=>name===key);
  if(!taught&&!builtin)throw Error("Unknown plan step “"+key+"”. Use an exact local routine name.");
  const actions=taught?F.parse(db,key+": "+payload,mode,platform).steps:[builtin[1]];
  if(!actions.every(a=>L.local.includes(a)))throw Error("Plans can combine local tasks and notes only.");
  const added=[];
  for(const a of actions){
   if(steps.includes(a)){
    if(a==="note")throw Error("Two routines would save the same note. Choose one.");
    continue;
   }
   if(a==="task"&&steps.includes("priority"))continue;
   steps.push(a);added.push(a);
  }
  parts.push({key,actions:added});
 }
 F.validate(steps,platform);
 const plan={steps,payload,parts,mode,choices:[],skill:null};
 // Simulate dependencies in order on a private snapshot.
 L.compile(plan,db,platform);
 return plan;
}
function parse(db,input,mode,platform){
 if(input.trim().length>4000)throw Error("Use at most 4000 characters.");
 const matchesSkill=t=>db.skills.some(s=>s.key===F.norm(t.split(":")[0])||!t.includes(":")&&t.trim().toLowerCase().startsWith(s.key+" "));
 const taught=matchesSkill(input);
 if(!taught&&/^plan\s+/i.test(input.trim()))return compose(db,input,mode,platform);
 const bare=input.trim().replace(/^(?:(?:can|could|would) you\s+)?(?:please[, ]+)?/i,"");
 if(!taught&&matchesSkill(bare))return F.parse(db,bare,mode,platform);
 if(!taught){
  const match=grammar(input);
  if(match){
   const {payload,goals}=match,trial=explore(db,payload,goals);
   return {payload,steps:trial.steps.length?trial.steps:goals,mode,goals,trial,choices:[],skill:null};
  }
 }
 return F.parse(db,input,mode,platform);
}
function near(db,input){
 const i=input.indexOf(":");
 if(i<0)return [];
 const term=F.norm(input.slice(0,i));
 if(term.length<5||term.length>65)return [];
 function close(k){
  if(k===term||Math.abs(k.length-term.length)>1)return false;
  let j=0;while(k[j]===term[j])j++;
  if(k.length!==term.length)return k.length>term.length?k.slice(j+1)===term.slice(j):term.slice(j+1)===k.slice(j);
  return k.slice(j+1)===term.slice(j+1)||(k[j]===term[j+1]&&k[j+1]===term[j]&&k.slice(j+2)===term.slice(j+2));
 }
 return [...new Set(db.skills.map(s=>s.key).filter(close))].slice(0,4);
}
// Only a complete local trace can teach a new sequence.
function observed(p,result){
 if(p.resumed||p.visual||result.kind!=="verified"||!p.spec.text||
    result.log.length!==p.spec.actions.length)return null;
 const steps=[];
 for(const [i,row] of result.log.entries()){
  if(row.action!==p.spec.actions[i]||!L.local.includes(row.action))return null;
  if(row.state==="Verified")steps.push(row.action);
  else if(row.state!=="Already satisfied")return null;
 }
 return steps.length&&steps.length===result.verified?steps:null;
}
function workflow(steps){
 F.validate(steps,{});
 // Prioritize creates a missing task. Compact only adjacent prerequisites.
 return steps.filter((a,i)=>a!=="task"||steps[i+1]!=="priority");
}
function demonstration(){
 let text=null,steps=[],active=false,message="";
 function clear(reason=""){text=null;steps=[];active=false;message=reason}
 function observe(p,result){
  if(!active)return;
  const next=observed(p,result);
  if(!next||next.length!==p.spec.actions.length)return clear("Demonstration ended. Use only verified local changes.");
  if(text!==null&&text!==p.spec.text)return clear("Demonstration ended. All steps must use the same text.");
  try{steps=workflow([...steps,...next]);text=p.spec.text}
  catch{return clear("Demonstration ended. These steps cannot form one routine.")}
 }
 return {start(){clear();active=true},clear,observe,
  state(){return {active,message,steps:[...steps]}},
  finish(){
   if(!active||!steps.length)throw Error("Run a local command first.");
   const result=[...steps];clear();return result;
  }};
}
const E=typeof module!=="undefined"?require("./experience"):root.FinchExperience;
const G=typeof module!=="undefined"?require("./graph"):root.FinchGraph;
function tracker(){
 let previous=null,events=[],session=1;
 const hidden=new Set();
 function valid(key){
  if(typeof key!=="string")return false;
  const steps=key.split(",");
  if(steps.length<2||!steps.every(a=>L.local.includes(a)))return false;
  try{return workflow(steps).join()===key}catch{return false}
 }
 function observe(p,result){
  const steps=observed(p,result);
  if(!steps){previous=null;return false}
  const combined=previous&&p.spec.text===previous.text?[...previous.steps,...steps]:steps;
  let compact;
  try{
   compact=workflow(combined);
   // Extending a sequence replaces its partial observation, avoiding two votes for one run.
   if(combined!==steps&&previous.steps.length>=2)events.pop();
  }catch{compact=workflow(steps)}
  previous={text:p.spec.text,steps:compact};
  if(compact.length<2)return false;
  events.push({key:compact.join(),session});
  if(events.length>64)events.shift();
  return true;
 }
 function clear(){events=[];session=1;hidden.clear();previous=null}
 function snapshot(){
  return E.pack(events,hidden);
 }
 function restore(data){
  clear();
  if(!Array.isArray(data?.hidden)||![1,2].includes(data.version))return;
  for(const e of E.unpack(data)){
   if(valid(e?.key)&&Number.isSafeInteger(e.session)&&e.session>0&&e.session<Number.MAX_SAFE_INTEGER){
    events.push({key:e.key,session:e.session});session=Math.max(session,e.session+1);
   }
  }
  for(const key of data.hidden)if(valid(key))hidden.add(key);
 }
 function ranked(db){
  const groups=new Map();
  // Halve the influence of an observation every 16 newer combinations.
  for(let i=events.length-1;i>=0;i--){
   const {key,session}=events[i];
   if(hidden.has(key))continue;
   if(!groups.has(key))groups.set(key,{steps:key.split(","),count:0,score:0,sessions:new Set()});
   const g=groups.get(key);
   g.count++;g.score+=2**((i+1-events.length)/16);g.sessions.add(session);
  }
  const saved=new Set(db.skills.filter(s=>s.steps.every(a=>L.local.includes(a))).map(s=>workflow(s.steps).join()));
  const weight=g=>g.score*(1+.15*Math.min(3,g.sessions.size-1));
  return [...groups.values()].filter(g=>g.count>=2&&!saved.has(g.steps.join()))
   .sort((a,b)=>weight(b)-weight(a)).slice(0,3);
 }
 // Score continuations among observed combinations, not all commands.
 function predict(db,p,result){
  const verified=observed(p,result);
  if(!verified||p.predicted||verified.length!==p.spec.actions.length)return null;
  const prefix=workflow(verified),votes=new Map();
  let mass=0,total=0;
  for(const [i,{key}] of events.entries()){
   const seq=key.split(",");
   if(hidden.has(key)||seq.length<=prefix.length||!prefix.every((a,j)=>seq[j]===a))continue;
   const action=seq[prefix.length],weight=2**((i+1-events.length)/16);
   const v=votes.get(action)||{action,count:0,weight:0};
   v.count++;v.weight+=weight;votes.set(action,v);mass+=weight;total++;
  }
  const best=[...votes.values()].sort((a,b)=>b.weight-a.weight)[0];
  if(!best||best.count<2||best.weight<1)return null;
  const confidence=best.weight/(mass+1);
  if(confidence<.6)return null;
  const text=p.spec.text,action=best.action;
  const tasks=(db.tasks||[]).filter(t=>t.text===text);
  if(action==="note"&&db.notes.includes(text))return null;
  if(action!=="note"&&(tasks.length>1||tasks[0]?.done))return null;
  if(action==="task"&&tasks.length||action==="priority"&&tasks[0]?.priority||action==="done"&&!tasks.length)return null;
  const next={mode:p.mode,steps:[action],payload:text,choices:[],skill:null,predicted:true};
  next.spec=L.compile(next,db,{});
  return {next,confidence,count:best.count,total};
 }
 function insight(){
  const visible=events.filter(e=>!hidden.has(e.key));
  if(!events.length||hidden.has(events.at(-1).key))return null;
  return E.analyze(visible);
 }
 return {graph:db=>G.build(db.skills,events,hidden),insight,predict,observe,clear,snapshot,restore,interrupt(){previous=null},
  dismiss(steps){if(valid(steps.join()))hidden.add(steps.join())},
  unhide(){hidden.clear()},
  suggestions(db){return ranked(db).map(({steps,count})=>({steps,count}))},
  summary(){return {total:events.length,sessions:new Set(events.map(e=>e.session)).size,hidden:hidden.size}}
 };
}
function recover(spec,result,db){
 if(result.kind!=="stopped"||!result.verified||!spec.actions.every(a=>L.local.includes(a)))return null;
 const expected=JSON.parse(spec.baseline);
 for(const [i,e] of result.log.entries()){
  if(e.action!==spec.actions[i])return null;
  if(e.state==="Verified")L.apply(expected,e.action,spec.text);
 }
 const rest=spec.actions.slice(result.log.length);
 if(!rest.length||JSON.stringify(expected)!==JSON.stringify(L.snapshot(db)))return null;
 return {actions:rest,text:spec.text,baseline:JSON.stringify(expected)};
}
// Compile the entire queue against simulated effects before accepting a run.
function batch(db,input,mode,platform){
 if(input.length>4000||!/^batch\s+/i.test(input.trim()))throw Error("Use Batch and up to 4,000 characters.");
 const lines=input.trim().replace(/^batch\s+/i,"").split(/\s+next command\s+|\s*\|\s*/i);
 if(lines.length<2||lines.length>6||lines.some(s=>!s.trim()))throw Error("Separate two to six commands with | or say next command.");
 const state={...db,...L.snapshot(db)},jobs=[];
 let count=0;
 for(const [i,line] of lines.entries()){
  try{
   if(/^(batch|visual|browser)\s/i.test(line))throw Error("Use local task and note commands only.");
   const p=parse(state,line,mode,platform);
   if(!p.steps.every(a=>L.local.includes(a)))throw Error("External actions cannot run in a batch.");
   const spec=L.compile(p,state,platform);
   count+=spec.actions.length;
   if(count>12)throw Error("Batch exceeds twelve actions.");
   for(const a of spec.actions)L.apply(state,a,spec.text);
   jobs.push({spec,mode,skill:p.skill});
  }catch(e){throw Error("Command "+(i+1)+" · "+e.message)}
 }
 return jobs;
}
async function runBatch(jobs,io){
 const total=jobs.reduce((n,j)=>n+j.spec.actions.length,0);
 if(!jobs.length||jobs.length>6||total>12||jobs.some(j=>!j.spec.actions.length||!j.spec.actions.every(a=>L.local.includes(a))))
  throw Error("Invalid local batch.");
 const outcomes=[];
 let verified=0,finished=0;
 for(const [i,job] of jobs.entries()){
  if(i)await io.pause();
  const start=Date.now();
  const result=await L.execute(job.spec,{...io,report:(a,state)=>{
   if(state==="Verified"||state==="Already satisfied")finished++;
   io.report(a,state,i+1,finished,total);
  }});
  outcomes.push({job,result,ms:Date.now()-start});
  verified+=result.verified;
  if(result.kind!=="stopped")continue;
  // Reconstruct the verified prefix. Never offer a retry after an ambiguous write.
  let remaining=[];
  try{
   const expected=JSON.parse(job.spec.baseline);
   for(const row of result.log)if(row.state==="Verified")L.apply(expected,row.action,job.spec.text);
   const baseline=JSON.stringify(expected);
   if(baseline===JSON.stringify(L.snapshot(io.read()))){
    const actions=job.spec.actions.slice(result.log.length);
    remaining=jobs.slice(i+1);
    if(actions.length)remaining.unshift({...job,skill:null,spec:{...job.spec,actions,baseline}});
   }
  }catch{ /* storage changed or inaccessible */ }
  return {outcomes,verified,remaining,message:result.message};
 }
 return {outcomes,verified,remaining:[],message:null};
}
// Finite-horizon option planning. Each edge consumes one or more remaining
// effects. All transitions use copied local state and have no device ports.
function optimize(db,input,mode){
 const parsed=grammar(input.trim().replace(/^optimize\s+/i,""));
 if(!parsed)throw Error("Try Optimize save note and prioritize: Book tickets");
 const {goals,payload}=parsed,trial=explore(db,payload,goals);
 if(!trial.steps.length)throw Error("Goal already satisfied.");
 const P=typeof module!=="undefined"?require("./policy"):root.FinchPolicy;
 const groups=new Map();
 for(const s of db.skills){
  if(!groups.has(s.key))groups.set(s.key,[]);
  groups.get(s.key).push(s);
 }
 const options=trial.steps.map(a=>({steps:[a],key:null,score:0}));
 for(const group of groups.values()){
  const {skill,score}=P.rank(db.policy,group,mode)[0];
  if(skill.steps.every(a=>L.local.includes(a)&&trial.steps.includes(a)))
   options.push({steps:skill.steps,key:skill.key,score});
 }
 const memo=new Map();
 let edges=0;
 function solve(state,left){
  if(!left.length)return {value:1,path:[]};
  const id=left.join();
  if(memo.has(id))return memo.get(id);
  let best=null;
  for(const opt of options){
   if(!opt.steps.every(a=>left.includes(a)))continue;
   const copy=L.snapshot(state);
   let actions;
   try{
    actions=L.compile({steps:opt.steps,payload},copy,{}).actions;
    if(!actions.every(a=>left.includes(a)))continue;
    for(const a of actions)L.apply(copy,a,payload);
   }catch{continue}
   edges++;
   const future=solve(copy,left.filter(a=>!actions.includes(a)));
   if(!future)continue;
   const token=JSON.stringify([mode,id,opt.key,opt.steps]);
   const learned=db.policy?.returns?.find(r=>r.token===token)?.value||0;
   const value=.94**actions.length*future.value-.08+.24*learned+
    (opt.key?.length ? .025+.04*opt.score : 0);
   if(!best||value>best.value+1e-9)best={value,path:[{token,key:opt.key,actions,learned},...future.path]};
  }
  memo.set(id,best);return best;
 }
 const start={notes:[],tasks:(db.tasks||[]).filter(t=>t.text===payload).map(t=>({...t}))};
 const best=solve(start,trial.steps);
 if(!best)throw Error("No eligible local plan.");
 return {mode,payload,steps:best.path.flatMap(o=>o.actions),skill:null,choices:[],
  optimization:{path:best.path,edges,states:memo.size}};
}
const api={optimize,demonstration,batch,runBatch,parse,explore,near,tracker,recover};
if(typeof module!=="undefined")module.exports=api;else root.FinchDiscovery=api;
})(globalThis);
