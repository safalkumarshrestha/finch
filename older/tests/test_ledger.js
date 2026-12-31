const assert=require("node:assert/strict"),{analyze}=require("../Portable/ledger");
const data='Date,Amount,Category\n2024-02-29,2.27,"Bus, rail"\n2024-02-28,-0.15,"Bus, rail"\n2024-03-01,7,Other';
assert.deepEqual(analyze(data,"2024-02"),{count:2,total:212,items:[["Bus, rail",212]]});
assert.equal(analyze("Amount\tCategory\tDate\n1.50\tNote\t2026-12-09","2026-12").total,150);
for(const bad of ["","date,amount\nx,y",data.replace("2.27","NaN"),data.replace("02-29","02-30"),data.replace("Category","Date")])assert.throws(()=>analyze(bad,"2024-02"));
console.log("Offline ledger CSV, TSV, refunds and invalid dates passed.");
