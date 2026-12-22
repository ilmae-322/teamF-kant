# IF:STORY 요구사항 12개와 저장소 점검 결과

**점검 당시 로컬 저장소 기준** · 설계와 시험 계획은 있지만, 구현과 증빙까지 갖춘 제출본으로 판정하기에는 이르다. 아래 상태는 팀 내부 확인용이며 공식 배점이나 점수가 아니다.

[워크플로우 이미지](IF-STORY-workflow.png) · [Higgsfield 기획안](../IF-STORY-Higgsfield.md)

## 평가표별 파일과 완료 조건

| 번호 | 평가영역 | 요구사항 | 현재 상태 | 대응 파일 | 확인한 내용 | 완료에 필요한 작업과 증빙 | 담당 제안 |
|---|---|---|---|---|---|---|---|
| 1 | 문제 정의의 산업 적합성 | 업무 문제·자동화 범위 | 문서 초안 | [docs/problem.md](../docs/problem.md)<br>[IF-STORY-Higgsfield.md](../IF-STORY-Higgsfield.md) | 편집팀의 버전 혼동과 이중 제작, 자동화 경계와 제외 범위를 명시했다. | 수작업과 개선 후의 담당자·시스템 간 전달 과정을 같은 사례로 비교한다. | 전원 |
| 2 | 문제 정의의 산업 적합성 | 승인·성공·복구 정책 | 문서 초안 | [docs/problem.md](../docs/problem.md)<br>[docs/runbook.md](../docs/runbook.md)<br>[tests/scenarios/README.md](../tests/scenarios/README.md) | 두 승인 시점과 성공 기준, T1~T8 기대 결과가 있다. | 시험 전 시간·오류·비용 한도, 승인 권한과 복구 담당자, 각 시험의 예상 변경 수와 보상 여부를 확정한다. | 전원 |
| 3 | 기술 구현 완성도 | 트리거·입력 검증 | 구현 대기 | [main.py](../src/if_story/main.py)<br>[api/webhook.py](../src/if_story/api/webhook.py)<br>[schemas/requests.py](../src/if_story/schemas/requests.py)<br>[tests/fixtures/request.json](../tests/fixtures/request.json) | 예시 요청과 모듈 설명만 있다. | 실제 웹훅 서명·스키마 검증, 이벤트와 실행 ID 분리, 그래프 시작 및 잘못된 입력의 거절 기록을 남긴다. | C |
| 4 | 기술 구현 완성도 | 상태·분기·LLM 단계 | 부분 구현 | [workflow/state.py](../src/if_story/workflow/state.py)<br>[workflow/routing.py](../src/if_story/workflow/routing.py)<br>[workflow/graph.py](../src/if_story/workflow/graph.py)<br>[schemas/](../src/if_story/schemas/)<br>[integrations/gemini_text.py](../src/if_story/integrations/gemini_text.py) | StoryState와 승인 분기 함수가 있다. StateGraph와 LLM 호출은 미구현이다. | 노드와 조건부 엣지를 연결하고 Gemini 구조화 출력의 검증·재시도·안전 종료를 T3에서 확인한다. | C·A·B·D |
| 5 | 기술 구현 완성도 | 외부 도구 3종 | 구현 대기 | [docs/tools.md](../docs/tools.md)<br>[integrations/jimaku.py](../src/if_story/integrations/jimaku.py)<br>[integrations/drive.py](../src/if_story/integrations/drive.py)<br>[integrations/notion.py](../src/if_story/integrations/notion.py) | 세 서비스의 용도만 정해져 있다. 어댑터는 설명뿐이다. | T1 한 실행에서 Jimaku 자막 조회, 2차 승인 후 Drive 파일 2개와 Notion 페이지 등록, ID별 재조회를 증빙한다. 인증 범위와 호출 한도도 명세한다. | A·D |
| 6 | 기술 구현 완성도 | HITL 중단·재개 | 부분 구현 | [api/approvals.py](../src/if_story/api/approvals.py)<br>[workflow/approvals.py](../src/if_story/workflow/approvals.py)<br>[storage/checkpoints.py](../src/if_story/storage/checkpoints.py)<br>[workflow/routing.py](../src/if_story/workflow/routing.py)<br>[ui/review.py](../src/if_story/ui/review.py) | 승인·거절·수정의 다음 단계와 버전 일치 검사만 있다. | 인증된 승인자의 결정과 체크포인트를 대조하고 동일 thread에서 재개한다. T2는 1차 거절 시 외부 변경 0건, 별도 2차 거절 시 보관 0건을 확인한다. | C·B |
| 7 | 기술 구현 완성도 | 통합 시험·결과 확인 | 계획만 있음 | [tests/scenarios/README.md](../tests/scenarios/README.md)<br>[tests/unit/test_routing.py](../tests/unit/test_routing.py)<br>[tests/integration/](../tests/integration/)<br>[tests/results/](../tests/results/)<br>[docs/evidence/](../docs/evidence/) | T5-a와 T5-b를 포함한 계획이 있다. 분기 단위 시험 5개가 통과했다. | T1~T8을 실행하고 T5 두 결과를 분리한다. 기대값·실제값·실행 ID·실제 호출과 오류 주입·재조회 결과·최초 실패와 재시험을 기록한다. | 전원 |
| 8 | 현업 적용 가능성 | 감사·비밀정보 관리 | 부분 구현 | [.gitignore](../.gitignore)<br>[.env.example](../.env.example)<br>[storage/audit.py](../src/if_story/storage/audit.py)<br>[logs/README.md](../logs/README.md) | 환경변수 예시와 일부 로컬 파일의 Git 제외 규칙이 있다. 실행 로그는 없다. | 승인자·상태 전이·도구별 호출 시간·재시도·객체 ID·오류·보상을 실행 ID로 연결하고 키와 임시 URL을 마스킹한 사본을 확인한다. | C·전원 |
| 9 | 현업 적용 가능성 | 중복·timeout 방어 | 구현 대기 | [storage/idempotency.py](../src/if_story/storage/idempotency.py)<br>[api/approvals.py](../src/if_story/api/approvals.py)<br>[integrations/](../src/if_story/integrations/) | 이전 버전은 거부하지만 같은 승인 재사용과 동시 요청을 막는 저장 로직은 없다. | T4·T5·T6에서 이벤트와 단계별 고유 키, 권한, 영상 작업 ID 대조를 시험한다. 결과가 불명확하면 재제출을 멈춘다. | C·D·A |
| 10 | 현업 적용 가능성 | 롤백·보상·수동 복구 | 문서 초안 | [docs/runbook.md](../docs/runbook.md)<br>[workflow/recovery.py](../src/if_story/workflow/recovery.py)<br>[integrations/drive.py](../src/if_story/integrations/drive.py) | 수동 복구 절차 초안이 있다. 실제 보상 호출과 조회 기록은 없다. | T7에서 실제 Drive 저장 후 Notion 쓰기 직전 실패를 주입하고 파일을 휴지통으로 이동해 재조회한다. T8은 남은 파일·담당자·수동 조치를 남긴다. 영상 생성 비용은 보상되지 않는다. | A·C |
| 11 | 현업 적용 가능성 | 도입 판단·분석 | 양식만 있음 | [report.md](../report.md) | 보고할 지표 목록만 있다. | 정상 승인 성공 수/시도 수와 시나리오 통과 수/전체 수를 분리한다. 승인 대기 포함·제외 시간, 단위, 표본 수, 비용과 수동 개입 사례를 근거로 도입 범위를 정한다. | 전원 |
| 12 | 현업 적용 가능성 | 협업·재현·시연 | 양식만 있음 | [README.md](../README.md)<br>[contributions.md](../contributions.md)<br>[pyproject.toml](../pyproject.toml)<br>[docs/evidence/README.md](../docs/evidence/README.md) | 설치 안내와 기여 양식이 있다. 로컬 main에 커밋과 태그가 없고 교차 재현 자료도 없다. | 실행·종료 명령을 검증하고 팀원별 구현·검증·리뷰와 다른 팀원의 재현 기록을 남긴다. 발표 자료와 제출 태그 ax1-project4-submit을 확인한다. | 전원 |

## 기획안과 저장소가 다른 부분

- 최신 역할표는 A가 Notion, B가 검수 UI, D가 콘티·영상 담당이다. README, 도구 명세와 기여 양식에는 이전 배정이 남아 있다.
- [아키텍처](architecture.md), [도구 명세](tools.md), [.env.example](../.env.example)은 Gemini 영상 기준이다. [기존 영상 모듈](../src/if_story/integrations/gemini_video.py)은 설명만 있고, Higgsfield용 `src/if_story/integrations/higgsfield_video.py`는 없다. 텍스트용 Gemini는 그대로 사용한다.
- [원본 로그](../logs/)와 [시험 결과](../tests/results/)는 Git에서 제외된다. [제출용 증빙](evidence/)에 검토·마스킹한 결과 또는 평가자가 접근 가능한 자료 링크를 남긴다.

## 점검 방법

소스의 Python 구문과 문서, 로컬 Git 이력·태그, 제외 규칙을 확인했다. 아래 명령으로 승인 분기 단위 시험 5개를 재실행했다. 외부 API 호출과 유료 영상 생성은 수행하지 않았다.

```powershell
$env:PYTHONPATH = "src"
python -B -m unittest discover -s tests/unit -v
```

권장 통합 순서는 ① 시험 기준 확정 → ② 웹훅과 그래프 연결 → ③ 두 승인과 실제 도구 연결 → ④ 감사·중복 방어·보상 검증 → ⑤ T1~T8 증빙과 교차 재현이다.
