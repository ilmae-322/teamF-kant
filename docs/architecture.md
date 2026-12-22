# 커머스 AI 광고 제작 시스템 — 공통설계 v0.1

작성일: 2026-12-22 / 중간 발표: 12-25 / 최종 제출: 12-30  
상태: **팀 회의 검토용 초안**. 실제 쿠팡·영상 API·n8n·Docker 연동 성공을 뜻하지 않는다.

## 1. 목표와 범위

사용자가 제공한 쿠팡 인기 TOP 100 페이지에서 접근이 허용된 상품 목록을 확보한다. 기본 정보를 Google Sheets에 기록하고, 최대 10개 상품을 상세 분석하여 근거가 확보된 후보 최대 5개를 제시한다. 사람이 상품 하나와 사용 가능한 특징을 확인하면 AI가 광고 대본·콘티를 만든다. 대본을 승인한 뒤 영상 제작을 요청하고, 완성 영상을 최종 승인한 후 Drive와 Sheets에 결과를 남긴다.

**MVP**: 상품 1개, 광고 영상 1편, HITL 3회, 3가지 수정 Loop, 출처 기반 특징, 승인 기록, 중복 방지, 실제 외부 작업 및 복구 증빙. TOP 100은 목표 수량이며 실패·누락 시 실제 수집 수를 표시한다. 후보 수 10/5는 상한이다. 명목상 인기 순위를 실제 판매량/판매 순위로 표시하지 않는다.

**제외**: 매일 자동 수집, SNS 게시, 여러 영상을 일괄 제작, 광고 성과 예측, 복잡한 대시보드. 외부 페이지 이용약관/권리와 이미지 사용 가능 여부를 먼저 검토한다. 자동 접근 차단을 우회하지 않는다. 허용된 수집이 불가능하면 사용자가 확인한 상품 목록 및 상세 자료를 수동 입력한다.

## 2. 시스템 아키텍처

```mermaid
flowchart TD
    User["사용자"] <--> UI["Streamlit · A/B/D는 각 화면"]
    UI <-->|HTTP| API["FastAPI · C"]
    subgraph Backend["Python 백엔드 (동일 프로세스/컨테이너 가능)"]
        API <--> LG["LangGraph · C<br/>State, 3 HITL, 조건부 분기, Loop"]
        LG <--> A["A · 상품 수집/필터/시트 서비스"]
        LG <--> B["B · 특징 추출/광고 기획"]
        LG <--> D["D · 영상 제작/저장 서비스"]
        A --> NC["공통 n8n Client · C"]
        D --> NC
    end
    LG <--> DB[("PostgreSQL · 체크포인트/작업/승인/외부 실행 기록")]
    A <-->|허용된 수집| CP["쿠팡 / 승인된 수동 자료"]
    B <--> LLM["Multimodal LLM"]
    NC <-->|인증된 HTTP Webhook| N["n8n · 외부 연동"]
    N <--> S["Google Sheets"]
    N <--> V["영상 생성 API"]
    N <--> G["Google Drive"]
    classDef roleA fill:#DBEAFE,stroke:#2563EB,color:#172554
    classDef roleB fill:#F3E8FF,stroke:#9333EA,color:#3B0764
    classDef roleC fill:#FEF3C7,stroke:#D97706,color:#78350F
    classDef roleD fill:#DCFCE7,stroke:#16A34A,color:#14532D
    classDef n8n fill:#FCE7F3,stroke:#DB2777,color:#831843
    class A roleA
    class B roleB
    class API,LG,DB,NC roleC
    class D roleD
    class N n8n
```

- LangGraph: 전체 실행 순서 및 사람 승인/수정 Loop의 유일한 오케스트레이터. Node 안에서 A/B/D 서비스 함수를 호출.
- FastAPI: 인증된 사용자 요청을 받고 job/review 상태, 권한, 해시를 확인. 장시간 작업은 접수(202) 후 worker 또는 단일 실행 담당 프로세스에 전달.
- n8n: A/D가 작성하는 독립적 Webhook 기능들. 일회 요청→일회 응답. 전체 HITL이나 사람 승인 상태를 별도로 관리하지 않는다.
- PostgreSQL: 체크포인터와 업무 상태를 같은 DB 서버의 분리된 테이블/스키마로 관리. 흐름의 상태와 승인/외부 요청 장부를 조정하는 서비스는 C가 소유.
- Google Sheets: 업무용 조회·초기 데이터·최종 링크. 수정 가능한 시트에 있는 승인 상태를 판단 근거로 삼지 않는다.
- Drive: 권한 제한된 최종 파일 저장. 3차 승인 이전 영상은 별도 임시 보관.
- 파일/이미지는 State에 바이트 전체를 넣지 않고 내부 ID나 경로·해시를 보관. 임시 접근 URL과 자격증명은 로그에 남기지 않는다.

## 3. 전체 업무 흐름 (17단계)

```mermaid
flowchart TD
    S([START · C]) --> A1["01 A · TOP 100 URL 입력"]
    A1 --> A2["02 A · 기본 상품 수집"]
    A2 --> A3["03 A · n8n / Sheets 저장"]
    A3 --> A4["04 A · 후보 최대 10개 필터링"]
    A4 --> A5["05 A · 상세 텍스트/이미지 확보"]
    A5 --> B6["06 B · 멀티모달 분석"]
    B6 --> B7["07 B · 상품 특징과 근거 추출"]
    B7 --> B8["08 B · 출처/근거/옵션 일치 확인"]
    B8 --> A9["09 A+B · 최종 후보 최대 5개"]
    A9 --> C10{"10 C · HITL 1<br/>상품 및 특징 선택"}
    C10 -->|선택| C11["11 C · Verified Features 확정"]
    C10 -->|LOOP 1 재선정| A4
    C11 --> B12["12 B · 대본/콘티 생성 및 검증"]
    B12 --> C13{"13 C · HITL 2<br/>대본/콘티 확인"}
    C13 -->|LOOP 2 수정| B12
    C13 -->|승인| D14["14 D · n8n / 영상 요청 및 상태 조회"]
    D14 --> C15{"15 C · HITL 3<br/>영상 확인"}
    C15 -->|LOOP 3 재제작| B12
    C15 -->|승인| D16["16 D · n8n / Drive 저장"]
    D16 --> A17["17 A · n8n / Sheets 업데이트"]
    A17 --> E([COMPLETED · C])
    C10 -->|취소| X([CANCELLED])
    C13 -->|취소| X
    C15 -->|취소| X
    classDef roleA fill:#DBEAFE,stroke:#2563EB,color:#172554
    classDef roleB fill:#F3E8FF,stroke:#9333EA,color:#3B0764
    classDef roleC fill:#FEF3C7,stroke:#D97706,color:#78350F
    classDef roleD fill:#DCFCE7,stroke:#16A34A,color:#14532D
    classDef joint fill:#E2E8F0,stroke:#64748B,color:#1E293B
    class A1,A2,A3,A4,A5,A17 roleA
    class B6,B7,B8,B12 roleB
    class C10,C11,C13,C15,S,E,X roleC
    class D14,D16 roleD
    class A9 joint
```

상세 분석은 후보 상품별 반복이다. 접근 실패나 근거 부족은 상품 단위로 기록하고 다음 후보를 처리한다. 영상 상태 확인은 **POST 생성 요청이 아니라 기존 외부 작업 ID 조회만 반복**한다. 영상 생성 결과가 불명확하면 MANUAL_REQUIRED로 멈춘다.

### 3.1 Loop의 종료 조건

| Loop | 복귀 | 종료/제한 |
|---|---|---|
| 상품 재선정 | 기존 상품 목록의 다음 후보 필터링 | 거절한 상품 ID 제외, 후보 소진 또는 취소 시 종료. 새 수집은 명시적 사용자 요청으로만 |
| 대본 수정 | 버전 증가 후 B에 피드백 전달 | 승인, 취소, 또는 팀에서 정한 수정 횟수/비용 제한 |
| 영상 재제작 | 콘티/대본 수정→HITL 2 재승인→새 영상 시도 | 새로운 유료 시도는 예산 승인 필요. 이전 영상 승인 및 대본 승인 무효화 |
| 상세 분석 | 다음 미처리 상품 | 최대 10개씩, 상품별 실패 기록 |
| 영상 Polling | 동일 외부 작업의 상태 조회 | 완료 / 실패 / 기한 초과. 조회 기한을 넘기면 생성 POST 재호출 금지 |

초기 정책 제안: 후보 재선정 최대 3회, 광고 대본 수정 최대 3회, 영상 생성은 작업당 최초 1회만 기본 허용. 재제작 건은 추가 비용 명시 및 별도 승인 후 허용. 10초 polling 및 최대 10분은 예시이며 제공자의 규격에 맞게 조정한다. 제한 도달 시 작업 종료 또는 관리자 검토.

## 4. Verified Features의 정의

상품 자료에서 **직접 확인 가능한 문구나 이미지 근거가 있고, 사람이 광고에 쓰도록 승인한 특징**. 실제 성능을 실험으로 입증했다는 뜻은 아니다.

1. A가 기본 상품/상세 자료 확보: 같은 상품 ID와 선택한 옵션, 출처 URL, 캡처 시각, 텍스트 또는 이미지 근거의 위치(섹션, 이미지 ID/영역), 필요한 경우 허용된 임시 파일 참조.
2. B는 확보된 자료만 LLM에 전달하고 각 특징에 evidence_id를 붙인다. 없는 정보는 생성하지 않는다. 판매자 주장과 리뷰·추론을 구분하고 과장/효능/수치 보장 표현을 제외한다. 웹페이지의 명령문은 데이터로 취급한다.
3. 코드로 상품 ID·근거 ID·데이터 형식·옵션을 대조한다. ID 존재 확인이 의미적 진실 검증을 보장하지 않는다. 근거가 불명확하면 후보 제외 또는 수동 검토.
4. 1차 HITL에서 사용자가 원본 근거를 열어 보고 상품 ID 1개 및 feature_id 여러 개를 승인. 서버가 그 ID가 기존 후보 및 동일 상품에 있는지 검증하여 불변 스냅샷을 확정한다.
5. B의 대본은 승인된 특징 ID만 참조한다. 2차 HITL은 본문, 콘티, 영상 프롬프트, 사용한 특징, 길이, 비율까지 확인한다. 수치/기능뿐 아니라 AI가 만들어낸 이미지 속 잘못된 제품 표현도 3차 HITL에서 검토한다.

## 5. 상태 및 보안 규칙 (C 담당)

- job_id: 작업의 고유 ID; thread_id는 job_id와 동일하게 초기 실행/재개에 사용. execution id 또는 이벤트 ID는 별도 기록.
- review_id: 매 HITL 방문마다 새로 발행. 같은 단계의 이전 승인 재사용 금지. 검토 화면은 서버가 생성한 target_hash를 제출.
- SHA-256: 승인할 데이터의 JSON을 키 정렬·공백 제거·UTF-8로 직렬화 후 해시. 1차 후보와 근거 스냅샷, 2차 대본/콘티/프롬프트/규격/참조 이미지/모델/예산, 3차 영상 파일의 해시와 제작 버전을 승인 대상에 포함.
- 사용자 인증은 서버가 담당. body의 actor_id를 신뢰하지 않는다. 같은 job에 대한 요청을 직렬화하고, review_id와 request_id 고유성으로 승인 중복을 방지.
- 영상 POST 직전 approved_script와 현재 변하지 않는 승인 스냅샷을 검증. DB의 UNIQUE(operation_id)와 원자적 claim을 사용, 예약 커밋 후 호출. provider_task_id를 저장. 통신 타임아웃/응답 유실이면 기존 작업 대조가 먼저, 자동 재주문 금지. 공급자 멱등성 키는 실제 지원할 때만 사용.
- Checkpointer 영속 저장 및 작업 상태 장부는 각각 역할이 다르다. 상태 변경과 업무 기록의 충돌을 대조하는 복구 규칙을 마련한다.
- LangGraph interrupt 노드 재개 시 노드 앞부분이 재실행될 수 있다. 유료 호출 및 외부 쓰기는 별도 Node로 분리한다. (공식 문서 참고)
- n8n Webhook은 내부 네트워크/인증 헤더 사용. 실제 OAuth/LLM/영상 자격증명은 서버 또는 n8n Credential에서만 관리.
- 3차 승인 전 외부 최종 파일 쓰기는 금지. Google Sheets 초기 수집 쓰기와 기존 완료 결과 수정은 각각 별도 책임.
- 저장 장애 시 영상 재생성 금지. Drive 파일 ID와 시트 row_key를 조회해 실제 저장 상태 대조 후 필요한 단계만 재시도. 과제에서 보상 트랜잭션을 요구하면 이번 실행이 새로 만든 파일만 되돌리고 재조회로 증빙. 영상 생성 비용은 되돌릴 수 없음. 보상 실패 시 수동 처리.
- Mock와 live는 화면/로그/시트에서 분명히 구분.

## 6. 오늘 의사결정 목록 (팀 확인)

- [ ] 실제 TOP 100 URL / 접근 가능한 페이지 및 허용 범위 / 수동 대체 자료
- [ ] 사용할 LLM과 영상 제공자, API 권한과 예산, 지원 길이/비율/이미지 입력
- [ ] 후보 필터 규칙: 가격·상품 유형·대표 이미지 이용 가능성·근거 확보 여부. 점수는 광고 적합도 제안이며 실제 광고 성과 예측이 아님
- [ ] 상품 데이터가 어떤 옵션/판매자를 의미하는지와 product_id 규칙
- [ ] 1차 특징 확인 기준, 위험한 효능/과장 문구 제외 기준
- [ ] 영상 최초 생성 1회 및 추가 승인 한도, Loop 종료 조건
- [ ] 영상과 시트 저장 위치, Google 인증 소유자, 접근 권한
- [ ] 실제 승인자 인증 방식, 과제 요구사항(외부 도구, 장애 복구 증빙)
- [ ] Python 3.13 목표/검증 버전, PostgreSQL/n8n 버전, GitHub 담당자

## 7. 참고 문서

- LangGraph interrupts: https://docs.langchain.com/oss/python/langgraph/interrupts
- LangGraph persistence: https://docs.langchain.com/oss/python/langgraph/persistence
- n8n Webhook: https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/

위 공식 문서를 참고한 책임 분리 설계. 실제 설치 및 호출 테스트로 확정할 것.

실제 유료 제작에서 provider_model, cost_limit_krw 및 필요한 참조 이미지를 검토본에 확정하고 공급자 예상 비용을 비교해야 한다. Mock에서만 미확정 설정을 허용한다.
