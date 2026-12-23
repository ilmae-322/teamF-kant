const fs=require('fs'), assert=require('node:assert/strict');
const header=fs.readFileSync('n8n/Products-header.tsv','utf8').trim().split('\t');
let rows=[header];
const product={product_id:'101',rank:5,name:'=test',price_krw:1234};
const b={job_id:'job',mode:'manual',operation_id:'job:products:v1',products:[product],ranking:[{...product,day:'2026-12-22',delta:2}]};
function run(id,body,drop=false){
 const wf=JSON.parse(fs.readFileSync('n8n/'+fs.readdirSync('n8n').find(x=>x.startsWith(id))));
 let plan;
 const code=name=>new Function('$','$input',wf.nodes.find(x=>x.name===name).parameters.jsCode)(
   n=>({first:()=>({json:n==='Plan'?plan:{body}})}),{first:()=>({json:{values:rows}})})[0].json;
 if(id!=='WF02'){
   plan=code('Plan');
   assert.equal(plan.valueInputOption,'RAW');
   if(!drop)for(const op of plan.data){
     let [,col,n]=op.range.match(/!([AM])(\d+)/);
     if(col==='A')rows[n-1]=op.values[0];else rows[n-1].splice(12,4,...op.values[0]);
   }
 }
 const result=code('Result');
 assert.equal(result.ok,true);
 assert.equal(result.operation_id,body.operation_id);
 return result.data;
}
assert.throws(()=>run('WF01',b,true));
assert.equal(run('WF01',b).saved_count,1);
run('WF01',b);assert.equal(rows.length,2);
assert.equal(run('WF02',b).products[0].name,product.name);
const end={...b,result:{job_id:'job',product_id:'101',drive_file_id:'x',drive_url:'https://drive.google.com/file/d/x',script_version:1,video_version:1}};
assert.throws(()=>run('WF03',end,true));
assert.deepEqual(run('WF03',end),{row_key:'job:101',updated:true});
run('WF01',b);assert.equal(rows[1][12],'COMPLETED');
assert.throws(()=>run('WF03',{...end,result:{...end.result,video_version:2}}));
const minimal={...b,job_id:'job2',operation_id:'job2:products:v1',ranking:undefined};
assert.deepEqual(run('WF02',minimal),{products:[]});
assert.deepEqual(run('WF01',minimal),{saved_count:1});
assert.equal(run('WF02',minimal).products.length,1);
console.log('WF01/02/03 local code simulation passed');
