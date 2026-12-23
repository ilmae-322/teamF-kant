"""[구현 대기] 베스트 목록에서 정리한 상품 링크를 시트에 넣는다.

시작 페이지: https://www.coupang.com/np/best100/bestseller (쿠팡 표시: 7일간 많이 팔린 상품)
돌려주는 것: contracts.ProductLink 목록. 상품 하나가 한 줄이다.

시트에 넣을 때는 상품마다 contracts.new_row()로 한 줄을 만들고 sheet.save()로 저장한다.

만들 때 정할 것
- 링크를 모으는 방법. 쿠팡 robots.txt는 AI 봇과 수집 프로그램을 막으므로 페이지를 자동으로 긁지 않는다.
- 목록 페이지 주소가 상품 링크로 들어가지 않게 막기
- 이미 시트에 있는 상품 건너뛰기
- 상품 링크와 수수료가 붙는 파트너스 링크를 함께 둘지
"""

from shorts.contracts import ProductLink


def collect() -> list[ProductLink]:
    raise NotImplementedError("상품 링크 정리 기능을 아직 만들지 않았습니다.")
