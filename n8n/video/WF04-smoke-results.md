# WF04 영상 제작부터 WF06 저장까지

| 단계 | 실제 결과 |
|---|---|
| WF04 제출 | HITL 3 승인 데이터와 제작 한도를 검증했다. 승인된 프롬프트를 Higgsfield에 전달해 4초, 480p 영상 한 건을 생성했다. OpenAI 호출은 비활성화했다. |
| WF05 조회 | 같은 작업 ID를 조회하고 완료 MP4를 받았다. 파일 크기는 359,619바이트다. |
| HITL 4 | 검수 대상 파일의 SHA-256으로 테스트용 승인 입력을 만들었다. 실제 LangGraph 승인 중단과 재개는 이 시험 범위에서 제외했다. |
| WF06 저장 | `kant f` 폴더에 승인본과 영상 정보 파일을 저장했다. Drive에서 MP4를 다시 내려받아 해시가 승인본과 일치함을 확인했다. 기록된 사용량은 12크레딧이다. |

검증된 SHA-256은 `e026767dda72e5890f23c89cdad4e848a3499d2cd16900310c75229cd879bbf2`다.

초기 제출에서 참조 이미지의 HTTPS URL을 받은 Higgsfield가 생성 전에 요청을 거절했다. 업로드된 참조 이미지의 미디어 ID를 전달하도록 고친 뒤 새 작업으로 한 건만 제출했다.

Cloud에서는 기존 GPT 노드를 비활성화했다. 저장소 템플릿에서는 사용하지 않는 GPT 노드를 제거했다. 두 경로 모두 승인된 프롬프트를 그대로 전달한다.

재현용 검사는 저장소 루트에서 `node tests/video_wf04_dev.cjs`, `node tests/video_wf04_prod.cjs`, `node tests/video_wf05_prod.cjs`, `node tests/video_wf06_prod.cjs`를 실행한다.
