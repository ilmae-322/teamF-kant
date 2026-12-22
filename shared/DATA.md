# 단계 사이의 데이터 형식

네 파트가 함께 쓰는 약속이다. 제안이며 팀이 확인한 뒤 확정한다. 실제 모양은 [`samples`](samples)의 예시를 본다.

## 구글 시트 탭

| 탭 | 한 줄의 뜻 | 칸 | 쓰는 단계 |
|---|---|---|---|
| `상품` | 상품 하나 | `product_id`, `name`, `product_url`, `collected_on`, `status`, `drive_url`, `updated_at` | Phase 1, 2, 5와 상태를 바꾸는 모든 단계 |
| `특징` | 특징 하나 | `product_id`, `feature_id`, `text`, `source`, `verified` | Phase 2, HITL 1 |
| `기획` | 기획안 한 버전 | `product_id`, `plan_version`, `title`, `target`, `scenes`, `image_urls`, `video_prompt` | Phase 3 |
| `영상` | 영상 한 버전 | `product_id`, `video_version`, `plan_version`, `request_id`, `video_status`, `preview_url` | Phase 4 |
| `승인기록` | 답변 하나 | `product_id`, `hitl`, `version`, `answer`, `reviewer`, `comment`, `answered_at` | HITL |

- `product_id`는 상품 주소의 `/products/` 뒤 숫자다. 모든 탭을 이 값으로 연결하고 중복도 이 값으로 찾는다.
- `scenes`와 `image_urls`는 JSON 글자로 한 칸에 넣는다. 사진은 직접 찍었거나 사용 허락을 받은 것만 쓴다.
- 고칠 때는 덮어쓰지 않고 버전을 1 올려 새 줄로 추가한다.

## 상태 (`상품` 탭의 `status`)

| 상태 | 뜻 | 다음에 움직이는 사람 |
|---|---|---|
| `신규` | Phase 1에서 저장됨 | A |
| `분석 중` | 후보로 뽑혀 자료를 모으고 분석함 | A, B |
| `HITL1 대기` | 최종 후보. 한 개를 골라야 함 | **C** |
| `기획 중` | 특징이 확정됨 | B |
| `HITL2 대기` | 대본과 콘티가 나옴 | **C** |
| `영상 제작 중` | 기획안이 승인됨 | D |
| `HITL3 대기` | 영상 미리보기가 나옴 | **C** |
| `저장 중` | 영상이 최종 승인됨 | D, A |
| `완료` | Drive 저장과 시트 기록이 끝남 | 없음 |
| `제외` | 후보에서 떨어짐 | 없음 |
| `중단` | 거절됐거나 반복 한도를 넘음 | 팀 |
| `오류` | 실패함 | 그 단계 담당 |

각 단계는 **자기 차례의 상태일 때만** 시작한다. 시작하기 전에 상태를 다시 읽으면 중복 실행을 줄일 수 있다.

## 승인 답변

`answer`는 `approve`, `revise`, `reject` 중 하나다. `revise`와 `reject`에는 `comment`가 필요하다. `version`은 HITL 2에서는 `plan_version`, HITL 3에서는 `video_version`이고 HITL 1에서는 비운다.
