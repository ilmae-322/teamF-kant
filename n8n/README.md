# n8n 담당자 안내

A: WF01 save-products, WF02 get-products(선택), WF03 update-results.
D: WF04 generate-video, WF05 check-video-status, WF06 save-video.
C: 공통 HTTP 호출, 권한과 실행 제어.
자세한 노드, 요청/응답은 docs/interfaces.md 참조.

각 Workflow를 별도로 생성. Webhook Header Auth: X-Webhook-Token (값은 Credential). 운영 path는 합의된 이름으로 통일. 작업 종료 시 Respond to Webhook에서 응답 계약 반환.
첫 실습은 Webhook → Edit Fields → Respond to Webhook (동일 operation_id와 ok/data 반환)으로 C와 HTTP 통신 확인, 다음 Sheets 연결.
실제 인증값을 제거한 JSON export를 이 폴더에 커밋. 제공된 파일은 실제 workflow export가 아니다.
