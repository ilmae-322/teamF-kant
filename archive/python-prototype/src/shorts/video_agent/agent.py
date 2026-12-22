"""[구현 대기] 3번 에이전트: 1차 승인된 대본으로 1080x1920 영상을 만든다.

받는 것: row["script"], 함께 쓰는 재료는 assets/
돌려주는 것: contracts.Video. 파일은 output/<상품 번호>/v<영상 버전>.mp4에 둔다.
영상 버전은 row["video_version"] + 1이다.
시작과 끝 화면에 contracts.SCREEN_DISCLOSURE를 넣는다.
"""

from shorts.contracts import Row, Video


def run(row: Row) -> Video:
    raise NotImplementedError("영상 에이전트를 아직 만들지 않았습니다.")
