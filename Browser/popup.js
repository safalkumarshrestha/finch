"use strict";
const $=id=>document.getElementById(id);
let tab,doc,scope,activeURL,items=[],draft=[],plans=[],approved=null,running=false,stop=false;
$("myid").value=chrome.runtime.id;
function tell(t){$("msg").textContent=t}
function invalidate(){approved=null;$("review").hidden=true}
function bind(id,fn){
 $(id).onclick=async()=>{if(running&&id!=="stop")return;
  try{await fn()}catch(e){invalidate();tell(e.message+" Check any earlier edits.")}};
}
function put(parent,tag,text){
 const e=document.createElement(tag);e.textContent=text;$(parent).append(e);return e;
}
async function call(mode,goals,index){
 const [current]=await chrome.tabs.query({active:true,currentWindow:true});
 if(!current||current.id!==tab||current.url!==activeURL)throw Error("Selected tab changed.");
 if(running&&stop)throw Error("Stopped.");
 const target=doc?{tabId:tab,documentIds:[doc]}:{tabId:tab};
 const [response]=await chrome.scripting.executeScript({target,func:finchPage,args:[{mode,scope:scope||"",goals:goals||[],index:index||0}]});
 if(!response?.result||!response.documentId||doc&&doc!==response.documentId)throw Error("Page no longer available.");
 if(response.result.error)throw Error(response.result.error);
 doc=response.documentId;
 return response.result;
}
function showSaved(){
 $("saved").replaceChildren();
 for(const p of plans.filter(p=>p.scope===scope))put("saved","option",p.name);
}
function render(){
 invalidate();$("list").replaceChildren();
 for(const g of draft)put("list","li",g.label+" → "+(g.kind==="search"?"text supplied at run time":String(g.goal)));
 $("query").hidden=!draft.some(g=>g.kind==="search");
}
function options(){
 $("value").replaceChildren();
 const f=items[$("field").selectedIndex];if(!f)return;
 for(const t of f.kind==="select"?f.choices:f.kind==="search"?["Use search text"]:["On","Off"])put("value","option",t);
}
$("field").onchange=options;
$("query").oninput=invalidate;
bind("scan",async()=>{
 invalidate();$("panel").hidden=true;doc=null;scope=null;
 const [current]=await chrome.tabs.query({active:true,currentWindow:true});tab=current.id;activeURL=current.url;
 const res=await call("scan");scope=res.scope;items=res.items;draft=[];
 $("request").value="";$("site").textContent=scope;$("query").value="";$("title").value="";
 $("field").replaceChildren();
 for(const f of items)put("field","option",f.label+" · "+f.kind);
 plans=(await chrome.storage.local.get("plans")).plans||[];showSaved();options();render();$("panel").hidden=false;
 tell(items.length+" unique supported fields. Select edits or load a routine.");
});
bind("add",()=>{
 const f=items[$("field").selectedIndex];
 if(!f||draft.length>=8||draft.some(g=>g.label===f.label&&g.kind===f.kind))throw Error("Pick another available control. Maximum eight.");
 const g={id:f.id,label:f.label,kind:f.kind};
 if(f.kind!=="search")g.goal=f.kind==="checkbox"?$("value").selectedIndex===0:$("value").value;
 draft.push(g);render();
});
bind("pop",()=>{draft.pop();render()});
bind("reset",()=>{draft=[];$("title").value=$("query").value="";render()});
function selected(){return plans.find(p=>p.scope===scope&&p.name===$("saved").value)}
bind("load",()=>{
 const p=selected();if(!p)throw Error("Choose a saved routine.");
 draft=structuredClone(p.draft);$("title").value=p.name;$("query").value="";render();
});
async function save(next){
 const existing=(await chrome.storage.local.get("plans")).plans||[];
 if(JSON.stringify(existing)!==JSON.stringify(plans))throw Error("Routines changed. Scan again.");
 await chrome.storage.local.set({plans:next});plans=next;showSaved();
}
bind("remove",async()=>{
 const p=selected();if(p&&confirm("Remove "+p.name+"?"))await save(plans.filter(o=>o!==p));
});
bind("save",async()=>{
 const name=$("title").value.trim();
 if(!name||!draft.length||plans.some(p=>p.scope===scope&&normalized(p.name)===normalized(name)))throw Error("Use a new name and add edits first.");
 await save([...plans,{name,scope,draft:structuredClone(draft)}]);$("saved").value=name;tell("Routine saved for this page.");
});
async function review(){
 invalidate();
 const goals=draft.map(g=>g.kind==="search"?{...g,goal:$("query").value}:{...g});
 const res=await call("preview",goals);
 if(JSON.stringify(goals)!==JSON.stringify(draft.map(g=>g.kind==="search"?{...g,goal:$("query").value}:{...g})))throw Error("Draft changed.");
 $("plan").replaceChildren();
 goals.forEach((g,i)=>{g.before=res.before[i];put("plan","li",g.label+" · "+(g.kind==="search"?"Search":g.before)+" → "+g.goal)});
 approved=goals;$("review").hidden=false;tell("Check all values on "+scope+" before applying.");
}
bind("preview",review);
$("request").oninput=invalidate;
function normalized(t){return t.trim().toLowerCase().replace(/\s+/g," ")}
async function route(text){
 invalidate();
 const t=text.trim(),matches=[];
 for(const p of plans.filter(p=>p.scope===scope)){
  const name=normalized(p.name);
  if(name===normalized(t)){matches.push([p,""]);continue}
  const split=/\s*:\s*|\s+with\s+/ig;
  for(const m of t.matchAll(split)){
   if(normalized(t.slice(0,m.index))===name)matches.push([p,t.slice(m.index+m[0].length).trim()]);
  }
 }
 if(matches.length!==1)throw Error(matches.length?"Ambiguous name. Choose the routine manually.":"No matching routine on this page.");
 const [p,query]=matches[0];
 const needs=p.draft.some(g=>g.kind==="search");
 if(needs&&!query)throw Error("Provide a search term after the routine name.");
 if(!needs&&query)throw Error("This routine does not accept search text.");
 if(query.length>180)throw Error("Search text is limited to 180 characters.");
 draft=structuredClone(p.draft);$("saved").value=p.name;$("title").value=p.name;
 $("query").value=query;render();await review();
 $("review").scrollIntoView?.({block:"nearest"});
}
bind("resolve",()=>route($("request").value));
bind("take",async()=>{
 invalidate();
 const result=await chrome.runtime.sendMessage({kind:"take"});
 if(!result?.ok)throw Error("No pending command. Send one from desktop Finch.");
 $("request").value=result.command;
 await route(result.command);
});
bind("stop",()=>{stop=true});
bind("run",async()=>{
 const goals=approved;if(!goals)return;
 running=true;stop=false;$("stop").hidden=false;$("run").disabled=$("query").disabled=true;
 try{
  let changed=0;
  for(let i=0;i<goals.length;i++){
   if(stop)throw Error("Stopped.");
   tell("Checking "+goals[i].label);
   const r=await call("apply",goals,i);
   changed+=Number(r.changed);
   await new Promise(resolve=>setTimeout(resolve,450));
   if(stop)throw Error("Stopped.");
   await call("verify",goals,i+1);
  }
  tell(changed+" changed · "+goals.length+" verified in the page. Check any server-side outcome.");
 }finally{running=false;$("stop").hidden=true;$("run").disabled=$("query").disabled=false;invalidate()}
});
