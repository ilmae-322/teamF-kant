// WF06 on the production path (save-video): mock requests keep the mock save,
// live requests go to the same real save/compensation nodes as WF06-dev.
const assert = require('node:assert/strict');
const prod = require('../n8n/video/WF06.json');
const dev = require('../n8n/video/WF06-dev.json');

const node = (wf, name) => wf.nodes.find(n => n.name === name);
const next = (wf, name) => (wf.connections[name]?.main ?? []).map(out => out.map(t => t.node));

const entry = node(prod, 'POST save-video');
assert.equal(entry.parameters.path, 'save-video');
assert.equal(entry.parameters.authentication, 'headerAuth');
assert.equal(entry.parameters.responseMode, 'responseNode');
assert.notEqual(entry.webhookId, node(dev, '승인된 MP4 받기').webhookId);
assert.equal(prod.nodes.filter(n => n.type === 'n8n-nodes-base.webhook').length, 1);

// Routing: live → real save/compensation, anything else → mock save.
assert.deepEqual(next(prod, 'POST save-video'), [['실제 저장 요청인가?']]);
const route = node(prod, '실제 저장 요청인가?');
assert.equal(route.parameters.conditions.conditions[0].leftValue, '={{ $json.body?.mode }}');
assert.equal(route.parameters.conditions.conditions[0].rightValue, 'live');
assert.deepEqual(next(prod, '실제 저장 요청인가?'), [['보상 요청인가?'], ['영상 승인과 해시 대조']]);
assert.deepEqual(next(prod, '영상 승인과 해시 대조'), [['결과 반환']]);
assert.deepEqual(next(prod, '직접 테스트'), [['가상 상품 예시']]);

// The real nodes are exact copies of WF06-dev (only id and position differ).
for (const d of dev.nodes.filter(n => n.name !== '승인된 MP4 받기')) {
  const p = node(prod, d.name);
  assert.ok(p, 'missing ' + d.name);
  const strip = ({ id, position, ...rest }) => rest;
  assert.deepEqual(strip(p), strip(d), d.name + ' differs from WF06-dev; run n8n/video/build_wf06.py');
  if (d.name !== '보상 요청인가?') assert.deepEqual(prod.connections[d.name], dev.connections[d.name]);
}
assert.deepEqual(prod.connections['보상 요청인가?'], dev.connections['보상 요청인가?']);
assert.equal(new Set(prod.nodes.map(n => n.id)).size, prod.nodes.length);
assert.equal(new Set(prod.nodes.map(n => n.name)).size, prod.nodes.length);

// Safe to import: off, no stored credentials, failures kept for diagnosis.
assert.equal(prod.active, false);
assert.ok(prod.nodes.every(n => !n.credentials));
assert.equal(prod.settings.saveDataErrorExecution, 'all');
assert.equal(node(prod, 'Drive 업로드 설정'), undefined);
console.log('WF06 save-video routes mock and live requests and matches WF06-dev');
