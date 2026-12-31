"use strict";
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const html=fs.readFileSync("Browser/popup.html","utf8");
class Element{
 constructor(){this.children=[];this.selectedIndex=0;this.textContent="";this._value=""}
 get value(){return this.children.length?this.children[this.selectedIndex].textContent:this._value}
 set value(v){if(this.children.length)this.selectedIndex=this.children.findIndex(c=>c.textContent===v);else this._value=v}
 replaceChildren(){this.children=[];this.selectedIndex=0}
 append(el){this.children.push(el)}
}
(async()=>{
 const e=Object.fromEntries([...html.matchAll(/id="(\w+)"/g)].map(m=>[m[1],new Element()]));
 const document={getElementById:id=>e[id],createElement:()=>new Element()};
 let db={},url="https://test.invalid/form?private=excluded",calls=[];
 const chrome={runtime:{id:"a".repeat(32),sendMessage:async()=>({ok:true,command:"Reading with Mars"})},tabs:{query:async()=>[{id:1,url}]},storage:{local:{get:async()=>structuredClone(db),set:async v=>{db=structuredClone(v)}}},
 scripting:{executeScript:async({args,target})=>{
  const r=args[0];calls.push(r.mode);
  if(r.mode!=="scan")assert.equal(target.documentIds[0],"d");
  const result=r.mode==="scan"?{scope:"https://test.invalid/form",items:[{kind:"search",label:"Topic",id:"q",value:true}]}:
    r.mode==="preview"?{before:[true]}:r.mode==="apply"?{changed:true}:{verified:true};
  return [{result,documentId:"d"}];
 }}};
 const c=vm.createContext({document,chrome,structuredClone,setTimeout:fn=>setImmediate(fn),confirm:()=>true});
 for(const file of ["fields","popup"])vm.runInContext(fs.readFileSync("Browser/"+file+".js","utf8"),c);
 await e.scan.onclick();await e.add.onclick();e.title.value="Reading";e.query.value="DO NOT SAVE";
 await e.save.onclick();assert.equal(db.plans.length,1);assert.ok(!JSON.stringify(db).includes("DO NOT SAVE"));assert.ok(!JSON.stringify(db).includes("private"));
 await e.reset.onclick();await e.load.onclick();assert.equal(e.query.value,"");
 e.query.value="fresh";await e.preview.onclick();assert.equal(e.review.hidden,false);
 await e.run.onclick();assert.equal(calls.join(),"scan,preview,apply,verify");
 await e.take.onclick();assert.equal(e.query.value,"Mars");assert.equal(e.review.hidden,false);
 assert.equal(calls.at(-1),"preview");assert.equal(calls.filter(c=>c==="apply").length,1);
 e.request.value="Unknown: invalid";await e.resolve.onclick();assert.equal(e.review.hidden,true);
 e.request.value="reading: new text";await e.resolve.onclick();assert.equal(e.query.value,"new text");
 assert.ok(!JSON.stringify(db).includes("new text"));
 await e.preview.onclick();url+="&changed=1";await e.run.onclick();
 assert.equal(calls.filter(x=>x==="apply").length,1);assert.match(e.msg.textContent,/tab changed/);
 console.log("Extension popup save/load, redaction, tab binding and review passed.");
})();
