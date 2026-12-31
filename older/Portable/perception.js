(function(root){
"use strict";
const F=typeof module!=="undefined"?require("./engine.js"):root.Finch;
const roles={
 button:["button","push button","axbutton","android.widget.button","xcuielementtypebutton","uia_buttoncontroltypeid"],
 field:["textbox","edit","entry","axtextfield","android.widget.edittext","xcuielementtypetextfield"],
 tab:["tab","tabitem","page tab","axtab","xcuielementtypetab"],
 radio:["radio","radiobutton","radio button","axradiobutton","android.widget.radiobutton"],
 switch:["switch","android.widget.switch"],
 checkbox:["checkbox","check box","axcheckbox","android.widget.checkbox","xcuielementtypecheckbox"],
 menu:["menuitem","menu item","axmenuitem","xcuielementtypemenuitem"],
 link:["link","hyperlink","axlink","xcuielementtypelink"]
};
function node(raw){
 const type=String(raw.role||raw.controlType||raw.className||raw.type||"").toLowerCase();
 const role=Object.keys(roles).find(k=>roles[k].includes(type))||"other";
 return {role,id:String(raw.id||raw.automationId||raw.identifier||raw.resourceId||""),
  name:raw.password||raw.secure?"":String(raw.label||raw.name||raw.contentDescription||"").trim(),
  scope:String(raw.scope||""),visible:raw.visible===true,enabled:raw.enabled===true};
}
function scan(container){
 return Array.from(container.querySelectorAll("button,input,select,a[href],[role]"),el=>{
  const tag=el.tagName.toLowerCase(),style=getComputedStyle(el);
  const sensitive=el.type==="password";
  const raw={role:el.getAttribute("role")||(tag==="input"?(el.type==="checkbox"?"checkbox":"textbox"):tag==="a"?"link":tag),
   id:el.dataset.intent||el.id,label:el.getAttribute("aria-label")||(tag==="input"?"":el.textContent),
   scope:container.id,secure:sensitive,visible:!!el.getClientRects().length&&style.visibility==="visible"&&style.opacity!=="0"&&!el.closest('[aria-hidden="true"],[hidden]'),
   enabled:!el.matches(':disabled')&&!el.closest('[aria-disabled="true"],[inert]')&&!sensitive};
  return {el,control:node(raw)};
 });
}
function target(a){
 if(!Object.hasOwn(F.labels,a))throw Error("Unknown action.");
 return {scope:"controls",role:"button",id:a,name:F.labels[a]};
}
function resolve(t,controls){
 if(!t.scope||!t.role||t.role==="other"||!t.name)throw Error("Incomplete target.");
 const candidates=controls.filter(c=>c.scope===t.scope&&c.role===t.role&&c.visible);
 const ids=t.id?candidates.filter(c=>c.id===t.id):[];
 const hits=ids.length?ids:candidates.filter(c=>F.norm(c.name)===F.norm(t.name));
 if(hits.length!==1)throw Error((hits.length?"Ambiguous":"Missing")+" control — "+t.name);
 const hit=hits[0];
 if(!hit.enabled||F.norm(hit.name)!==F.norm(t.name))throw Error("Disabled or changed control — "+t.name);
 return hit;
}
function locate(steps,rows){
 const controls=rows.map(r=>r.control);
 return steps.map(a=>{
  const result=resolve(target(a),controls);
  const row=rows.find(r=>r.control===result);
  if(row.el.dataset.intent!==a)throw Error("Different action bound to "+result.name);
  return row;
 });
}
function pack(db){
 return {format:"finch.routines.1",routines:db.skills.map(({key,steps,q,runs})=>({key,steps:[...steps],q,runs}))};
}
function unpack(db,raw,platform){
 if(typeof raw!=="string"||raw.length>131072)throw Error("Routine file too large.");
 const file=JSON.parse(raw);
 if(!file||file.format!=="finch.routines.1"||!Array.isArray(file.routines)||!file.routines.length||file.routines.length>200)throw Error("Expected 1–200 Finch routines.");
 const next={skills:db.skills.slice()},added=[];
 for(const obj of file.routines){
  if(!obj||typeof obj.key!=="string"||!Array.isArray(obj.steps)||!obj.steps.every(x=>typeof x==="string")||
     !Number.isFinite(obj.q)||Math.abs(obj.q)>1||!Number.isSafeInteger(obj.runs)||obj.runs<0)throw Error("Invalid routine.");
  if(!obj.key.trim()||obj.key!==F.norm(obj.key)||/[\x00-\x1f\u202a-\u202e\u2066-\u2069]/u.test(obj.key))throw Error("Invalid phrase.");
  const steps=obj.steps;
  F.validate(steps,platform);
  if(next.skills.some(s=>s.key===obj.key&&s.steps.join()===steps.join()))continue;
  F.teach(next,obj.key,steps,platform);
  const s=next.skills.at(-1);s.q=obj.q;s.runs=obj.runs;added.push(s);
 }
 return added;
}
function snapshot(raw){
 if(typeof raw!=="string"||raw.length>524288)throw Error("Snapshot too large.");
 const obj=JSON.parse(raw);
 if(!obj||obj.format!=="finch.screen.1"||!["Windows","Linux","macOS","Android","iOS"].includes(obj.source)
    ||!Array.isArray(obj.controls)||!obj.controls.length||obj.controls.length>150)throw Error("Expected a Finch native snapshot.");
 const controls=obj.controls.map(c=>{
  if(!c||c.scope!==obj.source||!["button","tab","menu","checkbox","radio","switch","link"].includes(c.role)||
     typeof c.name!=="string"||!c.name.trim()||c.name.length>120||typeof c.id!=="string"||c.id.length>120||
     c.visible!==true||typeof c.enabled!=="boolean"||c.secure||c.password)throw Error("Unsupported or sensitive control.");
  return {scope:c.scope,role:c.role,id:c.id,name:c.name,enabled:c.enabled,visible:true};
 });
 return {source:obj.source,controls};
}
const api={snapshot,node,scan,target,resolve,locate,pack,unpack};
if(typeof module!=="undefined")module.exports=api;else root.Perception=api;
})(globalThis);
