# Phase 3 · AI 광고 기획

**담당 B** · 상태: 구현 대기

| | |
|---|---|
| 받는 것 | HITL 1에서 확정된 특징, HITL 2와 HITL 3의 수정 요청 |
| 넘기는 것 | 타깃, 카피, 대본, 콘티, 영상 프롬프트. 상태는 `HITL2 대기` |
| 예시 | [`3_plan.json`](../../shared/samples/3_plan.json) |

- `verified`가 참인 특징만 쓴다. 장면마다 사용한 `feature_id`를 적는다.
- 영상 프롬프트는 D의 [영상 제작 기준](../phase4_video/VIDEO_GUIDE.md) 6번 틀에 맞춘다.
- 설명란에는 [광고 표시](../../docs/GUIDELINE.md#광고-표시) 문구를 넣는다.

**LOOP 2, 3:** 수정 요청(`comment`)을 반영해 `plan_version`을 1 올린다. 영상이 문제여서 돌아온 경우에도 HITL 2를 다시 거친다.
