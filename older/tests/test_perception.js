const assert=require("node:assert/strict"),F=require("../Portable/engine.js"),P=require("../Portable/perception.js");
const db=F.initial();
F.teach(db,"trip idea",["note","map"],{});
F.rate(F.parse(db,"trip idea: private input"),1);
db.notes.push("secret");
const raw=JSON.stringify(P.pack(db));
assert.ok(!raw.includes("private input")&&!raw.includes("secret"));
const roles=["Button","android.widget.Button","XCUIElementTypeButton","AXButton","push button"];
let transfers=0;
for(const role of roles){
 const rows=["map","note"].map(id=>({el:{dataset:{intent:id}},control:P.node({scope:"controls",role,enabled:true,visible:true,id,name:F.labels[id]})}));
 for(const source of roles){
  const t=P.node({scope:"controls",role:source,id:"note",name:"Save note",enabled:true,visible:true});
  assert.equal(P.resolve(t,rows.map(r=>r.control)).id,"note");
  transfers++;
 }
 const dest=F.initial();
 dest.skills=P.unpack(dest,raw,{});
 assert.deepEqual(dest.skills,db.skills);
 assert.equal(P.unpack(dest,raw,{}).length,0);
 const plan=F.parse(dest,"trip idea: test");
 assert.deepEqual(P.locate(plan.steps,rows).map(r=>r.control.id),["note","map"]);
 const t=P.target("note");
 for(const change of [{visible:false},{enabled:false},{scope:"other"},{name:"Delete"},{role:"field"}]){
  assert.throws(()=>P.resolve(t,[{...rows[1].control,...change}]));
 }
 assert.throws(()=>P.resolve(t,[rows[1].control,rows[1].control]),/Ambiguous/);
 assert.throws(()=>P.resolve(t,[{...rows[1].control,id:"a"},{...rows[1].control,id:"b"}]),/Ambiguous/);
 assert.throws(()=>P.locate(["note"],[{...rows[1],el:{dataset:{intent:"email"}}}]));
}
for(const patch of [{steps:["run code"]},{steps:["files"]},{steps:["map","note"]},{q:2},{key:""},{runs:-1}]){
 const file=JSON.parse(raw);file.routines.push({...file.routines[0],...patch});
 const out=F.initial();assert.throws(()=>P.unpack(out,JSON.stringify(file),{}));assert.equal(out.skills.length,0);
}
assert.equal(P.node({role:"entry",password:true,name:"secret"}).name,"");
console.log(transfers,"synthetic role pairs passed. Transfer, rejection and privacy checks passed.");
const existing=F.initial();
F.teach(existing,"trip idea",["search"],{});
const extra=P.unpack(existing,raw,{});
assert.equal(extra.length,1);
assert.equal(existing.skills.length,1);
assert.deepEqual(existing.skills[0].steps,["search"]);
assert.deepEqual(extra[0].steps,["note","map"]);
for(const source of ["Windows","Linux","macOS","Android","iOS"]){
 const c={role:"button",scope:source,id:"1",name:"Open",visible:true,enabled:true};
 const input=over=>JSON.stringify({format:"finch.screen.1",source,controls:[{...c,...over}]});
 assert.deepEqual(P.snapshot(input({})).controls,[c]);
 for(const patch of [{password:true},{visible:false},{scope:"bad"},{role:"field"},{name:""}])assert.throws(()=>P.snapshot(input(patch)));
}
