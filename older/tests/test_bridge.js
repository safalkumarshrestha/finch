"use strict";
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
let external,internal,now=1000,memory={};
const id="p".repeat(32),origin="http://127.0.0.1:8765";
const source={origin,url:origin+"/",frameId:0,tab:{incognito:false}};
const ext={id,url:"chrome-extension://"+id+"/popup.html"};
const runtime={id,getURL:path=>"chrome-extension://"+id+"/"+path,
 onMessageExternal:{addListener:fn=>external=fn},onMessage:{addListener:fn=>internal=fn}};
const session={set:async v=>Object.assign(memory,v),get:async()=>({...memory}),remove:async k=>delete memory[k]};
vm.runInNewContext(fs.readFileSync("Browser/bridge.js","utf8"),{chrome:{runtime,storage:{session}},Date:{now:()=>now}});
const msg={channel:"finch.browser.1",kind:"stage",command:"Reading with Mars"};
const deliver=(fn,m,s)=>new Promise(resolve=>{if(!fn(m,s,resolve))resolve(null)});
const stage=()=>deliver(external,msg,source),take=()=>deliver(internal,{kind:"take"},ext);
(async()=>{
 for(const patch of [{origin:"https://example.com"},{frameId:1},{url:origin+"/practice.html"},{id:"other"},{tab:{incognito:true}}]){
  assert.equal(await deliver(external,msg,{...source,...patch}),null);
 }
 assert.equal(await deliver(external,{...msg,command:"x".repeat(241)},source),null);
 assert.equal(await deliver(external,{...msg,kind:"apply"},source),null);
 assert.equal((await stage()).ok,true);
 assert.equal(await deliver(internal,{kind:"take"},source),null);
 const simultaneous=await Promise.all([take(),take()]);
 assert.equal(simultaneous.filter(x=>x.ok).length,1);
 assert.equal(simultaneous[0].command,msg.command);
 await stage();now+=120001;assert.equal((await take()).ok,false);
 await stage();await deliver(external,{...msg,kind:"cancel"},source);assert.equal((await take()).ok,false);
 assert.deepEqual(memory,{});
 console.log("Bridge origin, command restrictions, single consumption, expiry and cancellation passed.");
})();
