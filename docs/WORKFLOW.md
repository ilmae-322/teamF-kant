# 팀 워크플로우

**쿠팡 인기 상품에서 하나를 골라 광고 영상을 만들고 Drive에 저장한다.** n8n이 단계를 잇고, 사람은 세 번 확인한다(HITL).

## 전체 흐름

```mermaid
flowchart TD
    S(["START<br/>쿠팡 인기 TOP 100 URL 입력"]) --> A1
    subgraph P1["PHASE 1 · AI 상품 수집 및 중복 제거"]
        A1["A · 인기 상품 최대 100개 수집"] --> A2["A · 시트의 기존 상품 조회"]
        A2 --> A3["A · 상품 ID 비교, 중복 제거"] --> A4{"신규 상품 존재?"}
        A4 -->|있음| A5["A · 신규 상품만 시트에 저장"]
    end
    A4 -->|없음| END0(["신규 상품 없음 · 정상 종료"])
    A5 --> B1
    subgraph P2["PHASE 2 · 상품 필터링 및 상세 분석"]
        B1["A · 후보 상품 최대 10개 선정"] --> B2["A · 후보별 상세 자료 수집"]
        B2 --> B3["B · 상품 특징과 출처·근거 추출"] --> B4["A+B · 최종 후보 최대 5개 선정"]
    end
    B4 --> H1{"HITL 1 · C<br/>상품 1개 선택, 특징 확인"}
    H1 -->|"LOOP 1 상품 재선정"| B1
    H1 -->|승인| V["C · Verified Features 확정"]
    V --> C1
    subgraph P3["PHASE 3 · AI 광고 기획"]
        C1["B · 광고 전략, 타깃, 카피, 대본, 콘티<br/>영상 생성 프롬프트 작성"]
    end
    C1 --> H2{"HITL 2 · C<br/>광고 대본, 콘티 확인"}
    H2 -->|"LOOP 2 대본 수정"| C1
    H2 -->|승인| D1
    subgraph P4["PHASE 4 · AI 영상 제작"]
        D1["D · 승인된 광고 기획안 확인"] --> D2["D · 영상 생성 API 호출<br/>완료 상태 확인"]
        D2 --> D3["D · 생성 영상 미리보기"]
    end
    D3 --> H3{"HITL 3 · C<br/>최종 영상 확인"}
    H3 -->|"LOOP 3 영상 재제작"| C1
    H3 -->|최종 승인| E1
    subgraph P5["PHASE 5 · 최종 결과물 관리"]
        E1["D · Drive에 최종 영상 저장"] --> E2["A · 시트에 결과 업데이트"]
    end
    E2 --> F(["COMPLETED"])

    classDef human fill:#fff3cd,stroke:#b7791f,color:#3b2f00
    class H1,H2,H3,V human
```

노란색은 사람이 확인하는 단계다. **LOOP 3은 Phase 3으로 돌아가므로** 기획을 고친 뒤 HITL 2를 다시 거친다.

## 폴더와 담당

| 폴더 | 담당 | 받는 것 | 넘기는 것 |
|---|---|---|---|
| [`phase1_collect`](../workflows/phase1_collect/README.md) | A | TOP 100 URL | 시트에 저장된 신규 상품 |
| [`phase2_analyze`](../workflows/phase2_analyze/README.md) | A, B | 신규 상품 | 특징과 근거가 정리된 후보 최대 5개 |
| [`hitl`](../workflows/hitl/README.md) | C | 후보, 기획안, 영상 | 승인 결과, 확정된 특징 |
| [`phase3_plan`](../workflows/phase3_plan/README.md) | B | 확정된 특징, 수정 요청 | 대본, 콘티, 영상 프롬프트 |
| [`phase4_video`](../workflows/phase4_video/README.md) | D | 승인된 기획안 | 영상 미리보기 |
| [`phase5_deliver`](../workflows/phase5_deliver/README.md) | D, A | 최종 승인된 영상 | Drive 주소와 시트 기록 |

단계끼리 주고받는 형식은 [`shared/DATA.md`](../shared/DATA.md)에 있다. **다른 파트에 영향을 주므로 바꾸기 전에 팀에 알린다.**

## 각자 작업하는 방법

1. 자기 폴더의 README에서 받는 것과 넘기는 것을 확인한다.
2. 앞 단계가 아직 없으면 [`shared/samples`](../shared/samples)의 예시로 먼저 만든다.
3. n8n에서 워크플로우를 내보내 자기 폴더에 `workflow.json`으로 저장한다.
4. 커밋 전에 파일을 열어 **API 키, 시트 주소, 이메일, 실행 데이터**가 들어 있지 않은지 확인한다. 이 저장소는 공개되어 있다.

## 그림에 없어서 팀이 정할 것

| 정할 것 | 이유 | 제안 |
|---|---|---|
| **상품과 상세 자료를 모으는 방법** | 쿠팡 `robots.txt`가 AI 봇과 수집 프로그램을 막고 있어 AI Agent로 자동 수집하면 차단되거나 문제가 될 수 있다 | API 승인 전에는 사람이 링크와 캡처를 넣는다 |
| **음성, 자막, 광고 표시를 넣는 단계** | 영상 생성만으로는 한글 자막과 광고 표시를 안정적으로 넣기 어렵다 | Phase 4의 미리보기 전에 D가 편집 |
| **반복 횟수** | LOOP에 한도가 없으면 비용이 계속 든다 | 각 LOOP 최대 2번. 넘으면 중단하고 팀이 결정 |
| **거절했을 때** | 그림에는 승인과 수정만 있다 | 상태를 `중단`으로 바꾸고 끝낸다 |
| **영상만 다시 만들 때** | 대본은 괜찮고 영상만 어색해도 Phase 3부터 다시 한다 | 우선 그림대로 하고, 번거로우면 Phase 4로 가는 길을 추가 |
| **유튜브 업로드** | 그림은 Drive 저장에서 끝난다 | 시연은 Drive까지. 업로드는 나중에 |

## 지금 상태

폴더, 담당, 데이터 형식, 예시만 있다. **n8n 워크플로우는 아직 하나도 없다.** 이전에 만든 Python 연습용 코드는 [`archive/python-prototype`](../archive/python-prototype/README.md)에 보관했다.

**29일 목표:** 상품 한 개로 START부터 COMPLETED까지 한 번 이어지게 한다.
