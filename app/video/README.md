# video · D 담당

상태: 구현 대기. 계약은 [`interfaces.md`](../../docs/interfaces.md)와 [`schemas.py`](../shared/schemas.py)를 따른다.

## 만들 것

[`VideoService`](../shared/interfaces.py)의 함수 세 개와 n8n workflow 세 개, 승인 화면 하나다.

| 함수 | n8n | 받는 것 → 돌려주는 것 |
|---|---|---|
| `submit_video` | WF04 `generate-video` | `VideoRequest` → 작업 ID가 있는 `VideoResult` |
| `get_video_status` | WF05 `check-video-status` | 작업 ID → 상태. **한 번만 조회하고 응답** |
| `save_video` | WF06 `save-video` | 3차 승인된 영상 → `FinalResult` (Drive 주소) |

화면은 `ui/video_review.py`다. 기다리기와 반복 조회, 승인 처리는 C의 LangGraph가 맡으므로 n8n에 Wait 반복이나 승인을 넣지 않는다.

## 지킬 것

- 영상 요청은 자동으로 다시 보내지 않는다. 응답을 못 받으면 새로 만들지 말고 `UNKNOWN`으로 돌려준다.
- 완성 영상은 임시 저장하고 SHA-256을 계산해야 `COMPLETED`가 될 수 있다.
- 3차 승인 전에는 Drive에 최종 저장하지 않는다.
- 저장에 실패하면 영상을 다시 만들지 말고 저장만 다시 확인한다.

## 힉스필드 API에 맞추기 (제안)

| 힉스필드 상태 | `VideoResult.status` |
|---|---|
| `queued`, `in_progress` | `PROCESSING` |
| `completed` | `COMPLETED` (파일 저장과 해시 계산 후) |
| `failed`, `nsfw`, `canceled` | `FAILED` |
| 응답 없음, 알 수 없는 값 | `UNKNOWN` |

`provider_task_id`에는 힉스필드의 `request_id`를 넣는다. 인증 헤더는 `Authorization: Key <키 ID>:<비밀 키>`이고 값은 n8n Credentials에만 저장한다. 결과 파일의 보관은 7일까지만 보장된다. 실제 호출은 아직 시험하지 않았다.

## 팀과 정할 것

1. **음성, 한글 자막, 광고 표시를 넣는 단계**가 17단계에 없다. 3차 승인에서 완성본을 보려면 그 전에 넣고 해시를 계산해야 한다.
2. `AdScript`에는 **장면별 자막과 음성 문장 칸이 없다.** 자막을 넣으려면 B, C와 협의한다.
3. 참조 이미지가 **한 장**(`reference_image_url`)만 들어간다. 상품 모양을 유지하려면 여러 장이 나을 수 있다.
4. 설계는 영상 생성을 **최초 1회만** 기본 허용한다. [`VIDEO_GUIDE.md`](VIDEO_GUIDE.md)의 "초안 최대 3개"는 GPT로 품질을 미리 시험할 때의 기준이며 실제 실행에는 적용하지 않는다.

참고: [힉스필드 요청 방법](https://docs.higgsfield.ai/docs/quickstart.md), [상태 확인](https://docs.higgsfield.ai/docs/concepts/polling.md)
