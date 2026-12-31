(function(root){
"use strict";
function frames(img){
 const {width:w,height:h,data}=img;
 if(!w||!h||w*h>4000000||data.length!==w*h*4)throw Error("Invalid screenshot size.");
 const y=new Uint8Array(w*h);
 for(let i=0;i<y.length;i++)y[i]=(77*data[i*4]+150*data[i*4+1]+29*data[i*4+2])>>8;
 const recent=[],out=[];
 // Pair long horizontal edges only if both vertical sides also have contrast.
 function side(x,a,b){
  let hits=0;
  for(let r=a;r<b;r++){
   const i=r*w+x;
   if(Math.abs(y[i]-y[i-1])>=25)hits++;
  }
  return hits>=(b-a)*.6;
 }
 function edge(a,b,r){
  if(a<1||b>=w||b-a<32||b-a>950)return;
  for(let k=recent.length-1;k>=0;k--){
   const t=recent[k],dy=r-t.r;
   if(dy>180)break;
   if(dy<18||Math.abs(t.a-a)>5||Math.abs(t.b-b)>5)continue;
   let l=-1,rr=-1;
   for(let d=0;d<=14;d++){
    if(l<0&&a-d>0&&side(a-d,t.r,r))l=a-d;
    if(rr<0&&b+d<w&&side(b+d,t.r,r))rr=b+d;
    if(l>=0&&rr>=0)break;
   }
   if(l<0||rr<0)continue;
   if(!out.some(o=>Math.abs(o.x-l)<7&&Math.abs(o.y-t.r)<7&&Math.abs(o.w-(rr-l))<12&&Math.abs(o.h-dy)<12))
    out.push({x:l,y:t.r,w:rr-l,h:dy});
   break;
  }
  recent.push({a,b,r});if(recent.length>256)recent.shift();
 }
 for(let r=1;r<h&&out.length<100;r++){
  let start=-1;
  for(let x=0;x<w;x++){
   const i=r*w+x;
   if(Math.abs(y[i]-y[i-w])>=25){if(start<0)start=x}
   else if(start>=0){edge(start,x,r);start=-1}
  }
 }
 return out;
}
function rgb(img){
 const buf=new Uint8Array(img.width*img.height*3);
 for(let i=0,j=0;i<img.data.length;i+=4){buf[j++]=img.data[i];buf[j++]=img.data[i+1];buf[j++]=img.data[i+2]}
 return buf;
}
function diff(a,b){
 if(a.width!==b.width||a.height!==b.height)throw Error("Use images of equal dimensions.");
 let n=0,x=a.width,y=a.height,r=-1,d=-1;
 for(let i=0;i<a.data.length;i+=4){
  if(Math.abs(a.data[i]-b.data[i])<28&&Math.abs(a.data[i+1]-b.data[i+1])<28&&Math.abs(a.data[i+2]-b.data[i+2])<28)continue;
  n++;const u=(i/4)%a.width,v=Math.floor(i/4/a.width);
  x=Math.min(x,u);y=Math.min(y,v);r=Math.max(r,u);d=Math.max(d,v);
 }
 return {pixels:n,box:n?{x,y,w:r-x+1,h:d-y+1}:null};
}
const norm=s=>s.toLowerCase().trim().replace(/\s+/g," ");
function fuse(boxes,words,controls){
 const regions=boxes.map(b=>{
  const inside=words.filter(t=>t.x+t.w/2>=b.x&&t.x+t.w/2<b.x+b.w&&t.y+t.h/2>=b.y&&t.y+t.h/2<b.y+b.h);
  return {...b,label:inside.map(t=>t.text).join(" "),center:[Math.round(b.x+b.w/2),Math.round(b.y+b.h/2)]};
 });
 for(const b of regions){
  const name=norm(b.label),matches=controls.filter(c=>name&&c.visible&&norm(c.name)===name);
  b.state=!matches.length?"visual only":matches.length>1||regions.filter(r=>norm(r.label)===name).length>1?"ambiguous":matches[0].enabled?"label match · "+matches[0].role:"disabled";
 }
 return regions;
}
function check(before,after,goal){
 const expected=norm(goal);
 if(!expected||!before||!after)return "No text check";
 function has(words){
  const lines=new Map();
  for(const t of words)lines.set(t.line,(lines.get(t.line)||"")+" "+t.text);
  return [...lines.values()].some(s=>norm(s)===expected);
 }
 return !has(after)?"Expected line not detected":has(before)?"Already present before":"Expected line newly detected";
}
function relation(a,b){
 const dx=a.center[0]-b.center[0],dy=a.center[1]-b.center[1];
 return [Math.abs(dx)>10?(dx>0?"right":"left"):"",Math.abs(dy)>10?(dy>0?"below":"above"):""].filter(Boolean).join(" / ")||"aligned";
}
// Pool interior luminance into a small grid independent of screen position.
// Absolute mean deviations tolerate foreground/background polarity changes.
function describe(img,b){
 const {x,y,w,h}=b;
 if(![x,y,w,h].every(Number.isInteger)||x<0||y<0||w<16||h<12||
    x+w>img.width||y+h>img.height)throw Error("Invalid region.");
 const grid=new Float64Array(200),counts=new Uint32Array(200);
 const dx=Math.max(2,Math.floor(.04*w)),dy=Math.max(2,Math.floor(.09*h));
 let sum=0,n=0;
 for(let j=dy;j<h-dy;j++)for(let i=dx;i<w-dx;i++){
  const cell=Math.floor((j-dy)*10/(h-2*dy))*20+Math.floor((i-dx)*20/(w-2*dx));
  const p=4*((y+j)*img.width+x+i),d=img.data;
  const value=(77*d[p]+150*d[p+1]+29*d[p+2])/256;
  grid[cell]+=value;counts[cell]++;sum+=value;n++;
 }
 const mean=sum/n;
 for(let i=0;i<grid.length;i++)grid[i]=counts[i]?Math.abs(grid[i]/counts[i]-mean):0;
 const length=Math.hypot(...grid);
 if(length<35)return null;
 return {shape:grid.map(v=>v/length),ratio:w/h,label:norm(b.label||"")};
}
function affinity(a,b){
 if(a.label&&b.label&&a.label!==b.label)return 0;
 // Allow small changes in the baseline within a resized control.
 let dot=0;
 for(const offset of [0,-20,20]){
  let sum=0;
  for(let i=Math.max(0,-offset);i<Math.min(200,200-offset);i++)sum+=a.shape[i]*b.shape[i+offset];
  dot=Math.max(dot,sum*(offset ? .98:1));
 }
 return Math.min(1,dot)*Math.exp(-.55*Math.abs(Math.log(a.ratio/b.ratio)));
}
function targetMemory(){
 const samples=[];
 function teach(feature,yes){
  if(!feature)throw Error("Too little interior detail to learn this target.");
  for(let i=samples.length-1;i>=0;i--)if(affinity(feature,samples[i].feature)>.9999)samples.splice(i,1);
  samples.push({feature,yes});
  for(const flag of [true,false]){
   const same=samples.filter(s=>s.yes===flag);
   if(same.length>6)samples.splice(samples.indexOf(same[0]),1);
  }
 }
 function rank(items,features){
  const rows=items.map((item,i)=>{
   const f=features[i];
   if(!f||["disabled","ambiguous"].includes(item.state))return {i,score:0};
   let positive=0,negative=0;
   for(const s of samples){
    const k=affinity(f,s.feature);
    if(s.yes)positive=Math.max(positive,k);else negative=Math.max(negative,k);
   }
   return {i,score:positive-(Math.max(0,negative-.7)*1.5)};
  }).sort((a,b)=>b.score-a.score);
  const [a,b]=rows;
  const reason=!samples.some(s=>s.yes)?"Choose a detailed region to teach.":!a||a.score<.81?"No close match.":b&&a.score-b.score<.075?"Several regions look alike. Review manually.":"";
  return {rows,reason,pick:reason?null:a.i};
 }
 function exportSamples(){
  return samples.map(({feature,yes})=>({yes,ratio:feature.ratio,grid:Array.from(feature.shape,x=>Math.round(x*4096))}));
 }
 function restore(rows){
  if(!Array.isArray(rows)||rows.length>12)throw Error("Invalid visual profile.");
  const parsed=rows.map(({grid,ratio,yes})=>{
   if(typeof yes!=="boolean"||!Number.isFinite(ratio)||ratio<=0||!Array.isArray(grid)||grid.length!==200||
      !grid.every(v=>Number.isInteger(v)&&v>=0&&v<=4096)||Math.abs(Math.hypot(...grid)-4096)>10)
    throw Error("Invalid visual features.");
   return {yes,feature:{shape:Float64Array.from(grid,v=>v/4096),ratio,label:""}};
  });
  samples.splice(0,samples.length,...parsed);
 }
 return {teach,rank,exportSamples,restore,clear(){samples.length=0},get size(){return samples.length}};
}
// Locate a left-hand checkbox using only OCR words and image pixels.
function checkbox(img,words,query){
 const {width:w,height:h,data}=img;
 if(!w||!h||w*h>4000000||data.length!==w*h*4)throw Error("Invalid screenshot.");
 const goal=norm(query),lines=new Map(),hits=[];
 if(!goal||goal.length>120)throw Error("Enter an exact checkbox label.");
 if(!words)throw Error("Read text locally first.");
 for(const t of words){
  if(!lines.has(t.line))lines.set(t.line,[]);
  lines.get(t.line).push(t);
 }
 for(const line of lines.values()){
  line.sort((a,b)=>a.x-b.x);
  for(let i=0;i<line.length;i++){
   if(i>1||i===1&&/[a-zA-Z0-9]{2,}/.test(line[0].text))continue;
   const part=line.slice(i);
   if(norm(part.map(t=>t.text).join(" "))===goal)hits.push(part);
  }
 }
 if(hits.length!==1)throw Error(hits.length?"Repeated label. Crop to a single control.":"Exact label not found.");
 const part=hits[0],t=part[0];
 if(part.some(a=>!(a.confidence>=65)))throw Error("Low OCR confidence. Try a clearer image.");
 const cy=t.y+t.h/2,boxes=[];
 const lum=(x,y)=>{const j=4*(y*w+x);return (77*data[j]+150*data[j+1]+29*data[j+2])>>8};
 const edge=(x,y)=>Math.abs(lum(x,y)-lum(x,y-1))>=26;
 const max=Math.min(72,Math.ceil(2*t.h+6)),min=Math.max(9,Math.floor(t.h*.65));
 for(let y=Math.max(1,Math.floor(cy-max));y<cy&&y<h-1;y++){
  let x=Math.max(1,t.x-2*max);
  while(x<t.x){
   if(!edge(x,y)){x++;continue}
   const a=x;
   while(x<t.x&&edge(x,y))x++;
   const d=x-a;
   if(d<min||d>max||t.x-x>d||x>=w||Math.abs(y+d/2-cy)>.32*d||y+d>=h)continue;
   let sides=0;
   for(let k=1;k<d-1;k++){
    if(Math.abs(lum(a,y+k)-lum(a-1,y+k))>=25)sides++;
    if(Math.abs(lum(x-1,y+k)-lum(x,y+k))>=25)sides++;
    if(edge(a+k,y+d))sides++;
   }
   if(sides<2.55*(d-2))continue;
   if(!boxes.some(b=>Math.abs(b.x+b.w/2-a-d/2)<3&&Math.abs(b.y+b.h/2-y-d/2)<3))
    boxes.push({x:a,y,w:d,h:d});
  }
 }
 if(boxes.length!==1)throw Error(boxes.length?"Multiple possible squares.":"No distinct checkbox beside the label.");
 const b=boxes[0],d=b.w,pad=Math.ceil(.17*d),values=[];
 for(let y=pad;y<d-pad;y++)for(let x=pad;x<d-pad;x++)values.push(lum(b.x+x,b.y+y));
 values.sort((a,b)=>a-b);
 const median=values[values.length>>1],ink=v=>Math.abs(v-median)>70;
 const ratio=values.filter(ink).length/values.length;
 let arms=0;
 for(let y=pad;y<d-pad;y++)for(let x=pad;x<d-pad;x++){
  if(!ink(lum(b.x+x,b.y+y)))continue;
  if(x<d*.4&&y<d*.62)arms|=1;
  if(x>=d*.32&&x<d*.63&&y>=d*.62)arms|=2;
  if(x>d*.6&&y<d*.47)arms|=4;
 }
 const state=ratio<.02?"empty":arms===7&&ratio<.49?"marked":"uncertain";
 return {...b,state,center:[Math.floor(b.x+d/2),Math.floor(b.y+d/2)]};
}
const api={checkbox,describe,targetMemory,frames,rgb,diff,fuse,check,relation};
if(typeof module!=="undefined")module.exports=api;else root.FinchVision=api;
})(globalThis);
