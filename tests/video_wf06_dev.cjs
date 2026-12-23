const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const workflow = require('../n8n/video/WF06-dev.json');
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
// input/sources may be a list of items (for nodes that read $input.all()).
const items = value => (Array.isArray(value) ? value : [value]).map(json => ({ json }));
const execute = (name, input, sources, helpers) => {
  const code = workflow.nodes.find(node => node.name === name).parameters.jsCode;
  return new AsyncFunction('$input', '$', 'require', code).call(
    { helpers }, { first: () => items(input)[0], all: () => items(input) },
    key => ({ first: () => items(sources[key])[0], all: () => items(sources[key]) }), require,
  );
};

async function test() {
  const bytes = Buffer.from('00000018667479706d703432', 'hex');
  const digest = createHash('sha256').update(bytes).digest('hex');
  const job = 'preview-test';
  const body = {
    mode: 'live', job_id: job, operation_id: job + ':save:1',
    video: { status: 'COMPLETED', video_version: 1, video_sha256: digest,
      operation_id: job + ':video:1', provider_task_id: 'hf-task-1' },
    approval: { stage: 'video', action: 'approve', actor_id: 'tester',
      review_id: 'review', job_id: job, target_hash: digest },
    product_id: 'MOCK-P001', script_version: 2,
    file_base64: bytes.toString('base64'),
  };
  const validate = payload => execute('승인과 파일 해시 확인', { body: payload }, {},
    { prepareBinaryData: async data => data });
  const [approved] = await validate(body);
  assert.deepEqual(approved.binary.data, bytes);
  await assert.rejects(validate({ ...body, approval: { ...body.approval, action: 'cancel' } }));
  await assert.rejects(validate({ ...body, file_base64: Buffer.from('wrong').toString('base64') }));
  // Real LangGraph jobs (not only preview-*) are accepted; FinalResult fields are required.
  const realJob = 'job-7f3a';
  const real = { ...body, job_id: realJob, operation_id: realJob + ':save:1',
    video: { ...body.video, operation_id: realJob + ':video:1' },
    approval: { ...body.approval, job_id: realJob } };
  assert.equal((await validate(real))[0].json.job_id, realJob);
  await assert.rejects(validate({ ...real, product_id: undefined }));
  await assert.rejects(validate({ ...real, script_version: 0 }));
  await assert.rejects(validate({ ...real, job_id: '../x', operation_id: '../x:save:1' }));
  const verify = data => execute('Drive 파일과 승인 해시 대조', {}, {
    '승인과 파일 해시 확인': approved.json,
    'Drive에 승인본 저장': { id: 'test-file-id' },
  }, { getBinaryDataBuffer: async () => data });
  assert.equal((await verify(bytes))[0].json.data.video_sha256, digest);
  await assert.rejects(verify(Buffer.from('wrong')));
  // Video info: length read from the MP4 itself, product name from the request,
  // credits from Higgsfield job_status (never from the caller).
  const u32 = n => { const b = Buffer.alloc(4); b.writeUInt32BE(n); return b; };
  const mvhd = Buffer.concat([u32(28), Buffer.from('mvhd'), u32(0), u32(0), u32(0), u32(1000), u32(20500)]);
  const mp4 = Buffer.concat([u32(16), Buffer.from('ftypmp42'), u32(0), u32(8 + mvhd.length), Buffer.from('moov'), mvhd]);
  const mp4Digest = createHash('sha256').update(mp4).digest('hex');
  const full = { ...body, file_base64: mp4.toString('base64'),
    video: { ...body.video, video_sha256: mp4Digest },
    approval: { ...body.approval, target_hash: mp4Digest },
    info: { product_name: ' 접이식 텀블러/500ml ', credits_used: 999 } };
  const [withInfo] = await validate(full);
  assert.deepEqual(withInfo.json.video_info, { product_name: '접이식 텀블러/500ml', duration_seconds: 20.5 });
  assert.equal(withInfo.json.provider_task_id, 'hf-task-1');
  assert.equal(withInfo.json.filename, 'kant_접이식_텀블러500ml_v1_' + mp4Digest.slice(0, 12) + '.mp4');
  assert.equal(withInfo.json.info_filename, 'kant_접이식_텀블러500ml_v1_' + mp4Digest.slice(0, 12) + '_정보.txt');
  assert.deepEqual(approved.json.video_info, { product_name: null, duration_seconds: null });
  await assert.rejects(validate({ ...full, info: { ...full.info, product_name: 'a\nb' } }));
  await assert.rejects(validate({ ...full, video: { ...full.video, provider_task_id: '' } }));

  const saved = { ok: true, operation_id: job + ':save:1', data: { drive_file_id: 'vid-id',
    drive_url: 'https://drive.google.com/file/d/vid-id/view', video_sha256: mp4Digest, bytes: mp4.length } };
  const makeInfo = lookup => execute('영상 정보 파일 만들기', lookup,
    { '승인과 파일 해시 확인': withInfo.json, 'Drive 파일과 승인 해시 대조': saved },
    { prepareBinaryData: async data => data });
  const status = (id, credits) => ({ structuredContent: { generation: { id, status: 'completed', payment: { credits } } } });
  const [infoFile] = await makeInfo(status('hf-task-1', 24));
  const text = infoFile.binary.data.toString('utf8');
  for (const line of ['제품명: 접이식 텀블러/500ml', '영상 길이: 20.5초', '사용 크레딧: 24',
    'Drive 링크: https://drive.google.com/file/d/vid-id/view', 'SHA-256: ' + mp4Digest]) {
    assert.ok(text.includes(line), line);
  }
  // Other job, failed lookup or odd value: credits stay blank, save is not blocked.
  for (const lookup of [status('other-task', 24), { error: { message: 'timeout' } }, status('hf-task-1', 'x')]) {
    const [blank] = await makeInfo(lookup);
    assert.equal(blank.json.video_info.credits_used, null);
    assert.ok(blank.binary.data.toString('utf8').includes('사용 크레딧: 기록 없음'));
  }
  const textReply = { content: [{ type: 'text', text: JSON.stringify({ generation: { id: 'hf-task-1', payment: { credits: 12 } } }) }] };
  assert.equal((await makeInfo(textReply))[0].json.video_info.credits_used, 12);

  const summarize = upload => execute('저장 결과 정리', upload,
    { 'Drive 파일과 승인 해시 대조': saved, '영상 정보 파일 만들기': infoFile.json,
      '승인과 파일 해시 확인': withInfo.json }, {});
  const [done] = await summarize({ id: 'info-id' });
  // FinalResult fields for the LangGraph save_video step.
  assert.deepEqual(
    { job_id: done.json.data.job_id, product_id: done.json.data.product_id,
      script_version: done.json.data.script_version, video_version: done.json.data.video_version },
    { job_id: job, product_id: 'MOCK-P001', script_version: 2, video_version: 1 });
  assert.equal(done.json.operation_id, job + ':save:1');
  assert.equal(done.json.data.drive_file_id, 'vid-id');
  assert.equal(done.json.data.info_file_url, 'https://drive.google.com/file/d/info-id/view');
  assert.equal(done.json.data.video_info.credits_used, 24);
  assert.equal(done.json.warning, undefined);
  const [partial] = await summarize({ error: { message: 'quota' } });
  assert.equal(partial.json.ok, true);
  assert.equal(partial.json.data.info_file_id, null);
  assert.equal(partial.json.warning.code, 'INFO_UPLOAD_FAILED');
  const infoUpload = workflow.nodes.find(node => node.name === 'Drive에 영상 정보 저장');
  assert.equal(infoUpload.onError, 'continueRegularOutput');
  assert.equal(infoUpload.retryOnFail, false);
  assert.equal(infoUpload.parameters.folderId.value, 'CONFIGURE_DRIVE_FOLDER_ID');
  const creditLookup = workflow.nodes.find(node => node.name === 'Higgsfield 사용 크레딧 조회');
  assert.equal(creditLookup.parameters.tool.value, 'job_status');
  assert.equal(creditLookup.onError, 'continueRegularOutput');
  assert.equal(creditLookup.retryOnFail, false);
  assert.equal(workflow.connections['Drive 파일과 승인 해시 대조'].main[0][0].node, 'Higgsfield 사용 크레딧 조회');

  // Compensation: same webhook, action=compensate, files go to the Drive trash.
  const route = workflow.nodes.find(node => node.name === '보상 요청인가?');
  assert.equal(route.parameters.conditions.conditions[0].rightValue, 'compensate');
  assert.deepEqual(workflow.connections['보상 요청인가?'].main.map(out => out[0].node),
    ['보상 요청 확인', '승인과 파일 해시 확인']);
  const ask = { mode: 'live', action: 'compensate', job_id: realJob, video_version: 1,
    operation_id: realJob + ':compensate:1', drive_file_id: 'video-file-id-123',
    info_file_id: 'info-file-id-456', reason: 'Sheets 기록 실패' };
  const checkCompensation = payload => execute('보상 요청 확인', { body: payload }, {}, {});
  const files = (await checkCompensation(ask)).map(item => item.json);
  assert.deepEqual(files.map(f => [f.kind, f.file_id]), [['video', 'video-file-id-123'], ['info', 'info-file-id-456']]);
  assert.equal((await checkCompensation({ ...ask, info_file_id: null })).length, 1);
  await assert.rejects(checkCompensation({ ...ask, operation_id: realJob + ':save:1' }));
  await assert.rejects(checkCompensation({ ...ask, drive_file_id: '../../etc' }));
  await assert.rejects(checkCompensation({ ...ask, reason: '' }));
  const settle = results => execute('보상 결과 정리', results, { '보상 요청 확인': files }, {});
  const [ok] = await settle([{ fileId: 'video-file-id-123', success: true }, { fileId: 'info-file-id-456', success: true }]);
  assert.deepEqual(ok.json, { ok: true, operation_id: realJob + ':compensate:1', data: {
    job_id: realJob, video_version: 1, status: 'COMPENSATED', trashed: ['video', 'info'], failed: [] } });
  const [stuck] = await settle([{ fileId: 'video-file-id-123', success: true }, { error: { message: 'not found' } }]);
  assert.equal(stuck.json.data.status, 'MANUAL_REQUIRED');
  assert.deepEqual(stuck.json.data.failed, ['info']);
  const trash = workflow.nodes.find(node => node.name === 'Drive 휴지통으로 이동');
  assert.equal(trash.parameters.operation, 'deleteFile');
  assert.equal(trash.parameters.options.deletePermanently, false);
  assert.equal(trash.retryOnFail, false);

  assert.equal(workflow.active, false);
  assert.ok(workflow.nodes.every(node => !node.credentials));
  const upload = workflow.nodes.find(node => node.name === 'Drive에 승인본 저장');
  assert.equal(upload.parameters.folderId.mode, 'id');
  assert.equal(upload.parameters.folderId.value, 'CONFIGURE_DRIVE_FOLDER_ID');
  console.log('WF06 approved bytes, tamper rejection and Drive readback mapping passed');
}

test().catch(error => { console.error(error); process.exitCode = 1; });
