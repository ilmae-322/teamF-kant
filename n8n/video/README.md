# D · 로컬 n8n 영상 워크플로우

## Cloud에서 확인한 연결 범위

개인 Cloud 프로젝트에서 Higgsfield MCP OAuth2 인증과 도구 목록 조회에 성공했다. WF04에 `generate_video`, WF05에 `job_status`를 지정하고 화면을 다시 열어 확인했다. 로컬 Docker와 Cloud는 별도 인스턴스다. 공유 JSON에는 인증 정보가 없으므로 다른 환경에서는 각자 자격증명을 선택한다.

실제 호출과 응답 변환은 아직 검증하지 않았다. 두 MCP 노드는 모의 실행 경로에 연결되지 않았고 워크플로우는 게시하지 않았다. WF06은 로컬 전용이다.

| 순서 | n8n 3.7.4 로컬 화면 | 수동 테스트 결과 |
|---|---|---|
| 1 | [WF04 제작 요청](http://localhost:5678/workflow/TFVideoDraft04V1) | 승인 샘플 → 모의 작업 ID와 PROCESSING |
| 2 | [WF05 상태 조회](http://localhost:5678/workflow/TFVideoDraft05V1) | 동일 ID → COMPLETED, 가상 파일 참조 및 해시 |
| 3 | [WF06 보관](http://localhost:5678/workflow/TFVideoDraft06V1) | 3차 승인·해시 대조 → 가상 파일 ID와 example.invalid 링크 |

세 워크플로우는 개별 실행한다. 에디터에서 직접 테스트를 실행하면 고정 샘플이 들어간다. 작업 ID와 URL은 테스트 값이며 파일이 생성되지 않는다. 다른 n8n으로 가져오면 로컬 링크의 ID는 달라질 수 있다.

## 검증

- 저장소 루트에서 Node.js 18 이상으로 `node tests/video_nodes.cjs`를 실행한다. 내보낸 JSON의 Code 노드 사이에 결과를 전달하고 거절, 버전·해시 불일치, UNKNOWN 상태 및 외부 모드 차단을 검사한다.
- Python의 `app/video/service.py`는 공통 VideoService 규격을 따르는 mock 호출용이다. 웹훅 연결 시 세 Webhook에 같은 Header Auth를 지정한다. 헤더 이름은 X-Webhook-Token, 값은 백엔드의 N8N_TOKEN과 일치해야 한다. 운영 URL은 게시 이후에만 사용한다. 현재는 미게시 상태다.
- 프롬프트와 콘티는 승인 후 바뀌면 재검토한다. 3차 승인 해시는 이 샘플에서 영상 SHA-256을 사용한다. 실제 검토 대상 해시 정의는 C와 맞춘다.

## 실제 연동 전

아래쪽 설정 노드는 실행 경로에서 분리했다. 실연동 모드는 LIVE_DISABLED로 거절한다. 샘플 내 승인 정보는 테스트 값이며 운영 권한 검증에 사용할 수 없다.

1. WF04의 MCP Client에서 MCP OAuth2와 https://mcp.higgsfield.ai/mcp 를 사용해 로그인한다. 목록 조회만으로 생성 도구와 작업 ID 기반 조회 도구의 지원 여부를 확인한다. WF05도 같은 자격증명을 선택한다.
2. OpenAI 자격증명과 모델을 지정한다. 승인한 프롬프트가 달라지면 자동 제출하지 않는다. C의 서버가 인증된 승인, 예산, 작업 키의 단일 실행을 보장해야 한다.
3. 확인된 MCP 도구의 요청·응답 형식으로 WF04·05를 연결한다. 작업 ID가 유실되면 재제출을 멈춘다. WF05는 한 번만 조회하고 대기·반복은 LangGraph가 담당한다.
4. 실제 영상의 후처리, 임시 보관과 해시 계산 후 3차 승인을 받는다. WF06에서 승인 파일과 동일한 바이너리만 제한된 폴더로 전송하고 재조회한다. 현재 Drive 노드는 계정·폴더 설정 전이다.
5. 실제 연동과 모의 실행 결과는 구분해 기록한다. 외부 도구 시험이나 비용 발생 승인을 대신하지 않는다.
