const assert=require("node:assert/strict"),D=require("../Portable/discovery"),F=require("../Portable/engine"),L=require("../Portable/loop");
const db=F.initial(),demo=D.demonstration(),t=D.tracker();
F.teach(db,"capture",["note"],{});F.teach(db,"track",["task"],{});
async function batch(input){
 const jobs=D.batch(db,"Batch "+input,"text",{});
 const {outcomes,message}=await D.runBatch(jobs,{read:()=>db,observe(){},write:(a,s)=>L.apply(db,a,s),pause:async()=>{},stopped:()=>false,report(){}});
 assert.equal(message,null);
 for(const {job,result} of outcomes){t.observe(job,result);demo.observe(job,result)}
 return outcomes;
}
(async()=>{
 demo.start();
 const first=await batch("capture: Private text | track: Private text");
 assert.deepEqual(demo.finish(),["note","task"]);
 assert.equal(t.suggestions(db).length,0);
 for(const text of ["A","B"])await batch("capture: "+text+" | track: "+text);
 for(const text of ["C","D"])await batch("track: "+text+" | capture: "+text);
 assert.deepEqual(t.suggestions(db),[{steps:["note","task"],count:3},{steps:["task","note"],count:2}]);
 t.dismiss(["note","task"]);assert.equal(t.suggestions(db).length,1);
 F.teach(db,"reverse",["task","note"],{});assert.equal(t.suggestions(db).length,0);
 demo.start();await batch("capture: E | track: F");assert.throws(()=>demo.finish());
 demo.start();await batch("capture: G | capture: G");assert.throws(()=>demo.finish());
 const {job,result}=first[0];
 for(const [p,r] of [[{...job,resumed:true},result],[job,{...result,kind:"stopped"}],[job,{...result,verified:0}],[{...job,visual:{}},result]]){
  demo.start();demo.observe(p,r);assert.equal(demo.state().active,false);
 }
 demo.start();await batch("capture: H | track: H | prioritize: H");
 assert.deepEqual(demo.state().steps,["note","priority"]);
 demo.clear();assert.throws(()=>demo.finish());
 t.clear();assert.equal(t.suggestions(db).length,0);
 console.log("Demonstration, composition, ranking, dismissal and invalid traces passed.");
})();
