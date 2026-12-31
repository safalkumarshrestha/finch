const assert=require("node:assert/strict"),F=require("../Portable/engine"),L=require("../Portable/policy"),R=require("../Portable/runtime");
const db=F.initial(),cases=[];
for(let i=0;i<40;i++){
 const name="routine "+i;
 for(const action of ["note","task"])F.teach(db,name,[action],{});
 for(const mode of ["text","voice"]){
  const chosen=db.skills[2*i+((i+Number(mode==="voice"))%2)];
  L.train(db,chosen,mode,1,true);
  cases.push([name,mode,chosen.steps[0]]);
 }
}
const count=d=>cases.filter(([name,mode,a])=>F.parse(d,name+": private",mode).steps[0]===a).length;
const reload=JSON.parse(JSON.stringify(db));
assert.equal(db.policy.memory.length,64);
assert.ok(!db.policy.memory.some(e=>e.key==="routine 0"));
console.log("Continual preference retention after reload",count(reload),"/",cases.length);
assert.equal(count(reload),80);
assert.equal(db.policy.winners.length,80);
const result=L.refine(db);
assert.ok(result&&result.after<result.before);
assert.equal(count({...db,policy:result.policy}),80);
assert.ok(!JSON.stringify(db.policy).includes("private"));
R.checkpoint(db,"before");
L.train(db,db.skills[1],"text",1,true);
assert.equal(count(db),79);
L.undo(db);
assert.equal(count(db),80);
L.train(db,db.skills[1],"text",1,false,true);
assert.equal(count(db),80);
assert.equal(db.skills[1].q,.12);
assert.equal(db.policy.verifiedUpdates,1);
assert.equal(db.policy.memory.at(-1).reward,.6);
L.forget(db.policy,db.skills[0]);
assert.ok(!db.policy.winners.some(e=>e.key==="routine 0"&&e.mode==="text"));
R.restore(db,0,{});
assert.equal(count(db),80);
assert.equal(db.policy.verifiedUpdates,0);
// Upgrade an older policy without a separate preference record.
delete db.policy.winners;
const retained=db.policy.memory.filter(e=>e.reward>0);
L.train(db,db.skills[0],"text",1,true);
assert.ok(db.policy.winners.length>=retained.length);
console.log("Replay, correction, undo, automatic feedback, deletion, restore and migration passed.");
