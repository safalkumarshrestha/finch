const assert=require("node:assert/strict"),D=require("../Portable/discovery"),F=require("../Portable/engine");
const db=F.initial(),t=D.tracker();
function trace(steps,text="Private text"){
 return [{mode:"voice",spec:{actions:steps,text}},{kind:"verified",verified:steps.length,log:steps.map(action=>({action,state:"Verified"}))}];
}
let i=0;
function teach(actions,n=1){
 while(n--)t.observe(...trace(actions,"example "+(++i)));
}
for(const action of ["note","task","priority"])t.observe(...trace([action],"one example"));
assert.equal(t.summary().total,1);
assert.equal(t.predict(db,...trace(["note"])),null);
t.clear();
const note=trace(["note"]),predict=()=>t.predict(db,...note);
assert.equal(predict(),null);
teach(["note","task"]);assert.equal(predict(),null);
teach(["note","task"]);
const first=predict();
assert.deepEqual(first.next.spec.actions,["task"]);
assert.equal(first.next.mode,"voice");
assert.equal(first.next.payload,"Private text");
assert.ok(first.confidence>.6);
assert.equal(t.predict(db,{...note[0],predicted:true},note[1]),null);
assert.equal(t.predict(db,{...note[0],visual:{}},note[1]),null);
assert.equal(t.predict(db,note[0],{...note[1],kind:"stopped"}),null);
assert.ok(!JSON.stringify(t.snapshot()).includes("Private text"));
db.tasks=[{text:"Private text",priority:false,done:false}];assert.equal(predict(),null);
db.tasks=[];teach(["note","task"],2);assert.ok(predict().confidence>first.confidence);
teach(["note","priority"],4);assert.equal(predict(),null);
teach(["note","priority"],5);assert.deepEqual(predict().next.spec.actions,["task","priority"]);
db.tasks=[{text:"Private text",priority:true,done:false}];assert.equal(predict(),null);
db.tasks[0].priority=false;assert.deepEqual(predict().next.spec.actions,["priority"]);
db.tasks[0].done=true;assert.equal(predict(),null);
t.clear();teach(["task","note"],2);
assert.ok(t.predict(db,...trace(["task"])));
db.notes.push("Private text");assert.equal(t.predict(db,...trace(["task"])),null);
db.notes=[];t.dismiss(["task","note"]);assert.equal(t.predict(db,...trace(["task"])),null);
t.unhide();teach(["note","priority"],40);assert.equal(t.predict(db,...trace(["task"])),null);
console.log("Next action support, conflict, habit shift, drift, hidden and duplicate checks passed.");
