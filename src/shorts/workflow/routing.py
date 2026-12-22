"""두 승인 지점의 다음 단계를 정한다. 권한 확인은 호출하는 쪽에서 먼저 한다."""

_ROUTES = {
    "WAITING_SCRIPT": {"approve": "render", "revise": "write_script", "reject": "rejected"},
    "WAITING_PUBLISH": {"approve": "upload", "revise": "write_script", "reject": "publish_cancelled"},
}


def next_step(status: str, decision: str, current_version: int, reviewed_version: int) -> str:
    if current_version != reviewed_version or current_version < 1:
        raise ValueError("검토한 버전과 현재 버전이 다릅니다.")
    try:
        return _ROUTES[status][decision]
    except KeyError as exc:
        raise ValueError("허용되지 않은 상태 또는 결정입니다.") from exc
