// Execute only fixture and mapping code from the trusted local JSON. No network.
const assert = require('node:assert/strict');
const w = require('../n8n/video/WF04-dev.json');
const nodes = Object.fromEntries(w.nodes.map(n=>[n.name,n]));
const input = json => ({first:()=>({json})});
const context = {};
function run(name, item={}) {
  const node = nodes[name];
  const js = new Function('$input','$','require',node.parameters.jsCode);
  const value = js(input(item),key=>input(context[key]),require)[0].json;
  context[name] = value;
  return value;
}
const sample = () => run('가상 상품 예시');
const validate = x => run('승인 요청 검증',x);
const prepare = x => run('승인 문구 대조 · MCP 입력',x);
const finish = x => run('작업 ID 확인',x);
assert.equal(w.active,false);
assert.ok(w.nodes.every(n=>!n.credentials));
assert.equal(nodes['Higgsfield · 1건 제출'].retryOnFail,false);
assert.equal(nodes['Higgsfield · 1건 제출'].parameters.tool.value,'generate_video');
const x = sample();
x.body.mode='live';
assert.equal(validate(x).error.code,'LIVE_LOCKED');
x.body.mode='mock';
x.body.request.approved_script.script.video_prompt='changed';
assert.equal(validate(x).error.code,'SCRIPT_CHANGED');
const denied = sample();
denied.body.request.approved_script.approval.action='cancel';
assert.equal(validate(denied).error.code,'BAD_APPROVAL');
const approved = validate(sample());
assert.equal(approved.route,'mock');
assert.ok(w.nodes.every(n => n.parameters?.nodeCredentialType !== 'openAiApi'));
assert.equal(w.connections['승인 요청 검증'].main[0][0].node,'승인 문구 대조 · MCP 입력');
const payload = prepare(approved);
assert.equal(payload.tool_input.params.count,1);
assert.equal(payload.tool_input.params.prompt,approved.script.video_prompt);
assert.equal(payload.tool_input.params.medias[0].value,approved.script.reference_image_url);
const mediaId = '11111111-2222-4333-8444-555555555555';
const testLive = sample();
testLive.body.mode = 'live';
testLive.body.claimed_operation_id = testLive.body.operation_id;
const script = testLive.body.request.approved_script.script;
script.duration_seconds = 4;
script.scenes[0].seconds = 4;
script.reference_image_url = `https://d2ol7oe51mr4n9.cloudfront.net/user_demo/${mediaId}.png`;
testLive.body.request.reference_image_url = script.reference_image_url;
const canonical = value => Array.isArray(value) ? '[' + value.map(canonical).join(',') + ']'
  : value !== null && typeof value === 'object'
    ? '{' + Object.keys(value).sort().map(key => JSON.stringify(key) + ':' + canonical(value[key])).join(',') + '}'
    : JSON.stringify(value);
testLive.body.request.approved_script.approval.target_hash =
  require('node:crypto').createHash('sha256').update(canonical(script)).digest('hex');
assert.equal(validate(testLive).route, 'live');
assert.equal(prepare({}).tool_input.params.medias[0].value, mediaId);
validate(sample());
prepare(approved);
assert.equal(finish({}).error.code,'SUBMISSION_UNKNOWN');
assert.equal(finish({results:[{id:'a'},{id:'b'}]}).ok,false);
assert.equal(finish(run('모의 제출 또는 중단',payload)).data.provider_task_id,'mock:demo-01:video:1');
console.log('WF04 DEV mapping and guard checks passed');
