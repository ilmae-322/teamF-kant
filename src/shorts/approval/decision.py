"""승인자의 답을 확인하고 다음 단계를 정한다."""

from datetime import datetime, timezone

from shorts import contracts as c
from shorts.approval.request import fingerprint

WAITING = {c.SCRIPT_REVIEW: "script", c.VIDEO_REVIEW: "video"}
NEXT = {
    "script": {"approve": c.VIDEO_READY, "revise": c.SCRIPT_READY, "reject": c.REJECTED},
    # 영상 수정도 대본부터 다시 하고 1차 승인을 다시 받는다.
    "video": {"approve": c.UPLOAD_READY, "revise": c.SCRIPT_READY, "reject": c.REJECTED},
}


def decide(
    row: c.Row, answer: str, reviewer: str, version: int, approvers: set[str], comment: str = ""
) -> None:
    stage = WAITING.get(row["status"])
    if stage is None:
        raise ValueError(f"승인을 기다리는 상품이 아닙니다. 현재 상태: {row['status']}")
    if answer not in NEXT[stage]:
        raise ValueError("답은 approve, revise, reject 중 하나여야 합니다.")
    if reviewer not in approvers:
        raise ValueError("승인자 명단에 없는 사람입니다.")
    if reviewer == row["registered_by"]:
        raise ValueError("상품을 등록한 사람은 직접 승인할 수 없습니다.")
    if answer != "approve" and not comment.strip():
        raise ValueError("수정이나 거절에는 이유를 적어야 합니다.")
    request = row["request"]
    if version != request["version"]:
        raise ValueError(f"검토한 버전이 다릅니다. 현재 버전: {request['version']}")
    if fingerprint(row, stage) != request["fingerprint"]:
        raise ValueError("승인 요청 뒤에 내용이 바뀌었습니다. request로 다시 요청하세요.")
    row["approvals"].append(
        {
            **request,
            "answer": answer,
            "reviewer": reviewer,
            "comment": comment.strip(),
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
    )
    row["request"] = None
    row["feedback"] = comment.strip() if answer == "revise" else ""
    row["status"] = NEXT[stage][answer]


def verify_approved(row: c.Row, stage: str) -> None:
    """영상 제작과 업로드 직전에, 승인받은 내용 그대로인지 확인한다."""
    latest = next((a for a in reversed(row["approvals"]) if a["stage"] == stage), None)
    if (
        latest is None
        or latest["answer"] != "approve"
        or latest["fingerprint"] != fingerprint(row, stage)
    ):
        raise ValueError("승인받은 내용과 현재 내용이 다릅니다.")
