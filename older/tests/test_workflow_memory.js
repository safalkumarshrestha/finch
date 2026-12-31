const assert=require("node:assert/strict"),D=require("../Portable/discovery"),F=require("../Portable/engine");
const db=F.initial(),a=["note","task"],b=["task","note"],c=["priority","note"];
let t=D.tracker(),id=0;
function record(actions,text="Secret "+(++id)){
 const job={spec:{actions,text}};
 t.observe(job,{kind:"verified",verified:actions.length,log:actions.map(action=>({action,state:"Verified"}))});
}
function reload(){
 const json=JSON.stringify(t.snapshot());
 assert.ok(!json.includes("Secret"));
 t=D.tracker();t.restore(JSON.parse(json));
}
record(["note"],"Secret");reload();record(["task"],"Secret");
assert.equal(t.summary().total,0);
record(a);reload();record(a);record(b);record(b);
assert.equal(t.summary().sessions,2);
assert.deepEqual(t.suggestions(db)[0].steps,a);
t.dismiss(a);reload();assert.deepEqual(t.suggestions(db),[{steps:b,count:2}]);
t.unhide();assert.equal(t.suggestions(db).length,2);
t.clear();
for(let i=0;i<12;i++)record(a);
for(let i=0;i<10;i++)record(b);
assert.deepEqual(t.suggestions(db)[0].steps,b);
for(let i=0;i<62;i++)record(c);
reload();assert.equal(t.summary().total,64);
assert.deepEqual(t.suggestions(db),[{steps:c,count:62},{steps:b,count:2}]);
t.clear();record(["note","task","priority"]);reload();record(["note","priority"]);
assert.deepEqual(t.suggestions(db),[{steps:["note","priority"],count:2}]);
F.teach(db,"existing",["note","task","priority"],{});
assert.deepEqual(t.suggestions(db),[]);
t.restore({version:1,events:[null,{key:"note,map",session:1},{key:"task,note",session:2,text:"Secret"}],hidden:["bad"]});
assert.equal(t.summary().total,1);reload();
t.clear();reload();assert.equal(t.summary().total,0);
console.log("Persistent workflow privacy, session weighting, habit changes, consolidation and eviction passed.");
