// Single-layer softmax classifier over Finch's sparse concept and word features.
(function(root){
"use strict";
const S=typeof module!=="undefined"?require("./semantic"):root.FinchSemantic;
const seeds={
 note:["write this down","keep a record","make a memo","capture this idea","save my thoughts","jot this","record this","take notes","log this"],
 task:["put this on my list","give me a reminder","add to my checklist","make a todo","create a task","remember to do","track this chore","add a reminder"],
 priority:["mark as important","move to the top","give highest priority","flag this task","make this urgent","critical reminder","handle first","high priority"],
 done:["mark as finished","cross this off","close this task","already done","mark complete","check this off","resolve task","finished this"]
};
const actions=Object.keys(seeds);
function split(input){
 const m=/:|\s+with\s+/i.exec(input);
 if(!m||input.length>4000)return null;
 const phrase=input.slice(0,m.index).trim().toLowerCase().replace(/\s+/g," ");
 const payload=input.slice(m.index+m[0].length).trim();
 if(!payload||!phrase||phrase.length>64||/\b(no|not|never|stop|cancel|without|avoid|delete|remove|don['’]?t|do not|skip|except|instead|then|and|or)\b/i.test(phrase))return null;
 return {phrase,payload};
}
function train(saved){
 const examples=[];
 for(const [a,lines] of Object.entries(seeds))for(const text of lines)examples.push([S.vector(text),actions.indexOf(a)]);
 for(const {phrase,action} of saved)examples.push([S.vector(phrase),actions.indexOf(action)]);
 const w=actions.map(()=>new Float32Array(1024));
 function predict(x){
  const logits=w.map(row=>{let z=0;for(const [i,v] of x)z+=row[i]*v;return Math.exp(z)});
  const total=logits.reduce((a,b)=>a+b,0);
  return logits.map(v=>v/total);
 }
 for(let epoch=0;epoch<18;epoch++){
  for(const [x,y] of examples){
   const prob=predict(x);
   for(let j=0;j<w.length;j++){
    const delta=.7*((j===y?1:0)-prob[j])/(1+epoch*.08);
    for(const [i,v] of x)w[j][i]+=delta*v;
   }
  }
 }
 return x=>{
  const scores=predict(x),[a,b]=[0,1,2,3].sort((i,j)=>scores[j]-scores[i]);
  const support=examples.some(([v,y])=>y===a&&S.similarity(x,v)>=.32);
  return support&&scores[a]>.53&&scores[a]-scores[b]>.18?actions[a]:null;
 };
}
function create(){
 let key,model;
 return (db,input)=>{
  const data=split(input);if(!data)return null;
  const saved=db.expressions||[],exact=saved.find(e=>e.phrase===data.phrase);
  if(exact)return {...data,action:exact.action,learned:true};
  const next=JSON.stringify(saved);
  if(key!==next){model=train(saved);key=next}
  return {...data,action:model(S.vector(data.phrase)),learned:false};
 };
}
function remember(db,phrase,action){
 if(!actions.includes(action)||split(phrase+": x")?.phrase!==phrase)throw Error("Invalid expression.");
 const other=(db.expressions||[]).filter(e=>e.phrase!==phrase);
 if(other.length>=32)throw Error("Remove an expression in Teach before adding another.");
 db.expressions=[...other,{phrase,action}];
}
const api={actions,create,split,remember};
if(typeof module!=="undefined")module.exports=api;else root.FinchIntent=api;
})(globalThis);
