# IF:STORY

[Higgsfield 영상 제작 대안과 4인 역할 분담](IF-STORY-Higgsfield.md) · 기존 Gemini 영상 설계와 별도로 검토하는 문서다.

Jimaku 자막을 분석해 팬픽션과 콘티를 만들고, 두 차례 검수를 거쳐 Gemini 영상과 글을 Drive에 보관하고 Notion에 등록하는 팀 프로젝트다.

**현재 단계** — 개발용 폴더 구조, 공유 상태, 승인 분기 함수와 단위 시험을 준비했다. 나머지 Python 모듈에는 담당자와 구현 범위를 적어 두었다. 서버·UI·실제 API·LangGraph 실행은 아직 연결되지 않았다.

[4인 일정](IF-STORY.md) · [문제 정의](docs/problem.md) · [아키텍처](docs/architecture.md) · [도구 계약](docs/tools.md) · [시험 계획](tests/scenarios/README.md) · [복구 절차](docs/runbook.md)

## 역할별 시작 위치

| 담당 | 작업 디렉터리 | 외부 연동 모듈 |
|---|---|---|
| A | src/if_story/analysis, schemas/analysis.py | jimaku.py, drive.py |
| B | src/if_story/story, schemas/story.py | gemini_text.py |
| C | src/if_story/api, workflow, storage, schemas/requests.py | 서버 구성, 인증과 복구 조율 |
| D | src/if_story/ui, schemas/media.py | gemini_video.py, notion.py |

경로는 src/if_story 아래를 기준으로 하며 모든 외부 서비스 코드는 integrations에 둔다. 먼저 각자 schemas의 입력·출력을 합의한다. 가상 요청 예시는 [request.json](tests/fixtures/request.json)에 있다.

## 로컬 준비 (PowerShell)

Python 3.11 이상과 uv를 사용하는 예시다. 첫 설치 후 생성되는 uv.lock은 팀에서 함께 관리한다.

```powershell
uv sync --extra dev
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
uv run python -m unittest discover -s tests/unit -v
```

별도 의존성 없이 분기만 확인할 때는 저장소 루트에서 아래 명령을 실행한다.

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests/unit -v
```

Google AI Studio에서 발급한 Gemini API 키는 서버의 GEMINI_API_KEY로 관리한다. 텍스트와 영상 모델은 계정에서 접근 가능한 모델을 확인한 뒤 각각 설정한다. Drive 인증은 별도로 준비한다. 로컬 원본은 var/, 감사 기록은 logs/, 시험 결과는 tests/results/에 둔다.

## 통합 뒤 사용할 진입점

main.py에 FastAPI app을 구현한 뒤 `uv run uvicorn if_story.main:app --reload`, UI 구현 후 별도 터미널에서 `uv run streamlit run src/if_story/ui/app.py`로 실행한다. 각 터미널에서 Ctrl+C로 종료한다. 현재는 단위 시험만 실행 가능하다.

## 제출

[보고서](report.md), [기여 기록](contributions.md), [검토된 증빙](docs/evidence/README.md)과 다른 팀원의 재현 기록을 확인한 뒤 제출 태그 `ax1-project4-submit`을 생성한다. 기존 GM-OFF.md와 ReelPilot.md는 이전 기획안이다.
