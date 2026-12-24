# D · 로컬 n8n 영상 워크플로우

## 운영 경로와 HITL 4 (현재 n8n Cloud 상태, 2026-12-23)

| 주소 | 워크플로우 | 상태 |
|---|---|---|
| `generate-video` | WF04 운영용 (모의 + 실제 제출) | 아래 'WF04 임시 한도' 참고 |
| `check-video-status` | WF05 운영용 (모의 + 실제 조회) | 켜짐 (모의 WF05는 끔). 실제 작업 1건 조회 → 내려받기 → HITL 4 파일 해시가 원본과 일치 |
| `save-video` | WF06 운영용 (모의 + 실제 저장 + 보상) | 켜짐. 'kant f' 실제 업로드 1회 확인 (크레딧 24, 길이 8초) |

실제 영상은 HITL 4를 건너뛰지 않는다.

```
WF05 실제 조회 → 상태와 result_url만 (COMPLETED 아님, 저장 없음)
→ D 백엔드: 내려받기 → MP4 확인 → SHA-256 → internal://hitl4/<sha256>.mp4, COMPLETED
→ LangGraph: HITL 4 검수 열기 (사람이 미리보기로 승인 / 수정 / 취소)
→ 승인한 경우에만 save_video → WF06: 승인 기록과 해시 재확인 → Drive 저장
```

## WF04 운영 경로와 임시 한도 (generate-video)

[WF04.json](WF04.json)은 `mode`로 나눈다. `mock`은 기존 모의 제출, `live`는 [WF04-dev.json](WF04-dev.json)과 같은 실제 경로(승인 및 한도 검증 → 승인된 프롬프트로 Higgsfield 1건 제출)다.

- 임시 한도(전체 흐름 확인용, 회의 후 변경): **4초 · 480p · 최대 12크레딧 · 작업당 1번 생성**. Seedance 2.5는 4초부터 만든다.
- 한도는 WF04-dev `승인 요청 검증` 노드 맨 위 `LIMITS` 한 곳에 있다. 숫자를 바꾸고 `python n8n/video/build_wf04.py`로 다시 만든 뒤 n8n에 다시 가져온다.
- 크레딧은 요청 전에 정확히 알 수 없어 480p 초당 약 3크레딧으로 미리 계산한다. 실제 사용량은 WF06 영상 정보 파일에 남는다.
- 실제 제출은 `mode="live"`로 만든 서비스만 한다. 서비스가 작업마다 한 번만 보낸다고 `<VIDEO_ARTIFACT_ROOT>/claims/`에 기록하고 `claimed_operation_id`를 실어 보낸다. 기록이 있으면 다시 보내지 않는다. 응답을 못 받아도 지우지 않는다.
- 게시 전에 Webhook Header Auth와 Higgsfield MCP 자격증명을 지정한다. `generate-video` 경로는 이 워크플로우 하나만 켠다.

## WF05 운영 경로 (check-video-status)

[WF05.json](WF05.json)은 `mode`로 나눈다. `mock`은 기존 모의 조회, `live`는 [WF05-dev.json](WF05-dev.json)과 같은 Higgsfield `job_status` 1회 조회다. 생성·업로드·저장 노드는 없다.

- D 서비스는 작업 ID가 `mock:`으로 시작하면 모의, 아니면 실제 조회를 보낸다. LangGraph는 모드를 정하지 않는다.
- 수정은 WF05-dev에서 하고 `python n8n/video/build_wf05.py`로 다시 만든다. `tests/video_wf05_prod.cjs`가 어긋나면 실패한다.
- 켜기 전: Webhook Header Auth, Higgsfield MCP 자격증명 지정. `check-video-status` 경로는 이 워크플로우 하나만 켠다.

## WF06 운영 경로 (save-video)

[WF06.json](WF06.json)은 LangGraph가 부르는 운영 경로 `save-video` 하나로 모의 저장과 실제 저장을 함께 받는다.

| 요청 | 가는 곳 |
|---|---|
| `mode: "mock"` | 기존 모의 저장 (외부 호출 없음) |
| `mode: "live"` | 실제 Drive 저장 → 재조회 해시 대조 → 크레딧 조회 → 영상 정보 파일 |
| `mode: "live"`, `action: "compensate"` | 저장한 파일을 Drive 휴지통으로 |

- 실제 저장 노드는 [WF06-dev.json](WF06-dev.json)과 똑같다. 수정은 WF06-dev에서 하고 `python n8n/video/build_wf06.py`로 WF06.json을 다시 만든다. `tests/video_wf06_prod.cjs`가 두 파일이 어긋나면 실패한다.
- 실패한 실행은 n8n 실행 기록에 남긴다(`saveDataErrorExecution: all`). 이전 WF06-dev는 성공·실패 모두 남기지 않았다.
- 켜기 전 순서: 자격증명(Webhook Header Auth, Drive 노드 4개, Higgsfield)과 'kant f' 폴더 ID 지정 → WF06-dev 테스트 주소로 실제 업로드 1회 확인 → WF06 켜기. `save-video` 경로는 이 워크플로우 하나만 켠다.

## 완성 영상 → HITL 4 (WF05 이후)

n8n은 영상 파일을 보관하지 않는다. Higgsfield가 완료를 알리면 WF05-dev는 `ARTIFACT_NOT_VERIFIED`와 함께 결과 주소(`result_url`, `results.rawUrl`)를 돌려준다. D의 `get_video_status`(`mode="live"`)가 이어서:

1. 주소가 https이고 허용 호스트(`VIDEO_RESULT_HOSTS`, 기본 `higgsfield.ai`와 그 하위 도메인, 실제 영상 CDN `d8j0ntlcm91z4.cloudfront.net`)인지 확인한다. 리다이렉트도 한 번씩 다시 확인한다.
2. 200 MB까지 임시 파일로 내려받는다.
3. `register_video`로 MP4인지 확인하고 SHA-256을 계산해 `artifacts/hitl4/<sha256>.mp4`로 둔다.
4. `COMPLETED`, `artifact_ref = internal://hitl4/<sha256>.mp4`, `video_sha256`을 돌려준다. C는 이 해시를 HITL 4 `target_hash`로 쓰고, 미리보기 API(`GET /jobs/{job_id}/review/video`)가 같은 파일을 재생한다.

실패하면 영상을 다시 만들지 않고 `UNKNOWN`과 오류 코드만 돌려준다. 다음 상태 조회 때 다시 내려받는다.

| 오류 코드 | 뜻 |
|---|---|
| `ARTIFACT_HOST_NOT_ALLOWED` | 허용 목록 밖 주소. 요청 자체를 보내지 않음 |
| `ARTIFACT_DOWNLOAD_FAILED` | 응답 오류·시간 초과·크기 초과 |
| `ARTIFACT_INVALID` | 받은 파일이 MP4가 아님 |

실제 `rawUrl` 호스트는 아직 확인하지 않았다. 첫 실제 시험에서 호스트를 보고 `VIDEO_RESULT_HOSTS`를 맞춘다.

## WF06 실제 작업 연결과 보상 처리

**저장.** LangGraph의 `save_video`(D의 `app/video/service.py`, `mode="live"`)가 승인된 MP4를 읽어 같은 바이트의 SHA-256을 다시 확인한 뒤 WF06(`save-video`)으로 보낸다. 미리보기(`preview-`) 작업뿐 아니라 실제 작업 ID도 받는다.

- 요청에는 `product_id`, `script_version`, `info.product_name`이 들어간다. 응답 `data`의 앞부분은 `FinalResult` 필드(`job_id`, `product_id`, `script_version`, `video_version`, `drive_file_id`, `drive_url`)이고, 나머지(정보 파일 ID, 해시, 크기)는 D의 저장 영수증(`artifacts/hitl4/receipts/`)에 남긴다.
- 제품명은 C가 `save_video(..., product_name=selected_product.name)`으로 넘긴다. 공통 `VideoService` 규격은 바꾸지 않았고, 넘기지 않으면 `기록 없음`으로 적힌다.
- MP4는 11 MB까지 보낸다. base64로 늘어나도 n8n 기본 요청 한도(16 MB) 안이다. 더 큰 영상은 별도 업로드 방식이 필요하다.

**보상.** 저장 뒤 단계(예: Sheets 기록)가 실패하면 C가 `compensate_save(final_result, reason)`을 호출한다. 같은 웹훅에 `action: "compensate"`로 보내며, 작업 ID는 `<job_id>:compensate:<버전>`이다.

- 영상과 정보 파일을 **휴지통으로 옮긴다**(영구 삭제 아님). 사람이 30일 안에 되살릴 수 있다.
- 모두 옮겨지면 `COMPENSATED`, 하나라도 실패하면 `MANUAL_REQUIRED`를 돌려준다. 자동으로 다시 시도하지 않는다.
- `Drive 휴지통으로 이동` 노드에도 Drive 자격증명을 지정한다.
- `JobStatus`에는 아직 `COMPENSATED`가 없다. 공통 스키마라 C·팀 협의 후 추가한다. 그 전까지 C는 이 반환값을 감사 기록에 남긴다.

## Drive 영상 정보 정리 (WF06)

WF06-dev는 승인본 MP4를 올리고 해시가 맞으면, 같은 폴더에 `kant_<제품명>_v<버전>_<해시 12자리>_정보.txt`를 함께 올린다.

| 항목 | 출처 |
|---|---|
| 영상 길이 | WF06이 승인된 MP4의 `moov/mvhd`에서 직접 계산 (요청값을 믿지 않음) |
| 제품명 | WF06 요청의 `info.product_name` |
| 사용 크레딧 | WF06이 저장 직후 `video.provider_task_id`로 Higgsfield `job_status`를 한 번 조회해 `payment.credits`를 읽음 |

- 영상 파일 이름도 `kant_<제품명>_v<버전>_<해시 12자리>.mp4`로 바뀐다.
- 크레딧 조회는 읽기 전용이고 재시도하지 않는다. 조회가 실패하거나 작업 ID가 다르면 `사용 크레딧: 기록 없음`으로 적고 저장은 그대로 진행한다. 공통 스키마와 WF05는 바꾸지 않는다.
- `Higgsfield 사용 크레딧 조회` 노드에는 WF05와 같은 Higgsfield MCP OAuth2 자격증명을 지정한다.
- 정보 파일 업로드가 실패해도 영상 저장은 성공으로 응답하고 `warning.code = INFO_UPLOAD_FAILED`를 붙인다. 영상을 다시 올리지 말고 정보 파일만 다시 올린다.
- 로컬 검수에서는 `python -m ui.video_review <MP4> --task-id <작업 ID> --product-name "<제품명>"`으로 입력하면 `approve_preview`가 만든 WF06 입력에 `info`로 들어간다.
- 정보 파일 업로드 노드도 실제 계정의 Drive 자격증명과 폴더 ID(`CONFIGURE_DRIVE_FOLDER_ID`)를 지정해야 한다.

## WF06 승인본 실제 저장 시험

[WF06-dev.json](WF06-dev.json)은 테스트용 승인 기록과 MP4 바이트를 받은 뒤 SHA-256을 대조한다. Google Drive에 업로드한 파일을 동일한 자격증명으로 다시 내려받아 승인본 해시와 일치할 때 파일 ID와 링크를 반환한다. 워크플로우를 가져온 뒤 Webhook Header Auth와 두 Drive 노드의 자격증명을 지정한다.

### kant f 저장 폴더

n8n Cloud의 WF06 업로드 노드는 내 드라이브의 `kant f` 폴더를 대상으로 설정했다. 같은 이름의 Google 프로젝트에는 이 폴더를 소스로 연결했다. 팀 환경에서 JSON을 가져올 때 `Drive에 승인본 저장` 노드의 **Parent Folder → By ID**에서 `CONFIGURE_DRIVE_FOLDER_ID`를 해당 계정에서 쓰기 가능한 프로젝트 저장 폴더 ID로 바꾼다. Cloud 설정 저장은 확인했고, 새 폴더 대상 업로드는 시험 전이다.

별도로 생성한 청소기 영상의 HITL 4 검토를 로컬에서 승인하고 Cloud 테스트 웹훅으로 보내 실제 업로드와 재조회를 확인했다. 원본과 재조회 파일은 1,015,337바이트였고 SHA-256이 일치했다. 인증 정보와 Drive 파일 ID, 승인 요청 본문, 원본 파일은 저장소에 포함하지 않는다. 이 시험은 테스트 웹훅 경로에서 실행했으며 운영 Webhook 발행 및 LangGraph 자동 호출은 별도 작업이다.

로컬 승인 운영자가 `python -m app.video.approve_preview --job-id <검토 작업 ID> --target-hash <검토한 SHA-256> --actor-id <승인자>`로 테스트 승인 기록과 업로드 입력을 만든다. 결과가 불명확하면 작업 ID와 Drive 파일명을 먼저 대조한다. 유료 재생성이나 자동 업로드 재시도는 구성하지 않았다. 검증 코드 테스트는 `node tests/video_wf06_dev.cjs`로 실행한다.

최신 [공통 계약 v0.2](../../docs/contracts-v0.2-handoff.md)에 따라 WF04는 **HITL 3의 대본·프롬프트 승인** 후 호출한다. WF05는 영상 상태를 조회하고 미리보기 준비에 필요한 결과를 반환한다. **HITL 4의 최종 영상 승인** 후 WF06을 호출한다.

## WF05 개발 버전

[WF05-dev.json](WF05-dev.json)의 웹훅 경로는 `check-video-status-dev`다. WF04가 반환한 `provider_task_id`를 받아 `job_status`의 `jobId`로 넘긴다. n8n에서 개발 웹훅에 Header Auth, 조회 노드에 Higgsfield OAuth2 자격증명을 지정한다. 생성이나 반복 조회는 이 흐름에 포함하지 않는다.

n8n Cloud에서 두 번째 청소기 영상의 작업 ID를 넣어 WF05의 `job_status` 노드를 실제 호출했다. 응답의 `structuredContent.generation`에서 일치하는 `id`, `status: completed`, `results.rawUrl`, `payment.credits: 24`를 확인했다. 개발용 JSON은 이 응답 구조를 읽되 공급자가 완료를 반환해도 파일과 해시를 확보하기 전에는 `ARTIFACT_NOT_VERIFIED`를 반환한다. 확인되지 않은 응답은 `UNKNOWN`으로 분류하고 생성 요청을 반복하지 않는다. LangGraph에서 개발 웹훅을 호출하는 통합 시험은 아직 진행 전이다.

## WF04 개발 버전

[WF04-dev.json](WF04-dev.json)은 기존 WF04와 경로가 다른 미게시 초안이다. Cloud의 직접 테스트에서 가상 작업 ID `mock:demo-01:video:1`과 `PROCESSING` 응답을 확인했다. 실제 영상은 생성하지 않았다.

- `generate-video-dev`는 입력과 승인 해시를 검사한다. 수동 샘플은 외부 호출 없이 실행한다. 실제 요청은 작업 선점과 제작 한도 검사를 통과해야 한다. 로컬 검사는 저장소 루트에서 `node tests/video_wf04_dev.cjs`로 실행한다.
- 승인된 영상 프롬프트를 그대로 사용한다. 대본과 문구 편집은 HITL 3 승인 전에 마친다. 실제 제출은 이미 Higgsfield에 업로드된 참조 이미지의 URL에서 미디어 ID를 읽어 사용한다. 외부 원본은 Higgsfield에 먼저 가져온 뒤 해당 URL을 승인 대상에 포함한다.
- 제작 경로는 Seedance 2.5의 9:16, 무음, 480p 초안 한 건으로 한정했다. 승인한 참조 사진과 동일해야 한다. 결과가 모호하면 자동 재제출하지 않는다.
- 실제 연결 전 Higgsfield와 Webhook Header Auth 자격증명을 지정한다. C의 서버에서 신뢰할 수 있는 승인 기록, 이미지 권한 및 호스트, 모델과 견적·비용 한도, 작업 키 단일 선점을 검증해야 한다. 본문의 claimed_operation_id 값만으로는 중복 방지가 되지 않는다.
- MCP 반환 구조는 실제 응답 대조 전이다. 모의 성공은 실서비스 시험으로 집계하지 않는다. 기존 WF05 모의 버전은 실제 작업 ID를 처리하지 않는다.

## Cloud에서 확인한 연결 범위

개인 Cloud 프로젝트에서 Higgsfield MCP OAuth2 인증과 도구 목록 조회에 성공했다. WF04에 `generate_video`, WF05에 `job_status`를 지정하고 화면을 다시 열어 확인했다. 로컬 Docker와 Cloud는 별도 인스턴스다. 공유 JSON에는 인증 정보가 없으므로 다른 환경에서는 각자 자격증명을 선택한다.

실제 호출과 응답 변환은 아직 검증하지 않았다. 두 MCP 노드는 모의 실행 경로에 연결되지 않았고 워크플로우는 게시하지 않았다. WF06은 로컬 전용이다.

| 순서 | n8n 3.7.4 로컬 화면 | 수동 테스트 결과 |
|---|---|---|
| 1 | [WF04 제작 요청](http://localhost:5678/workflow/TFVideoDraft04V1) | 승인 샘플 → 모의 작업 ID와 PROCESSING |
| 2 | [WF05 상태 조회](http://localhost:5678/workflow/TFVideoDraft05V1) | 동일 ID → COMPLETED, 가상 파일 참조 및 해시 |
| 3 | [WF06 보관](http://localhost:5678/workflow/TFVideoDraft06V1) | HITL 4 승인·해시 대조 → 가상 파일 ID와 example.invalid 링크 |

세 워크플로우는 개별 실행한다. 에디터에서 직접 테스트를 실행하면 고정 샘플이 들어간다. 작업 ID와 URL은 테스트 값이며 파일이 생성되지 않는다. 다른 n8n으로 가져오면 로컬 링크의 ID는 달라질 수 있다.

## 검증

- 저장소 루트에서 Node.js 18 이상으로 `node tests/video_nodes.cjs`를 실행한다. 내보낸 JSON의 Code 노드 사이에 결과를 전달하고 거절, 버전·해시 불일치, UNKNOWN 상태 및 외부 모드 차단을 검사한다.
- Python의 `app/video/service.py`는 공통 VideoService 규격을 따르는 mock 호출용이다. 웹훅 연결 시 세 Webhook에 같은 Header Auth를 지정한다. 헤더 이름은 X-Webhook-Token, 값은 백엔드의 N8N_TOKEN과 일치해야 한다. 운영 URL은 게시 이후에만 사용한다. 현재는 미게시 상태다.
- 프롬프트와 콘티는 승인 후 바뀌면 HITL 3에서 재검토한다. HITL 4는 영상 SHA-256을 사용한다.

## 실제 연동 전

아래쪽 설정 노드는 실행 경로에서 분리했다. 실연동 모드는 LIVE_DISABLED로 거절한다. 샘플 내 승인 정보는 테스트 값이며 운영 권한 검증에 사용할 수 없다.

1. WF04의 MCP Client에서 MCP OAuth2와 https://mcp.higgsfield.ai/mcp 를 사용해 로그인한다. 목록 조회만으로 생성 도구와 작업 ID 기반 조회 도구의 지원 여부를 확인한다. WF05도 같은 자격증명을 선택한다.
2. 승인된 모델과 영상 설정을 확인한다. 승인한 프롬프트가 달라지면 재승인한다. C의 서버가 인증된 승인, 예산, 작업 키의 단일 실행을 보장해야 한다.
3. 확인된 MCP 도구의 요청·응답 형식으로 WF04·05를 연결한다. 작업 ID가 유실되면 재제출을 멈춘다. WF05는 한 번만 조회하고 대기·반복은 LangGraph가 담당한다.
4. 실제 영상의 후처리, 임시 보관과 해시 계산 후 HITL 4 승인을 받는다. WF06에서 승인 파일과 동일한 바이너리만 제한된 폴더로 전송하고 재조회한다. 현재 Drive 노드는 계정·폴더 설정 전이다.
5. 실제 연동과 모의 실행 결과는 구분해 기록한다. 외부 도구 시험이나 비용 발생 승인을 대신하지 않는다.
