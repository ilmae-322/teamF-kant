# LangGraph C 담당 개발 설계

업무 단계 17개는 화면/업무 관점의 번호다. 실제 그래프는 중단, 검증, 외부 쓰기, 상태 조회를 독립 Node로 분리할 수 있다.

## Node 설계와 반환 State

| Node | 호출 담당 / 구현 | State 반환/조건 |
|---|---|---|
| collect | A 서비스 | products, status |
| save_products | A→n8n WF01 | 저장 성공/실패, 저장 수 및 operation_id는 DB |
| filter | A | candidate_ids, 제외한 IDs |
| analyze | A detail + B extraction/validation | candidates, attempted_product_ids, 실패 이력 DB |
| prepare_product_review | C | review_id, stage=product, target_hash, WAITING_SELECTION |
| review_product | C interrupt | decision |
| commit_product | C | selected_product, verified_features |
| generate_script | B | script, script_version, used_feature_ids |
| prepare_script_review | C | review_id/target_hash/status |
| review_script | C interrupt | decision |
| commit_script | C | approved_script (불변 스냅샷) |
| submit_video | D→WF04 / C 원자적 claim | video_operation_id, provider_task_id, video_version |
| check_video | D→WF05 | video_result, poll_count |
| wait_poll | C | 일정 시간 후 조회만 재개, 장시간 요청 유지 금지 |
| prepare_video_review | C | 실제 임시 영상 sha256, review_id, target_hash, status |
| review_video | C interrupt | decision |
| save_video | D→WF06 | final_result |
| update_sheet | A→WF03 | 저장 확인 |
| finish | C | COMPLETED |
| cancel / fail / manual | C | CANCELLED / FAILED / MANUAL_REQUIRED |

```mermaid
flowchart TD
    A[collect] --> S[save_products] --> F[filter] --> P[analyze]
    P --> PR[prepare_product_review] --> R1{review_product}
    R1 -->|reselect + 제외 ID| F
    R1 -->|approve| V[commit_product]
    V --> G[generate_script] --> SR[prepare_script_review] --> R2{review_script}
    R2 -->|revise + feedback| G
    R2 -->|approve| C[commit_script]
    C --> Z[submit_video] --> Q[check_video]
    Q -->|PROCESSING| W[wait_poll] --> Q
    Q -->|COMPLETED| VP[prepare_video_review] --> R3{review_video}
    Q -->|UNKNOWN/기한 초과| M[manual]
    Q -->|FAILED 확정| E[fail]
    R3 -->|revise + 비용 재승인| G
    R3 -->|approve| D[save_video] --> U[update_sheet] --> END[finish]
    R1 -->|cancel| X[cancel]
    R2 -->|cancel| X
    R3 -->|cancel| X
```

공통 오류 처리: 데이터 수집/조회는 제한적 재시도 가능. 유료 POST나 외부 업로드/업데이트는 DB operation 장부 및 외부 결과를 대조한 뒤 처리. 그래프에서 무조건 retry 금지.

## interrupt 참고 구현 (C가 실제 인증·DB·노드에 연결해야 함)

```python
from langgraph.types import interrupt, Command

def review_product_node(state):
    # 앞 노드에서 이미 review_id/hash/WAITING 상태를 준비하고 영속 저장.
    # interrupt 앞에 유료 API 호출 또는 비멱등 쓰기를 두지 않는다.
    answer = interrupt({
        "review_id": state["review_id"],
        "stage": "product",
        "target_hash": state["review_target_hash"],
        "candidates": state["candidates"],
    })
    # 서버에서 검증하고 기록한 결정만 넘긴다는 계약.
    return {"decision": answer}

# 초기 실행과 재개에서 동일 job_id 사용.
config = {"configurable": {"thread_id": job_id}}
# graph.invoke(initial_state, config=config)
# 인증, 권한, review_id/target_hash, 멱등성 확인 및 기록 후:
# graph.invoke(Command(resume=validated_decision), config=config)
```

실제 graph.py에서 StateGraph(WorkflowState), add_node, add_edge, add_conditional_edges와 영속 checkpointer를 연결. 인터럽트 중인 동일 job의 동시 resume는 서버에서 잠금/상태 조건으로 방지. checkpointer를 쓰는 것만으로 외부 호출이 정확히 한 번 이루어지는 것은 아님.

## 로컬 C 구현

`app/orchestration/mock_workflow.py`는 LangGraph가 설치되지 않은 환경에서도 동일한 승인
경계를 검증하는 로컬 adapter다. `SQLiteStore`가 job/review/operation/audit를 보관하고,
`MockWorkflow.start()`는 가상 상품 로드와 내부 장부 저장 후 상품 HITL을 준비한다. `review()`는
review ID와 대상 hash를 검증한 뒤 다음 단계로만 전이한다. 실제 LangGraph node는 이
서비스 경계를 호출하고 `thread_id=job_id`를 사용해야 한다.

`mock` 모드는 상품·영상·Drive·Sheets·Slack을 만들거나 호출하지 않는다. 외부 변경
지점은 operation/audit에 `MOCKED` 또는 `NOT_EXECUTED`로 남긴다. 공통
계약 v0.2 변경점은 `contracts-v0.2-handoff.md`를 참고한다. LangGraph 그래프 및
checkpointer는 아직 연결하지 않았으며, 현재 업무 상태는 SQLite가 관리한다.

금요일에는 mock으로 정상/수정 경로 1회 실행. 월요일까지 PostgreSQL, 재개, 영속 상태, 유료 요청 claim 및 응답 유실 복구를 구현. 실제 LangGraph 패키지는 아직 설치/실행 검증하지 않았음. 공식 문서: https://docs.langchain.com/oss/python/langgraph/interrupts
