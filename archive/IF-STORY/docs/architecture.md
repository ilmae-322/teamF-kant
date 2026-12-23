# 구성과 승인 경계

```mermaid
flowchart TD
    A[인증 웹훅과 중복 검사] --> B[Jimaku 조회와 자막 분석]
    B --> C[Gemini 집필과 콘티 검증]
    C --> D{WAITING_PRODUCTION}
    D -->|거절| X[외부 변경 없이 종료]
    D -->|수정| C
    D -->|승인| E[Gemini 영상 제출 및 결과 조회]
    E --> F{WAITING_STORAGE}
    F -->|재제작 요청| C
    F -->|거절| Y[등록 중단 및 생성 이력 유지]
    F -->|승인| G[Drive 파일 저장]
    G --> H[Notion 등록]
    H -->|결과 일치| I[완료]
    H -->|실패 확정| J[보상 후 재조회]
    J -->|실패| K[수동 처리]
```

서버는 실행 ID와 이벤트 ID를 분리한다. 두 승인 모두 Checkpointer에 저장하고 interrupt로 중단한다. 승인자 인증과 실행·단계·버전·체크포인트 대조 후 같은 thread에서 재개한다. 재제작은 버전을 올리고 새 제작 승인을 받는다. UI는 외부 쓰기 권한을 보유하지 않는다.

공유 상태는 [state.py](../src/if_story/workflow/state.py)에 둔다. 분기 함수는 인증을 대체하지 않는다. 승인 대기 노드와 쓰기 노드를 분리하고 외부 변경 직전 단계별 실행 키를 검사한다.
