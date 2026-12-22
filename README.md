# 주간 인기 상품 쇼츠

쿠팡 판매량 베스트에서 고른 상품의 링크와 캡처를 구글 시트에 넣으면 AI 에이전트 셋이 상품 정리, 대본, 영상을 차례로 맡고, 사람이 두 번 승인하는 팀 프로젝트다. **상품마다 쇼츠를 한 편씩** 만든다.

1. **[한눈에 보는 워크플로우](docs/WORKFLOW.md)** — 처음이라면 여기부터 읽는다.
2. [제작 가이드라인](docs/GUIDELINE.md) — 상품 고르기와 지켜야 할 규정

## 폴더 구조

```text
src/shorts/
  product_agent/   1번. 상품 정보와 특징 정리
    links.py         베스트 목록의 상품 링크 정리 (구현 대기)
    agent.py         상품 분석 (구현 대기)
  script_agent/    2번. 대본 작성            → 1차 승인
  video_agent/     3번. 영상 제작            → 2차 승인
  approval/        4번. 시트와 승인을 잇는 로직
    pipeline.py      에이전트를 순서대로 실행
    request.py       승인 요청 만들기
    decision.py      승인·수정·거절 처리
    notify.py        요청 보내기 (지금은 화면 출력)
    sheet.py         시트 읽고 쓰기 (지금은 내 컴퓨터 파일)
  contracts.py     네 파트의 공통 입출력 형식
  demo.py          연습용 가짜 에이전트
  ranking/         이전 방식의 7일 순위 집계 (남길지 1번 파트가 결정)
  publish/         2차 승인 뒤 업로드
assets/          영상에 함께 쓰는 글꼴, 음악, 템플릿
data/            순위 기록과 연습용 데이터
output/          만든 영상 (커밋 안 함)
docs/            워크플로우, 가이드라인
tests/           자동 시험
archive/         이전 기획 IF-STORY 보관
```

각자 자기 폴더의 `agent.py`에 있는 `run(row)`만 채우면 된다. [붙이는 방법](docs/WORKFLOW.md#에이전트-붙이는-방법)을 참고한다.

## 바로 실행해 보기 (PowerShell)

Python 3.11 이상이면 추가 설치 없이 실행된다.

```powershell
$env:PYTHONPATH = "src"
python -m shorts --demo add https://link.coupang.com/a/example --by 민수
python -m shorts --demo run
python -m unittest discover -s tests
```

1차 승인 요청이 화면에 나온다. 승인까지 이어서 해 보려면 [직접 해 보기](docs/WORKFLOW.md#직접-해-보기-powershell)를 따른다.

## 현재 상태

**승인 로직과 전체 연결은 동작하고, 에이전트 셋은 구현 대기다.** 구글 시트, 알림 전송, 승인자 로그인, 업로드도 아직 연결하지 않았다. 자세한 표는 [워크플로우](docs/WORKFLOW.md#지금-어디까지-됐나)에 있다.
