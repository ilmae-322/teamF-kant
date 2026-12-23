# Commerce AI — 4인 팀 공통설계 v0.1

2026년 12월 22일 · 오늘 회의에서 합의할 초안  
중간 발표: 12월 25일(금) · 최종 제출: 12월 30일(수)

## 1. 목표와 MVP

쿠팡 인기 TOP 100 페이지의 상품 자료 확보 → Google Sheets 관리 → 후보 최대 10개 상세 분석 → 최종 후보 최대 5개 → 사람이 상품 1개와 근거가 확인된 특징 승인 → 광고 대본·콘티→ 사람 승인 → AI 영상 생성 → 사람 최종 승인 → Drive 저장 및 Sheets 업데이트.

- LangGraph 중심, n8n은 외부 서비스 연동 전용.
- 중요 의사결정은 3회 HITL에서만 진행.
- 인기 표시 순위와 실제 판매량을 구분. 수집 실패/누락을 숨기지 않음.
- 외부 접근/사용 권한과 영상 API 비용이 확인되지 않았으므로, 허용된 수동 자료 및 Mock fallback 준비.
- 3차 승인 이전에는 완성 영상의 최종 저장 금지.

## 2. 아키텍처

```mermaid
flowchart TD
    U["사용자"] <--> UI["Streamlit UI · A/B/D"]
    UI <--> API["FastAPI · C"]
    API <--> LG["LangGraph · C<br/>3 HITL / State / Loop"]
    LG <--> A["A · 상품 수집/필터"]
    LG <--> B["B · 특징 추출/대본"]
    LG <--> D["D · 영상 제작/저장"]
    LG <--> DB[("PostgreSQL · 실행/승인/체크포인트")]
    A <--> CP["쿠팡/확인된 수동 자료"]
    B <--> LLM["Multimodal LLM"]
    A --> N["n8n · 인증된 Webhook"]
    D --> N
    N <--> GS["Google Sheets"]
    N <--> VP["영상 API"]
    N <--> GD["Google Drive"]
    classDef a fill:#DBEAFE,stroke:#2563EB,color:#172554
    classDef b fill:#F3E8FF,stroke:#9333EA,color:#3B0764
    classDef c fill:#FEF3C7,stroke:#D97706,color:#78350F
    classDef d fill:#DCFCE7,stroke:#16A34A,color:#14532D
    classDef n fill:#FCE7F3,stroke:#DB2777,color:#831843
    class A a
    class B b
    class LG,API,DB c
    class D d
    class N n
```

## 3. 17단계 실행 흐름

```mermaid
flowchart TD
    S([START]) --> A1["01 A · TOP 100 URL 입력"]
    A1 --> A2["02 A · 기본 상품 수집"]
    A2 --> A3["03 A · Sheets 저장 / n8n"]
    A3 --> A4["04 A · 후보 최대 10개 필터링"]
    A4 --> A5["05 A · 상세 자료 수집"]
    A5 --> B6["06 B · 텍스트/이미지 분석"]
    B6 --> B7["07 B · 특징/근거 추출"]
    B7 --> B8["08 B · 출처 및 근거 대조"]
    B8 --> AB["09 A+B · 후보 최대 5개"]
    AB --> H1{"10 C · HITL 1 상품과 특징"}
    H1 -->|재선정 LOOP 1| A4
    H1 -->|선택/확인| VF["11 C · Verified Features"]
    VF --> B12["12 B · 광고 대본/콘티 생성"]
    B12 --> H2{"13 C · HITL 2 대본 확인"}
    H2 -->|수정 LOOP 2| B12
    H2 -->|승인| D14["14 D · 영상 생성/조회 / n8n"]
    D14 --> H3{"15 C · HITL 3 영상 확인"}
    H3 -->|재제작 LOOP 3| B12
    H3 -->|최종 승인| D16["16 D · Drive 저장 / n8n"]
    D16 --> A17["17 A · Sheets 업데이트 / n8n"]
    A17 --> END([COMPLETED])
    H1 -->|취소| X([CANCELLED])
    H2 -->|취소| X
    H3 -->|취소| X
    classDef a fill:#DBEAFE,stroke:#2563EB,color:#172554
    classDef b fill:#F3E8FF,stroke:#9333EA,color:#3B0764
    classDef c fill:#FEF3C7,stroke:#D97706,color:#78350F
    classDef d fill:#DCFCE7,stroke:#16A34A,color:#14532D
    class A1,A2,A3,A4,A5,A17 a
    class B6,B7,B8,B12 b
    class H1,VF,H2,H3 c
    class D14,D16 d
```

상품 재선정은 거절 상품을 제외하고 기존 데이터에서 다시 필터링. 대본 수정 시 버전 증가. 영상 재제작은 대본/콘티 수정 및 2차 재승인 후 새 영상 요청. 상세 분석은 상품별 반복, 영상 Polling은 동일 작업 ID의 상태만 확인. 비용 발생 요청을 자동으로 다시 보내지 않음.

## 4. 4인 역할 및 인계

| 담당 | 실제 개발 | 인계/완료 기준 |
|---|---|---|
| A 데이터 | 기본 수집, 상세 자료, 필터링, n8n Sheets, 1차 UI | Product/ProductDetail 및 시트 저장 결과 |
| B 광고 AI | 멀티모달 특징 추출, 근거 대조, 광고 카피·대본·콘티, 2차 UI | Candidate/AdScript 및 피드백 수정 |
| C 백엔드 | FastAPI, LangGraph, State, 3단계 HITL, 승인/DB, 멱등성, 공통 n8n client | 전 단계 실행 및 상태 재개, 중복 요청 차단 |
| D 영상 | n8n 영상 요청·조회, 미리보기, 영상 검수, Drive, 3차 UI | VideoResult/FinalResult |

C는 다른 세 팀원이 만든 함수를 호출한다. 승인 화면은 각 담당자가 구현하되 승인 권한·이력과 다음 단계는 C가 제어한다.

## 5. 팀 공통 계약

| 순서 | 데이터 |
|---|---|
| A → B | ProductDetail: 상품 ID, 순위, 상품명, 가격, URL, 상세 근거 |
| B → C | Candidate: 상품 특징 및 근거 ID, 광고 적합도 |
| C → B | VerifiedFeature: 사람이 승인한 특징과 승인 기록 |
| B → C | AdScript: 대본/콘티/프롬프트/버전/특징 ID/규격 |
| C → D | VideoRequest: 승인된 대본 스냅샷, 작업 ID 및 제작 버전 |
| D → C | VideoResult: 외부 ID/상태, 임시 영상/파일 해시 |
| D → A (C 경유) | FinalResult: Drive 파일 ID/URL, 제품 및 제작 버전 |

Verified Features는 상품 상세 근거를 사람이 확인해 광고에 사용하도록 승인한 특징이며 성능의 독립적 입증이 아니다. AI의 근거 ID 대조만으로 대본·이미지의 허위 표현을 전부 판별할 수 없으므로 2차/3차 HITL에서 실제 내용을 확인한다.

공통 코드는 ZIP의 schemas.py, contracts.py, state.py, interfaces.py 참고. Mock 상품 2개를 함께 사용.

### n8n 노드 구성

| 이름 | 담당 | 노드 |
|---|---|---|
| WF01 상품 저장 | A | Webhook → Split Out → Edit Fields → Sheets → Aggregate → Respond |
| WF02 상품 조회 (선택) | A | Webhook → Sheets Get Rows → Aggregate → Respond |
| WF03 결과 갱신 | A | Webhook → Edit Fields → Sheets Update → Respond |
| WF04 영상 제출 | D | Webhook → 입력 검증 → HTTP Request → 결과 검증 → Respond |
| WF05 상태 조회 | D | Webhook → HTTP Request → Switch → Respond |
| WF06 영상 저장 | D | Webhook → 파일 검증/다운로드 → Drive Upload → Respond |

C가 공통 Webhook 호출 규격과 인증을 정의. n8n에서 HITL을 중복 구현하지 않는다.

## 6. 오늘 합의 체크리스트

- [ ] A/B/C/D 담당 확정 및 공통 UI 책임 분리
- [ ] 실제 TOP 100 링크와 접근 가능/허용 범위 검증; 실패 시 수동 자료
- [ ] 광고 후보 필터 조건 및 Verified Features 확인 기준 합의
- [ ] LLM, 영상 생성 API의 계정/비용/지원 규격 확인
- [ ] 공통 Schema, State, API 및 Webhook 계약 합의
- [ ] 1차 상품 확인, 2차 대본 확인, 3차 영상 확인 UI/API 연결 방식 확정
- [ ] 재선정/수정/비용 허용 횟수와 취소 규칙 합의
- [ ] Google Sheets/Drive 계정과 저장 위치 확정
- [ ] GitHub repo/브랜치, 환경변수/비밀키 관리, n8n 버전 고정 계획
- [ ] Mock 데이터를 공통 배포하고 계약 테스트 실행
- [ ] 과제 평가 항목(실제 외부 도구, 복구 시연 등) 재확인
- [ ] 24일 오후 통합 시간 및 25일 발표 범위 확정

## 7. 작업 일정

| 날짜 | 핵심 목표 |
|---|---|
| 12/22 화 | 공통 설계 확정, PoC, 코드 계약 공유 |
| 12/23 수 | A/B/C/D 각자 입력/출력 확보 |
| 12/24 목 | Mock 중심 전체 연결, 오후 통합 |
| 12/25 금 | 3단계 HITL과 대본 수정 Loop 실제 시연, Mock/실제 구분 |
| 12/26~27 | 예비 기간 (필수 작업 배정 안 함) |
| 12/28 월 | 실제 서비스 연동, 보안/멱등성/복구 보완 |
| 12/29 화 | 최종 E2E 및 장애 시험, 코드 완성, 시연 준비 |
| 12/30 수 | 리허설 및 발표/제출 |

## 8. 오늘 만들어 둔 파일의 범위

공통 설계 문서, Pydantic 스키마, State 타입, 함수 계약, n8n HTTP 예시, Mock 상품 2개, 단위 계약 테스트 9개, n8n/PostgreSQL 초기 Compose 초안. 공통 계약 테스트는 Python 3.12/Pydantic 2 환경에서 통과. 실제 API, LangGraph 실행, Docker 런타임, DB, 화면은 구현/연동 전 상태이며 팀이 내일부터 작업할 범위다. 프로젝트 이름/후보 수/기술 버전/예산은 제안으로 팀 확인이 필요하다.

참고: [LangGraph interrupt 공식 문서](https://docs.langchain.com/oss/python/langgraph/interrupts), [n8n Webhook 공식 문서](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/).
