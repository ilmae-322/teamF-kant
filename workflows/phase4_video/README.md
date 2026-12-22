# Phase 4 · AI 영상 제작

**담당 D** · 상태: 구현 대기

| | |
|---|---|
| 받는 것 | HITL 2에서 승인된 기획안. 상태는 `영상 제작 중` |
| 넘기는 것 | 영상 미리보기 주소. 상태는 `HITL3 대기` |
| 예시 | 받는 것 [`3_plan.json`](../../shared/samples/3_plan.json), 넘기는 것 [`4_video.json`](../../shared/samples/4_video.json) |
| 품질 기준 | [`VIDEO_GUIDE.md`](VIDEO_GUIDE.md) |

## n8n 노드 (힉스필드 API 기준)

| 순서 | 노드 | 하는 일 |
|---|---|---|
| 1 | Google Sheets | 승인된 `plan_version`의 `video_prompt`와 상품 사진 주소 읽기 |
| 2 | HTTP Request (POST) | 영상 요청. 응답의 `request_id`를 바로 시트에 저장 |
| 3 | Wait | 10초 정도 기다리기 |
| 4 | HTTP Request (GET) | 응답으로 받은 `status_url`로 상태 확인 |
| 5 | Switch | `completed`는 6번, `queued`와 `in_progress`는 3번, `failed`·`nsfw`·`canceled`는 `오류` |
| 6 | Google Sheets | `preview_url`을 적고 상태를 `HITL3 대기`로 변경 |

- 인증 헤더는 `Authorization: Key <키 ID>:<비밀 키>` 형식이다. 값은 n8n Credentials에만 저장한다.
- 3~5번이 끝없이 돌지 않게 확인 횟수를 제한한다.
- `request_id`가 이미 있으면 다시 요청하지 않는다. 요청할 때마다 비용이 든다.
- 결과 파일의 보관은 7일까지만 보장된다. 승인되면 Phase 5에서 Drive로 옮긴다.

## 두 가지 제작 방법

| 방법 | 쓰는 때 |
|---|---|
| **n8n + API** | 팀 워크플로우의 방법. 별도 충전이 필요한지 콘솔에서 확인 |
| **GPT에 연결된 힉스필드** | API를 준비하기 전에 품질과 프롬프트를 시험할 때. n8n으로 자동으로 넘어가지 않으므로 주소를 직접 시트에 적는다 |

`VIDEO_GUIDE.md`의 "초안을 1080p로 완성"은 GPT 연결 기준이다. API에서도 같은 방식이 되는지는 확인하지 못했다.

## 아직 정하지 않은 것

음성, 한글 자막, 시작과 끝의 광고 표시를 넣는 단계가 팀 그림에 없다. HITL 3에서 완성본을 보려면 **미리보기 전에** 넣어야 한다.

참고: [힉스필드 요청 방법](https://docs.higgsfield.ai/docs/quickstart.md), [상태 확인](https://docs.higgsfield.ai/docs/concepts/polling.md), [영상 모델 목록](https://docs.higgsfield.ai/docs/models/video-generation.md)
