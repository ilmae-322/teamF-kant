# A에서 B로 상품 상세 전달하기

HITL 1에서 승인한 상품 한 건의 상세 수집이 성공하면 A가 ProductDetail을 전달한다. 실제 분석은 팀이 검토한 구현을 명시적으로 설정했을 때만 실행한다. 공통 인터페이스는 app/shared/interfaces.py에 있다.

## B 담당자가 확인할 내용

- [가상 입력 예시](A-to-B.sample.json)는 한 건짜리 배열이다. 파일을 읽을 때 첫 항목을 ProductDetail로 검증하고 함수에는 단일 객체를 넘긴다.
- 상품과 옵션을 유지하고 evidence 및 images의 ID를 재사용한다. 이미지에서 얻은 특징은 해당 이미지의 evidence_ids를 참조한다.
- 인자 없이 만들 수 있는 클래스 또는 팩토리의 경로를 A 담당자에게 전달한다. 반환 객체에는 아래 동기 메서드 두 개가 필요하다.

```python
def extract_features(self, detail: ProductDetail) -> list[ExtractedFeature]: ...
def validate_evidence(self, detail: ProductDetail, features: list[ExtractedFeature]) -> list[ExtractedFeature]: ...
```

검증 함수는 기존 후보 중 근거가 유효한 것만 반환한다. ID나 문구를 바꾸면 A에서 중단한다. B가 별도 생성 인자를 요구하면 B의 모듈에서 무인자 팩토리로 감싼다.

## 실행과 재현

저장소 루트에서 다음 명령으로 호출 규격을 검사한다. 모의 테스트는 외부 API를 호출하지 않는다.

```bash
python -m unittest tests.test_creative_bridge_a -v
```

아래 경로는 예시다. B 구현과 의존성을 같은 체크아웃에 설치하고 실제 경로와 검토한 버전으로 바꾼다. 실행 환경에 B가 요구하는 인증 설정을 준비한다. 토큰은 전달 파일에 넣지 않는다.

```bash
export A_CREATIVE_FACTORY=app.creative.service:build_service
export A_CREATIVE_VERSION=revision1
python -m streamlit run ui/hitl1.py --server.address 127.0.0.1 --server.port 8521
```

검토자 인증 후 READY_FOR_ANALYSIS 작업을 열면 분석 호출이 발생할 수 있다. 미설정 시 JSON 다운로드만 제공한다. 검증된 Candidate는 상세 자료 폴더 아래 team-b/<해시>/candidate.json에 저장된다. 기존 A 점수를 유지하고 이미지와 특징의 최종 사용은 HITL 2로 넘긴다. 대본 생성이나 영상 제작은 호출하지 않는다. 이 화면은 시트에 직접 쓰지 않는다.

같은 입력, 점수, 팩토리, 버전의 결과는 재사용한다. 75초 초과나 호출 오류가 발생하면 pending 파일이 남는다. 제공자 호출 내역과 과금 여부를 확인한다. 미실행이 확실한 경우에만 해당 pending을 별도 보관한 뒤 재시도한다. 불명확하면 수동 검토한다. 버전을 변경하면 새 호출이 발생할 수 있다. 여러 컴퓨터 간 중복 방지는 별도 조정이 필요하다.
