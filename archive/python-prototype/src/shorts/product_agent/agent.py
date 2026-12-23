"""[구현 대기] 1번 에이전트: 상품 정보와 특징을 정리한다.

받는 것: row["url"] 쿠팡 링크, row["captures"] 상세 페이지 캡처 주소
돌려주는 것: contracts.Product

쿠팡 페이지를 프로그램으로 긁어 오지 않는다. 정보는 사람이 올린 캡처에서 읽는다.
"""

from shorts.contracts import Product, Row


def run(row: Row) -> Product:
    raise NotImplementedError("상품 분석 에이전트를 아직 만들지 않았습니다.")
