# 쿠팡 인기 상품 쇼츠

쿠팡 인기 상품에서 하나를 골라 AI로 광고 영상을 만드는 팀 프로젝트다. n8n이 단계를 잇고 사람이 세 번 확인한다.

1. **[팀 워크플로우](docs/WORKFLOW.md)** — 처음이라면 여기부터 읽는다.
2. [데이터 형식](shared/DATA.md) — 단계끼리 주고받는 약속
3. [제작 가이드라인](docs/GUIDELINE.md) — 광고 표시와 지켜야 할 규정

## 폴더 구조

```text
workflows/
  phase1_collect/   A     상품 수집, 중복 제거
  phase2_analyze/   A, B  후보 선정, 특징 분석
  phase3_plan/      B     대본, 콘티, 영상 프롬프트
  phase4_video/     D     영상 제작 (VIDEO_GUIDE.md: 품질 기준)
  phase5_deliver/   D, A  Drive 저장, 시트 기록
  hitl/             C     사람 확인 세 번
shared/
  DATA.md           시트 칸과 상태값
  samples/          단계별 예시 데이터
assets/             글꼴, 음악, 템플릿
docs/               워크플로우, 가이드라인
archive/            이전 기획과 연습용 코드 보관
```

각자 자기 폴더의 README를 보고 작업하고, n8n에서 내보낸 파일을 그 폴더에 `workflow.json`으로 저장한다.

## 현재 상태

폴더, 담당, 데이터 형식, 예시만 준비됐다. **n8n 워크플로우는 구현 대기다.**

이 저장소는 공개되어 있다. API 키는 n8n Credentials에만 저장하고, 영상과 수집 데이터는 커밋하지 않는다.
