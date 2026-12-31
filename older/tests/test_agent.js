const assert=require("node:assert/strict"),A=require("../Portable/agent"),F=require("../Portable/engine"),R=require("../Portable/runtime");
(async()=>{
 const db=F.initial(),profiles=["Android","iPhone","Windows","Macintosh","Linux"];
 F.teach(db,"trip idea",["note"],{});
 const before=JSON.stringify(db);
 for(const ua of profiles){
  const device=R.environment({userAgent:ua,clipboard:{writeText(){}}},true,false);
  const agent=A.create(device);
  const calls=[],ports={copy:t=>calls.push(t),launch:a=>calls.push(a),link:(a,url)=>{calls.push(url);return true}};
  const prepare=(t,mode="text")=>agent.prepare(db,t,mode).plan;
  const voice=prepare("trip idea: Lake","voice"),typed=prepare("trip idea: Lake");
  assert.deepEqual(typed.spec,voice.spec);
  assert.equal(agent.bind(voice).learn,true);
  assert.equal(agent.suggest(db,"vacation inspiration","text")[0].skill.key,"trip idea");
  assert.equal(agent.prepare(db,"Batch save note: Lake | add task: Lake","voice").jobs.length,2);
  const map=agent.bind(prepare("Map: New York"));
  assert.equal(map.learn,false);
  assert.deepEqual(calls,[]);
  await assert.rejects(map.dispatch("map","wrong",ports));
  await assert.rejects(map.dispatch("copy","New York",ports));
  assert.deepEqual(calls,[]);
  await map.dispatch("map","New York",ports);
  assert.match(calls.pop(),device.android?/^intent:/:device.apple?/maps.apple/:/google.com/);
  const edit=prepare("copy: draft"),bound=agent.bind(edit);
  await bound.dispatch("copy","draft",ports);assert.equal(calls.pop(),"draft");
  edit.spec.text="changed";assert.throws(bound.check);
  if(device.desktop){
   const settings=prepare("Desktop settings select Layout","voice");
   assert.equal(prepare("Finch, show grid and hide tips").payload,"show grid and hide tips");
   const routed=agent.bind(settings);
   assert.equal(settings.payload,"select Layout");
   assert.equal(routed.learn,false);
   let received;
   await routed.dispatch("controls",settings.payload,{launch:(action,request)=>{received=[action,request]}});
   assert.deepEqual(received,["controls","select Layout"]);
   await assert.rejects(routed.dispatch("controls","other",ports));
   const calc=agent.bind(prepare("open calculator"));
   await calc.dispatch("calc","",ports);assert.equal(calls.pop(),"calc");
   device.desktop=false;await assert.rejects(calc.dispatch("calc","",ports));
  }else assert.throws(()=>prepare("open calculator"));
  assert.equal(calls.length,0);
  const success={job:typed,result:{kind:"verified",verified:1}};
  assert.equal(A.rewards([success,success]).size,1);
  assert.equal(A.rewards([success,{job:typed,result:{kind:"stopped"}}]).size,0);
  assert.equal(A.rewards([{job:{...typed,resumed:true},result:success.result}]).size,0);
 }
 assert.equal(JSON.stringify(db),before);
 console.log("Shared agent routing, voice/text parity, device changes and reward gates passed.");
})();
