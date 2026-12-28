(function(root){
"use strict";
// Small pasted table reader. CSV quoting and tab-separated spreadsheets.
function analyze(raw,month){
 if(raw.length>500000||!/^\d{4}-(0[1-9]|1[0-2])$/.test(month))throw Error("Choose a month and paste up to 500,000 characters.");
 const lines=raw.trim().split(/\r?\n/);
 if(lines.length<2||lines.length>5001)throw Error("Include headers and 1–5,000 data rows.");
 const sep=lines[0].includes("\t")?"\t":",";
 function parse(line){
  const row=[];let quoted=false,s="";
  for(let i=0;i<line.length;i++){
   if(line[i]==='"'){
    if(quoted&&line[i+1]==='"'){s+='"';i++}else quoted=!quoted;
   }else if(!quoted&&line[i]===sep){row.push(s.trim());s=""}
   else s+=line[i];
  }
  if(quoted)throw Error("Use one line per record with balanced quotes.");
  return [...row,s.trim()];
 }
 const headers=parse(lines.shift()).map(h=>h.toLowerCase());
 const [d,c,a]=["date","category","amount"].map(h=>{
  if(headers.indexOf(h)<0||headers.indexOf(h)!==headers.lastIndexOf(h))throw Error("Include one Date, Category and Amount column.");
  return headers.indexOf(h);
 });
 const groups=new Map();let total=0,count=0;
 for(const line of lines){
  const row=parse(line),dt=row[d];
  if(row.length!==headers.length||!/^\d{4}-\d\d-\d\d$/.test(dt)||!Number.isFinite(Date.parse(dt))||new Date(dt).toISOString().slice(0,10)!==dt)throw Error("Check row length and YYYY-MM-DD dates.");
  if(!dt.startsWith(month))continue;
  if(!row[c]||!/^[-+]?\d{1,9}(?:[.]\d{1,2})?$/.test(row[a]))throw Error("Use categories and signed amounts with at most two decimals.");
  const cents=Math.round(Number(row[a])*100);
  groups.set(row[c],(groups.get(row[c])||0)+cents);
  total+=cents;count++;
 }
 if(!count||groups.size>200)throw Error("Choose a month with 1–200 categories.");
 return {count,total,items:[...groups].sort((a,b)=>b[1]-a[1])};
}
if(typeof module!=="undefined"){module.exports={analyze};return}
const now=new Date();now.setDate(0);
$("ledgerMonth").value=now.getFullYear()+"-"+String(1+now.getMonth()).padStart(2,"0");
const clear=()=>$("ledgerResults").replaceChildren();
$("ledgerInput").oninput=$("ledgerMonth").oninput=clear;
$("ledgerClear").onclick=()=>{clear();$("ledgerInput").value=""};
$("ledgerRun").onclick=()=>{
 clear();
 try{
  const {count,total,items}=analyze($("ledgerInput").value,$("ledgerMonth").value);
  make("ledgerResults","h3",count+" records · Net "+(total/100).toFixed(2));
  const max=Math.max(1,...items.map(r=>Math.abs(r[1])));
  for(const [label,n] of items){
   const line=make("ledgerResults","p",label+" · "+(n/100).toFixed(2));
   const bar=document.createElement("progress");
   bar.max=max;bar.value=Math.abs(n);bar.setAttribute("aria-label",label+" magnitude");
   line.append(document.createElement("br"),bar);
  }
 }catch(e){clear();make("ledgerResults","p",e.message)}
};
})(globalThis);
