# 공통 계약 v0.2 팀 전달본

이번 변경은 최종 업무 흐름을 공통 Schema/Contracts에 반영한 협의용 초안이다.
실행 흐름에서는 아래 네 단계 승인을 모두 거쳐야 한다.

```text
HITL1 product  : 상품만 선택하거나 재선택
분석            : AI가 특징·이미지·근거 후보를 준비
HITL2 analysis  : 특징과 이미지 승인 / reanalyze 요청
HITL3 script    : 대본·콘티·프롬프트 승인
HITL4 video     : 영상 승인
```

## 변경 파일

- `app/shared/schemas.py`
  - `ProductImage` 추가
  - `ProductDetail.images` 추가
  - `VerifiedImage` 추가
  - `ReviewRequest.stage`에 `analysis` 추가
  - `ReviewRequest.action`에 `reanalyze` 추가
  - `ReviewRequest.image_ids` 추가
  - `JobStatus.WAITING_ANALYSIS` 추가
- `app/shared/contracts.py`
  - `verify_analysis_selection()` 추가
- `app/orchestration/state.py`
  - `verified_images`, `analysis_attempt_count`, `review_stage=analysis` 추가

## API 요청 예시

### HITL1 상품 선택

```json
{
  "request_id": "ui-product-001",
  "review_id": "job-1:product:1",
  "stage": "product",
  "target_hash": "<GET review의 SHA-256>",
  "action": "approve",
  "product_id": "MOCK-P001"
}
```

기존 v0.1의 `feature_ids` 포함 상품 승인 요청은 오케스트레이터가 409로 거부한다.
HITL1에서는 상품만 선택하고 특징은 HITL2에서 확정하도록 클라이언트를 수정해야 한다.
구형 `verify_selected_features` 함수는 과거 계약 검사 용도로만 남아 있다.

### HITL2 특징·이미지 승인

```json
{
  "request_id": "ui-analysis-001",
  "review_id": "job-1:analysis:1",
  "stage": "analysis",
  "target_hash": "<선택 상품 Candidate의 SHA-256>",
  "action": "approve",
  "product_id": "MOCK-P001",
  "feature_ids": ["F001"],
  "image_ids": ["IMG001"]
}
```

### HITL2 재분석 요청

```json
{
  "request_id": "ui-analysis-retry-001",
  "review_id": "job-1:analysis:1",
  "stage": "analysis",
  "target_hash": "<현재 분석 대상 SHA-256>",
  "action": "reanalyze",
  "feedback": "이미지의 출처와 특징 근거를 다시 확인해 주세요"
}
```

`reanalyze`는 실패 확정이 아니다. 현재 Mock은 feedback을 기록하고 같은 가상 분석
결과에 대해 새 검토를 연다. 실제 재분석 서비스 호출은 아직 연결하지 않았다.
분석 시도는 최초 포함 3회까지이며 초과하면 MANUAL_REQUIRED로 전환한다.

## 팀원이 지켜야 할 규칙

1. `VerifiedFeature`와 `VerifiedImage`는 HITL2 승인 이후에만 생성한다.
2. `image_ids`는 `ProductDetail.images[].image_id`에 존재하는 값만 사용한다.
3. 이미지와 특징의 근거 ID는 `ProductDetail.evidence`에 존재해야 한다.
4. 대본은 `verified_features`에 포함되지 않은 feature ID를 사용할 수 없다.
5. 대본·콘티·영상 프롬프트가 바뀌면 기존 승인 hash를 재사용하지 않는다.
6. `actor_id`는 클라이언트 요청값이 아니라 인증 미들웨어가 주입해야 한다.
7. 실제 외부 쓰기 전에는 operation 장부를 기록하고, 응답이 불명확하면 자동 재제출하지 않는다.

## 아직 팀 협의가 필요한 부분

- 실제 이미지 제공자의 URL/asset_ref와 허용 호스트
- `ProductImage`의 필수 이미지 수와 대표 이미지 규칙
- 실제 LangGraph checkpointer 및 PostgreSQL migration
- 인증·인가 방식과 승인자 role
- n8n WF04~WF06의 실제 응답 필드

로컬 Mock에서는 외부 서비스를 호출하지 않는다. `tests/test_mock_workflow.py`가 상품 선택,
분석 승인, 재분석, 대본/영상 승인 흐름을 검증한다.

## 수정된 실행 계약

- 대본 생성 Protocol에 키워드 인자 `verified_images`를 추가했다. B 담당 구현은 이 인자를
  지원해야 한다. Mock은 선택 순서의 첫 이미지를 대표 이미지로 사용하고 나머지는 상태에 보관한다.
- 승인 이미지 URL은 대본의 `reference_image_url`과 VideoRequest에 전달되며 대본 승인 대상에 포함된다.
- 승인 저장·상태 변경·감사 로그·요청 응답 영수증을 하나의 SQLite 트랜잭션으로 저장한다.
  중간 오류는 전체 롤백한다. 같은 요청/승인자는 원래 응답을 돌려받고, 내용이나 승인자가
  다르면 충돌로 거부한다. 이 보장은 Mock 내부 DB 변경에 한정된다.
- 상품 재선택은 제외 상품을 다시 선택하지 못하게 하며, 후보 소진 또는 3회 재선택 시 수동 전환한다.
- 영상 재생성은 video_version과 operation/review ID를 증가시킨다.
- 로컬 API는 환경변수 토큰으로 단일 승인자를 확인한다. 다중 사용자별 인가는 미구현이다.
