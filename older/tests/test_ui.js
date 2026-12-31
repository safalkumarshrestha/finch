// Minimal DOM harness. Does not emulate rendering, OS apps or permissions.
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const html=fs.readFileSync("Portable/index.html","utf8");
class Element{
 constructor(tag="div"){this.tagName=tag.toUpperCase();this.dataset={};this.children=[];this.value="";this.classList={toggle(){}}}
 append(el){this.children=this.children.filter(x=>x!==el);this.children.push(el)}
 querySelectorAll(){return this.children}
 matches(){return false}
 closest(){return null}
 getClientRects(){return [1]}
 setAttribute(k,v){this[k]=v}
 getAttribute(){return null}
 replaceChildren(){this.children=[]}
 removeAttribute(k){delete this[k]}
 focus(){}
 click(){return this.onclick()}
}
async function check(userAgent,desktop){
 const elements=Object.fromEntries([...html.matchAll(/id="(\w+)"/g)].map(m=>[m[1],new Element()]));
 for(const [id,el] of Object.entries(elements))el.id=id;
 const tabs=["run","teach","notes","manage"].map(page=>Object.assign(new Element(),{dataset:{page}}));
 const document={getElementById:id=>elements[id],createElement:tag=>new Element(tag),querySelectorAll:()=>tabs};
 let store=null;
 let transcript="finish it",recognizer;
 class Speech {
  start(){recognizer=this}
  abort(){this.onend()}
 }
 let latest;
 class Worker {
  constructor(){latest=this}
  postMessage(data){this.data=structuredClone(data)}
  terminate(){this.done=true}
  complete(){const result=require("../Portable/policy").refine(this.data);this.onmessage({data:{result,ms:4}})}
 }
 const requests=[];
 const chrome={runtime:{sendMessage:(id,m,respond)=>{requests.push(m);respond({ok:true,channel:m.channel})}}};
 const context=vm.createContext({chrome,Worker,confirm:()=>true,SpeechRecognition:Speech,URL,setTimeout:fn=>setImmediate(fn),document,getComputedStyle:()=>({visibility:"visible",opacity:"1"}),navigator:{userAgent},location:{origin:"http://127.0.0.1:8765",hostname:desktop?"127.0.0.1":"phone",protocol:"http:"},
  fetch:async()=>({ok:true,json:async()=>({token:String(Math.random())})}),
  localStorage:{getItem:()=>store,setItem:(_,v)=>store=v}});
 for(const file of ["policy","engine","perception","vision","loop","experience","graph","discovery","runtime","semantic","intent","agent","app","bridge","viewer","ledger","dashboard"])vm.runInContext(fs.readFileSync("Portable/"+file+".js","utf8"),context);
 await new Promise(r=>setImmediate(r));
 const e=elements;
 assert.equal(e.action.children.some(o=>o.value==="files"),desktop);
 tabs[1].click();e.name.value="trip idea";
 for(const action of ["note","map"]){e.action.value=action;await e.add.click()}
 await e.save.click();e.command.value="trip idea Kathmandu";
 await e.preview.click();await e.layout.click();await e.inspect.click();
 assert.ok(e.report.children.length>=5);
 await e.start.click();
 assert.equal(JSON.parse(store).notes[0],"Kathmandu");
 assert.ok(e.handoff.href.startsWith(userAgent==="Android"?"intent:":/Mac|iPhone/.test(userAgent)?"https://maps.apple":"https://www.google"));
 await e.handoff.click();await e.yes.click();
 assert.equal(JSON.parse(store).skills[0].runs,1);
 assert.equal(JSON.parse(store).policy.updates,1);
 tabs[1].click();e.name.value="trip idea";e.action.value="search";await e.add.click();
 await e.save.click();e.command.value="trip idea Kathmandu";await e.preview.click();
 const prefer=e.options.children.find(x=>x.textContent.includes("Search the web"));
 await prefer.click();
 assert.equal(e.steps.children[0].textContent,"Search the web");
 assert.equal(JSON.parse(store).policy.updates,2);
 assert.equal(JSON.parse(store).notes.length,1);
 tabs[1].click();await e.undo.click();assert.equal(JSON.parse(store).policy.updates,1);
 e.name.value="urgent";e.action.value="priority";await e.add.click();await e.save.click();
 e.command.value="urgent: Call Sam";await e.preview.click();
 assert.equal(e.steps.children.length,2);
 e.autoreward.checked=true;await e.start.click();
 assert.equal(JSON.parse(store).policy.updates,2);
 assert.equal(JSON.parse(store).policy.verifiedUpdates,1);
 assert.equal(JSON.parse(store).tasks[0].priority,true);
 assert.equal(e.trace.children.length,2);
 assert.equal(e.rate.hidden,true);
 await e.preview.click();e.autoreward.checked=true;await e.start.click();
 assert.equal(JSON.parse(store).policy.updates,2);
 assert.equal(JSON.parse(store).tasks.length,1);
 e.command.value="urgent: Stop me";await e.preview.click();e.autoreward.checked=true;
 const active=e.start.click();await e.stop.click();await active;
 assert.equal(JSON.parse(store).tasks[0].priority,false);
 assert.equal(JSON.parse(store).policy.updates,2);
 assert.equal(JSON.parse(store).policy.memory.some(r=>JSON.stringify(r).includes("Call Sam")),false);
 assert.equal(e.resume.hidden,false);
 await e.resume.click();assert.equal(e.steps.children.length,1);await e.start.click();
 assert.equal(JSON.parse(store).policy.verifiedUpdates,1);
 assert.equal(JSON.parse(store).tasks[0].priority,true);
 assert.equal(JSON.parse(store).policy.updates,2);
 tabs[1].click();e.discover.checked=true;e.discover.onchange();tabs[0].click();
 for(const payload of ["Book tickets","Get milk"]){
  e.command.value="Jot down and prioritize: "+payload;
  await e.preview.click();assert.equal(e.steps.children.length,3);
  await e.start.click();assert.equal(e.trace.children.length,3);
 }
 tabs[1].click();assert.equal(e.mined.children.length,3);
 await e.mined.children[1].click();assert.equal(e.draft.children.length,2);
 e.name.value="quick capture";await e.save.click();
 e.command.value="quick captrue: Try this";await e.preview.click();
 assert.equal(e.similar.children.length,1);
 const before=store;await e.similar.children[0].click();assert.equal(store,before);
 assert.equal(e.steps.children.length,3);
 tabs[3].click();e.contextToggle.checked=true;await e.contextToggle.onchange();
 e.pointName.value="Stable";await e.checkpoint.click();
 assert.equal(JSON.parse(store).points.length,1);
 tabs[0].click();e.command.value="Add task: Read book";await e.preview.click();await e.start.click();
 assert.equal(JSON.parse(store).lastTask,"Read book");
 await e.voice.click();recognizer.onresult({results:[[{transcript}]]});
 assert.equal(e.payload.textContent,"Read book");
 assert.equal(JSON.parse(store).tasks[0].done,false);
 await e.start.click();assert.equal(JSON.parse(store).tasks[0].done,true);
 assert.equal(JSON.parse(store).activity[0].mode,"voice");
 await e.voice.click();e.command.value="typed";e.command.oninput();
 recognizer.onresult({results:[[{transcript}]]});
 assert.equal(e.command.value,"typed");
 tabs[3].click();await e.points.children[1].click();
 assert.equal(JSON.parse(store).tasks[0].done,true);
 await e.clearContext.click();assert.equal(JSON.parse(store).lastTask,undefined);
 await e.clearMetrics.click();assert.equal(JSON.parse(store).activity,undefined);
 await e.replay.click();await new Promise(r=>setImmediate(r));
 assert.ok(latest.data.policy);
 assert.equal("tasks" in latest.data,false);
 latest.complete();assert.ok(JSON.parse(store).refinement.after<JSON.parse(store).refinement.before);
 await e.replay.click();await new Promise(r=>setImmediate(r));
 const stale=latest;tabs[1].click();e.name.value="new routine";e.action.value="note";await e.add.click();await e.save.click();
 const fresh=store;stale.complete();assert.equal(store,fresh);
 assert.ok(e.training.textContent.includes("Discarded"));
 const snapshot=store;
 assert.equal(context.finchDraft("Priority task: Shortcuts test"),true);
 assert.equal(e.payload.textContent,"Shortcuts test");
 assert.equal(snapshot,store);
 assert.equal(context.finchDraft(""),false);
 e.command.value="desktop routines";await e.preview.click();
 assert.equal(e.review.hidden,!desktop);
 if(desktop){
  tabs[3].click();e.extId.value="p".repeat(32);await e.linkExt.click();
  assert.equal(requests[0].kind,"ping");tabs[0].click();
  await e.voice.click();recognizer.onresult({results:[[{transcript:"Browser Reading with Mars"}]]});
  assert.equal(e.extensionPreview.hidden,false);assert.equal(requests.length,1);
  await e.sendExt.onclick();assert.equal(requests[1].command,"Reading with Mars");
  assert.equal(requests[1].kind,"stage");assert.ok(!store.includes("Mars"));
  e.command.value="Browser Reading: Saturn";e.command.oninput();await e.preview.click();
  assert.equal(e.extText.textContent,"Reading: Saturn");
  tabs[3].click();await e.unlinkExt.click();assert.equal(requests.at(-1).kind,"cancel");
 }
 tabs[0].click();e.command.value="vacation inspiration: Pokhara";e.command.oninput();
 const original=store;await e.findSkill.click();
 assert.ok(e.similar.children[0].textContent.includes("trip idea"));
 await e.similar.children[0].click();assert.equal(e.payload.textContent,"Pokhara");assert.equal(store,original);
 await e.voice.click();recognizer.onresult({results:[[{transcript:"Find routine vacation inspiration"}]]});
 assert.ok(e.similar.children[0].textContent.includes("trip idea"));
 assert.equal(store,original);
 await e.voice.click();recognizer.onresult({results:[[{transcript:"Plan save note then urgent for Call Pat"}]]});
 assert.equal(e.review.hidden,false);
 assert.equal(e.steps.children.length,3);
 assert.equal(e.payload.textContent,"Call Pat");
 assert.ok(store===original);
 await e.options.children.at(-1).click();
 assert.equal(e.draft.children.length,2);
 tabs[0].click();e.command.value="Plan save note then urgent: Call Pat";e.command.oninput();
 await e.preview.click();await e.start.click();
 assert.equal(JSON.parse(store).notes[0],"Call Pat");
 assert.equal(JSON.parse(store).tasks[0].priority,true);
 assert.equal(JSON.parse(store).policy.updates,JSON.parse(original).policy.updates);
 const scope=e.badge.textContent.split(" · ")[0];
 const c={scope,id:"x",name:"Open",visible:true,enabled:true,role:"button"};
 e.rawscreen.value=JSON.stringify({source:scope,format:"finch.screen.1",controls:[c,c]});
 await e.readscreen.click();
 assert.equal(e.screenrows.children.length,2);
 assert.ok(e.screenrows.children[0].textContent.includes("ambiguous"));
 await e.clearview.click();assert.equal(e.screenrows.children.length,0);
 const updates=()=>JSON.parse(store).policy.updates,baselineUpdates=updates();
 e.command.value="Batch urgent: Print forms | urgent: Pack forms | save note: Done";
 e.command.oninput();const unchanged=store;await e.preview.click();
 assert.ok(store===unchanged);assert.equal(e.steps.children.length,3);
 e.autoreward.checked=true;await e.start.click();
 assert.equal(updates(),baselineUpdates+1);
 assert.equal(e.trace.children.length,5);
 assert.equal(JSON.parse(store).notes[0],"Done");
 e.command.value="Batch urgent: Print forms | urgent: Pack forms";e.command.oninput();await e.preview.click();
 e.autoreward.checked=true;await e.start.click();assert.equal(updates(),baselineUpdates+1);
 await e.voice.click();recognizer.onresult({results:[[{transcript:"Batch save note apples next command urgent oranges"}]]});
 assert.equal(e.steps.children.length,2);assert.equal(e.review.hidden,false);
 e.autoreward.checked=true;const pending=e.start.click();await e.stop.click();await pending;
 assert.equal(e.resume.hidden,false);assert.equal(updates(),baselineUpdates+1);
 await e.resume.click();assert.equal(e.steps.children.length,1);assert.equal(e.autobox.hidden,true);
 await e.start.click();assert.equal(updates(),baselineUpdates+1);
 assert.equal(JSON.parse(store).notes.filter(n=>n==="apples").length,1);
 assert.equal(JSON.parse(store).tasks[0].text,"oranges");
 assert.equal(JSON.parse(store).tasks[0].priority,true);
 e.command.value="Batch urgent: Study | quick capture: Exam";e.command.oninput();await e.preview.click();
 const prevLearning=JSON.parse(store);
 e.autoreward.checked=true;await e.start.click();assert.equal(updates(),baselineUpdates+3);
 tabs[1].click();await e.undo.click();tabs[0].click();
 assert.deepEqual(JSON.parse(store).skills,prevLearning.skills);
 assert.ok(JSON.stringify(JSON.parse(store).policy)===JSON.stringify(prevLearning.policy));
 assert.equal(JSON.parse(store).notes[0],"Exam");
 e.command.value="Keep a memo: Private input";e.command.oninput();
 const unchangedIntent=store;await e.preview.click();
 assert.equal(e.review.hidden,true);
 assert.ok(e.similar.children.some(x=>x.textContent==="Suggested · Save note"));
 await e.similar.children.find(x=>x.textContent==="Add task").click();
 assert.ok(store===unchangedIntent);assert.equal(e.payload.textContent,"Private input");
 await e.options.children[0].click();
 assert.deepEqual(JSON.parse(store).expressions,[{phrase:"keep a memo",action:"task"}]);
 assert.ok(!store.includes("Private input"));
 // Simulate a fresh page after saving a target, then verify voice, text and stale previews.
 const img={width:200,height:110,data:new Uint8ClampedArray(200*110*4).fill(255)};
 for(let y=20;y<88;y++)for(let x=22;x<170;x++){
  if(y<23||y>=85||x<25||x>=167||(x>=60&&x<75&&y>=35&&y<65))img.data.fill(0,(y*200+x)*4,(y*200+x+1)*4);
 }
 const ctx={getImageData:()=>img,drawImage(){},putImageData(){},fillRect(){},strokeRect(){},fillText(){}};
 Element.prototype.getContext=()=>ctx;
 const bitmap=async()=>({...img,close(){}});
 context.createImageBitmap=bitmap;
 e.imagefile.files=[{type:"image/png",size:200}];
 await e.imagefile.onchange();await e.compare.click();
 await e.regions.children.find(el=>el.textContent==="Teach 1").click();
 e.targetAction.value="note";e.targetName.value="Inbox";await e.saveTarget.click();
 const target=JSON.parse(store).targets[0];
 assert.equal(target.name,"inbox");
 assert.equal(target.samples[0].grid.length,200);
 assert.deepEqual(Object.keys(target.samples[0]).sort(),["grid","ratio","yes"]);
 tabs[1].click();e.rememberFlows.checked=true;await e.rememberFlows.onchange();
 assert.equal(JSON.parse(store).workflowMemory.events.length,0);
 tabs[0].click();e.command.value="Save note and add task: Secret first";e.command.oninput();
 await e.preview.click();await e.start.click();
 assert.equal(JSON.parse(store).workflowMemory.events.length,1);
 assert.ok(!JSON.stringify(JSON.parse(store).workflowMemory).includes("Secret first"));
 for(const id in elements)elements[id]=Object.assign(new Element(),{id});
 e.imagefile.files=[{type:"image/png",size:200}];
 const launches=[];
 const freshPage=vm.createContext({confirm:()=>true,SpeechRecognition:Speech,URL,setTimeout:fn=>setImmediate(fn),
  document,getComputedStyle:context.getComputedStyle,navigator:context.navigator,location:context.location,
  localStorage:context.localStorage,fetch:(url,options)=>{if(url==="/launch")launches.push(JSON.parse(options.body).action);return context.fetch(url)},createImageBitmap:bitmap});
 for(const file of ["policy","engine","perception","vision","loop","experience","graph","discovery","runtime","semantic","intent","agent","app","bridge","viewer","ledger","dashboard"])vm.runInContext(fs.readFileSync("Portable/"+file+".js","utf8"),freshPage);
 await new Promise(r=>setImmediate(r));
 tabs[0].click();
 assert.equal(e.rememberFlows.checked,true);
 e.command.value="Save note and add task: Secret second";e.command.oninput();
 await e.preview.click();await e.start.click();tabs[1].click();
 assert.match(e.workflowStats.textContent,/2 sessions/);
 assert.ok(e.mined.children[0].textContent.includes("2 times"));
 await e.mined.children[2].click();assert.equal(JSON.parse(store).workflowMemory.hidden.length,1);
 await e.unhideFlows.click();assert.equal(JSON.parse(store).workflowMemory.hidden.length,0);
 tabs[0].click();
 await e.voice.click();recognizer.onresult({results:[[{transcript:"Save note Next example"}]]});
 await e.start.click();
 assert.equal(e.nextAction.hidden,false);
 assert.ok(e.nextPreview.textContent.includes("Add task"));
 const beforeNext=store;
 await e.nextPreview.click();assert.ok(store===beforeNext);
 assert.equal(e.review.hidden,false);assert.equal(e.nextAction.hidden,true);
 assert.equal(e.payload.textContent,"Next example");
 assert.equal(e.steps.children[0].textContent,"Add task");
 await e.start.click();
 assert.equal(JSON.parse(store).tasks[0].text,"Next example");
 assert.equal(e.nextAction.hidden,true);
 e.command.value="Save note: Second example";e.command.oninput();await e.preview.click();await e.start.click();
 assert.equal(e.nextAction.hidden,false);
 const preserved=store;
 store=JSON.stringify({...JSON.parse(store),notes:["other tab"]});
 await e.nextPreview.click();assert.equal(e.review.hidden,true);assert.equal(e.nextAction.hidden,true);
 store=preserved;tabs[1].click();e.predict.checked=false;tabs[0].click();
 e.command.value="Save note: No hints";e.command.oninput();await e.preview.click();await e.start.click();
 assert.equal(e.nextAction.hidden,true);tabs[1].click();
 e.rememberFlows.checked=false;await e.rememberFlows.onchange();
 assert.equal(JSON.parse(store).workflowMemory,undefined);
 assert.ok(JSON.parse(store).notes.includes("Secret second"));tabs[0].click();
 await e.voice.click();recognizer.onresult({results:[[{transcript:"Keep a memo with Clean desk"}]]});
 await e.similar.children.find(x=>x.textContent==="Learned · Add task").click();
 assert.equal(e.payload.textContent,"Clean desk");
 assert.ok(!store.includes("Clean desk"));await e.start.click();
 assert.equal(JSON.parse(store).tasks[0].text,"Clean desk");
 tabs[1].click();await e.expressions.children[0].click();assert.equal(JSON.parse(store).expressions.length,0);
 tabs[0].click();e.command.value="Visual inbox: Sunday";await e.preview.click();
 assert.equal(e.review.hidden,true);
 await e.imagefile.onchange();await e.preview.click();
 assert.equal(e.review.hidden,false);
 assert.match(e.notice.textContent,/blue region 1/);
 const beforeRun=store;
 await e.erase.click();await e.start.click();
 assert.ok(store===beforeRun);assert.equal(e.review.hidden,true);
 await e.imagefile.onchange();
 await e.voice.click();recognizer.onresult({results:[[{transcript:"Visual inbox with Sunday"}]]});
 assert.equal(e.payload.textContent,"Sunday");assert.ok(store===beforeRun);
 await e.start.click();assert.equal(JSON.parse(store).notes[0],"Sunday");
 assert.ok(!JSON.stringify(JSON.parse(store).targets).includes("Sunday"));
 await e.savedTargets.children.find(el=>el.textContent==="Delete inbox").click();
 assert.equal(JSON.parse(store).targets.length,0);
 await e.preview.click();assert.equal(e.review.hidden,true);
 assert.equal(e.targetAction.children.some(o=>o.value==="calc"),desktop);
 if(desktop){
  await e.compare.click();await e.regions.children.find(el=>el.textContent==="Teach 1").click();
  e.targetAction.value="calc";e.targetName.value="Tools";await e.saveTarget.click();
  e.command.value="Visual tools";await e.preview.click();
  assert.deepEqual(launches,[]);assert.equal(e.review.hidden,false);
  await e.start.click();assert.deepEqual(launches,["calc"]);
 }
 tabs[1].click();await e.startDemo.click();
 e.command.value="Save note: Demo only";e.command.oninput();await e.preview.click();await e.start.click();
 await e.voice.click();recognizer.onresult({results:[[{transcript:"Add task Demo only"}]]});
 await e.start.click();assert.equal(e.finishDemo.hidden,false);
 const beforeDraft=store;
 await e.finishDemo.click();assert.ok(store===beforeDraft);
 assert.equal(e.draft.children.length,2);
 assert.equal(e.demoBar.hidden,true);
 e.name.value="double entry";await e.save.click();
 const learned=JSON.parse(store).skills.at(-1);
 assert.deepEqual(learned.steps,["note","task"]);assert.ok(!JSON.stringify(learned).includes("Demo only"));
 e.command.value="double entry: Fresh";e.command.oninput();await e.preview.click();await e.start.click();
 assert.equal(JSON.parse(store).notes[0],"Fresh");assert.equal(JSON.parse(store).tasks[0].text,"Fresh");
 const priorPlan=store;
 await e.voice.click();recognizer.onresult({results:[[{transcript:"Optimize save note and prioritize Schedule visit"}]]});
 assert.ok(priorPlan===store);
 assert.match(e.route.textContent,/Optimized/);
 assert.ok(e.options.children.some(x=>x.textContent.includes("quick capture")));
 await e.start.click();assert.equal(e.rate.hidden,false);
 assert.equal(JSON.parse(store).tasks[0].text,"Schedule visit");
 await e.no.click();
 assert.equal(JSON.parse(store).policy.planRatings,1);
 assert.ok(!JSON.stringify(JSON.parse(store).policy.returns).includes("Schedule visit"));
 tabs[1].click();await e.undo.click();tabs[0].click();
 assert.equal(JSON.parse(store).policy.planRatings,undefined);
 tabs[1].click();e.rememberFlows.checked=true;await e.rememberFlows.onchange();tabs[0].click();
 for(let i=0;i<7;i++){
  e.command.value=(i===6?"quick capture":"double entry")+": Training item "+i;
  e.command.oninput();await e.preview.click();await e.start.click();
 }
 const savedFlows=JSON.parse(store).workflowMemory;
 assert.equal(savedFlows.version,2);assert.equal(savedFlows.events.length,2);
 assert.ok(!JSON.stringify(savedFlows).includes("Training item"));
 const beforeInspect=store;tabs[1].click();
 assert.match(e.insight.textContent,/Unusual sequence/);assert.ok(store===beforeInspect);
 await e.clearFlows.click();assert.match(e.insight.textContent,/Needs seven/);
 e.name.value="task journal";
 for(const action of ["task","note"]){e.action.value=action;await e.add.click()}
 await e.save.click();
 for(let i=0;i<3;i++){
  e.command.value="quick capture: Transfer example "+i;
  e.command.oninput();await e.preview.click();await e.start.click();
 }
 tabs[1].click();
 const preGraph=store;
 const extension=e.skillGraph.children.find(x=>x.textContent==="Review extension");
 assert.ok(extension);
 await extension.click();
 assert.ok(preGraph===store);
 assert.deepEqual(e.draft.children.map(x=>x.textContent),["Add task","Save note","Prioritize task"]);
 e.name.value="urgent journal";await e.save.click();
 assert.deepEqual(JSON.parse(store).skills.find(s=>s.key==="task journal").steps,["task","note"]);
 assert.deepEqual(JSON.parse(store).skills.at(-1).steps,["task","note","priority"]);
 tabs[0].click();await e.voice.click();recognizer.onresult({results:[[{transcript:"Expense report"}]]});
 if(desktop){await e.start.click();assert.equal(launches.at(-1),"report")}
 else assert.equal(e.ledgerPanel.open,true);
 const priorLedger=store;
 e.ledgerInput.value="Amount,Date,Category\n12.25,2026-11-01,Travel";
 e.ledgerMonth.value="2026-11";await e.ledgerRun.click();
 assert.match(e.ledgerResults.children[0].textContent,/12.25/);
 assert.ok(store===priorLedger);await e.ledgerClear.click();assert.equal(e.ledgerInput.value,"");
 if(desktop){
  const n=launches.length;
  await e.voice.click();recognizer.onresult({results:[[{transcript:"Desktop settings select Layout"}]]});
  assert.equal(e.payload.textContent,"select Layout");
  assert.equal(launches.length,n);
  await e.start.click();assert.equal(launches.at(-1),"controls");
  const prior=launches.length;
  await e.voice.click();recognizer.onresult({results:[[{transcript:"Desktop settings plan on Show grid and off Show tips"}]]});
  assert.equal(e.payload.textContent,"plan on Show grid and off Show tips");
  assert.equal(launches.length,prior);
  await e.voice.click();recognizer.onresult({results:[[{transcript:"Desktop settings discover on Show grid and off Show tips"}]]});
  assert.equal(e.payload.textContent,"discover on Show grid and off Show tips");
  assert.equal(launches.length,prior);
  await e.voice.click();recognizer.onresult({results:[[{transcript:"Finch, could you hide tips after showing the grid?"}]]});
  assert.equal(e.payload.textContent,"could you hide tips after showing the grid?");
  assert.equal(launches.length,prior);
  await e.voice.click();recognizer.onresult({results:[[{transcript:"Desktop settings chain routine Format then workflow Review"}]]});
  assert.equal(e.payload.textContent,"chain routine Format then workflow Review");
  await e.voice.click();recognizer.onresult({results:[[{transcript:"Desktop settings goal enable Underline and show the legend"}]]});
  assert.equal(e.payload.textContent,"goal enable Underline and show the legend");
  await e.voice.click();recognizer.onresult({results:[[{transcript:"Desktop settings interpret make Underline active and keep the legend visible"}]]});
  assert.equal(e.payload.textContent,"interpret make Underline active and keep the legend visible");
  assert.equal(launches.length,prior);
  if(userAgent==="Windows"){
   await e.voice.click();recognizer.onresult({results:[[{transcript:"Desktop settings pixel on Underline"}]]});
   assert.equal(e.payload.textContent,"pixel on Underline");
   await e.voice.click();recognizer.onresult({results:[[{transcript:"Desktop settings form fill Query with Mars then press Preview expect Ready"}]]});
   assert.equal(e.payload.textContent,"form fill Query with Mars then press Preview expect Ready");
   await e.voice.click();recognizer.onresult({results:[[{transcript:"Desktop settings form discovery on"}]]});
   assert.equal(e.payload.textContent,"form discovery on");
   await e.voice.click();recognizer.onresult({results:[[{transcript:"Desktop settings form prediction on"}]]});
   assert.equal(e.payload.textContent,"form prediction on");
   for(const mode of ["teach","use","forget"]){
    await e.voice.click();recognizer.onresult({results:[[{transcript:"Desktop settings "+mode+" form Search"}]]});
    assert.equal(e.payload.textContent,mode+" form Search");
   }
   assert.equal(launches.length,prior);
  }
  await e.start.click();assert.equal(launches.length,prior+1);assert.equal(launches.at(-1),"controls");
 }
 console.log(userAgent,"passed");
}
(async()=>{for(const ua of ["Android","iPhone","Mac","Windows","Linux"])await check(ua,!["Android","iPhone"].includes(ua))})();
