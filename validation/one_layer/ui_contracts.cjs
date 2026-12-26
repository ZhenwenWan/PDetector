// Reproduce the actual catalog-refresh defect against the baseline and fixed UI.
const fs=require('node:fs'),vm=require('node:vm'),cp=require('node:child_process'),assert=require('node:assert/strict');
const baseline='431a89d7c37bc56fe4a8e350aa656628b86569a2';
async function replay(source){
 const original='{"doping_cm3":[9.2e13,1.08e14],"mobility_scale":[0.92,1.08]}';
 const elements={'#active-model':{value:'wafer'},'#measurement':{value:''},'#inverse-domain':{value:original}};
 const context={$:s=>elements[s],activeWorkspace:'one_layer',modelMeta:null,
   api:async()=>({domain:{doping_cm3:[9e13,1.1e14],mobility_scale:[0.9,1.1]}}),updateModelSummary:()=>{},renderUnknowns:()=>{}};
 vm.createContext(context);
 const start=source.includes('function compatibleInverseBounds(')?source.indexOf('function compatibleInverseBounds('):source.indexOf('async function selectModel(');
 vm.runInContext(source.slice(start,source.indexOf('function renderUnknowns(')),context);
 await context.selectModel();return {entered:JSON.parse(original),after_catalog_refresh:JSON.parse(elements['#inverse-domain'].value),preserved:elements['#inverse-domain'].value===original};
}
(async()=>{
 const before=await replay(cp.execFileSync('git',['show',baseline+':pdetector/app.js'],{encoding:'utf8'}));
 const after=await replay(fs.readFileSync('pdetector/app.js','utf8'));
 assert.equal(before.preserved,false);assert.equal(after.preserved,true);
 const result={baseline,defect:'selectModel reset valid custom manufacturing bounds on catalog refresh',before,after};
 fs.mkdirSync('validation/one_layer/evidence/development',{recursive:true});
 fs.writeFileSync('validation/one_layer/evidence/development/bounds-before-after.json',JSON.stringify(result,null,2)+'\n');
 console.log(JSON.stringify(result));
})().catch(e=>{console.error(e);process.exitCode=1});
