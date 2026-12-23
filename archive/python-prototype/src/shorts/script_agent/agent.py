"""[구현 대기] 2번 에이전트: 상품 정보로 20초 대본을 쓴다.

받는 것: row["product"], 다시 쓸 때는 row["script"]와 row["feedback"]
돌려주는 것: contracts.Script

장면마다 사용한 정보 번호(F1, F2 ...)를 fact_ids에 적는다.
"""

from shorts.contracts import Row, Script


def run(row: Row) -> Script:
    raise NotImplementedError("대본 에이전트를 아직 만들지 않았습니다.")
