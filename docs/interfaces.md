# 공통 데이터 및 인터페이스 계약 v0.1

이 문서는 app/shared/schemas.py, contracts.py, interfaces.py, app/orchestration/state.py와 함께 사용한다. 키 이름을 임의 변경하지 않는다. 각 담당자가 실제 함수를 구현하고 C는 Node adapter에서 함수를 호출해 JSON 형태의 state update를 반환한다.

## 1. 데이터 전달표

| 제공→수신 | 계약 | 필수 핵심 |
|---|---|---|
| A→C | list[Product] | product_id, rank, name, price_krw(null 가능), product_url, source_url, collected_at |
| A→B (C 제어) | ProductDetail | product, evidence 목록, images 목록: 이미지 ID/URL와 연결 근거 |
| B→A/C | Candidate | detail, features, ad_fit_score, reason |
| C→B | Product + list[VerifiedFeature] + list[VerifiedImage] | HITL2에서 사람에게 확인된 특징·이미지 ID + approval_id/actor/time |
| B→C | AdScript | product_id, version, target, hook, script, used_feature_ids, scenes, video_prompt, 영상 규격, reference_image_url, provider_model, cost_limit_krw |
| C→D | VideoRequest | job_id, operation_id, video_version, ApprovedScript, reference_image_url |
| D→C | VideoResult | operation_id, provider_task_id, video_version, status, 완료본 파일 참조/sha256 |
| C→D | HITL4 ApprovalRecord + VideoResult | 확인한 영상 버전 및 파일 해시와 일치해야 함 |
| D→A/C | FinalResult | drive_file_id, drive_url, job_id, product_id, script_version, video_version |

B는 사람의 승인 전 ExtractedFeature를 VerifiedFeature라고 부르지 않는다. 후보 IDs와 특징 IDs는 한 검토 대상에서 유일해야 한다. C가 승인 직전에 스냅샷을 불변화한다.

### 핵심 예시 (MOCK)

```json
{
  "product_id": "MOCK-P001",
  "rank": 3,
  "name": "테스트용 텀블러",
  "price_krw": 19900,
  "product_url": "https://example.com/mock-tumbler",
  "source_url": "https://example.com/mock-ranking",
  "collected_at": "2026-12-22T16:00:00+09:00"
}
```

```json
{
  "feature_id": "F001",
  "product_id": "MOCK-P001",
  "claim": "용량 500ml",
  "evidence_ids": ["E001"]
}
```

입력 원본과 증거는 mocks/candidates.json 참고. 위 자료는 가상의 예시로 실제 제품 데이터가 아니다.

## 2. FastAPI 계약 (구현 담당 C)

| Method / Path | 요청 | 응답 / 처리 |
|---|---|---|
| POST /jobs | request_id, source_url, mode: mock/live/manual | 202, job_id/status; 같은 request_id는 기존 job 반환 |
| GET /jobs/{job_id} | 로그인 사용자 | job_id, status, review_stage, 결과/오류, 작업별 접근 검사 |
| GET /jobs/{job_id}/review | 로그인 사용자 | review_id, stage, target_hash, 승인할 데이터/근거, 해당 버전 |
| POST /jobs/{job_id}/review | ReviewRequest (아래) | 202 또는 기존 처리 결과; 인증·인가·대상/단계 검증 후 승인 기록 및 실행 재개 |
| GET /jobs/{job_id}/result | 로그인 사용자 | FinalResult 또는 아직 미완료 |
| POST /jobs/{job_id}/cancel | request_id, 이유 | 취소 요청; 이미 의뢰한 외부 영상은 자동 환불/취소된다고 가정하지 않음 |

공통 검토 endpoint 하나로 4단계 모두 처리. UI의 A/B/D가 동일한 GET review와 POST review 규격 사용.

```json
{
  "request_id": "unique-ui-request",
  "review_id": "job-1:product:1",
  "stage": "product",
  "target_hash": "<GET review로 받은 실제 SHA-256>",
  "action": "approve",
  "product_id": "MOCK-P001",
  "feature_ids": ["F001"]
}
```

- HITL1 product: approve / reselect / cancel. approve는 상품 ID만 확정한다. feature_ids 포함 실행 요청은 거부한다.
- 분석(HITL2): approve / reanalyze / cancel. approve는 feature_ids와 선택적 image_ids를 받고, reanalyze는 feedback 필수다.
- HITL3 script: approve / revise / cancel. revise는 feedback 필수.
- HITL4 video: approve / revise / cancel. revise는 feedback과 함께 HITL3 대본 재승인으로 돌아감. 실제 비용 재승인 연동은 미구현.
- 401 인증 실패, 403 권한 없음, 404 접근 가능한 리소스 없음, 409 이전 review 또는 target_hash 불일치 / 요청 ID 충돌, 422 잘못된 입력.
- 모든 변경 API는 서버가 인증된 사용자 ID를 기록. 서버에서 넘어갈 수 있는 상태만 허용한다. job별 동일 시점 실행 하나를 보장. token은 서버 측 검증 후 사용, n8n 승인 대체 금지.

## 3. n8n 내부 API 계약 (A/C/D)

모든 요청은 POST, Content-Type JSON, X-Webhook-Token 인증 헤더. 테스트 Webhook과 운영 Webhook을 구분하고, 운영 경로 사용 전 workflow를 활성화한다. 서비스 내부에서 호출. URL은 환경변수로 설정.

### 공통 envelope

모든 요청: JSON 최상위에 job_id, operation_id, mode(mock/live/manual)를 추가한다. operation_id는 동일 외부 작업 재조회/재처리 시 동일한 ID다. 예: job-1:products:v1, job-1:video:1. status는 작업 자체와 HTTP를 구분.

```json
{"ok":true,"operation_id":"job-1:products:v1","data":{"saved_count":2}}
```

```json
{"ok":false,"operation_id":"job-1:video:1","error":{"code":"SUBMISSION_UNKNOWN","message":"외부 작업 여부 대조 필요","retryable":false}}
```

HTTP 응답 유실 및 5xx는 실패 확정이 아니다. 성공 응답도 result 구조와 작업 ID를 검증한다. 결과 불명 시 작업 장부/외부 ID 대조. 승인/영상 생성 요청의 자동 재제출은 금지.

| Workflow | Path | 담당 | 추가 요청 필드 | 성공 data |
|---|---|---|---|---|
| WF01 | /webhook/save-products | A | products: list[Product] | saved_count |
| WF02 | /webhook/get-products | A | job_id | products: list[Product] |
| WF03 | /webhook/update-results | A | result: FinalResult | row_key, updated |
| WF04 | /webhook/generate-video | D | request: VideoRequest | provider_task_id, status |
| WF05 | /webhook/check-video-status | D | provider_task_id, video_version | provider_task_id, status, 임시 결과 URL(완료 시) |
| WF06 | /webhook/save-video | D | 승인된 video 파일 참조/sha256, final metadata | drive_file_id, drive_url |

WF04에서 작업 ID만 반환하고 WF05는 한 번 조회 후 응답한다. D가 완료 영상 파일을 승인 전 임시 저장하고 해시를 계산하여 VideoResult로 정규화한다. 실제 API의 URL/필드/영상 규격은 D가 PoC 이후 확정한다. WF06에서 임의 사용자 URL을 다운로드하지 않도록 공급자 호스트/내부 파일 참조를 검증한다. 파일이 길거나 다운로드/업로드가 오래 걸리면 작업 ID로 비동기화. 현재 계약은 짧은 로컬 시연 기준.

### n8n 노드 구성

- WF01: Webhook → Split Out(body.products, operation_id/job_id 유지) → Edit Fields(row_key 생성) → Sheets Append or Update Row → 결과 집계 → Respond to Webhook. 저장 수는 실제 결과 대조.
- WF02: Webhook → Sheets Get Row(s) → Aggregate → Respond. 빈 결과도 products=[] 반환. state에 데이터가 있으면 호출 생략.
- WF03: Webhook → Edit Fields(result) → Sheets Update Row(row_key) → Respond.
- WF04: Webhook → 검증/요청 매핑 → HTTP Request(영상 POST, 자동 retry off) → 응답 검증/작업 ID 매핑 → Respond. C가 유료 작업 claim을 선행.
- WF05: Webhook → HTTP Request(상태 GET) → Switch(status 정규화) → Respond.
- WF06: Webhook → 파일 참조 검증 → HTTP Request(파일 다운로드)/내부 파일 전달 → Google Drive 업로드 → 파일 ID/링크 확인 → Respond. 중복 장부 및 업로드 후 재조회 필요.

n8n 버전과 실제 Credential 설정에 따라 세부 UI 이름은 달라질 수 있음. JSON workflow export는 각 담당자가 PoC 후 제출.

## 4. Google Sheets 구조

**Products**: row_key = job_id + ":" + product_id (동일 job 상품 중복 기록 감소, DB 제약조건 대체 아님)

| 컬럼 | 의미 |
|---|---|
| row_key | 행 식별자 |
| job_id, product_id | 실행 및 상품 식별 |
| rank | 출처 페이지 표시 순위 |
| name, price_krw, option_label | 실제 확인된 상품 정보 |
| product_url, source_url, image_url, collected_at | 출처 / 수집 메타데이터 |
| mode | mock/live/manual |
| status | DB와 동기화된 표시용 상태 |
| script_version, video_version, drive_url | 최종 결과 |

**Product_Features**(선택 탭): job_id, product_id, feature_id, claim, evidence_id, excerpt, source_url, review_status. 검토 상태는 DB의 파생 표시값이다. 필요한 근거와 자료는 DB/제한된 내부 저장소가 공식 기준. 시트에 API 키나 비공개 임시 링크를 넣지 않는다.

## 5. 최소 업무 DB 설계 (C, 실제 DDL은 개발 시 확정)

```mermaid
erDiagram
    JOBS ||--o{ REVIEWS : has
    JOBS ||--o{ OPERATIONS : records
    JOBS ||--o{ AUDIT_EVENTS : logs
    JOBS {
        string job_id PK
        string request_id UK
        string mode
        string status
        string thread_id UK
    }
    REVIEWS {
        string review_id PK
        string job_id FK
        string stage
        string target_hash
        string decision
        string decision_request_id UK
        string actor_id
        datetime decided_at
    }
    OPERATIONS {
        string operation_id PK
        string job_id FK
        string kind
        string status
        string provider_task_id
        string result_ref
    }
    AUDIT_EVENTS {
        string event_id PK
        string job_id FK
        string event_type
        datetime occurred_at
        string outcome
    }
```

LangGraph checkpointer 자체 테이블은 공식 라이브러리가 관리하도록 하고 위 업무 테이블에 직접 섞지 않는다. 리뷰 대상 스냅샷과 버전/해시, 상태 전이·외부 ID·오류/복구 결과는 영속 저장. 미결정 리뷰의 request_id/actor_id는 NULL 가능. job 및 review 접근 권한은 서버에서 확인.
