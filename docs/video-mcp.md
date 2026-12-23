# Commerce AI | 영상 제작과 보관

공통 계약 v0.2의 [4단계 HITL](contracts-v0.2-handoff.md)을 따른다. D는 HITL 3 승인 이후 n8n과 Higgsfield MCP를 사용해 영상을 제작하고 HITL 4 승인본을 보관한다. n8n Cloud의 OAuth2 연결과 도구 선택, 모의 요청은 확인했다. 전체 실연동은 검증 전이다.

```mermaid
flowchart TD
    A[HITL 1에서 선택한 상품 자료 분석] --> B{HITL 2 특징·이미지 선택}
    B -->|재분석| A
    B -->|승인| C[광고 대본·콘티·영상 프롬프트 작성]
    C --> D{HITL 3 대본·프롬프트 승인}
    D -->|수정| C
    D -->|승인| E[LangGraph → n8n WF04]
    E --> F[승인된 영상 지시문과 참조 이미지 검증]
    F -->|제작 조건 변경| C
    F -->|승인 범위 일치| G[MCP Client → Higgsfield 생성 1회]
    G --> H[작업 ID 저장]
    H --> I[LangGraph → WF05 상태 1회 조회]
    I -->|진행 중| J[LangGraph 제한 대기]
    J --> I
    I -->|완료| K[편집·영상 해시·미리보기·크레딧 기록]
    K --> L{HITL 4 최종 영상 승인}
    L -->|재제작 요청| C
    L -->|승인| M[WF06 승인본 Drive 저장]
    M --> N[후속 단계 · Sheets 결과 기록과 Slack 통지]
    M -->|실패| R[실패 결과 대조 및 보상]
    N -->|실패| R
    R -->|복구 확인| S[COMPENSATED]
    R -->|실패 또는 불명확| X
    G -->|제출 결과 불명확| X[재제출 보류 및 수동 대조]
    I -->|조회 한도 초과| X
```

각 승인에서 취소하면 후속 작업을 중단한다. 영상 제작 전에는 C가 작업 키와 승인 버전을 검증한다. GPT를 사용해 형식을 정리하더라도 승인된 프롬프트나 상품 정보가 바뀌면 HITL 3으로 되돌린다.

## D 담당의 첫 연결 시험

1. n8n MCP Client에서 [공식 연결 안내](https://higgsfield.ai/mcp)에 따라 `https://mcp.higgsfield.ai/mcp` 인증을 시도한다. ChatGPT에 연결된 로그인은 공유되지 않으므로 n8n의 별도 연결을 확인한다.
2. 생성 호출 없이 도구 목록을 확인한다. 영상 제출, 작업 ID 반환, 해당 ID로 상태 조회, 결과 파일 수신을 지원하는지 기록한다. 지원하지 않는 기능이 있으면 C와 인터페이스를 다시 정한다.
3. 기존 [영상 서비스 계약](../app/video/README.md)의 WF04·WF05·WF06 입출력을 유지한다. GPT에는 생성 권한을 주지 않고 n8n이 검증된 요청만 제출한다. MCP 인증 정보는 n8n Credentials에 보관한다.
4. 계정·비용·생성 건수 승인 후 테스트 1건을 진행한다. 같은 operation_id를 다시 받으면 기존 결과를 반환한다. 응답을 잃었을 때 자동으로 다시 생성하지 않는다.
5. Drive 저장 이후 Sheets 갱신 실패가 확정되면 이번 실행에서 생성한 파일만 보상하고 재조회한다. 생성 크레딧은 복구 대상에서 제외한다.

승인·반복·중복 제어는 C의 LangGraph가 맡는다. D는 MCP 연결과 영상 서비스, 검수 화면 및 승인본 보관을 맡는다. Google Sheets, Higgsfield, Google Drive 각각의 실제 호출 결과를 증빙하고 MCP와 n8n 자체는 별도 외부 도구로 세지 않는다.
