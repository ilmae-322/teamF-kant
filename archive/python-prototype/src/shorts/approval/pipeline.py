"""에이전트 셋과 두 번의 승인을 이어 붙인다. 승인이 필요하면 요청을 보내고 멈춘다."""

from collections.abc import Callable
from typing import Any

from shorts import contracts as c
from shorts.approval import decision, notify, request

Agent = Callable[[c.Row], Any]
SCRIPT_ATTEMPTS = 3  # 처음 한 번 + 다시 쓰기 두 번

# 대기 상태: (작업 중 상태, 결과를 넣을 칸, 끝난 뒤 상태)
STEPS = {
    c.PRODUCT_READY: (c.PRODUCT_RUNNING, "product", c.SCRIPT_READY),
    c.SCRIPT_READY: (c.SCRIPT_RUNNING, "script", c.SCRIPT_REVIEW),
    c.VIDEO_READY: (c.VIDEO_RUNNING, "video", c.VIDEO_REVIEW),
}


def run(sheet, row_id: str, agents: dict[str, Agent], send=notify.send) -> c.Row:
    """승인 대기, 오류, 완료 중 하나가 될 때까지 진행한다."""
    row = sheet.get(row_id)
    while row["status"] in STEPS:
        ready = row["status"]
        running, field, done = STEPS[ready]
        row.update(status=running, resume_from=ready, error="")
        sheet.save(row)  # 작업 중으로 먼저 바꿔 다음 실행이 같은 일을 또 하지 않게 한다.
        try:
            if field == "video":
                decision.verify_approved(row, "script")
            row[field] = _work(row, field, agents[field])
        except Exception as exc:  # 어떤 오류든 시트에 남기고 멈춘다.
            row.update(status=c.NEEDS_CHECK, error=str(exc) or type(exc).__name__)
            sheet.save(row)
            return row
        row.update(status=done, resume_from="")
        if field != "product":
            row[f"{field}_version"] += 1
            row["feedback"] = ""
            request.create(row, field)
        sheet.save(row)
    if row["status"] in decision.WAITING and not row["request"].get("sent"):
        _send(sheet, row, send)
    return row


def request_again(sheet, row_id: str, send=notify.send) -> c.Row:
    """알림이 안 갔거나 사람이 시트를 고쳤을 때, 새 버전으로 승인을 다시 요청한다."""
    row = sheet.get(row_id)
    stage = decision.WAITING.get(row["status"])
    if stage is None:
        raise ValueError("승인을 기다리는 상품이 아닙니다.")
    if stage == "video":
        decision.verify_approved(row, "script")
    problems = _check(row, stage, row[stage])
    if problems:
        raise ValueError(" ".join(problems))
    row[f"{stage}_version"] += 1
    request.create(row, stage)
    sheet.save(row)
    _send(sheet, row, send)
    return row


def retry(sheet, row_id: str) -> None:
    """오류로 멈췄거나 작업 중에 프로그램이 꺼진 상품을 그 단계부터 다시 한다."""
    row = sheet.get(row_id)
    running = {step[0] for step in STEPS.values()}
    if row["status"] not in running | {c.NEEDS_CHECK}:
        raise ValueError("다시 실행할 수 있는 상태가 아닙니다.")
    row.update(status=row["resume_from"], error="")
    sheet.save(row)


def _work(row: c.Row, field: str, agent: Agent) -> Any:
    original = row["feedback"]
    problems: list[str] = []
    for _ in range(SCRIPT_ATTEMPTS if field == "script" else 1):
        result = agent(row)
        problems = _check(row, field, result)
        if not problems:
            return result
        row["feedback"] = "\n".join(filter(None, [original, *problems]))
    row["feedback"] = original
    raise ValueError(" ".join(problems))


def _check(row: c.Row, field: str, result: Any) -> list[str]:
    if field == "product":
        return c.check_product(result)
    if field == "script":
        return c.check_script(result, row["product"])
    return c.check_video(result)


def _send(sheet, row: c.Row, send) -> None:
    try:
        send(request.message(row))
    except Exception as exc:  # 결과는 이미 저장됐으므로 다음 run에서 알림만 다시 보낸다.
        row["error"] = f"승인 요청을 보내지 못했습니다: {exc}"
    else:
        row["request"]["sent"] = True
        row["error"] = ""
    sheet.save(row)
