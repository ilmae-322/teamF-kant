const assert = require('node:assert/strict');
const workflow = require('../n8n/video/WF05-dev.json');
const normalizer = workflow.nodes.find(node => node.name === '조회 결과 확인');
const normalize = new Function('$input', '$', normalizer.parameters.jsCode);
const request = {
  operation_id: 'demo:video:1',
  video_version: 1,
  provider_task_id: 'demo-provider-id',
  mode: 'live',
};

function readStatus(generation) {
  const response = {structuredContent: {generation}};
  const input = {first: () => ({json: response})};
  return normalize(input, () => ({first: () => ({json: request})}))[0].json.data;
}

const completed = readStatus({
  id: request.provider_task_id,
  status: 'completed',
  results: {rawUrl: 'https://example.invalid/video.mp4'},
  payment: {source: 'credits', credits: 24},
});
assert.equal(completed.error_code, 'ARTIFACT_NOT_VERIFIED');
assert.equal(completed.status, 'UNKNOWN');
// The finished file's URL is handed to D's backend, which downloads and hashes it.
assert.equal(completed.result_url, 'https://example.invalid/video.mp4');
assert.equal(readStatus({id: request.provider_task_id, status: 'completed', results: {rawUrl: 'http://x/v.mp4'}}).result_url, undefined);
assert.equal(readStatus({id: request.provider_task_id, status: 'in_progress', results: {rawUrl: 'https://x/v.mp4'}}).result_url, undefined);
assert.equal(readStatus({id: 'different-id', status: 'completed'}).error_code, 'STATUS_UNVERIFIED');
assert.equal(readStatus({id: request.provider_task_id, status: 'in_progress'}).status, 'PROCESSING');
assert.equal(readStatus({id: request.provider_task_id, status: 'failed'}).status, 'FAILED');
console.log('WF05 live response shape and artifact guard passed');
