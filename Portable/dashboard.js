"use strict";
let trainer=null,job=0;
function stopTraining(){
 job++;
 if(trainer)trainer.terminate();
 trainer=null;
}
function scheduleTraining(force=false){
 stopTraining();
 if(!force&&!db.background)return;
 if(!platform.worker||!db.policy?.memory.length){
  $("training").textContent="Teach a preference or rate a routine first. Worker support is required.";return;
 }
 const id=job,base=R.model(db),before=JSON.stringify(base);
 $("training").textContent="Waiting for an idle moment…";
 setTimeout(()=>{
  if(id!==job)return;
  if(before!==JSON.stringify(R.model(db))){$("training").textContent="Skipped a stale training request.";return}
  try{
   trainer=new Worker("trainer.js");
   $("training").textContent="Replaying local feedback…";
   trainer.onerror=()=>{if(job===id){stopTraining();$("training").textContent="Worker unavailable. Foreground learning remains active."}};
   trainer.onmessage=({data})=>{
    if(job!==id)return;
    stopTraining();
    if(busy||before!==JSON.stringify(R.model(db))||localStorage.getItem(store)!==JSON.stringify(db)){
     $("training").textContent="State changed. Discarded the candidate.";return;
    }
    const {result,ms}=data;
    if(!result){$("training").textContent="Kept current weights. Replay showed no eligible improvement.";return}
    try{
     mutate(()=>{
      db.policy=result.policy;
      db.refinement={before:result.before,after:result.after,ms};
     });
     $("training").textContent="Applied a replay pass. Saved choices were preserved.";
     dashboard();
    }catch(e){$("training").textContent=e.message}
   };
   trainer.postMessage(base);
  }catch(e){stopTraining();$("training").textContent="Training unavailable. Check browser worker support."}
 },force?0:1800);
}
function dashboard(){
 connection();
 $("browserPractice").hidden=!platform.desktop;
 const m=R.report(db);
 $("metrics").textContent=[
  [m.verified,"verified"],[m.stopped,"stopped"],[m.unchanged,"unchanged"],[m.external,"external"]
 ].map(([n,k])=>n+" "+k).join("  ·  ");
 $("timing").textContent=m.runs+" runs · "+m.changes+" verified changes · "+m.voice+" voice runs · "+m.median+" ms median runtime";
 $("contextToggle").checked=!!db.remember;
 const t=R.context(db);
 $("currentTask").textContent=t?"Last task · "+t.text:db.remember?"Run a task command to set context.":"Context memory is off.";
 $("contextHint").textContent=t?"Follow up with “finish it” or “prioritize it”.":"";
 $("background").disabled=$("replay").disabled=!platform.worker;
 $("background").checked=!!db.background&&platform.worker;
 const a=db.refinement;
 $("loss").textContent=a?"Last accepted replay · mean squared error "+a.before.toFixed(5)+" → "+a.after.toFixed(5)+" in "+a.ms+" ms. Training examples only.":"";
 $("points").replaceChildren();
 for(const [i,point] of (db.points||[]).entries()){
  make("points","p",point.label+" · "+new Date(point.time).toLocaleString()+" · "+point.skills.length+" routines · "+(point.policy?.updates||0)+" updates");
  make("points","button","Restore",()=>{
   if(!confirm("Replace routines, weights and ratings with “"+point.label+"”? Current unsaved learning will be lost."))return;
   stopTraining();
   mutate(()=>R.restore(db,i,platform));
   draft=[];patterns.interrupt();demo.clear();reset();render();$("training").textContent="";status("Checkpoint restored. Tasks and notes preserved.");
  });
  make("points","button","Delete",()=>{
   if(confirm("Delete checkpoint “"+point.label+"”?")){mutate(()=>db.points.splice(i,1));dashboard()}
  });
 }
 const checks=[
  ["Desktop launcher",platform.desktop],["Local OCR engine",platform.ocr],
  ["Speech API",!platform.embedded&&!!(globalThis.SpeechRecognition||globalThis.webkitSpeechRecognition)],
  ["Clipboard API",platform.copy],["Frame capture API",platform.capture],
  ["Worker training",platform.worker],["Apple shortcut links",platform.apple],
  ["Android map intents",platform.android]
 ];
 $("capabilities").replaceChildren();
 for(const [name,yes] of checks)make("capabilities","li",name+" · "+(yes?"detected":"unavailable"));
}
$("contextToggle").onchange=guard(()=>{
 const on=$("contextToggle").checked;
 mutate(()=>{db.remember=on;if(!on)delete db.lastTask});dashboard();
});
$("clearContext").onclick=guard(()=>{mutate(()=>delete db.lastTask);dashboard()});
$("clearMetrics").onclick=guard(()=>{mutate(()=>delete db.activity);dashboard()});
$("background").onchange=guard(()=>{
 const on=$("background").checked;mutate(()=>db.background=on);
 if(on)scheduleTraining();else{stopTraining();$("training").textContent="Automatic replay off."}
});
$("replay").onclick=guard(()=>scheduleTraining(true));
$("checkpoint").onclick=guard(()=>{
 const label=$("pointName").value;
 mutate(()=>R.checkpoint(db,label));$("pointName").value="";dashboard();status("Checkpoint saved locally.");
});

init();
