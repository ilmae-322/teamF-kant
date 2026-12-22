# 주간 인기 상품 쇼츠

쿠팡 카테고리 베스트 순위를 매일 저장하고, 7일치를 집계해 **TOP 5 상품마다 쇼츠를 한 편씩** 만드는 팀 프로젝트다.

1. **[한눈에 보는 워크플로우](docs/WORKFLOW.md)** — 처음이라면 여기부터 읽는다.
2. [제작 가이드라인](docs/GUIDELINE.md) — 실행 명령어와 지켜야 할 규정

## 폴더 구조

```text
data/
  snapshots/     매일 저장한 순위 (커밋 안 함)
  sample/        연습용 가상 순위 7일치
episodes/        상품 하나 = 영상 한 편 = 폴더 하나
  2026-12-28_kitchen/
    rank-1/          1위 상품 영상
      episode.json     순위, 링크, 제목, 고지 문구
      script.md        장면별 자막과 내레이션
      assets/          상품 이미지, 음성 (커밋 안 함)
      output/          final.mp4 (커밋 안 함)
    rank-2/ ... rank-5/
assets/          모든 영상이 함께 쓰는 글꼴, 음악, 템플릿
src/shorts/
  collect/       1. 순위 수집과 7일 집계
  script/        2. 대본
  video/         3. 영상 합성
  publish/       4. 링크와 업로드
  workflow/      승인 후 다음 단계 결정
docs/            워크플로우, 가이드라인
tests/           자동 시험
archive/         이전 기획 IF-STORY 보관
```

## 바로 실행해 보기 (PowerShell)

Python 3.11 이상이면 추가 설치 없이 실행된다.

```powershell
$env:PYTHONPATH = "src"
python -m shorts new --category sample --end 2026-12-21 --data data/sample
python -m shorts check episodes/2026-12-21_sample/rank-1
python -m unittest discover -s tests
```

`check`는 빠진 항목을 보여준다. 예시 데이터로 만든 영상은 항상 게시 불가로 나온다.

## 현재 상태

| 기능 | 상태 |
|---|---|
| 순위 CSV 기록, 7일 집계, 상품별 영상 폴더 생성, 게시 전 점검 | 동작 |
| 승인 후 다음 단계 결정 | 함수만 있음. 승인 화면과 미연결 |
| 쿠팡 API 수집, 대본 생성, 영상 합성, 링크 생성, 업로드 | 구현 대기 |
