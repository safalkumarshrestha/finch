"use strict";
importScripts("policy.js");
self.onmessage=function(event){
 const start=performance.now();
 const result=self.FinchPolicy.refine(event.data);
 self.postMessage({result,ms:Math.round(performance.now()-start)});
};
