const assert=require("node:assert/strict"),F=require("../Portable/engine.js"),L=require("../Portable/policy.js");
const clone=x=>JSON.parse(JSON.stringify(x));
const db=F.initial(),tasks=[];
for(let i=0;i<8;i++){
 const name=["trip","office","memo","commute","day plan","project","idea","research"][i];
 F.teach(db,name,["note"],{});
 F.teach(db,name,["search"],{});
 for(const mode of ["text","voice"])tasks.push({name,mode,choice:(i+Number(mode==="voice"))%2});
}
function correct(db){
 return tasks.filter(t=>F.parse(db,t.name+": secret payload",t.mode).steps[0]===["note","search"][t.choice]).length;
}
console.log("Before",correct(db));
for(const {name,mode,choice} of tasks){
 const s=db.skills.filter(s=>s.key===name)[choice];
 L.train(db,s,mode,1,true);
}
console.log("After reload",correct(clone(db)));
assert.equal(correct(clone(db)),16);
assert.ok(!JSON.stringify(db.policy).includes("secret payload"));
const saved=clone(db);
const p=F.parse(db,"trip: hidden text");
L.train(db,p.choices[1].skill,"text",1,true);
assert.equal(F.parse(db,"trip: x").steps[0],"search");
assert.equal(correct(db),15);
L.undo(db);assert.deepEqual(db.policy,saved.policy);
assert.equal(correct(db),16);
const fresh=F.initial();
F.teach(fresh,"draft",["note"],{});
F.teach(fresh,"draft",["email"],{});
const first=F.parse(fresh,"draft hello");
F.rate(first,-1,fresh);
assert.equal(F.parse(fresh,"draft hello").steps[0],"email");
assert.ok(fresh.policy.w.some(Number.isFinite));
assert.equal(fresh.policy.w.length+fresh.policy.b.length+fresh.policy.v.length+1,L.parameters);
assert.ok(!JSON.stringify(fresh.policy).includes("hello"));
L.undo(fresh);
assert.equal(first.skill.runs,0);
assert.equal(F.parse(fresh,"draft hello").steps[0],"note");
assert.throws(()=>L.undo(fresh));
const mixed=F.initial();
F.teach(mixed,"work",["editor"],{desktop:true});
F.teach(mixed,"work",["note"],{});
assert.deepEqual(F.parse(mixed,"work: hello","text",{}).steps,["note"]);
assert.deepEqual(F.parse(mixed,"work","text",{desktop:true}).steps,["editor"]);
assert.throws(()=>F.parse(mixed,"work","text",{}));
const bounded=F.initial();
for(let i=0;i<72;i++){
 F.teach(bounded,"task"+i,["note"],{});
 F.rate(F.parse(bounded,"task"+i+": sample"),1,bounded);
}
assert.equal(bounded.policy.memory.length,L.capacity);
console.log("Feedback, undo, compatibility, privacy and replay bounds passed.");
