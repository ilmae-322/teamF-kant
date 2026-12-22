"""승인 요청을 보내는 곳. 지금은 화면에 출력한다.

Slack, Discord, 이메일 중 팀이 정한 방법으로 이 함수만 바꾼다.
"""


def send(text: str) -> None:
    print(f"\n{text}\n")
