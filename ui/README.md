# 화면별 담당

공통 화면 shell은 D 조율, 각 화면은 A/B/D가 작성.
- product_review.py (A): 후보 상품, 근거 확인, 실제 검증 특징 선택.
- script_review.py (B): 대본/콘티/프롬프트/사용 특징/비용 제시 및 피드백.
- video_review.py (D): 안전한 임시 영상 미리보기, 품질 검토, 재제작 비용 및 피드백.

모두 FastAPI GET /jobs/{job_id}/review와 POST /jobs/{job_id}/review를 사용.
공통 상태는 서버에서 조회, UI 새로고침만으로 영상을 생성하지 않도록 구현.
Mock 표시와 승인 단계/버전/권한 오류를 명확히 표시.
