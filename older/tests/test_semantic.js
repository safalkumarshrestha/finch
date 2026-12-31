const S=require("../Portable/semantic"),F=require("../Portable/engine"),assert=require("node:assert/strict");
const db=F.initial(),lib=new S.Library(),desktop={desktop:true};
const examples=[
 ["trip idea",["note","map"],"vacation inspiration"],
 ["morning tasks",["task"],"daily checklist"],
 ["work email",["email"],"office correspondence"],
 ["urgent tasks",["priority"],"important reminder"],
 ["meeting notes",["note"],"conference memo"],
 ["weekly expenses",["calc"],"week spending"],
 ["fitness plan",["task"],"workout schedule"],
 ["reading list",["search"],"book library"],
 ["meal ideas",["note"],"dinner inspiration"],
 ["shopping notes",["note"],"groceries memo"]
];
for(const [key,steps] of examples)F.teach(db,key,steps,desktop);
let hit=0;
for(const [key,,q] of examples){
 const result=lib.lookup(db,q+": Private data",desktop);
 if(key==="weekly expenses"){assert.ok(result.every(r=>r.skill.key!==key))}
 else assert.equal(result[0].payload,"Private data");
 if(lib.lookup(db,q,desktop)[0]?.skill.key===key)hit++;
}
console.log("Top-1 synonym examples:",hit,"/",examples.length);
assert.ok(hit>=9);
assert.ok(!lib.key.includes("Private data"));
assert.equal(lib.lookup(db,"not urgent",desktop).length,0);
assert.equal(lib.lookup(db,"completely unrelated zebras",desktop).length,0);
assert.ok(lib.lookup(db,"week spending",{}).every(x=>x.skill.key!=="weekly expenses"));
db.skills.shift();
assert.ok(lib.lookup(db,"vacation inspiration",desktop).every(x=>x.skill.key!=="trip idea"));
const d=F.initial();
F.teach(d,"meeting notes",["note"],{});
F.teach(d,"conference notes",["note"],{});
const q="call memo",first=lib.lookup(d,q,{})[0].skill;
F.rate(F.parse(d,first.key+": sample"),-1,d);
assert.notEqual(lib.lookup(d,q,{})[0].skill,first);
const graph=new S.HNSW();
const queries=[];
for(let i=0;i<320;i++){
 const [name,steps,phrase]=examples[i%examples.length];
 graph.insert(S.vector(name+" group "+Math.floor(i/10),steps));
 if(i%3===0)queries.push(S.vector(phrase+" group "+Math.floor(i/10)));
}
assert.ok(graph.nodes[graph.entry].links.length>1);
let count=0;
for(const query of queries){
 const exact=new Set(graph.exact(query,5).map(h=>h.id));
 for(const h of graph.search(query,5,128))if(exact.has(h.id))count++;
}
console.log("HNSW recall@5:",count,"/",queries.length*5);
assert.ok(count/(queries.length*5)>=.9);
const big=F.initial();
for(let i=0;i<150;i++)F.teach(big,"shopping notes "+i,["note"],desktop);
F.teach(big,"trip idea",["note","map"],desktop);
assert.equal(lib.lookup(big,"vacation inspiration: Pokhara",desktop)[0]?.skill.key,"trip idea");
assert.ok(lib.graph.entry>=0);
big.skills.pop();
assert.equal(lib.lookup(big,"vacation inspiration: Pokhara",desktop).length,0);
