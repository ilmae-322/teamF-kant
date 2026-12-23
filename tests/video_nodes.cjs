// Run only the two local Code nodes of each trusted team export.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const cases = {};
for (const id of [4, 5, 6]) {
  const w = JSON.parse(fs.readFileSync(__dirname + "/../n8n/video/WF0" + id + ".json", "utf8"));
  assert.equal(w.active, false);
  const [sample, check] = w.nodes.filter(n => n.type === "n8n-nodes-base.code");
  const body = new Function(sample.parameters.jsCode)()[0].json.body;
  const code = new Function("$input", check.parameters.jsCode);
  const run = (data) => code({first: () => ({json:{body:data}})})[0].json;
  assert.equal(run({...body,mode:"live"}).error.code, "LIVE_DISABLED");
  cases[id] = {body,run};
}
const {body:b,run:submit} = cases[4];
const task = submit(b);
assert.equal(task.data.status, "PROCESSING");
assert.deepEqual(submit(b), task);
const rejected = structuredClone(b);
rejected.request.approved_script.approval.action = "cancel";
assert.equal(submit(rejected).ok,false);
const {body:q,run:poll} = cases[5];
q.provider_task_id = task.data.provider_task_id;
assert.equal(poll({...q,video_version:2}).ok,false);
for(const s of ["UNKNOWN","PROCESSING","FAILED"]) {
  assert.equal(poll({...q,mock_status:s}).data.status,s);
}
const {body:f,run:save} = cases[6];
f.video = {operation_id:q.operation_id,...poll(q).data};
assert.equal(save(f).ok,true);
assert.equal(save({...f,approval:{...f.approval,target_hash:"b".repeat(64)}}).ok,false);
assert.equal(save({...f,video:{...f.video,artifact_ref:"https://example.invalid/untrusted"}}).ok,false);
console.log("WF04 -> WF05 -> WF06: mock contract and rejection checks passed");
