# video · D 담당

**채택한 연동 방식** — [n8n과 Higgsfield MCP를 사용하는 영상 제작 흐름](../../docs/video-mcp.md). 아래 직접 API 인증과 상태 매핑은 이전 대안이다. MCP 도구 이름과 응답 형식은 연결 시험 후 확정한다.

상태: 구현 대기. 계약은 [`interfaces.md`](https://github.com/ilmae-322/teamF-kant/blob/f5984e8abdb168449080ebdf104079e121e04ab2/docs/interfaces.md)와 [`schemas.py`](https://github.com/ilmae-322/teamF-kant/blob/f5984e8abdb168449080ebdf104079e121e04ab2/app/shared/schemas.py)를 따른다.

## 만들 것

[`VideoService`](https://github.com/ilmae-322/teamF-kant/blob/f5984e8abdb168449080ebdf104079e121e04ab2/app/shared/interfaces.py)의 함수 세 개와 n8n workflow 세 개, 승인 화면 하나다.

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

## 상품 카드 (사진과 구매 링크)

영상에는 1차 승인에서 선택한 상품의 **사진과 구매 안내**가 보여야 한다. mp4 안의 그림은 눌리지 않으므로 보이는 것과 누르는 것을 나눠 만든다.

| | 만드는 방법 | 누를 수 있나 |
|---|---|---|
| **영상 속 카드** | 배경을 지운 상품 사진과 안내 문구를 편집 단계에서 합성 | 아니요 |
| **시연 화면의 구매 버튼** | `ui/video_review.py`에서 영상 옆에 사진과 링크 버튼 표시 | **예** |
| **유튜브 쇼핑 스티커** | 업로드 후 YouTube 스튜디오나 앱에서 상품 태그 | 예. 채널 자격과 상품 등록이 필요 |

**영상 속 카드 규칙**
- 왼쪽 아래에 상품 사진, 그 아래에 "구매 링크는 프로필에"를 넣는다. 눌리는 버튼처럼 보이는 "쇼핑하기 ↗"는 쓰지 않는다.
- 상품이 소개되는 3~8초와 마지막 17~20초에 보여준다.
- 자막과 광고 표시를 가리지 않는다. 유튜브에 올릴 때는 채널 이름과 버튼에 가리지 않는지 휴대폰에서 확인한다.
- 사진은 AI가 만든 그림이 아니라 **실제 상품 사진**을 쓴다. 직접 찍었거나 사용 허락을 받은 것만 쓴다.
- 카드를 합성한 뒤의 파일로 SHA-256을 계산하고 3차 승인을 받는다.

**필요한 데이터:** 상품 사진은 `Product.image_url`, 상품 주소는 `Product.product_url`에 있지만 D가 받는 `VideoRequest`에는 없다. 수수료가 붙는 파트너스 링크 칸은 어디에도 없다. A, C와 `product_name`, `product_image_url`, `purchase_url`을 넘겨받는 방법을 정한다.

유튜브 쇼핑 스티커는 YouTube 제휴 상품 목록에서 상품을 골라 붙인다. 쿠팡 파트너스 링크를 직접 넣을 수 있다는 안내나 API로 붙이는 방법은 찾지 못했다. [제품 태그 안내](https://support.google.com/youtube/answer/10191533?hl=ko)

## 팀과 정할 것

1. **음성, 한글 자막, 광고 표시를 넣는 단계**가 17단계에 없다. 3차 승인에서 완성본을 보려면 그 전에 넣고 해시를 계산해야 한다.
2. `AdScript`에는 **장면별 자막과 음성 문장 칸이 없다.** 자막을 넣으려면 B, C와 협의한다.
3. 참조 이미지가 **한 장**(`reference_image_url`)만 들어간다. 상품 모양을 유지하려면 여러 장이 나을 수 있다.
4. **상품 사진과 구매 링크**를 `VideoRequest`로 받을지 정한다.
5. 설계는 영상 생성을 **최초 1회만** 기본 허용한다. [`VIDEO_GUIDE.md`](https://github.com/ilmae-322/teamF-kant/blob/f5984e8abdb168449080ebdf104079e121e04ab2/app/video/VIDEO_GUIDE.md)의 "초안 최대 3개"는 GPT로 품질을 미리 시험할 때의 기준이며 실제 실행에는 적용하지 않는다.

참고: [힉스필드 요청 방법](https://docs.higgsfield.ai/docs/quickstart.md), [상태 확인](https://docs.higgsfield.ai/docs/concepts/polling.md)
