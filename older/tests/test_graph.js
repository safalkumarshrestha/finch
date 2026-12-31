const assert=require("node:assert/strict"),D=require("../Portable/discovery"),F=require("../Portable/engine");
const db=F.initial(),t=D.tracker();
F.teach(db,"capture",["task","note"],{});
F.teach(db,"memo",["note"],{});
F.teach(db,"outside",["note","map"],{});
const before=JSON.stringify(db);
function history(n,m=0){
 const events=Array.from({length:n+m},(_,i)=>({key:i<n?"note,priority":"note,task",session:1,text:"Private content"}));
 t.restore({version:1,hidden:[],events});return t.graph(db);
}
assert.equal(history(2).ideas.length,0);
const g=history(3);
assert.equal(g.links.length,1);
assert.deepEqual(g.ideas[0].steps,["task","note","priority"]);
assert.equal(g.ideas[0].count,3);
assert.equal(g.ideas[0].name,"capture");
assert.ok(!JSON.stringify(g).includes("Private"));
assert.ok(!JSON.stringify(g).includes("outside"));
assert.equal(JSON.stringify(db),before);
assert.equal(history(4,4).ideas.length,0);
history(6);const u=D.tracker();u.restore(t.snapshot());
assert.deepEqual(t.graph(db),u.graph(db));
t.dismiss(["task","note","priority"]);assert.equal(t.graph(db).ideas.length,0);
t.unhide();t.dismiss(["note","priority"]);assert.equal(t.graph(db).edges,0);
t.unhide();
F.teach(db,"extended",["task","note","priority"],{});
assert.equal(t.graph(db).ideas.length,0);
t.clear();assert.equal(t.graph(db).edges,0);
console.log("Graph transfer, ambiguity, privacy, reload, exclusions and opt-out passed.");
