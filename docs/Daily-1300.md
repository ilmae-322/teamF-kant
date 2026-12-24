# 쿠팡 일별 동기화

전용 Docker 컨테이너 commerce-a-daily에서 n8n 예약 CommerceDaily0900이 한국 시간 매일 오후 1시에 실행된다. 대상 시트와 Google 토큰 경로는 .env의 DAILY_SHEET_ID와 DAILY_GOOGLE_TOKEN_PATH에서 읽는다. n8n은 로컬 인증 HTTP 요청으로 Ubuntu 사용자 서비스 commerce-a-sync.service를 호출한다. 이 서비스가 Chrome 창을 열고, 목록 수집과 시트 쓰기 및 재조회를 수행한다.

PC를 켜고 절전 해제, Ubuntu 로그인, Docker와 네트워크를 유지한다. 전용 인스턴스는 UI 없이 동작한다. 기존 작업 폴더, 가상환경 및 인증 파일을 이동하지 않는다. 실행 시각을 놓쳤을 때 자동 보충은 보장하지 않는다.

상품 ID의 첫 노출 위치를 기록한다. 수집일별 첫 검증 파일을 재사용한다. 카드 60개 미만 또는 고유 상품 40개 미만, 페이지 접근 차단, 헤더 변경 또는 당일 값 충돌 시 중지한다. 부분 수집을 이탈로 처리하지 않는다. 동기화 중 두 탭의 직접 편집을 피한다. 동일 날짜의 기존 행은 덮어쓰지 않는다. 통신 실패 시 재전송 전에 결과를 대조한다.

## 새 환경 설치

저장소 루트에서 실행한다. Chrome과 Docker가 필요하다. 예약은 한 PC에서만 켠다. 두 곳에서 켜면 같은 시트에 동시에 쓴다.

```bash
uv venv --python 3.13
uv pip install -r requirements-a.txt 'fastapi>=0.115,<1' 'uvicorn>=0.30,<1'
.venv/bin/python daily/setup.py   # artifacts/clock에 로컬 인증 키, n8n/daily-1300.json 생성
(umask 077; openssl rand -hex 32 > artifacts/clock/review.key)
```

1. .env에 DAILY_SHEET_ID를 채운다. 시트에는 상품목록, 순위기록 탭과 daily/sync.py의 HEADS와 같은 헤더가 있어야 한다. Google 사용자 토큰은 secrets/workspace_token.json에 둔다.
2. daily/commerce-a-*.service의 %h/teamF-kant를 실제 저장소 위치로 바꿔 ~/.config/systemd/user에 복사하고 systemctl --user enable --now로 켠다.
3. bash daily/cli.sh import:credentials --input=/tmp/auth.json 과 bash daily/cli.sh import:workflow --input=/tmp/workflow.json 으로 n8n 볼륨에 가져온 뒤 워크플로를 활성화한다. 상시 컨테이너는 127.0.0.1:18749에 접근할 수 있도록 host 네트워크로 실행한다.

## 확인과 중지

프로젝트 루트에서 아래 명령으로 확인한다. runs.jsonl은 로컬 요청 기록이고 n8n 자체가 중단된 경우에는 기록되지 않는다. 인증 만료 시 기존 프로젝트에서 Google OAuth를 갱신한다.

```bash
docker --context default ps --filter name=commerce-a-daily
systemctl --user status commerce-a-sync.service
tail -5 artifacts/clock/runs.jsonl
```

예약을 잠시 중단하려면 docker --context default stop commerce-a-daily, 재개하려면 docker --context default start commerce-a-daily를 실행한다. artifacts/clock에는 인증 자료가 포함되므로 공유하지 않는다.

## HITL 1 상품 선택

매일 오후 1시 예약은 상품목록과 순위기록을 시트에 반영한 후 SQLite의 hitl1_events에 전체 카테고리와 수집일별 작업을 준비하고 종료한다. 같은 날 재실행은 기존 선택 이력을 유지한다. runs.jsonl의 verified는 시트 대조 결과이고 detail_requests는 예약 단계에서 항상 0이다. 수집 단계의 Sheets 쓰기는 상품 선택 전에 발생하므로 팀의 외부 변경 승인 정책을 별도로 확인한다.

1. http://127.0.0.1:8521 에서 수집일을 확인한다. 왼쪽 검토 설정에서 artifacts/clock/review.key의 값으로 인증한다. 이 키는 로컬 A 검토자 전용이며 공유하거나 커밋하지 않는다.
2. 후보는 최대 10개씩 표시된다. 날짜 폴더의 top10.json이 있으면 일치하는 기존 선정본을 우선한다. 나머지는 순위와 상승폭, 연속 관측일, 평점과 리뷰 수, 적합도 점수 순이다. 적합도 미입력 시 0으로 계산한다. 준비 시 제작 중·완료 항목을 제외하고 선택 때 다시 검사한다.
3. 다른 후보 추천은 새 묶음으로 이동한다. 이전 후보와 다음 후보는 이미 본 묶음 사이를 이동한다. 전체를 소진하면 재추천은 비활성화된다. 취소는 해당 날짜 작업을 종료한다.
4. 상품 선택 후 확정하면 같은 작업의 선택한 한 건만 상세 수집한다. 같은 날짜의 search/product-details.json에서 해당 상품과 일치하는 검증 자료가 있으면 BROWSER_IMPORT로 기록한다. 없으면 Chrome에서 상품명 검색 후 상품명과 상품·옵션·판매자 상품 번호를 대조한다.
5. READY_FOR_ANALYSIS에서 B 전달용 JSON을 내려받는다. artifacts/ad-YYYYMMDD/hitl1/결정버전/product-details.json에 ProductDetail 한 건이 배열로 저장된다. AI 분석, 특징과 이미지 승인, 영상 생성은 포함하지 않는다. 기존 daily-search 결과와 구분한다.
6. 접근 제한이나 근거 누락 시 MANUAL_REQUIRED에서 멈춘다. 해당 버전의 pending.html에서 검색 링크를 확인한다. 일반 브라우저로 확인한 당일 ProductDetail 배열을 날짜 폴더의 search/product-details.json에 기존 항목을 유지하며 병합한 후 다시 확인하거나 다른 상품을 선택한다. 수집 중 프로세스가 종료되면 3분 후 화면 새로고침과 중단된 수집 복구로 수동 확인 상태로 전환한다.

## 화면 서비스

서비스 상태는 systemctl --user status commerce-a-review.service 로 확인한다. localhost 한정이며 승인 주체는 local-A 하나다. 팀 공용 로그인이나 LangGraph 체크포인트는 연결하지 않았다. 설치는 위의 새 환경 설치를 따른다.

```bash
.venv/bin/python -m streamlit run ui/hitl1.py --server.address=127.0.0.1 --server.port=8521
.venv/bin/python -m unittest discover -s tests
```
