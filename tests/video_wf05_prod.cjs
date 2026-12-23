// WF05 on the production path (check-video-status): mock requests keep the mock lookup,
// live requests run the same Higgsfield job_status nodes as WF05-dev. A live lookup only reports
// status and the finished file's URL; it never marks the video COMPLETED and never saves it,
// so the video still has to pass D's download/hash step and the HITL 4 approval.
const assert = require('node:assert/strict');
const prod = require('../n8n/video/WF05.json');
const dev = require('../n8n/video/WF05-dev.json');

const node = (wf, name) => wf.nodes.find(n => n.name === name);
const next = (wf, name) => (wf.connections[name]?.main ?? []).map(out => out.map(t => t.node));
const run = (name, input, sources = {}) => new Function('$input', '$', node(prod, name).parameters.jsCode)(
  { first: () => ({ json: input }) }, key => ({ first: () => ({ json: sources[key] }) }));

const entry = node(prod, 'POST check-video-status');
assert.equal(entry.parameters.path, 'check-video-status');
assert.equal(entry.parameters.authentication, 'headerAuth');
assert.notEqual(entry.webhookId, node(dev, 'POST check-video-status').webhookId);
assert.equal(prod.nodes.filter(n => n.type === 'n8n-nodes-base.webhook').length, 1);

// Routing: live → real lookup, anything else → mock lookup.
assert.deepEqual(next(prod, 'POST check-video-status'), [['실제 조회 요청인가?']]);
assert.equal(node(prod, '실제 조회 요청인가?').parameters.conditions.conditions[0].leftValue, '={{ $json.body?.mode }}');
assert.deepEqual(next(prod, '실제 조회 요청인가?'), [['실제 조회 요청 확인'], ['작업 ID와 버전 검사']]);
assert.deepEqual(next(prod, '작업 ID와 버전 검사'), [['결과 반환']]);
assert.deepEqual(next(prod, '조회 결과 확인'), [['조회 결과 반환']]);

// Live nodes are WF05-dev's, with two names changed to avoid clashing with the mock nodes.
const RENAME = { '작업 ID와 버전 검사': '실제 조회 요청 확인', '결과 반환': '조회 결과 반환' };
const strip = ({ id, position, name, ...rest }) => rest;
for (const d of dev.nodes.filter(n => !['직접 테스트', '가상 상품 예시', 'POST check-video-status', '테스트 안내', '통합 안내'].includes(n.name))) {
  const p = node(prod, RENAME[d.name] ?? d.name);
  assert.ok(p, 'missing ' + d.name);
  const expected = strip(d);
  if (expected.parameters.jsCode) {
    expected.parameters = { ...expected.parameters,
      jsCode: expected.parameters.jsCode.replaceAll("$('작업 ID와 버전 검사')", "$('실제 조회 요청 확인')") };
  }
  assert.deepEqual(strip(p), expected, d.name + ' differs from WF05-dev; run n8n/video/build_wf05.py');
}
assert.equal(new Set(prod.nodes.map(n => n.name)).size, prod.nodes.length);
assert.equal(new Set(prod.nodes.map(n => n.id)).size, prod.nodes.length);

// Mock lookup still answers as before.
const mock = run('작업 ID와 버전 검사', { body: { job_id: 'demo-01', operation_id: 'demo-01:video:1',
  mode: 'mock', provider_task_id: 'mock:demo-01:video:1', video_version: 1 } })[0].json;
assert.equal(mock.ok, true);
assert.equal(mock.data.status, 'COMPLETED');
assert.equal(mock.data.artifact_ref, 'mock/approved-v1.mp4');

// Live lookup: request check, then the Higgsfield answer.
const live = { job_id: 'job-7f3a', operation_id: 'job-7f3a:video:1', mode: 'live',
  provider_task_id: '72598cdb-ef78-488e-b838-bc90bda996f8', video_version: 1 };
const checked = run('실제 조회 요청 확인', { body: live })[0].json;
assert.equal(checked.mode, 'live');
assert.equal(run('실제 조회 요청 확인', { body: { ...live, provider_task_id: 'mock:x' } })[0].json.ok, false);
const answer = generation => run('조회 결과 확인', { structuredContent: { generation } },
  { '실제 조회 요청 확인': checked })[0].json;
const done = answer({ id: live.provider_task_id, status: 'completed',
  results: { rawUrl: 'https://cdn.higgsfield.ai/v.mp4' } });
assert.equal(done.ok, true);
assert.equal(done.operation_id, live.operation_id);
assert.equal(done.data.status, 'UNKNOWN');                    // not COMPLETED: D must verify first
assert.equal(done.data.error_code, 'ARTIFACT_NOT_VERIFIED');
assert.equal(done.data.result_url, 'https://cdn.higgsfield.ai/v.mp4');
assert.equal(answer({ id: live.provider_task_id, status: 'in_progress' }).data.status, 'PROCESSING');
assert.equal(answer({ id: 'other', status: 'completed' }).data.error_code, 'STATUS_UNVERIFIED');

// Status only: nothing here generates, uploads or saves.
assert.ok(prod.nodes.every(n => !n.type.includes('googleDrive') && !n.type.includes('httpRequest')));
const tools = prod.nodes.filter(n => n.type.includes('mcpClient')).map(n => n.parameters.tool.value);
assert.deepEqual(tools, ['job_status']);
assert.equal(node(prod, 'Higgsfield 조회 도구 설정').retryOnFail, false);
assert.equal(prod.active, false);
assert.ok(prod.nodes.every(n => !n.credentials));
console.log('WF05 check-video-status routes mock and live lookups, status only');
