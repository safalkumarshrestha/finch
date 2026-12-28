(function(root){
"use strict";
const F=typeof module!=="undefined"?require("./engine"):root.Finch;
const policy=typeof module!=="undefined"?require("./policy"):root.FinchPolicy;
// Small transparent English concept dictionary plus character and word features.
const groups=[
 "travel trip trips outing journey vacation holiday getaway tour excursion",
 "idea ideas brainstorm inspiration suggestion suggestions",
 "map maps navigate navigation route directions locate location places place destination",
 "note notes memo memos remember jot record capture log write save document",
 "task tasks todo todos reminder reminders checklist chores assignment assignments",
 "urgent important priority prioritize prioritise asap critical flag",
 "complete completed finish finished done resolve resolved close",
 "search lookup research explore browse google discover investigate",
 "internet web online websites website",
 "draft compose prepare create make",
 "email emails mail message messages correspondence inbox",
 "copy clipboard duplicate",
 "morning sunrise breakfast daily",
 "night evening bedtime sunset",
 "weekly week weeks",
 "meeting meetings call calls conference standup",
 "work office desk business workplace professional",
 "project projects",
 "study studies learning learn school education homework revise revision",
 "article articles reading read books book library",
 "money budget spending expenses expense finance financial cost costs",
 "calculator calculate maths math arithmetic computation numbers",
 "files folder folders file explorer directory directories",
 "editor notepad editing edit",
 "shortcut shortcuts automation automate",
 "fitness gym exercise workout training",
 "shopping shop groceries grocery purchases buy",
 "food meal meals dinner lunch recipes recipe cooking",
 "fast quick quickly rapid instant",
 "plan planning plans schedule scheduling agenda",
 "open launch start begin",
 "desktop computer pc"
];
const vocab=new Map();
for(const group of groups){
 const words=group.split(" ");
 for(const word of words)vocab.set(word,words[0]);
}
const ignore=new Set("a an the to from on my your in and is at with for of me please can you could would i want need find routine routines skill skills show that it this some".split(" "));
function terms(text){
 return (text.toLowerCase().normalize("NFKC").match(/[\p{L}\p{N}]+/gu)||[]).filter(w=>!ignore.has(w));
}
function concept(w){return vocab.get(w)||w}
function vector(text,steps=[]){
 const values=new Map();
 function add(tag,weight){
  let h=2166136261;
  for(const c of tag)h=Math.imul(h^c.charCodeAt(0),16777619);
  h^=h>>>16;
  const i=h&1023;
  values.set(i,(values.get(i)||0)+weight*(h<0?-1:1));
 }
 function encode(s,weight){
  for(const w of new Set(terms(s))){
   add("meaning/"+concept(w),weight*1.65);
   add("word/"+w,weight*.74);
   const t="^"+w+"$";
   for(let i=0;i+2<t.length;i++)add("tri/"+t.slice(i,i+3),weight*.42/Math.sqrt(w.length));
  }
 }
 encode(text,1);
 for(const a of steps)encode(F.labels[a]||"",.52);
 const size=Math.hypot(...values.values())||1;
 for(const [i,v] of values)values.set(i,v/size);
 return values;
}
function similarity(a,b){
 let sum=0;
 if(a.size>b.size)[a,b]=[b,a];
 for(const [i,v] of a)sum+=v*(b.get(i)||0);
 return sum;
}
const order=(a,b)=>b.score-a.score||a.id-b.id;
// Deterministic HNSW with bounded neighbor lists and best-first layer search.
class HNSW{
 constructor(m=8,ef=48){
  this.m=m;this.ef=ef;this.nodes=[];this.entry=-1;this.seed=73531;
 }
 level(){
  let l=0;
  while(l<12){
   this.seed=(Math.imul(this.seed,1664525)+1013904223)>>>0;
   if(this.seed/4294967296>=1/this.m)break;
   l++;
  }
  return l;
 }
 layer(q,start,l,limit){
  const seen=new Set(),todo=[],best=[];
  const visit=id=>{
   if(seen.has(id))return;
   seen.add(id);
   const hit={id,score:similarity(q,this.nodes[id].v)};
   if(best.length===limit&&order(hit,best.at(-1))>=0)return;
   best.push(hit);best.sort(order);if(best.length>limit)best.pop();
   todo.push(hit);
  };
  for(const id of start)visit(id);
  while(todo.length){
   todo.sort(order);const hit=todo.shift();
   if(best.length===limit&&order(hit,best.at(-1))>0)break;
   for(const id of this.nodes[hit.id].links[l])visit(id);
  }
  return best;
 }
 // Keep paths to other clusters when pruning dense neighborhoods.
 select(near,cap){
  const keep=[],rest=[];
  for(const hit of near){
   if(keep.some(j=>similarity(this.nodes[j].v,this.nodes[hit.id].v)>hit.score))rest.push(hit.id);
   else keep.push(hit.id);
   if(keep.length===cap)break;
  }
  return keep.concat(rest.slice(0,cap-keep.length));
 }
 insert(v){
  const level=this.level(),id=this.nodes.length;
  const node={v,links:Array.from({length:level+1},()=>[])};
  this.nodes.push(node);
  if(this.entry<0){this.entry=id;return}
  let ep=[this.entry],top=this.nodes[this.entry].links.length-1;
  for(let l=top;l>level;l--)ep=[this.layer(v,ep,l,1)[0].id];
  for(let l=Math.min(top,level);l>=0;l--){
   const near=this.layer(v,ep,l,this.ef);
   ep=near.map(r=>r.id);
   const cap=l?this.m:this.m*2;
   node.links[l]=this.select(near,this.m);
   for(const other of node.links[l]){
    const n=this.nodes[other];
    n.links[l].push(id);
    if(n.links[l].length>cap)n.links[l]=this.select(n.links[l].map(j=>({id:j,score:similarity(n.v,this.nodes[j].v)})).sort(order),cap);
   }
  }
  if(level>top)this.entry=id;
 }
 search(q,k=5,ef=this.ef){
  if(k<=0)return [];
  if(this.entry<0)return this.exact(q,k);
  let ep=[this.entry];
  for(let l=this.nodes[this.entry].links.length-1;l>0;l--)ep=[this.layer(q,ep,l,1)[0].id];
  return this.layer(q,ep,0,Math.max(ef,k)).slice(0,k);
 }
 exact(q,k=5){return this.nodes.map((n,id)=>({id,score:similarity(q,n.v)})).sort(order).slice(0,k)}
}
const breadth=128;
class Library{
 constructor(){this.key=null;this.graph=new HNSW()}
 sync(skills){
  const key=JSON.stringify(skills.map(s=>[s.key,s.steps]));
  if(key===this.key)return;
  const graph=new HNSW();
  for(const s of skills){
   const v=vector(s.key,s.steps);
   if(skills.length<=breadth)graph.nodes.push({v,links:[[]]});
   else graph.insert(v);
  }
  this.key=key;this.graph=graph;
 }
 lookup(db,input,platform,mode="text"){
  const cut=input.indexOf(":"),head=(cut<0?input:input.slice(0,cut)).trim().slice(0,128);
  const payload=cut<0?"":input.slice(cut+1).trim();
  if(!head||/\b(not|never|avoid|delete|remove|don't|cancel|stop|without)\b/i.test(head))return [];
  const tokens=terms(head).map(concept);
  if(!tokens.length)return [];
  const skills=db.skills.filter(s=>{try{F.validate(s.steps,platform);return !payload||s.steps.some(a=>!F.native.includes(a))}catch{return false}});
  this.sync(skills);
  const q=vector(head),n=skills.length;
  const hits=n<=breadth?this.graph.exact(q,n):this.graph.search(q,32,breadth);
  const results=[];
  for(const hit of hits){
   const s=skills[hit.id];
   const words=new Set(terms([s.key,...s.steps.map(a=>F.labels[a])].join(" ")).map(concept));
   const shared=[...new Set(tokens.filter(t=>words.has(t)))];
   if(!shared.length||hit.score<.24)continue;
   const preference=policy.rank(db.policy,[s],mode)[0].score;
   results.push({skill:s,payload,shared,similarity:hit.score,score:hit.score+.12*preference});
  }
  return results.sort((a,b)=>b.score-a.score).slice(0,4);
 }
}
const api={HNSW,Library,vector,similarity};
if(typeof module!=="undefined")module.exports=api;else root.FinchSemantic=api;
})(globalThis);
