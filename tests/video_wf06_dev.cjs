const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const workflow = require('../n8n/video/WF06-dev.json');
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
const execute = (name, input, sources, helpers) => {
  const code = workflow.nodes.find(node => node.name === name).parameters.jsCode;
  return new AsyncFunction('$input', '$', 'require', code).call(
    { helpers }, { first: () => ({ json: input }) },
    key => ({ first: () => ({ json: sources[key] }) }), require,
  );
};

async function test() {
  const bytes = Buffer.from('00000018667479706d703432', 'hex');
  const digest = createHash('sha256').update(bytes).digest('hex');
  const job = 'preview-test';
  const body = {
    mode: 'live', job_id: job, operation_id: job + ':save:1',
    video: { status: 'COMPLETED', video_version: 1, video_sha256: digest,
      operation_id: job + ':video:1' },
    approval: { stage: 'video', action: 'approve', actor_id: 'tester',
      review_id: 'review', job_id: job, target_hash: digest },
    file_base64: bytes.toString('base64'),
  };
  const validate = payload => execute('승인과 파일 해시 확인', { body: payload }, {},
    { prepareBinaryData: async data => data });
  const [approved] = await validate(body);
  assert.deepEqual(approved.binary.data, bytes);
  await assert.rejects(validate({ ...body, approval: { ...body.approval, action: 'cancel' } }));
  await assert.rejects(validate({ ...body, file_base64: Buffer.from('wrong').toString('base64') }));
  const verify = data => execute('Drive 파일과 승인 해시 대조', {}, {
    '승인과 파일 해시 확인': approved.json,
    'Drive에 승인본 저장': { id: 'test-file-id' },
  }, { getBinaryDataBuffer: async () => data });
  assert.equal((await verify(bytes))[0].json.data.video_sha256, digest);
  await assert.rejects(verify(Buffer.from('wrong')));
  assert.equal(workflow.active, false);
  assert.ok(workflow.nodes.every(node => !node.credentials));
  const upload = workflow.nodes.find(node => node.name === 'Drive에 승인본 저장');
  assert.equal(upload.parameters.folderId.mode, 'id');
  assert.equal(upload.parameters.folderId.value, 'CONFIGURE_DRIVE_FOLDER_ID');
  console.log('WF06 approved bytes, tamper rejection and Drive readback mapping passed');
}

test().catch(error => { console.error(error); process.exitCode = 1; });
