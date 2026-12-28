"use strict";
function extensionMessage(id,kind,command=""){
 return new Promise((resolve,reject)=>{
  if(location.origin!=="http://127.0.0.1:8765"||!globalThis.chrome?.runtime?.sendMessage||!/^[a-p]{32}$/.test(id)){
   reject(Error("Use desktop Finch in Chrome or Edge and connect the extension under Agent."));return;
  }
  chrome.runtime.sendMessage(id,{channel:"finch.browser.1",kind,command},res=>{
   if(chrome.runtime.lastError||!res?.ok||kind==="ping"&&res.channel!=="finch.browser.1"){
    reject(Error("Extension unavailable. Reload Finch after installing and check the ID in Agent."));return;
   }
   resolve();
  });
 });
}
function connection(){
 $("extStatus").textContent=db.extension?"Connected to "+db.extension:"No browser extension linked.";
 $("unlinkExt").disabled=!db.extension;
 $("cancelExt").disabled=!db.extension;
}
$("linkExt").onclick=guard(async()=>{
 const id=$("extId").value.trim();
 await extensionMessage(id,"ping");
 mutate(()=>db.extension=id);$("extId").value="";connection();
});
$("unlinkExt").onclick=guard(async()=>{
 const id=db.extension;
 mutate(()=>delete db.extension);connection();
 try{await extensionMessage(id,"cancel")}catch{status("Disconnected. A pending preview may remain usable for up to two minutes.")}
});
$("cancelExt").onclick=guard(async()=>{await extensionMessage(db.extension,"cancel");status("Pending browser command cleared.")});
function browserCommand(text){
 const m=/^browser(?:\s*:\s*|\s+)(.+)$/i.exec(text.trim());
 if(!m)return false;
 if(!db.extension)throw Error("Connect Finch form routines under Agent first.");
 const command=m[1].trim();
 if(!command||command.length>240||/[\x00-\x1f]/.test(command))throw Error("Enter a browser routine name and optionally a short search term.");
 const request={input:text,command,id:db.extension};
 $("source").textContent=mode==="voice"?"VOICE · BROWSER":"TEXT · BROWSER";
 $("extensionPreview").hidden=false;
 $("extText").textContent=command;
 $("sendExt").onclick=guard(async()=>{
  if($("command").value!==request.input||db.extension!==request.id)throw Error("Preview again.");
  await extensionMessage(request.id,"stage",request.command);
  $("extensionPreview").hidden=true;
  status("Open the destination tab, then Finch form routines → Scan this tab → Use Finch command within two minutes.");
 });
 status("Review the command before sending it to the linked extension.");
 return true;
}
