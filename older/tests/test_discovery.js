const assert=require("node:assert/strict"),D=require("../Portable/discovery"),F=require("../Portable/engine"),L=require("../Portable/loop");
function fixture(){
 const db=F.initial();
 const io={read:()=>db,write:(a,t)=>L.apply(db,a,t),observe:()=>{},report:()=>{},stopped:()=>false,pause:async()=>{},dispatch:()=>{throw Error("unexpected handoff")}};
 const preview=input=>{
  const p=D.parse(db,input,"text",{});
  p.spec=L.compile(p,db,{});
  return p;
 };
 return {db,io,preview};
}
(async()=>{
 const f=fixture();
 for(const [q,expected] of [
  ["Could you please jot down Call Sam",["note"]],
  ["Please, add a high priority task: Call Sam",["task","priority"]],
  ["Make a note and flag as urgent: Call Sam",["note","task","priority"]],
  ["Can you create a task then write down Call Sam",["task","note"]],
  ["put on my list: Call Sam",["task"]],
  ["Jot down and then prioritise it: Call Sam",["note","task","priority"]]
 ]){
  const p=f.preview(q);
  assert.equal(p.payload,"Call Sam");
  assert.deepEqual(p.spec.actions,expected);
 }
 assert.deepEqual(f.db,F.initial());
 assert.equal(f.preview("save note: Tea and coffee: 4").payload,"Tea and coffee: 4");
 assert.throws(()=>f.preview("Please check off: Call Sam"),/missing/);
 assert.throws(()=>f.preview("delete all tasks"));
 assert.throws(()=>D.explore(f.db,"x",["map"]));
 F.teach(f.db,"shopping list",["note"],{});
 assert.equal(f.preview("Could you please shopping list: Apples").skill.key,"shopping list");
 assert.deepEqual(D.near(f.db,"shoppign list: tea"),["shopping list"]);
 assert.deepEqual(D.near(f.db,"delete everything: tea"),[]);
 assert.throws(()=>f.preview("shoppign list: tea"));
 F.teach(f.db,"jot down",["task"],{});
 assert.deepEqual(f.preview("jot down: homework").steps,["task"]);
 const track=D.tracker();
 for(const text of ["first private","second private"]){
  for(const action of ["note down","make it urgent"]){
   const p=f.preview(action+": "+text);
   const result=await L.execute(p.spec,f.io);
   track.observe(p,result);
  }
 }
 assert.deepEqual(track.suggestions(f.db),[{steps:["note","priority"],count:2}]);
 assert.ok(!JSON.stringify(track.suggestions(f.db)).includes("private"));
 track.clear();assert.deepEqual(track.suggestions(f.db),[]);
 const g=fixture();
 const p=g.preview("save note and prioritize: Call Sam");
 let stop=false;
 g.io.pause=async()=>{stop=true};g.io.stopped=()=>stop;
 const interrupted=await L.execute(p.spec,g.io);
 assert.equal(interrupted.kind,"stopped");
 const rest=D.recover(p.spec,interrupted,g.db);
 assert.deepEqual(rest.actions,["task","priority"]);
 const changed=structuredClone(g.db);changed.notes.push("other note");
 assert.equal(D.recover(p.spec,interrupted,changed),null);
 assert.equal(D.recover({...p.spec,actions:["note","map"]},interrupted,g.db),null);
 const result=await L.execute(rest,{...g.io,stopped:()=>false});
 assert.equal(result.kind,"verified");assert.deepEqual(g.db.notes,["Call Sam"]);
 assert.equal(g.db.tasks[0].priority,true);
 assert.equal(g.preview("could you mark as done: Call Sam").steps[0],"done");
 console.log("Variation, simulation, skill discovery, explicit correction and recovery checks passed.");
})();
