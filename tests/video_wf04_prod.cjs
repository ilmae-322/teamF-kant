// WF04 on the production path (generate-video): mock requests keep the mock submit, live requests
// run WF04-dev's nodes. The temporary limits stop a live request before GPT or Higgsfield is called.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const prod = require('../n8n/video/WF04.json');
const dev = require('../n8n/video/WF04-dev.json');

const node = (wf, name) => wf.nodes.find(n => n.name === name);
const next = (wf, name) => (wf.connections[name]?.main ?? []).map(out => out.map(t => t.node));
const run = (name, body) => new Function('$input', '$', 'require', node(prod, name).parameters.jsCode)(
  { first: () => ({ json: { body } }) }, () => ({ first: () => ({ json: {} }) }), require)[0].json;

const entry = node(prod, 'POST generate-video');
assert.equal(entry.parameters.path, 'generate-video');
assert.equal(entry.parameters.authentication, 'headerAuth');
assert.equal(prod.nodes.filter(n => n.type === 'n8n-nodes-base.webhook').length, 1);
assert.deepEqual(next(prod, 'POST generate-video'), [['실제 제출 요청인가?']]);
assert.deepEqual(next(prod, '실제 제출 요청인가?'), [['승인 요청 검증'], ['승인 정보와 장면 길이 검사']]);
assert.deepEqual(next(prod, '승인 정보와 장면 길이 검사'), [['결과 반환']]);
assert.deepEqual(next(prod, '작업 ID 확인'), [['제출 결과 반환']]);

// Live nodes are WF04-dev's ('결과 반환' renamed so it does not clash with the mock one).
const strip = ({ id, position, name, ...rest }) => rest;
for (const d of dev.nodes.filter(n => !['직접 테스트', '가상 상품 예시', '제작 요청 · dev', '테스트 안내', '통합 안내'].includes(n.name))) {
  const p = node(prod, d.name === '결과 반환' ? '제출 결과 반환' : d.name);
  assert.ok(p, 'missing ' + d.name);
  assert.deepEqual(strip(p), strip(d), d.name + ' differs from WF04-dev; run n8n/video/build_wf04.py');
}
assert.equal(new Set(prod.nodes.map(n => n.name)).size, prod.nodes.length);
assert.equal(new Set(prod.nodes.map(n => n.id)).size, prod.nodes.length);

// A live request: approved 4-second script, claimed by the backend.
const canonical = v => Array.isArray(v) ? '[' + v.map(canonical).join(',') + ']'
  : v !== null && typeof v === 'object' ? '{' + Object.keys(v).sort().map(k => JSON.stringify(k) + ':' + canonical(v[k])).join(',') + '}'
  : JSON.stringify(v);
function live({ seconds = 4, version = 1, claimed = true } = {}) {
  const op = 'job-7f3a:video:' + version;
  const script = { product_id: 'P1', version: 1, target: 'office', hook: 'h', script: 's', used_feature_ids: ['F1'],
    scenes: [{ seconds, description: 'd', video_prompt: 'p' }], video_prompt: 'Slow push in on the tumbler.',
    duration_seconds: seconds, aspect_ratio: '9:16', reference_image_url: 'https://example.invalid/p.jpg',
    provider_model: 'seedance_2_5', cost_limit_krw: 0 };
  const approval = { approval_id: 'a', job_id: 'job-7f3a', review_id: 'r', request_id: 'q', stage: 'script',
    action: 'approve', actor_id: 'editor', created_at: '2026-12-23T00:00:00Z',
    target_hash: crypto.createHash('sha256').update(canonical(script)).digest('hex') };
  return { job_id: 'job-7f3a', operation_id: op, mode: 'live', ...(claimed ? { claimed_operation_id: op } : {}),
    request: { job_id: 'job-7f3a', operation_id: op, video_version: version,
      approved_script: { script, approval }, reference_image_url: script.reference_image_url } };
}
const check = body => run('승인 요청 검증', body);
assert.equal(check(live()).route, 'live');
assert.equal(check(live({ claimed: false })).error.code, 'LIVE_LOCKED');
assert.equal(check(live({ version: 2 })).error.code, 'GENERATION_LIMIT');
assert.equal(check(live({ seconds: 8 })).error.code, 'COST_LIMIT');
assert.equal(check(live({ seconds: 3 })).error.code, 'INVALID_SCRIPT');  // Seedance makes 4 s or longer
assert.match(node(prod, '승인 요청 검증').parameters.jsCode, /max_seconds: 4, max_credits: 12, max_generations: 1/);

// Mock requests still answer from the mock check.
const sample = new Function(node(prod, '가상 상품 예시').parameters.jsCode)()[0].json.body;
assert.equal(run('승인 정보와 장면 길이 검사', sample).ok, true);

// One paid submission per request, never retried by n8n.
const submit = node(prod, 'Higgsfield · 1건 제출');
assert.equal(submit.parameters.tool.value, 'generate_video');
assert.equal(submit.retryOnFail, false);
assert.equal(prod.active, false);
assert.ok(prod.nodes.every(n => !n.credentials));
console.log('WF04 generate-video routes mock and live, temporary limits stop over-limit requests');
