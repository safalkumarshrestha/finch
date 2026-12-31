const cache="finch-portable-v325-"+self.registration.scope;
const files=["index.html","semantic.js","bridge.js","practice.html","practice.js","policy.js","vision.js","viewer.js","loop.js","experience.js","graph.js","discovery.js","ledger.js","dashboard.js","runtime.js","trainer.js","engine.js","perception.js","intent.js","agent.js","app.js","manifest.webmanifest","finch.svg"];
self.addEventListener("install",e=>e.waitUntil(caches.open(cache).then(c=>c.addAll(files))));
self.addEventListener("fetch",e=>{
 const u=new URL(e.request.url);
 if(e.request.method!=="GET"||!u.href.startsWith(self.registration.scope))return;
 const path=u.href.slice(self.registration.scope.length)||"index.html";
 if(files.includes(path))e.respondWith(caches.open(cache).then(async c=>(await c.match(path))||fetch(e.request)));
});
