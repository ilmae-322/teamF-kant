"""승인 요청을 만들고 승인자에게 보낼 글을 쓴다."""

import hashlib
import json

from shorts.contracts import Row

STAGES = {"script": "1차 승인 (대본)", "video": "2차 승인 (영상)"}
CHECKLIST = {
    "script": [
        "대본의 정보가 캡처와 같은가",
        "과장하거나 써 본 것처럼 말하지 않았는가",
        "근거가 없는 장면에 상품 설명이 들어 있지 않은가",
    ],
    "video": [
        "영상을 끝까지 보았고 자막과 음성이 맞는가",
        "시작과 끝에 광고 표시가 잘 보이는가",
        "링크가 영상 속 상품으로 연결되는가",
    ],
}


def fingerprint(row: Row, stage: str) -> str:
    """승인할 내용의 지문. 시트에서 한 글자라도 바뀌면 값이 달라진다."""
    content = [row["url"], row["product"], row["script"]]
    if stage == "video":
        content.append(row["video"])
    text = json.dumps(content, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def create(row: Row, stage: str) -> None:
    row["request"] = {
        "stage": stage,
        "version": row[f"{stage}_version"],
        "fingerprint": fingerprint(row, stage),
    }


def message(row: Row) -> str:
    stage, version = row["request"]["stage"], row["request"]["version"]
    lines = [f"[{STAGES[stage]} 요청] {row['id']} · {row['product']['name']} · 버전 {version}"]
    if stage == "script":
        lines += ["", "상품 정보"]
        lines += [
            f"  {f['id']} {f['item']}: {f['value']} (출처: {f['source']})"
            for f in row["product"]["facts"]
        ]
        lines += ["", f"대본: {row['script']['title']}"]
        for s in row["script"]["scenes"]:
            basis = ", ".join(s["fact_ids"]) or "없음 → 직접 확인"
            lines.append(f"  {s['time']} | 자막: {s['caption']}")
            lines.append(f"         | 음성: {s['narration']} [근거: {basis}]")
    else:
        lines += ["", f"영상: {row['video']['url']}", f"상품 링크: {row['url']}"]
    lines += ["", "확인할 것"] + [f"  □ {item}" for item in CHECKLIST[stage]]
    return "\n".join(lines)
