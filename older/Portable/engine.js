(function(root){
"use strict";
const policy=typeof module!=="undefined"?require("./policy.js"):root.FinchPolicy;
const labels={report:"Expense report",controls:"Desktop routines",task:"Add task",priority:"Prioritize task",done:"Complete task",note:"Save note",copy:"Copy text",search:"Search the web",map:"Find on map",email:"Draft email",shortcut:"Run Apple shortcut",files:"Open files",editor:"Open text editor",calc:"Open calculator"};
const external=["report","map","email","search","shortcut","editor","files","calc","controls"];
const native=["report","controls","editor","files","calc"];
const presets={report:["expense report","open expense report","analyze expenses","analyze last month's expenses","analyse last month’s expenses"],controls:["desktop routines","open desktop routines"],task:["add task","create task"],priority:["priority task","prioritize task","prioritize"],done:["complete task","finish task"],note:["take a note","save note","remember"],copy:["copy","copy text"],search:["search","search for","search web"],map:["map","find on map","directions to"],email:["draft email","email"],shortcut:["run shortcut"],files:["open files","file manager"],editor:["open text editor","open notepad"],calc:["open calculator"]};
const norm=t=>t.trim().toLowerCase().replace(/\s+/g," ").replace(/[.!?]+$/,"");
const initial=()=>({version:1,skills:[],feedback:[],notes:[]});
function validate(steps,platform){
 if(!Array.isArray(steps)||!steps.length||steps.length>4||new Set(steps).size!==steps.length)throw Error("Choose one to four distinct actions.");
 if(steps.includes("done")&&(steps.includes("task")||steps.includes("priority")))throw Error("Complete an existing task in a separate command.");
 if(steps.includes("priority")&&steps.indexOf("task")>steps.indexOf("priority"))throw Error("Add the task before prioritizing it.");
 for(const [i,a] of steps.entries()){
  if(!Object.hasOwn(labels,a))throw Error("Unknown action.");
  if(a==="copy"&&platform.copy===false)throw Error("Clipboard is unavailable in this browser.");
  if(native.includes(a)&&!platform.desktop)throw Error("Use the desktop launcher for this action.");
  if(a==="shortcut"&&!platform.apple)throw Error("Apple Shortcuts requires an Apple device.");
  if(external.includes(a)&&i!==steps.length-1)throw Error("Place one external action at the end.");
 }
}
function teach(db,phrase,steps,platform){
 validate(steps,platform);
 const key=norm(phrase);
 if(!key||key.length>64||key.includes(":"))throw Error("Name your routine with up to 64 characters, without a colon.");
 if(db.skills.some(s=>s.key===key&&s.steps.join()==steps.join()))throw Error("Already taught.");
 db.skills.push({key,steps:[...steps],q:0,runs:0});
}
function parse(db,input,mode="text",platform=null){
 const t=input.trim(), j=t.indexOf(":");
 if(!t||t.length>4000)throw Error("Enter a command of up to 4,000 characters.");
 const rules=db.skills.map(s=>[s.key,s.steps,s]).concat(Object.entries(presets).flatMap(([a,keys])=>keys.map(k=>[k,[a],null])));
 const named=rules.filter(([k])=>k===norm(j<0?t:t.slice(0,j)));
 const matches=named.length?named:rules.filter(([k])=>t.toLowerCase().startsWith(k+" "));
 matches.sort((a,b)=>b[0].length-a[0].length||Number(!!b[2])-Number(!!a[2])||(b[2]?.q||0)-(a[2]?.q||0));
 if(!matches.length)throw Error("Unknown command. Use Teach to define it.");
 const [key,baseSteps,baseSkill]=matches[0];
 const payload=(named.length?(j<0?"":t.slice(j+1)):t.slice(key.length)).trim();
 let choices=[];
 if(baseSkill){
  let options=db.skills.filter(s=>s.key===key);
  const compatible=options.filter(s=>s.steps.some(a=>!native.includes(a))===!!payload);
  if(compatible.length)options=compatible;
  if(platform)options=options.filter(s=>{try{validate(s.steps,platform);return true}catch{return false}});
  if(!options.length)throw Error("No compatible version on this device.");
  choices=policy.rank(db.policy,options,mode);
 }
 const skill=choices[0]?.skill||null,steps=skill?.steps||baseSteps;
 if(steps.some(a=>!native.includes(a))&&!payload)throw Error("Add text after the command, for example “save note: Call Sam”.");
 if(steps.every(a=>native.includes(a))&&payload)throw Error("This launcher takes no extra text.");
 return {key,steps,skill,payload,choices,mode};
}
function rate(plan,reward,db){
 if(db)return policy.train(db,plan.skill,plan.mode,reward);
 if(!plan.skill||![1,-1].includes(reward))throw Error("Rate a taught routine.");
 const s=plan.skill;
 s.q+=0.4*(reward-s.q);s.runs++;
}
function link(action,p,platform){
 const q=encodeURIComponent(p);
 if(action==="search")return "https://www.google.com/search?q="+q;
 if(action==="email")return "mailto:?body="+q;
 if(action==="map")return platform.android?"intent:0,0?q="+q+"#Intent;scheme=geo;end":platform.apple?"https://maps.apple.com/?q="+q:"https://www.google.com/maps/search/?api=1&query="+q;
 if(action==="shortcut"&&platform.apple)return "shortcuts://run-shortcut?name="+q;
 throw Error("Unsupported handoff.");
}
const api={labels,native,external,norm,initial,teach,parse,validate,rate,link};
if(typeof module!=="undefined")module.exports=api;else root.Finch=api;
})(globalThis);
