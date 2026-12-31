const V=require("../Portable/vision.js"),assert=require("node:assert/strict");
function frame(bg=255){
 return {data:new Uint8ClampedArray(400*200*4).fill(bg),width:400,height:200};
}
function rect(img,x,y,w,h,color){
 for(let j=y;j<y+h;j++)for(let i=x;i<x+w;i++){
  const k=(j*img.width+i)*4;
  img.data.fill(color,k,k+3);
 }
}
for(const dark of [false,true]){
 const a=frame(dark?0:255),color=dark?255:0;
 const b=frame(dark?0:255);
 rect(b,25,20,110,50,color);rect(b,220,110,110,50,color);
 const boxes=V.frames(b);
 assert.deepEqual(boxes,[{x:25,y:20,w:110,h:50},{x:220,y:110,w:110,h:50}]);
 assert.deepEqual(V.diff(a,b),{pixels:11000,box:{x:25,y:20,w:305,h:140}});
 assert.equal(V.diff(a,a).box,null);
 const words=[{text:"Save",x:40,y:30,w:30,h:12,line:"a"}];
 const controls=[{name:"Save",role:"button",enabled:true,visible:true}];
 const found=V.fuse(boxes,words,controls);
 assert.equal(found[0].state,"label match · button");
 assert.equal(V.relation(found[1],found[0]),"right / below");
 assert.equal(V.fuse(boxes,words,[...controls,...controls])[0].state,"ambiguous");
 assert.equal(V.fuse(boxes,words,[{...controls[0],enabled:false}])[0].state,"disabled");
 assert.equal(V.fuse(boxes,[{...words[0],text:"Sav"}],controls)[0].state,"visual only");
 assert.equal(V.rgb(b).length,400*200*3);
 assert.throws(()=>V.diff(a,{width:2,height:1}));
}
console.log("Light/dark rectangles, geometry, duplicate labels and comparison checks passed.");
for(const bg of [0,255]){
 const fg=255-bg,img=frame(bg);
 const word={x:70,y:38,w:44,h:16,text:"Show",line:"1",confidence:95};
 const words=[word,{...word,x:120,text:"grid"}];
 assert.throws(()=>V.checkbox(img,words,"Show grid"),/No distinct/);
 rect(img,44,36,20,20,fg);rect(img,46,38,16,16,bg);
 assert.deepEqual(V.checkbox(img,words,"show GRID").center,[54,46]);
 assert.equal(V.checkbox(img,words,"Show grid").state,"empty");
 rect(img,50,45,9,3,fg);
 assert.equal(V.checkbox(img,words,"Show grid").state,"uncertain");
 assert.throws(()=>V.checkbox(img,words,"grid"));
 assert.throws(()=>V.checkbox(img,words.map(t=>({...t,confidence:50})),"Show grid"),/confidence/);
 assert.throws(()=>V.checkbox(img,[...words,...words.map(t=>({...t,line:"2",y:90}))],"Show grid"),/Repeated/);
}
