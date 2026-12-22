"""흐름을 연습하는 가짜 에이전트. AI를 부르지 않고 영상 파일도 만들지 않는다."""

from shorts.contracts import DISCLOSURE, Product, Row, Script, Video


def product(row: Row) -> Product:
    return {
        "name": "연습용 실리콘 매트",
        "facts": [
            {"id": "F1", "item": "재질", "value": "실리콘", "source": "연습용 캡처"},
            {"id": "F2", "item": "크기", "value": "30×40cm", "source": "연습용 캡처"},
            {"id": "F3", "item": "주의점", "value": "식기세척기 사용 불가", "source": "연습용 캡처"},
        ],
        "features": [{"text": "물에 강한 실리콘 재질", "fact_ids": ["F1"]}],
    }


def script(row: Row) -> Script:
    hook = "설거지할 때마다 물이 튄다면?"
    if row["feedback"]:
        hook = f"(수정 반영: {row['feedback']}) {hook}"
    return {
        "title": "싱크대 물튐이 고민이라면",
        "scenes": [
            {"time": "0~3초", "caption": hook, "narration": hook, "fact_ids": []},
            {
                "time": "3~17초",
                "caption": "실리콘 · 30×40cm",
                "narration": "실리콘 매트이고, 식기세척기에는 넣을 수 없어요.",
                "fact_ids": ["F1", "F2", "F3"],
            },
            {
                "time": "17~20초",
                "caption": "링크는 채널 프로필에",
                "narration": "상품 링크는 채널 프로필에 있습니다.",
                "fact_ids": [],
            },
        ],
        "description": DISCLOSURE,
    }


def video(row: Row) -> Video:
    return {
        "url": f"output/{row['id']}/v{row['video_version'] + 1}.mp4 (연습용, 실제 파일 없음)",
        "seconds": 20,
        "disclosure_start": True,
        "disclosure_end": True,
    }
