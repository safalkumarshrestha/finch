const assert=require("node:assert/strict"),scan=require("../Browser/fields.js");
global.location={protocol:"https:",origin:"https://demo.invalid",pathname:"/options"};
global.getComputedStyle=()=>({opacity:"1",visibility:"visible"});
function field(kind,label,id){
 const el={id,tagName:kind==="select"?"SELECT":"INPUT",type:kind,checked:false,value:"",isConnected:true,
 getAttribute:k=>k==="aria-label"?label:null,getClientRects:()=>[1],matches:()=>false,closest:()=>null,
 click(){this.checked=!this.checked},dispatchEvent(){}};
 if(kind==="select"){
  el.options=["One","Two"].map((label,index)=>({label,index}));el.selectedIndex=0;
  Object.defineProperty(el,"selectedOptions",{get(){return [el.options[el.selectedIndex]]}});
 }
 return el;
}
const box=field("checkbox","Grid","grid"),sel=field("select","Sort","sort"),search=field("search","Topic","topic"),
password=field("password","Secret","secret");
let els=[box,sel,search,password];global.document={visibilityState:"visible",querySelectorAll:()=>els};
const {scope,items}=scan({mode:"scan"});
assert.equal(items.length,3);
const goals=items.map(({kind,id,label},i)=>({kind,id,label,goal:[true,"Two","space"][i]}));
function check(mode,index=0){return scan({mode,scope,goals,index})}
const before=check("preview").before;
assert.deepEqual(before,[false,"One",true]);goals.forEach((g,i)=>g.before=before[i]);
els.reverse();
assert.equal(check("apply").changed,true);
assert.equal(check("verify",1).verified,true);
assert.equal(check("apply",1).changed,true);
assert.equal(check("apply",2).changed,true);
assert.equal(check("verify",3).verified,true);
assert.equal(search.value,"space");
assert.equal(sel.selectedIndex,1);
assert.equal(box.checked,true);
box.checked=false;assert.match(check("verify",3).error,/persist/);
search.value="user text";assert.match(check("preview").error,/contains text/);
assert.ok(!JSON.stringify(scan({mode:"scan"})).includes("user text"));
search.value="";sel.selectedIndex=0;
els.push(field("checkbox","Grid","grid2"));assert.match(check("apply").error,/ambiguous/);els.pop();
sel.matches=()=>true;assert.match(check("apply").error,/Missing/);assert.equal(box.checked,false);
sel.matches=()=>false;sel.selectedIndex=1;assert.match(check("apply").error,/state changed/);
sel.selectedIndex=0;sel.options.pop();assert.match(check("apply").error,/Option/);
location.pathname="/other";assert.match(check("apply").error,/Page changed/);
assert.deepEqual(require("../Browser/manifest.json").permissions,["activeTab","scripting","storage"]);
console.log("Form matching, layout movement, stale state, duplicate labels, text exclusion and verification passed.");
