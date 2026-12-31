"use strict";
// This worker queues text only. It has no tab or scripting calls.
const origin="http://127.0.0.1:8765",key="finchPreview";
let queue=Promise.resolve();
function serial(fn,reply){
 queue=queue.then(fn).then(reply,()=>reply({ok:false})).catch(()=>{});
 return true;
}
chrome.runtime.onMessageExternal.addListener((message,sender,reply)=>{
 if(sender.frameId!==0||sender.origin!==origin||
    ![origin+"/",origin+"/index.html"].includes(sender.url)||sender.id||
    sender.tab?.incognito||message?.channel!=="finch.browser.1")return false;
 if(message.kind==="ping"){reply({ok:true,channel:message.channel});return false}
 if(message.kind==="cancel")return serial(async()=>{await chrome.storage.session.remove(key);return {ok:true}},reply);
 const cmd=message.command;
 if(message.kind!=="stage"||typeof cmd!=="string"||!cmd.trim()||cmd.length>240||/[\x00-\x1f]/.test(cmd))return false;
 return serial(async()=>{
  const item={command:cmd.trim(),until:Date.now()+120000};
  await chrome.storage.session.set({[key]:item});
  return {ok:true};
 },reply);
});
chrome.runtime.onMessage.addListener((message,sender,reply)=>{
 if(sender.id!==chrome.runtime.id||sender.url!==chrome.runtime.getURL("popup.html")||
    message?.kind!=="take"||sender.tab?.incognito)return false;
 return serial(async()=>{
  const item=(await chrome.storage.session.get(key))[key];
  await chrome.storage.session.remove(key);
  if(!item||item.until<=Date.now())return {ok:false};
  return {ok:true,command:item.command};
 },reply);
});
