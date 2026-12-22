"""서버 인증과 체크포인트 대조 후에 사용할 순수 분기 함수."""

_ROUTES = {
    "WAITING_PRODUCTION": {
        "approve": "submit_video",
        "revise": "revise_story",
        "reject": "rejected",
    },
    "WAITING_STORAGE": {
        "approve": "upload_drive",
        "revise": "revise_storyboard",
        "reject": "storage_cancelled",
    },
}


def next_step(status: str, decision: str, current_version: int, reviewed_version: int) -> str:
    if current_version != reviewed_version or current_version < 1:
        raise ValueError("검토 대상 버전이 일치하지 않습니다.")
    try:
        return _ROUTES[status][decision]
    except KeyError as exc:
        raise ValueError("허용되지 않은 상태 또는 결정입니다.") from exc
