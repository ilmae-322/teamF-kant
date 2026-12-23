# Commerce AI

쿠팡 인기 상품 자료로 광고 대본을 만들고, 사람이 세 번 승인해 AI 영상을 제작하는 4인 팀 프로젝트다. 이름은 임시다.

**현재는 공통 설계와 계약 코드만 있다.** 완성된 광고 생성 서비스가 아니다. LangGraph가 전체 순서와 승인을 맡고, n8n은 외부 서비스 연결만 맡는다.

## 읽는 순서

1. [팀 회의 공통설계](docs/meeting-design-v0.1.md): 한 장으로 보는 전체 요약과 합의 체크리스트
2. [아키텍처](docs/architecture.md): 17단계 흐름, HITL, Loop, 보안 규칙
3. [인터페이스](docs/interfaces.md): 팀별 입력·출력, FastAPI, n8n, Sheets, DB
4. [LangGraph 설계](docs/langgraph-plan.md): C 담당의 Node와 interrupt
5. [역할과 일정](docs/roles-and-schedule.md): 12/25 중간 발표, 12/30 최종 제출
6. [제작 가이드라인](docs/GUIDELINE.md): 광고 표시, 이미지, 상표 규정

## 폴더와 담당

```text
app/
  collection/       A  상품 수집, 필터링, 상세 자료
  creative/         B  특징 추출, 대본, 콘티
  orchestration/    C  LangGraph State와 흐름
  api/ database/    C  FastAPI, 승인 기록, 체크포인트
  integrations/     C  공통 n8n 호출
  video/            D  영상 요청, 조회, 저장 (VIDEO_GUIDE.md: 품질 기준)
  shared/           공통 스키마와 계약. 바꾸려면 전원 협의
ui/                 A 상품 확인, B 대본 확인, D 영상 확인 화면
n8n/                A WF01~03, D WF04~06
mocks/              가상 상품 2개
tests/              공통 계약 테스트 9개
assets/             글꼴, 음악, 템플릿
docs/               설계 문서
archive/            이전 기획과 연습용 코드 보관
compose.yaml        n8n + PostgreSQL PoC
```

## 계약 테스트 (외부 API 필요 없음)

Python 3.13을 권장한다.

```powershell
uv sync
uv run python -m unittest discover -s tests -v
```

## n8n과 PostgreSQL 실행

Docker Desktop을 켠 뒤 실행한다.

```powershell
Copy-Item .env.example .env
```

`.env`의 예시 비밀번호와 키를 로컬용 랜덤값으로 바꾼다.

```powershell
docker compose config -q
docker compose up -d
docker compose ps
```

n8n은 http://localhost:5678, PostgreSQL은 localhost:5432에서 열린다. 끝낼 때는 `docker compose down`을 쓴다. `down -v`는 데이터를 모두 지우므로 초기화할 때만 쓴다. 실제 컨테이너 실행은 아직 확인하지 않았다. n8n 버전은 팀이 확인한 뒤 `N8N_IMAGE`에 고정한다.

## Git 협업

- `main`: 제출용, `dev`: 통합
- `feat/collection` A, `feat/creative` B, `feat/orchestration` C, `feat/video` D
- 공통 스키마, State, API, `pyproject.toml`을 바꿀 때는 전원이 협의하고 PR로 공유한다.
- **이 저장소는 공개되어 있다.** `.env`, API 키, 인증 파일, 영상, 수집 데이터는 커밋하지 않는다. n8n에서 내보낸 JSON에 비밀값이 없는지 확인한다.

## 완료와 미완료

- **완료:** 설계 문서, 스키마, State 타입, 서비스 함수 계약, n8n 호출 예시, Mock 데이터, 계약 테스트, Compose 초안
- **미완료:** 실제 수집, LLM, LangGraph 노드, FastAPI, DB, UI, n8n workflow, 영상 API, 저장, 배포
