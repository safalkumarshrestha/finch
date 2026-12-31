// Serialized by scripting.executeScript. Keep all helpers inside this function.
function finchPage(request) {
 "use strict";
 try{
  if(!/^https?:$/.test(location.protocol)||document.visibilityState!=="visible")throw Error("Select a visible web page.");
  const scope=location.origin+location.pathname;
  if(request.scope&&scope!==request.scope)throw Error("Page changed. Scan again.");
  const clean=s=>String(s||"").trim().replace(/\s+/g," ");
  function valid(s){return s.length>0&&s.length<=96&&!/[\u0000-\u001f\u202a-\u202e\u2066-\u2069]/.test(s)}
  function fields(){
   const all=document.querySelectorAll('input[type="checkbox"],input[type="search"],select:not([multiple])');
   if(all.length>250)throw Error("Too many controls for a reliable scan.");
   const rows=[];
   for(const el of all){
    const kind=el.tagName==="SELECT"?"select":el.type;
    if(!["checkbox","search","select"].includes(kind)||el.multiple||el.indeterminate||el.readOnly||el.matches(":disabled")||
       el.closest('[hidden],[inert],[aria-hidden="true"],[aria-disabled="true"]')||!el.getClientRects().length)continue;
    const style=getComputedStyle(el);
    if(style.visibility!=="visible"||Number(style.opacity)===0)continue;
    if(el.form?.querySelector('input[type="password"],input[autocomplete^="cc-"]'))continue;
    const label=clean(el.getAttribute("aria-label")||Array.from(el.labels||[],l=>{
     const clone=l.cloneNode(true);
     clone.querySelectorAll("select,input,textarea,button,script,style").forEach(child=>child.remove());
     return clone.textContent;
    }).join(" "));
    if(!valid(label))continue;
    const id=el.id||el.name||"";
    if(id&&!valid(id))continue;
    let choices=[];
    if(kind==="select"){
     if(el.options.length>80)continue;
     choices=Array.from(el.options).filter(o=>!o.disabled&&!o.parentElement?.disabled).map(o=>clean(o.label));
     if(!choices.every(valid)||!choices.length||new Set(choices).size!==choices.length)continue;
    }
    const value=kind==="checkbox"?el.checked:kind==="select"?clean(el.selectedOptions[0]?.label):el.value.length===0;
    rows.push({el,info:{kind,label,id,choices,value}});
   }
   return rows;
  }
  const stamp=i=>JSON.stringify([i.kind,i.label,i.id]);
  function resolve(rows,g){
   const hits=rows.filter(r=>r.info.label===g.label&&r.info.kind===g.kind);
   if(hits.length!==1||stamp(hits[0].info)!==stamp(g))throw Error("Missing, changed or ambiguous control. Scan again.");
   const row=hits[0];
   if(g.kind==="select"&&!row.info.choices.includes(g.goal))throw Error("Option no longer available.");
   if(g.kind==="checkbox"&&typeof g.goal!=="boolean")throw Error("Invalid checkbox value.");
   if(g.kind==="search"&&(typeof g.goal!=="string"||!g.goal.trim()||g.goal.length>180||/[\r\n]/.test(g.goal)))throw Error("Provide a short search term.");
   return row;
  }
  const rows=fields();
  if(request.mode==="scan"){
   const items=rows.filter(r=>rows.filter(o=>o.info.kind===r.info.kind&&o.info.label===r.info.label).length===1)
    .filter(r=>r.info.kind!=="search"||r.info.value).map(r=>r.info);
   return {scope,items};
  }
  const goals=request.goals;
  if(!Array.isArray(goals)||goals.length<1||goals.length>8||new Set(goals.map(stamp)).size!==goals.length)throw Error("Choose 1–8 different controls.");
  const found=goals.map(g=>resolve(rows,g));
  const done=(r,g)=>g.kind==="search"?r.el.value===g.goal:r.info.value===g.goal;
  for(const [i,r] of found.entries()){
   const g=goals[i];
   if(g.kind==="search"&&!r.info.value&&!done(r,g))throw Error("Search field already contains text.");
   if(request.mode!=="preview"&&i<request.index&&!done(r,g))throw Error("Earlier change did not persist.");
   if(request.mode!=="preview"&&i>=request.index&&g.before!==r.info.value)throw Error("Control state changed since preview.");
  }
  if(request.mode==="preview")return {before:found.map(r=>r.info.value)};
  if(request.mode==="verify")return {verified:true};
  const i=request.index,r=found[i],g=goals[i];
  if(request.mode!=="apply"||!r)throw Error("Invalid step.");
  if(done(r,g))return {changed:false};
  const el=r.el;
  if(!el.isConnected)throw Error("Control detached.");
  if(g.kind==="checkbox")el.click();
  else{
   if(g.kind==="select"){
    const option=Array.from(el.options).find(o=>!o.disabled&&!o.parentElement?.disabled&&clean(o.label)===g.goal);
    if(!option)throw Error("Option disappeared.");
    el.selectedIndex=option.index;
   }else if(g.kind==="search")el.value=g.goal;
   else throw Error("Unsupported field.");
   el.dispatchEvent(new Event("input",{bubbles:true}));
   if(el.isConnected)el.dispatchEvent(new Event("change",{bubbles:true}));
  }
  return {changed:true};
 }catch(err){return {error:err.message}}
}
if(typeof module!=="undefined")module.exports=finchPage;
