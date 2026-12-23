# Commerce AI | 영상 제작과 보관

**선택한 방식** — n8n에서 GPT로 승인된 콘티를 영상 지시문으로 변환하고, MCP Client로 Higgsfield 도구를 호출한다. [기존 17단계 설계](https://github.com/ilmae-322/teamF-kant/blob/f5984e8abdb168449080ebdf104079e121e04ab2/docs/architecture.md)의 14단계 연결 방식을 변경한다. 현재는 설계 단계이며 n8n 인증과 생성·조회 도구는 검증 전이다.

```mermaid
flowchart TD
    A[상품 자료 수집과 근거 검증] --> B{1차 상품과 특징 승인}
    B -->|재선정| A
    B -->|승인| C[광고 대본과 콘티 작성]
    C --> D{2차 대본과 제작 조건 승인}
    D -->|수정| C
    D -->|승인| E[LangGraph → n8n WF04]
    E --> F[GPT 영상 지시문 변환과 검증]
    F -->|상품·문구·비용 조건 변경| C
    F -->|승인 범위 일치| G[MCP Client → Higgsfield 생성 1회]
    G --> H[작업 ID 저장]
    H --> I[LangGraph → WF05 상태 1회 조회]
    I -->|진행 중| J[LangGraph 제한 대기]
    J --> I
    I -->|완료| K[자막·음성·상품 카드 합성 및 해시 기록]
    K --> L{3차 완성 영상 승인}
    L -->|재제작 요청| C
    L -->|승인| M[WF06 승인본 Drive 저장]
    M --> N[WF03 Sheets 결과 갱신과 재조회]
    G -->|제출 결과 불명확| X[재제출 보류 및 수동 대조]
    I -->|조회 한도 초과| X
```

각 승인에서 취소하면 후속 작업을 중단한다. 첫 승인 전에는 수집 자료를 내부에 임시 보관하고 기존 03단계의 Sheets 쓰기는 승인 이후로 미루는 방안을 팀과 합의한다.

## D 담당의 첫 연결 시험

1. n8n MCP Client에서 [공식 연결 안내](https://higgsfield.ai/mcp)에 따라 `https://mcp.higgsfield.ai/mcp` 인증을 시도한다. ChatGPT에 연결된 로그인은 공유되지 않으므로 n8n의 별도 연결을 확인한다.
2. 생성 호출 없이 도구 목록을 확인한다. 영상 제출, 작업 ID 반환, 해당 ID로 상태 조회, 결과 파일 수신을 지원하는지 기록한다. 지원하지 않는 기능이 있으면 C와 인터페이스를 다시 정한다.
3. 기존 [영상 서비스 계약](../app/video/README.md)의 WF04·WF05·WF06 입출력을 유지한다. GPT에는 생성 권한을 주지 않고 n8n이 검증된 요청만 제출한다. MCP 인증 정보는 n8n Credentials에 보관한다.
4. 계정·비용·생성 건수 승인 후 테스트 1건을 진행한다. 같은 operation_id를 다시 받으면 기존 결과를 반환한다. 응답을 잃었을 때 자동으로 다시 생성하지 않는다.
5. Drive 저장 이후 Sheets 갱신 실패가 확정되면 이번 실행에서 생성한 파일만 보상하고 재조회한다. 생성 크레딧은 복구 대상에서 제외한다.

승인·반복·중복 제어는 C의 LangGraph가 맡는다. D는 MCP 연결과 영상 서비스, 검수 화면 및 승인본 보관을 맡는다. Google Sheets, Higgsfield, Google Drive 각각의 실제 호출 결과를 증빙하고 MCP와 n8n 자체는 별도 외부 도구로 세지 않는다.
