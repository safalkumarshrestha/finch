const assert=require("node:assert/strict"),V=require("../Portable/vision"),vm=require("node:vm"),fs=require("node:fs");
const img={width:400,height:180,data:new Uint8ClampedArray(400*180*4).fill(255)};
function fill(x,y,w,h,value=0){
 for(let j=y;j<y+h;j++)img.data.fill(value,4*(400*j+x),4*(400*j+x+w));
}
for(const x of [20,210]){
 fill(x,40,150,65);fill(x+3,43,144,59,255);
}
const blank=V.describe(img,V.frames(img)[0]);assert.equal(blank,null);
fill(62,57,10,30);fill(80,71,30,8);
fill(250,60,80,10);fill(270,80,40,10);
const items=V.fuse(V.frames(img),[],[]),f=items.map(b=>V.describe(img,b));
assert.equal(items.length,2);
const m=V.targetMemory();
assert.equal(m.rank(items,f).pick,null);
m.teach(f[0],true);
assert.equal(m.rank(items,f).pick,0);
assert.equal(m.rank(items,[f[0],f[0]]).pick,null);
for(const state of ["disabled","ambiguous"])assert.equal(m.rank([{state}],[f[0]]).pick,null);
m.teach(f[1],false);
assert.equal(m.rank(items,[f[1],f[0]]).pick,1);
m.teach(f[0],false);assert.equal(m.rank(items,f).pick,null);
m.clear();assert.equal(m.size,0);
m.teach({...f[0],label:"save"},true);
assert.equal(m.rank([items[0]],[{...f[0],label:"cancel"}]).pick,null);
for(let i=0;i<30;i++)m.teach({...f[0],label:"option "+i},i%2===0);
assert.equal(m.size,12);
// Run the actual viewer on a synthetic canvas with a file-picker stub.
const ctx={putImageData(){},getImageData:()=>img,drawImage(){},fillRect(){},strokeRect(){},fillText(){}};
const el=()=>({children:[],getContext:()=>ctx,replaceChildren(){this.children=[]},value:""});
const elements={},$=key=>elements[key]??=el();
const make=(id,tag,text,click)=>$(id).children.push({text,click});
const env={FinchVision:V,$,make,activeSnapshot:null,navigator:{},document:{createElement:el},
 createImageBitmap:async()=>({...img,close(){}})};
vm.runInNewContext(fs.readFileSync("Portable/viewer.js","utf8"),env);
(async()=>{
 $("imagefile").files=[{type:"image/png",size:100}];
 await $("imagefile").onchange();await $("compare").onclick();
 const button=t=>$("regions").children.find(x=>x.text===t);
 button("Teach 1").click();
 assert.match($("targetResult").textContent,/Suggested region 1/);
 button("Reject 1").click();assert.doesNotMatch($("targetResult").textContent,/Suggested/);
 button("Teach 2").click();await $("clearTarget").onclick();
 assert.match($("targetResult").textContent,/0 examples/);
 button("Teach 1").click();$("erase").onclick();
 assert.equal($("overlay").hidden,true);
 await $("imagefile").onchange();await $("compare").onclick();
 assert.match($("targetResult").textContent,/0 examples/);
 console.log("Visual feedback, ambiguity, OCR conflicts, viewer and clearing passed.");
})();
