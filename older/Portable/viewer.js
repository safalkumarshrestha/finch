(function(){
"use strict";
const V=FinchVision,canvas=$("overlay"),out=$("outcome");
const memory=V.targetMemory();
let swapped=false,display=0;
let slots=[null,null],which=0,revision=0;
function reset(){
 if($("evidence").textContent)$("evidence").textContent="";
 $("targetResult").textContent="";
 canvas.hidden=true;canvas.width=1;canvas.height=1;$("regions").replaceChildren();
}
function handle(fn){return async()=>{try{await fn()}catch(e){out.textContent=e.message}}}
function load(source,w,h){
 $("swapExample").hidden=true;
 const scale=Math.min(1,4096/w,4096/h,Math.sqrt(4000000/(w*h)));
 const c=document.createElement("canvas");c.width=Math.floor(w*scale);c.height=Math.floor(h*scale);
 const ctx=c.getContext("2d");ctx.fillStyle="#fff";ctx.fillRect(0,0,c.width,c.height);
 ctx.drawImage(source,0,0,c.width,c.height);
 const img=ctx.getImageData(0,0,c.width,c.height);
 if(which===0)slots=[null,null];
 slots[which]={img,boxes:V.frames(img),words:null};revision++;
 reset();out.textContent=(which?"After":"Before")+" loaded · "+c.width+" × "+c.height+(scale<1?" (resized)":"")+". Select Inspect or Read text locally.";
}
for(const [i,id] of ["loadfirst","loadlast"].entries())$(id).onclick=handle(()=>{
 if(i&&!slots[0])throw Error("Load Before first.");
 which=i;$("imagefile").value="";$("imagefile").click();
});
$("imagefile").onchange=handle(async()=>{
 const file=$("imagefile").files[0];if(!file)return;
 if(!["image/png","image/jpeg","image/webp"].includes(file.type)||file.size>20*1024*1024)throw Error("Choose a PNG, JPEG or WebP up to 20 MB.");
 const ticket=++revision,slot=which;
 const bitmap=await createImageBitmap(file);
 try{if(ticket===revision){which=slot;load(bitmap,bitmap.width,bitmap.height)}}finally{bitmap.close();$("imagefile").value=""}
});
$("capture").hidden=!navigator.mediaDevices?.getDisplayMedia;
$("capture").onclick=handle(async()=>{
 const ticket=++revision;
 const stream=await navigator.mediaDevices.getDisplayMedia({video:true,audio:false});
 try{
  const video=document.createElement("video");video.muted=true;video.srcObject=stream;
  let timer;
  try{await Promise.race([video.play(),new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error("Capture timed out.")),5000)})])}
  finally{clearTimeout(timer)}
  if(ticket===revision){which=0;load(video,video.videoWidth,video.videoHeight)}
 }finally{stream.getTracks().forEach(t=>t.stop())}
});
$("erase").onclick=()=>{
 $("swapExample").hidden=true;memory.clear();$("boxLabel").value="";
 revision++;slots=[null,null];reset();$("imagefile").value="";$("goal").value="";out.textContent="Cleared.";
};
function example(){
 revision++;
 for(const [i,text] of ["Pending","Saved"].entries()){
  const c=document.createElement("canvas");c.width=720;c.height=300;
  const ctx=c.getContext("2d");ctx.fillStyle="#ffffff";ctx.fillRect(0,0,720,300);
  ctx.fillStyle="#152c28";ctx.font="36px sans-serif";ctx.fillText(text,46,78);
  for(const [x,label] of (swapped?[[46,"Cancel"],[390,"Save"]]:[[46,"Save"],[390,"Cancel"]])){
   ctx.strokeStyle="#17362f";ctx.lineWidth=3;ctx.strokeRect(x,150,230,84);
   ctx.textAlign="center";ctx.fillText(label,x+115,204);
  }
  which=i;load(c,720,300);
 }
 $("swapExample").hidden=false;
 $("goal").value="Saved";show();
}
$("demoimage").onclick=handle(()=>{swapped=false;example()});
$("swapExample").onclick=handle(()=>{swapped=!swapped;example()});
$("clearTarget").onclick=handle(()=>{revision++;memory.clear();if(slots[0])show()});
function show(model=memory){
 display++;
 reset();
 const [first,last]=slots,current=last||first;
 if(!current)throw Error("Choose Before first.");
 const delta=last?V.diff(first.img,last.img):null;
 const controls=activeSnapshot?.controls||[];
 const items=V.fuse(current.boxes,current.words||[],controls);
 canvas.width=current.img.width;canvas.height=current.img.height;canvas.hidden=false;
 const ctx=canvas.getContext("2d");ctx.putImageData(current.img,0,0);
 const unit=Math.max(1,canvas.width/800);
 function outline(b,color,i){
  ctx.strokeStyle=color;ctx.lineWidth=2*unit;ctx.strokeRect(b.x,b.y,b.w,b.h);
  if(i){ctx.fillStyle=color;ctx.fillRect(b.x,b.y,24*unit,18*unit);ctx.fillStyle="white";ctx.font="bold "+13*unit+"px sans-serif";ctx.fillText(String(i),b.x+2*unit,b.y+14*unit)}
 }
 const features=items.map(b=>V.describe(current.img,b));
 const match=model.rank(items,features),ticket=revision;
 $("targetResult").textContent=(model===memory?"":"Saved match · ")+model.size+" examples · "+(match.reason||"Suggested region "+(match.pick+1)+" · check the blue outline.");
 function feedback(i,yes){
  if(ticket!==revision||current!==(slots[1]||slots[0]))return;
  memory.teach(features[i],yes);revision++;show();
 }
 items.forEach((b,i)=>{
  outline(b,match.pick===i?"#244ac2":"#00675d",i+1);
  const pos=i?" · "+V.relation(b,items[0])+" relative to 1":"";
  make("regions","p",(i+1)+". "+(b.label||"Unlabeled rectangle")+" · center ("+b.center.join(", ")+")"+pos+" · "+b.state);
  if(model===memory&&features[i]&&!["disabled","ambiguous"].includes(b.state)){
   make("regions","button","Teach "+(i+1),()=>feedback(i,true));
   if(memory.size)make("regions","button","Reject "+(i+1),()=>feedback(i,false));
  }
 });
 const report=[(last?"After":"Before")+" · "+items.length+" candidate rectangles"];
 if(activeSnapshot)report.push("Comparing labels with "+activeSnapshot.source+" snapshot");
 if(delta){
  if(delta.box)outline(delta.box,"#e24927");
  report.push(delta.pixels+" changed pixels"+(delta.box?" · orange bounds":""));
  if($("goal").value.trim()){
   const verdict=V.check(first.words,last.words,$("goal").value);
   report.push(verdict);
   if(rating&&rating.steps.some(a=>!FinchLoop.local.includes(a))){
    $("evidence").textContent="Manual screenshot check · "+verdict+". Confirm these images belong to this run. OCR can be wrong.";
   }
  }
 }
 if(current.words)make("regions","p","Detected text · "+(current.words.map(t=>t.text).join(" ")||"None"));
 else report.push("Text recognition has not run.");
 out.textContent=report.join("\n");return match;
}
$("compare").onclick=handle(show);
$("readtext").onclick=handle(async()=>{
 if(!slots[0])throw Error("Load a screenshot first.");
 if(!platform.desktop||location.hostname!=="127.0.0.1")throw Error("OCR requires the local desktop launcher with Tesseract. Inspect still works here.");
 if(!confirm("Process these screenshots with Tesseract on this computer? Avoid private screens."))return;
 const ticket=++revision;
 out.textContent="Reading text locally…";
 for(const slot of slots){
  if(!slot||slot.words)continue;
  const img=slot.img;
  const res=await fetch("/ocr",{method:"POST",headers:{"X-Finch":token,"X-Width":String(img.width),"X-Height":String(img.height),"Content-Type":"application/octet-stream"},body:V.rgb(img)});
  if(ticket!==revision)return;
  if(!res.ok)throw Error("Local OCR unavailable. Check Tesseract and English data, or try a smaller image.");
  slot.words=await res.json();
  if(ticket!==revision)return;
 }
 show();
});
$("locateBox").onclick=handle(()=>{
 const current=slots[1]||slots[0];
 if(!current)throw Error("Load a screenshot and read text locally first.");
 reset();
 const label=$("boxLabel").value;
 const b=V.checkbox(current.img,current.words,label);
 canvas.width=current.img.width;canvas.height=current.img.height;canvas.hidden=false;
 const ctx=canvas.getContext("2d");ctx.putImageData(current.img,0,0);
 ctx.strokeStyle="#1262df";ctx.lineWidth=3;ctx.strokeRect(b.x-4,b.y-4,b.w+8,b.h+8);
 let state="Current image appears "+b.state;
 if(slots[1]){
  try{const prior=V.checkbox(slots[0].img,slots[0].words,label);
      state="Before: "+prior.state+" · After: "+b.state}
  catch(e){state+=" · Before unavailable: "+e.message}
 }
 out.textContent=state+" · Checkbox center in displayed image pixels ("+b.center.join(", ")+"). Check the blue outline. Visual estimate only.";
});
// Persistent profiles are opt-in. Keep sampled contrast only, excluding OCR strings.
const actions=["note","task","priority","calc","files","editor"];
function validateAction(action){
 if(!actions.includes(action))throw Error("Unsupported visual action.");
 F.validate([action],platform);
}
function list(){
 $("savedTargets").replaceChildren();
 for(const t of db.targets||[]){
  make("savedTargets","p",t.name+" → "+F.labels[t.action]);
  make("savedTargets","button","Load "+t.name,()=>{
   if(busy)return;
   validateAction(t.action);
   memory.restore(t.samples);revision++;
   $("targetName").value=t.name;$("targetAction").value=t.action;
   if(slots[0])show();
   out.textContent="Loaded "+t.name+". Inspect a current image, then preview Visual "+t.name+(F.native.includes(t.action)?".":": your text");
  });
  make("savedTargets","button","Delete "+t.name,()=>{
   if(busy||!confirm("Delete the saved visual target “"+t.name+"” and clear working examples?"))return;
   mutate(()=>{db.targets=db.targets.filter(r=>r.name!==t.name)});
   memory.clear();revision++;list();$("targetName").value="";
   if(slots[0])show();
   out.textContent="Deleted "+t.name+".";
  });
 }
}
$("saveTarget").onclick=handle(()=>{
 if(busy)return;
 const name=F.norm($("targetName").value),action=$("targetAction").value;
 if(!name||name.length>40||name.includes(":")||/\bwith\b/.test(name))throw Error("Use a name up to 40 characters without a colon or the word with.");
 validateAction(action);
 const samples=memory.exportSamples();
 if(!samples.some(s=>s.yes))throw Error("Teach a region first.");
 const others=(db.targets||[]).filter(t=>t.name!==name);
 if(others.length>=8)throw Error("Delete a saved target before adding another.");
 const replace=others.length!==(db.targets||[]).length;
 if(!confirm((replace?"Replace ":"Save ")+name+" → "+F.labels[action]+" with visual features in this browser?"))return;
 mutate(()=>{db.targets=[...others,{name,action,samples}]});
 revision++;list();if(slots[0])show();
 out.textContent="Saved "+name+". Preview Visual "+name+(F.native.includes(action)?".":": your text");
});
globalThis.visualTargets={
 init(){
  for(const a of actions){
   try{validateAction(a);make("targetAction","option",F.labels[a]).value=a}catch{}
  }
  list();
 },
 plan(input,mode){
  if(input.length>4000)throw Error("Command too long.");
  const body=input.trim().replace(/^visual\s+/i,"");
  const sep=body.match(/:|\s+with\s+/i);
  const name=F.norm(sep?body.slice(0,sep.index):body);
  const payload=sep?body.slice(sep.index+sep[0].length).trim():"";
  const t=db.targets?.find(r=>r.name===name);
  if(!t)throw Error("Unknown visual target. Save a target in Screen comparison.");
  validateAction(t.action);
  if(F.native.includes(t.action)?!!payload:!payload)throw Error(F.native.includes(t.action)?"Remove extra text.":"Say with followed by text or type it after a colon.");
  const saved=V.targetMemory();saved.restore(t.samples);
  const result=show(saved);
  if(result.pick===null)throw Error(result.reason+" No action prepared.");
  return {steps:[t.action],mode,payload,choices:[],skill:null,
   visual:{name,pick:result.pick,revision,display,snapshot:activeSnapshot,target:t}};
 },
 check(v){
  if(v.display!==display||v.revision!==revision||v.snapshot!==activeSnapshot||!db.targets?.includes(v.target))
   throw Error("Visual evidence changed. Preview again.");
  validateAction(v.target.action);
 }
};
})();
